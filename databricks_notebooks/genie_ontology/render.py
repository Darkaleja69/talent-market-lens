"""Deterministic YAML 1.1 renderer for Unity Catalog metric views.

Pure module (standard library only): no Spark, no network, no Databricks calls.
The JSON files under ``metric_views/`` are the single source of truth; this
module renders the YAML definition applied by the job (``CREATE OR REPLACE VIEW
... WITH METRICS LANGUAGE YAML``). String scalars are emitted as JSON
double-quoted strings, which are valid YAML double-quoted scalars, so no YAML
library is required and the output is byte-for-byte deterministic.
"""
from __future__ import annotations

import json
from typing import Dict, Iterable, List

from genie_ontology import model

_FORMAT_KEY_ORDER = (
    "type",
    "decimal_places",
    "currency_code",
    "hide_group_separator",
    "abbreviation",
)


def _quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _scalar(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    return _quote(str(value))


def combined_synonyms(synonyms: dict) -> List[str]:
    """Return ES then EN synonyms, deduplicated case-insensitively in order."""
    if not isinstance(synonyms, dict):
        raise ValueError("synonyms debe ser un objeto con listas 'es' y 'en'")
    combined: List[str] = []
    seen = set()
    for lang in model.SYNONYM_LANGS:
        values = synonyms.get(lang)
        if not isinstance(values, list):
            raise ValueError(f"synonyms.{lang} debe ser una lista")
        for item in values:
            if not isinstance(item, str):
                raise ValueError(f"synonyms.{lang} debe contener textos")
            key = item.strip().casefold()
            if key and key not in seen:
                seen.add(key)
                combined.append(item.strip())
    return combined


def _render_format(format_spec: dict, indent: int) -> List[str]:
    prefix = " " * indent
    lines = [f"{prefix}format:"]
    for key in _FORMAT_KEY_ORDER:
        if key not in format_spec:
            continue
        value = format_spec[key]
        if key == "type":
            lines.append(f"{prefix}  type: {_quote(str(value))}")
            if str(value) == "date":
                lines.append(
                    f"{prefix}  date_format: {_quote(model.FORMAT_DATE_DEFAULT)}"
                )
                lines.append(f"{prefix}  leading_zeros: true")
        elif key == "decimal_places":
            lines.append(f"{prefix}  decimal_places:")
            lines.append(
                f"{prefix}    type: {_quote(model.FORMAT_DECIMAL_PLACES_TYPE)}"
            )
            lines.append(f"{prefix}    places: {int(value)}")
        elif key == "currency_code":
            lines.append(f"{prefix}  currency_code: {_quote(str(value))}")
        else:
            lines.append(f"{prefix}  {key}: {_scalar(value)}")
    return lines


def _substitute_catalog(expression: str, catalog: str) -> str:
    """Replace the versioned ${var.catalog} placeholder with a concrete catalog."""
    if not isinstance(expression, str) or catalog == model.CATALOG_PLACEHOLDER:
        return expression
    return expression.replace(model.CATALOG_PLACEHOLDER, catalog)


def _render_member(member: dict, catalog: str, indent: int, include_parity: bool) -> List[str]:
    prefix = " " * indent
    lines = [
        f"{prefix}- name: {_quote(member['name'])}",
        f"{prefix}  expr: {_quote(_substitute_catalog(member['expr'], catalog))}",
        f"{prefix}  comment: {_quote(member['comment'])}",
        f"{prefix}  display_name: {_quote(member['display_name'])}",
        f"{prefix}  synonyms: [{', '.join(_quote(item) for item in combined_synonyms(member['synonyms']))}]",
    ]
    if "format" in member and member["format"] is not None:
        lines.extend(_render_format(member["format"], indent + 2))
    if include_parity and member.get("parity_kpi"):
        # parity_kpi is internal contract metadata, not part of the UC YAML.
        pass
    return lines


def _render_join(join: dict, catalog: str, indent: int) -> List[str]:
    prefix = " " * indent
    lines = [
        f"{prefix}- name: {_quote(join['name'])}",
        f"{prefix}  source: {_quote(_render_source(join['source'], catalog))}",
        f'{prefix}  "on": {_quote(_substitute_catalog(join["on"], catalog))}',
    ]
    nested = join.get("joins") or []
    if nested:
        lines.append(f"{prefix}  joins:")
        for child in nested:
            lines.extend(_render_join(child, catalog, indent + 4))
    return lines


def _render_source(source: dict, catalog: str) -> str:
    if not isinstance(source, dict) or not isinstance(source.get("table"), str):
        raise ValueError("source debe ser un objeto con 'table'")
    schema = source.get("schema", model.ALLOWED_LAYER)
    if schema != model.ALLOWED_LAYER:
        raise ValueError(f"source.schema debe ser '{model.ALLOWED_LAYER}'")
    return f"{catalog}.{model.ALLOWED_LAYER}.{source['table']}"


def _validate_catalog(catalog: str) -> None:
    if catalog == model.CATALOG_PLACEHOLDER:
        return
    if not isinstance(catalog, str) or not model.CATALOG_PATTERN.match(catalog):
        raise ValueError(f"catálogo inválido: {catalog!r}")


def render_metric_view(view: dict, catalog: str = model.DEFAULT_CATALOG) -> str:
    """Render one metric view JSON definition as deterministic UC YAML 1.1."""
    _validate_catalog(catalog)
    if not isinstance(view, dict):
        raise ValueError("la metric view debe ser un objeto JSON")
    lines = [
        "version: 1.1",
        f"source: {_quote(_render_source(view['source'], catalog))}",
        f"comment: {_quote(view['comment'])}",
    ]
    filter_expression = view.get("filter")
    if filter_expression is not None:
        lines.append(f"filter: {_quote(_substitute_catalog(filter_expression, catalog))}")
    joins = view.get("joins") or []
    if joins:
        lines.append("joins:")
        for join in joins:
            lines.extend(_render_join(join, catalog, 2))
    lines.append("dimensions:")
    for dimension in view.get("dimensions", []):
        lines.extend(_render_member(dimension, catalog, 2, include_parity=False))
    lines.append("measures:")
    for measure in view.get("measures", []):
        lines.extend(_render_member(measure, catalog, 2, include_parity=True))
    return "\n".join(lines) + "\n"


def render_metric_views(views: Iterable[dict], catalog: str = model.DEFAULT_CATALOG) -> Dict[str, str]:
    """Render several metric views, keyed by name and sorted by name."""
    rendered: Dict[str, str] = {}
    for view in sorted(views, key=lambda item: str(item.get("name", ""))):
        name = view.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("metric view sin nombre")
        rendered[name] = render_metric_view(view, catalog=catalog)
    return rendered


def normalize_yaml_text(text: str) -> str:
    """Normalize checkout line endings (CRLF/CR -> LF) and a leading BOM."""
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def render_versioned_metric_view(view: dict) -> str:
    """Render the versioned YAML artifact using the ``${var.catalog}`` placeholder."""
    return render_metric_view(view, catalog=model.CATALOG_PLACEHOLDER)


def render_versioned_metric_views(views: Iterable[dict]) -> Dict[str, str]:
    """Render versioned YAML artifacts keyed by metric view name."""
    return render_metric_views(views, catalog=model.CATALOG_PLACEHOLDER)
