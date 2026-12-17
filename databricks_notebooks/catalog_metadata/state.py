"""Live Unity Catalog state helpers for the catalog metadata apply job (spec 015).

Pure module (standard library only): no Spark import, no network, no credentials.
It builds the Spark SQL queries that read the current comments and tags of the
target catalog from its ``information_schema`` (on the job cluster, never a SQL
warehouse) and converts the returned rows into the inventory shape expected by
``ddl.build_plan``.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from catalog_metadata import ddl, model


def _require_catalog(catalog: str) -> str:
    if not isinstance(catalog, str) or not catalog.strip():
        raise ValueError("el catálogo es obligatorio")
    if not model.NAME_PATTERN.match(catalog):
        raise ValueError("nombre de catálogo no válido")
    return catalog


def infer_environment(catalog: str) -> str:
    """Infer the metadata environment from the catalog name (``_dev`` suffix)."""
    name = _require_catalog(catalog)
    return "dev" if name.endswith("_dev") else "prod"


def build_queries(catalog: str) -> Dict[str, str]:
    """Build the read-only Spark SQL queries for the live state of ``catalog``."""
    name = _require_catalog(catalog)
    catalog_ref = ddl.quote_identifier(name)
    info_schema = f"{catalog_ref}.information_schema"
    schema_list = ", ".join(
        ddl.quote_literal(schema_name) for schema_name in model.SCHEMA_NAMES
    )
    catalog_literal = ddl.quote_literal(name)
    return {
        "describe_catalog": f"DESCRIBE CATALOG {catalog_ref}",
        "schemas": (
            f"SELECT schema_name, comment FROM {info_schema}.schemata "
            f"WHERE schema_name IN ({schema_list})"
        ),
        "tables": (
            f"SELECT table_schema, table_name, table_type, comment "
            f"FROM {info_schema}.tables WHERE table_schema IN ({schema_list})"
        ),
        "columns": (
            f"SELECT table_schema, table_name, column_name, full_data_type, "
            f"is_nullable, comment FROM {info_schema}.columns "
            f"WHERE table_schema IN ({schema_list}) "
            "ORDER BY table_schema, table_name, ordinal_position"
        ),
        "catalog_tags": (
            f"SELECT tag_name, tag_value FROM {info_schema}.catalog_tags "
            f"WHERE catalog_name = {catalog_literal}"
        ),
        "schema_tags": (
            f"SELECT schema_name, tag_name, tag_value FROM {info_schema}.schema_tags "
            f"WHERE schema_name IN ({schema_list})"
        ),
        "table_tags": (
            f"SELECT schema_name, table_name, tag_name, tag_value "
            f"FROM {info_schema}.table_tags WHERE schema_name IN ({schema_list})"
        ),
        "column_tags": (
            f"SELECT schema_name, table_name, column_name, tag_name, tag_value "
            f"FROM {info_schema}.column_tags WHERE schema_name IN ({schema_list})"
        ),
    }


def _row_value(row: Any, key: str):
    if isinstance(row, dict):
        if key in row:
            return row[key]
        for candidate, value in row.items():
            if isinstance(candidate, str) and candidate.lower() == key:
                return value
        return None
    if isinstance(row, (list, tuple)) and len(row) == 2 and key in ("info_name", "info_value"):
        return row[0] if key == "info_name" else row[1]
    return None


def _text_or_none(value) -> Optional[str]:
    return None if value is None else str(value)


def parse_catalog_comment(rows: Iterable[Any]) -> Optional[str]:
    """Extract the catalog comment from ``DESCRIBE CATALOG`` output rows."""
    for row in rows:
        info_name = _row_value(row, "info_name")
        if isinstance(info_name, str) and info_name.strip().casefold() == "comment":
            return _text_or_none(_row_value(row, "info_value"))
    return None


def _tag_map(rows: Iterable[Any], group: Optional[tuple] = None) -> Dict[Any, Dict[str, Optional[str]]]:
    result: Dict[Any, Dict[str, Optional[str]]] = {}
    for row in rows:
        tag_name = _row_value(row, "tag_name")
        if not isinstance(tag_name, str) or not tag_name:
            continue
        group_key = (
            tuple(_row_value(row, key) for key in group) if group is not None else None
        )
        bucket = result.setdefault(group_key, {})
        bucket[tag_name] = _text_or_none(_row_value(row, "tag_value"))
    return result


def _nullable(value) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        folded = value.strip().casefold()
        if folded == "yes":
            return True
        if folded == "no":
            return False
    return None


def build_inventory(
    catalog: str,
    environment: str,
    catalog_comment: Optional[str],
    schemas: Iterable[Any],
    tables: Iterable[Any],
    columns: Iterable[Any],
    catalog_tags: Iterable[Any] = (),
    schema_tags: Iterable[Any] = (),
    table_tags: Iterable[Any] = (),
    column_tags: Iterable[Any] = (),
) -> dict:
    """Convert live ``information_schema`` rows into the ``ddl.build_plan`` inventory."""
    name = _require_catalog(catalog)
    if environment not in model.ALLOWED_ENVIRONMENTS:
        raise ValueError(
            f"entorno no válido '{environment}' (permitidos: {', '.join(model.ALLOWED_ENVIRONMENTS)})"
        )

    schema_tag_map = _tag_map(schema_tags, ("schema_name",))
    table_tag_map = _tag_map(table_tags, ("schema_name", "table_name"))
    column_tag_map = _tag_map(column_tags, ("schema_name", "table_name", "column_name"))

    live_schemas: Dict[str, dict] = {}
    for row in schemas:
        schema_name = _row_value(row, "schema_name")
        if not isinstance(schema_name, str) or not schema_name:
            continue
        live_schemas[schema_name] = {
            "comment": _text_or_none(_row_value(row, "comment")),
            "tags": schema_tag_map.get((schema_name,), {}),
            "tables": {},
        }

    for row in tables:
        schema_name = _row_value(row, "table_schema")
        table_name = _row_value(row, "table_name")
        if not isinstance(schema_name, str) or not isinstance(table_name, str):
            continue
        schema_entry = live_schemas.get(schema_name)
        if schema_entry is None:
            continue
        schema_entry["tables"][table_name] = {
            "table_type": _text_or_none(_row_value(row, "table_type")),
            "comment": _text_or_none(_row_value(row, "comment")),
            "tags": table_tag_map.get((schema_name, table_name), {}),
            "columns": [],
        }

    for row in columns:
        schema_name = _row_value(row, "table_schema")
        table_name = _row_value(row, "table_name")
        column_name = _row_value(row, "column_name")
        if not all(isinstance(value, str) for value in (schema_name, table_name, column_name)):
            continue
        schema_entry = live_schemas.get(schema_name)
        if schema_entry is None:
            continue
        table_entry = schema_entry["tables"].get(table_name)
        if table_entry is None:
            continue
        data_type = _row_value(row, "full_data_type")
        table_entry["columns"].append(
            {
                "name": column_name,
                "type": _text_or_none(data_type),
                "nullable": _nullable(_row_value(row, "is_nullable")),
                "comment": _text_or_none(_row_value(row, "comment")),
                "tags": column_tag_map.get((schema_name, table_name, column_name), {}),
            }
        )

    return {
        "reference": {"catalog": name},
        "catalogs": {
            name: {
                "environment": environment,
                "comment": _text_or_none(catalog_comment),
                "tags": _tag_map(catalog_tags).get(None, {}),
                "schemas": live_schemas,
            }
        },
    }
