"""Idempotent DDL/diff plan for the Genie ontology (spec 016, T-04).

Pure module (standard library only): no Spark, no network, no Databricks calls.
It validates the versioned configuration, compares it with a live-state snapshot
and computes the minimal set of SQL statements (metric views and certification
tags) and REST operations (domains and Pages) required to converge. Nothing is
applied here: the job wrapper reads the live state on the job cluster (never a
SQL warehouse) and executes the returned plan.

Managed objects (metric views, domains, Pages) missing in the live state are
created by the plan. Source/referenced objects (catalog, gold schema, gold
tables/columns, metric views referenced by certification or agents that are not
declared in the configuration) must exist; otherwise the plan fails without
emitting any statement or REST operation.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from genie_ontology import loader, model, render, validate

SUMMARY_KEYS: Tuple[str, ...] = (
    "metric_view_create",
    "metric_view_update",
    "certification_tag",
    "domain_create",
    "domain_update",
    "page_create",
    "page_update",
)


def _empty_summary() -> Dict[str, int]:
    return {key: 0 for key in SUMMARY_KEYS}


def _empty_live_state() -> dict:
    return {
        "catalog_exists": False,
        "schema_exists": False,
        "tables": {},
        "metric_views": {},
        "domains": [],
        "pages": [],
    }


def quote_identifier(name: str) -> str:
    """Quote a SQL identifier with backticks, doubling embedded backticks."""
    if not isinstance(name, str) or not name:
        raise ValueError("identificador vacío")
    for char in name:
        if ord(char) < 32 or ord(char) == 127:
            raise ValueError("el identificador contiene caracteres de control no permitidos")
    return "`" + name.replace("`", "``") + "`"


def quote_literal(value: str) -> str:
    """Quote a Databricks SQL string literal (backslash escape sequences)."""
    if not isinstance(value, str):
        raise ValueError("el literal SQL debe ser texto")
    escaped = []
    for char in value:
        code = ord(char)
        if char == "\\":
            escaped.append("\\\\")
        elif char == "'":
            escaped.append("\\'")
        elif char == "\n":
            escaped.append("\\n")
        elif char == "\r":
            escaped.append("\\r")
        elif char == "\t":
            escaped.append("\\t")
        elif code < 32 or code == 127:
            raise ValueError("el literal SQL contiene caracteres de control no permitidos")
        else:
            escaped.append(char)
    return "'" + "".join(escaped) + "'"


def _normalize_text(value) -> Optional[str]:
    if not isinstance(value, str):
        return None
    return render.normalize_yaml_text(value).strip()


def extract_metric_view_yaml(text) -> Optional[str]:
    """Extract the YAML body from a live view definition or DDL text."""
    if not isinstance(text, str):
        return None
    normalized = render.normalize_yaml_text(text).strip()
    if not normalized:
        return None
    if "$$" in normalized:
        start = normalized.find("$$")
        end = normalized.rfind("$$")
        if end > start:
            inner = normalized[start + 2 : end].strip()
            if inner:
                return inner
    return normalized


def _looks_like_metric_view_yaml(text) -> bool:
    """Return True when a live definition looks like a metric view YAML 1.x."""
    extracted = extract_metric_view_yaml(text)
    return bool(extracted) and extracted.lstrip().startswith("version:")


# --- Semantic comparison of live metric view YAML ---------------------------
# Unity Catalog returns the live metric view definition re-serialized (blank
# lines, plain scalars, folded long strings, and without agent metadata such as
# display_name/synonyms/format). This small YAML 1.1 subset parser lets the
# diff compare the executable definition and any metadata the live text exposes
# without adding a third-party YAML dependency.
_MEMBER_METADATA_KEYS = ("comment", "display_name", "synonyms", "format")


def _parse_double_quoted(text: str, start: int):
    out = []
    i = start + 1
    length = len(text)
    escapes = {
        "n": "\n",
        "t": "\t",
        "r": "\r",
        '"': '"',
        "\\": "\\",
        "/": "/",
        " ": " ",
        "0": "\0",
    }
    while i < length:
        char = text[i]
        if char == '"':
            return "".join(out), i + 1
        if char == "\\":
            if i + 1 >= length:
                raise ValueError("cadena YAML sin cerrar")
            nxt = text[i + 1]
            if nxt == "\n":
                i += 2
                while i < length and text[i] in " \t":
                    i += 1
                continue
            if nxt == "\r":
                i += 2
                if i < length and text[i] == "\n":
                    i += 1
                while i < length and text[i] in " \t":
                    i += 1
                continue
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
                continue
            if nxt == "x" and i + 3 < length:
                try:
                    out.append(chr(int(text[i + 2 : i + 4], 16)))
                    i += 4
                    continue
                except ValueError:
                    pass
            if nxt == "u" and i + 5 < length:
                try:
                    out.append(chr(int(text[i + 2 : i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    pass
            out.append(nxt)
            i += 2
            continue
        out.append(char)
        i += 1
    raise ValueError("cadena YAML sin cerrar")


def _parse_single_quoted(text: str, start: int):
    out = []
    i = start + 1
    length = len(text)
    while i < length:
        if text[i] == "'":
            if i + 1 < length and text[i + 1] == "'":
                out.append("'")
                i += 2
                continue
            return "".join(out), i + 1
        out.append(text[i])
        i += 1
    raise ValueError("cadena YAML sin cerrar")


def _parse_scalar(value: str):
    value = value.strip()
    if not value:
        return None
    if value.startswith('"'):
        parsed, end = _parse_double_quoted(value, 0)
        if value[end:].strip():
            raise ValueError("escalar YAML con texto sobrante")
        return parsed
    if value.startswith("'"):
        parsed, end = _parse_single_quoted(value, 0)
        if value[end:].strip():
            raise ValueError("escalar YAML con texto sobrante")
        return parsed
    if value.startswith("["):
        items, end = _parse_flow_sequence(value)
        if value[end:].strip():
            raise ValueError("lista YAML con texto sobrante")
        return items
    if value in ("true", "false"):
        return value == "true"
    return value


def _parse_flow_sequence(text: str, start: int = 0):
    items = []
    i = start + 1
    length = len(text)
    while i < length:
        while i < length and text[i] in " \t\r\n":
            i += 1
        if i < length and text[i] == "]":
            return items, i + 1
        if i < length and text[i] == '"':
            item, i = _parse_double_quoted(text, i)
        elif i < length and text[i] == "'":
            item, i = _parse_single_quoted(text, i)
        else:
            start_item = i
            while i < length and text[i] not in ",]":
                i += 1
            item = _parse_scalar(text[start_item:i])
        items.append(item)
        while i < length and text[i] in " \t\r\n":
            i += 1
        if i < length and text[i] == ",":
            i += 1
            continue
        if i < length and text[i] == "]":
            return items, i + 1
        raise ValueError("lista YAML inválida")
    raise ValueError("lista YAML sin cerrar")


def _split_mapping_entry(content: str):
    if content.startswith('"'):
        key, end = _parse_double_quoted(content, 0)
        rest = content[end:]
        if not rest.startswith(":"):
            raise ValueError("entrada YAML sin ':'")
        return key, rest[1:].strip()
    if content.startswith("'"):
        key, end = _parse_single_quoted(content, 0)
        rest = content[end:]
        if not rest.startswith(":"):
            raise ValueError("entrada YAML sin ':'")
        return key, rest[1:].strip()
    index = content.find(":")
    if index <= 0:
        raise ValueError("entrada YAML sin ':'")
    return content[:index].strip(), content[index + 1 :].strip()


def _mapping_value_is_open(content: str) -> bool:
    rest = content[2:].lstrip() if content.startswith("- ") else content
    try:
        _, value = _split_mapping_entry(rest)
    except ValueError:
        return False
    if not value.startswith('"'):
        return False
    try:
        _parse_double_quoted(value, 0)
        return False
    except ValueError:
        return True


def _plain_mapping_value(content: str):
    rest = content[2:].lstrip() if content.startswith("- ") else content
    try:
        _, value = _split_mapping_entry(rest)
    except ValueError:
        return None
    if not value or value.startswith(('"', "'", "[", "{")):
        return None
    return value


def _logical_yaml_lines(text: str):
    raw_lines = render.normalize_yaml_text(text).splitlines()
    logical = []
    index = 0
    while index < len(raw_lines):
        line = raw_lines[index]
        if not line.strip():
            index += 1
            continue
        indent = len(line) - len(line.lstrip(" "))
        content = line[indent:].rstrip()
        index += 1
        while _mapping_value_is_open(content) and index < len(raw_lines):
            content += "\n" + raw_lines[index].rstrip("\r")
            index += 1
        effective_indent = indent + 2 if content.startswith("- ") else indent
        if _plain_mapping_value(content) is not None:
            while index < len(raw_lines):
                next_line = raw_lines[index]
                if not next_line.strip():
                    break
                next_indent = len(next_line) - len(next_line.lstrip(" "))
                if next_indent <= effective_indent:
                    break
                content += " " + next_line.strip()
                index += 1
        logical.append((indent, content))
    return logical


def _parse_yaml_mapping(lines, index: int, indent: int):
    result = {}
    while index < len(lines):
        line_indent, content = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise ValueError("indentación YAML inesperada")
        if content.startswith("- ") or content == "-":
            break
        key, value = _split_mapping_entry(content)
        index += 1
        if value == "":
            if index < len(lines) and lines[index][0] > indent:
                child, index = _parse_yaml_block(lines, index, lines[index][0])
                result[key] = child
            else:
                result[key] = None
        else:
            result[key] = _parse_scalar(value)
    return result, index


def _parse_yaml_sequence(lines, index: int, indent: int):
    items = []
    while index < len(lines):
        line_indent, content = lines[index]
        if line_indent < indent:
            break
        if line_indent > indent:
            raise ValueError("indentación YAML inesperada")
        if not (content.startswith("- ") or content == "-"):
            break
        rest = content[2:].strip() if content.startswith("- ") else ""
        index += 1
        if not rest:
            if index < len(lines) and lines[index][0] > indent:
                child, index = _parse_yaml_block(lines, index, lines[index][0])
                items.append(child)
            else:
                items.append(None)
            continue
        try:
            key, value = _split_mapping_entry(rest)
        except ValueError:
            items.append(_parse_scalar(rest))
            continue
        item = {}
        if value == "":
            if index < len(lines) and lines[index][0] > indent:
                child, index = _parse_yaml_block(lines, index, lines[index][0])
                item[key] = child
            else:
                item[key] = None
        else:
            item[key] = _parse_scalar(value)
        if index < len(lines) and lines[index][0] > indent:
            extra, index = _parse_yaml_mapping(lines, index, lines[index][0])
            item.update(extra)
        items.append(item)
    return items, index


def _parse_yaml_block(lines, index: int, indent: int):
    if lines[index][1].startswith("- ") or lines[index][1] == "-":
        return _parse_yaml_sequence(lines, index, indent)
    return _parse_yaml_mapping(lines, index, indent)


def parse_metric_view_yaml_subset(text: str) -> dict:
    """Parse the YAML 1.1 subset used by rendered and live metric views."""
    logical = _logical_yaml_lines(text)
    if not logical or logical[0][0] != 0:
        raise ValueError("YAML de metric view inválido")
    parsed, index = _parse_yaml_mapping(logical, 0, 0)
    if index != len(logical) or not isinstance(parsed, dict):
        raise ValueError("YAML de metric view incompleto")
    return parsed


def _semantic_value(value):
    if isinstance(value, dict):
        return {str(key): _semantic_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_semantic_value(item) for item in value]
    if value is None or isinstance(value, bool):
        return value
    return str(value).strip()


def _synonyms_equal(left, right) -> bool:
    if not isinstance(left, list) or not isinstance(right, list):
        return _semantic_value(left) == _semantic_value(right)
    return {str(item).strip() for item in left} == {
        str(item).strip() for item in right
    }


def _member_matches(live_member, expected_member) -> bool:
    if not isinstance(live_member, dict) or not isinstance(expected_member, dict):
        return False
    for key in ("name", "expr"):
        if _semantic_value(live_member.get(key)) != _semantic_value(
            expected_member.get(key)
        ):
            return False
    for key in _MEMBER_METADATA_KEYS:
        if key not in live_member:
            continue
        if key == "synonyms":
            if not _synonyms_equal(live_member[key], expected_member.get(key)):
                return False
        elif _semantic_value(live_member[key]) != _semantic_value(
            expected_member.get(key)
        ):
            return False
    return True


def _joins_match(live_joins, expected_joins) -> bool:
    live_list = live_joins or []
    expected_list = expected_joins or []
    if not isinstance(live_list, list) or not isinstance(expected_list, list):
        return False
    if len(live_list) != len(expected_list):
        return False
    for live_join, expected_join in zip(live_list, expected_list):
        if not isinstance(live_join, dict) or not isinstance(expected_join, dict):
            return False
        for key in ("name", "source", "on"):
            if _semantic_value(live_join.get(key)) != _semantic_value(
                expected_join.get(key)
            ):
                return False
        if "joins" in live_join or "joins" in expected_join:
            if not _joins_match(live_join.get("joins"), expected_join.get("joins")):
                return False
    return True


def metric_view_definitions_match(live_text, expected_text) -> bool:
    """Compare a live metric view definition with the rendered versioned YAML.

    Exact normalized text equality is tried first (works when the live text is
    the full versioned YAML). Otherwise both texts are parsed with the subset
    parser and the executable definition is compared; metadata keys exposed by
    the live text (comment/display_name/synonyms/format) must match, while
    metadata omitted by Unity Catalog's canonical live YAML is not penalized.
    """
    live_yaml = extract_metric_view_yaml(live_text)
    if live_yaml is None:
        return False
    expected_yaml = extract_metric_view_yaml(expected_text)
    if expected_yaml is None:
        return False
    if _normalize_text(live_yaml) == _normalize_text(expected_yaml):
        return True
    try:
        live = parse_metric_view_yaml_subset(live_yaml)
        expected = parse_metric_view_yaml_subset(expected_yaml)
    except (TypeError, ValueError):
        return False
    for key in ("version", "source", "filter"):
        if _semantic_value(live.get(key)) != _semantic_value(expected.get(key)):
            return False
    if "comment" in live and _semantic_value(live.get("comment")) != _semantic_value(
        expected.get("comment")
    ):
        return False
    if not _joins_match(live.get("joins"), expected.get("joins")):
        return False
    live_dimensions = live.get("dimensions") or live.get("fields") or []
    expected_dimensions = expected.get("dimensions") or expected.get("fields") or []
    live_measures = live.get("measures") or []
    expected_measures = expected.get("measures") or []
    for live_members, expected_members in (
        (live_dimensions, expected_dimensions),
        (live_measures, expected_measures),
    ):
        if not isinstance(live_members, list) or not isinstance(expected_members, list):
            return False
        if len(live_members) != len(expected_members):
            return False
        for live_member, expected_member in zip(live_members, expected_members):
            if not _member_matches(live_member, expected_member):
                return False
    return True


_LIVE_FORMAT_TYPE_MAP = {
    "number_plain": "number",
    "number_percent": "percentage",
    "number_currency": "currency",
    "number": "number",
    "percentage": "percentage",
    "currency": "currency",
    "byte": "byte",
    "date": "date",
    "date_time": "date_time",
}


def _normalize_live_format(value):
    """Normalize Unity Catalog's column.metadata.format into the contract shape."""
    if value is None:
        return None
    if not isinstance(value, dict) or len(value) != 1:
        return {"unrecognized": value}
    kind, body = next(iter(value.items()))
    format_type = _LIVE_FORMAT_TYPE_MAP.get(str(kind), str(kind))
    normalized = {"type": format_type}
    if not isinstance(body, dict):
        return {"unrecognized": value}
    decimal_places = body.get("decimal_places")
    if isinstance(decimal_places, dict):
        places_type = str(decimal_places.get("type", "")).lower()
        if "places" in decimal_places:
            try:
                normalized["decimal_places"] = [places_type, int(decimal_places["places"])]
            except (TypeError, ValueError):
                normalized["decimal_places"] = [places_type, decimal_places.get("places")]
        else:
            normalized["decimal_places"] = [places_type]
    elif decimal_places is not None:
        normalized["decimal_places"] = decimal_places
    if "currency_code" in body and body["currency_code"] is not None:
        normalized["currency_code"] = str(body["currency_code"]).upper()
    for key in ("date_format", "time_format"):
        if key in body and body[key] is not None:
            normalized[key] = str(body[key]).lower()
    for key in ("leading_zeros", "hide_group_separator"):
        if key in body and body[key] is not None:
            normalized[key] = bool(body[key])
    if "abbreviation" in body and body["abbreviation"] is not None:
        abbreviation = body["abbreviation"]
        normalized["abbreviation"] = (
            abbreviation.lower() if isinstance(abbreviation, str) else bool(abbreviation)
        )
    handled = {
        "decimal_places",
        "currency_code",
        "date_format",
        "time_format",
        "leading_zeros",
        "hide_group_separator",
        "abbreviation",
    }
    for key, item in body.items():
        if key not in handled:
            normalized[str(key)] = item
    return normalized


def _normalize_expected_format(spec):
    if spec is None:
        return None
    if not isinstance(spec, dict):
        return {"unrecognized": spec}
    format_type = str(spec.get("type"))
    normalized = {"type": format_type}
    if "decimal_places" in spec:
        normalized["decimal_places"] = [
            model.FORMAT_DECIMAL_PLACES_TYPE,
            int(spec["decimal_places"]),
        ]
    if "currency_code" in spec:
        normalized["currency_code"] = str(spec["currency_code"]).upper()
    if format_type == "date":
        normalized["date_format"] = model.FORMAT_DATE_DEFAULT.lower()
        normalized["leading_zeros"] = True
    if "hide_group_separator" in spec:
        normalized["hide_group_separator"] = bool(spec["hide_group_separator"])
    if "abbreviation" in spec:
        abbreviation = spec["abbreviation"]
        normalized["abbreviation"] = (
            abbreviation.lower() if isinstance(abbreviation, str) else bool(abbreviation)
        )
    return normalized


def metric_view_metadata_from_detail(detail) -> Optional[dict]:
    """Extract live agent metadata from a UC ``GET /api/2.1/.../tables`` payload.

    The API exposes per-column ``metadata.display_name``, ``metadata.synonyms``
    and ``metadata.format`` plus the column comments and table comment. This is
    the read-only source used to detect metadata-only metric view changes.
    """
    if not isinstance(detail, dict):
        return None
    columns = detail.get("columns")
    if not isinstance(columns, list):
        return None
    members = {}
    for column in columns:
        if not isinstance(column, dict) or not isinstance(column.get("name"), str):
            continue
        metadata = column.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        comment = column.get("comment")
        if comment is None and isinstance(metadata.get("comment"), str):
            comment = metadata["comment"]
        display_name = metadata.get("display_name")
        synonyms = metadata.get("synonyms")
        normalized_synonyms = []
        if isinstance(synonyms, list):
            normalized_synonyms = [
                str(item).strip() for item in synonyms if isinstance(item, str)
            ]
        members[column["name"]] = {
            "comment": comment if isinstance(comment, str) else None,
            "display_name": display_name if isinstance(display_name, str) else None,
            "synonyms": normalized_synonyms,
            "format": metadata.get("format"),
        }
    table_comment = detail.get("comment")
    return {
        "comment": table_comment if isinstance(table_comment, str) else None,
        "members": members,
    }


def _member_metadata_matches(live_entry, expected_member) -> bool:
    if not isinstance(live_entry, dict) or not isinstance(expected_member, dict):
        return False
    if _normalize_text(live_entry.get("comment")) != _normalize_text(
        expected_member.get("comment")
    ):
        return False
    if live_entry.get("display_name") != expected_member.get("display_name"):
        return False
    expected_synonyms = render.combined_synonyms(expected_member.get("synonyms"))
    live_synonyms = live_entry.get("synonyms")
    if not _synonyms_equal(live_synonyms, expected_synonyms):
        return False
    return _normalize_live_format(live_entry.get("format")) == _normalize_expected_format(
        expected_member.get("format")
    )


def metric_view_metadata_matches(live_entry, raw_view: dict) -> bool:
    """Compare live agent metadata with the versioned metric view definition.

    Returns True when the snapshot carries no metadata information (legacy or
    offline snapshots: fall back to the canonical YAML comparison and the
    explicit force parameter). When metadata is present, root comment and every
    dimension/measure comment, display_name, synonyms and format must match.
    """
    if not isinstance(live_entry, dict):
        return False
    if "members" not in live_entry and "comment" not in live_entry:
        return True
    if not isinstance(raw_view, dict):
        return False
    if _normalize_text(live_entry.get("comment")) != _normalize_text(
        raw_view.get("comment")
    ):
        return False
    live_members = live_entry.get("members")
    if not isinstance(live_members, dict):
        return False
    expected_members = {}
    for key in ("dimensions", "measures"):
        for member in raw_view.get(key) or []:
            if isinstance(member, dict) and isinstance(member.get("name"), str):
                expected_members[member["name"]] = member
    if set(live_members) != set(expected_members):
        return False
    for name, expected_member in expected_members.items():
        if not _member_metadata_matches(live_members.get(name), expected_member):
            return False
    return True


def _normalize_column_list(columns, path: str) -> List[str]:
    if columns is None:
        return []
    if isinstance(columns, dict):
        return [str(name) for name in columns]
    if isinstance(columns, (set, frozenset, tuple, list)):
        names = []
        for item in columns:
            if isinstance(item, str):
                names.append(item)
            elif isinstance(item, dict) and isinstance(item.get("name"), str):
                names.append(item["name"])
            else:
                raise ValueError(
                    f"estado vivo inválido en '{path}': cada columna debe ser texto o un objeto con 'name'"
                )
        return names
    raise ValueError(f"estado vivo inválido en '{path}': se esperaba una lista o un objeto de columnas")


def _normalize_tags(tags, path: str) -> Dict[str, Any]:
    if tags is None:
        return {}
    if not isinstance(tags, dict):
        raise ValueError(f"estado vivo inválido en '{path}': 'tags' debe ser un objeto")
    return {str(key): value for key, value in tags.items()}


def normalize_live_state(raw) -> dict:
    """Validate a live-state snapshot and return the normalized shape."""
    if raw is None:
        return _empty_live_state()
    if not isinstance(raw, dict):
        raise ValueError("estado vivo inválido: debe ser un objeto JSON")
    state = _empty_live_state()
    for key in ("catalog_exists", "schema_exists"):
        if key in raw:
            if not isinstance(raw[key], bool):
                raise ValueError(f"estado vivo inválido: '{key}' debe ser booleano")
            state[key] = raw[key]

    tables_raw = raw.get("tables") or {}
    if not isinstance(tables_raw, dict):
        raise ValueError("estado vivo inválido: 'tables' debe ser un objeto")
    for name, entry in tables_raw.items():
        path = f"tables.{name}"
        if not isinstance(name, str) or not name.strip():
            raise ValueError("estado vivo inválido en 'tables': nombre de tabla vacío")
        if not isinstance(entry, dict):
            raise ValueError(f"estado vivo inválido en '{path}': debe ser un objeto")
        table_type = entry.get("table_type", entry.get("type"))
        if table_type is not None and not isinstance(table_type, str):
            raise ValueError(f"estado vivo inválido en '{path}.table_type': debe ser texto o null")
        state["tables"][name] = {
            "table_type": table_type,
            "columns": set(_normalize_column_list(entry.get("columns"), f"{path}.columns")),
            "tags": _normalize_tags(entry.get("tags"), f"{path}.tags"),
        }

    metric_views_raw = raw.get("metric_views") or {}
    if not isinstance(metric_views_raw, dict):
        raise ValueError("estado vivo inválido: 'metric_views' debe ser un objeto")
    for name, entry in metric_views_raw.items():
        path = f"metric_views.{name}"
        if not isinstance(name, str) or not name.strip():
            raise ValueError("estado vivo inválido en 'metric_views': nombre vacío")
        if not isinstance(entry, dict):
            raise ValueError(f"estado vivo inválido en '{path}': debe ser un objeto")
        view_text = entry.get("view_text")
        if view_text is None:
            view_text = entry.get("view_definition", entry.get("definition"))
        if view_text is not None and not isinstance(view_text, str):
            raise ValueError(f"estado vivo inválido en '{path}.view_text': debe ser texto o null")
        state["metric_views"][name] = {
            "type": entry.get("type", entry.get("table_type")),
            "view_text": view_text,
            "tags": _normalize_tags(entry.get("tags"), f"{path}.tags"),
        }
        if "comment" in entry:
            comment = entry.get("comment")
            if comment is not None and not isinstance(comment, str):
                raise ValueError(
                    f"estado vivo inválido en '{path}.comment': debe ser texto o null"
                )
            state["metric_views"][name]["comment"] = comment
        if "members" in entry:
            members_raw = entry.get("members")
            if not isinstance(members_raw, dict):
                raise ValueError(
                    f"estado vivo inválido en '{path}.members': debe ser un objeto"
                )
            members = {}
            for member_name, member_metadata in members_raw.items():
                if not isinstance(member_name, str) or not member_name.strip():
                    raise ValueError(
                        f"estado vivo inválido en '{path}.members': nombre vacío"
                    )
                if not isinstance(member_metadata, dict):
                    raise ValueError(
                        f"estado vivo inválido en '{path}.members.{member_name}': "
                        "debe ser un objeto"
                    )
                members[member_name] = dict(member_metadata)
            state["metric_views"][name]["members"] = members

    domains_raw = raw.get("domains") or []
    if not isinstance(domains_raw, list):
        raise ValueError("estado vivo inválido: 'domains' debe ser una lista")
    for index, domain in enumerate(domains_raw):
        if not isinstance(domain, dict):
            raise ValueError(f"estado vivo inválido en 'domains[{index}]': debe ser un objeto")
        state["domains"].append(dict(domain))

    pages_raw = raw.get("pages") or []
    if not isinstance(pages_raw, list):
        raise ValueError("estado vivo inválido: 'pages' debe ser una lista")
    for index, page in enumerate(pages_raw):
        if not isinstance(page, dict):
            raise ValueError(f"estado vivo inválido en 'pages[{index}]': debe ser un objeto")
        state["pages"].append(dict(page))
    return state


def _iter_metric_view_table_refs(raw_view: dict):
    if not isinstance(raw_view, dict):
        return
    source = raw_view.get("source")
    if isinstance(source, dict) and isinstance(source.get("table"), str):
        yield source["table"]

    def _walk(joins):
        if not isinstance(joins, list):
            return
        for join in joins:
            if not isinstance(join, dict):
                continue
            join_source = join.get("source")
            if isinstance(join_source, dict) and isinstance(join_source.get("table"), str):
                yield join_source["table"]
            yield from _walk(join.get("joins"))

    yield from _walk(raw_view.get("joins"))


def collect_referenced_gold_tables(bundle) -> List[str]:
    """Collect every gold table declared/referenced across the configuration."""
    referenced = set()
    for raw in bundle.metric_views.values():
        referenced.update(_iter_metric_view_table_refs(raw))
    if isinstance(bundle.certification, dict):
        for obj in bundle.certification.get("objects", []) or []:
            if isinstance(obj, dict) and obj.get("type") == "table" and isinstance(obj.get("name"), str):
                referenced.add(obj["name"])
    if isinstance(bundle.domains, dict):
        for domain in bundle.domains.get("domains", []) or []:
            if not isinstance(domain, dict):
                continue
            for obj in domain.get("objects", []) or []:
                if isinstance(obj, dict) and obj.get("type") == "table" and isinstance(obj.get("name"), str):
                    referenced.add(obj["name"])
    for raw_page in bundle.pages.values():
        if not isinstance(raw_page, dict):
            continue
        for obj in raw_page.get("related_objects", []) or []:
            if isinstance(obj, dict) and obj.get("type") == "table" and isinstance(obj.get("name"), str):
                referenced.add(obj["name"])
    if isinstance(bundle.agent, dict):
        data_sources = bundle.agent.get("data_sources")
        if isinstance(data_sources, dict):
            for table in data_sources.get("tables", []) or []:
                if isinstance(table, str):
                    referenced.add(table)
        joins = bundle.agent_joins
        if isinstance(joins, dict):
            for join in joins.get("joins", []) or []:
                if not isinstance(join, dict):
                    continue
                for side_name in ("left", "right"):
                    side = join.get(side_name)
                    if isinstance(side, dict) and side.get("type") == "table" and isinstance(side.get("name"), str):
                        referenced.add(side["name"])
    if isinstance(bundle.benchmark_questions, dict):
        for question in bundle.benchmark_questions.get("questions", []) or []:
            if not isinstance(question, dict):
                continue
            for table in question.get("tables", []) or []:
                if isinstance(table, str):
                    referenced.add(table)
            for table in question.get("joins", []) or []:
                if isinstance(table, str):
                    referenced.add(table)
    return sorted(referenced)


def _pages_use_system_domain(bundle) -> bool:
    for raw_page in bundle.pages.values():
        if isinstance(raw_page, dict) and raw_page.get("domain") == model.SYSTEM_DOMAIN_NAME:
            return True
    return False


def _managed_objects(bundle, report) -> List[str]:
    summary = report.get("summary") if isinstance(report, dict) else None
    if isinstance(summary, dict) and isinstance(summary.get("managed_objects"), list):
        return sorted(summary["managed_objects"])
    managed = []
    for raw in bundle.metric_views.values():
        if isinstance(raw, dict) and isinstance(raw.get("name"), str):
            managed.append(f"metric_view:{raw['name']}")
    if isinstance(bundle.domains, dict):
        for domain in bundle.domains.get("domains", []) or []:
            if isinstance(domain, dict) and isinstance(domain.get("name"), str):
                managed.append(f"domain:{domain['name']}")
    for raw_page in bundle.pages.values():
        if isinstance(raw_page, dict) and isinstance(raw_page.get("name"), str):
            managed.append(f"page:{raw_page['name']}")
    return sorted(set(managed))


def _referenced_objects(bundle) -> List[str]:
    referenced = {f"gold_table:{name}" for name in collect_referenced_gold_tables(bundle)}
    if _pages_use_system_domain(bundle):
        referenced.add(f"system_domain:{model.SYSTEM_DOMAIN_NAME}")
    return sorted(referenced)


def _invalid_plan(
    bundle,
    report,
    catalog_name,
    errors,
    warnings=None,
):
    return {
        "ok": False,
        "dry_run": True,
        "catalog": catalog_name,
        "changes": 0,
        "statements": [],
        "rest_operations": [],
        "managed_objects": _managed_objects(bundle, report) if bundle is not None else [],
        "referenced_objects": _referenced_objects(bundle) if bundle is not None else [],
        "errors": list(errors),
        "warnings": list(warnings if warnings is not None else (report or {}).get("warnings", [])),
        "summary": _empty_summary(),
    }


def _check_referenced_live_objects(bundle, gold_metadata, state, catalog_name, errors):
    if not state["catalog_exists"]:
        errors.append(
            {
                "path": "catalog",
                "message": (
                    f"objeto fuente/referenciado ausente: el catálogo '{catalog_name}' "
                    "no existe en el estado vivo"
                ),
            }
        )
        return
    if not state["schema_exists"]:
        errors.append(
            {
                "path": "schema",
                "message": (
                    f"objeto fuente/referenciado ausente: el esquema "
                    f"'{catalog_name}.gold' no existe en el estado vivo"
                ),
            }
        )
        return
    tables = gold_metadata.get("tables", {}) if isinstance(gold_metadata, dict) else {}
    for table_name in collect_referenced_gold_tables(bundle):
        if table_name not in state["tables"]:
            errors.append(
                {
                    "path": f"gold.{table_name}",
                    "message": (
                        f"objeto fuente/referenciado ausente: la tabla 'gold.{table_name}' "
                        "no existe en el estado vivo"
                    ),
                }
            )
            continue
        expected_columns = tables.get(table_name, {}).get("columns", {})
        live_columns = state["tables"][table_name]["columns"]
        missing_columns = sorted(
            column for column in expected_columns if column not in live_columns
        )
        if missing_columns:
            errors.append(
                {
                    "path": f"gold.{table_name}.columns",
                    "message": (
                        f"objeto fuente/referenciado ausente: la tabla 'gold.{table_name}' "
                        "no tiene en el estado vivo las columnas: "
                        + ", ".join(missing_columns[:10])
                    ),
                }
            )
    for view_name in sorted(
        {
            raw.get("name")
            for raw in bundle.metric_views.values()
            if isinstance(raw, dict) and isinstance(raw.get("name"), str)
        }
    ):
        if view_name in state["tables"] and view_name not in state["metric_views"]:
            errors.append(
                {
                    "path": f"gold.{view_name}",
                    "message": (
                        f"objeto gestionado conflictivo: el nombre '{view_name}' existe en el "
                        "estado vivo como tabla/vista y no como metric view"
                    ),
                }
            )
        live_view = state["metric_views"].get(view_name)
        if live_view is not None and live_view.get("type") not in (None, "METRIC_VIEW"):
            errors.append(
                {
                    "path": f"gold.{view_name}",
                    "message": (
                        f"objeto gestionado conflictivo: '{view_name}' existe en el estado vivo "
                        f"con tipo '{live_view.get('type')}' y no como metric view"
                    ),
                }
            )


def normalize_force_metric_view_metadata(spec, metric_view_names):
    """Normalize ``--force-metric-view-metadata`` (``all`` or comma names).

    Returns ``(selected_names, error)``; ``error`` is an error dict ready for
    the plan when an unknown metric view is requested.
    """
    declared = {
        name for name in (metric_view_names or []) if isinstance(name, str) and name
    }
    if spec is None:
        return set(), None
    if isinstance(spec, str):
        tokens = [part.strip() for part in spec.split(",") if part.strip()]
    elif isinstance(spec, (list, tuple, set, frozenset)):
        tokens = []
        for item in spec:
            if not isinstance(item, str):
                return set(), {
                    "path": "force_metric_view_metadata",
                    "message": "debe ser 'all' o una lista de nombres de metric view",
                }
            tokens.extend(part.strip() for part in item.split(",") if part.strip())
    else:
        return set(), {
            "path": "force_metric_view_metadata",
            "message": "debe ser 'all' o nombres de metric view separados por comas",
        }
    if not tokens:
        return set(), None
    selected = set()
    unknown = []
    for token in tokens:
        if token == "all":
            selected.update(declared)
        elif token in declared:
            selected.add(token)
        else:
            unknown.append(token)
    if unknown:
        return set(), {
            "path": "force_metric_view_metadata",
            "message": (
                "metric view(s) no declarada(s) en la configuración: "
                + ", ".join(sorted(set(unknown)))
            ),
        }
    return selected, None


def _metric_view_statements(
    bundle,
    state,
    catalog_name,
    statements,
    summary,
    errors,
    forced_metric_views=None,
):
    if not bundle.metric_views:
        return
    forced = set(forced_metric_views or ())
    for name in sorted(bundle.metric_views):
        raw = bundle.metric_views[name]
        if not isinstance(raw, dict):
            continue
        full_name = f"{catalog_name}.{model.ALLOWED_LAYER}.{name}"
        yaml_text = render.render_metric_view(raw, catalog_name)
        if "$$" in yaml_text:
            errors.append(
                {
                    "path": f"metric_views/{name}.json",
                    "message": "el YAML renderizado contiene '$$' y no puede delimitarse con $$",
                }
            )
            continue
        live = state["metric_views"].get(name)
        if live is None:
            statements.append(
                f"CREATE VIEW {full_name} WITH METRICS LANGUAGE YAML AS $${yaml_text}$$"
            )
            summary["metric_view_create"] += 1
            continue
        live_yaml = extract_metric_view_yaml(live.get("view_text"))
        needs_alter = False
        if live_yaml is None:
            # Existing metric view whose live definition could not be read:
            # replace it with the versioned definition so the job converges.
            needs_alter = True
        elif not metric_view_definitions_match(live_yaml, yaml_text):
            needs_alter = True
        elif not metric_view_metadata_matches(live, raw):
            needs_alter = True
        elif name in forced:
            needs_alter = True
        if needs_alter:
            statements.append(f"ALTER VIEW {full_name} AS $${yaml_text}$$")
            summary["metric_view_update"] += 1


def _certification_statements(bundle, state, catalog_name, statements, summary):
    if not isinstance(bundle.certification, dict):
        return
    tag_key = bundle.certification.get("tag_key", model.CERTIFICATION_TAG_KEY)
    tag_value = bundle.certification.get("tag_value", model.CERTIFICATION_TAG_VALUE)
    for obj in bundle.certification.get("objects", []) or []:
        if not isinstance(obj, dict):
            continue
        object_type = obj.get("type")
        name = obj.get("name")
        if not isinstance(name, str):
            continue
        if object_type == "table":
            live_tags = state["tables"].get(name, {}).get("tags", {})
        elif object_type == "metric_view":
            live_tags = state["metric_views"].get(name, {}).get("tags", {})
        else:
            continue
        full_name = f"{catalog_name}.{model.ALLOWED_LAYER}.{name}"
        current = live_tags.get(tag_key)
        if current == tag_value:
            continue
        if current is not None:
            # Replace only our declared certification key; foreign tags are
            # never inspected or removed.
            statements.append(
                f"UNSET TAG ON TABLE {full_name} {quote_identifier(tag_key)}"
            )
            summary["certification_tag"] += 1
        statements.append(
            f"SET TAG ON TABLE {full_name} {quote_identifier(tag_key)} = {quote_identifier(tag_value)}"
        )
        summary["certification_tag"] += 1


def _resolve_live_domains(state):
    by_tag_key = {}
    by_name = {}
    for domain in state["domains"]:
        name = domain.get("name")
        tag_key = domain.get("tag_key")
        if isinstance(name, str) and name:
            by_name[name] = domain
        if isinstance(tag_key, str) and tag_key and tag_key not in by_tag_key:
            by_tag_key[tag_key] = domain
    return by_tag_key, by_name


def domain_resource_id(name: str) -> str:
    """Return the RFC-1034 domain id derived from the declared snake_case name.

    Unity Catalog domain ids accept only lowercase letters, digits and hyphens
    (first character a letter, last an alphanumeric); the versioned contract
    keeps snake_case names, so underscores are mapped to hyphens.
    """
    if not isinstance(name, str) or not name:
        return ""
    return name.replace("_", "-").strip("-")


def _declared_domains(bundle) -> Dict[str, dict]:
    declared = {}
    if isinstance(bundle.domains, dict):
        for domain in bundle.domains.get("domains", []) or []:
            if isinstance(domain, dict) and isinstance(domain.get("name"), str):
                declared[domain["name"]] = domain
    return declared


def _plan_domains(bundle, state, rest_operations, summary, errors):
    declared = _declared_domains(bundle)
    live_by_tag, live_by_name = _resolve_live_domains(state)
    resolved = {}
    for name in sorted(declared):
        domain = declared[name]
        tag_key = domain.get("tag_key")
        description = domain.get("description")
        domain_id = domain_resource_id(name)
        resource_name = f"domains/{domain_id}"
        live = live_by_tag.get(tag_key)
        if live is None:
            if resource_name in live_by_name:
                errors.append(
                    {
                        "path": f"{model.DOMAINS_FILE}.domains.{name}",
                        "message": (
                            f"objeto gestionado conflictivo: '{resource_name}' existe en el "
                            "estado vivo con otro tag_key"
                        ),
                    }
                )
                continue
            rest_operations.append(
                {
                    "method": "POST",
                    "path": model.DOMAINS_REST_PATH,
                    "query": {"domain_id": domain_id},
                    "body": {"tag_key": tag_key, "description": description},
                }
            )
            summary["domain_create"] += 1
            resolved[name] = resource_name
            continue
        live_name = live.get("name")
        resource_name = live_name if isinstance(live_name, str) and live_name else resource_name
        resolved[name] = resource_name
        if _normalize_text(live.get("description")) != _normalize_text(description):
            rest_operations.append(
                {
                    "method": "PATCH",
                    "path": f"/api/2.0/{resource_name}",
                    "query": {"update_mask": "description"},
                    "body": {"tag_key": tag_key, "description": description},
                }
            )
            summary["domain_update"] += 1
    return declared, resolved, live_by_tag


def _page_domain_resource(
    domain_name,
    declared,
    resolved,
    live_by_tag,
    errors,
    path,
):
    if domain_name == model.SYSTEM_DOMAIN_NAME:
        live = live_by_tag.get(model.SYSTEM_DOMAIN_TAG_KEY)
        live_name = live.get("name") if isinstance(live, dict) else None
        if not isinstance(live_name, str) or not live_name:
            errors.append(
                {
                    "path": path,
                    "message": (
                        "objeto fuente/referenciado ausente: el dominio de sistema "
                        f"'{model.SYSTEM_DOMAIN_NAME}' ({model.SYSTEM_DOMAIN_TAG_KEY}) "
                        "no existe en el estado vivo"
                    ),
                }
            )
            return None
        return live_name
    if domain_name in resolved:
        return resolved[domain_name]
    if domain_name not in declared:
        errors.append(
            {
                "path": path,
                "message": f"referencia rota: dominio no declarado: '{domain_name}'",
            }
        )
    return None


def _page_payload(domain_resource, page):
    return {
        "domain": domain_resource,
        "display_name": page.get("display_name"),
        "description": page.get("description"),
        "body": page.get("body"),
        "synonyms": render.combined_synonyms(page.get("synonyms")),
        "state": page.get("state"),
    }


def _synonym_set(values):
    if not isinstance(values, list):
        return set()
    return {item.strip() for item in values if isinstance(item, str)}


def _plan_pages(bundle, state, declared_domains, resolved_domains, live_by_tag, rest_operations, summary, errors):
    for stem in sorted(bundle.pages):
        page = bundle.pages[stem]
        if not isinstance(page, dict):
            continue
        label = bundle.page_files.get(stem, f"{model.PAGES_DIR}/{stem}.json")
        domain_resource = _page_domain_resource(
            page.get("domain"),
            declared_domains,
            resolved_domains,
            live_by_tag,
            errors,
            f"{label}.domain",
        )
        if domain_resource is None:
            continue
        desired = _page_payload(domain_resource, page)
        matches = [
            live_page
            for live_page in state["pages"]
            if isinstance(live_page, dict)
            and live_page.get("domain") == domain_resource
            and live_page.get("display_name") == desired["display_name"]
        ]
        if not matches:
            rest_operations.append(
                {
                    "method": "POST",
                    "path": model.PAGES_REST_PATH,
                    "body": desired,
                }
            )
            summary["page_create"] += 1
            continue
        existing = sorted(
            matches, key=lambda item: str(item.get("name", ""))
        )[0]
        changed = []
        if _normalize_text(existing.get("description")) != _normalize_text(desired["description"]):
            changed.append("description")
        if _normalize_text(existing.get("body")) != _normalize_text(desired["body"]):
            changed.append("body")
        if _synonym_set(existing.get("synonyms")) != _synonym_set(desired["synonyms"]):
            changed.append("synonyms")
        if existing.get("state") != desired["state"]:
            changed.append("state")
        if not changed:
            continue
        page_name = existing.get("name")
        if not isinstance(page_name, str) or not page_name:
            errors.append(
                {
                    "path": label,
                    "message": (
                        "estado vivo inválido: la Page existente no tiene nombre de recurso 'pages/<id>'"
                    ),
                }
            )
            continue
        rest_operations.append(
            {
                "method": "PATCH",
                "path": f"/api/2.0/knowledge/{page_name}",
                "query": {"update_mask": ",".join(changed)},
                "body": desired,
            }
        )
        summary["page_update"] += 1


def build_plan(
    bundle,
    gold_metadata,
    catalog=None,
    live_state=None,
    require_complete=False,
    force_metric_view_metadata=None,
):
    """Validate the configuration and compute the idempotent diff plan."""
    catalog_name = catalog or model.DEFAULT_CATALOG
    if not isinstance(catalog_name, str) or not model.CATALOG_PATTERN.match(catalog_name):
        raise ValueError(f"catálogo inválido: {catalog_name!r}")
    state = normalize_live_state(live_state)
    report = validate.validate_bundle(
        bundle, gold_metadata, require_complete=require_complete
    )
    if not report["ok"]:
        return _invalid_plan(
            bundle,
            report,
            catalog_name,
            report["errors"],
            report["warnings"],
        )

    forced_metric_views, force_error = normalize_force_metric_view_metadata(
        force_metric_view_metadata, bundle.metric_views.keys()
    )
    if force_error is not None:
        return _invalid_plan(
            bundle, report, catalog_name, [force_error], report["warnings"]
        )

    errors = []
    _check_referenced_live_objects(bundle, gold_metadata, state, catalog_name, errors)
    if errors:
        return _invalid_plan(bundle, report, catalog_name, errors, report["warnings"])

    statements: List[str] = []
    rest_operations: List[dict] = []
    summary = _empty_summary()
    _metric_view_statements(
        bundle,
        state,
        catalog_name,
        statements,
        summary,
        errors,
        forced_metric_views=forced_metric_views,
    )
    if errors:
        return _invalid_plan(bundle, report, catalog_name, errors, report["warnings"])
    _certification_statements(bundle, state, catalog_name, statements, summary)
    declared_domains, resolved_domains, live_by_tag = _plan_domains(
        bundle, state, rest_operations, summary, errors
    )
    _plan_pages(
        bundle,
        state,
        declared_domains,
        resolved_domains,
        live_by_tag,
        rest_operations,
        summary,
        errors,
    )
    if errors:
        return _invalid_plan(bundle, report, catalog_name, errors, report["warnings"])
    changes = len(statements) + len(rest_operations)
    return {
        "ok": True,
        "dry_run": True,
        "catalog": catalog_name,
        "changes": changes,
        "statements": statements,
        "rest_operations": rest_operations,
        "managed_objects": _managed_objects(bundle, report),
        "referenced_objects": _referenced_objects(bundle),
        "errors": [],
        "warnings": list(report["warnings"]),
        "summary": summary,
    }


def build_plan_from_directory(
    config_dir,
    catalog=None,
    gold_metadata_path=None,
    require_complete=False,
    live_state=None,
    force_metric_view_metadata=None,
):
    """Load the configuration and live-state snapshot and compute the plan."""
    catalog_name = catalog or model.DEFAULT_CATALOG
    if not isinstance(catalog_name, str) or not model.CATALOG_PATTERN.match(catalog_name):
        raise ValueError(f"catálogo inválido: {catalog_name!r}")
    bundle = loader.load_config_dir(config_dir)
    gold_metadata = loader.load_gold_metadata(gold_metadata_path)
    raw_state = live_state
    if isinstance(live_state, (str, Path)):
        raw_state = loader.load_json(live_state, "estado vivo")
    return build_plan(
        bundle,
        gold_metadata,
        catalog=catalog_name,
        live_state=raw_state,
        require_complete=require_complete,
        force_metric_view_metadata=force_metric_view_metadata,
    )


# --- Live state readers (pure builders; the wrapper/CLI execute the IO) -----
def build_live_state_queries(catalog: str, metric_view_names: Iterable[str] = ()) -> Dict[str, str]:
    """Build read-only Spark SQL queries to read the live state on the job cluster."""
    if not isinstance(catalog, str) or not model.CATALOG_PATTERN.match(catalog):
        raise ValueError(f"catálogo inválido: {catalog!r}")
    catalog_ref = quote_identifier(catalog)
    queries = {
        "catalog": f"SHOW CATALOGS LIKE {quote_literal(catalog)}",
        "schema": f"SHOW SCHEMAS IN {catalog_ref} LIKE 'gold'",
        "tables": (
            f"SELECT table_schema, table_name, table_type FROM {catalog_ref}.information_schema.tables "
            "WHERE table_schema = 'gold'"
        ),
        "columns": (
            f"SELECT table_name, column_name FROM {catalog_ref}.information_schema.columns "
            "WHERE table_schema = 'gold' ORDER BY table_name, ordinal_position"
        ),
        "table_tags": (
            f"SELECT table_name, tag_name, tag_value FROM {catalog_ref}.information_schema.table_tags "
            "WHERE schema_name = 'gold'"
        ),
    }
    for name in sorted(set(metric_view_names or ())):
        if not isinstance(name, str) or not model.NAME_PATTERN.match(name):
            raise ValueError(f"nombre de metric view inválido: {name!r}")
        queries[f"metric_view:{name}"] = (
            f"DESCRIBE TABLE EXTENDED {catalog_ref}.{model.ALLOWED_LAYER}.{quote_identifier(name)} AS JSON"
        )
    return queries


def _row_value(row: Any, key: str):
    if isinstance(row, dict):
        if key in row:
            return row[key]
        for candidate, value in row.items():
            if isinstance(candidate, str) and candidate.lower() == key.lower():
                return value
        return None
    as_dict = getattr(row, "asDict", None)
    if callable(as_dict):
        try:
            return _row_value(as_dict(recursive=True), key)
        except Exception:
            return None
    if isinstance(row, (list, tuple)) and len(row) == 1:
        return _row_value(row[0], key)
    return None


def parse_describe_table_json(rows: Iterable[Any]) -> Optional[dict]:
    """Extract the JSON object returned by ``DESCRIBE TABLE EXTENDED ... AS JSON``."""
    for row in rows or ():
        payload = row
        as_dict = getattr(payload, "asDict", None)
        if callable(as_dict):
            try:
                payload = as_dict(recursive=True)
            except Exception:
                pass
        if isinstance(payload, str):
            try:
                parsed = json.loads(payload)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                return parsed
            continue
        if isinstance(payload, dict):
            if any(key in payload for key in ("view_text", "view_definition", "type", "table_type")):
                return payload
            for value in payload.values():
                if isinstance(value, str) and value.strip().startswith("{"):
                    try:
                        parsed = json.loads(value)
                    except ValueError:
                        continue
                    if isinstance(parsed, dict):
                        return parsed
        elif isinstance(payload, (list, tuple)):
            for value in payload:
                if isinstance(value, str) and value.strip().startswith("{"):
                    try:
                        parsed = json.loads(value)
                    except ValueError:
                        continue
                    if isinstance(parsed, dict):
                        return parsed
    return None


def parse_tag_assignments(payload) -> Dict[str, Any]:
    """Normalize CLI/REST tag-assignment payloads into ``{tag_key: tag_value}``."""
    if payload is None:
        return {}
    if isinstance(payload, dict):
        for key in ("assignments", "tags", "tag_assignments"):
            if key in payload and isinstance(payload[key], (list, dict)):
                payload = payload[key]
                break
    if isinstance(payload, list):
        tags = {}
        for item in payload:
            if not isinstance(item, dict):
                continue
            tag_key = item.get("tag_key", item.get("key", item.get("name")))
            if not isinstance(tag_key, str) or not tag_key:
                continue
            tag_value = item.get("tag_value") if "tag_value" in item else item.get("value")
            tags[tag_key] = tag_value
        return tags
    if isinstance(payload, dict):
        if "tag_key" in payload and isinstance(payload.get("tag_key"), str):
            return {
                payload["tag_key"]: payload.get(
                    "tag_value", payload.get("value")
                )
            }
        return {
            str(key): value
            for key, value in payload.items()
            if isinstance(key, str)
        }
    return {}


def parse_domains_payload(payload) -> List[dict]:
    """Normalize a ``GET /api/2.0/domains`` response (or list) into a list."""
    if payload is None:
        return []
    if isinstance(payload, dict):
        raw_domains = payload.get("domains", [])
    elif isinstance(payload, list):
        raw_domains = payload
    else:
        return []
    domains = []
    for item in raw_domains or []:
        if not isinstance(item, dict):
            continue
        domain = dict(item)
        if not domain.get("name") and isinstance(domain.get("domain_id"), str):
            domain["name"] = f"domains/{domain['domain_id']}"
        domains.append(domain)
    return domains


def parse_pages_payload(payload) -> List[dict]:
    """Normalize a ``GET /api/2.0/knowledge/pages`` response (or list)."""
    if payload is None:
        return []
    if isinstance(payload, dict):
        if "pages" in payload and isinstance(payload["pages"], list):
            raw_pages = payload["pages"]
        elif "name" in payload and "display_name" in payload:
            raw_pages = [payload]
        else:
            raw_pages = []
    elif isinstance(payload, list):
        raw_pages = payload
    else:
        return []
    return [dict(item) for item in raw_pages if isinstance(item, dict)]


def _with_live_metric_view_metadata(entry, name, metric_view_details):
    details = metric_view_details if isinstance(metric_view_details, dict) else {}
    metadata = metric_view_metadata_from_detail(details.get(name))
    if metadata is not None:
        entry["comment"] = metadata["comment"]
        entry["members"] = metadata["members"]
    return entry


def build_live_state_from_spark_rows(
    catalog: str,
    rows: Dict[str, Any],
    metric_view_names: Iterable[str] = (),
    domains_payload=None,
    pages_payload=None,
    metric_view_details=None,
) -> dict:
    """Build the normalized live-state snapshot from Spark SQL result rows."""
    if not isinstance(catalog, str) or not model.CATALOG_PATTERN.match(catalog):
        raise ValueError(f"catálogo inválido: {catalog!r}")
    rows = rows or {}

    def _rows(key):
        value = rows.get(key)
        if value is None:
            return []
        if isinstance(value, list):
            return value
        return [value]

    catalog_exists = bool(_rows("catalog"))
    schema_exists = catalog_exists and bool(_rows("schema"))
    table_types = {}
    for row in _rows("tables"):
        table_name = _row_value(row, "table_name")
        if isinstance(table_name, str) and table_name.strip():
            table_types[table_name] = _row_value(row, "table_type")
    columns: Dict[str, List[str]] = {}
    for row in _rows("columns"):
        table_name = _row_value(row, "table_name")
        column_name = _row_value(row, "column_name")
        if isinstance(table_name, str) and isinstance(column_name, str):
            columns.setdefault(table_name, []).append(column_name)
    tags: Dict[str, Dict[str, Any]] = {}
    for row in _rows("table_tags"):
        table_name = _row_value(row, "table_name")
        tag_name = _row_value(row, "tag_name")
        if not isinstance(table_name, str) or not isinstance(tag_name, str) or not tag_name:
            continue
        tags.setdefault(table_name, {})[tag_name] = _row_value(row, "tag_value")

    tables = {}
    metric_views = {}
    for name in sorted(table_types):
        if table_types[name] == "METRIC_VIEW":
            continue
        tables[name] = {
            "table_type": table_types[name],
            "columns": columns.get(name, []),
            "tags": tags.get(name, {}),
        }
    candidate_views = set(metric_view_names or ()) | {
        name for name, table_type in table_types.items() if table_type == "METRIC_VIEW"
    }
    for name in sorted(candidate_views):
        description = parse_describe_table_json(_rows(f"metric_view:{name}"))
        merged_tags = dict(tags.get(name, {}))
        if isinstance(description, dict):
            description_tags = description.get("tags")
            if isinstance(description_tags, dict):
                merged_tags.update(
                    {str(key): value for key, value in description_tags.items()}
                )
            description_type = description.get("type") or description.get("table_type")
            view_text = (
                description.get("view_text")
                if description.get("view_text") is not None
                else description.get("view_definition", description.get("definition"))
            )
            confirmed_metric_view = (
                isinstance(description_type, str)
                and description_type.upper() == "METRIC_VIEW"
            ) or (
                description_type is None and _looks_like_metric_view_yaml(view_text)
            )
            if confirmed_metric_view:
                # DESCRIBE confirms the object is a metric view even if
                # information_schema.tables reported another table_type: it
                # must live only in metric_views (never in both maps).
                tables.pop(name, None)
                metric_views[name] = _with_live_metric_view_metadata(
                    {
                        "type": "METRIC_VIEW",
                        "view_text": view_text,
                        "tags": merged_tags,
                    },
                    name,
                    metric_view_details,
                )
            elif name in table_types:
                tables[name] = {
                    "table_type": description_type or table_types.get(name),
                    "columns": columns.get(name, []),
                    "tags": merged_tags,
                }
        elif table_types.get(name) == "METRIC_VIEW":
            metric_views[name] = _with_live_metric_view_metadata(
                {
                    "type": "METRIC_VIEW",
                    "view_text": None,
                    "tags": merged_tags,
                },
                name,
                metric_view_details,
            )
    return normalize_live_state(
        {
            "catalog_exists": catalog_exists,
            "schema_exists": schema_exists,
            "tables": tables,
            "metric_views": metric_views,
            "domains": parse_domains_payload(domains_payload),
            "pages": parse_pages_payload(pages_payload),
        }
    )


def build_live_state_from_databricks_payloads(
    catalog: str,
    payloads: Dict[str, Any],
    metric_view_names: Iterable[str] = (),
) -> dict:
    """Build the normalized live state from read-only Databricks CLI payloads."""
    if not isinstance(catalog, str) or not model.CATALOG_PATTERN.match(catalog):
        raise ValueError(f"catálogo inválido: {catalog!r}")
    payloads = payloads or {}
    catalog_exists = bool(payloads.get("catalog"))
    schema_exists = catalog_exists and bool(payloads.get("schema"))
    raw_tables = payloads.get("tables")
    if isinstance(raw_tables, dict):
        table_entries = raw_tables.get("tables", [])
    elif isinstance(raw_tables, list):
        table_entries = raw_tables
    else:
        table_entries = []
    details = payloads.get("table_details") or {}
    if not isinstance(details, dict):
        details = {}
    tag_payloads = payloads.get("tags") or {}
    if not isinstance(tag_payloads, dict):
        tag_payloads = {}
    metric_view_details = payloads.get("metric_view_details") or {}
    if not isinstance(metric_view_details, dict):
        metric_view_details = {}

    def _detail_for(name):
        detail = details.get(name)
        return detail if isinstance(detail, dict) else None

    def _columns_for(entry, detail):
        source = detail if isinstance(detail, dict) and detail.get("columns") else entry
        if not isinstance(source, dict):
            return []
        columns = source.get("columns") or []
        names = []
        for column in columns:
            if isinstance(column, str):
                names.append(column)
            elif isinstance(column, dict) and isinstance(column.get("name"), str):
                names.append(column["name"])
        return names

    tables = {}
    metric_views = {}
    for entry in table_entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            full_name = entry.get("full_name")
            if isinstance(full_name, str) and "." in full_name:
                name = full_name.rsplit(".", 1)[-1]
        if not isinstance(name, str) or not name:
            continue
        detail = _detail_for(name)
        table_type = (detail or {}).get("table_type") or entry.get("table_type")
        tags = parse_tag_assignments(tag_payloads.get(name))
        columns = _columns_for(entry, detail)
        view_definition = (detail or {}).get("view_definition") or (detail or {}).get("view_text")
        if table_type == "METRIC_VIEW" or (
            table_type != "METRIC_VIEW" and _looks_like_metric_view_yaml(view_definition)
        ):
            tables.pop(name, None)
            metric_views[name] = _with_live_metric_view_metadata(
                {
                    "type": "METRIC_VIEW",
                    "view_text": view_definition,
                    "tags": tags,
                },
                name,
                metric_view_details,
            )
        else:
            tables[name] = {"table_type": table_type, "columns": columns, "tags": tags}

    for name in sorted(set(metric_view_names or ())):
        detail = _detail_for(name)
        tags = parse_tag_assignments(tag_payloads.get(name))
        if name in metric_views:
            if not metric_views[name].get("view_text") and detail:
                metric_views[name]["view_text"] = detail.get("view_definition") or detail.get("view_text")
            if not metric_views[name].get("tags") and tags:
                metric_views[name]["tags"] = tags
            if "members" not in metric_views[name]:
                _with_live_metric_view_metadata(
                    metric_views[name], name, metric_view_details
                )
            continue
        if detail is not None:
            table_type = detail.get("table_type")
            view_definition = detail.get("view_definition") or detail.get("view_text")
            if table_type == "METRIC_VIEW" or (
                table_type != "METRIC_VIEW" and _looks_like_metric_view_yaml(view_definition)
            ):
                tables.pop(name, None)
                metric_views[name] = _with_live_metric_view_metadata(
                    {
                        "type": "METRIC_VIEW",
                        "view_text": view_definition,
                        "tags": tags,
                    },
                    name,
                    metric_view_details,
                )
            elif table_type and name not in tables:
                tables[name] = {
                    "table_type": table_type,
                    "columns": _columns_for(detail, detail),
                    "tags": tags,
                }
    return normalize_live_state(
        {
            "catalog_exists": catalog_exists,
            "schema_exists": schema_exists,
            "tables": tables,
            "metric_views": metric_views,
            "domains": parse_domains_payload(payloads.get("domains")),
            "pages": parse_pages_payload(payloads.get("pages")),
        }
    )
