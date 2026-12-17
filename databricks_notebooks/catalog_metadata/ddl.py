"""Idempotent Unity Catalog DDL diff for the versioned catalog metadata.

Pure module (standard library only): no Spark, no network, no Databricks calls.
Compares the desired metadata (catalog.json + the four schema files) against
the current state (inventory shape) and emits only the SQL statements whose
comment or tags differ. Primary and foreign keys are informative only and are
never applied as constraints.

SQL syntax follows the Databricks SQL language reference for DBR 17.3:
- ``COMMENT ON CATALOG <catalog> IS <literal>``
- ``COMMENT ON SCHEMA <catalog>.<schema> IS <literal>``
- ``COMMENT ON TABLE <catalog>.<schema>.<table> IS <literal>``
- ``ALTER TABLE <table> ALTER COLUMN <column> COMMENT <literal>``
- ``ALTER CATALOG|SCHEMA|TABLE ... SET TAGS ('key' = 'value', ...)``
- ``ALTER TABLE <table> ALTER COLUMN <column> SET TAGS ('key' = 'value', ...)``
- View columns (DBR 17.3 rejects ``ALTER TABLE <view> ALTER COLUMN`` with
  ``EXPECT_TABLE_NOT_VIEW``): ``COMMENT ON COLUMN <view>.<column> IS <literal>``
  and ``SET TAG ON COLUMN <view>.<column>`` with the key and value quoted as
  backtick identifiers (plus ``UNSET TAG ON COLUMN <view>.<column>`` with the
  key first when replacing an existing value, because ``SET TAG`` raises on an
  already assigned key). Table-level comments and tags on views still use
  ``COMMENT ON TABLE`` and ``ALTER TABLE ... SET TAGS``.

Tags policy: only declared keys that are missing or differ are set, and
undeclared tags already present in Unity Catalog are left untouched (a
declared key removed from the metadata keeps its previous tag in phase 1;
``UNSET TAGS`` is never emitted). The single exception is
``UNSET TAG ON COLUMN`` immediately before ``SET TAG ON COLUMN`` when replacing
an existing declared tag on a view column, because ``SET TAG ON COLUMN`` fails
if the key is already assigned.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Tuple

from catalog_metadata import loader, model, validate

SUMMARY_KEYS: Tuple[str, ...] = (
    "catalog_comment",
    "catalog_tags",
    "schema_comment",
    "schema_tags",
    "table_comment",
    "table_tags",
    "column_comment",
    "column_tags",
)


def _empty_summary() -> Dict[str, int]:
    return {key: 0 for key in SUMMARY_KEYS}


def _error_result(catalog_name, environment, errors) -> dict:
    return {
        "ok": False,
        "catalog": catalog_name,
        "environment": environment,
        "changes": 0,
        "statements": [],
        "errors": list(errors),
        "summary": _empty_summary(),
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
        elif char == "$":
            # Escaped so notebook clients that substitute widgets do not alter
            # the comment; the SQL parser turns ``\$`` back into ``$``.
            escaped.append("\\$")
        elif code < 32 or code == 127:
            raise ValueError("el literal SQL contiene caracteres de control no permitidos")
        else:
            escaped.append(char)
    return "'" + "".join(escaped) + "'"


def _current_comment(obj: dict, path: str, errors: List[dict]) -> Optional[str]:
    comment = obj.get("comment")
    if comment is None:
        return None
    if not isinstance(comment, str):
        errors.append(
            {
                "path": f"{path}.comment",
                "message": "comentario actual inválido en el inventario: se esperaba texto o null",
            }
        )
        return None
    return comment


def _current_tags(obj: dict, path: str, errors: List[dict]) -> Dict[str, object]:
    tags = obj.get("tags")
    if tags is None:
        return {}
    if not isinstance(tags, dict) or any(not isinstance(key, str) for key in tags):
        errors.append(
            {
                "path": f"{path}.tags",
                "message": "tags actuales inválidos en el inventario: se esperaba un objeto de etiquetas",
            }
        )
        return {}
    return tags


def _changed_tags(desired: Dict[str, str], current: Dict[str, object]) -> Dict[str, str]:
    changed = {
        key: value for key, value in desired.items() if current.get(key) != value
    }
    return {key: changed[key] for key in sorted(changed)}


def _tags_clause(changed: Dict[str, str]) -> str:
    return ", ".join(
        f"{quote_literal(key)} = {quote_literal(value)}"
        for key, value in changed.items()
    )


def _exception_objects(schema_meta, environment) -> set:
    allowed = set()
    for exception in schema_meta.environment_exceptions:
        if not isinstance(exception, dict):
            continue
        object_name = exception.get("object")
        environments = exception.get("environments")
        if (
            isinstance(object_name, str)
            and isinstance(environments, list)
            and environment in environments
        ):
            allowed.add(object_name)
    return allowed


def _columns_by_name(live_table: dict, path: str, errors: List[dict]):
    raw_columns = live_table.get("columns")
    if not isinstance(raw_columns, list):
        errors.append(
            {
                "path": f"{path}.columns",
                "message": "columnas actuales inválidas en el inventario: se esperaba una lista",
            }
        )
        return None
    by_name = {}
    for column in raw_columns:
        if isinstance(column, dict) and isinstance(column.get("name"), str):
            by_name[column["name"]] = column
    return by_name


def _is_view(live_table: dict) -> bool:
    table_type = live_table.get("table_type")
    if not isinstance(table_type, str):
        return False
    return table_type.strip().upper() in ("VIEW", "MATERIALIZED_VIEW", "METRIC_VIEW")


def _generate_plan(metadata, catalog_name, environment, catalog_entry, live_schemas):
    statements: List[str] = []
    summary = _empty_summary()
    errors: List[dict] = []

    def emit(kind: str, sql: str) -> None:
        statements.append(sql)
        summary[kind] += 1

    catalog_ref = quote_identifier(catalog_name)
    live_comment = _current_comment(catalog_entry, "catalog", errors)
    if metadata.comment != live_comment:
        emit(
            "catalog_comment",
            f"COMMENT ON CATALOG {catalog_ref} IS {quote_literal(metadata.comment)}",
        )
    changed = _changed_tags(
        metadata.tags, _current_tags(catalog_entry, "catalog", errors)
    )
    if changed:
        emit(
            "catalog_tags",
            f"ALTER CATALOG {catalog_ref} SET TAGS ({_tags_clause(changed)})",
        )

    for schema_name in model.SCHEMA_NAMES:
        schema_meta = metadata.schemas[schema_name]
        live_schema = live_schemas[schema_name]
        schema_path = schema_name
        schema_ref = f"{catalog_ref}.{quote_identifier(schema_name)}"

        live_comment = _current_comment(live_schema, schema_path, errors)
        if schema_meta.comment != live_comment:
            emit(
                "schema_comment",
                f"COMMENT ON SCHEMA {schema_ref} IS {quote_literal(schema_meta.comment)}",
            )
        changed = _changed_tags(
            schema_meta.tags, _current_tags(live_schema, schema_path, errors)
        )
        if changed:
            emit(
                "schema_tags",
                f"ALTER SCHEMA {schema_ref} SET TAGS ({_tags_clause(changed)})",
            )

        live_tables = live_schema.get("tables")
        if not isinstance(live_tables, dict):
            errors.append(
                {
                    "path": f"{schema_path}.tables",
                    "message": "tablas actuales inválidas en el inventario: "
                    "se esperaba un objeto indexado por tabla",
                }
            )
            continue
        exceptions = _exception_objects(schema_meta, environment)
        for table_name in sorted(schema_meta.tables):
            table_meta = schema_meta.tables[table_name]
            table_path = f"{schema_path}.tables.{table_name}"
            live_table = live_tables.get(table_name)
            if live_table is None:
                if table_name in exceptions:
                    continue
                errors.append(
                    {
                        "path": table_path,
                        "message": (
                            "tabla declarada que no existe en el inventario de "
                            f"{catalog_name} ({environment}) y sin excepción de "
                            "entorno justificada"
                        ),
                    }
                )
                continue
            if not isinstance(live_table, dict):
                errors.append(
                    {
                        "path": table_path,
                        "message": "tabla actual inválida en el inventario: "
                        "se esperaba un objeto JSON",
                    }
                )
                continue

            table_ref = f"{schema_ref}.{quote_identifier(table_name)}"
            live_comment = _current_comment(live_table, table_path, errors)
            if table_meta.comment != live_comment:
                emit(
                    "table_comment",
                    f"COMMENT ON TABLE {table_ref} IS {quote_literal(table_meta.comment)}",
                )
            changed = _changed_tags(
                table_meta.tags, _current_tags(live_table, table_path, errors)
            )
            if changed:
                emit(
                    "table_tags",
                    f"ALTER TABLE {table_ref} SET TAGS ({_tags_clause(changed)})",
                )

            live_columns = _columns_by_name(live_table, table_path, errors)
            if live_columns is None:
                continue
            for column_name in sorted(table_meta.columns):
                column_meta = table_meta.columns[column_name]
                column_path = f"{table_path}.columns.{column_name}"
                live_column = live_columns.get(column_name)
                if live_column is None:
                    errors.append(
                        {
                            "path": column_path,
                            "message": (
                                "columna declarada que no existe en el inventario de "
                                f"{catalog_name} ({environment})"
                            ),
                        }
                    )
                    continue
                column_ref = quote_identifier(column_name)
                live_comment = _current_comment(live_column, column_path, errors)
                live_column_tags = _current_tags(live_column, column_path, errors)
                if _is_view(live_table):
                    # DBR 17.3 rejects ALTER TABLE <view> ALTER COLUMN: use the
                    # documented COMMENT ON COLUMN and SET TAG ON COLUMN forms.
                    if column_meta.comment != live_comment:
                        emit(
                            "column_comment",
                            f"COMMENT ON COLUMN {table_ref}.{column_ref} IS "
                            f"{quote_literal(column_meta.comment)}",
                        )
                    changed = _changed_tags(column_meta.tags, live_column_tags)
                    for tag_key, tag_value in changed.items():
                        if tag_key in live_column_tags:
                            emit(
                                "column_tags",
                                f"UNSET TAG ON COLUMN {table_ref}.{column_ref} "
                                f"{quote_identifier(tag_key)}",
                            )
                        emit(
                            "column_tags",
                            f"SET TAG ON COLUMN {table_ref}.{column_ref} "
                            f"{quote_identifier(tag_key)} = {quote_identifier(tag_value)}",
                        )
                    continue
                if column_meta.comment != live_comment:
                    emit(
                        "column_comment",
                        f"ALTER TABLE {table_ref} ALTER COLUMN {column_ref} COMMENT "
                        f"{quote_literal(column_meta.comment)}",
                    )
                changed = _changed_tags(column_meta.tags, live_column_tags)
                if changed:
                    emit(
                        "column_tags",
                        f"ALTER TABLE {table_ref} ALTER COLUMN {column_ref} SET TAGS "
                        f"({_tags_clause(changed)})",
                    )

    return statements, summary, errors


def build_plan(catalog_raw, schema_raws, inventory, catalog_name=None) -> dict:
    """Compute the idempotent DDL plan for desired metadata vs current inventory.

    Any validation or current-state error returns ``ok: False`` with an empty
    statement list and ``changes: 0`` (no partial output).
    """
    catalogs = inventory.get("catalogs") if isinstance(inventory, dict) else None
    reference = inventory.get("reference") if isinstance(inventory, dict) else None
    if catalog_name is None and isinstance(reference, dict):
        candidate = reference.get("catalog")
        if isinstance(candidate, str):
            catalog_name = candidate

    catalog_entry = None
    environment = None
    if isinstance(catalogs, dict) and isinstance(catalog_name, str):
        candidate_entry = catalogs.get(catalog_name)
        if isinstance(candidate_entry, dict):
            catalog_entry = candidate_entry
            environment = candidate_entry.get("environment")

    report = validate.validate_metadata(
        catalog_raw, schema_raws, inventory, catalog_name=catalog_name
    )
    if not report["ok"]:
        return _error_result(catalog_name, environment, report["errors"])

    live_schemas = catalog_entry.get("schemas") if isinstance(catalog_entry, dict) else None
    if not isinstance(live_schemas, dict):
        return _error_result(
            catalog_name,
            environment,
            [
                {
                    "path": f"inventory.catalogs.{catalog_name}",
                    "message": "la entrada del catálogo en el inventario no tiene esquemas válidos",
                }
            ],
        )

    missing_schemas = []
    for schema_name in model.SCHEMA_NAMES:
        if not isinstance(live_schemas.get(schema_name), dict):
            missing_schemas.append(
                {
                    "path": f"inventory.catalogs.{catalog_name}.schemas.{schema_name}",
                    "message": (
                        f"esquema desconocido en el inventario de "
                        f"{catalog_name} ({environment}): {schema_name}"
                    ),
                }
            )
    if missing_schemas:
        return _error_result(catalog_name, environment, missing_schemas)

    metadata = model.build_model(catalog_raw, schema_raws)
    try:
        statements, summary, diff_errors = _generate_plan(
            metadata, catalog_name, environment, catalog_entry, live_schemas
        )
    except ValueError as exc:
        return _error_result(
            catalog_name,
            environment,
            [{"path": "ddl", "message": f"no se pudo generar el DDL: {exc}"}],
        )
    if diff_errors:
        return _error_result(catalog_name, environment, diff_errors)
    return {
        "ok": True,
        "catalog": catalog_name,
        "environment": environment,
        "changes": len(statements),
        "statements": statements,
        "errors": [],
        "summary": summary,
    }


def build_plan_from_directory(metadata_dir, inventory_path=None, catalog_name=None) -> dict:
    """Load metadata and inventory from disk and compute the DDL plan."""
    inventory_file = (
        Path(inventory_path)
        if inventory_path
        else Path(metadata_dir) / model.DEFAULT_INVENTORY_FILE_NAME
    )
    catalog_raw, schema_raws = loader.load_raw_metadata(metadata_dir)
    inventory = loader.load_inventory(inventory_file)
    return build_plan(catalog_raw, schema_raws, inventory, catalog_name=catalog_name)
