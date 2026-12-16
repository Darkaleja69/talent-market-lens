"""Validation of extraction contract v1: schema, evidence, enums and PII.

This is a deliberately small JSON Schema subset (object, array, string, integer,
number, boolean, null and unions; properties, required, additionalProperties,
enum, items, minimum, maximum, minLength, maxLength, pattern). Evidence must be
a normalized substring of the description, at most 120 characters, and neither
values nor evidence may contain email addresses or phone numbers.

PII is scanned on the **raw** extraction before normalization, so a contact
cannot hide in a value that normalization would rewrite or drop (for example
``currency``). JSON with duplicate keys or non-finite numbers is rejected.

Contract schedule semantics (T-02b, 2026-12-15): ``contract.schedule`` defaults to
``full_time`` when it is ``unknown`` before normalization. A block with
``type=unknown`` and only that default schedule is treated as an abstention (it
still requires ``r`` because of the unknown type and does not count as an
extracted value); a declared type with the default schedule requires evidence
for the type; an explicit ``full_time``/``part_time``/``reduced`` schedule always
requires evidence.

Proper names are not detected: reliable name detection is ``[NO VERIFICADO]``.
"""
from __future__ import annotations

import copy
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


def _normalize_with_map(value):
    """Normalize text and keep the original index of every normalized char.

    Whitespace runs collapse to one space mapped to the first whitespace char;
    accents are removed; case is folded. The mapping lets a normalized match be
    cut back into the original description without retyping or normalizing it.
    """
    text = str(value or "")
    chars = []
    index_map = []
    pending_space = None
    for index, char in enumerate(text):
        if char.isspace():
            if pending_space is None:
                pending_space = index
            continue
        if chars and pending_space is not None:
            chars.append(" ")
            index_map.append(pending_space)
        pending_space = None
        for decomposed in unicodedata.normalize("NFKD", char):
            if unicodedata.combining(decomposed):
                continue
            for lower in decomposed.lower():
                chars.append(lower)
                index_map.append(index)
    return "".join(chars), index_map


def normalize_text(value):
    """Lowercase, accent-free, whitespace-collapsed text for evidence matching."""
    return _normalize_with_map(value)[0]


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


def redact_pii(value):
    """Return ``value`` with emails and phones replaced by ``[redacted]``."""
    text = str(value or "")
    if not text:
        return text
    spans = []
    for match in _EMAIL_RE.finditer(text):
        spans.append((match.start(), match.end()))
    for pattern in _PHONE_PATTERNS:
        for match in pattern.finditer(text):
            digits = re.sub(r"\D", "", match.group())
            if 9 <= len(digits) <= 15:
                spans.append((match.start(), match.end()))
    if not spans:
        return text
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    parts = []
    cursor = 0
    for start, end in merged:
        parts.append(text[cursor:start])
        parts.append("[redacted]")
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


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


def _is_word_char(char):
    return char.isalnum() or char == "_"


def _last_whitespace(text, start, end):
    for index in range(end - 1, start - 1, -1):
        if text[index].isspace():
            return index
    return -1


def _find_alias_matches(text, alias):
    """Word-bounded occurrences of a normalized alias in normalized text."""
    normalized_alias = normalize_text(alias)
    if not normalized_alias:
        return []
    pattern = re.compile(r"(?<!\w)" + re.escape(normalized_alias) + r"(?!\w)")
    return [(match.start(), match.end()) for match in pattern.finditer(text)]


def _fragment_supports(fragment, supported):
    text = normalize_text(fragment)
    return any(_find_alias_matches(text, alias) for alias in supported)


def _trim_candidate(
    description, start, end, value_start, value_end, max_chars, supported
):
    start = max(0, min(start, value_start))
    end = min(len(description), max(end, value_end), start + max_chars)
    cut = _last_whitespace(description, max(value_end, start), end)
    if cut > max(value_end, start):
        end = cut
    while start < end and description[start].isspace():
        start += 1
    while end > start and description[end - 1].isspace():
        end -= 1
    if start > value_start or end < value_end:
        return None
    fragment = description[start:end]
    if not fragment or len(fragment) > max_chars:
        return None
    if not _fragment_supports(fragment, supported):
        return None
    return fragment


def _window_around_value(
    description, index_map, value_start_norm, value_end_norm, max_chars, supported
):
    """Return (fragment, pii_types) with a safe exact window around the value."""
    value_start = index_map[value_start_norm]
    value_end = index_map[value_end_norm - 1] + 1
    first_start = max(0, value_start - 20)
    if (
        first_start > 0
        and first_start < value_start
        and _is_word_char(description[first_start - 1])
        and _is_word_char(description[first_start])
    ):
        previous_space = _last_whitespace(description, 0, value_start)
        first_start = previous_space + 1 if previous_space != -1 else value_start
    candidates = (
        (first_start, min(len(description), first_start + max_chars)),
        (value_start, min(len(description), value_start + max_chars)),
        (value_start, value_end),
    )
    pii_types = set()
    for start, end in candidates:
        fragment = _trim_candidate(
            description,
            start,
            end,
            value_start,
            value_end,
            max_chars,
            supported,
        )
        if fragment is None:
            continue
        types = find_pii(fragment)
        if types:
            pii_types.update(types)
            continue
        return fragment, sorted(pii_types)
    return None, sorted(pii_types)


def _prefix_window(description, evidence_start, evidence_end, max_chars):
    start = evidence_start
    end = min(evidence_end, start + max_chars)
    if end < evidence_end:
        cut = _last_whitespace(description, start, end)
        if cut > start:
            end = cut
    while start < end and description[start].isspace():
        start += 1
    while end > start and description[end - 1].isspace():
        end -= 1
    fragment = description[start:end]
    if not fragment or len(fragment) > max_chars:
        return None
    if find_pii(fragment):
        return None
    return fragment


def _first_value_match(text, supported):
    matches = []
    for alias in supported:
        matches.extend(_find_alias_matches(text, alias))
    if not matches:
        return None
    return min(matches, key=lambda match: (match[0], -(match[1] - match[0])))


def _number_text(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _supported_texts_for_block(field, block):
    if field == "seniority":
        return normalize.aliases_for("seniority", block.get("v")), False
    if field == "years":
        return [
            _number_text(block[key]) for key in ("min", "max") if block.get(key) is not None
        ], False
    if field == "education":
        texts = normalize.aliases_for("education_level", block.get("level"))
        field_text = block.get("field")
        if isinstance(field_text, str) and field_text.strip():
            texts.append(field_text)
        return texts, True
    if field == "contract":
        return normalize.aliases_for(
            "contract_type", block.get("type")
        ) + normalize.aliases_for("contract_schedule", block.get("schedule")), False
    if field == "ai_usage":
        return normalize.aliases_for("ai_usage_type", block.get("type")), False
    if field == "salary_mentioned":
        texts = []
        raw = block.get("raw")
        if isinstance(raw, str) and raw.strip():
            texts.append(raw)
        currency = block.get("currency")
        if isinstance(currency, str) and currency.strip():
            texts.append(currency)
        texts.extend(normalize.aliases_for("salary_period", block.get("period")))
        for key in ("min", "max"):
            if block.get(key) is not None:
                texts.append(_number_text(block[key]))
        return texts, True
    return [], False


def _supported_texts_for_item(field, item):
    if field == "certifications":
        name = item.get("name")
        return ([name] if isinstance(name, str) and name.strip() else []), False
    if field == "languages":
        return normalize.aliases_for("language", item.get("name")), False
    if field == "skills":
        return normalize.aliases_for("skill", item.get("name")), False
    if field == "benefits":
        return normalize.aliases_for("benefit", item.get("name")), False
    return [], False


def _has_evidence(extraction):
    for field in ("seniority", "years", "education", "contract", "ai_usage", "salary_mentioned"):
        block = extraction.get(field)
        if isinstance(block, dict) and isinstance(block.get("e"), str):
            if block["e"].strip():
                return True
    for field in ("certifications", "languages", "skills", "benefits"):
        items = extraction.get(field)
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict) and isinstance(item.get("e"), str):
                    if item["e"].strip():
                        return True
    return False


def repair_evidence(
    extraction, description, max_chars=EVIDENCE_MAX_CHARS, errors=None
):
    """Repair paraphrased or over-long evidence with an exact description quote.

    Deliberate RF-2 extension approved for T-02: when ``e`` is not a normalized
    substring of the description or exceeds ``max_chars`` and the supported
    value appears in the description, ``e`` is replaced by an exact window of
    the description containing that value. If the value does not appear (for
    example seniority only in the title), no repair is made and the original
    evidence is left for the validator to reject; the title is never used.

    Order in ``validate_extraction``: raw PII scan -> this repair -> repaired PII
    scan -> JSON Schema -> evidence/reason/PII validation.

    For each evidence ``e``:
    1. If it is a normalized substring of the description and ``len(e) <=
       max_chars``, it is left untouched.
    2. If it is not a substring or is longer than ``max_chars``, the supported
       value (skill/certification/language name or alias, enum alias, or free
       text) is searched in the whole description.
    3. If the value appears, ``e`` becomes an exact ``description[start:end]``
       window of at most ``max_chars`` containing the value
       (``start = max(0, value_start - 20)``, ``end = min(len, start + 120)``,
       trimmed at a word boundary). The stored text is never normalized,
       paraphrased or retyped.
    4. Candidate windows are checked for PII. If the 20-character context has a
       contact, a safe window starting at the value (or the exact value) is
       tried; the row is still marked ``pii_email``/``pii_phone`` because the
       source context contained PII and ``validate_extraction`` will reject it.
       If no safe window exists, the original evidence is kept. PII is never
       stored in the repaired evidence.
    5. If the value does not appear (for example seniority only in the title),
       the original evidence is kept so the validator rejects it. The title is
       never used.
    6. Free text without a concrete value is only truncated to a prefix when the
       original evidence is a real description substring; otherwise it is kept
       and rejected. This applies to both scalar blocks and array items, even
       when the item value has no alias in the description.
    """
    if not isinstance(extraction, dict) or not isinstance(description, str):
        return extraction
    if not description.strip() or not _has_evidence(extraction):
        return extraction
    description_norm, index_map = _normalize_with_map(description)
    if not description_norm:
        return extraction
    repaired = copy.deepcopy(extraction)

    def add_pii(path, pii_types):
        if errors is not None:
            for pii_type in pii_types:
                errors.append({"path": path, "error": f"pii_{pii_type}"})

    fields = ("seniority", "years", "education", "contract", "ai_usage", "salary_mentioned")
    for field in fields:
        block = repaired.get(field)
        if not isinstance(block, dict):
            continue
        evidence = block.get("e")
        if not isinstance(evidence, str) or not evidence.strip():
            continue
        evidence_norm = normalize_text(evidence)
        is_substring = bool(evidence_norm) and evidence_norm in description_norm
        if is_substring and len(evidence) <= max_chars:
            continue
        supported, _ = _supported_texts_for_block(field, block)
        match = _first_value_match(description_norm, supported)
        if match is not None:
            fragment, pii_types = _window_around_value(
                description,
                index_map,
                match[0],
                match[1],
                max_chars,
                supported,
            )
            if fragment is not None:
                block["e"] = fragment
            add_pii(field, pii_types)
            continue
        if len(evidence) > max_chars and is_substring:
            position = description_norm.find(evidence_norm)
            evidence_start = index_map[position]
            evidence_end = index_map[position + len(evidence_norm) - 1] + 1
            fragment = _prefix_window(
                description, evidence_start, evidence_end, max_chars
            )
            if fragment is not None:
                block["e"] = fragment
    for field in ("certifications", "languages", "skills", "benefits"):
        items = repaired.get(field)
        if not isinstance(items, list):
            continue
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            evidence = item.get("e")
            if not isinstance(evidence, str) or not evidence.strip():
                continue
            evidence_norm = normalize_text(evidence)
            is_substring = bool(evidence_norm) and evidence_norm in description_norm
            if is_substring and len(evidence) <= max_chars:
                continue
            supported, _ = _supported_texts_for_item(field, item)
            match = _first_value_match(description_norm, supported)
            if match is not None:
                fragment, pii_types = _window_around_value(
                    description,
                    index_map,
                    match[0],
                    match[1],
                    max_chars,
                    supported,
                )
                if fragment is not None:
                    item["e"] = fragment
                add_pii(f"{field}[{index}]", pii_types)
                continue
            if len(evidence) > max_chars and is_substring:
                position = description_norm.find(evidence_norm)
                evidence_start = index_map[position]
                evidence_end = index_map[position + len(evidence_norm) - 1] + 1
                fragment = _prefix_window(
                    description, evidence_start, evidence_end, max_chars
                )
                if fragment is not None:
                    item["e"] = fragment
    return repaired


# Backward-compatible name: the repair now covers paraphrases as well as length.
repair_evidence_lengths = repair_evidence


def _has_salary_amount(block):
    amounts = normalize.parse_amounts(block.get("raw")) if block.get("raw") else []
    return bool(amounts) or block.get("min") is not None or block.get("max") is not None


def _is_abstained(field, block, contract_schedule_default=False):
    if field == "seniority":
        return block.get("v") == "Unknown"
    if field == "years":
        return block.get("min") is None and block.get("max") is None
    if field == "education":
        return block.get("level") == "unknown" and not block.get("field")
    if field == "contract":
        if block.get("type") != "unknown":
            return False
        # The default full_time schedule is not a declared value: with an
        # unknown type the whole block is still an abstention.
        return bool(contract_schedule_default) or block.get("schedule") == "unknown"
    if field == "ai_usage":
        return block.get("type") == "unknown" and block.get("uses") is None
    if field == "salary_mentioned":
        return block.get("mentioned") is False and not _has_salary_amount(block)
    return False


def _requires_reason(field, block, abstained):
    if abstained:
        return True
    if field == "contract":
        # Schedule always normalizes to full_time; only an unknown type needs r.
        return block.get("type") == "unknown"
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


def _has_pii_errors(errors):
    return any(str(error.get("error", "")).startswith("pii_") for error in errors)


def _dedupe_errors(errors):
    seen = set()
    unique = []
    for error in errors:
        key = (error.get("path"), error.get("error"))
        if key not in seen:
            seen.add(key)
            unique.append(error)
    errors[:] = unique


def _normalize_error_path(path):
    if not isinstance(path, str):
        return ""
    if path.startswith("root."):
        return path[len("root."):]
    return "" if path == "root" else path


def validate_extraction(extraction, description=None, schema=None):
    """Validate one extraction and return its status, errors and value counters.

    Status is ``ok`` when at least one value is accepted, ``abstained`` when the
    extraction is schema-valid but has no accepted values, and ``invalid`` when
    any schema, evidence, reason, enum or PII rule fails. A reason is required
    when the block is abstained and also for a partial abstention
    (``contract.type`` unknown, ``ai_usage.type`` unknown or ``uses`` null,
    ``salary_mentioned.period`` unknown). ``contract.schedule`` defaults to
    ``full_time`` after normalization; a ``type=unknown`` block with only that
    default is treated as an abstention, while a declared type or an explicit
    schedule requires evidence.
    """
    result = {
        "status": "invalid",
        "schema_valid": False,
        "errors": [],
        "value_count": 0,
        "invalid_value_count": 0,
        "accepted_value_count": 0,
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
    if _has_pii_errors(errors):
        _dedupe_errors(errors)
        return result

    extraction = repair_evidence(extraction, description, errors=errors)
    # PII in a repaired window must never reach the schema, the normalized
    # result or a report.
    _scan_pii(extraction, "root", errors)
    _dedupe_errors(errors)
    if _has_pii_errors(errors):
        return result

    schema = schema or contract.load_schema()
    schema_errors = validate_schema(extraction, schema)
    if schema_errors:
        errors.extend({"path": error.split(":", 1)[0], "error": error} for error in schema_errors)
        return result

    result["schema_valid"] = True
    raw_contract = extraction.get("contract")
    raw_schedule = (
        normalize.normalize_contract_schedule(raw_contract.get("schedule"))
        if isinstance(raw_contract, dict)
        else "unknown"
    )
    contract_schedule_default = raw_schedule == "unknown"
    normalized = normalize.normalize_extraction(extraction)
    result["normalized"] = normalized

    value_paths = set()
    invalid_paths = set()
    for field in ("seniority", "years", "education", "contract", "ai_usage", "salary_mentioned"):
        block = normalized[field]
        path = field
        abstained = _is_abstained(
            field,
            block,
            contract_schedule_default=(
                contract_schedule_default if field == "contract" else False
            ),
        )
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
    error_paths = [_normalize_error_path(error.get("path")) for error in errors]
    accepted_paths = {
        path
        for path in value_paths
        if not any(
            error_path == path
            or error_path.startswith(path + ".")
            or error_path.startswith(path + "[")
            for error_path in error_paths
        )
    }
    result["accepted_value_count"] = len(accepted_paths)
    _dedupe_errors(errors)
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
    accepted_values = 0
    errors = []
    for item in results:
        counts[item["status"]] += 1
        values += item["value_count"]
        invalid_values += item["invalid_value_count"]
        accepted_values += item.get("accepted_value_count", 0)
        for error in item["errors"]:
            errors.append(error)
    return {
        "total": len(results),
        "counts": counts,
        "values": values,
        "invalid_values": invalid_values,
        "accepted_values": accepted_values,
        "errors": errors,
    }
