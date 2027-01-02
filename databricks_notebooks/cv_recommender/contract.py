"""Versioned contract for the public recommender artifact and its metadata.

All checks are pure and offline: JSON parsing rejects duplicate keys and
non-finite numbers, the artifact follows a strict allowlist, forbidden keys
and content are rejected and the canonical SHA-256 hash and size budget are
verified. Error messages are human-readable and never echo sensitive values.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path

from cv_recommender import schema

PACKAGE_DIR = Path(__file__).resolve().parent
CONFIG_FILENAME = "contract_v1.json"
CONFIG_RELATIVE_PATH = Path("config") / CONFIG_FILENAME
DEFAULT_CONFIG_DIR = PACKAGE_DIR

REQUIRED_CONFIG_KEYS = (
    "schema_version",
    "ops_table",
    "versioned_artifact_path",
    "versioned_meta_path",
    "public_artifact_path",
    "limits",
    "model_version_pattern",
    "gate_statuses",
    "artifact_allowlist",
    "artifact_required",
    "model_allowlist",
    "model_required",
    "meta_allowlist",
    "meta_required",
    "forbidden_keys",
    "forbidden_key_prefixes",
    "vocabulary_key_exemptions",
    "value_patterns",
    "required_rfs",
)
REQUIRED_LIMIT_KEYS = (
    "artifact_max_bytes",
    "meta_max_bytes",
    "max_text_length",
    "max_vocab_label_length",
)
OFFER_INDEX_ALLOWED = (
    "job_id",
    "role_category",
    "seniority",
    "country",
    "work_mode",
    "employment_type",
    "salary_min_eur",
    "salary_max_eur",
    "posted_date",
    "skill_ids",
)
# Maps whose keys are canonical skill names declared in model.skill_vocab.
VOCABULARY_MAP_PATHS = frozenset(
    {
        "model.skill_aliases",
        "model.bm25.idf",
        "model.bm25.doc_freq",
    }
)
# Declared hex fields whose numeric PII patterns must not flag hex runs.
_HEX_VALUE_FIELDS = frozenset({"content_sha256", "artifact_sha256", "git_commit"})
_HEX_VALUE_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
# Bounded scanner exemption declared in ``field_value_exemptions``: only the
# structured ``phone_digits`` pattern may be exempted and only when the value is
# exactly nine digits (e.g. a numeric job_id). Any other pattern (email,
# phone_intl, phone_grouped, URL...) still applies to the exempted field.
_EXEMPTIBLE_VALUE_PATTERNS = frozenset({"phone_digits"})
# Only structured job identifiers may declare the bounded exemption; other
# fields (e.g. phone, note, address) can never be exempted.
_EXEMPTIBLE_FIELD_NAMES = frozenset({"job_id"})
_PHONE_DIGITS_VALUE_RE = re.compile(r"^\d{9}$")


# --- Strict JSON and canonical hashing -------------------------------------
def _reject_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError("clave JSON duplicada")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value):
    raise ValueError(f"valor numérico no finito no permitido: {value}")


def loads_strict(text):
    """Parse JSON rejecting duplicate keys and NaN/Infinity literals."""
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_constant,
    )


def config_path(config_dir):
    base = Path(config_dir)
    if base.is_file():
        return base
    return base / CONFIG_RELATIVE_PATH


def load_config(config_dir):
    """Load the versioned contract configuration from a package directory."""
    path = config_path(config_dir)
    payload = loads_strict(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path.name} debe ser un objeto JSON")
    return payload


def canonical_json_bytes(payload):
    """Canonical UTF-8 JSON bytes (sorted keys, no spaces, no NaN)."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def content_hash(artifact):
    """SHA-256 of the canonical artifact excluding content_sha256 and trained_at."""
    payload = {
        key: value
        for key, value in artifact.items()
        if key not in ("content_sha256", "trained_at")
    }
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def config_summary(config):
    limits = config.get("limits") if isinstance(config.get("limits"), dict) else {}
    return {
        "schema_version": config.get("schema_version"),
        "ops_table": config.get("ops_table"),
        "versioned_artifact_path": config.get("versioned_artifact_path"),
        "versioned_meta_path": config.get("versioned_meta_path"),
        "public_artifact_path": config.get("public_artifact_path"),
        "artifact_max_bytes": limits.get("artifact_max_bytes"),
        "meta_max_bytes": limits.get("meta_max_bytes"),
        "model_version_pattern": config.get("model_version_pattern"),
        "required_rfs": list(config.get("required_rfs", [])),
    }


# --- Configuration validation ----------------------------------------------
def _string_list_errors(value, path):
    if not isinstance(value, list) or not value or not all(
        isinstance(item, str) and item for item in value
    ):
        return [f"{path}: debe ser una lista de cadenas no vacía"]
    return []


def validate_config(config):
    """Validate the versioned configuration file and return findings."""
    if not isinstance(config, dict):
        return ["config/contract_v1.json: debe ser un objeto JSON"]
    errors = []
    prefix = "config/contract_v1.json"
    for key in REQUIRED_CONFIG_KEYS:
        if key not in config:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    if "schema_version" in config and (
        not schema.is_int(config["schema_version"])
        or config["schema_version"] != schema.SCHEMA_VERSION
    ):
        errors.append(f"{prefix}.schema_version: debe ser el entero {schema.SCHEMA_VERSION}")
    for key in (
        "ops_table",
        "versioned_artifact_path",
        "versioned_meta_path",
        "public_artifact_path",
    ):
        if key in config:
            errors.extend(schema.check_string(config[key], f"{prefix}.{key}"))
    limits = config.get("limits")
    if "limits" in config:
        if not isinstance(limits, dict):
            errors.append(f"{prefix}.limits: debe ser un objeto JSON")
        else:
            for key in REQUIRED_LIMIT_KEYS:
                if key not in limits:
                    errors.append(f"{prefix}.limits.{key}: campo obligatorio ausente")
                elif not schema.is_int(limits[key]) or limits[key] <= 0:
                    errors.append(f"{prefix}.limits.{key}: debe ser un entero > 0")
    if "model_version_pattern" in config:
        pattern = config["model_version_pattern"]
        if not isinstance(pattern, str) or not pattern:
            errors.append(f"{prefix}.model_version_pattern: debe ser una expresión regular")
        else:
            try:
                re.compile(pattern)
            except re.error:
                errors.append(f"{prefix}.model_version_pattern: expresión regular no válida")
    if "gate_statuses" in config:
        errors.extend(_string_list_errors(config["gate_statuses"], f"{prefix}.gate_statuses"))
    if "forbidden_keys" in config:
        keys = config["forbidden_keys"]
        if not isinstance(keys, list) or not keys or not all(
            isinstance(key, str) and key and key == key.lower() for key in keys
        ):
            errors.append(f"{prefix}.forbidden_keys: debe ser una lista de claves en minúsculas")
    if "forbidden_key_prefixes" in config:
        prefixes = config["forbidden_key_prefixes"]
        if not isinstance(prefixes, list) or not all(
            isinstance(item, str) and item and item == item.lower() for item in prefixes
        ):
            errors.append(
                f"{prefix}.forbidden_key_prefixes: debe ser una lista de prefijos en minúsculas"
            )
    if "vocabulary_key_exemptions" in config:
        exemptions = config["vocabulary_key_exemptions"]
        if not isinstance(exemptions, list) or not all(
            isinstance(item, str) and item and item == item.lower() for item in exemptions
        ):
            errors.append(
                f"{prefix}.vocabulary_key_exemptions: "
                "debe ser una lista de tokens en minúsculas"
            )
    if "field_value_exemptions" in config:
        exemptions = config["field_value_exemptions"]
        pattern_names = set()
        if isinstance(config.get("value_patterns"), list):
            for item in config["value_patterns"]:
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    pattern_names.add(item["name"])
        if not isinstance(exemptions, dict):
            errors.append(
                f"{prefix}.field_value_exemptions: debe ser un objeto JSON"
            )
        else:
            for field_name, patterns in exemptions.items():
                field_path = f"{prefix}.field_value_exemptions"
                if not isinstance(field_name, str) or not field_name.strip():
                    errors.append(
                        f"{field_path}: los campos deben ser cadenas no vacías"
                    )
                    continue
                if "\n" in field_name or "\r" in field_name:
                    errors.append(
                        f"{field_path}.{field_name}: el campo no puede contener saltos de línea"
                    )
                    continue
                if field_name not in _EXEMPTIBLE_FIELD_NAMES:
                    errors.append(
                        f"{field_path}.{field_name}: campo no permitido en "
                        "field_value_exemptions (solo "
                        + ", ".join(sorted(_EXEMPTIBLE_FIELD_NAMES))
                        + ")"
                    )
                    continue
                if not isinstance(patterns, list) or not patterns:
                    errors.append(
                        f"{field_path}.{field_name}: debe ser una lista de patrones no vacía"
                    )
                    continue
                for index, pattern_name in enumerate(patterns):
                    pattern_path = f"{field_path}.{field_name}[{index}]"
                    if not isinstance(pattern_name, str) or not pattern_name:
                        errors.append(
                            f"{pattern_path}: debe ser un nombre de patrón no vacío"
                        )
                        continue
                    if pattern_name not in pattern_names:
                        errors.append(
                            f"{pattern_path}: patrón desconocido ({pattern_name})"
                        )
                    elif pattern_name not in _EXEMPTIBLE_VALUE_PATTERNS:
                        errors.append(
                            f"{pattern_path}: el patrón '{pattern_name}' no se puede eximir"
                        )
    forbidden_keys = config.get("forbidden_keys")
    forbidden_set = (
        {key.lower() for key in forbidden_keys if isinstance(key, str)}
        if isinstance(forbidden_keys, list)
        else set()
    )
    forbidden_prefixes = config.get("forbidden_key_prefixes")
    prefixes_tuple = (
        tuple(item.lower() for item in forbidden_prefixes if isinstance(item, str))
        if isinstance(forbidden_prefixes, list)
        else ()
    )
    for allow_key, required_key in (
        ("artifact_allowlist", "artifact_required"),
        ("model_allowlist", "model_required"),
        ("meta_allowlist", "meta_required"),
    ):
        if allow_key in config:
            errors.extend(_string_list_errors(config[allow_key], f"{prefix}.{allow_key}"))
        if required_key in config:
            errors.extend(_string_list_errors(config[required_key], f"{prefix}.{required_key}"))
        allowlist = config.get(allow_key)
        required = config.get(required_key)
        if isinstance(allowlist, list) and isinstance(required, list):
            missing = sorted(set(required) - set(allowlist))
            if missing:
                errors.append(
                    f"{prefix}.{required_key}: no está contenido en {allow_key} "
                    f"({', '.join(str(item) for item in missing)})"
                )
            for key in allowlist:
                if not isinstance(key, str):
                    continue
                lower = key.lower()
                if lower in forbidden_set or any(lower.startswith(item) for item in prefixes_tuple):
                    errors.append(f"{prefix}.{allow_key}: la clave '{key}' está en la denylist")
    value_patterns = config.get("value_patterns")
    if "value_patterns" in config:
        if not isinstance(value_patterns, list) or not value_patterns:
            errors.append(f"{prefix}.value_patterns: debe ser una lista no vacía")
        else:
            for index, item in enumerate(value_patterns):
                item_path = f"{prefix}.value_patterns[{index}]"
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("name"), str)
                    or not item.get("name")
                    or not isinstance(item.get("regex"), str)
                    or not item.get("regex")
                ):
                    errors.append(f"{item_path}: debe declarar name y regex")
                    continue
                try:
                    re.compile(item["regex"])
                except re.error:
                    errors.append(f"{item_path}.regex: expresión regular no válida")
    if "required_rfs" in config:
        rfs = config["required_rfs"]
        if not isinstance(rfs, list) or not rfs or not all(
            isinstance(rf, str) and re.match(r"^RF-\d+$", rf) for rf in rfs
        ):
            errors.append(f"{prefix}.required_rfs: debe ser una lista de RF-<número>")
        elif len(set(rfs)) != len(rfs):
            errors.append(f"{prefix}.required_rfs: no puede tener duplicados")
    return errors


def _limit(config, key, default):
    limits = config.get("limits") if isinstance(config, dict) else None
    if isinstance(limits, dict) and schema.is_int(limits.get(key)):
        return limits[key]
    return default


def _compiled_value_patterns(config):
    compiled = []
    for item in config.get("value_patterns", []) if isinstance(config, dict) else []:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        regex = item.get("regex")
        if not isinstance(name, str) or not isinstance(regex, str):
            continue
        try:
            compiled.append((name, re.compile(regex), bool(item.get("numeric_only"))))
        except re.error:
            continue
    return compiled


# --- Denylist and content scanning -----------------------------------------
def _join(path, name):
    return f"{path}.{name}" if path else str(name)


def _vocabulary_names(document):
    """Return the case-sensitive canonical skill names declared in model.skill_vocab."""
    if not isinstance(document, dict):
        return frozenset()
    model = document.get("model")
    if not isinstance(model, dict):
        return frozenset()
    vocab = model.get("skill_vocab")
    if not isinstance(vocab, list):
        return frozenset()
    return frozenset(
        item["name"]
        for item in vocab
        if isinstance(item, dict) and isinstance(item.get("name"), str) and item["name"]
    )


def _scan_document(document, config, errors, vocab_names=()):
    """Reject forbidden/unsafe keys and text values at every level.

    Keys are scanned with the same length/newline/pattern rules as values, and
    vocabulary-indexed maps accept exact canonical skill names listed in
    ``vocabulary_key_exemptions`` (e.g. the catalog skill ``SAS``).
    """
    forbidden_keys = config.get("forbidden_keys", []) if isinstance(config, dict) else []
    forbidden = {key.lower() for key in forbidden_keys if isinstance(key, str)}
    raw_prefixes = config.get("forbidden_key_prefixes", []) if isinstance(config, dict) else []
    prefixes = tuple(item.lower() for item in raw_prefixes if isinstance(item, str))
    raw_exemptions = (
        config.get("vocabulary_key_exemptions", []) if isinstance(config, dict) else []
    )
    exemptions = {item.lower() for item in raw_exemptions if isinstance(item, str)}
    field_exemptions = field_value_exemptions(config)
    max_length = _limit(config, "max_text_length", 120)
    compiled = _compiled_value_patterns(config)
    canonical_names = frozenset(vocab_names)

    def visit_key(key, key_path, in_vocab_map):
        lower = key.lower()
        is_forbidden = lower in forbidden or any(
            lower.startswith(item) for item in prefixes
        )
        if is_forbidden and not (
            in_vocab_map and key in canonical_names and lower in exemptions
        ):
            errors.append(f"{key_path}: clave prohibida por la denylist")
        if "\n" in key or "\r" in key:
            errors.append(f"{key_path}: la clave contiene saltos de línea")
        if len(key) > max_length:
            errors.append(f"{key_path}: la clave supera {max_length} caracteres")
        for name, pattern, _numeric_only in compiled:
            if pattern.search(key):
                errors.append(f"{key_path}: la clave contiene un patrón prohibido ({name})")
                break

    def visit_value(value, path, key_name):
        if "\n" in value or "\r" in value:
            errors.append(f"{path}: el valor contiene saltos de línea")
        if len(value) > max_length:
            errors.append(f"{path}: el valor supera {max_length} caracteres")
        declared_hex = key_name in _HEX_VALUE_FIELDS and bool(_HEX_VALUE_RE.match(value))
        for name, pattern, numeric_only in compiled:
            if numeric_only and declared_hex:
                continue
            if value_pattern_exempt(field_exemptions, key_name, name, value):
                continue
            if pattern.search(value):
                errors.append(f"{path}: el valor contiene un patrón prohibido ({name})")
                break

    def visit(node, path, key_name=None):
        if isinstance(node, dict):
            in_vocab_map = path in VOCABULARY_MAP_PATHS
            for key, value in node.items():
                if not isinstance(key, str):
                    errors.append(f"{path or 'raíz'}: clave no textual no permitida")
                    visit(value, _join(path, "<clave>"))
                    continue
                key_path = _join(path, key)
                visit_key(key, key_path, in_vocab_map)
                visit(value, key_path, key)
        elif isinstance(node, list):
            for index, item in enumerate(node):
                visit(item, f"{path}[{index}]")
        elif isinstance(node, str):
            visit_value(node, path or "valor", key_name)

    visit(document, "")


# --- Dates and versions ----------------------------------------------------
def _today_date(today):
    if today is None:
        return dt.date.today()
    if isinstance(today, dt.datetime):
        return today.date()
    if isinstance(today, dt.date):
        return today
    if isinstance(today, str):
        return dt.date.fromisoformat(today)
    raise ValueError("today debe ser un date o una fecha ISO")


def _date_errors(value, path, today):
    errors = schema.check_date(value, path)
    if not errors and isinstance(value, str):
        if dt.date.fromisoformat(value) > today:
            errors.append(f"{path}: no puede ser posterior a {today.isoformat()}")
    return errors


def _model_version_errors(value, path, config):
    if not isinstance(value, str) or not value:
        return [f"{path}: debe ser una cadena no vacía"]
    pattern = config.get("model_version_pattern") if isinstance(config, dict) else None
    try:
        compiled = re.compile(pattern) if isinstance(pattern, str) else schema.MODEL_VERSION_RE
    except re.error:
        compiled = schema.MODEL_VERSION_RE
    if not compiled.fullmatch(value):
        return [f"{path}: no cumple el formato versionado esperado vYYYYMMDD-xxxxxxxx"]
    return []


def field_value_exemptions(config):
    """Return ``{exact_field_name: frozenset(pattern_names)}`` from config."""
    raw = (
        config.get("field_value_exemptions", {})
        if isinstance(config, dict)
        else {}
    )
    if not isinstance(raw, dict):
        return {}
    result = {}
    for field_name, patterns in raw.items():
        if (
            isinstance(field_name, str)
            and field_name in _EXEMPTIBLE_FIELD_NAMES
            and isinstance(patterns, (list, tuple))
        ):
            names = frozenset(
                item for item in patterns if isinstance(item, str) and item
            )
            if names:
                result[field_name] = names
    return result


def value_pattern_exempt(exemptions, key_name, pattern_name, value):
    """Whether ``pattern_name`` is exempted for this exact field and value.

    Bounded by design: the field name must match exactly (case-sensitive), be
    in the ``job_id`` allowlist, the pattern must be the configured
    ``phone_digits`` pattern and the value must be exactly nine digits
    (``^\\d{9}$``). Every other pattern and field stays under the scanner.
    """
    if not isinstance(key_name, str) or key_name not in exemptions:
        return False
    if pattern_name not in exemptions[key_name]:
        return False
    if pattern_name not in _EXEMPTIBLE_VALUE_PATTERNS:
        return False
    return bool(_PHONE_DIGITS_VALUE_RE.fullmatch(value))


def _label_errors(value, path, config, errors):
    max_length = _limit(config, "max_vocab_label_length", 80)
    errors.extend(schema.check_single_line(value, path, max_length=max_length))


# --- Model payload structure ------------------------------------------------
def _check_skill_vocab(value, config, errors):
    path = "model.skill_vocab"
    if not isinstance(value, list):
        errors.append(f"{path}: debe ser una lista")
        return
    for index, item in enumerate(value):
        item_path = f"{path}[{index}]"
        errors.extend(schema.check_object(item, item_path, ("id", "name", "category")))
        if not isinstance(item, dict):
            continue
        if "id" in item:
            item_id = item["id"]
            if not (
                (schema.is_int(item_id) and item_id >= 0)
                or (isinstance(item_id, str) and item_id.strip())
            ):
                errors.append(
                    f"{item_path}.id: debe ser un entero >= 0 o una cadena no vacía"
                )
        for key in ("name", "category"):
            if key in item:
                _label_errors(item[key], f"{item_path}.{key}", config, errors)


def _check_skill_aliases(value, config, errors):
    path = "model.skill_aliases"
    if not isinstance(value, dict):
        errors.append(f"{path}: debe ser un objeto JSON")
        return
    for canonical, aliases in value.items():
        canonical_path = _join(path, canonical) if isinstance(canonical, str) else path
        _label_errors(canonical, canonical_path, config, errors)
        if not isinstance(aliases, list):
            errors.append(f"{canonical_path}: los alias deben ser una lista")
            continue
        for index, alias in enumerate(aliases):
            _label_errors(alias, f"{canonical_path}[{index}]", config, errors)


def _check_vocab_list(value, path, config, errors):
    if not isinstance(value, list):
        errors.append(f"{path}: debe ser una lista")
        return
    for index, item in enumerate(value):
        _label_errors(item, f"{path}[{index}]", config, errors)


def _check_embeddings(value, artifact, config, errors):
    path = "model.embeddings"
    if not isinstance(value, dict):
        errors.append(f"{path}: debe ser un objeto JSON")
        return
    for key in value:
        if key not in ("skill", "role"):
            errors.append(f"{path}.{key}: subclave no permitida en embeddings")
    dim = artifact.get("embedding_dim") if isinstance(artifact, dict) else None
    valid_dim = schema.is_int(dim) and dim > 0
    for key in ("skill", "role"):
        if key not in value:
            errors.append(f"{path}.{key}: falta la subclave obligatoria")
            continue
        vectors = value[key]
        if not isinstance(vectors, list):
            errors.append(f"{path}.{key}: debe ser una lista de vectores")
            continue
        for vector_index, vector in enumerate(vectors):
            vector_path = f"{path}.{key}[{vector_index}]"
            if not isinstance(vector, list):
                errors.append(f"{vector_path}: cada vector debe ser una lista de enteros")
                continue
            if valid_dim and len(vector) != dim:
                errors.append(f"{vector_path}: la dimensión no coincide con embedding_dim")
            for component_index, component in enumerate(vector):
                if not schema.is_int(component):
                    errors.append(f"{vector_path}[{component_index}]: debe ser un entero")


def _check_bm25(value, config, errors):
    path = "model.bm25"
    if not isinstance(value, dict):
        errors.append(f"{path}: debe ser un objeto JSON")
        return
    required = ("idf", "doc_freq", "avg_len", "k1", "b")
    for key in required:
        if key not in value:
            errors.append(f"{path}.{key}: falta la subclave obligatoria")
    for key in value:
        if key not in required:
            errors.append(f"{path}.{key}: subclave no permitida en bm25")
    for key in ("idf", "doc_freq"):
        if key not in value:
            continue
        mapping = value[key]
        mapping_path = f"{path}.{key}"
        if not isinstance(mapping, dict):
            errors.append(f"{mapping_path}: debe ser un objeto numérico indexado por token")
            continue
        for token, number in mapping.items():
            token_path = _join(mapping_path, token)
            _label_errors(token, token_path, config, errors)
            errors.extend(
                schema.check_number(
                    number,
                    token_path,
                    minimum=0 if key == "doc_freq" else None,
                )
            )
    for key in ("avg_len", "k1", "b"):
        if key in value:
            errors.extend(schema.check_number(value[key], f"{path}.{key}"))


def _check_numeric_tree(node, path, errors):
    if not isinstance(node, dict) or not node:
        errors.append(f"{path}: debe ser un objeto numérico no vacío")
        return
    for key, value in node.items():
        key_path = _join(path, key)
        if isinstance(value, dict):
            _check_numeric_tree(value, key_path, errors)
        else:
            errors.extend(schema.check_number(value, key_path))


def _check_ranking_weights(value, errors):
    path = "model.ranking_weights"
    if not isinstance(value, dict):
        errors.append(f"{path}: debe ser un objeto numérico")
        return
    if not value:
        errors.append(f"{path}: no puede estar vacío")
        return
    for key, item in value.items():
        key_path = _join(path, key)
        if key == "version":
            errors.extend(schema.check_string(item, key_path))
        elif isinstance(item, dict):
            _check_numeric_tree(item, key_path, errors)
        else:
            errors.extend(schema.check_number(item, key_path))


def _check_offer_index(value, config, errors):
    path = "model.offer_index"
    if not isinstance(value, list):
        errors.append(f"{path}: debe ser una lista")
        return
    for index, item in enumerate(value):
        item_path = f"{path}[{index}]"
        errors.extend(schema.check_object(item, item_path, ("job_id",), OFFER_INDEX_ALLOWED))
        if not isinstance(item, dict):
            continue
        if "job_id" in item:
            errors.extend(schema.check_single_line(item["job_id"], f"{item_path}.job_id"))
        for key in (
            "role_category",
            "seniority",
            "country",
            "work_mode",
            "employment_type",
        ):
            if key in item:
                errors.extend(
                    schema.check_single_line(item[key], f"{item_path}.{key}", nullable=True)
                )
        for key in ("salary_min_eur", "salary_max_eur"):
            if key in item:
                errors.extend(
                    schema.check_number(
                        item[key],
                        f"{item_path}.{key}",
                        nullable=True,
                        minimum=0,
                        maximum=schema.MAX_SALARY_EUR,
                    )
                )
        min_salary = item.get("salary_min_eur")
        max_salary = item.get("salary_max_eur")
        if schema.is_number(min_salary) and schema.is_number(max_salary) and min_salary > max_salary:
            errors.append(f"{item_path}.salary_min_eur: no puede superar salary_max_eur")
        if "posted_date" in item:
            errors.extend(
                schema.check_date(item["posted_date"], f"{item_path}.posted_date", nullable=True)
            )
        if "skill_ids" in item:
            ids = item["skill_ids"]
            if not isinstance(ids, list):
                errors.append(f"{item_path}.skill_ids: debe ser una lista")
            else:
                for id_index, skill_id in enumerate(ids):
                    if not (
                        (schema.is_int(skill_id) and skill_id >= 0)
                        or (isinstance(skill_id, str) and skill_id.strip())
                    ):
                        errors.append(
                            f"{item_path}.skill_ids[{id_index}]: "
                            "debe ser un entero >= 0 o una cadena no vacía"
                        )


def _validate_model(model, config, artifact, errors):
    if not isinstance(model, dict):
        errors.append("model: debe ser un objeto JSON")
        return
    raw_allowlist = config.get("model_allowlist", []) if isinstance(config, dict) else []
    allowlist = [key for key in raw_allowlist if isinstance(key, str)]
    raw_required = config.get("model_required", allowlist) if isinstance(config, dict) else allowlist
    required = [key for key in raw_required if isinstance(key, str)]
    for key in required:
        if key not in model:
            errors.append(f"model.{key}: falta la subclave obligatoria")
    for key in model:
        if key not in allowlist:
            errors.append(f"model.{key}: subclave no permitida en model")
    if "skill_vocab" in model:
        _check_skill_vocab(model["skill_vocab"], config, errors)
    if "skill_aliases" in model:
        _check_skill_aliases(model["skill_aliases"], config, errors)
    for key in ("role_vocab", "country_vocab", "work_mode_vocab", "seniority_vocab"):
        if key in model:
            _check_vocab_list(model[key], f"model.{key}", config, errors)
    if "embeddings" in model:
        _check_embeddings(model["embeddings"], artifact, config, errors)
    if "bm25" in model:
        _check_bm25(model["bm25"], config, errors)
    if "ranking_weights" in model:
        _check_ranking_weights(model["ranking_weights"], errors)
    if "offer_index" in model:
        _check_offer_index(model["offer_index"], config, errors)


# --- Artifact, meta and pair validation ------------------------------------
def _validate_gate_metrics(value):
    if not isinstance(value, dict):
        return ["gate_metrics: debe ser un objeto numérico"]
    errors = []
    for key, item in value.items():
        if not schema.is_number(item):
            errors.append(f"gate_metrics.{key}: debe ser un número finito")
    return errors


def _validate_meta_metrics(value):
    if not isinstance(value, dict):
        return ["metrics: debe ser un objeto numérico"]
    errors = []
    for key, item in value.items():
        if not schema.is_number(item):
            errors.append(f"metrics.{key}: debe ser un número finito")
    return errors


def validate_artifact(artifact, config, raw_bytes=None, today=None, meta=None):
    """Validate recommender.json against the versioned contract."""
    if not isinstance(artifact, dict):
        return ["artefacto: debe ser un objeto JSON"]
    errors = []
    raw_allowlist = config.get("artifact_allowlist", []) if isinstance(config, dict) else []
    allowlist = [key for key in raw_allowlist if isinstance(key, str)]
    raw_required = (
        config.get("artifact_required", allowlist) if isinstance(config, dict) else allowlist
    )
    required = [key for key in raw_required if isinstance(key, str)]
    for key in required:
        if key not in artifact:
            errors.append(f"{key}: falta la clave obligatoria del artefacto")
    for key in artifact:
        if key not in allowlist:
            errors.append(f"{key}: clave no permitida en el artefacto")
    _scan_document(artifact, config, errors, vocab_names=_vocabulary_names(artifact))
    today_date = _today_date(today)
    if "schema_version" in artifact:
        expected = config.get("schema_version", schema.SCHEMA_VERSION)
        if not schema.is_int(artifact["schema_version"]) or artifact["schema_version"] != expected:
            errors.append(f"schema_version: debe ser el entero {expected}")
    if "model_version" in artifact:
        errors.extend(_model_version_errors(artifact["model_version"], "model_version", config))
    if "data_date" in artifact:
        errors.extend(_date_errors(artifact["data_date"], "data_date", today_date))
    if "trained_at" in artifact:
        errors.extend(schema.check_timestamp_utc(artifact["trained_at"], "trained_at"))
    if "git_commit" in artifact:
        errors.extend(schema.check_git_commit(artifact["git_commit"], "git_commit"))
    for key in ("taxonomy_version", "ranking_version", "thresholds_version"):
        if key in artifact:
            errors.extend(schema.check_string(artifact[key], key))
    if "embedding_dim" in artifact and (
        not schema.is_int(artifact["embedding_dim"]) or artifact["embedding_dim"] <= 0
    ):
        errors.append("embedding_dim: debe ser un entero > 0")
    if "seed" in artifact and not schema.is_int(artifact["seed"]):
        errors.append("seed: debe ser un entero")
    if "gate_status" in artifact:
        allowed_status = (
            config.get("gate_statuses", schema.GATE_STATUSES)
            if isinstance(config, dict)
            else schema.GATE_STATUSES
        )
        if (
            not isinstance(artifact["gate_status"], str)
            or artifact["gate_status"] not in allowed_status
        ):
            errors.append("gate_status: debe ser promoted, challenger o rejected")
    if "gate_metrics" in artifact:
        errors.extend(_validate_gate_metrics(artifact["gate_metrics"]))
    if "content_sha256" in artifact:
        errors.extend(schema.check_sha256(artifact["content_sha256"], "content_sha256"))
    if "model" in artifact:
        _validate_model(artifact["model"], config, artifact, errors)
        model = artifact.get("model")
        ranking_weights = (
            model.get("ranking_weights") if isinstance(model, dict) else None
        )
        if isinstance(ranking_weights, dict) and isinstance(
            ranking_weights.get("version"), str
        ):
            ranking_version = artifact.get("ranking_version")
            if (
                isinstance(ranking_version, str)
                and ranking_weights["version"] != ranking_version
            ):
                errors.append(
                    "model.ranking_weights.version: no coincide con ranking_version "
                    "del artefacto"
                )
    expected_hash = None
    try:
        expected_hash = content_hash(artifact)
    except (TypeError, ValueError):
        errors.append("content_sha256: no se pudo calcular el hash canónico del artefacto")
    if expected_hash is not None and artifact.get("content_sha256") != expected_hash:
        errors.append("content_sha256: no coincide con el hash canónico recalculado")
    limit = _limit(config, "artifact_max_bytes", 2_097_152)
    size = None
    if raw_bytes is not None:
        size = len(raw_bytes)
    else:
        try:
            size = len(canonical_json_bytes(artifact))
        except (TypeError, ValueError):
            size = None
    if size is not None and size > limit:
        errors.append(f"tamaño: el artefacto supera el presupuesto de {limit} bytes")
    if meta is not None:
        errors.extend(validate_meta(meta, config, today=today_date))
        errors.extend(_pair_errors(artifact, meta, raw_bytes))
    return errors


def validate_meta(meta, config, today=None, raw_bytes=None):
    """Validate meta.json (ModelArtifactMeta) against the versioned contract."""
    if not isinstance(meta, dict):
        return ["meta: debe ser un objeto JSON"]
    errors = []
    raw_allowlist = config.get("meta_allowlist", []) if isinstance(config, dict) else []
    allowlist = [key for key in raw_allowlist if isinstance(key, str)]
    raw_required = config.get("meta_required", allowlist) if isinstance(config, dict) else allowlist
    required = [key for key in raw_required if isinstance(key, str)]
    for key in required:
        if key not in meta:
            errors.append(f"{key}: falta la clave obligatoria de meta.json")
    for key in meta:
        if key not in allowlist:
            errors.append(f"{key}: clave no permitida en meta.json")
    _scan_document(meta, config, errors)
    today_date = _today_date(today)
    if "schema_version" in meta:
        expected = config.get("schema_version", schema.SCHEMA_VERSION)
        if not schema.is_int(meta["schema_version"]) or meta["schema_version"] != expected:
            errors.append(f"schema_version: debe ser el entero {expected}")
    if "model_version" in meta:
        errors.extend(_model_version_errors(meta["model_version"], "model_version", config))
    if "data_date" in meta:
        errors.extend(_date_errors(meta["data_date"], "data_date", today_date))
    if "trained_at" in meta:
        errors.extend(schema.check_timestamp_utc(meta["trained_at"], "trained_at"))
    if "git_commit" in meta:
        errors.extend(schema.check_git_commit(meta["git_commit"], "git_commit"))
    for key in ("taxonomy_version", "ranking_version", "thresholds_version"):
        if key in meta:
            errors.extend(schema.check_string(meta[key], key))
    if "embedding_dim" in meta and (
        not schema.is_int(meta["embedding_dim"]) or meta["embedding_dim"] <= 0
    ):
        errors.append("embedding_dim: debe ser un entero > 0")
    if "seed" in meta and not schema.is_int(meta["seed"]):
        errors.append("seed: debe ser un entero")
    for key in ("artifact_sha256", "content_sha256"):
        if key in meta:
            errors.extend(schema.check_sha256(meta[key], key))
    if "size_bytes" in meta:
        if not schema.is_int(meta["size_bytes"]) or meta["size_bytes"] <= 0:
            errors.append("size_bytes: debe ser un entero > 0")
        else:
            artifact_limit = _limit(config, "artifact_max_bytes", 2_097_152)
            if meta["size_bytes"] > artifact_limit:
                errors.append("size_bytes: supera el presupuesto del artefacto")
    if "gate_status" in meta:
        allowed_status = (
            config.get("gate_statuses", schema.GATE_STATUSES)
            if isinstance(config, dict)
            else schema.GATE_STATUSES
        )
        if not isinstance(meta["gate_status"], str) or meta["gate_status"] not in allowed_status:
            errors.append("gate_status: debe ser promoted, challenger o rejected")
    if "metrics" in meta:
        errors.extend(_validate_meta_metrics(meta["metrics"]))
    if "previous_version" in meta and meta["previous_version"] is not None:
        errors.extend(
            _model_version_errors(meta["previous_version"], "previous_version", config)
        )
    limit = _limit(config, "meta_max_bytes", 65_536)
    size = len(raw_bytes) if raw_bytes is not None else None
    if size is None:
        try:
            size = len(canonical_json_bytes(meta))
        except (TypeError, ValueError):
            size = None
    if size is not None and size > limit:
        errors.append(f"tamaño: meta.json supera el presupuesto de {limit} bytes")
    return errors


def _raw_variants(raw_bytes):
    """Raw bytes plus the LF-normalized form for CRLF checkouts.

    Git checkouts with ``core.autocrlf=true`` may turn the LF line endings of
    the tracked fixture into CRLF. Accepting the LF-normalized variant keeps
    ``artifact_sha256`` and ``size_bytes`` reproducible without a
    ``.gitattributes`` file; the hash and the size must match the same variant.
    """
    raw = bytes(raw_bytes)
    normalized = raw.replace(b"\r\n", b"\n")
    if normalized != raw:
        return [raw, normalized]
    return [raw]


def _pair_errors(artifact, meta, raw_bytes):
    errors = []
    if not isinstance(artifact, dict) or not isinstance(meta, dict):
        return errors
    for key in ("schema_version", "model_version", "data_date", "content_sha256"):
        if artifact.get(key) != meta.get(key):
            errors.append(f"coherencia: {key} no coincide entre el artefacto y meta.json")
    if raw_bytes is not None:
        variants = _raw_variants(raw_bytes)
        matched = None
        for variant in variants:
            if meta.get("artifact_sha256") == hashlib.sha256(variant).hexdigest():
                matched = variant
                break
        if matched is None:
            errors.append(
                "coherencia: artifact_sha256 de meta.json no coincide con los bytes exactos del artefacto"
            )
            if not any(meta.get("size_bytes") == len(variant) for variant in variants):
                errors.append(
                    "coherencia: size_bytes de meta.json no coincide con el tamaño exacto del artefacto"
                )
        elif meta.get("size_bytes") != len(matched):
            errors.append(
                "coherencia: size_bytes de meta.json no coincide con el tamaño exacto del artefacto"
            )
    return errors


def validate_pair(artifact, meta, raw_bytes, config, today=None):
    """Validate recommender.json + meta.json and their cross-field coherence."""
    errors = validate_artifact(artifact, config, raw_bytes=raw_bytes, today=today)
    errors.extend(validate_meta(meta, config, today=today))
    errors.extend(_pair_errors(artifact, meta, raw_bytes))
    return errors
