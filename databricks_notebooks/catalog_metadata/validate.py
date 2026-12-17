"""Offline validation for the versioned Unity Catalog metadata contract.

Pure module (standard library only): no Spark, no network, no Databricks calls.
Checks JSON shape, strict coverage against the reference inventory, text
quality, tags, privacy/secret absence, informative PK/FK metadata and the
convergence matrix of spec 015.
"""
from __future__ import annotations

from pathlib import Path
import re

from catalog_metadata import loader, model

REQUIRED_RFS = tuple(f"RF-{number}" for number in range(1, 14))
ALLOWED_STATES = ("Pendiente", "En curso", "Verde", "Desviación aprobada", "Bloqueado")
GREEN_STATES = ("Verde", "Desviación aprobada")
EVIDENCE_REQUIRED_STATES = ("En curso", "Verde", "Desviación aprobada")
PLACEHOLDERS = ("", "-", "—", "–")

_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_PATTERNS = (
    re.compile(r"\+\d{1,3}(?:[\s.\-]?\(?\d{1,4}\)?){2,5}"),
    re.compile(r"(?<![\d.])\d{3}[\s.\-]\d{3}[\s.\-]\d{3}(?![\d.])"),
    re.compile(r"(?<![\d.])\d{9}(?![\d.])"),
)
_CREDENTIAL_URL_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9+.\-]*://[^/\s:@]+:[^/\s@]+@")
_SAS_PATTERNS = (
    re.compile(r"(?i)\bsig=[A-Za-z0-9%+/=]{8,}"),
    re.compile(r"(?i)SharedAccessSignature"),
    re.compile(r"(?i)\bAccountKey\s*=\s*[A-Za-z0-9+/=]{16,}"),
    re.compile(r"(?i)DefaultEndpointsProtocol\s*="),
)
_BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=\-]{8,}")
_TOKEN_PATTERNS = (
    re.compile(r"\bdapi[0-9a-fA-F]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b"),
)
_ASSIGNMENT_PATTERN = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|api[_-]?key|access[_-]?key|client[_-]?secret|"
    r"auth[_-]?token|access[_-]?token|connection[_-]?string|token)\b\s*[:=]\s*[\"']?"
    r"[A-Za-z0-9/+_.\-]{8,}"
)
_UUID_PATTERN = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
_LONG_HEX_PATTERN = re.compile(r"\b[0-9a-fA-F]{32,}\b")

PRIVACY_RULES = (
    ("correo electrónico", (_EMAIL_PATTERN,)),
    ("teléfono", _PHONE_PATTERNS),
    ("URL con credenciales", (_CREDENTIAL_URL_PATTERN,)),
    (
        "token, clave o SAS",
        (_BEARER_PATTERN, *_SAS_PATTERNS, *_TOKEN_PATTERNS, _ASSIGNMENT_PATTERN),
    ),
    ("identificador o valor real de ejemplo", (_UUID_PATTERN, _LONG_HEX_PATTERN)),
)


def _add(errors, path, message):
    errors.append({"path": path, "message": message})


def _report(ok, errors, summary):
    return {"ok": bool(ok), "errors": list(errors), "summary": summary}


def _check_text(errors, value, path, kind, require_letter=True):
    if not isinstance(value, str):
        _add(errors, path, "debe ser texto")
        return False
    min_len, max_len = model.TEXT_LIMITS[kind]
    text = value.strip()
    if not text:
        _add(errors, path, "no puede estar vacío")
        return False
    if any(ord(char) < 32 and char not in "\n\r\t" for char in text):
        _add(errors, path, "contiene caracteres de control no permitidos")
        return False
    if len(text) < min_len:
        _add(errors, path, f"es demasiado corto (mínimo {min_len} caracteres)")
        return False
    if len(text) > max_len:
        _add(errors, path, f"es demasiado largo (máximo {max_len} caracteres)")
        return False
    if require_letter and not re.search(r"[A-Za-z]", text):
        _add(errors, path, "debe contener texto legible en inglés")
        return False
    return True


def _check_text_list(errors, value, path, kind, min_items=0):
    if not isinstance(value, list):
        _add(errors, path, "debe ser una lista de textos")
        return
    if len(value) < min_items:
        _add(errors, path, f"debe tener al menos {min_items} elemento(s)")
    if len(value) > model.MAX_LIST_ITEMS:
        _add(errors, path, f"tiene demasiados elementos (máximo {model.MAX_LIST_ITEMS})")
    for index, item in enumerate(value):
        _check_text(errors, item, f"{path}[{index}]", kind)


def _check_tags(errors, tags, path, level, expected_layer=None):
    if not isinstance(tags, dict):
        _add(errors, path, "debe ser un objeto de etiquetas")
        return
    for key in sorted(tags, key=str):
        if not isinstance(key, str) or key not in model.ALLOWED_TAG_KEYS:
            _add(
                errors,
                f"{path}.{key}",
                f"tag desconocido: '{key}' (permitidos: {', '.join(model.ALLOWED_TAG_KEYS)})",
            )
    required = model.REQUIRED_TAGS_BY_LEVEL[level]
    for key in sorted(required):
        if key not in tags:
            _add(errors, path, f"falta el tag obligatorio '{key}'")
    for key, value in tags.items():
        if key not in model.ALLOWED_TAG_KEYS:
            continue
        value_path = f"{path}.{key}"
        if not isinstance(value, str):
            _add(errors, value_path, "el valor del tag debe ser texto")
            continue
        if not value.strip():
            _add(errors, value_path, "el valor del tag no puede estar vacío")
            continue
        if value != value.strip():
            _add(errors, value_path, "el valor del tag no debe empezar ni terminar con espacios")
        if len(value) > model.TAG_VALUE_MAX_CHARS:
            _add(
                errors,
                value_path,
                "el valor del tag es demasiado largo "
                f"(máximo {model.TAG_VALUE_MAX_CHARS} caracteres)",
            )
            continue
        if key == "layer":
            if value not in model.LAYER_VALUES:
                _add(
                    errors,
                    value_path,
                    "valor no válido para 'layer' "
                    f"(permitidos: {', '.join(model.LAYER_VALUES)})",
                )
            elif expected_layer is not None and value != expected_layer:
                _add(errors, value_path, f"el tag 'layer' debe ser '{expected_layer}'")
        elif key == "domain":
            if not model.DOMAIN_PATTERN.match(value):
                _add(
                    errors,
                    value_path,
                    "valor no válido para 'domain' (minúsculas, dígitos y guion bajo)",
                )
        elif key == "sensitivity":
            if value not in model.SENSITIVITY_VALUES:
                _add(
                    errors,
                    value_path,
                    "valor no válido para 'sensitivity' "
                    f"(permitidos: {', '.join(model.SENSITIVITY_VALUES)})",
                )
        elif key == "freshness":
            if value not in model.FRESHNESS_VALUES:
                _add(
                    errors,
                    value_path,
                    "valor no válido para 'freshness' "
                    f"(permitidos: {', '.join(model.FRESHNESS_VALUES)})",
                )
        elif key == "managed_by":
            if value != model.MANAGED_BY_VALUE:
                _add(
                    errors,
                    value_path,
                    f"el tag 'managed_by' debe ser '{model.MANAGED_BY_VALUE}'",
                )


def _check_object_fields(errors, raw, path, allowed, required):
    for key in sorted(raw, key=str):
        if key not in allowed:
            _add(errors, f"{path}.{key}", f"campo desconocido '{key}'")
    for key in sorted(required):
        if key not in raw:
            _add(errors, path, f"falta el campo obligatorio '{key}'")


def _check_catalog_shape(errors, catalog_raw):
    if not isinstance(catalog_raw, dict):
        _add(errors, "catalog", "catalog.json debe ser un objeto JSON")
        return
    _check_object_fields(
        errors, catalog_raw, "catalog", model.CATALOG_FIELDS, model.CATALOG_REQUIRED_FIELDS
    )
    if "comment" in catalog_raw:
        _check_text(errors, catalog_raw["comment"], "catalog.comment", "catalog.comment")
    if "tags" in catalog_raw:
        _check_tags(errors, catalog_raw["tags"], "catalog.tags", "catalog")


def _check_columns_shape(errors, raw_columns, path):
    if not isinstance(raw_columns, dict):
        _add(errors, path, "debe ser un objeto indexado por nombre de columna")
        return None
    if not raw_columns:
        _add(errors, path, "debe declarar al menos una columna")
    seen = {}
    for column_name, column_raw in raw_columns.items():
        column_path = f"{path}.{column_name}"
        if not isinstance(column_name, str) or not model.NAME_PATTERN.match(column_name):
            _add(errors, column_path, "nombre de columna no válido")
        folded = str(column_name).casefold()
        if folded in seen:
            _add(
                errors,
                column_path,
                "columna duplicada (sin distinguir mayúsculas): "
                f"'{seen[folded]}' y '{column_name}'",
            )
        else:
            seen[folded] = column_name
        if not isinstance(column_raw, dict):
            _add(errors, column_path, "debe ser un objeto JSON")
            continue
        _check_object_fields(
            errors, column_raw, column_path, model.COLUMN_FIELDS, model.COLUMN_REQUIRED_FIELDS
        )
        if "comment" in column_raw:
            _check_text(errors, column_raw["comment"], f"{column_path}.comment", "column.comment")
        if "tags" in column_raw:
            _check_tags(errors, column_raw["tags"], f"{column_path}.tags", "column")
        for optional_key, kind in (
            ("unit", "column.unit"),
            ("provenance", "column.provenance"),
            ("contract", "column.contract"),
            ("confidence", "column.confidence"),
        ):
            if optional_key in column_raw:
                _check_text(
                    errors,
                    column_raw[optional_key],
                    f"{column_path}.{optional_key}",
                    kind,
                )
        if "allowed_values" in column_raw:
            values = column_raw["allowed_values"]
            values_path = f"{column_path}.allowed_values"
            if not isinstance(values, list) or not values:
                _add(errors, values_path, "debe ser una lista no vacía de valores permitidos")
            else:
                if len(values) > model.MAX_ALLOWED_VALUES:
                    _add(
                        errors,
                        values_path,
                        f"tiene demasiados valores (máximo {model.MAX_ALLOWED_VALUES})",
                    )
                seen_values = set()
                for index, value in enumerate(values):
                    value_path = f"{values_path}[{index}]"
                    if not isinstance(value, str):
                        _add(errors, value_path, "debe ser texto")
                        continue
                    _check_text(
                        errors,
                        value,
                        value_path,
                        "column.allowed_value",
                        require_letter=False,
                    )
                    folded_value = value.strip().casefold()
                    if folded_value and folded_value in seen_values:
                        _add(errors, value_path, "valor permitido duplicado")
                    elif folded_value:
                        seen_values.add(folded_value)
    return set(raw_columns.keys())


def _check_primary_key(errors, value, path, columns):
    if not isinstance(value, list) or not value:
        _add(errors, path, "debe ser una lista no vacía de nombres de columna")
        return
    if len(value) > model.MAX_PRIMARY_KEY_COLUMNS:
        _add(
            errors,
            path,
            f"tiene demasiadas columnas (máximo {model.MAX_PRIMARY_KEY_COLUMNS})",
        )
    seen = set()
    for index, column in enumerate(value):
        column_path = f"{path}[{index}]"
        if not isinstance(column, str) or not column.strip():
            _add(errors, column_path, "debe ser un nombre de columna no vacío")
            continue
        folded = column.casefold()
        if folded in seen:
            _add(errors, column_path, f"columna duplicada en primary_key: '{column}'")
        else:
            seen.add(folded)
        if columns is not None and column not in columns:
            _add(errors, column_path, f"la columna '{column}' no está declarada en la tabla")


def _check_relationships(errors, value, path, table_raw, schema_raws):
    if not isinstance(value, list):
        _add(errors, path, "debe ser una lista de relaciones informativas")
        return
    if len(value) > model.MAX_RELATIONSHIPS:
        _add(errors, path, f"tiene demasiadas relaciones (máximo {model.MAX_RELATIONSHIPS})")
    raw_columns = table_raw.get("columns")
    table_columns = set(raw_columns.keys()) if isinstance(raw_columns, dict) else None
    for index, item in enumerate(value):
        item_path = f"{path}[{index}]"
        if not isinstance(item, dict):
            _add(errors, item_path, "debe ser un objeto con 'columns' y 'references'")
            continue
        _check_object_fields(
            errors, item, item_path, model.RELATIONSHIP_FIELDS, model.RELATIONSHIP_FIELDS
        )
        if "columns" in item:
            columns = item["columns"]
            columns_path = f"{item_path}.columns"
            if not isinstance(columns, list) or not columns:
                _add(errors, columns_path, "debe ser una lista no vacía de columnas")
            else:
                if len(columns) > model.MAX_RELATIONSHIP_COLUMNS:
                    _add(
                        errors,
                        columns_path,
                        "tiene demasiadas columnas "
                        f"(máximo {model.MAX_RELATIONSHIP_COLUMNS})",
                    )
                seen = set()
                for column_index, column in enumerate(columns):
                    column_path = f"{columns_path}[{column_index}]"
                    if not isinstance(column, str) or not column.strip():
                        _add(errors, column_path, "debe ser un nombre de columna no vacío")
                        continue
                    folded = column.casefold()
                    if folded in seen:
                        _add(
                            errors,
                            column_path,
                            f"columna duplicada en la relación: '{column}'",
                        )
                    else:
                        seen.add(folded)
                    if table_columns is not None and column not in table_columns:
                        _add(
                            errors,
                            column_path,
                            f"la columna '{column}' no está declarada en la tabla",
                        )
        if "references" not in item:
            continue
        reference = item["references"]
        reference_path = f"{item_path}.references"
        if not isinstance(reference, str) or not reference.strip():
            _add(
                errors,
                reference_path,
                "debe ser una referencia con formato schema.table.column",
            )
            continue
        match = model.REFERENCE_PATTERN.match(reference.strip())
        if not match:
            _add(errors, reference_path, "formato inválido; se espera schema.table.column")
            continue
        target_schema = match.group("schema")
        target_table = match.group("table")
        target_column = match.group("column")
        if target_schema not in model.SCHEMA_NAMES:
            _add(
                errors,
                reference_path,
                f"esquema desconocido '{target_schema}' "
                f"(permitidos: {', '.join(model.SCHEMA_NAMES)})",
            )
            continue
        target_schema_raw = schema_raws.get(target_schema) if isinstance(schema_raws, dict) else None
        target_tables = (
            target_schema_raw.get("tables") if isinstance(target_schema_raw, dict) else None
        )
        if not isinstance(target_tables, dict) or target_table not in target_tables:
            _add(
                errors,
                reference_path,
                f"la tabla referenciada no está declarada: {target_schema}.{target_table}",
            )
            continue
        target_table_raw = target_tables[target_table]
        target_columns = (
            target_table_raw.get("columns") if isinstance(target_table_raw, dict) else None
        )
        if not isinstance(target_columns, dict) or target_column not in target_columns:
            _add(
                errors,
                reference_path,
                f"la columna referenciada no está declarada: {reference}",
            )


def _check_table_shape(errors, raw, path, schema_name, schema_raws):
    if not isinstance(raw, dict):
        _add(errors, path, "debe ser un objeto JSON")
        return
    _check_object_fields(errors, raw, path, model.TABLE_FIELDS, model.TABLE_REQUIRED_FIELDS)
    if "comment" in raw:
        _check_text(errors, raw["comment"], f"{path}.comment", "table.comment")
    if "grain" in raw:
        if _check_text(errors, raw["grain"], f"{path}.grain", "table.grain"):
            if not model.GRAIN_PATTERN.match(raw["grain"].strip()):
                _add(
                    errors,
                    f"{path}.grain",
                    "debe empezar por 'One row per' para describir el grano",
                )
    if "use_when" in raw:
        _check_text_list(
            errors, raw["use_when"], f"{path}.use_when", "table.use_when_item", min_items=1
        )
    if "avoid_when" in raw:
        _check_text_list(
            errors, raw["avoid_when"], f"{path}.avoid_when", "table.avoid_when_item", min_items=1
        )
    if "freshness" in raw:
        _check_text(errors, raw["freshness"], f"{path}.freshness", "table.freshness")
    if "caveats" in raw:
        _check_text_list(
            errors, raw["caveats"], f"{path}.caveats", "table.caveat_item", min_items=0
        )
    if "known_quality" in raw:
        _check_text(
            errors, raw["known_quality"], f"{path}.known_quality", "table.known_quality"
        )
    if "tags" in raw:
        _check_tags(
            errors,
            raw["tags"],
            f"{path}.tags",
            "table",
            expected_layer=schema_name,
        )
    columns = None
    if "columns" in raw:
        columns = _check_columns_shape(errors, raw["columns"], f"{path}.columns")
    if "primary_key" in raw:
        _check_primary_key(errors, raw["primary_key"], f"{path}.primary_key", columns)
    if "relationships" in raw:
        _check_relationships(errors, raw["relationships"], f"{path}.relationships", raw, schema_raws)


def _check_schema_shape(errors, expected_name, raw, schema_raws):
    base = expected_name
    if not isinstance(raw, dict):
        _add(errors, base, f"{expected_name}.json debe ser un objeto JSON")
        return
    _check_object_fields(
        errors, raw, base, model.SCHEMA_FIELDS, model.SCHEMA_REQUIRED_FIELDS
    )
    if "schema" in raw:
        value = raw["schema"]
        if not isinstance(value, str) or value != expected_name:
            _add(
                errors,
                f"{base}.schema",
                f"el campo 'schema' debe ser '{expected_name}'",
            )
    if "comment" in raw:
        _check_text(errors, raw["comment"], f"{base}.comment", "schema.comment")
    if "tags" in raw:
        _check_tags(
            errors,
            raw["tags"],
            f"{base}.tags",
            "schema",
            expected_layer=expected_name,
        )

    excluded_names = {}
    raw_exclusions = raw.get("exclusions", [])
    if not isinstance(raw_exclusions, list):
        _add(errors, f"{base}.exclusions", "debe ser una lista de exclusiones")
    else:
        for index, item in enumerate(raw_exclusions):
            item_path = f"{base}.exclusions[{index}]"
            if not isinstance(item, dict):
                _add(errors, item_path, "debe ser un objeto con 'object' y 'reason'")
                continue
            _check_object_fields(
                errors, item, item_path, model.EXCLUSION_FIELDS, model.EXCLUSION_FIELDS
            )
            if "object" in item:
                obj = item["object"]
                if not isinstance(obj, str) or not obj.strip():
                    _add(errors, f"{item_path}.object", "debe ser un nombre de objeto no vacío")
                elif not model.NAME_PATTERN.match(obj):
                    _add(errors, f"{item_path}.object", "nombre de objeto no válido")
                elif obj.casefold() in excluded_names:
                    _add(errors, f"{item_path}.object", f"exclusión duplicada para '{obj}'")
                else:
                    excluded_names[obj.casefold()] = obj
            if "reason" in item:
                _check_text(
                    errors, item["reason"], f"{item_path}.reason", "exclusion.reason"
                )

    raw_tables = raw.get("tables")
    declared_tables = raw_tables if isinstance(raw_tables, dict) else {}
    raw_exceptions = raw.get("environment_exceptions", [])
    seen_exceptions = set()
    if not isinstance(raw_exceptions, list):
        _add(
            errors,
            f"{base}.environment_exceptions",
            "debe ser una lista de excepciones por entorno",
        )
    else:
        for index, item in enumerate(raw_exceptions):
            item_path = f"{base}.environment_exceptions[{index}]"
            if not isinstance(item, dict):
                _add(errors, item_path, "debe ser un objeto con 'object', 'environments' y 'reason'")
                continue
            _check_object_fields(
                errors,
                item,
                item_path,
                model.ENVIRONMENT_EXCEPTION_FIELDS,
                model.ENVIRONMENT_EXCEPTION_FIELDS,
            )
            object_name = item.get("object")
            object_valid = False
            if "object" in item:
                if not isinstance(object_name, str) or not object_name.strip():
                    _add(errors, f"{item_path}.object", "debe ser un nombre de objeto no vacío")
                elif not model.NAME_PATTERN.match(object_name):
                    _add(errors, f"{item_path}.object", "nombre de objeto no válido")
                else:
                    object_valid = True
                    if object_name not in declared_tables:
                        _add(
                            errors,
                            f"{item_path}.object",
                            "la excepción de entorno debe referirse a una tabla declarada "
                            f"en 'tables': '{object_name}'",
                        )
            if "environments" in item:
                environments = item["environments"]
                if not isinstance(environments, list) or not environments:
                    _add(
                        errors,
                        f"{item_path}.environments",
                        "debe ser una lista no vacía de entornos",
                    )
                else:
                    seen_envs = set()
                    for env_index, environment in enumerate(environments):
                        env_path = f"{item_path}.environments[{env_index}]"
                        if (
                            not isinstance(environment, str)
                            or environment not in model.ALLOWED_ENVIRONMENTS
                        ):
                            _add(
                                errors,
                                env_path,
                                "entorno no válido "
                                f"(permitidos: {', '.join(model.ALLOWED_ENVIRONMENTS)})",
                            )
                        elif environment in seen_envs:
                            _add(errors, env_path, f"entorno duplicado: '{environment}'")
                        else:
                            seen_envs.add(environment)
                            if object_valid:
                                key = (object_name, environment)
                                if key in seen_exceptions:
                                    _add(
                                        errors,
                                        env_path,
                                        "excepción duplicada para "
                                        f"'{object_name}' en '{environment}'",
                                    )
                                else:
                                    seen_exceptions.add(key)
                    if set(model.ALLOWED_ENVIRONMENTS) <= seen_envs:
                        _add(
                            errors,
                            f"{item_path}.environments",
                            "la excepción no puede cubrir todos los entornos "
                            f"({', '.join(model.ALLOWED_ENVIRONMENTS)}); una tabla "
                            "declarada debe existir al menos en un catálogo",
                        )
            if "reason" in item:
                _check_text(
                    errors,
                    item["reason"],
                    f"{item_path}.reason",
                    "environment_exception.reason",
                )

    if isinstance(raw_tables, dict):
        seen_tables = {}
        for table_name in raw_tables:
            folded = table_name.casefold()
            if folded in seen_tables:
                _add(
                    errors,
                    f"{base}.tables.{table_name}",
                    "tabla duplicada (sin distinguir mayúsculas): "
                    f"'{seen_tables[folded]}' y '{table_name}'",
                )
            else:
                seen_tables[folded] = table_name
            if folded in excluded_names:
                _add(
                    errors,
                    f"{base}.tables.{table_name}",
                    "un objeto no puede estar descrito en 'tables' y excluido en 'exclusions'",
                )
        for table_name, table_raw in raw_tables.items():
            table_path = f"{base}.tables.{table_name}"
            if not isinstance(table_name, str) or not model.NAME_PATTERN.match(table_name):
                _add(errors, table_path, "nombre de tabla no válido")
            _check_table_shape(errors, table_raw, table_path, expected_name, schema_raws)
    elif "tables" in raw:
        _add(errors, f"{base}.tables", "debe ser un objeto indexado por nombre de tabla")


def check_shape(catalog_raw, schema_raws):
    """Return shape errors for catalog.json and the four schema files."""
    errors = []
    _check_catalog_shape(errors, catalog_raw)
    if not isinstance(schema_raws, dict):
        _add(errors, "schemas", "los esquemas deben entregarse como un objeto por nombre")
        return errors
    for schema_name in model.SCHEMA_NAMES:
        raw = schema_raws.get(schema_name)
        if raw is None:
            _add(errors, schema_name, f"falta el fichero de metadatos {schema_name}.json")
            continue
        _check_schema_shape(errors, schema_name, raw, schema_raws)
    return errors


def _iter_strings(value, path=""):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}" if path else str(key)
            yield from _iter_strings(item, child)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _iter_strings(item, f"{path}[{index}]")


def check_privacy(catalog_raw, schema_raws):
    """Detect secrets, PII and real sample values without echoing the match."""
    errors = []
    payload = {"catalog": catalog_raw}
    if isinstance(schema_raws, dict):
        payload.update(schema_raws)
    for path, text in _iter_strings(payload):
        for label, patterns in PRIVACY_RULES:
            if any(pattern.search(text) for pattern in patterns):
                _add(
                    errors,
                    path,
                    f"posible {label} no permitido; no incluyas secretos, PII "
                    "ni valores reales de ejemplo en la metadata",
                )
                break
    return errors


def _inventory_tables_by_schema(inventory):
    declared = {schema_name: set() for schema_name in model.SCHEMA_NAMES}
    catalogs = inventory.get("catalogs") if isinstance(inventory, dict) else None
    if not isinstance(catalogs, dict):
        return declared
    for catalog in catalogs.values():
        schemas = catalog.get("schemas") if isinstance(catalog, dict) else None
        if not isinstance(schemas, dict):
            continue
        for schema_name in model.SCHEMA_NAMES:
            schema_entry = schemas.get(schema_name)
            tables = schema_entry.get("tables") if isinstance(schema_entry, dict) else None
            if isinstance(tables, dict):
                declared[schema_name].update(tables.keys())
    return declared


def _has_other_catalogs(inventory, catalog_name):
    catalogs = inventory.get("catalogs") if isinstance(inventory, dict) else None
    if not isinstance(catalogs, dict):
        return False
    return any(str(name) != str(catalog_name) for name in catalogs)


def _check_coverage(catalog_raw, schema_raws, catalog_name, catalog_entry, inventory=None):
    errors = []
    environment = catalog_entry.get("environment")
    live_schemas = catalog_entry.get("schemas", {})
    inventory_tables = (
        _inventory_tables_by_schema(inventory) if inventory is not None else None
    )
    has_other_catalogs = _has_other_catalogs(inventory, catalog_name)
    summary = {
        "catalog": catalog_name,
        "environment": environment,
        "schemas": len(model.SCHEMA_NAMES),
        "tables_live": 0,
        "columns_live": 0,
        "tables_described": 0,
        "columns_described": 0,
        "tables_excluded": 0,
        "environment_exceptions": 0,
        "environment_exceptions_applied": 0,
    }
    for schema_name in model.SCHEMA_NAMES:
        schema_raw = schema_raws.get(schema_name, {})
        raw_tables = schema_raw.get("tables")
        meta_tables = raw_tables if isinstance(raw_tables, dict) else {}
        summary["tables_described"] += len(meta_tables)
        for table_raw in meta_tables.values():
            columns = table_raw.get("columns") if isinstance(table_raw, dict) else None
            if isinstance(columns, dict):
                summary["columns_described"] += len(columns)

        raw_exceptions = schema_raw.get("environment_exceptions")
        exceptions = raw_exceptions if isinstance(raw_exceptions, list) else []
        summary["environment_exceptions"] += len(exceptions)
        env_exception_objects = set()
        for entry in exceptions:
            if not isinstance(entry, dict):
                continue
            object_name = entry.get("object")
            environments = entry.get("environments")
            if (
                isinstance(object_name, str)
                and object_name in meta_tables
                and isinstance(environments, list)
                and environment in environments
            ):
                env_exception_objects.add(object_name)
                summary["environment_exceptions_applied"] += 1

        raw_exclusions = schema_raw.get("exclusions")
        exclusions = raw_exclusions if isinstance(raw_exclusions, list) else []
        exclusion_objects = {}
        for item in exclusions:
            if isinstance(item, dict) and isinstance(item.get("object"), str):
                exclusion_objects[item["object"]] = item

        live_schema = live_schemas.get(schema_name)
        raw_live_tables = live_schema.get("tables") if isinstance(live_schema, dict) else None
        live_tables = raw_live_tables if isinstance(raw_live_tables, dict) else {}

        for object_name in exclusion_objects:
            if object_name not in live_tables:
                _add(
                    errors,
                    f"{schema_name}.exclusions",
                    "exclusión de un objeto inexistente en "
                    f"{catalog_name} ({environment}): {schema_name}.{object_name}",
                )

        for live_table_name, live_table in live_tables.items():
            if not isinstance(live_table, dict):
                continue
            raw_live_columns = live_table.get("columns")
            live_columns = raw_live_columns if isinstance(raw_live_columns, list) else []
            live_column_names = []
            for column in live_columns:
                if isinstance(column, dict) and isinstance(column.get("name"), str):
                    live_column_names.append(column["name"])
            summary["tables_live"] += 1
            summary["columns_live"] += len(live_column_names)
            if live_table_name in meta_tables:
                table_raw = meta_tables[live_table_name]
                raw_meta_columns = (
                    table_raw.get("columns") if isinstance(table_raw, dict) else None
                )
                meta_columns = raw_meta_columns if isinstance(raw_meta_columns, dict) else {}
                for column_name in live_column_names:
                    if column_name not in meta_columns:
                        _add(
                            errors,
                            f"{schema_name}.tables.{live_table_name}.columns.{column_name}",
                            "columna viva sin describir en "
                            f"{catalog_name} ({environment})",
                        )
                for meta_column_name in meta_columns:
                    if meta_column_name not in live_column_names:
                        _add(
                            errors,
                            f"{schema_name}.tables.{live_table_name}.columns.{meta_column_name}",
                            "columna declarada que no existe en el inventario de "
                            f"{catalog_name} ({environment})",
                        )
            elif live_table_name in exclusion_objects:
                summary["tables_excluded"] += 1
            else:
                _add(
                    errors,
                    f"{schema_name}.tables.{live_table_name}",
                    "tabla viva sin describir ni excluir en "
                    f"{catalog_name} ({environment})",
                )

        for meta_table_name in meta_tables:
            if meta_table_name in live_tables:
                continue
            if meta_table_name in env_exception_objects:
                if (
                    has_other_catalogs
                    and inventory_tables is not None
                    and meta_table_name not in inventory_tables[schema_name]
                ):
                    _add(
                        errors,
                        f"{schema_name}.tables.{meta_table_name}",
                        "tabla declarada con excepción de entorno que no existe en "
                        "ningún catálogo del inventario",
                    )
                continue
            _add(
                errors,
                f"{schema_name}.tables.{meta_table_name}",
                "tabla declarada que no existe en el inventario de "
                f"{catalog_name} ({environment}) y sin excepción de entorno justificada",
            )
    return errors, summary


def validate_metadata(catalog_raw, schema_raws, inventory, catalog_name=None):
    """Validate metadata raw structures against an inventory already shape-checked."""
    if not isinstance(schema_raws, dict):
        schema_raws = {}
    reference = inventory.get("reference") if isinstance(inventory, dict) else None
    if catalog_name is None:
        if not isinstance(reference, dict) or not isinstance(reference.get("catalog"), str):
            return _report(
                False,
                [
                    {
                        "path": "inventory.reference.catalog",
                        "message": "el inventario no declara un catálogo de referencia válido",
                    }
                ],
                {},
            )
        catalog_name = reference["catalog"]
    catalogs = inventory.get("catalogs") if isinstance(inventory, dict) else None
    if not isinstance(catalogs, dict) or catalog_name not in catalogs:
        return _report(
            False,
            [
                {
                    "path": "inventory.catalogs",
                    "message": f"el catálogo '{catalog_name}' no está en el inventario",
                }
            ],
            {},
        )
    catalog_entry = catalogs[catalog_name]
    if not isinstance(catalog_entry, dict) or not isinstance(catalog_entry.get("schemas"), dict):
        return _report(
            False,
            [
                {
                    "path": f"inventory.catalogs.{catalog_name}",
                    "message": "la entrada del catálogo en el inventario no tiene esquemas válidos",
                }
            ],
            {},
        )
    shape_errors = check_shape(catalog_raw, schema_raws)
    if shape_errors:
        return _report(
            False,
            shape_errors,
            {"catalog": catalog_name, "environment": catalog_entry.get("environment")},
        )
    privacy_errors = check_privacy(catalog_raw, schema_raws)
    coverage_errors, summary = _check_coverage(
        catalog_raw, schema_raws, catalog_name, catalog_entry, inventory
    )
    errors = privacy_errors + coverage_errors
    return _report(not errors, errors, summary)


def validate_directory(metadata_dir, inventory_path=None, catalog_name=None):
    """Load metadata files + inventory from disk and run all offline validations."""
    inventory_file = (
        Path(inventory_path)
        if inventory_path
        else Path(metadata_dir) / model.DEFAULT_INVENTORY_FILE_NAME
    )
    catalog_raw, schema_raws = loader.load_raw_metadata(metadata_dir)
    inventory = loader.load_inventory(inventory_file)
    return validate_metadata(catalog_raw, schema_raws, inventory, catalog_name=catalog_name)


def _convergence_cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _header_index(header, name):
    for index, cell in enumerate(header):
        if name in cell.lower():
            return index
    return None


def _is_placeholder(value):
    return value.strip().lower() in PLACEHOLDERS


def check_convergence(path, require_green=False):
    """Validate the RF -> command -> evidence -> status matrix of convergence.md."""
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = text.splitlines()

    header = None
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        cells = _convergence_cells(line)
        if cells and cells[0].lower() == "rf":
            header = [cell.lower() for cell in cells]
            break
    if header is None:
        return {
            "path": str(path),
            "rows": 0,
            "missing": list(REQUIRED_RFS),
            "invalid": ["no se encontró la cabecera de la matriz (columna RF)"],
            "by_status": {},
            "require_green": bool(require_green),
            "ok": False,
        }

    state_index = _header_index(header, "estado")
    evidence_index = _header_index(header, "evidencia")
    command_index = _header_index(header, "comando")
    if state_index is None or evidence_index is None or command_index is None:
        return {
            "path": str(path),
            "rows": 0,
            "missing": list(REQUIRED_RFS),
            "invalid": [
                "la matriz no declara las columnas Comando / prueba, Evidencia y Estado"
            ],
            "by_status": {},
            "require_green": bool(require_green),
            "ok": False,
        }

    rows = {}
    invalid = []
    by_status = {}
    for line in lines:
        if not line.strip().startswith("|"):
            continue
        cells = _convergence_cells(line)
        if not cells or cells[0] not in REQUIRED_RFS:
            continue
        rf = cells[0]
        if rf in rows:
            invalid.append(f"{rf}: fila duplicada")
            continue
        rows[rf] = cells
        state = cells[state_index] if state_index < len(cells) else ""
        by_status[state] = by_status.get(state, 0) + 1
        if state not in ALLOWED_STATES:
            invalid.append(f"{rf}: estado no válido ({state or 'vacío'})")
        evidence = cells[evidence_index] if evidence_index < len(cells) else ""
        if state in EVIDENCE_REQUIRED_STATES and _is_placeholder(evidence):
            invalid.append(f"{rf}: sin evidencia para el estado {state}")
        command = cells[command_index] if command_index < len(cells) else ""
        if _is_placeholder(command):
            invalid.append(f"{rf}: sin comando ni prueba")
        if require_green and state not in GREEN_STATES:
            invalid.append(f"{rf}: estado {state or 'vacío'} no es verde")

    missing = [rf for rf in REQUIRED_RFS if rf not in rows]
    return {
        "path": str(path),
        "rows": len(rows),
        "missing": missing,
        "invalid": invalid,
        "by_status": by_status,
        "require_green": bool(require_green),
        "ok": not missing and not invalid,
    }
