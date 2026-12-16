"""Token cost estimation and hard stops for extraction contract v1.

Prices are USD per million tokens. Token counts are estimated as
``ceil(characters / 4)`` when only the text length is known; measured usage from
the endpoint must be preferred. Costs are converted to EUR with
``usd_per_eur`` (1.08 by default) and never exceed the run or month cap.
"""
from __future__ import annotations

import datetime as dt
import math
import re

MODEL_PRICES = {
    "gpt-oss-20b": {"input": 0.07, "output": 0.30},
    "gpt-oss-120b": {"input": 0.15, "output": 0.60},
    "llama-3.3-70b": {"input": 0.50, "output": 1.50},
    "llama-3.1-8b": {"input": 0.15, "output": 0.45},
}

DEFAULT_USD_PER_EUR = 1.08
DEFAULT_CAP_RUN_EUR = 0.25
DEFAULT_CAP_MONTH_EUR = 1.00


def model_key(model):
    """Normalize an endpoint or model name to a ``MODEL_PRICES`` key.

    Official serving endpoints such as
    ``databricks-meta-llama-3-3-70b-instruct`` map to ``llama-3.3-70b`` and
    ``databricks-meta-llama-3-1-8b-instruct`` to ``llama-3.1-8b``.
    """
    key = str(model or "").strip().lower()
    if key.startswith("databricks-"):
        key = key[len("databricks-"):]
    if key.startswith("meta-llama-"):
        key = "llama-" + key[len("meta-llama-"):]
    if key.endswith("-instruct"):
        key = key[: -len("-instruct")]
    match = re.match(r"^llama-(\d+)-(\d+)-(\d+b)$", key)
    if match:
        key = f"llama-{match.group(1)}.{match.group(2)}-{match.group(3)}"
    return key


def prices_for(model):
    key = model_key(model)
    if key not in MODEL_PRICES:
        raise ValueError(f"unknown model: {model!r} (known: {', '.join(sorted(MODEL_PRICES))})")
    return MODEL_PRICES[key]


def estimate_tokens(chars):
    """Estimated tokens for a text of ``chars`` characters (≈ 4 chars/token)."""
    return max(0, int(math.ceil(max(0, int(chars)) / 4)))


def unit_cost_eur(input_tokens, output_tokens, model, usd_per_eur=DEFAULT_USD_PER_EUR):
    """EUR cost of one call with the given measured or estimated tokens."""
    prices = prices_for(model)
    if usd_per_eur <= 0:
        raise ValueError("usd_per_eur must be positive")
    usd = (
        max(0, input_tokens) * prices["input"]
        + max(0, output_tokens) * prices["output"]
    ) / 1_000_000
    return usd / usd_per_eur


def _as_utc(value):
    if isinstance(value, dt.datetime):
        moment = value
    elif isinstance(value, dt.date):
        moment = dt.datetime(value.year, value.month, value.day, tzinfo=dt.timezone.utc)
    elif isinstance(value, str) and value.strip():
        try:
            moment = dt.datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def month_to_date_eur(runs, now=None, month_of=None):
    """Sum estimated cost of the runs started in the same UTC month.

    ``runs`` are dicts like the rows of ``ops.ai_extraction_runs``;
    ``month_of`` defaults to ``now`` (current UTC time). Rows without a usable
    ``started_at`` or with a negative/non-numeric cost are ignored so a
    malformed row can never hide or inflate the budget.
    """
    reference = _as_utc(now) or dt.datetime.now(dt.timezone.utc)
    month_ref = _as_utc(month_of) or reference
    total = 0.0
    for row in runs or []:
        if not isinstance(row, dict):
            continue
        started = _as_utc(row.get("started_at") or row.get("finished_at"))
        if started is None:
            continue
        if (started.year, started.month) != (month_ref.year, month_ref.month):
            continue
        value = row.get("cost_estimate_eur")
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        if value > 0 and math.isfinite(value):
            total += float(value)
    return total


def estimate(
    pending,
    input_tokens,
    output_tokens,
    model,
    cap_run_eur=DEFAULT_CAP_RUN_EUR,
    cap_month_eur=DEFAULT_CAP_MONTH_EUR,
    month_to_date_eur=0.0,
    usd_per_eur=DEFAULT_USD_PER_EUR,
):
    """Estimate a run and decide how many descriptions fit under both caps.

    ``max_descriptions`` is ``min(pending, floor(effective_cap / unit_cost))``
    where ``effective_cap = min(cap_run_eur, cap_month_eur - month_to_date_eur)``
    floored at zero. ``reason`` is ``within_cap``, ``run_cap``, ``month_cap``,
    ``month_cap_exhausted`` or ``cost_zero``.
    """
    pending = int(pending)
    if pending < 0:
        raise ValueError("pending must be >= 0")
    if cap_run_eur < 0 or cap_month_eur < 0 or month_to_date_eur < 0:
        raise ValueError("caps and month_to_date_eur must be >= 0")
    unit_cost = unit_cost_eur(input_tokens, output_tokens, model, usd_per_eur)
    remaining_month = max(0.0, float(cap_month_eur) - float(month_to_date_eur))
    effective_cap = min(float(cap_run_eur), remaining_month)
    if effective_cap <= 0:
        max_descriptions = 0
        reason = "month_cap_exhausted" if remaining_month <= 0 else "run_cap"
    elif unit_cost <= 0:
        max_descriptions = pending
        reason = "cost_zero"
    else:
        max_descriptions = min(pending, int(math.floor(effective_cap / unit_cost + 1e-9)))
        if max_descriptions >= pending:
            reason = "within_cap"
        elif float(cap_run_eur) <= remaining_month:
            reason = "run_cap"
        else:
            reason = "month_cap"
    estimated_cost = pending * unit_cost
    return {
        "model": model_key(model),
        "pending": pending,
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "unit_cost_eur": unit_cost,
        "estimated_cost_eur": estimated_cost,
        "cap_run_eur": float(cap_run_eur),
        "cap_month_eur": float(cap_month_eur),
        "month_to_date_eur": float(month_to_date_eur),
        "remaining_month_eur": remaining_month,
        "effective_cap_eur": effective_cap,
        "max_descriptions": max_descriptions,
        "queued": pending - max_descriptions,
        "hard_stop": max_descriptions < pending,
        "reason": reason,
    }
