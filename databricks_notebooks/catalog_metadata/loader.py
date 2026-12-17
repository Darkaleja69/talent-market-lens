"""Strict JSON loading for the versioned catalog metadata and its inventory.

Pure module (standard library only): no Spark, no network, no Databricks calls.
Duplicate object keys and non-finite numbers are rejected before validation.
"""
from __future__ import annotations

import json
from pathlib import Path

from catalog_metadata import model


class LoadError(Exception):
    """Raised when metadata or inventory files cannot be read or parsed."""


def _reject_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError(f"clave JSON duplicada: {key!r}")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value):
    raise ValueError(f"valor no finito no permitido: {value}")


def loads_strict(text):
    """Parse JSON rejecting duplicate keys and ``NaN``/``Infinity`` literals."""
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_constant,
    )


def load_json(path, label="JSON"):
    """Read a UTF-8 JSON file strictly; raise :class:`LoadError` on any problem."""
    target = Path(path)
    try:
        text = target.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise LoadError(f"no se pudo leer {label} '{target}': {exc}") from exc
    except UnicodeError as exc:
        raise LoadError(f"{label} no es UTF-8 válido ('{target}'): {exc}") from exc
    try:
        return loads_strict(text)
    except ValueError as exc:
        raise LoadError(f"{label} no es JSON válido ('{target}'): {exc}") from exc


def validate_inventory(inventory, source="inventario"):
    """Check the essential inventory shape used by coverage validation."""

    def fail(path, message):
        raise LoadError(f"{source} inválido en '{path}': {message}")

    if not isinstance(inventory, dict):
        fail("root", "debe ser un objeto JSON")
    reference = inventory.get("reference")
    if not isinstance(reference, dict):
        fail("reference", "debe ser un objeto con el catálogo de referencia")
    reference_catalog = reference.get("catalog")
    if not isinstance(reference_catalog, str) or not reference_catalog.strip():
        fail("reference.catalog", "debe ser texto no vacío")
    catalogs = inventory.get("catalogs")
    if not isinstance(catalogs, dict) or not catalogs:
        fail("catalogs", "debe ser un objeto con al menos un catálogo")
    for catalog_name, catalog in catalogs.items():
        base = f"catalogs.{catalog_name}"
        if not isinstance(catalog, dict):
            fail(base, "debe ser un objeto JSON")
        environment = catalog.get("environment")
        if environment not in model.ALLOWED_ENVIRONMENTS:
            fail(
                f"{base}.environment",
                f"debe ser uno de: {', '.join(model.ALLOWED_ENVIRONMENTS)}",
            )
        schemas = catalog.get("schemas")
        if not isinstance(schemas, dict):
            fail(f"{base}.schemas", "debe ser un objeto JSON indexado por esquema")
        for schema_name, schema in schemas.items():
            schema_base = f"{base}.schemas.{schema_name}"
            if not isinstance(schema, dict):
                fail(schema_base, "debe ser un objeto JSON")
            tables = schema.get("tables")
            if not isinstance(tables, dict):
                fail(f"{schema_base}.tables", "debe ser un objeto JSON indexado por tabla")
            for table_name, table in tables.items():
                table_base = f"{schema_base}.tables.{table_name}"
                if not isinstance(table, dict):
                    fail(table_base, "debe ser un objeto JSON")
                columns = table.get("columns")
                if not isinstance(columns, list):
                    fail(f"{table_base}.columns", "debe ser una lista de columnas")
                seen = set()
                for index, column in enumerate(columns):
                    column_base = f"{table_base}.columns[{index}]"
                    if not isinstance(column, dict):
                        fail(column_base, "debe ser un objeto JSON")
                    name = column.get("name")
                    if not isinstance(name, str) or not name.strip():
                        fail(f"{column_base}.name", "debe ser texto no vacío")
                    folded = name.casefold()
                    if folded in seen:
                        fail(f"{column_base}.name", f"columna duplicada: '{name}'")
                    seen.add(folded)
    if reference_catalog not in catalogs:
        fail(
            "reference.catalog",
            f"el catálogo de referencia '{reference_catalog}' no está en 'catalogs'",
        )
    return inventory


def load_inventory(path):
    """Load and shape-check the reference inventory JSON."""
    payload = load_json(path, "inventario de referencia")
    return validate_inventory(payload, source=str(path))


def load_raw_metadata(metadata_dir):
    """Load catalog.json and the four schema JSON files with strict parsing.

    Other files in the directory (for example ``inventory_reference.json``) are
    ignored. Shape validation happens in :mod:`catalog_metadata.validate`.
    """
    base = Path(metadata_dir)
    if not base.is_dir():
        raise LoadError(f"no existe el directorio de metadatos: '{base}'")
    catalog_raw = load_json(base / model.CATALOG_FILE_NAME, "metadatos de catálogo")
    schema_raws = {}
    for schema_name, filename in zip(model.SCHEMA_NAMES, model.SCHEMA_FILE_NAMES):
        schema_raws[schema_name] = load_json(
            base / filename, f"metadatos del esquema {schema_name}"
        )
    return catalog_raw, schema_raws


def load_model(metadata_dir):
    """Load the typed model from metadata files (expects already valid shape)."""
    catalog_raw, schema_raws = load_raw_metadata(metadata_dir)
    return model.build_model(catalog_raw, schema_raws)
