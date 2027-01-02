"""Versioned corpus selection policy for the CV recommender (spec 017, T-14).

Pure standard library and offline. The policy is a versioned JSON document
(``config/corpus_policy_v1.json``) that bounds the training corpus:

* **Recency window:** ``window_days`` (180 days, aligned with the rerank
  ``freshness_half_life_days``) keeps offers posted within
  ``[data_date - window_days, data_date]``; records without a valid
  ``posted_date`` are excluded because their freshness cannot be proven.
* **Size and stratification:** at most ``max_offers`` offers selected
  round-robin across strata (``stratify_by``, sorted deterministically) after
  ordering candidates by a stable SHA-256 digest of ``job_id``; the notebook
  reads ``max_offers * candidate_multiplier`` candidates before stratifying.
* **Salary plausibility:** salaries outside ``salary_plausibility`` are dropped
  to ``None`` (the offer is kept); the observed 1.50 EUR/year minimum is
  implausible for a full-time annual salary, so the floor is 10 000 EUR/year
  and the ceiling matches ``schema.MAX_SALARY_EUR``.
* **Artifact budget:** ``artifact_max_bytes`` must not exceed the contract
  ceiling of 2 MiB (2 097 152 bytes).

The selection is deterministic, idempotent and independent of the input order;
no clock, randomness or network is used. User-facing errors are in Spanish.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

CORPUS_POLICY_VERSION = "corpus_policy_v1"
CORPUS_POLICY_FILENAME = "corpus_policy_v1.json"
CONFIG_DIR = Path(__file__).resolve().parent / "config"

MAX_ARTIFACT_BYTES = 2_097_152
ALLOWED_STRATA_FIELDS = ("role_category", "country", "seniority")
UNSPECIFIED_LABEL = "unspecified"
_REQUIRED_KEYS = (
    "corpus_policy_version",
    "window_days",
    "max_offers",
    "stratify_by",
    "candidate_multiplier",
    "salary_plausibility",
    "artifact_max_bytes",
)
_SALARY_KEYS = ("min_annual_eur", "max_annual_eur")


class CorpusPolicyError(ValueError):
    """Readable corpus policy/selection error (user-facing message in Spanish)."""


def _reject_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError("clave JSON duplicada")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value):
    raise ValueError(f"valor numérico no finito no permitido: {value}")


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def _is_single_line(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and "\n" not in value
        and "\r" not in value
    )


def validate_corpus_policy(
    payload: Any, source: str = CORPUS_POLICY_FILENAME
) -> list[str]:
    """Validate the versioned corpus policy and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in _REQUIRED_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in _REQUIRED_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "corpus_policy_version" in payload:
        version = payload["corpus_policy_version"]
        if not _is_single_line(version) or version != CORPUS_POLICY_VERSION:
            errors.append(
                f"{source}.corpus_policy_version: versión no soportada "
                f"(se espera '{CORPUS_POLICY_VERSION}')"
            )
    if "window_days" in payload:
        value = payload["window_days"]
        if not _is_int(value) or value < 1 or value > 3650:
            errors.append(f"{source}.window_days: debe ser un entero entre 1 y 3650")
    if "max_offers" in payload:
        value = payload["max_offers"]
        if not _is_int(value) or value < 1 or value > 100000:
            errors.append(f"{source}.max_offers: debe ser un entero entre 1 y 100000")
    if "stratify_by" in payload:
        fields = payload["stratify_by"]
        if (
            not isinstance(fields, list)
            or not fields
            or not all(
                isinstance(item, str) and item in ALLOWED_STRATA_FIELDS
                for item in fields
            )
        ):
            errors.append(
                f"{source}.stratify_by: debe ser una lista no vacía de "
                f"{', '.join(ALLOWED_STRATA_FIELDS)}"
            )
        elif len(set(fields)) != len(fields):
            errors.append(f"{source}.stratify_by: no puede contener duplicados")
    if "candidate_multiplier" in payload:
        value = payload["candidate_multiplier"]
        if not _is_int(value) or value < 1 or value > 100:
            errors.append(
                f"{source}.candidate_multiplier: debe ser un entero entre 1 y 100"
            )
    if "salary_plausibility" in payload:
        bounds = payload["salary_plausibility"]
        bounds_path = f"{source}.salary_plausibility"
        if not isinstance(bounds, dict):
            errors.append(f"{bounds_path}: debe ser un objeto JSON")
        else:
            for key in _SALARY_KEYS:
                if key not in bounds:
                    errors.append(f"{bounds_path}.{key}: campo obligatorio ausente")
            for key in bounds:
                if key not in _SALARY_KEYS:
                    errors.append(f"{bounds_path}.{key}: campo no permitido")
            numeric: dict[str, float] = {}
            for key in _SALARY_KEYS:
                if key not in bounds:
                    continue
                value = bounds[key]
                if not _is_number(value) or value < 0:
                    errors.append(
                        f"{bounds_path}.{key}: debe ser un número finito >= 0"
                    )
                else:
                    numeric[key] = float(value)
            if len(numeric) == 2:
                if numeric["min_annual_eur"] > numeric["max_annual_eur"]:
                    errors.append(
                        f"{bounds_path}: min_annual_eur no puede superar max_annual_eur"
                    )
                if numeric["max_annual_eur"] > 1_000_000:
                    errors.append(
                        f"{bounds_path}.max_annual_eur: no puede superar 1000000"
                    )
    if "artifact_max_bytes" in payload:
        value = payload["artifact_max_bytes"]
        if not _is_int(value) or value <= 0:
            errors.append(
                f"{source}.artifact_max_bytes: debe ser un entero > 0"
            )
        elif value > MAX_ARTIFACT_BYTES:
            errors.append(
                f"{source}.artifact_max_bytes: no puede superar el techo del "
                f"contrato ({MAX_ARTIFACT_BYTES} bytes)"
            )
    return errors


def load_corpus_policy(config_dir: Path | str | None = None) -> dict:
    """Load and validate ``corpus_policy_v1.json`` with strict JSON parsing."""
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / CORPUS_POLICY_FILENAME
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise CorpusPolicyError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise CorpusPolicyError(f"{path.name}: JSON no válido ({exc.msg})") from None
    except ValueError as exc:
        raise CorpusPolicyError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_corpus_policy(payload, path.name)
    if errors:
        raise CorpusPolicyError("; ".join(errors))
    return payload


def _salary_bounds(policy: Mapping[str, Any]) -> tuple[float, float]:
    if not isinstance(policy, Mapping):
        raise CorpusPolicyError("política de corpus inválida: debe ser un objeto JSON")
    bounds = policy.get("salary_plausibility")
    if not isinstance(bounds, Mapping):
        raise CorpusPolicyError("política de corpus inválida: falta salary_plausibility")
    minimum = bounds.get("min_annual_eur")
    maximum = bounds.get("max_annual_eur")
    if (
        not _is_number(minimum)
        or not _is_number(maximum)
        or minimum < 0
        or minimum > maximum
    ):
        raise CorpusPolicyError("política de corpus inválida: salary_plausibility")
    return float(minimum), float(maximum)


def _finite_salary(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def apply_salary_plausibility(
    min_eur: Any,
    max_eur: Any,
    policy: Mapping[str, Any],
) -> tuple[float | None, float | None]:
    """Return ``(min, max)`` when both endpoints are plausible, else ``(None, None)``.

    ``None`` never discards the offer: it only clears an implausible salary so
    the salary component abstains. Both endpoints are required and must lie
    inside ``salary_plausibility`` with ``min <= max``.
    """
    lower_bound, upper_bound = _salary_bounds(policy)
    low = _finite_salary(min_eur)
    high = _finite_salary(max_eur)
    if low is None or high is None:
        return None, None
    if low < lower_bound or high > upper_bound:
        return None, None
    if low < 0 or high < 0 or low > high:
        return None, None
    return low, high


def _parse_data_date(value: Any) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise CorpusPolicyError("data_date inválida: usa una fecha YYYY-MM-DD")


def _stable_key(job_id: str) -> tuple[str, str]:
    digest = hashlib.sha256(("corpus_policy_v1:" + job_id).encode("utf-8")).hexdigest()
    return digest, job_id


def _stratum_label(value: Any) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return UNSPECIFIED_LABEL


def select_offers(
    records: Sequence[Mapping[str, Any]],
    policy: Mapping[str, Any],
    data_date: str | dt.date,
    *,
    max_offers: int | None = None,
) -> list[dict]:
    """Deterministically select offers inside the recency window and strata.

    ``records`` are structured offer mappings with at least ``job_id`` and
    ``posted_date``. Offers outside ``[data_date - window_days, data_date]``,
    without a valid date or duplicate ``job_id`` are skipped. Survivors are
    ordered by a stable SHA-256 digest of ``job_id``, grouped by the
    ``stratify_by`` stratum and picked round-robin across sorted strata up to
    ``max_offers`` (defaults to ``policy["max_offers"]``). The selected list is
    returned sorted by the same digest as shallow copies, so the selection is
    deterministic, order-independent and idempotent.
    """
    errors = validate_corpus_policy(policy)
    if errors:
        raise CorpusPolicyError("; ".join(errors))
    try:
        reference = _parse_data_date(data_date)
    except CorpusPolicyError:
        raise
    requested = policy["max_offers"] if max_offers is None else max_offers
    if not _is_int(requested) or requested < 1:
        raise CorpusPolicyError("max_offers debe ser un entero >= 1")
    window_days = int(policy["window_days"])
    window_start = reference - dt.timedelta(days=window_days)
    fields = tuple(policy["stratify_by"])
    if isinstance(records, (str, bytes)) or not isinstance(records, Sequence):
        raise CorpusPolicyError("ofertas inválidas: debe ser una lista de ofertas")
    candidates: list[tuple[tuple[str, str], dict, tuple[str, ...]]] = []
    seen_ids: set[str] = set()
    for record in records:
        if not isinstance(record, Mapping):
            raise CorpusPolicyError("oferta inválida: debe ser un objeto JSON")
        raw_id = record.get("job_id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            continue
        job_id = raw_id.strip()
        if job_id in seen_ids:
            continue
        seen_ids.add(job_id)
        raw_date = record.get("posted_date")
        if not isinstance(raw_date, str):
            continue
        try:
            posted = dt.date.fromisoformat(raw_date.strip())
        except ValueError:
            continue
        if posted < window_start or posted > reference:
            continue
        stratum = tuple(_stratum_label(record.get(field)) for field in fields)
        candidates.append((_stable_key(job_id), dict(record), stratum))
    candidates.sort(key=lambda item: item[0])
    strata: dict[tuple[str, ...], list[tuple[tuple[str, str], dict]]] = {}
    for key, record, stratum in candidates:
        strata.setdefault(stratum, []).append((key, record))
    stratum_keys = sorted(strata)
    selected: list[tuple[tuple[str, str], dict]] = []
    position = 0
    while len(selected) < requested:
        progressed = False
        for stratum in stratum_keys:
            bucket = strata[stratum]
            if position >= len(bucket):
                continue
            selected.append(bucket[position])
            progressed = True
            if len(selected) >= requested:
                break
        if not progressed:
            break
        position += 1
    selected.sort(key=lambda item: item[0])
    return [record for _key, record in selected]
