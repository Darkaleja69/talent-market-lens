"""Optional governed LLM explanation layer for the CV recommender (spec 017, T-12).

Pure standard library and offline by default. The module validates its own
versioned contract/prompt/output schema, renders a deterministic prompt built
only from the already redacted CV query and concrete fields of the recovered
offers, validates grounded citations (literal fragments of those fields),
abstains when there is no evidence, enforces a per-call cap and a shared
monthly cap (``month_to_date_eur`` with the 013 semantics), and records every
real call in a local JSON cost ledger.

Nothing here touches the network at import time or unless the CLI flag
``--explain-llm`` is enabled. The real HTTP transport reads its endpoint and
API key from environment variables and imports ``urllib`` lazily inside the
call; tests inject a local callable transport instead.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import unicodedata
from pathlib import Path
from typing import Any, Mapping

from ai_extraction import cost as ai_cost
from cv_recommender import contract, extract, features, schema

PACKAGE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = PACKAGE_DIR / "config"

CONTRACT_FILENAME = "llm_contract_v1.json"
PROMPT_FILENAME = "llm_prompt_v1.md"
SCHEMA_FILENAME = "llm_schema_v1.json"
CONTRACT_VERSION = "llm_explain_v1"
EXPLANATION_VERSION = "llm_explain_v1"
PROMPT_VERSION = "llm_prompt_v1"
SCHEMA_VERSION = "v1"
MODEL = "llama-3.3-70b"
DEFAULT_LEDGER_SOURCE = "cv_recommender"
LEDGER_VERSION = 1
DEFAULT_LEDGER_RELATIVE = (".talent-market-lens", "llm_ledger.json")

MAX_CALL_CAP_EUR = 0.05
MAX_MONTH_CAP_EUR = 1.00
MAX_TEXT_LENGTH = 120
MAX_CLAIMS_LIMIT = 5
ALLOWED_CLAIM_FIELDS = (
    "matched_skills",
    "missing_skills",
    "salary_range",
    "score",
    "role_category",
    "seniority",
    "country",
    "work_mode",
    "employment_type",
)
PROMPT_PLACEHOLDERS = ("output_schema_json", "cv_query_json", "offers_json")

CONTRACT_REQUIRED_KEYS = (
    "contract_version",
    "prompt_version",
    "schema_version",
    "prompt_file",
    "schema_file",
    "model",
    "max_tokens",
    "timeout_s",
    "max_claims",
    "cap_call_eur",
    "cap_month_eur",
    "usd_per_eur",
    "ledger_source",
    "endpoint_env",
    "api_key_env",
    "ledger_env",
    "prompt_hash",
    "schema_hash",
)

_ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
_PROMPT_VERSION_RE = re.compile(r"^prompt_version:\s*(\S+)\s*$", re.MULTILINE)
_SCHEMA_VERSION_RE = re.compile(r"^schema_version:\s*(\S+)\s*$", re.MULTILINE)
_SECTION_RE = re.compile(r"^##\s+([A-Za-z_]+)\s*$")
_PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")
_DELIMITERS = (
    ("<output_schema>", "&lt;output_schema&gt;"),
    ("</output_schema>", "&lt;/output_schema&gt;"),
    ("<cv_query>", "&lt;cv_query&gt;"),
    ("</cv_query>", "&lt;/cv_query&gt;"),
    ("<offers>", "&lt;offers&gt;"),
    ("</offers>", "&lt;/offers&gt;"),
)


class LlmError(ValueError):
    """Base user-facing error of the optional LLM explanation layer."""


class LlmContractError(LlmError):
    """Versioned contract/prompt/schema invalid or unreadable."""


class LlmConfigError(LlmError):
    """Missing environment configuration for the optional transport."""


class LlmLedgerError(LlmError):
    """Local JSON cost ledger unreadable, invalid or not writable."""


class LlmPromptError(LlmError):
    """Prompt payload failed the redaction/denylist checks."""


class LlmTransportError(LlmError):
    """Transport-level failure (never echoes endpoint, key or payload)."""


# --- Versioned contract -----------------------------------------------------
def _normalized_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_version_id(
    prompt_version: str,
    schema_version: str,
    model: str,
    prompt_hash: str,
    schema_hash: str,
) -> str:
    """Deterministic version id from the contract tuple and artifact hashes."""
    payload = "|".join(
        [
            str(prompt_version),
            str(schema_version),
            str(model),
            str(prompt_hash),
            str(schema_hash),
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _read_normalized_text(path: Path, label: str) -> str:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise LlmContractError(f"{label}: no es UTF-8 válido") from None
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise LlmContractError(f"no se pudo leer {label}: {reason}") from None
    return _normalized_text(text)


def _parse_prompt(text: str) -> dict:
    sections: dict[str, str] = {}
    current = None
    buffer: list[str] = []
    for line in text.splitlines():
        match = _SECTION_RE.match(line.strip())
        if match:
            if current is not None:
                sections[current] = "\n".join(buffer).strip()
            current = match.group(1).lower()
            buffer = []
        elif current is not None:
            buffer.append(line)
    if current is not None:
        sections[current] = "\n".join(buffer).strip()
    prompt_match = _PROMPT_VERSION_RE.search(text)
    schema_match = _SCHEMA_VERSION_RE.search(text)
    return {
        "prompt_version": prompt_match.group(1) if prompt_match else None,
        "schema_version": schema_match.group(1) if schema_match else None,
        "system": sections.get("system", ""),
        "user": sections.get("user", ""),
    }


def _string_list_set(value: Any) -> set[str] | None:
    """Return a set for a JSON string list; None for other shapes (no TypeError)."""
    if not isinstance(value, (list, tuple)):
        return None
    if not all(isinstance(item, str) for item in value):
        return None
    return set(value)


def _pattern_rejects(pattern: Any, text: str) -> bool:
    if not isinstance(pattern, str) or not pattern:
        return False
    try:
        return re.search(pattern, text) is None
    except re.error:
        return False


def _string_subschema_errors(
    node: Any,
    path: str,
    *,
    allow_null: bool = False,
    reject_whitespace: bool = False,
) -> list[str]:
    """Validate a string (or nullable string) subschema of the output schema."""
    if not isinstance(node, Mapping):
        return [f"{path}: debe ser un objeto JSON"]
    errors: list[str] = []
    expected = {"string", "null"} if allow_null else {"string"}
    raw_type = node.get("type")
    if isinstance(raw_type, str):
        declared = {raw_type}
    elif isinstance(raw_type, list) and all(isinstance(item, str) for item in raw_type):
        declared = set(raw_type)
    else:
        declared = set()
    if declared != expected:
        suffix = " o null" if allow_null else ""
        errors.append(f"{path}.type: debe ser 'string'{suffix}")
    min_length = node.get("minLength")
    if not schema.is_int(min_length) or not 1 <= min_length <= MAX_TEXT_LENGTH:
        errors.append(f"{path}.minLength: debe estar entre 1 y {MAX_TEXT_LENGTH}")
    max_length = node.get("maxLength")
    if not schema.is_int(max_length) or not 1 <= max_length <= MAX_TEXT_LENGTH:
        errors.append(f"{path}.maxLength: debe estar entre 1 y {MAX_TEXT_LENGTH}")
    if (
        schema.is_int(min_length)
        and schema.is_int(max_length)
        and min_length > max_length
    ):
        errors.append(f"{path}: minLength no puede superar maxLength")
    pattern = node.get("pattern")
    if not isinstance(pattern, str) or not pattern:
        errors.append(f"{path}.pattern: patrón obligatorio")
    else:
        try:
            re.compile(pattern)
        except re.error:
            errors.append(f"{path}.pattern: patrón inválido")
        else:
            if not _pattern_rejects(pattern, "a\nb"):
                errors.append(f"{path}.pattern: debe rechazar saltos de línea")
            if reject_whitespace and not _pattern_rejects(pattern, "a b"):
                errors.append(f"{path}.pattern: debe rechazar espacios")
    return errors


def _output_schema_errors(output_schema: Mapping[str, Any], max_claims: int | None) -> list[str]:
    errors: list[str] = []
    prefix = f"{SCHEMA_FILENAME}.output_schema"
    if output_schema.get("type") != "object":
        errors.append(f"{prefix}.type: debe ser 'object'")
    if output_schema.get("additionalProperties") is not False:
        errors.append(f"{prefix}.additionalProperties: debe ser false")
    expected_root = {"status", "reason", "claims"}
    required = output_schema.get("required")
    properties = output_schema.get("properties")
    if _string_list_set(required) != expected_root:
        errors.append(f"{prefix}.required: debe declarar status, reason y claims")
    if not isinstance(properties, dict) or set(properties) != expected_root:
        errors.append(f"{prefix}.properties: campos no esperados")
        return errors
    status_schema = properties.get("status")
    if (
        not isinstance(status_schema, dict)
        or status_schema.get("type") != "string"
        or _string_list_set(status_schema.get("enum")) != {"ok", "abstained"}
    ):
        errors.append(
            f"{prefix}.properties.status: debe ser string con enum ok/abstained"
        )
    reason_schema = properties.get("reason")
    errors.extend(
        _string_subschema_errors(
            reason_schema, f"{prefix}.properties.reason", allow_null=True
        )
    )
    claims_schema = properties.get("claims")
    if not isinstance(claims_schema, dict) or claims_schema.get("type") != "array":
        errors.append(f"{prefix}.properties.claims: debe ser un array")
        return errors
    max_items = claims_schema.get("maxItems")
    if (
        not schema.is_int(max_items)
        or max_items < 1
        or (max_claims is not None and max_items != max_claims)
    ):
        errors.append(f"{prefix}.properties.claims.maxItems: debe coincidir con max_claims")
    min_items = claims_schema.get("minItems")
    if (
        not schema.is_int(min_items)
        or min_items < 0
        or (schema.is_int(max_items) and min_items > max_items)
    ):
        errors.append(f"{prefix}.properties.claims.minItems: entero entre 0 y maxItems")
    items = claims_schema.get("items")
    if not isinstance(items, dict):
        errors.append(f"{prefix}.properties.claims.items: debe ser un objeto JSON")
        return errors
    expected_claim = {"job_id", "field", "quote"}
    if items.get("type") != "object" or items.get("additionalProperties") is not False:
        errors.append(f"{prefix}.properties.claims.items: objeto cerrado obligatorio")
    item_properties = items.get("properties")
    if (
        _string_list_set(items.get("required")) != expected_claim
        or not isinstance(item_properties, dict)
        or set(item_properties) != expected_claim
    ):
        errors.append(
            f"{prefix}.properties.claims.items: campos job_id, field, quote obligatorios"
        )
        return errors
    errors.extend(
        _string_subschema_errors(
            item_properties.get("job_id"),
            f"{prefix}.properties.claims.items.job_id",
            reject_whitespace=True,
        )
    )
    field_schema = item_properties.get("field")
    if (
        not isinstance(field_schema, dict)
        or field_schema.get("type") != "string"
        or _string_list_set(field_schema.get("enum")) != set(ALLOWED_CLAIM_FIELDS)
    ):
        errors.append(
            f"{prefix}.properties.claims.items.field: string con enum de campos"
        )
    errors.extend(
        _string_subschema_errors(
            item_properties.get("quote"),
            f"{prefix}.properties.claims.items.quote",
        )
    )
    return errors


def _validate_contract_fields(
    payload: Mapping[str, Any],
    prompt: Mapping[str, Any],
    schema_payload: Mapping[str, Any],
    prompt_text: str,
    schema_text: str,
) -> list[str]:
    errors: list[str] = []
    prefix = CONTRACT_FILENAME
    allowed = set(CONTRACT_REQUIRED_KEYS)
    for key in CONTRACT_REQUIRED_KEYS:
        if key not in payload:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in allowed:
            errors.append(f"{prefix}.{key}: campo no permitido")

    def check_text(key: str, expected: str | None = None) -> None:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{prefix}.{key}: debe ser texto no vacío")
        elif expected is not None and value != expected:
            errors.append(f"{prefix}.{key}: debe ser '{expected}'")

    check_text("contract_version", CONTRACT_VERSION)
    check_text("prompt_version", PROMPT_VERSION)
    check_text("schema_version", SCHEMA_VERSION)
    check_text("prompt_file", PROMPT_FILENAME)
    check_text("schema_file", SCHEMA_FILENAME)
    check_text("model")
    check_text("ledger_source", DEFAULT_LEDGER_SOURCE)
    for key in ("endpoint_env", "api_key_env", "ledger_env"):
        value = payload.get(key)
        if not isinstance(value, str) or not _ENV_NAME_RE.match(value):
            errors.append(f"{prefix}.{key}: debe ser un nombre de variable de entorno")
    model = payload.get("model")
    if isinstance(model, str) and model.strip():
        try:
            ai_cost.prices_for(model)
        except ValueError:
            errors.append(f"{prefix}.model: modelo sin precio configurado")
    max_tokens = payload.get("max_tokens")
    if not schema.is_int(max_tokens) or not 1 <= max_tokens <= 2000:
        errors.append(f"{prefix}.max_tokens: entero entre 1 y 2000")
    timeout_s = payload.get("timeout_s")
    if not schema.is_number(timeout_s) or not 1 <= timeout_s <= 120:
        errors.append(f"{prefix}.timeout_s: número entre 1 y 120")
    max_claims = payload.get("max_claims")
    if not schema.is_int(max_claims) or not 1 <= max_claims <= MAX_CLAIMS_LIMIT:
        errors.append(f"{prefix}.max_claims: entero entre 1 y {MAX_CLAIMS_LIMIT}")
    cap_call = payload.get("cap_call_eur")
    if (
        not schema.is_number(cap_call)
        or cap_call <= 0
        or cap_call > MAX_CALL_CAP_EUR + 1e-12
    ):
        errors.append(f"{prefix}.cap_call_eur: número > 0 y <= {MAX_CALL_CAP_EUR}")
    cap_month = payload.get("cap_month_eur")
    if (
        not schema.is_number(cap_month)
        or cap_month <= 0
        or cap_month > MAX_MONTH_CAP_EUR + 1e-12
    ):
        errors.append(f"{prefix}.cap_month_eur: número > 0 y <= {MAX_MONTH_CAP_EUR}")
    usd_per_eur = payload.get("usd_per_eur")
    if not schema.is_number(usd_per_eur) or usd_per_eur <= 0:
        errors.append(f"{prefix}.usd_per_eur: número > 0")

    if prompt.get("prompt_version") != PROMPT_VERSION:
        errors.append(f"{PROMPT_FILENAME}: prompt_version debe ser '{PROMPT_VERSION}'")
    if prompt.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"{PROMPT_FILENAME}: schema_version debe ser '{SCHEMA_VERSION}'")
    if not str(prompt.get("system") or "").strip():
        errors.append(f"{PROMPT_FILENAME}: falta la sección system")
    user_template = str(prompt.get("user") or "")
    if not user_template.strip():
        errors.append(f"{PROMPT_FILENAME}: falta la sección user")
    for placeholder in PROMPT_PLACEHOLDERS:
        if "{{" + placeholder + "}}" not in user_template:
            errors.append(f"{PROMPT_FILENAME}: falta el marcador {{{{{placeholder}}}}}")
    for tag in (
        "<output_schema>",
        "</output_schema>",
        "<cv_query>",
        "</cv_query>",
        "<offers>",
        "</offers>",
    ):
        if tag not in user_template:
            errors.append(f"{PROMPT_FILENAME}: falta el delimitador {tag}")

    if schema_payload.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"{SCHEMA_FILENAME}: schema_version debe ser '{SCHEMA_VERSION}'")
    output_schema = schema_payload.get("output_schema")
    if not isinstance(output_schema, dict):
        errors.append(f"{SCHEMA_FILENAME}.output_schema: debe ser un objeto JSON")
    else:
        errors.extend(
            _output_schema_errors(
                output_schema, max_claims if schema.is_int(max_claims) else None
            )
        )

    if payload.get("prompt_hash") != _sha256_text(prompt_text):
        errors.append(f"{prefix}.prompt_hash: no coincide con {PROMPT_FILENAME}")
    if payload.get("schema_hash") != _sha256_text(schema_text):
        errors.append(f"{prefix}.schema_hash: no coincide con {SCHEMA_FILENAME}")
    return errors


def _collect_assets(config_dir: Path | str | None):
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    names = (CONTRACT_FILENAME, PROMPT_FILENAME, SCHEMA_FILENAME)
    missing = [name for name in names if not (base / name).is_file()]
    if missing:
        return None, [f"{name}: fichero obligatorio ausente" for name in missing]
    contract_text = _read_normalized_text(base / CONTRACT_FILENAME, CONTRACT_FILENAME)
    try:
        payload = contract.loads_strict(contract_text)
    except (ValueError, TypeError):
        raise LlmContractError(f"{CONTRACT_FILENAME}: JSON no válido") from None
    if not isinstance(payload, dict):
        raise LlmContractError(f"{CONTRACT_FILENAME}: debe ser un objeto JSON")
    schema_text = _read_normalized_text(base / SCHEMA_FILENAME, SCHEMA_FILENAME)
    try:
        schema_payload = contract.loads_strict(schema_text)
    except (ValueError, TypeError):
        raise LlmContractError(f"{SCHEMA_FILENAME}: JSON no válido") from None
    if not isinstance(schema_payload, dict):
        raise LlmContractError(f"{SCHEMA_FILENAME}: debe ser un objeto JSON")
    prompt_text = _read_normalized_text(base / PROMPT_FILENAME, PROMPT_FILENAME)
    prompt = _parse_prompt(prompt_text)
    errors = _validate_contract_fields(
        payload, prompt, schema_payload, prompt_text, schema_text
    )
    assets = {
        "contract": payload,
        "prompt": prompt,
        "schema_payload": schema_payload,
        "prompt_hash": _sha256_text(prompt_text),
        "schema_hash": _sha256_text(schema_text),
    }
    return assets, errors


def validate_llm_contract(config_dir: Path | str | None = None) -> list[str]:
    """Return contract findings; raises ``LlmContractError`` on unreadable JSON."""
    _assets, errors = _collect_assets(config_dir)
    return errors


def load_llm_contract(config_dir: Path | str | None = None) -> dict:
    """Load and validate the versioned LLM explanation contract."""
    assets, errors = _collect_assets(config_dir)
    if errors:
        raise LlmContractError("; ".join(errors))
    return assets["contract"]


def _load_assets(config_dir: Path | str | None = None) -> dict:
    assets, errors = _collect_assets(config_dir)
    if errors:
        raise LlmContractError("; ".join(errors))
    cfg = assets["contract"]
    assets["version_id"] = compute_version_id(
        cfg["prompt_version"],
        cfg["schema_version"],
        cfg["model"],
        assets["prompt_hash"],
        assets["schema_hash"],
    )
    assets["output_schema"] = assets["schema_payload"]["output_schema"]
    return assets


# --- Generic schema subset validation --------------------------------------
def _type_matches(instance: Any, expected: Any) -> bool:
    if isinstance(expected, list):
        return any(_type_matches(instance, item) for item in expected)
    if expected == "object":
        return isinstance(instance, dict)
    if expected == "array":
        return isinstance(instance, list)
    if expected == "string":
        return isinstance(instance, str)
    if expected == "integer":
        return schema.is_int(instance) or (
            isinstance(instance, float) and instance.is_integer()
        )
    if expected == "number":
        return schema.is_number(instance)
    if expected == "boolean":
        return isinstance(instance, bool)
    if expected == "null":
        return instance is None
    return True


def _validate_instance(instance: Any, node: Any, path: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(node, Mapping):
        return errors
    expected = node.get("type")
    if expected is not None and not _type_matches(instance, expected):
        return [f"{path}: tipo no permitido"]
    if "enum" in node:
        enum_values = node.get("enum")
        if not isinstance(enum_values, (list, tuple)) or instance not in enum_values:
            errors.append(f"{path}: valor fuera del enum")
            return errors
    if isinstance(instance, dict):
        properties = node.get("properties")
        if not isinstance(properties, Mapping):
            properties = {}
        required = node.get("required")
        if not isinstance(required, (list, tuple)):
            required = ()
        for key in required:
            if key not in instance:
                errors.append(f"{path}.{key}: campo obligatorio ausente")
        if node.get("additionalProperties") is False:
            for key in instance:
                if key not in properties:
                    errors.append(f"{path}: campo no permitido")
        for key, subschema in properties.items():
            if key in instance:
                errors.extend(
                    _validate_instance(instance[key], subschema, f"{path}.{key}")
                )
    elif isinstance(instance, list):
        min_items = node.get("minItems")
        max_items = node.get("maxItems")
        if schema.is_int(min_items) and len(instance) < min_items:
            errors.append(f"{path}: demasiados pocos elementos")
        if schema.is_int(max_items) and len(instance) > max_items:
            errors.append(f"{path}: demasiados elementos")
        items = node.get("items")
        if isinstance(items, Mapping):
            for index, item in enumerate(instance):
                errors.extend(_validate_instance(item, items, f"{path}[{index}]"))
    if isinstance(instance, str):
        min_length = node.get("minLength")
        max_length = node.get("maxLength")
        if schema.is_int(min_length) and len(instance) < min_length:
            errors.append(f"{path}: texto demasiado corto")
        if schema.is_int(max_length) and len(instance) > max_length:
            errors.append(f"{path}: texto demasiado largo")
        pattern = node.get("pattern")
        if isinstance(pattern, str):
            try:
                if not re.search(pattern, instance):
                    errors.append(f"{path}: formato no permitido")
            except re.error:
                errors.append(f"{path}: patrón inválido")
    if schema.is_number(instance):
        minimum = node.get("minimum")
        maximum = node.get("maximum")
        if schema.is_number(minimum) and instance < minimum:
            errors.append(f"{path}: valor por debajo del mínimo")
        if schema.is_number(maximum) and instance > maximum:
            errors.append(f"{path}: valor por encima del máximo")
    return errors


# --- Prompt payload building (redacted, concrete fields only) --------------
def _clip_text(text: str) -> str:
    cleaned = " ".join(str(text).replace("\x00", " ").split())
    return cleaned[:MAX_TEXT_LENGTH]


def _clean_evidence_text(text: str) -> str:
    """Redact PII, collapse whitespace and clip to the prompt text budget."""
    return _clip_text(extract.redact_pii(str(text)))


def _format_scalar(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value, ensure_ascii=False, allow_nan=False)
    return str(value)


def _offer_index_lookup(artifact: Any) -> dict:
    if not isinstance(artifact, Mapping):
        return {}
    model = artifact.get("model")
    source = model if isinstance(model, Mapping) else artifact
    index = source.get("offer_index")
    lookup: dict[str, Mapping[str, Any]] = {}
    if isinstance(index, list):
        for entry in index:
            if isinstance(entry, Mapping):
                job_id = entry.get("job_id")
                if isinstance(job_id, str) and job_id.strip():
                    lookup.setdefault(job_id.strip(), entry)
    return lookup


def _offer_fields(record: Mapping[str, Any], index_entry: Any) -> dict:
    fields: dict[str, str] = {}
    matched: list[str] = []
    for item in record.get("matched_skills") or []:
        if isinstance(item, Mapping):
            name = item.get("skill")
            if isinstance(name, str) and name.strip():
                matched.append(name.strip())
    if matched:
        text = _clean_evidence_text(", ".join(matched))
        if text:
            fields["matched_skills"] = text
    missing = [
        item.strip()
        for item in record.get("missing_skills") or []
        if isinstance(item, str) and item.strip()
    ]
    if missing:
        text = _clean_evidence_text(", ".join(missing))
        if text:
            fields["missing_skills"] = text
    salary = record.get("salary_range")
    if isinstance(salary, Mapping):
        status = salary.get("status")
        if status == "ok" and all(
            schema.is_number(salary.get(key))
            for key in ("min_eur", "max_eur", "median_eur")
        ):
            text = (
                f"{_format_scalar(salary['min_eur'])}-"
                f"{_format_scalar(salary['max_eur'])} EUR "
                f"(median={_format_scalar(salary['median_eur'])}, "
                f"n={_format_scalar(salary.get('n'))}, "
                f"coverage={_format_scalar(salary.get('coverage'))})"
            )
            cleaned = _clean_evidence_text(text)
            if cleaned:
                fields["salary_range"] = cleaned
        elif status == "abstained" and salary.get("reason"):
            text = (
                f"abstained (reason={_format_scalar(salary.get('reason'))}, "
                f"n={_format_scalar(salary.get('n'))}, "
                f"coverage={_format_scalar(salary.get('coverage'))})"
            )
            cleaned = _clean_evidence_text(text)
            if cleaned:
                fields["salary_range"] = cleaned
    if "score" in record and schema.is_number(record.get("score")):
        fields["score"] = _format_scalar(record["score"])
    if isinstance(index_entry, Mapping):
        for key in ("role_category", "seniority", "country", "work_mode", "employment_type"):
            value = index_entry.get(key)
            if isinstance(value, str) and value.strip():
                cleaned = _clean_evidence_text(value)
                if cleaned:
                    fields[key] = cleaned
    return fields


def build_evidence(report_payload: Any, artifact: Any = None) -> tuple[dict, list[str]]:
    """Build the quotable field map for the recovered offers of a report.

    Only recovered offers (``report.recommendations``) are included and only
    concrete public fields are quotable; no CV text, URLs or internal offer
    fields are used. Values are redacted, clipped and single line.
    """
    lookup = _offer_index_lookup(artifact)
    evidence: dict[str, dict] = {}
    recovered: list[str] = []
    recommendations = (
        report_payload.get("recommendations")
        if isinstance(report_payload, Mapping)
        else None
    )
    if not isinstance(recommendations, list):
        recommendations = []
    for record in recommendations:
        if not isinstance(record, Mapping):
            continue
        job_id = record.get("job_id")
        if not isinstance(job_id, str) or not job_id.strip():
            continue
        job_id = job_id.strip()
        if job_id not in evidence:
            recovered.append(job_id)
        evidence[job_id] = _offer_fields(record, lookup.get(job_id))
    return evidence, recovered


def _build_query_payload(query: Any) -> dict:
    if not isinstance(query, Mapping):
        return {
            "language": None,
            "skills": [],
            "years_experience": None,
            "preferences": None,
            "taxonomy_version": None,
        }
    skills: list[str] = []
    raw_skills = query.get("skills")
    if isinstance(raw_skills, list):
        for item in raw_skills:
            if isinstance(item, Mapping):
                name = item.get("skill")
                if isinstance(name, str) and name.strip():
                    cleaned = _clean_evidence_text(name.strip())
                    if cleaned:
                        skills.append(cleaned)
    preferences = None
    raw_preferences = query.get("preferences")
    if isinstance(raw_preferences, Mapping):
        prefs: dict[str, Any] = {}
        for key in ("country", "work_mode", "seniority"):
            value = raw_preferences.get(key)
            if isinstance(value, str) and value.strip():
                cleaned = _clean_evidence_text(value)
                if cleaned:
                    prefs[key] = cleaned
        min_salary = raw_preferences.get("min_salary_eur")
        if schema.is_number(min_salary):
            prefs["min_salary_eur"] = min_salary
        if prefs:
            preferences = prefs
    language = query.get("language")
    if language not in ("es", "en"):
        language = None
    years = query.get("years_experience")
    if not schema.is_number(years):
        years = None
    taxonomy_version = query.get("taxonomy_version")
    if isinstance(taxonomy_version, str) and taxonomy_version.strip():
        taxonomy_version = _clean_evidence_text(taxonomy_version)
    else:
        taxonomy_version = None
    return {
        "language": language,
        "skills": skills,
        "years_experience": years,
        "preferences": preferences,
        "taxonomy_version": taxonomy_version,
    }


def _build_offers_payload(
    report_payload: Any, evidence: Mapping[str, Mapping[str, str]], recovered: list[str]
) -> list[dict]:
    ranks: dict[str, Any] = {}
    recommendations = (
        report_payload.get("recommendations")
        if isinstance(report_payload, Mapping)
        else None
    )
    if isinstance(recommendations, list):
        for record in recommendations:
            if not isinstance(record, Mapping):
                continue
            job_id = record.get("job_id")
            if isinstance(job_id, str) and job_id.strip():
                ranks.setdefault(job_id.strip(), record.get("rank"))
    offers: list[dict] = []
    for job_id in recovered:
        fields = dict(evidence.get(job_id) or {})
        if not fields:
            continue
        offer: dict[str, Any] = {"job_id": job_id, "quotable_fields": fields}
        rank = ranks.get(job_id)
        if schema.is_int(rank):
            offer["rank"] = rank
        offers.append(offer)
    return offers


def _escape_delimiters(text: str) -> str:
    result = text.replace("\x00", " ")
    for tag, escaped in _DELIMITERS:
        result = result.replace(tag, escaped)
    return result


def _render_messages(
    prompt: Mapping[str, Any],
    schema_json: str,
    query_json: str,
    offers_json: str,
) -> list[dict]:
    values = {
        "output_schema_json": _escape_delimiters(schema_json),
        "cv_query_json": _escape_delimiters(query_json),
        "offers_json": _escape_delimiters(offers_json),
    }

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise LlmPromptError(f"marcador de prompt desconocido: {key}")
        return values[key]

    user = _PLACEHOLDER_RE.sub(replace, str(prompt.get("user") or ""))
    return [
        {"role": "system", "content": str(prompt.get("system") or "")},
        {"role": "user", "content": user},
    ]


# --- Transport --------------------------------------------------------------
class _HttpTransport:
    """Minimal optional HTTP JSON transport (endpoint/key from env vars)."""

    def __init__(self, endpoint: str, api_key: str):
        self._endpoint = endpoint
        self._api_key = api_key

    def __repr__(self) -> str:  # never expose key or endpoint
        return "<HttpLlmTransport>"

    def __call__(
        self,
        messages: list[dict],
        *,
        schema: Mapping[str, Any] | None = None,
        max_tokens: int = 400,
        timeout_s: float = 20,
    ) -> dict:
        import urllib.request  # lazy: no network imports unless a call happens

        body: dict[str, Any] = {
            "messages": messages,
            "max_tokens": int(max_tokens),
            "temperature": 0,
        }
        if isinstance(schema, Mapping):
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": EXPLANATION_VERSION,
                    "strict": True,
                    "schema": dict(schema),
                },
            }
        request = urllib.request.Request(
            self._endpoint,
            data=contract.canonical_json_bytes(body),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + self._api_key,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=float(timeout_s)) as response:
                raw = response.read().decode("utf-8")
        except Exception as exc:
            raise LlmTransportError(
                f"error de transporte LLM ({type(exc).__name__})"
            ) from None
        try:
            return contract.loads_strict(raw)
        except (ValueError, TypeError):
            raise LlmTransportError("respuesta HTTP del LLM no válida") from None


def resolve_transport(
    contract_config: Mapping[str, Any] | None = None,
    config_dir: Path | str | None = None,
):
    """Return the HTTP transport or raise a clear error if env vars are missing."""
    cfg = (
        contract_config
        if isinstance(contract_config, Mapping)
        else load_llm_contract(config_dir)
    )
    endpoint_name = str(cfg.get("endpoint_env") or "CV_RECOMMENDER_LLM_ENDPOINT")
    api_key_name = str(cfg.get("api_key_env") or "CV_RECOMMENDER_LLM_API_KEY")
    endpoint = os.environ.get(endpoint_name, "").strip()
    api_key = os.environ.get(api_key_name, "").strip()
    missing = []
    if not endpoint:
        missing.append(endpoint_name)
    if not api_key:
        missing.append(api_key_name)
    if missing:
        raise LlmConfigError(
            "transporte LLM no configurado: faltan variables de entorno "
            + ", ".join(missing)
        )
    return _HttpTransport(endpoint, api_key)


def resolve_ledger_path(
    contract_config: Mapping[str, Any] | None = None,
    config_dir: Path | str | None = None,
) -> Path:
    """Resolve the local ledger path (env override, default user profile)."""
    cfg = (
        contract_config
        if isinstance(contract_config, Mapping)
        else load_llm_contract(config_dir)
    )
    env_name = str(cfg.get("ledger_env") or "CV_RECOMMENDER_LLM_LEDGER")
    raw = os.environ.get(env_name, "").strip()
    if raw:
        return Path(raw).expanduser()
    return Path.home().joinpath(*DEFAULT_LEDGER_RELATIVE)


# --- Local JSON cost ledger (shared monthly cap semantics) ------------------
def _validate_ledger_document(payload: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["debe ser un objeto JSON"]
    if payload.get("ledger_version") != LEDGER_VERSION or not schema.is_int(
        payload.get("ledger_version")
    ):
        errors.append("ledger_version debe ser 1")
    entries = payload.get("entries")
    if not isinstance(entries, list):
        errors.append("entries debe ser una lista")
        return errors
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"entries[{index}]: debe ser un objeto JSON")
            continue
        source = entry.get("source")
        if not isinstance(source, str) or not source.strip():
            errors.append(f"entries[{index}].source: obligatorio")
        started = entry.get("started_at")
        if not isinstance(started, str) or _as_utc(started) is None:
            errors.append(f"entries[{index}].started_at: marca ISO UTC obligatoria")
        cost = entry.get("cost_estimate_eur")
        if not schema.is_number(cost) or cost < 0:
            errors.append(f"entries[{index}].cost_estimate_eur: número >= 0 obligatorio")
    return errors


def load_ledger(path: Path | str) -> dict:
    """Load the local JSON ledger; a missing file is an empty ledger."""
    ledger_path = Path(path)
    if not ledger_path.exists():
        return {"ledger_version": LEDGER_VERSION, "entries": []}
    try:
        raw = ledger_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise LlmLedgerError("el registro de coste LLM no es UTF-8 válido") from None
    except OSError:
        raise LlmLedgerError("no se pudo leer el registro de coste LLM") from None
    try:
        payload = contract.loads_strict(raw)
    except (ValueError, TypeError):
        raise LlmLedgerError("el registro de coste LLM no es JSON válido") from None
    errors = _validate_ledger_document(payload)
    if errors:
        raise LlmLedgerError("el registro de coste LLM no cumple el formato")
    return payload


def append_ledger_entry(path: Path | str, entry: Mapping[str, Any]) -> None:
    """Append one cost entry to the local ledger using canonical JSON."""
    ledger_path = Path(path)
    document = load_ledger(ledger_path)
    document["entries"].append(dict(entry))
    errors = _validate_ledger_document(document)
    if errors:
        raise LlmLedgerError("entrada de coste LLM inválida")
    data = contract.canonical_json_bytes(document) + b"\n"
    try:
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_bytes(data)
    except OSError:
        raise LlmLedgerError("no se pudo escribir el registro de coste LLM") from None


def month_to_date_eur(entries: Any, now: Any = None, month_of: Any = None) -> float:
    """Sum estimated cost of ledger entries started in the same UTC month.

    Uses the shared ``ai_extraction.cost.month_to_date_eur`` semantics so the
    013 and 017 layers share one cap: all sources in the UTC month count.
    Accepts a list of entries, a ledger document or a ledger path.
    """
    rows = entries
    if isinstance(entries, (str, Path)):
        rows = load_ledger(entries)["entries"]
    elif isinstance(entries, Mapping) and "entries" in entries:
        rows = entries["entries"]
    return ai_cost.month_to_date_eur(rows, now=now, month_of=month_of)


# --- Time, response normalisation and safety checks -------------------------
def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _as_utc(value: Any) -> dt.datetime | None:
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


def _format_timestamp(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _round_cost(value: Any) -> float:
    try:
        return round(float(value), 8)
    except (TypeError, ValueError):
        return 0.0


def _extract_response(raw: Any) -> tuple[str, Mapping[str, Any]]:
    if isinstance(raw, str):
        return raw, {}
    if isinstance(raw, Mapping):
        usage = raw.get("usage")
        if not isinstance(usage, Mapping):
            usage = {}
        choices = raw.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, Mapping):
                message = first.get("message")
                if isinstance(message, Mapping):
                    content = message.get("content")
                    return (content if isinstance(content, str) else ""), usage
        content = raw.get("content")
        if isinstance(content, str):
            return content, usage
        return "", usage
    return "", {}


def _usage_tokens(
    usage: Mapping[str, Any], prompt_chars: int, content_chars: int
) -> tuple[int, int]:
    def pick(keys: tuple[str, ...]) -> int | None:
        for key in keys:
            value = usage.get(key) if isinstance(usage, Mapping) else None
            if schema.is_int(value) and value >= 0:
                return int(value)
        return None

    input_tokens = pick(("input_tokens", "prompt_tokens"))
    output_tokens = pick(("output_tokens", "completion_tokens"))
    if input_tokens is None:
        input_tokens = ai_cost.estimate_tokens(prompt_chars)
    if output_tokens is None:
        output_tokens = ai_cost.estimate_tokens(content_chars)
    return int(input_tokens), int(output_tokens)


def _iter_strings(node: Any):
    if isinstance(node, Mapping):
        for item in node.values():
            yield from _iter_strings(item)
    elif isinstance(node, (list, tuple)):
        for item in node:
            yield from _iter_strings(item)
    elif isinstance(node, str):
        yield node


def _scan_model_payload(parsed: Any) -> bool:
    """Return True when the model output has forbidden keys/values or PII."""
    if features.scan_forbidden_content(parsed):
        return True
    for value in _iter_strings(parsed):
        if extract.redact_pii(value) != value:
            return True
    return False


def _normalize_match_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text))
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.lower().split())


def _quote_grounded(quote: str, field_value: str) -> bool:
    if not isinstance(quote, str) or not isinstance(field_value, str):
        return False
    if quote in field_value:
        return True
    normalized_quote = _normalize_match_text(quote)
    if not normalized_quote:
        return False
    return normalized_quote in _normalize_match_text(field_value)


def _model_abstained_reason(reason: Any) -> str:
    """Combine the abstention code with the sanitized model reason (clipped)."""
    detail = " ".join(str(reason or "").split())
    if not detail:
        return "model_abstained"
    prefix = "model_abstained: "
    available = MAX_TEXT_LENGTH - len(prefix)
    if len(detail) > available:
        detail = detail[:available].rstrip()
    return prefix + detail if detail else "model_abstained"


# --- Public explanation flow ------------------------------------------------
def explain_report(
    report_payload: Any,
    query: Any,
    artifact: Any = None,
    *,
    transport: Any = None,
    ledger_path: Path | str | None = None,
    now_fn: Any = None,
    config_dir: Path | str | None = None,
) -> dict:
    """Build a governed, grounded explanation record for a recommendation report.

    Never invents explanation text: returns ``status`` ``ok`` with verified
    citations, ``abstained`` (no call or model abstention/empty response) or
    ``rejected`` (model output not grounded/safe). Only real transport calls
    are charged and appended to the local ledger; if writing the ledger fails
    after a paid call, the result is kept with ``ledger_status="write_failed"``
    and its cost is preserved in the record. Raises ``LlmError`` subclasses for
    contract/config errors and for an unreadable ledger before any call.
    """
    assets = _load_assets(config_dir)
    cfg = assets["contract"]
    version_id = assets["version_id"]
    moment = _as_utc(now_fn() if now_fn is not None else _utc_now())
    if moment is None:
        moment = _as_utc(_utc_now())
    timestamp = _format_timestamp(moment)
    target_ledger = (
        Path(ledger_path) if ledger_path is not None else resolve_ledger_path(cfg)
    )

    def finish(
        status: str,
        reason: str | None = None,
        citations: list[dict] | None = None,
        *,
        called: bool = False,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_eur: float = 0.0,
    ) -> dict:
        record = {
            "explanation_version": EXPLANATION_VERSION,
            "status": status,
            "reason": reason,
            "called": bool(called),
            "citations": [dict(item) for item in (citations or [])],
            "model": cfg["model"],
            "prompt_version": cfg["prompt_version"],
            "schema_version": cfg["schema_version"],
            "version_id": version_id,
            "prompt_hash": assets["prompt_hash"],
            "schema_hash": assets["schema_hash"],
            "input_tokens": int(input_tokens),
            "output_tokens": int(output_tokens),
            "cost_estimate_eur": _round_cost(cost_eur),
            "ledger_status": "not_called",
            "generated_at": timestamp,
        }
        if called:
            entry = {
                "source": cfg["ledger_source"],
                "started_at": timestamp,
                "cost_estimate_eur": record["cost_estimate_eur"],
                "contract_version": EXPLANATION_VERSION,
                "prompt_version": cfg["prompt_version"],
                "schema_version": cfg["schema_version"],
                "model": cfg["model"],
                "version_id": version_id,
                "status": status,
                "citations_count": len(record["citations"]),
                "input_tokens": int(input_tokens),
                "output_tokens": int(output_tokens),
            }
            if reason:
                entry["reason"] = reason
            try:
                append_ledger_entry(target_ledger, entry)
            except LlmLedgerError:
                # The call was already paid for: keep the explanation/record
                # (with cost) and report the ledger write failure instead of
                # hiding the result.
                record["ledger_status"] = "write_failed"
            else:
                record["ledger_status"] = "recorded"
        return record

    if not isinstance(report_payload, Mapping):
        return finish("abstained", "no_recommendations")
    if report_payload.get("abstained") is True:
        return finish("abstained", "retrieval_abstained")
    recommendations = report_payload.get("recommendations")
    if not isinstance(recommendations, list) or not recommendations:
        return finish("abstained", "no_recommendations")
    query_payload = _build_query_payload(query)
    if not query_payload["skills"]:
        return finish("abstained", "no_cv_skills")
    evidence, recovered = build_evidence(report_payload, artifact)
    if not recovered:
        return finish("abstained", "no_recommendations")
    if not any(evidence.get(job_id) for job_id in recovered):
        return finish("abstained", "insufficient_evidence")
    offers_payload = _build_offers_payload(report_payload, evidence, recovered)
    try:
        findings = features.scan_forbidden_content(
            query_payload
        ) + features.scan_forbidden_content(offers_payload)
        if findings:
            raise LlmPromptError("contenido no permitido en el prompt")
        query_json = contract.canonical_json_bytes(query_payload).decode("utf-8")
        offers_json = contract.canonical_json_bytes(offers_payload).decode("utf-8")
        schema_json = contract.canonical_json_bytes(assets["output_schema"]).decode(
            "utf-8"
        )
        messages = _render_messages(
            assets["prompt"], schema_json, query_json, offers_json
        )
    except (LlmPromptError, ValueError, TypeError):
        return finish("abstained", "prompt_not_safe")

    prompt_chars = sum(len(message["content"]) for message in messages)
    estimated_input = ai_cost.estimate_tokens(prompt_chars)
    estimated_output = int(cfg["max_tokens"])
    estimated_cost = ai_cost.unit_cost_eur(
        estimated_input, estimated_output, cfg["model"], cfg["usd_per_eur"]
    )
    if estimated_cost > float(cfg["cap_call_eur"]) + 1e-12:
        return finish("abstained", "cap_call_exceeded")
    ledger_document = load_ledger(target_ledger)
    spent = month_to_date_eur(ledger_document["entries"], now=moment)
    if spent + estimated_cost > float(cfg["cap_month_eur"]) + 1e-12:
        return finish("abstained", "cap_month_exhausted")
    if transport is None:
        transport = resolve_transport(cfg)

    try:
        raw_response = transport(
            messages,
            schema=assets["output_schema"],
            max_tokens=int(cfg["max_tokens"]),
            timeout_s=float(cfg["timeout_s"]),
        )
    except Exception:
        cost = ai_cost.unit_cost_eur(
            estimated_input, 0, cfg["model"], cfg["usd_per_eur"]
        )
        return finish(
            "abstained",
            "transport_error",
            called=True,
            input_tokens=estimated_input,
            output_tokens=0,
            cost_eur=cost,
        )

    content, usage = _extract_response(raw_response)
    input_tokens, output_tokens = _usage_tokens(usage, prompt_chars, len(content))
    cost = ai_cost.unit_cost_eur(
        input_tokens, output_tokens, cfg["model"], cfg["usd_per_eur"]
    )
    call_kwargs = {
        "called": True,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_eur": cost,
    }
    if not content.strip():
        return finish("abstained", "empty_response", **call_kwargs)
    try:
        parsed = contract.loads_strict(content)
    except (ValueError, TypeError):
        return finish("rejected", "invalid_output", **call_kwargs)
    if not isinstance(parsed, dict):
        return finish("rejected", "invalid_output", **call_kwargs)
    if _scan_model_payload(parsed):
        return finish("rejected", "forbidden_content", **call_kwargs)
    try:
        schema_errors = _validate_instance(parsed, assets["output_schema"], "output")
    except Exception:
        schema_errors = ["output: validación no concluyente"]
    if schema_errors:
        return finish("rejected", "invalid_output", **call_kwargs)
    status = parsed.get("status")
    reason = parsed.get("reason")
    claims = parsed.get("claims")
    if status not in ("ok", "abstained"):
        return finish("rejected", "invalid_output", **call_kwargs)
    if not isinstance(claims, list):
        return finish("rejected", "invalid_output", **call_kwargs)
    if status == "abstained":
        if claims:
            return finish("rejected", "invalid_output", **call_kwargs)
        if not isinstance(reason, str) or not reason.strip():
            return finish("rejected", "invalid_output", **call_kwargs)
        return finish(
            "abstained", _model_abstained_reason(reason), **call_kwargs
        )
    if reason is not None:
        return finish("rejected", "invalid_output", **call_kwargs)
    if not claims:
        return finish("rejected", "invalid_output", **call_kwargs)
    citations: list[dict] = []
    for claim in claims:
        if not isinstance(claim, Mapping):
            return finish("rejected", "invalid_output", **call_kwargs)
        job_id = claim.get("job_id")
        field = claim.get("field")
        quote = claim.get("quote")
        if not (
            isinstance(job_id, str)
            and isinstance(field, str)
            and isinstance(quote, str)
        ):
            return finish("rejected", "invalid_output", **call_kwargs)
        if job_id not in evidence:
            return finish("rejected", "offer_not_retrieved", **call_kwargs)
        field_value = (evidence.get(job_id) or {}).get(field)
        if field_value is None:
            return finish("rejected", "field_not_allowed", **call_kwargs)
        if not quote.strip():
            return finish("rejected", "invalid_output", **call_kwargs)
        if not _quote_grounded(quote, field_value):
            return finish("rejected", "citation_not_grounded", **call_kwargs)
        citations.append({"job_id": job_id, "field": field, "quote": quote})
    return finish("ok", None, citations, **call_kwargs)


def format_explanation_text(record: Mapping[str, Any]) -> str:
    """Render a user-facing Spanish summary of an explanation record."""
    status = record.get("status")
    label = {"ok": "válida", "abstained": "abstención", "rejected": "rechazo"}.get(
        status, str(status)
    )
    parts = [
        f"estado={label}",
        f"version_id={record.get('version_id')}",
        f"modelo={record.get('model')}",
        f"prompt_version={record.get('prompt_version')}",
        f"schema_version={record.get('schema_version')}",
        f"coste_estimado_eur={_format_scalar(record.get('cost_estimate_eur'))}",
        f"llamada={'sí' if record.get('called') else 'no'}",
    ]
    if record.get("reason"):
        parts.append(f"motivo={record.get('reason')}")
    if record.get("ledger_status") == "write_failed":
        parts.append("registro_ledger=fallido")
    lines = ["Explicación LLM (opcional): " + "; ".join(parts)]
    if status == "ok":
        for citation in record.get("citations") or []:
            lines.append(
                f"  - {citation['job_id']} · {citation['field']}: "
                f"\"{citation['quote']}\""
            )
    return "\n".join(lines)


def ledger_warning_text(record: Mapping[str, Any]) -> str | None:
    """Spanish warning when a paid call could not be written to the ledger."""
    if not isinstance(record, Mapping) or record.get("ledger_status") != "write_failed":
        return None
    return (
        "Aviso: no se pudo escribir el registro de coste LLM; "
        "el coste estimado de la llamada queda en la salida "
        f"({_format_scalar(record.get('cost_estimate_eur'))} EUR)."
    )
