"""Offline validation for the versioned Genie ontology contract (spec 016).

Pure module (standard library only): no Spark, no network, no Databricks calls.
Checks JSON shape, metric view coverage and column references against the
offline gold metadata inventory, agent metadata and ES/EN synonyms, privacy and
secret absence, certification coherence, domains/Pages, the benchmark contract
and the convergence matrix of spec 016.
"""
from __future__ import annotations

import math
from pathlib import Path
import re

from genie_ontology import loader, model, render

# --- SQL expression helpers ------------------------------------------------
_SQL_KEYWORDS = frozenset(
    {
        "select",
        "from",
        "where",
        "and",
        "or",
        "not",
        "null",
        "is",
        "in",
        "between",
        "like",
        "rlike",
        "ilike",
        "regexp",
        "case",
        "when",
        "then",
        "else",
        "end",
        "as",
        "on",
        "using",
        "join",
        "left",
        "right",
        "inner",
        "outer",
        "full",
        "cross",
        "group",
        "by",
        "order",
        "having",
        "limit",
        "offset",
        "distinct",
        "all",
        "true",
        "false",
        "cast",
        "try_cast",
        "interval",
        "day",
        "days",
        "week",
        "weeks",
        "month",
        "months",
        "year",
        "years",
        "hour",
        "hours",
        "minute",
        "minutes",
        "second",
        "seconds",
        "filter",
        "over",
        "partition",
        "rows",
        "range",
        "preceding",
        "following",
        "unbounded",
        "current",
        "row",
        "within",
        "exists",
        "any",
        "some",
        "asc",
        "desc",
        "nulls",
        "first",
        "last",
        "string",
        "int",
        "integer",
        "bigint",
        "smallint",
        "tinyint",
        "double",
        "float",
        "decimal",
        "numeric",
        "boolean",
        "date",
        "timestamp",
        "binary",
        "array",
        "map",
        "struct",
        "void",
        "measure",
    }
)
_IDENTIFIER_CHAIN_PATTERN = re.compile(
    r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*"
)
_FORBIDDEN_COLUMNS_LOWER = {name.lower() for name in model.FORBIDDEN_COLUMNS}
_EXPORT_ONLY_LOWER = {name.lower() for name in model.EXPORT_ONLY_COLUMNS}
_KNOWN_CATALOG_ALIASES = ("job_offers", "job_offers_dev")

# Features documented as requiring Databricks Runtime > 17.3 (see README).
# Patterns are applied to SQL with literals and comments stripped.
_ABOVE_17_3_PATTERNS = (
    (
        "función de ventana (OVER)",
        re.compile(r"(?i)\bover\b"),
    ),
    (
        "PARTITION BY / LOD",
        re.compile(r"(?i)\bpartition\s+by\b"),
    ),
    (
        "QUALIFY",
        re.compile(r"(?i)\bqualify\b"),
    ),
    (
        "parámetro con nombre (:param)",
        re.compile(r"(?<![A-Za-z0-9_:]):[A-Za-z_][A-Za-z0-9_]*"),
    ),
    (
        "parámetro o variable (${...})",
        re.compile(r"\$\{"),
    ),
    (
        "wildcard en identificadores",
        re.compile(
            r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*\.\s*\*"
        ),
    ),
)


def _add(errors, path, message):
    errors.append({"path": path, "message": message})


def _warn(warnings, path, message):
    warnings.append({"path": path, "message": message})


def _report(ok, errors, warnings, summary):
    return {
        "ok": bool(ok),
        "errors": list(errors),
        "warnings": list(warnings),
        "summary": summary,
    }


def _is_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_scalar_value(value):
    if isinstance(value, bool):
        return True
    if _is_number(value):
        return True
    if isinstance(value, str):
        return bool(value.strip())
    return False


def _check_text_range(errors, value, path, min_len, max_len, require_letter=True):
    if not isinstance(value, str):
        _add(errors, path, "debe ser texto")
        return False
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
    if require_letter and not re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", text):
        _add(errors, path, "debe contener texto legible")
        return False
    return True


def _check_text(errors, value, path, kind, require_letter=True):
    min_len, max_len = model.TEXT_LIMITS[kind]
    return _check_text_range(
        errors, value, path, min_len, max_len, require_letter=require_letter
    )


def _check_keys(errors, raw, path, required, allowed):
    if not isinstance(raw, dict):
        _add(errors, path, "debe ser un objeto JSON")
        return False
    for key in sorted(set(raw) - set(allowed), key=str):
        _add(errors, path, f"campo desconocido: '{key}'")
    for key in sorted(set(required) - set(raw), key=str):
        _add(errors, path, f"falta el campo obligatorio '{key}'")
    return True


def _check_identifier(errors, value, path, pattern, label="identificador"):
    if not isinstance(value, str) or not value.strip():
        _add(errors, path, "debe ser texto no vacío")
        return False
    if not pattern.match(value):
        _add(errors, path, f"{label} inválido: '{value}'")
        return False
    return True


def _check_synonyms(errors, synonyms, path):
    if not isinstance(synonyms, dict):
        _add(errors, path, "debe ser un objeto con listas 'es' y 'en'")
        return False
    for key in sorted(set(synonyms) - set(model.SYNONYM_LANGS), key=str):
        _add(errors, f"{path}.{key}", f"idioma desconocido: '{key}' (permitidos: es, en)")
    combined = set()
    ok = True
    for lang in model.SYNONYM_LANGS:
        values = synonyms.get(lang)
        if not isinstance(values, list) or not values:
            _add(errors, f"{path}.{lang}", "debe ser una lista no vacía de sinónimos")
            ok = False
            continue
        seen = set()
        for index, item in enumerate(values):
            item_path = f"{path}.{lang}[{index}]"
            if not _check_text(errors, item, item_path, "synonym"):
                ok = False
                continue
            folded = item.strip().casefold()
            if folded in seen:
                _add(errors, item_path, "sinónimo duplicado en el mismo idioma")
                ok = False
            seen.add(folded)
            combined.add(folded)
    if len(combined) > model.MAX_SYNONYMS_TOTAL:
        _add(
            errors,
            path,
            f"demasiados sinónimos (máximo {model.MAX_SYNONYMS_TOTAL} en total ES+EN)",
        )
        ok = False
    return ok


def _check_format(errors, format_spec, path):
    if not isinstance(format_spec, dict):
        _add(errors, path, "debe ser un objeto de formato")
        return False
    ok = True
    for key in sorted(set(format_spec) - set(model.FORMAT_ALLOWED_FIELDS), key=str):
        _add(errors, path, f"campo de formato desconocido: '{key}'")
        ok = False
    format_type = format_spec.get("type")
    if format_type not in model.FORMAT_TYPES:
        _add(
            errors,
            f"{path}.type",
            f"tipo de formato no válido: '{format_type}' "
            f"(permitidos: {', '.join(model.FORMAT_TYPES)})",
        )
        ok = False
    if "decimal_places" in format_spec:
        value = format_spec["decimal_places"]
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 10:
            _add(errors, f"{path}.decimal_places", "debe ser un entero entre 0 y 10")
            ok = False
    if "currency_code" in format_spec:
        value = format_spec["currency_code"]
        if not isinstance(value, str) or not re.match(r"^[A-Za-z]{3}$", value):
            _add(errors, f"{path}.currency_code", "debe ser un código de moneda de 3 letras")
            ok = False
    for key in ("hide_group_separator", "abbreviation"):
        if key in format_spec and not isinstance(format_spec[key], bool):
            _add(errors, f"{path}.{key}", "debe ser booleano")
            ok = False
    return ok


def build_gold_inventory(gold_metadata):
    """Return ``{table_name: {lower_column_name: actual_column_name}}``."""
    inventory = {}
    for table_name, table in gold_metadata["tables"].items():
        inventory[table_name] = {
            column_name.lower(): column_name for column_name in table["columns"]
        }
    return inventory


def _strip_sql_literals(expression):
    """Replace SQL string literals, quoted identifiers and comments with spaces."""
    result = []
    index = 0
    length = len(expression)
    while index < length:
        char = expression[index]
        if char in ("'", '"', "`"):
            quote = char
            index += 1
            while index < length:
                if expression[index] == quote:
                    if index + 1 < length and expression[index + 1] == quote:
                        index += 2
                        continue
                    index += 1
                    break
                index += 1
            result.append(" ")
            continue
        if char == "-" and index + 1 < length and expression[index + 1] == "-":
            while index < length and expression[index] not in "\r\n":
                index += 1
            result.append(" ")
            continue
        if char == "/" and index + 1 < length and expression[index + 1] == "*":
            end = expression.find("*/", index + 2)
            index = length if end == -1 else end + 2
            result.append(" ")
            continue
        result.append(char)
        index += 1
    return "".join(result)


def _check_expression_features(errors, path, stripped):
    """Reject metric view features that require DBR > 17.3."""
    # The catalog placeholder is the only allowed ${...} token; replace it
    # before checking so other ${...} parameters are still rejected.
    sanitized = stripped.replace(model.CATALOG_PLACEHOLDER, model.DEFAULT_CATALOG)
    for label, pattern in _ABOVE_17_3_PATTERNS:
        if pattern.search(sanitized):
            _add(
                errors,
                path,
                f"{label} no permitido: requiere DBR > 17.3",
            )


_TABLE_REFERENCE_PATTERN = re.compile(
    r"(?i)\b(?:FROM|JOIN)\s+([^\s,;()]+)"
)


def _check_table_references(errors, path, stripped, inventory):
    """Reject gold table references after FROM/JOIN that are not catalog-qualified."""
    seen = set()
    for match in _TABLE_REFERENCE_PATTERN.finditer(stripped):
        reference_token = match.group(1)
        if reference_token.startswith("${"):
            if reference_token.startswith(model.CATALOG_PLACEHOLDER + "."):
                remainder = reference_token[len(model.CATALOG_PLACEHOLDER) + 1:]
                parts = remainder.split(".")
                if (
                    len(parts) == 2
                    and parts[0].lower() == model.ALLOWED_LAYER
                    and parts[1].lower() in inventory
                ):
                    continue
            key = ("placeholder", reference_token.lower())
            if key not in seen:
                seen.add(key)
                _add(
                    errors,
                    path,
                    f"referencia a tabla no válida en expresión: '{reference_token}' "
                    f"(usar {model.CATALOG_PLACEHOLDER}.gold.<tabla>)",
                )
            continue
        last_part = reference_token.split(".")[-1].lower()
        if last_part in inventory:
            key = ("unqualified", last_part)
            if key not in seen:
                seen.add(key)
                _add(
                    errors,
                    path,
                    "referencia a tabla gold sin cualificar con "
                    f"{model.CATALOG_PLACEHOLDER}.gold.<tabla>: '{reference_token}'",
                )


def _validate_expression(
    errors, path, expression, scope_tables, known_names, inventory
):
    """Check SQL column references against the gold inventory and join aliases."""
    if not isinstance(expression, str) or not expression.strip():
        return
    stripped = _strip_sql_literals(expression)
    _check_expression_features(errors, path, stripped)
    _check_table_references(errors, path, stripped, inventory)
    sanitized = stripped.replace(model.CATALOG_PLACEHOLDER, model.DEFAULT_CATALOG)
    seen_errors = set()
    for match in _IDENTIFIER_CHAIN_PATTERN.finditer(sanitized):
        chain = match.group(0)
        end = match.end()
        remainder = sanitized[end:].lstrip()
        if "." not in chain:
            lower = chain.lower()
            if remainder.startswith("("):
                continue
            if lower in _SQL_KEYWORDS or lower in known_names:
                continue
            if chain in scope_tables or chain in inventory:
                continue
            if lower in _FORBIDDEN_COLUMNS_LOWER:
                key = ("forbidden", chain)
                if key not in seen_errors:
                    seen_errors.add(key)
                    _add(
                        errors,
                        path,
                        "referencia a columna prohibida por privacidad "
                        "(ver model.FORBIDDEN_COLUMNS)",
                    )
                continue
            if lower in _EXPORT_ONLY_LOWER:
                key = ("export", lower)
                if key not in seen_errors:
                    seen_errors.add(key)
                    _add(
                        errors,
                        path,
                        f"la columna '{chain}' es derivada solo del export PBI "
                        "y no existe en gold",
                    )
                continue
            found = False
            for table_name in scope_tables.values():
                if table_name and lower in inventory[table_name]:
                    found = True
                    break
            if found:
                continue
            key = ("unknown", lower)
            if key not in seen_errors:
                seen_errors.add(key)
                _add(errors, path, f"referencia a columna desconocida: '{chain}'")
            continue
        parts = chain.split(".")
        first = parts[0]
        if first in scope_tables:
            target = scope_tables[first]
            if target is None:
                continue
            broken = False
            for middle in parts[1:-1]:
                if middle in scope_tables and scope_tables[middle] is not None:
                    target = scope_tables[middle]
                else:
                    key = ("alias", chain)
                    if key not in seen_errors:
                        seen_errors.add(key)
                        _add(
                            errors,
                            path,
                            f"referencia calificada desconocida: '{chain}' "
                            "(alias intermedio no declarado)",
                        )
                    broken = True
                    break
            if broken:
                continue
            column = parts[-1]
            lower = column.lower()
            if lower in _FORBIDDEN_COLUMNS_LOWER:
                key = ("forbidden", chain)
                if key not in seen_errors:
                    seen_errors.add(key)
                    _add(
                        errors,
                        path,
                        "referencia a columna prohibida por privacidad "
                        "(ver model.FORBIDDEN_COLUMNS)",
                    )
                continue
            if lower in _EXPORT_ONLY_LOWER:
                key = ("export", lower)
                if key not in seen_errors:
                    seen_errors.add(key)
                    _add(
                        errors,
                        path,
                        f"la columna '{column}' es derivada solo del export PBI "
                        "y no existe en gold",
                    )
                continue
            if lower not in inventory[target]:
                key = ("unknown_col", chain)
                if key not in seen_errors:
                    seen_errors.add(key)
                    _add(
                        errors,
                        path,
                        f"la columna '{column}' no existe en gold.{target} "
                        f"(referencia '{chain}')",
                    )
                continue
            continue
        if (
            len(parts) == 3
            and parts[1] == model.ALLOWED_LAYER
            and (
                parts[0] == model.CATALOG_PLACEHOLDER
                or parts[0] in _KNOWN_CATALOG_ALIASES
            )
            and parts[2] in inventory
        ):
            continue
        key = ("alias", chain)
        if key not in seen_errors:
            seen_errors.add(key)
            _add(
                errors,
                path,
                f"referencia calificada desconocida: '{chain}' (alias no declarado)",
            )


def _check_source(errors, source, path, inventory):
    if not _check_keys(
        errors, source, path, model.SOURCE_REQUIRED_FIELDS, model.SOURCE_ALLOWED_FIELDS
    ):
        return None
    schema = source.get("schema", model.ALLOWED_LAYER)
    if schema != model.ALLOWED_LAYER:
        if schema in model.FORBIDDEN_LAYERS:
            _add(
                errors,
                f"{path}.schema",
                f"no se permiten tablas de '{schema}'; solo se expone la capa gold",
            )
        else:
            _add(errors, f"{path}.schema", f"debe ser '{model.ALLOWED_LAYER}'")
    table = source.get("table")
    if not isinstance(table, str) or not table.strip():
        _add(errors, f"{path}.table", "debe ser texto no vacío")
        return None
    if table not in inventory:
        _add(
            errors,
            f"{path}.table",
            f"la tabla '{table}' no existe en gold (inventario offline)",
        )
        return None
    return table


def _collect_joins(errors, raw_joins, path, inventory, source_table, scope, join_tables):
    """Validate joins recursively and populate ``scope`` (alias -> table)."""
    if not isinstance(raw_joins, list):
        _add(errors, path, "debe ser una lista de joins")
        return []
    join_checks = []
    for index, join in enumerate(raw_joins):
        join_path = f"{path}[{index}]"
        if not _check_keys(
            errors, join, join_path, model.JOIN_REQUIRED_FIELDS, model.JOIN_ALLOWED_FIELDS
        ):
            continue
        name = join.get("name")
        table = _check_source(errors, join.get("source"), f"{join_path}.source", inventory)
        if table:
            join_tables.add(table)
        if isinstance(name, str) and model.NAME_PATTERN.match(name):
            if name == "source" or name == source_table or name in scope:
                _add(
                    errors,
                    f"{join_path}.name",
                    f"alias de join duplicado o reservado: '{name}'",
                )
            else:
                scope[name] = table
        else:
            _add(
                errors,
                f"{join_path}.name",
                "debe ser un identificador en minúsculas (letras, dígitos y guion bajo)",
            )
        if _check_text(errors, join.get("on"), f"{join_path}.on", "join.on"):
            join_checks.append((f"{join_path}.on", join.get("on")))
        nested = join.get("joins")
        if nested is not None:
            join_checks.extend(
                _collect_joins(
                    errors,
                    nested,
                    f"{join_path}.joins",
                    inventory,
                    source_table,
                    scope,
                    join_tables,
                )
            )
    return join_checks


def validate_metric_view_yaml_sync(views, yamls, yaml_files, errors):
    """Check versioned YAML artifacts match the deterministic render byte-for-byte."""
    for stem in sorted(views):
        raw = views[stem]
        label = yaml_files.get(
            stem,
            f"{model.METRIC_VIEWS_YAML_DIR}/{stem}{model.METRIC_VIEW_YAML_SUFFIX}",
        )
        if not isinstance(raw, dict):
            continue
        try:
            expected = render.render_versioned_metric_view(raw)
        except (KeyError, TypeError, ValueError):
            # Shape errors are reported by the metric view validator.
            continue
        if stem not in yamls:
            _add(
                errors,
                label,
                f"falta el YAML versionado de la metric view '{stem}' "
                "(regenerar con cli.py render)",
            )
            continue
        if render.normalize_yaml_text(yamls[stem]) != expected:
            _add(
                errors,
                label,
                "el YAML versionado no coincide con el render determinista del JSON "
                "(regenerar con cli.py render)",
            )
    for stem in sorted(set(yamls) - set(views)):
        label = yaml_files.get(
            stem,
            f"{model.METRIC_VIEWS_YAML_DIR}/{stem}{model.METRIC_VIEW_YAML_SUFFIX}",
        )
        _add(
            errors,
            label,
            f"YAML versionado sin JSON fuente en metric_views/{stem}.json",
        )


def validate_metric_views(
    views, view_files, yamls, yaml_files, inventory, parity_kpi_ids, errors, warnings
):
    """Validate the metric view JSON definitions and collect coverage info."""
    info = {
        "names": [],
        "names_set": set(),
        "dimensions": set(),
        "measures": set(),
        "parity_kpis": {},
        "parity_kpi_paths": {},
        "source_tables": set(),
        "join_tables": set(),
        "joined_tables": set(),
        "views": {},
        "duplicate_parity_kpis": set(),
    }
    for stem in sorted(views):
        raw = views[stem]
        label = view_files.get(stem, f"{model.METRIC_VIEWS_DIR}/{stem}.json")
        if not _check_keys(
            errors,
            raw,
            label,
            model.METRIC_VIEW_REQUIRED_FIELDS,
            model.METRIC_VIEW_ALLOWED_FIELDS,
        ):
            continue
        schema_version = raw.get("schema_version")
        if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
            _add(
                errors,
                f"{label}.schema_version",
                f"debe ser el entero {model.SCHEMA_VERSION}",
            )
        name = raw.get("name")
        name_ok = _check_identifier(
            errors,
            name,
            f"{label}.name",
            model.NAME_PATTERN,
            "nombre de metric view",
        )
        if name_ok and name != stem:
            _add(
                errors,
                f"{label}.name",
                f"debe coincidir con el nombre del fichero '{stem}'",
            )
        if name_ok:
            if name in info["names_set"]:
                _add(errors, f"{label}.name", f"metric view duplicada: '{name}'")
            else:
                info["names"].append(name)
                info["names_set"].add(name)
        _check_text(errors, raw.get("display_name"), f"{label}.display_name", "display_name")
        _check_text(errors, raw.get("comment"), f"{label}.comment", "view.comment")
        _check_synonyms(errors, raw.get("synonyms"), f"{label}.synonyms")
        source_table = _check_source(errors, raw.get("source"), f"{label}.source", inventory)
        if source_table:
            info["source_tables"].add(source_table)
        scope = {}
        if source_table:
            scope["source"] = source_table
            scope[source_table] = source_table
        join_tables = set()
        join_checks = []
        raw_joins = raw.get("joins")
        if raw_joins is not None:
            join_checks = _collect_joins(
                errors,
                raw_joins,
                f"{label}.joins",
                inventory,
                source_table,
                scope,
                join_tables,
            )
        info["join_tables"].update(join_tables)
        if join_tables:
            info["joined_tables"].update(join_tables)
            if source_table:
                info["joined_tables"].add(source_table)
        view_dimensions = set()
        view_measures = set()
        view_parity = []
        member_names = set()
        members = {}
        for kind, field_name, required, allowed in (
            ("dimension", "dimensions", model.DIMENSION_REQUIRED_FIELDS, model.DIMENSION_ALLOWED_FIELDS),
            ("measure", "measures", model.MEASURE_REQUIRED_FIELDS, model.MEASURE_ALLOWED_FIELDS),
        ):
            raw_members = raw.get(field_name)
            if not isinstance(raw_members, list):
                _add(errors, f"{label}.{field_name}", "debe ser una lista")
                continue
            if not raw_members:
                _add(
                    errors,
                    f"{label}.{field_name}",
                    f"debe declarar al menos un elemento en {field_name}",
                )
                continue
            for index, member in enumerate(raw_members):
                member_path = f"{label}.{field_name}[{index}]"
                if not _check_keys(errors, member, member_path, required, allowed):
                    continue
                member_name = member.get("name")
                name_valid = _check_identifier(
                    errors,
                    member_name,
                    f"{member_path}.name",
                    model.NAME_PATTERN,
                    f"nombre de {kind}",
                )
                if name_valid:
                    folded = member_name.casefold()
                    if folded in member_names:
                        _add(
                            errors,
                            f"{member_path}.name",
                            f"nombre duplicado entre dimensiones y medidas: '{member_name}'",
                        )
                    else:
                        member_names.add(folded)
                        members[folded] = member_name
                _check_text(errors, member.get("expr"), f"{member_path}.expr", "expr")
                _check_text(
                    errors,
                    member.get("display_name"),
                    f"{member_path}.display_name",
                    "display_name",
                )
                _check_text(errors, member.get("comment"), f"{member_path}.comment", "field.comment")
                _check_synonyms(errors, member.get("synonyms"), f"{member_path}.synonyms")
                if kind == "measure":
                    _check_format(errors, member.get("format"), f"{member_path}.format")
                    parity_kpi = member.get("parity_kpi")
                    if parity_kpi is not None:
                        if not isinstance(parity_kpi, str) or not model.SLUG_PATTERN.match(parity_kpi):
                            _add(
                                errors,
                                f"{member_path}.parity_kpi",
                                "debe ser un identificador de KPI (slug) no vacío",
                            )
                        else:
                            if parity_kpi in info["parity_kpis"]:
                                info["duplicate_parity_kpis"].add(parity_kpi)
                                _add(
                                    errors,
                                    f"{member_path}.parity_kpi",
                                    f"KPI de paridad duplicado: '{parity_kpi}'",
                                )
                            else:
                                info["parity_kpis"][parity_kpi] = (name, member_name)
                                info["parity_kpi_paths"][parity_kpi] = (
                                    f"{member_path}.parity_kpi"
                                )
                                view_parity.append(parity_kpi)
                else:
                    if "format" in member and member["format"] is not None:
                        _check_format(errors, member.get("format"), f"{member_path}.format")
                if name_valid:
                    if kind == "dimension":
                        view_dimensions.add(member_name)
                    else:
                        view_measures.add(member_name)
        known_names = {member.casefold() for member in members}
        # Validate expressions now that all member names are known.
        for kind, field_name in (("dimension", "dimensions"), ("measure", "measures")):
            raw_members = raw.get(field_name)
            if not isinstance(raw_members, list):
                continue
            for index, member in enumerate(raw_members):
                if not isinstance(member, dict):
                    continue
                _validate_expression(
                    errors,
                    f"{label}.{field_name}[{index}].expr",
                    member.get("expr"),
                    scope,
                    known_names,
                    inventory,
                )
        if raw.get("filter") is not None:
            _check_text(errors, raw.get("filter"), f"{label}.filter", "filter")
            _validate_expression(
                errors, f"{label}.filter", raw.get("filter"), scope, known_names, inventory
            )
        for join_path, on_expression in join_checks:
            _validate_expression(
                errors, join_path, on_expression, scope, known_names, inventory
            )
        info["dimensions"].update(view_dimensions)
        info["measures"].update(view_measures)
        if name_ok:
            info["views"][name] = {
                "source_table": source_table,
                "join_tables": set(join_tables),
                "dimensions": set(view_dimensions),
                "measures": set(view_measures),
                "parity_kpis": list(view_parity),
            }

    count = len(views)
    if count < model.METRIC_VIEWS_MIN or count > model.METRIC_VIEWS_MAX:
        _add(
            errors,
            model.METRIC_VIEWS_DIR,
            f"se requieren entre {model.METRIC_VIEWS_MIN} y {model.METRIC_VIEWS_MAX} "
            f"metric views; hay {count}",
        )
    missing_kpis = [
        kpi for kpi in model.REQUIRED_DASHBOARD_KPIS if kpi not in info["parity_kpis"]
    ]
    if missing_kpis:
        _add(
            errors,
            f"{model.METRIC_VIEWS_DIR}.measures.parity_kpi",
            "faltan medidas para los KPIs del dashboard: " + ", ".join(missing_kpis),
        )
    if parity_kpi_ids is None:
        if info["parity_kpis"]:
            _warn(
                warnings,
                model.BENCHMARK_PARITY_FILE,
                "no se puede comprobar que los parity_kpi existan en benchmark/parity.json "
                "(sección ausente)",
            )
    else:
        for kpi, kpi_path in sorted(info["parity_kpi_paths"].items()):
            if kpi not in parity_kpi_ids:
                _add(
                    errors,
                    kpi_path,
                    f"el KPI de paridad '{kpi}' no existe en benchmark/parity.json",
                )
    missing_dimensions = [
        dimension
        for dimension in model.REQUIRED_METRIC_VIEW_DIMENSIONS
        if dimension not in info["dimensions"]
    ]
    if missing_dimensions:
        _add(
            errors,
            f"{model.METRIC_VIEWS_DIR}.dimensions",
            "faltan dimensiones obligatorias para el agente y el benchmark: "
            + ", ".join(missing_dimensions),
        )
    skill_ok = False
    for view in info["views"].values():
        involved = set()
        if view["source_table"]:
            involved.add(view["source_table"])
        involved.update(view["join_tables"])
        if set(model.REQUIRED_SKILL_DIMENSIONS) <= view["dimensions"] and set(
            model.REQUIRED_SKILL_TABLES
        ) <= involved:
            skill_ok = True
            break
    if not skill_ok:
        _add(
            errors,
            model.METRIC_VIEWS_DIR,
            "las metric views de skills deben usar fact_offer_skills y dim_skill_list "
            "(como origen o join) y exponer las dimensiones skill y skill_category",
        )
    validate_metric_view_yaml_sync(views, yamls, yaml_files, errors)
    return info


def validate_parity(parity, errors):
    """Validate the dashboard parity reference file."""
    info = {"kpi_ids": set(), "kpi_count": 0, "data_date": None}
    label = model.BENCHMARK_PARITY_FILE
    if not _check_keys(
        errors, parity, label, model.PARITY_REQUIRED_FIELDS, model.PARITY_ALLOWED_FIELDS
    ):
        return info
    schema_version = parity.get("schema_version")
    if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
        _add(errors, f"{label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
    data_date = parity.get("data_date")
    if not isinstance(data_date, str) or not model.DATE_PATTERN.match(data_date):
        _add(errors, f"{label}.data_date", "debe ser una fecha YYYY-MM-DD")
    else:
        info["data_date"] = data_date
    _check_text_range(errors, parity.get("source"), f"{label}.source", 1, 200, require_letter=False)
    tolerances = parity.get("tolerances")
    if not isinstance(tolerances, dict):
        _add(errors, f"{label}.tolerances", "debe ser un objeto de tolerancias")
    else:
        for key in sorted(set(tolerances) - set(model.PARITY_TOLERANCE_KEYS), key=str):
            _add(errors, f"{label}.tolerances", f"tolerancia desconocida: '{key}'")
        for key in model.PARITY_TOLERANCE_KEYS:
            entry = tolerances.get(key)
            if not isinstance(entry, dict):
                _add(errors, f"{label}.tolerances.{key}", "falta la tolerancia (objeto)")
                continue
            absolute = entry.get("absolute")
            if not _is_number(absolute) or absolute < 0:
                _add(
                    errors,
                    f"{label}.tolerances.{key}.absolute",
                    "debe ser un número mayor o igual que 0",
                )
            _check_text_range(
                errors,
                entry.get("note"),
                f"{label}.tolerances.{key}.note",
                1,
                300,
                require_letter=False,
            )
    kpis = parity.get("kpis")
    if not isinstance(kpis, list) or not kpis:
        _add(errors, f"{label}.kpis", "debe ser una lista no vacía de KPIs")
        return info
    for index, kpi in enumerate(kpis):
        kpi_path = f"{label}.kpis[{index}]"
        if not _check_keys(
            errors,
            kpi,
            kpi_path,
            model.PARITY_KPI_REQUIRED_FIELDS,
            model.PARITY_KPI_ALLOWED_FIELDS,
        ):
            continue
        kpi_id = kpi.get("id")
        if not _check_identifier(errors, kpi_id, f"{kpi_path}.id", model.SLUG_PATTERN, "id de KPI"):
            kpi_id = None
        elif kpi_id in info["kpi_ids"]:
            _add(errors, f"{kpi_path}.id", f"KPI duplicado: '{kpi_id}'")
        else:
            info["kpi_ids"].add(kpi_id)
        _check_text(errors, kpi.get("label"), f"{kpi_path}.label", "kpi.label")
        _check_text(errors, kpi.get("definition"), f"{kpi_path}.definition", "kpi.definition")
        _check_text(errors, kpi.get("sql"), f"{kpi_path}.sql", "kpi.sql")
        value = kpi.get("value")
        if not (_is_number(value) or (isinstance(value, str) and value.strip())):
            _add(errors, f"{kpi_path}.value", "debe ser un número finito o texto no vacío")
        _check_text(errors, kpi.get("unit"), f"{kpi_path}.unit", "kpi.unit")
        tolerance = kpi.get("tolerance")
        if not _is_number(tolerance) or tolerance < 0:
            _add(errors, f"{kpi_path}.tolerance", "debe ser un número mayor o igual que 0")
        _check_text(errors, kpi.get("measured_from"), f"{kpi_path}.measured_from", "kpi.measured_from")
        kpi_date = kpi.get("data_date")
        if not isinstance(kpi_date, str) or not model.DATE_PATTERN.match(kpi_date):
            _add(errors, f"{kpi_path}.data_date", "debe ser una fecha YYYY-MM-DD")
        elif info["data_date"] and kpi_date != info["data_date"]:
            _add(
                errors,
                f"{kpi_path}.data_date",
                f"debe coincidir con data_date del fichero ({info['data_date']})",
            )
        _check_text(errors, kpi.get("dashboard_ref"), f"{kpi_path}.dashboard_ref", "kpi.dashboard_ref")
        if "notes" in kpi:
            _check_text_range(errors, kpi["notes"], f"{kpi_path}.notes", 1, 2000, require_letter=False)
        if "comparison" in kpi:
            _check_text_range(errors, kpi["comparison"], f"{kpi_path}.comparison", 1, 200, require_letter=False)
        if "source_columns" in kpi:
            columns = kpi["source_columns"]
            if not isinstance(columns, list) or not columns:
                _add(errors, f"{kpi_path}.source_columns", "debe ser una lista no vacía")
            else:
                for col_index, column in enumerate(columns):
                    if not isinstance(column, str) or not column.strip():
                        _add(
                            errors,
                            f"{kpi_path}.source_columns[{col_index}]",
                            "debe ser texto no vacío",
                        )
        if "source_table" in kpi:
            _check_text_range(errors, kpi["source_table"], f"{kpi_path}.source_table", 1, 200, require_letter=False)
        for ref_field in ("metric_view", "measure"):
            if ref_field not in kpi:
                continue
            ref_value = kpi[ref_field]
            if ref_value is None:
                continue
            if (
                not isinstance(ref_value, str)
                or not model.NAME_PATTERN.match(ref_value)
            ):
                _add(
                    errors,
                    f"{kpi_path}.{ref_field}",
                    "debe ser un identificador snake_case o null",
                )
        if kpi.get("metric_view") is None and kpi.get("measure") is not None:
            _add(
                errors,
                f"{kpi_path}.measure",
                "requiere 'metric_view' no nulo",
            )
        if kpi.get("metric_view") is not None and kpi.get("measure") is None:
            _add(
                errors,
                f"{kpi_path}.measure",
                "debe informar la medida de la metric view referenciada (o null en ambos)",
            )
    info["kpi_count"] = len(kpis)
    missing_kpis = [
        kpi for kpi in model.REQUIRED_DASHBOARD_KPIS if kpi not in info["kpi_ids"]
    ]
    if missing_kpis:
        _add(
            errors,
            f"{label}.kpis",
            "faltan KPIs de referencia obligatorios: " + ", ".join(missing_kpis),
        )
    return info


def validate_parity_references(parity, views_present, views_info, errors):
    """Check optional parity KPI metric_view/measure references against declared views."""
    if not views_present or not isinstance(parity, dict):
        return
    kpis = parity.get("kpis")
    if not isinstance(kpis, list):
        return
    label = model.BENCHMARK_PARITY_FILE
    for index, kpi in enumerate(kpis):
        if not isinstance(kpi, dict):
            continue
        view_name = kpi.get("metric_view")
        measure_name = kpi.get("measure")
        if view_name is None:
            continue
        path = f"{label}.kpis[{index}].metric_view"
        if not isinstance(view_name, str) or view_name not in views_info["names_set"]:
            _add(
                errors,
                path,
                f"metric view no declarada en metric_views/*.json: '{view_name}'",
            )
            continue
        if isinstance(measure_name, str):
            view_info = views_info["views"].get(view_name)
            if view_info is None or measure_name not in view_info["measures"]:
                _add(
                    errors,
                    f"{label}.kpis[{index}].measure",
                    f"la medida '{measure_name}' no está declarada en la "
                    f"metric view '{view_name}'",
                )


def validate_certification(certification, views_info, views_present, inventory, errors):
    """Validate certification.json against gold inventory and declared views."""
    info = {"tables": [], "metric_views": []}
    label = model.CERTIFICATION_FILE
    if not _check_keys(
        errors,
        certification,
        label,
        model.CERTIFICATION_REQUIRED_FIELDS,
        model.CERTIFICATION_ALLOWED_FIELDS,
    ):
        return info
    schema_version = certification.get("schema_version")
    if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
        _add(errors, f"{label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
    if certification.get("tag_key") != model.CERTIFICATION_TAG_KEY:
        _add(
            errors,
            f"{label}.tag_key",
            f"debe ser '{model.CERTIFICATION_TAG_KEY}'",
        )
    if certification.get("tag_value") != model.CERTIFICATION_TAG_VALUE:
        _add(
            errors,
            f"{label}.tag_value",
            f"debe ser '{model.CERTIFICATION_TAG_VALUE}'",
        )
    objects = certification.get("objects")
    if not isinstance(objects, list) or not objects:
        _add(errors, f"{label}.objects", "debe ser una lista no vacía de objetos a certificar")
        return info
    seen = set()
    for index, obj in enumerate(objects):
        path = f"{label}.objects[{index}]"
        if not _check_keys(
            errors,
            obj,
            path,
            model.CERTIFICATION_OBJECT_REQUIRED_FIELDS,
            model.CERTIFICATION_OBJECT_ALLOWED_FIELDS,
        ):
            continue
        object_type = obj.get("type")
        if object_type not in model.CERTIFICATION_OBJECT_TYPES:
            _add(
                errors,
                f"{path}.type",
                f"tipo de objeto no certificable: '{object_type}' "
                "(permitidos: table, metric_view)",
            )
            continue
        name = obj.get("name")
        if not isinstance(name, str) or not name.strip():
            _add(errors, f"{path}.name", "debe ser texto no vacío")
            continue
        _check_text(errors, obj.get("reason"), f"{path}.reason", "reason")
        if object_type == "table":
            schema = obj.get("schema")
            if not isinstance(schema, str) or not schema.strip():
                _add(errors, f"{path}.schema", "falta el campo obligatorio 'schema'")
                continue
            if schema != model.ALLOWED_LAYER:
                if schema in model.FORBIDDEN_LAYERS:
                    _add(
                        errors,
                        f"{path}.schema",
                        f"no se certifican tablas de '{schema}'; solo gold",
                    )
                else:
                    _add(errors, f"{path}.schema", f"debe ser '{model.ALLOWED_LAYER}'")
                continue
            if name not in inventory:
                _add(
                    errors,
                    f"{path}.name",
                    f"objeto fuente/referenciado ausente: la tabla 'gold.{name}' "
                    "no existe en el inventario gold",
                )
                continue
            key = ("table", "gold", name)
            if key in seen:
                _add(errors, path, f"objeto duplicado en la certificación: 'gold.{name}'")
                continue
            seen.add(key)
            info["tables"].append(name)
        else:
            schema = obj.get("schema")
            if schema is not None and schema != model.ALLOWED_LAYER:
                _add(errors, f"{path}.schema", f"debe ser '{model.ALLOWED_LAYER}'")
                continue
            if not views_present:
                _add(
                    errors,
                    f"{path}.name",
                    f"referencia rota: la metric view '{name}' no está declarada "
                    "en metric_views (sección ausente)",
                )
                continue
            if name not in views_info["names_set"]:
                _add(
                    errors,
                    f"{path}.name",
                    f"referencia rota: la metric view '{name}' no está declarada "
                    "en metric_views/*.json",
                )
                continue
            key = ("metric_view", name)
            if key in seen:
                _add(errors, path, f"objeto duplicado en la certificación: '{name}'")
                continue
            seen.add(key)
            info["metric_views"].append(name)
    if views_present:
        missing = [
            name
            for name in sorted(views_info["names_set"])
            if name not in info["metric_views"]
        ]
        if missing:
            _add(
                errors,
                f"{label}.objects",
                "todas las metric views declaradas deben certificarse; faltan: "
                + ", ".join(missing),
            )
    return info


def _check_domain_object(
    errors,
    obj,
    path,
    views_present,
    views_info,
    inventory,
    agent_present,
    agent_name,
):
    if not _check_keys(
        errors,
        obj,
        path,
        model.DOMAIN_OBJECT_REQUIRED_FIELDS,
        model.DOMAIN_OBJECT_ALLOWED_FIELDS,
    ):
        return None
    object_type = obj.get("type")
    if object_type not in model.DOMAIN_OBJECT_TYPES:
        _add(
            errors,
            f"{path}.type",
            f"tipo de objeto no válido: '{object_type}' "
            f"(permitidos: {', '.join(model.DOMAIN_OBJECT_TYPES)})",
        )
        return None
    if object_type != "table" and "schema" in obj:
        _add(
            errors,
            f"{path}.schema",
            "solo permitido en objetos de tipo 'table'",
        )
    name = obj.get("name")
    if not isinstance(name, str) or not name.strip():
        _add(errors, f"{path}.name", "debe ser texto no vacío")
        return None
    if object_type == "catalog":
        if name != model.CATALOG_PLACEHOLDER:
            _add(
                errors,
                f"{path}.name",
                f"el catálogo debe declararse como '{model.CATALOG_PLACEHOLDER}' "
                "para parametrizar dev/prod",
            )
            return None
    elif object_type == "schema":
        if name != model.ALLOWED_LAYER:
            if name in model.FORBIDDEN_LAYERS:
                _add(
                    errors,
                    f"{path}.name",
                    f"no se expone el esquema '{name}'; solo gold",
                )
            else:
                _add(errors, f"{path}.name", f"debe ser '{model.ALLOWED_LAYER}'")
            return None
    elif object_type == "table":
        schema = obj.get("schema")
        if not isinstance(schema, str) or not schema.strip():
            _add(errors, f"{path}.schema", "falta el campo obligatorio 'schema'")
            return None
        if schema != model.ALLOWED_LAYER:
            if schema in model.FORBIDDEN_LAYERS:
                _add(errors, f"{path}.schema", f"no se expone la capa '{schema}'; solo gold")
            else:
                _add(errors, f"{path}.schema", f"debe ser '{model.ALLOWED_LAYER}'")
            return None
        if name not in inventory:
            _add(
                errors,
                f"{path}.name",
                f"objeto fuente/referenciado ausente: la tabla 'gold.{name}' "
                "no existe en el inventario gold",
            )
            return None
    elif object_type == "metric_view":
        if not views_present:
            _add(
                errors,
                f"{path}.name",
                f"referencia rota: la metric view '{name}' no está declarada "
                "en metric_views (sección ausente)",
            )
            return None
        if name not in views_info["names_set"]:
            _add(
                errors,
                f"{path}.name",
                f"referencia rota: la metric view '{name}' no está declarada "
                "en metric_views/*.json",
            )
            return None
    elif object_type == "agent":
        if not agent_present:
            _add(
                errors,
                f"{path}.name",
                f"referencia rota: el agente '{name}' no está declarado en "
                "agents/agent.json (sección ausente)",
            )
            return None
        if agent_name is None or name != agent_name:
            _add(
                errors,
                f"{path}.name",
                f"referencia rota: el agente '{name}' no coincide con el agente declarado",
            )
            return None
    return (object_type, name)


def validate_domains(
    domains,
    views_present,
    views_info,
    inventory,
    agent_present,
    agent_name,
    errors,
):
    """Validate ontology/domains.json."""
    info = {"names": [], "objects": []}
    label = model.DOMAINS_FILE
    if not _check_keys(
        errors, domains, label, model.DOMAINS_REQUIRED_FIELDS, model.DOMAINS_ALLOWED_FIELDS
    ):
        return info
    schema_version = domains.get("schema_version")
    if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
        _add(errors, f"{label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
    raw_domains = domains.get("domains")
    if not isinstance(raw_domains, list) or not raw_domains:
        _add(errors, f"{label}.domains", "debe ser una lista no vacía de dominios")
        return info
    seen = set()
    for index, domain in enumerate(raw_domains):
        path = f"{label}.domains[{index}]"
        if not _check_keys(
            errors, domain, path, model.DOMAIN_REQUIRED_FIELDS, model.DOMAIN_ALLOWED_FIELDS
        ):
            continue
        name = domain.get("name")
        if _check_identifier(errors, name, f"{path}.name", model.NAME_PATTERN, "nombre de dominio"):
            if name in seen:
                _add(errors, f"{path}.name", f"dominio duplicado: '{name}'")
            else:
                seen.add(name)
                info["names"].append(name)
        _check_text(errors, domain.get("display_name"), f"{path}.display_name", "display_name")
        _check_text(errors, domain.get("description"), f"{path}.description", "domain.description")
        _check_identifier(errors, domain.get("tag_key"), f"{path}.tag_key", model.NAME_PATTERN, "tag_key")
        _check_synonyms(errors, domain.get("synonyms"), f"{path}.synonyms")
        objects = domain.get("objects")
        if not isinstance(objects, list) or not objects:
            _add(errors, f"{path}.objects", "debe ser una lista no vacía de objetos del dominio")
            continue
        object_seen = set()
        for obj_index, obj in enumerate(objects):
            obj_path = f"{path}.objects[{obj_index}]"
            result = _check_domain_object(
                errors,
                obj,
                obj_path,
                views_present,
                views_info,
                inventory,
                agent_present,
                agent_name,
            )
            if result is None:
                continue
            if result in object_seen:
                _add(errors, obj_path, f"objeto duplicado en el dominio: '{result[1]}'")
            else:
                object_seen.add(result)
                info["objects"].append(result)
    return info


def validate_pages(
    pages,
    page_files,
    domains_present,
    domains_info,
    views_present,
    views_info,
    inventory,
    agent_present,
    agent_name,
    errors,
):
    """Validate ontology/pages/*.json."""
    info = {"names": []}
    if not pages:
        return info
    domain_names = set(domains_info["names"])
    seen = set()
    for stem in sorted(pages):
        raw = pages[stem]
        label = page_files.get(stem, f"{model.PAGES_DIR}/{stem}.json")
        if not _check_keys(
            errors, raw, label, model.PAGE_REQUIRED_FIELDS, model.PAGE_ALLOWED_FIELDS
        ):
            continue
        schema_version = raw.get("schema_version")
        if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
            _add(errors, f"{label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
        name = raw.get("name")
        if _check_identifier(errors, name, f"{label}.name", model.NAME_PATTERN, "nombre de Page"):
            if name != stem:
                _add(errors, f"{label}.name", f"debe coincidir con el nombre del fichero '{stem}'")
            if name in seen:
                _add(errors, f"{label}.name", f"Page duplicada: '{name}'")
            else:
                seen.add(name)
                info["names"].append(name)
        _check_text(errors, raw.get("display_name"), f"{label}.display_name", "display_name")
        _check_text(errors, raw.get("description"), f"{label}.description", "page.description")
        domain = raw.get("domain")
        if not isinstance(domain, str) or not domain.strip():
            _add(errors, f"{label}.domain", "debe ser texto no vacío")
        elif domain == model.SYSTEM_DOMAIN_NAME:
            # Pages may use the existing Databricks system domain General
            # (system.general_domain) without declaring a custom domain.
            pass
        elif not domains_present:
            _add(
                errors,
                f"{label}.domain",
                "referencia rota: falta ontology/domains.json para validar el dominio",
            )
        elif domain not in domain_names:
            _add(errors, f"{label}.domain", f"dominio no declarado: '{domain}'")
        _check_synonyms(errors, raw.get("synonyms"), f"{label}.synonyms")
        _check_text(errors, raw.get("body"), f"{label}.body", "page.body")
        state = raw.get("state")
        if state not in model.PAGE_STATES:
            _add(
                errors,
                f"{label}.state",
                f"estado no válido: '{state}' (permitidos: {', '.join(model.PAGE_STATES)})",
            )
        related = raw.get("related_objects")
        if related is not None:
            if not isinstance(related, list):
                _add(errors, f"{label}.related_objects", "debe ser una lista de objetos")
            else:
                object_seen = set()
                for obj_index, obj in enumerate(related):
                    obj_path = f"{label}.related_objects[{obj_index}]"
                    result = _check_domain_object(
                        errors,
                        obj,
                        obj_path,
                        views_present,
                        views_info,
                        inventory,
                        agent_present,
                        agent_name,
                    )
                    if result is None:
                        continue
                    if result in object_seen:
                        _add(errors, obj_path, f"objeto duplicado en related_objects: '{result[1]}'")
                    else:
                        object_seen.add(result)
    return info


def _check_agent_join_side(
    errors, side, path, views_present, views_info, inventory
):
    if not _check_keys(
        errors,
        side,
        path,
        model.AGENT_JOIN_SIDE_REQUIRED_FIELDS,
        model.AGENT_JOIN_SIDE_ALLOWED_FIELDS,
    ):
        return None, None
    side_type = side.get("type")
    if side_type not in model.AGENT_JOIN_SIDE_TYPES:
        _add(
            errors,
            f"{path}.type",
            f"tipo no válido: '{side_type}' (permitidos: table, metric_view)",
        )
        return None, None
    name = side.get("name")
    if not isinstance(name, str) or not name.strip():
        _add(errors, f"{path}.name", "debe ser texto no vacío")
        return None, None
    if side_type == "table":
        if name not in inventory:
            _add(
                errors,
                f"{path}.name",
                f"objeto fuente/referenciado ausente: la tabla 'gold.{name}' "
                "no existe en el inventario gold",
            )
            return None, None
        return "table", name
    if not views_present:
        _add(
            errors,
            f"{path}.name",
            f"referencia rota: la metric view '{name}' no está declarada "
            "en metric_views (sección ausente)",
        )
        return None, None
    if name not in views_info["names_set"]:
        _add(
            errors,
            f"{path}.name",
            f"referencia rota: la metric view '{name}' no está declarada "
            "en metric_views/*.json",
        )
        return None, None
    return "metric_view", name


def validate_agents(
    agent,
    instructions,
    sample_questions,
    joins,
    views_present,
    views_info,
    certification_present,
    certification_info,
    inventory,
    errors,
):
    """Validate the Genie Agent configuration files under agents/."""
    info = {"name": None, "tables": [], "metric_views": [], "object_count": 0}
    label = model.AGENT_FILE
    if not _check_keys(
        errors, agent, label, model.AGENT_REQUIRED_FIELDS, model.AGENT_ALLOWED_FIELDS
    ):
        return info
    schema_version = agent.get("schema_version")
    if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
        _add(errors, f"{label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
    name = agent.get("name")
    if _check_identifier(errors, name, f"{label}.name", model.NAME_PATTERN, "nombre del agente"):
        info["name"] = name
    _check_text(errors, agent.get("title"), f"{label}.title", "agent.title")
    _check_text(errors, agent.get("description"), f"{label}.description", "agent.description")
    data_sources = agent.get("data_sources")
    tables = []
    metric_views = []
    if not _check_keys(
        errors,
        data_sources,
        f"{label}.data_sources",
        model.AGENT_DATA_SOURCES_REQUIRED_FIELDS,
        model.AGENT_DATA_SOURCES_ALLOWED_FIELDS,
    ):
        data_sources = None
    if isinstance(data_sources, dict):
        raw_tables = data_sources.get("tables")
        if not isinstance(raw_tables, list) or not raw_tables:
            _add(errors, f"{label}.data_sources.tables", "debe ser una lista no vacía de tablas gold")
        else:
            seen_tables = set()
            for index, table in enumerate(raw_tables):
                path = f"{label}.data_sources.tables[{index}]"
                if not isinstance(table, str) or not table.strip():
                    _add(errors, path, "debe ser texto no vacío")
                    continue
                if table in seen_tables:
                    _add(errors, path, f"tabla duplicada: '{table}'")
                    continue
                seen_tables.add(table)
                if table not in inventory:
                    _add(
                        errors,
                        path,
                        f"objeto fuente/referenciado ausente: la tabla 'gold.{table}' "
                        "no existe en el inventario gold",
                    )
                    continue
                tables.append(table)
        raw_views = data_sources.get("metric_views")
        if not isinstance(raw_views, list) or not raw_views:
            _add(
                errors,
                f"{label}.data_sources.metric_views",
                "debe ser una lista no vacía de metric views",
            )
        else:
            seen_views = set()
            for index, view in enumerate(raw_views):
                path = f"{label}.data_sources.metric_views[{index}]"
                if not isinstance(view, str) or not view.strip():
                    _add(errors, path, "debe ser texto no vacío")
                    continue
                if view in seen_views:
                    _add(errors, path, f"metric view duplicada: '{view}'")
                    continue
                seen_views.add(view)
                if not views_present:
                    _add(
                        errors,
                        path,
                        f"referencia rota: la metric view '{view}' no está declarada "
                        "en metric_views (sección ausente)",
                    )
                    continue
                if view not in views_info["names_set"]:
                    _add(
                        errors,
                        path,
                        f"referencia rota: la metric view '{view}' no está declarada "
                        "en metric_views/*.json",
                    )
                    continue
                metric_views.append(view)
    if certification_present:
        for index, table in enumerate(tables):
            if table not in certification_info["tables"]:
                _add(
                    errors,
                    f"{label}.data_sources.tables[{index}]",
                    f"la tabla 'gold.{table}' no está certificada en certification.json",
                )
        for index, view in enumerate(metric_views):
            if view not in certification_info["metric_views"]:
                _add(
                    errors,
                    f"{label}.data_sources.metric_views[{index}]",
                    f"la metric view '{view}' no está certificada en certification.json",
                )
    else:
        _add(
            errors,
            label,
            "falta certification.json para validar que los objetos del agente estén certificados",
        )
    object_count = len(tables) + len(metric_views)
    if object_count > model.AGENT_MAX_OBJECTS:
        _add(
            errors,
            f"{label}.data_sources",
            f"el agente declara {object_count} objetos; el límite del producto es "
            f"{model.AGENT_MAX_OBJECTS}",
        )
    info["tables"] = tables
    info["metric_views"] = metric_views
    info["object_count"] = object_count

    expected_files = (
        ("instructions_file", "instructions.md"),
        ("sample_questions_file", "sample_questions.json"),
        ("joins_file", "joins.json"),
    )
    for field_name, expected in expected_files:
        value = agent.get(field_name)
        if value != expected:
            _add(
                errors,
                f"{label}.{field_name}",
                f"debe ser '{expected}'",
            )

    if instructions is None:
        _add(errors, model.AGENT_INSTRUCTIONS_FILE, "falta el fichero de instrucciones del agente")
    else:
        _check_text(errors, instructions, model.AGENT_INSTRUCTIONS_FILE, "instructions")

    if sample_questions is None:
        _add(
            errors,
            model.AGENT_SAMPLE_QUESTIONS_FILE,
            "falta el fichero de preguntas de ejemplo del agente",
        )
    else:
        sq_label = model.AGENT_SAMPLE_QUESTIONS_FILE
        if _check_keys(
            errors,
            sample_questions,
            sq_label,
            model.AGENT_SAMPLE_QUESTIONS_REQUIRED_FIELDS,
            model.AGENT_SAMPLE_QUESTIONS_ALLOWED_FIELDS,
        ):
            schema_version = sample_questions.get("schema_version")
            if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
                _add(errors, f"{sq_label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
            questions = sample_questions.get("questions")
            if not isinstance(questions, list) or len(questions) < model.AGENT_SAMPLE_QUESTIONS_MIN:
                _add(
                    errors,
                    f"{sq_label}.questions",
                    f"debe ser una lista de al menos {model.AGENT_SAMPLE_QUESTIONS_MIN} preguntas",
                )
            else:
                for index, question in enumerate(questions):
                    path = f"{sq_label}.questions[{index}]"
                    if not _check_keys(
                        errors,
                        question,
                        path,
                        model.AGENT_SAMPLE_QUESTION_FIELDS,
                        model.AGENT_SAMPLE_QUESTION_ALLOWED_FIELDS,
                    ):
                        continue
                    _check_text(errors, question.get("es"), f"{path}.es", "question.es")
                    _check_text(errors, question.get("en"), f"{path}.en", "question.en")

    if joins is None:
        _add(errors, model.AGENT_JOINS_FILE, "falta el fichero de joins del agente")
    else:
        joins_label = model.AGENT_JOINS_FILE
        if _check_keys(
            errors,
            joins,
            joins_label,
            model.AGENT_JOINS_REQUIRED_FIELDS,
            model.AGENT_JOINS_ALLOWED_FIELDS,
        ):
            schema_version = joins.get("schema_version")
            if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
                _add(errors, f"{joins_label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
            raw_joins = joins.get("joins")
            if not isinstance(raw_joins, list) or not raw_joins:
                _add(errors, f"{joins_label}.joins", "debe ser una lista no vacía de joins")
            else:
                seen_joins = set()
                for index, join in enumerate(raw_joins):
                    path = f"{joins_label}.joins[{index}]"
                    if not _check_keys(
                        errors,
                        join,
                        path,
                        model.AGENT_JOIN_REQUIRED_FIELDS,
                        model.AGENT_JOIN_ALLOWED_FIELDS,
                    ):
                        continue
                    join_name = join.get("name")
                    if _check_identifier(
                        errors, join_name, f"{path}.name", model.NAME_PATTERN, "nombre de join"
                    ):
                        if join_name in seen_joins:
                            _add(errors, f"{path}.name", f"join duplicado: '{join_name}'")
                        else:
                            seen_joins.add(join_name)
                    left_type, left_name = _check_agent_join_side(
                        errors,
                        join.get("left"),
                        f"{path}.left",
                        views_present,
                        views_info,
                        inventory,
                    )
                    right_type, right_name = _check_agent_join_side(
                        errors,
                        join.get("right"),
                        f"{path}.right",
                        views_present,
                        views_info,
                        inventory,
                    )
                    if join.get("cardinality") not in model.AGENT_JOIN_CARDINALITIES:
                        _add(
                            errors,
                            f"{path}.cardinality",
                            f"cardinalidad no válida: '{join.get('cardinality')}' "
                            f"(permitidas: {', '.join(model.AGENT_JOIN_CARDINALITIES)})",
                        )
                    on_text = join.get("on")
                    if _check_text(errors, on_text, f"{path}.on", "join.on"):
                        if left_type == "table" and right_type == "table":
                            scope = {
                                left_name: left_name,
                                right_name: right_name,
                            }
                            _validate_expression(
                                errors,
                                f"{path}.on",
                                on_text,
                                scope,
                                set(),
                                inventory,
                            )
    return info


def validate_benchmark(
    questions_raw,
    parity_info,
    parity_present,
    views_present,
    views_info,
    inventory,
    errors,
    warnings,
):
    """Validate benchmark/questions.json structure, coverage and filters/joins."""
    info = {
        "total": 0,
        "complex": 0,
        "complex_pct": 0.0,
        "categories": {},
        "mandatory_examples": [],
        "statuses": {},
    }
    label = model.BENCHMARK_QUESTIONS_FILE
    if not _check_keys(
        errors,
        questions_raw,
        label,
        model.BENCHMARK_REQUIRED_FIELDS,
        model.BENCHMARK_ALLOWED_FIELDS,
    ):
        return info
    schema_version = questions_raw.get("schema_version")
    if not isinstance(schema_version, int) or isinstance(schema_version, bool) or schema_version != model.SCHEMA_VERSION:
        _add(errors, f"{label}.schema_version", f"debe ser el entero {model.SCHEMA_VERSION}")
    questions = questions_raw.get("questions")
    if not isinstance(questions, list):
        _add(errors, f"{label}.questions", "debe ser una lista de preguntas")
        return info
    total = len(questions)
    info["total"] = total
    if total < model.BENCHMARK_MIN_QUESTIONS or total > model.BENCHMARK_MAX_QUESTIONS:
        _add(
            errors,
            f"{label}.questions",
            f"se requieren entre {model.BENCHMARK_MIN_QUESTIONS} y "
            f"{model.BENCHMARK_MAX_QUESTIONS} preguntas; hay {total}",
        )
    declared_dimensions = set(views_info["dimensions"]) if views_present else set()
    declared_joined = set(views_info["joined_tables"]) if views_present else set()
    if not views_present:
        _add(
            errors,
            label,
            "no hay metric views declaradas para validar las dimensiones y cruces del benchmark",
        )
    parity_kpi_ids = parity_info["kpi_ids"] if parity_present else None
    seen_ids = set()
    seen_examples = set()
    categories = {}
    statuses = {}
    complex_count = 0
    for index, question in enumerate(questions):
        path = f"{label}.questions[{index}]"
        if not _check_keys(
            errors,
            question,
            path,
            model.BENCHMARK_QUESTION_REQUIRED_FIELDS,
            model.BENCHMARK_QUESTION_ALLOWED_FIELDS,
        ):
            continue
        qid = question.get("id")
        if _check_identifier(errors, qid, f"{path}.id", model.SLUG_PATTERN, "id de pregunta"):
            if qid in seen_ids:
                _add(errors, f"{path}.id", f"id de pregunta duplicado: '{qid}'")
            else:
                seen_ids.add(qid)
        category = question.get("category")
        if category not in model.BENCHMARK_CATEGORIES:
            _add(
                errors,
                f"{path}.category",
                f"categoría no válida: '{category}' "
                f"(permitidas: {', '.join(model.BENCHMARK_CATEGORIES)})",
            )
        else:
            categories[category] = categories.get(category, 0) + 1
        wording = question.get("question")
        if _check_keys(
            errors,
            wording,
            f"{path}.question",
            model.BENCHMARK_QUESTION_FIELDS,
            model.BENCHMARK_QUESTION_FIELDS,
        ):
            _check_text(errors, wording.get("es"), f"{path}.question.es", "question.es")
            _check_text(errors, wording.get("en"), f"{path}.question.en", "question.en")
        filter_dimensions = set()
        filters = question.get("filters")
        if not isinstance(filters, list):
            _add(errors, f"{path}.filters", "debe ser una lista de filtros")
            filters = []
        else:
            for filter_index, filter_spec in enumerate(filters):
                filter_path = f"{path}.filters[{filter_index}]"
                if not _check_keys(
                    errors,
                    filter_spec,
                    filter_path,
                    model.BENCHMARK_FILTER_REQUIRED_FIELDS,
                    model.BENCHMARK_FILTER_ALLOWED_FIELDS,
                ):
                    continue
                dimension = filter_spec.get("dimension")
                if _check_identifier(
                    errors, dimension, f"{filter_path}.dimension", model.NAME_PATTERN, "dimensión"
                ):
                    filter_dimensions.add(dimension)
                    if views_present and dimension not in declared_dimensions:
                        _add(
                            errors,
                            f"{filter_path}.dimension",
                            f"dimensión no declarada en las metric views: '{dimension}'",
                        )
                operator = filter_spec.get("operator")
                if operator not in model.BENCHMARK_FILTER_OPERATORS:
                    _add(
                        errors,
                        f"{filter_path}.operator",
                        f"operador no válido: '{operator}' "
                        f"(permitidos: {', '.join(model.BENCHMARK_FILTER_OPERATORS)})",
                    )
                value = filter_spec.get("value")
                value_ok = _is_scalar_value(value)
                if isinstance(value, list):
                    value_ok = bool(value) and all(_is_scalar_value(item) for item in value)
                if not value_ok:
                    _add(
                        errors,
                        f"{filter_path}.value",
                        "debe ser un valor escalar o una lista no vacía de valores",
                    )
        tables = question.get("tables")
        table_set = set()
        if not isinstance(tables, list) or not tables:
            _add(errors, f"{path}.tables", "debe ser una lista no vacía de tablas gold")
        else:
            for table_index, table in enumerate(tables):
                table_path = f"{path}.tables[{table_index}]"
                if not isinstance(table, str) or not table.strip():
                    _add(errors, table_path, "debe ser texto no vacío")
                    continue
                if table in table_set:
                    _add(errors, table_path, f"tabla duplicada: '{table}'")
                    continue
                table_set.add(table)
                if table not in inventory:
                    _add(
                        errors,
                        table_path,
                        f"tabla gold desconocida: '{table}' (inventario offline)",
                    )
        joins = question.get("joins")
        join_set = set()
        if not isinstance(joins, list):
            _add(errors, f"{path}.joins", "debe ser una lista de tablas unidas (puede estar vacía)")
            joins = []
        else:
            for join_index, join_table in enumerate(joins):
                join_path = f"{path}.joins[{join_index}]"
                if not isinstance(join_table, str) or not join_table.strip():
                    _add(errors, join_path, "debe ser texto no vacío")
                    continue
                if join_table in join_set:
                    _add(errors, join_path, f"tabla de join duplicada: '{join_table}'")
                    continue
                join_set.add(join_table)
                if join_table not in inventory:
                    _add(
                        errors,
                        join_path,
                        f"tabla gold desconocida en joins: '{join_table}'",
                    )
                if join_table not in table_set:
                    _add(
                        errors,
                        join_path,
                        f"la tabla de join '{join_table}' debe figurar también en tables",
                    )
                if views_present and join_table not in declared_joined:
                    _add(
                        errors,
                        join_path,
                        f"cruce no soportado por las metric views: '{join_table}' "
                        "no participa en ningún join declarado",
                    )
        group_by = question.get("group_by")
        group_dimensions = set()
        if group_by is not None:
            if not isinstance(group_by, list):
                _add(errors, f"{path}.group_by", "debe ser una lista de dimensiones")
            else:
                for group_index, dimension in enumerate(group_by):
                    group_path = f"{path}.group_by[{group_index}]"
                    if _check_identifier(
                        errors,
                        dimension,
                        group_path,
                        model.NAME_PATTERN,
                        "dimensión",
                    ):
                        if dimension in group_dimensions:
                            _add(errors, group_path, f"dimensión duplicada: '{dimension}'")
                        group_dimensions.add(dimension)
                        if views_present and dimension not in declared_dimensions:
                            _add(
                                errors,
                                group_path,
                                f"dimensión no declarada en las metric views: '{dimension}'",
                            )
        expected = question.get("expected")
        if _check_keys(
            errors,
            expected,
            f"{path}.expected",
            model.BENCHMARK_EXPECTED_REQUIRED_FIELDS,
            model.BENCHMARK_EXPECTED_ALLOWED_FIELDS,
        ):
            value = expected.get("value")
            if not (
                _is_number(value)
                or (isinstance(value, str) and value.strip())
            ):
                _add(
                    errors,
                    f"{path}.expected.value",
                    "debe ser un número finito o texto no vacío",
                )
            _check_text(errors, expected.get("unit"), f"{path}.expected.unit", "expected.unit")
            source = expected.get("source")
            if _check_text(
                errors, source, f"{path}.expected.source", "expected.source"
            ):
                if isinstance(source, str) and source.startswith("parity.json#"):
                    kpi_id = source.split("#", 1)[1]
                    if parity_present and kpi_id not in parity_kpi_ids:
                        _add(
                            errors,
                            f"{path}.expected.source",
                            f"KPI inexistente en benchmark/parity.json: '{kpi_id}'",
                        )
                    elif not parity_present:
                        _warn(
                            warnings,
                            f"{path}.expected.source",
                            "no se puede verificar la referencia a parity.json "
                            "(sección ausente)",
                        )
        tolerance = question.get("tolerance")
        if not _is_number(tolerance) or tolerance < 0:
            _add(errors, f"{path}.tolerance", "debe ser un número mayor o igual que 0")
        _check_text(errors, question.get("owner"), f"{path}.owner", "owner")
        status = question.get("status")
        if status not in model.BENCHMARK_STATUSES:
            _add(
                errors,
                f"{path}.status",
                f"estado no válido: '{status}' "
                f"(permitidos: {', '.join(model.BENCHMARK_STATUSES)})",
            )
        else:
            statuses[status] = statuses.get(status, 0) + 1
        for optional_text in ("reference", "notes"):
            if optional_text in question:
                _check_text_range(
                    errors,
                    question[optional_text],
                    f"{path}.{optional_text}",
                    1,
                    1000,
                    require_letter=False,
                )
        mandatory_example = question.get("mandatory_example")
        if mandatory_example is not None:
            if mandatory_example not in model.REQUIRED_BENCHMARK_EXAMPLES:
                _add(
                    errors,
                    f"{path}.mandatory_example",
                    f"ejemplo obligatorio desconocido: '{mandatory_example}' "
                    f"(permitidos: {', '.join(model.REQUIRED_BENCHMARK_EXAMPLES)})",
                )
            elif mandatory_example in seen_examples:
                _add(
                    errors,
                    f"{path}.mandatory_example",
                    f"ejemplo obligatorio duplicado: '{mandatory_example}'",
                )
            else:
                seen_examples.add(mandatory_example)
                question_dimensions = filter_dimensions | group_dimensions
                missing = sorted(
                    set(model.MANDATORY_EXAMPLE_DIMENSIONS[mandatory_example])
                    - question_dimensions
                )
                if missing:
                    _add(
                        errors,
                        f"{path}.mandatory_example",
                        f"el ejemplo obligatorio '{mandatory_example}' debe incluir "
                        "las dimensiones: " + ", ".join(missing),
                    )
        is_complex = len(filters) >= 2 or len(join_set) >= 1 or len(table_set) >= 2
        if is_complex:
            complex_count += 1
    info["complex"] = complex_count
    info["complex_pct"] = round(100.0 * complex_count / total, 1) if total else 0.0
    info["categories"] = categories
    info["mandatory_examples"] = sorted(seen_examples)
    info["statuses"] = statuses
    if total:
        missing_categories = [
            category for category in model.BENCHMARK_CATEGORIES if category not in categories
        ]
        if missing_categories:
            _add(
                errors,
                f"{label}.questions",
                "faltan categorías del benchmark: " + ", ".join(missing_categories),
            )
        if complex_count * 2 < total:
            _add(
                errors,
                f"{label}.questions",
                "al menos el 50 % de las preguntas deben combinar 2+ filtros o "
                f"cruzar tablas (actual: {complex_count}/{total})",
            )
        missing_examples = [
            example
            for example in model.REQUIRED_BENCHMARK_EXAMPLES
            if example not in seen_examples
        ]
        if missing_examples:
            _add(
                errors,
                f"{label}.questions",
                "faltan ejemplos obligatorios de RF-10: " + ", ".join(missing_examples),
            )
    return info


def _iter_strings(value, path):
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            child_path = f"{path}.{key}"
            if isinstance(key, str):
                yield f"{child_path}.<key>", key
            yield from _iter_strings(item, child_path)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _iter_strings(item, f"{path}[{index}]")


def _allows_forbidden_column(label, path):
    """The T-01 parity reference explains in prose why the column is excluded."""
    if label != model.BENCHMARK_PARITY_FILE:
        return False
    return (
        path == f"{label}.privacy"
        or path == f"{label}.notes"
        or path.startswith(f"{label}.notes[")
    )


def check_privacy(files, errors):
    """Scan every loaded configuration file for secrets, PII and forbidden columns."""
    for label in sorted(files):
        payload = files[label]
        for path, text in _iter_strings(payload, label):
            for rule_label, patterns in model.PRIVACY_RULES:
                found = False
                for pattern in patterns:
                    if pattern.search(text):
                        _add(
                            errors,
                            path,
                            f"contenido no permitido: posible {rule_label} (privacidad)",
                        )
                        found = True
                        break
                if found:
                    break
            if not _allows_forbidden_column(label, path):
                for _, pattern in model.FORBIDDEN_COLUMN_PATTERNS:
                    if pattern.search(text):
                        _add(
                            errors,
                            path,
                            "contenido no permitido: columna prohibida por privacidad "
                            "(ver model.FORBIDDEN_COLUMNS)",
                        )
                        break


def _pages_use_only_system_domain(bundle):
    """Return True when present Pages only reference the system domain General."""
    if not bundle.pages:
        return False
    for raw in bundle.pages.values():
        if not isinstance(raw, dict) or raw.get("domain") != model.SYSTEM_DOMAIN_NAME:
            return False
    return True


def validate_bundle(bundle, gold_metadata, require_complete=False):
    """Validate a loaded configuration bundle against the gold inventory."""
    inventory = build_gold_inventory(gold_metadata)
    errors = []
    warnings = []
    if not bundle.present_sections:
        _add(
            errors,
            "config_dir",
            "el directorio no contiene ninguna sección de ontología reconocible",
        )
    for section in bundle.missing_sections:
        label = model.SECTION_LABELS[section]
        if section == "domains" and _pages_use_only_system_domain(bundle):
            # Domain approval is pending (RF-8): Pages live in the existing
            # system domain General (system.general_domain); no custom domain
            # section is required.
            _warn(
                warnings,
                label,
                "sección 'domains' opcional: las Pages usan el dominio de sistema "
                f"'{model.SYSTEM_DOMAIN_NAME}' ({model.SYSTEM_DOMAIN_TAG_KEY}); "
                "no se declara dominio propio",
            )
        elif require_complete:
            _add(
                errors,
                label,
                f"falta la sección obligatoria '{section}' (modo --require-complete)",
            )
        elif section == "metric_views":
            _add(
                errors,
                label,
                "falta la sección núcleo 'metric_views' (obligatoria también en "
                "validación parcial; contenido real en T-03)",
            )
        else:
            _warn(
                warnings,
                label,
                f"sección pendiente (sin ficheros todavía): '{section}'; "
                "se valida solo lo presente",
            )
    parity_present = bundle.has_section("benchmark_parity")
    parity_info = (
        validate_parity(bundle.benchmark_parity, errors)
        if parity_present
        else {"kpi_ids": set(), "kpi_count": 0, "data_date": None}
    )
    views_present = bool(bundle.metric_views) or bool(bundle.metric_view_yamls)
    views_info = (
        validate_metric_views(
            bundle.metric_views,
            bundle.metric_view_files,
            bundle.metric_view_yamls,
            bundle.metric_view_yaml_files,
            inventory,
            parity_info["kpi_ids"] if parity_present else None,
            errors,
            warnings,
        )
        if views_present
        else {
            "names": [],
            "names_set": set(),
            "dimensions": set(),
            "measures": set(),
            "parity_kpis": {},
            "parity_kpi_paths": {},
            "source_tables": set(),
            "join_tables": set(),
            "joined_tables": set(),
            "views": {},
            "duplicate_parity_kpis": set(),
        }
    )
    if parity_present:
        validate_parity_references(
            bundle.benchmark_parity, views_present, views_info, errors
        )
    certification_present = bundle.has_section("certification")
    certification_info = (
        validate_certification(
            bundle.certification, views_info, views_present, inventory, errors
        )
        if certification_present
        else {"tables": [], "metric_views": []}
    )
    agent_present = bundle.has_section("agents")
    agent_info = (
        validate_agents(
            bundle.agent,
            bundle.agent_instructions,
            bundle.agent_sample_questions,
            bundle.agent_joins,
            views_present,
            views_info,
            certification_present,
            certification_info,
            inventory,
            errors,
        )
        if agent_present
        else {"name": None, "tables": [], "metric_views": [], "object_count": 0}
    )
    domains_present = bundle.has_section("domains")
    domains_info = (
        validate_domains(
            bundle.domains,
            views_present,
            views_info,
            inventory,
            agent_present,
            agent_info.get("name"),
            errors,
        )
        if domains_present
        else {"names": [], "objects": []}
    )
    pages_info = (
        validate_pages(
            bundle.pages,
            bundle.page_files,
            domains_present,
            domains_info,
            views_present,
            views_info,
            inventory,
            agent_present,
            agent_info.get("name"),
            errors,
        )
        if bundle.has_section("pages")
        else {"names": []}
    )
    benchmark_info = (
        validate_benchmark(
            bundle.benchmark_questions,
            parity_info,
            parity_present,
            views_present,
            views_info,
            inventory,
            errors,
            warnings,
        )
        if bundle.has_section("benchmark_questions")
        else {
            "total": 0,
            "complex": 0,
            "complex_pct": 0.0,
            "categories": {},
            "mandatory_examples": [],
            "statuses": {},
        }
    )
    check_privacy(bundle.files, errors)

    managed = []
    managed.extend(f"metric_view:{name}" for name in views_info["names"])
    managed.extend(f"domain:{name}" for name in domains_info["names"])
    managed.extend(f"page:{name}" for name in pages_info["names"])
    referenced = set()
    referenced.update(f"gold_table:{name}" for name in certification_info["tables"])
    referenced.update(f"gold_table:{name}" for name in agent_info.get("tables", []))
    summary = {
        "sections_present": list(bundle.present_sections),
        "sections_missing": list(bundle.missing_sections),
        "require_complete": bool(require_complete),
        "metric_views": len(views_info["names"]),
        "metric_view_names": sorted(views_info["names_set"]),
        "metric_view_yaml_files": sorted(bundle.metric_view_yamls),
        "dimensions": sorted(views_info["dimensions"]),
        "measures": len(views_info["measures"]),
        "required_dashboard_kpis_covered": sorted(
            set(model.REQUIRED_DASHBOARD_KPIS) & set(views_info["parity_kpis"])
        ),
        "certified_tables": sorted(certification_info["tables"]),
        "certified_metric_views": sorted(certification_info["metric_views"]),
        "domains": sorted(domains_info["names"]),
        "pages": sorted(pages_info["names"]),
        "agent": agent_info.get("name"),
        "agent_objects": agent_info.get("object_count", 0),
        "benchmark_questions": benchmark_info["total"],
        "benchmark_complex": benchmark_info["complex"],
        "benchmark_complex_pct": benchmark_info["complex_pct"],
        "benchmark_categories": benchmark_info["categories"],
        "benchmark_mandatory_examples": benchmark_info["mandatory_examples"],
        "benchmark_statuses": benchmark_info["statuses"],
        "parity_kpis": parity_info["kpi_count"],
        "parity_data_date": parity_info["data_date"],
        "managed_objects": sorted(managed),
        "referenced_objects": sorted(referenced),
    }
    return _report(not errors, errors, warnings, summary)


def validate_directory(config_dir, gold_metadata_path=None, require_complete=False):
    """Load a configuration directory and the gold inventory and validate them."""
    bundle = loader.load_config_dir(config_dir)
    gold_metadata = loader.load_gold_metadata(gold_metadata_path)
    return validate_bundle(bundle, gold_metadata, require_complete=require_complete)


# --- Convergence matrix ----------------------------------------------------
def _convergence_cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _header_index(header, name):
    for index, cell in enumerate(header):
        if name in cell.lower():
            return index
    return None


def _is_placeholder(value):
    return value.strip().lower() in model.PLACEHOLDERS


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
            "missing": list(model.REQUIRED_RFS),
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
            "missing": list(model.REQUIRED_RFS),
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
        if not cells or cells[0] not in model.REQUIRED_RFS:
            continue
        rf = cells[0]
        if rf in rows:
            invalid.append(f"{rf}: fila duplicada")
            continue
        rows[rf] = cells
        state = cells[state_index] if state_index < len(cells) else ""
        by_status[state] = by_status.get(state, 0) + 1
        if state not in model.ALLOWED_STATES:
            invalid.append(f"{rf}: estado no válido ({state or 'vacío'})")
        evidence = cells[evidence_index] if evidence_index < len(cells) else ""
        if state in model.EVIDENCE_REQUIRED_STATES and _is_placeholder(evidence):
            invalid.append(f"{rf}: sin evidencia para el estado {state}")
        command = cells[command_index] if command_index < len(cells) else ""
        if _is_placeholder(command):
            invalid.append(f"{rf}: sin comando ni prueba")
        if require_green and state not in model.GREEN_STATES:
            invalid.append(f"{rf}: estado {state or 'vacío'} no es verde")

    missing = [rf for rf in model.REQUIRED_RFS if rf not in rows]
    return {
        "path": str(path),
        "rows": len(rows),
        "missing": missing,
        "invalid": invalid,
        "by_status": by_status,
        "require_green": bool(require_green),
        "ok": not missing and not invalid,
    }
