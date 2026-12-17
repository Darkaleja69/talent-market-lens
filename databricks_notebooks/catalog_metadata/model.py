"""Data model and contract constants for the versioned catalog metadata.

Pure module (standard library only): no Spark, no network, no credentials.
The JSON contract is documented in specs/015-Catalog-Metadata/plan.md (section 2).
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, Optional, Tuple

SCHEMA_NAMES: Tuple[str, ...] = ("bronze", "silver", "gold", "ops")
CATALOG_FILE_NAME = "catalog.json"
SCHEMA_FILE_NAMES: Tuple[str, ...] = tuple(f"{name}.json" for name in SCHEMA_NAMES)
DEFAULT_INVENTORY_FILE_NAME = "inventory_reference.json"

ALLOWED_ENVIRONMENTS: Tuple[str, ...] = ("dev", "prod")
ALLOWED_TAG_KEYS: Tuple[str, ...] = (
    "layer",
    "domain",
    "sensitivity",
    "freshness",
    "managed_by",
)
LAYER_VALUES: Tuple[str, ...] = SCHEMA_NAMES
SENSITIVITY_VALUES: Tuple[str, ...] = ("none", "internal", "confidential", "restricted")
FRESHNESS_VALUES: Tuple[str, ...] = ("daily", "weekly", "monthly", "manual", "static")
MANAGED_BY_VALUE = "talent-market-lens"

# Mandatory tags per metadata level; any other allowed key is optional.
REQUIRED_TAGS_BY_LEVEL: Dict[str, frozenset] = {
    "catalog": frozenset({"domain", "managed_by"}),
    "schema": frozenset({"layer", "domain", "managed_by"}),
    "table": frozenset({"layer", "domain", "managed_by"}),
    "column": frozenset({"sensitivity"}),
}

CATALOG_FIELDS = frozenset({"comment", "tags"})
CATALOG_REQUIRED_FIELDS = CATALOG_FIELDS
SCHEMA_FIELDS = frozenset(
    {"schema", "comment", "tags", "exclusions", "environment_exceptions", "tables"}
)
SCHEMA_REQUIRED_FIELDS = frozenset({"schema", "comment", "tags", "tables"})
EXCLUSION_FIELDS = frozenset({"object", "reason"})
ENVIRONMENT_EXCEPTION_FIELDS = frozenset({"object", "environments", "reason"})
TABLE_FIELDS = frozenset(
    {
        "comment",
        "grain",
        "use_when",
        "avoid_when",
        "freshness",
        "caveats",
        "known_quality",
        "primary_key",
        "relationships",
        "tags",
        "columns",
    }
)
TABLE_REQUIRED_FIELDS = frozenset(
    {
        "comment",
        "grain",
        "use_when",
        "avoid_when",
        "freshness",
        "caveats",
        "tags",
        "columns",
    }
)
COLUMN_FIELDS = frozenset(
    {"comment", "tags", "unit", "allowed_values", "provenance", "contract", "confidence"}
)
COLUMN_REQUIRED_FIELDS = frozenset({"comment", "tags"})
RELATIONSHIP_FIELDS = frozenset({"columns", "references"})

NAME_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,255}$")
DOMAIN_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
REFERENCE_PATTERN = re.compile(
    r"^(?P<schema>[A-Za-z_][A-Za-z0-9_]*)\."
    r"(?P<table>[A-Za-z_][A-Za-z0-9_]*)\."
    r"(?P<column>[A-Za-z_][A-Za-z0-9_]*)$"
)
GRAIN_PATTERN = re.compile(r"^one row per\s+\S", re.IGNORECASE)

# (minimum characters, maximum characters) for user-facing metadata texts.
TEXT_LIMITS: Dict[str, Tuple[int, int]] = {
    "catalog.comment": (10, 1000),
    "schema.comment": (10, 1000),
    "table.comment": (10, 1000),
    "table.grain": (10, 300),
    "table.freshness": (3, 200),
    "table.known_quality": (3, 500),
    "table.use_when_item": (3, 300),
    "table.avoid_when_item": (3, 300),
    "table.caveat_item": (3, 500),
    "column.comment": (5, 1000),
    "column.unit": (1, 64),
    "column.provenance": (3, 300),
    "column.contract": (3, 300),
    "column.confidence": (3, 300),
    "column.allowed_value": (1, 100),
    "exclusion.reason": (1, 500),
    "environment_exception.reason": (1, 500),
    "tag_value": (1, 64),
}
MAX_LIST_ITEMS = 12
MAX_ALLOWED_VALUES = 30
MAX_PRIMARY_KEY_COLUMNS = 10
MAX_RELATIONSHIP_COLUMNS = 10
MAX_RELATIONSHIPS = 20
TAG_VALUE_MAX_CHARS = 64


@dataclass(frozen=True)
class ColumnMetadata:
    name: str
    comment: str
    tags: Dict[str, str]
    unit: Optional[str] = None
    allowed_values: Tuple[str, ...] = ()
    provenance: Optional[str] = None
    contract: Optional[str] = None
    confidence: Optional[str] = None


@dataclass(frozen=True)
class TableMetadata:
    name: str
    comment: str
    grain: str
    use_when: Tuple[str, ...]
    avoid_when: Tuple[str, ...]
    freshness: str
    caveats: Tuple[str, ...]
    tags: Dict[str, str]
    columns: Dict[str, ColumnMetadata]
    primary_key: Tuple[str, ...] = ()
    relationships: Tuple[Dict[str, object], ...] = ()
    known_quality: Optional[str] = None


@dataclass(frozen=True)
class SchemaMetadata:
    name: str
    comment: str
    tags: Dict[str, str]
    tables: Dict[str, TableMetadata]
    exclusions: Tuple[Dict[str, str], ...] = ()
    environment_exceptions: Tuple[Dict[str, object], ...] = ()


@dataclass(frozen=True)
class CatalogMetadata:
    comment: str
    tags: Dict[str, str]
    schemas: Dict[str, SchemaMetadata]


def build_model(catalog_raw: dict, schema_raws: dict) -> CatalogMetadata:
    """Build the typed model from already validated raw JSON structures."""
    schemas: Dict[str, SchemaMetadata] = {}
    for schema_name in SCHEMA_NAMES:
        raw_schema = schema_raws.get(schema_name, {})
        tables: Dict[str, TableMetadata] = {}
        for table_name, raw_table in raw_schema.get("tables", {}).items():
            columns: Dict[str, ColumnMetadata] = {}
            for column_name, raw_column in raw_table.get("columns", {}).items():
                columns[column_name] = ColumnMetadata(
                    name=column_name,
                    comment=raw_column["comment"],
                    tags=dict(raw_column.get("tags", {})),
                    unit=raw_column.get("unit"),
                    allowed_values=tuple(raw_column.get("allowed_values", ())),
                    provenance=raw_column.get("provenance"),
                    contract=raw_column.get("contract"),
                    confidence=raw_column.get("confidence"),
                )
            tables[table_name] = TableMetadata(
                name=table_name,
                comment=raw_table["comment"],
                grain=raw_table["grain"],
                use_when=tuple(raw_table.get("use_when", ())),
                avoid_when=tuple(raw_table.get("avoid_when", ())),
                freshness=raw_table["freshness"],
                caveats=tuple(raw_table.get("caveats", ())),
                tags=dict(raw_table.get("tags", {})),
                columns=columns,
                primary_key=tuple(raw_table.get("primary_key", ())),
                relationships=tuple(dict(item) for item in raw_table.get("relationships", ())),
                known_quality=raw_table.get("known_quality"),
            )
        schemas[schema_name] = SchemaMetadata(
            name=schema_name,
            comment=raw_schema["comment"],
            tags=dict(raw_schema.get("tags", {})),
            tables=tables,
            exclusions=tuple(dict(item) for item in raw_schema.get("exclusions", ())),
            environment_exceptions=tuple(
                dict(item) for item in raw_schema.get("environment_exceptions", ())
            ),
        )
    return CatalogMetadata(
        comment=catalog_raw["comment"],
        tags=dict(catalog_raw.get("tags", {})),
        schemas=schemas,
    )
