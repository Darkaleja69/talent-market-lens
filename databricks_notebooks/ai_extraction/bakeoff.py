"""Pure helpers for the T-02 bake-off runner.

The module builds the serving-endpoint request, parses the response, turns it
into an evaluation prediction, aggregates metrics with ``ai_extraction.eval``
and renders the markdown table. It never performs HTTP, reads credentials or
uses Spark; the local runner does that.
"""
from __future__ import annotations

import json
import re

from ai_extraction import contract, cost, eval as evaluation, prompt as prompt_module, validate

PROMPT_CHOICES = ("v1", "v4", "v5", "v6", "both")
MODEL_CHOICES = ("20b", "70b", "both")

MODELS = {
    "20b": {
        "endpoint": "databricks-gpt-oss-20b",
        "price_model": "gpt-oss-20b",
        "label": "GPT-OSS-20B",
        "reasoning_effort": True,
        "response_format": True,
    },
    "70b": {
        "endpoint": "databricks-meta-llama-3-3-70b-instruct",
        "price_model": "llama-3.3-70b",
        "label": "Llama 3.3 70B",
        "reasoning_effort": False,
        "response_format": True,
    },
}

_TABLE_COLUMNS = (
    ("schema_valid_rate", "schema", True),
    ("evidence_valid_rate", "evidencia", True),
    ("hallucination_rate", "alucinación", True),
    ("skills_f1", "skills F1", True),
    ("skills_must_f1", "must F1", True),
    ("seniority_accuracy", "seniority", True),
    ("years_within_1_accuracy", "years", True),
    ("education_accuracy", "education", True),
    ("contract_accuracy", "contract", True),
    ("ai_usage_accuracy", "ai_usage", True),
    ("salary_accuracy", "salary", True),
    ("languages_f1", "languages", True),
    ("benefits_f1", "benefits", True),
    ("coverage", "cobertura", True),
    ("abstention_rate", "abstención", True),
    ("latency_p50_ms", "p50 ms", False),
    ("latency_p95_ms", "p95 ms", False),
    ("cost_per_1000_eur", "€/1000", False),
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_CANDIDATE_RE = re.compile(r"\+?\d[\d .()\-]{7,}\d")
_JSON_SENSITIVE_RE = re.compile(
    r'"(?:access_token|authorization|password|secret|api[_-]?key|x-api-key|'
    r'apikey|token)"\s*:\s*"[^"]*"',
    re.IGNORECASE,
)
_ASSIGN_SENSITIVE_RE = re.compile(
    r"(?i)\b(access_token|authorization|password|secret|api[_-]?key|"
    r"x-api-key|apikey|token)\b\s*[:=]\s*[^\s,;}]+"
)
_BEARER_RE = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=\-]+")
_DAPI_RE = re.compile(r"dapi[0-9A-Za-z]{8,}", re.IGNORECASE)
_TOKEN_PREFIX_RE = re.compile(
    r"(?:sk-|gh[pousr]_|xox[baprs]-|AKIA)[A-Za-z0-9_\-]{8,}"
)
_JWT_RE = re.compile(
    r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"
)
_LONG_SECRET_RE = re.compile(r"\b[A-Za-z0-9_\-]{40,}\b")
_SENSITIVE_KEYS = {
    "access_token",
    "authorization",
    "password",
    "secret",
    "api_key",
    "apikey",
    "api-key",
    "x-api-key",
    "token",
}


def redact_secrets(text):
    """Redact only secrets/tokens, preserving normal text (no PII filtering).

    Used for raw responses: emails, phones and description/evidence text must
    remain intact because they are used for scoring and validation.
    """
    value = str(text or "")
    value = _BEARER_RE.sub("Bearer [redacted]", value)
    value = _JSON_SENSITIVE_RE.sub('"[redacted_key]": "[redacted]"', value)
    value = _ASSIGN_SENSITIVE_RE.sub(
        lambda match: f"{match.group(1)}=[redacted]", value
    )
    value = _DAPI_RE.sub("[redacted_pat]", value)
    value = _TOKEN_PREFIX_RE.sub("[redacted_token]", value)
    value = _JWT_RE.sub("[redacted_jwt]", value)
    return value


def redact_secrets_in_object(value):
    """Recursively apply :func:`redact_secrets` to all strings in a JSON value."""
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if str(key).strip().lower() in _SENSITIVE_KEYS:
                result[key] = "[redacted]"
            else:
                result[key] = redact_secrets_in_object(item)
        return result
    if isinstance(value, list):
        return [redact_secrets_in_object(item) for item in value]
    if isinstance(value, str):
        return redact_secrets(value)
    return value


def sanitize_text(text, limit=400):
    """Redact secrets, emails and phones from an error/message before writing it.

    The runner must never put the token or contact data in reports or metrics.
    Raw model responses stay local; this helper is only for free-text errors.
    """
    value = redact_secrets(str(text or ""))
    value = _EMAIL_RE.sub("[redacted_email]", value)

    def redact_phone(match):
        candidate = match.group(0)
        if "phone" in validate.find_pii(candidate):
            return "[redacted_phone]"
        return candidate

    value = _PHONE_CANDIDATE_RE.sub(redact_phone, value)
    value = _LONG_SECRET_RE.sub("[redacted]", value)
    return " ".join(value.split())[:limit]


def is_literal_token(value):
    """True for a literal PAT; ``env:``/``profile:`` references are not resolved."""
    text = str(value or "").strip()
    if not text:
        return False
    return not text.lower().startswith(("env:", "profile:"))


def fallback_flags(
    model_key,
    status,
    include_response_format,
    include_reasoning_effort,
):
    """Capability fallback driven by HTTP status and known model capabilities.

    The 70B is the model with uncertain structured-output support: any 400,
    404 or 422 on that call retries without ``response_format``. For any model,
    a 400/422 also drops ``reasoning_effort`` if it was requested. No free-text
    message matching is used.
    """
    if status not in (400, 404, 422):
        return None
    if model_key == "70b" and include_response_format:
        return {
            "include_response_format": False,
            "include_reasoning_effort": bool(include_reasoning_effort),
        }
    if include_reasoning_effort:
        return {
            "include_response_format": bool(include_response_format),
            "include_reasoning_effort": False,
        }
    return None


def should_retry_status(status):
    """True for rate limits and transient server errors."""
    return status in (429, 500, 502, 503, 504)


def retry_delay(attempt, base=1.0, cap=8.0):
    """Bounded exponential backoff for retry ``attempt`` (1-based)."""
    return min(float(cap), float(base) * (2 ** max(0, int(attempt) - 1)))


def resolve_prompts(value):
    if value == "both":
        return ["v1", "v4"]
    if value in ("v1", "v4", "v5", "v6"):
        return [value]
    raise ValueError(f"prompt desconocido: {value!r}")


def resolve_models(value):
    if value == "both":
        return ["20b", "70b"]
    if value in ("20b", "70b"):
        return [value]
    raise ValueError(f"modelo desconocido: {value!r}")


def load_prompt(prompt_id):
    return contract.load_candidate(prompt_id)


def build_messages(row, prompt):
    return prompt_module.build_messages(
        row.get("description_clean") or row.get("description") or "",
        title=row.get("title"),
        company=row.get("company_name"),
        source=row.get("source"),
        prompt=prompt,
    )


def request_body(
    messages,
    schema,
    include_response_format=True,
    include_reasoning_effort=True,
    max_tokens=1200,
):
    """Build the OpenAI-compatible serving request body (no credentials)."""
    body = {
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    if include_response_format:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "extraction_contract_v1",
                "schema": schema,
                "strict": True,
            },
        }
    if include_reasoning_effort:
        body["reasoning_effort"] = "low"
    return body


def _strip_code_fences(text):
    value = (text or "").strip()
    if not value.startswith("```"):
        return value
    lines = value.splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def parse_content(content):
    """Parse the model content into the contract object (or raise ValueError)."""
    if isinstance(content, dict):
        return content
    if not isinstance(content, str) or not content.strip():
        raise ValueError("respuesta vacía")
    cleaned = _strip_code_fences(content)
    try:
        parsed = validate.loads_strict(cleaned)
    except ValueError as exc:
        raise ValueError(f"JSON inválido: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return parsed


def parse_response(payload):
    """Return ``content``, ``usage`` and ``finish_reason`` from a serving response."""
    if not isinstance(payload, dict):
        raise ValueError("la respuesta HTTP no es un objeto JSON")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("la respuesta no trae choices")
    first = choices[0] if isinstance(choices[0], dict) else {}
    message = first.get("message") if isinstance(first.get("message"), dict) else {}
    content = message.get("content")
    if content is None:
        content = first.get("text")
    if content is None:
        raise ValueError("la respuesta no trae contenido")
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    return {
        "content": content,
        "usage": usage,
        "finish_reason": first.get("finish_reason"),
    }


def normalize_usage(usage, prompt_text, content, price_model, latency_ms=0):
    """Normalize token usage and attach the price model and latency."""
    source = usage if isinstance(usage, dict) else {}
    input_tokens = source.get("prompt_tokens")
    output_tokens = source.get("completion_tokens")
    if input_tokens is None:
        input_tokens = source.get("input_tokens")
    if output_tokens is None:
        output_tokens = source.get("output_tokens")
    if not isinstance(input_tokens, (int, float)) or isinstance(input_tokens, bool):
        input_tokens = cost.estimate_tokens(len(prompt_text or ""))
    if not isinstance(output_tokens, (int, float)) or isinstance(output_tokens, bool):
        text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
        output_tokens = cost.estimate_tokens(len(text or ""))
    return {
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "model": price_model,
        "latency_ms": float(latency_ms),
    }


def prediction_from_response(sample_id, payload, prompt_text, price_model, latency_ms):
    """Build an ``eval`` prediction; invalid content stays invalid in ``eval``."""
    parsed = parse_response(payload)
    content = parsed["content"]
    usage = normalize_usage(
        parsed["usage"], prompt_text, content, price_model, latency_ms
    )
    return {
        "sample_id": sample_id,
        "extraction": content,
        "usage": usage,
        "finish_reason": parsed.get("finish_reason"),
    }


def fake_completion(expected, prompt_text, price_model, latency_ms=1):
    """Deterministic fake serving response for ``--dry-run``."""
    content = json.dumps(expected, ensure_ascii=False)
    return {
        "id": "dry-run",
        "object": "chat.completion",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": normalize_usage(
            {}, prompt_text, content, price_model, latency_ms
        ),
    }


def evaluate_combinations(gold, predictions_by_combo, thresholds=None, split="dev"):
    """Evaluate every combo on ``split`` with the existing ``eval.evaluate``."""
    thresholds = thresholds if thresholds is not None else contract.load_thresholds()
    results = []
    for combo in sorted(predictions_by_combo):
        prompt, model = combo
        report = evaluation.evaluate(
            gold, predictions_by_combo[combo], split=split, thresholds=thresholds
        )
        report["prompt"] = prompt
        report["model"] = model
        report["combo"] = f"{prompt}/{model}"
        results.append(report)
    return results


def recommendation(results, min_samples=10):
    """Recommend a combo only when there are enough samples to be meaningful."""
    if not results:
        return "No hay combinaciones evaluadas."
    if all(result.get("samples", 0) < min_samples for result in results):
        return (
            f"Muestra insuficiente ({results[0].get('samples', 0)} < "
            f"{min_samples}): no se recomienda combinación; smoke de flujo."
        )
    viable = [
        result
        for result in results
        if result.get("passed") is True and result.get("samples", 0) >= min_samples
    ]
    if not viable:
        return (
            "Ninguna combinación cumple los umbrales provisionales con la "
            "muestra disponible; no se recomienda ninguna."
        )
    viable.sort(
        key=lambda result: (
            result.get("metrics", {}).get("cost_per_1000_eur") is None,
            result.get("metrics", {}).get("cost_per_1000_eur") or 0.0,
        )
    )
    winner = viable[0]
    return (
        f"Recomendada {winner['combo']}: cumple los umbrales provisionales y "
        f"tiene el menor coste/1.000 ({_format(winner['metrics'].get('cost_per_1000_eur'), 4)} €)."
    )


def _format(value, digits=None):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, (int, float)):
        if digits is not None:
            return f"{value:.{digits}f}"
        return f"{value * 100:.1f} %"
    return str(value)


def metrics_table(results):
    """Markdown table with the bake-off metrics; no descriptions or PII."""
    header = ["combo", "n"] + [title for _, title, _ in _TABLE_COLUMNS] + ["umbrales"]
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(["---"] * len(header)) + "|",
    ]
    for result in results:
        metrics = result.get("metrics", {})
        row = [
            str(result.get("combo", "—")),
            str(result.get("samples", 0)),
        ]
        for key, _, percent in _TABLE_COLUMNS:
            value = metrics.get(key)
            if key in ("latency_p50_ms", "latency_p95_ms"):
                row.append(_format(value, 0))
            elif key == "cost_per_1000_eur":
                row.append(_format(value, 4))
            elif percent:
                row.append(_format(value))
            else:
                row.append(_format(value))
        row.append("Sí" if result.get("passed") else "No")
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def summarize_failures(results):
    """Human-readable threshold failures, without values from the gold set."""
    lines = []
    for result in results:
        failures = result.get("failures") or []
        if not failures:
            continue
        parts = []
        for failure in failures:
            metric = failure.get("metric", "—")
            reason = failure.get("reason", "threshold")
            value = failure.get("value")
            shown = "—" if value is None else f"{value:.3f}"
            parts.append(f"{metric}={shown} ({reason})")
        lines.append(f"- `{result.get('combo', '—')}`: " + ", ".join(parts))
    return "\n".join(lines)
