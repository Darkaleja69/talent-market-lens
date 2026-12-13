"""Validation of extraction contract v1: schema, evidence, enums and PII.

This is a deliberately small JSON Schema subset (object, array, string, integer,
number, boolean, null and unions; properties, required, additionalProperties,
enum, items, minimum, maximum, minLength, maxLength, pattern). Evidence must be
a normalized substring of the description, at most 120 characters, and neither
values nor evidence may contain email addresses or phone numbers.

PII is scanned on the **raw** extraction before normalization, so a contact
cannot hide in a value that normalization would rewrite or drop (for example
``currency``). JSON with duplicate keys or non-finite numbers is rejected.

Proper names are not detected: reliable name detection is ``[NO VERIFICADO]``.
"""
from __future__ import annotations

import json
import math
import re
import unicodedata

from ai_extraction import contract, normalize

EVIDENCE_MAX_CHARS = 120
REASON_MAX_CHARS = 240

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_PATTERNS = (
    re.compile(r"\+\d{1,3}(?:[\s.\-]?\(?\d{1,4}\)?){2,5}"),
    re.compile(r"(?<![\d.])\d{3}[\s.\-]\d{3}[\s.\-]\d{3}(?![\d.])"),
    re.compile(r"(?<![\d.])\d{9}(?![\d.])"),
)
_SAFE_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,40}$")


def _reject_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError("duplicate JSON key")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value):
    raise ValueError(f"non-finite number not allowed: {value}")


def loads_strict(text):
    """Load JSON rejecting duplicate keys and ``NaN``/``Infinity`` literals."""
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_constant,
    )


def normalize_text(value):
    """Lowercase, accent-free, whitespace-collapsed text for evidence matching."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.lower().split())


def _clean(value):
    if value is None:
        return None
    text = " ".join(str(value).replace("\x00", " ").split())
    return text or None


def _safe_key(key):
    return key if isinstance(key, str) and _SAFE_KEY_RE.match(key) else "[redacted]"


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _type_matches(value, expected):
    if isinstance(expected, list):
        return any(_type_matches(value, item) for item in expected)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return (isinstance(value, int) and not isinstance(value, bool)) or (
            isinstance(value, float) and value.is_integer()
        )
    if expected == "number":
        return _is_number(value)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def _type_name(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def validate_schema(instance, schema, path="root"):
    """Return a list of human-readable schema violations (empty when valid)."""
    errors = []
    expected = schema.get("type")
    if expected is not None and not _type_matches(instance, expected):
        return [f"{path}: expected {expected}, got {_type_name(instance)}"]
    if "enum" in schema and instance not in schema["enum"]:
        # Do not echo the value: it may contain personal data (email/phone).
        errors.append(f"{path}: value is not in the enum")
        return errors
    if isinstance(instance, dict):
        properties = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}.{key}: missing required field")
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in properties:
                    errors.append(f"{path}.{_safe_key(key)}: field not allowed")
        for key, subschema in properties.items():
            if key in instance:
                errors.extend(validate_schema(instance[key], subschema, f"{path}.{key}"))
    elif isinstance(instance, list):
        if "items" in schema:
            for index, item in enumerate(instance):
                errors.extend(validate_schema(item, schema["items"], f"{path}[{index}]"))
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']} characters")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']} characters")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            errors.append(f"{path}: does not match the required pattern")
    if _is_number(instance):
        if not math.isfinite(instance):
            errors.append(f"{path}: number must be finite")
            return errors
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")
    return errors


def evidence_in_description(evidence, description):
    """True when the evidence is a normalized substring of the description."""
    if description is None:
        return True
    return normalize_text(evidence) in normalize_text(description)


def find_pii(value):
    """Return the PII types found in a string (``email``/``phone``), without echoing it."""
    text = str(value or "")
    found = []
    if _EMAIL_RE.search(text):
        found.append("email")
    spans = []
    for pattern in _PHONE_PATTERNS:
        for match in pattern.finditer(text):
            digits = re.sub(r"\D", "", match.group())
            if not 9 <= len(digits) <= 15:
                continue
            if any(start < match.end() and match.start() < end for start, end in spans):
                continue
            spans.append((match.start(), match.end()))
    if spans:
        found.append("phone")
    return found


def _scan_pii(instance, path, errors):
    if isinstance(instance, dict):
        for key, value in instance.items():
            _scan_pii(value, f"{path}.{_safe_key(key)}", errors)
    elif isinstance(instance, list):
        for index, value in enumerate(instance):
            _scan_pii(value, f"{path}[{index}]", errors)
    elif isinstance(instance, str):
        for pii_type in find_pii(instance):
            errors.append({"path": path, "error": f"pii_{pii_type}"})


def _has_salary_amount(block):
    amounts = normalize.parse_amounts(block.get("raw")) if block.get("raw") else []
    return bool(amounts) or block.get("min") is not None or block.get("max") is not None


def _is_abstained(field, block):
    if field == "seniority":
        return block.get("v") == "Unknown"
    if field == "years":
        return block.get("min") is None and block.get("max") is None
    if field == "education":
        return block.get("level") == "unknown" and not block.get("field")
    if field == "contract":
        return block.get("type") == "unknown" and block.get("schedule") == "unknown"
    if field == "ai_usage":
        return block.get("type") == "unknown" and block.get("uses") is None
    if field == "salary_mentioned":
        return block.get("mentioned") is False and not _has_salary_amount(block)
    return False


def _requires_reason(field, block, abstained):
    if abstained:
        return True
    if field == "contract":
        # A partial abstention is still an unknown value: type or schedule.
        return block.get("type") == "unknown" or block.get("schedule") == "unknown"
    if field == "ai_usage":
        return block.get("type") == "unknown" or block.get("uses") is None
    if field == "salary_mentioned":
        return block.get("period") == "unknown"
    return False


def _check_value_evidence(path, block, description, errors, invalid_paths):
    evidence = _clean(block.get("e"))
    if evidence is None:
        errors.append({"path": path, "error": "missing_evidence"})
        invalid_paths.add(path)
        return
    if len(evidence) > EVIDENCE_MAX_CHARS:
        errors.append({"path": path, "error": "evidence_too_long"})
        invalid_paths.add(path)
        return
    if not evidence_in_description(evidence, description):
        errors.append({"path": path, "error": "evidence_not_in_description"})
        invalid_paths.add(path)


def _check_abstention_reason(path, block, errors):
    if not _clean(block.get("r")):
        errors.append({"path": path, "error": "missing_reason"})


def validate_extraction(extraction, description=None, schema=None):
    """Validate one extraction and return its status, errors and value counters.

    Status is ``ok`` when at least one value is accepted, ``abstained`` when the
    extraction is schema-valid but has no accepted values, and ``invalid`` when
    any schema, evidence, reason, enum or PII rule fails. A reason is required
    when the block is abstained and also for a partial abstention
    (``contract.type``/``schedule`` unknown, ``ai_usage.type`` unknown or
    ``uses`` null, ``salary_mentioned.period`` unknown).
    """
    result = {
        "status": "invalid",
        "schema_valid": False,
        "errors": [],
        "value_count": 0,
        "invalid_value_count": 0,
        "abstained_fields": [],
        "normalized": {},
        "evidence_check": "structural" if description is None else "substring",
    }
    errors = result["errors"]
    if isinstance(extraction, str):
        try:
            extraction = loads_strict(extraction)
        except ValueError as exc:
            errors.append({"path": "root", "error": f"invalid_json: {exc}"})
            return result
    if not isinstance(extraction, dict):
        errors.append({"path": "root", "error": "invalid_json: expected an object"})
        return result

    # Raw first: normalization must not be able to rewrite PII out of the output.
    _scan_pii(extraction, "root", errors)

    schema = schema or contract.load_schema()
    schema_errors = validate_schema(extraction, schema)
    if schema_errors:
        errors.extend({"path": error.split(":", 1)[0], "error": error} for error in schema_errors)
        return result

    result["schema_valid"] = True
    normalized = normalize.normalize_extraction(extraction)
    result["normalized"] = normalized

    value_paths = set()
    invalid_paths = set()
    for field in ("seniority", "years", "education", "contract", "ai_usage", "salary_mentioned"):
        block = normalized[field]
        path = field
        abstained = _is_abstained(field, block)
        if abstained:
            result["abstained_fields"].append(path)
        if _requires_reason(field, block, abstained):
            _check_abstention_reason(path, block, errors)
        if abstained:
            continue
        value_paths.add(path)
        _check_value_evidence(path, block, description, errors, invalid_paths)
        if field == "years" and block["min"] is not None and block["max"] is not None:
            if block["min"] > block["max"]:
                errors.append({"path": path, "error": "years_range_inverted"})
        if field == "salary_mentioned":
            if block["mentioned"]:
                if not _has_salary_amount(block):
                    errors.append({"path": path, "error": "salary_without_amount"})
            elif _has_salary_amount(block):
                errors.append({"path": path, "error": "salary_amount_without_mention"})
            if block["min"] is not None and block["max"] is not None and block["min"] > block["max"]:
                errors.append({"path": path, "error": "salary_range_inverted"})

    for field in ("certifications", "languages", "skills", "benefits"):
        items = normalized[field]
        if not items:
            result["abstained_fields"].append(field)
        for index, item in enumerate(items):
            path = f"{field}[{index}]"
            value_paths.add(path)
            _check_value_evidence(path, item, description, errors, invalid_paths)

    result["value_count"] = len(value_paths)
    result["invalid_value_count"] = len(invalid_paths & value_paths)
    if errors:
        result["status"] = "invalid"
    elif not value_paths:
        result["status"] = "abstained"
    else:
        result["status"] = "ok"
    return result


def summarize(results):
    """Aggregate validation results for a JSONL report."""
    counts = {"ok": 0, "abstained": 0, "invalid": 0}
    values = 0
    invalid_values = 0
    errors = []
    for item in results:
        counts[item["status"]] += 1
        values += item["value_count"]
        invalid_values += item["invalid_value_count"]
        for error in item["errors"]:
            errors.append(error)
    return {
        "total": len(results),
        "counts": counts,
        "values": values,
        "invalid_values": invalid_values,
        "errors": errors,
    }
