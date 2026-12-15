"""Delta storage DDL, idempotent MERGEs and pure merge simulations.

T-04 owns the contract version table; T-05 extends this module with the
content cache, the offer map and the run metrics table. The pure helpers mirror
the SQL MERGE semantics so they can be tested without Spark.
"""
from __future__ import annotations

from datetime import datetime, timezone

OPS_SCHEMA = "ops"
SILVER_SCHEMA = "silver"

VERSIONS_NAME = "ai_extraction_versions"
VERSION_COLUMNS = (
    "version_id",
    "prompt_version",
    "schema_version",
    "model",
    "prompt_hash",
    "schema_hash",
    "created_at",
)
VERSION_DDL = f"""CREATE TABLE IF NOT EXISTS {{table}} (
  version_id STRING NOT NULL,
  prompt_version STRING NOT NULL,
  schema_version STRING NOT NULL,
  model STRING NOT NULL,
  prompt_hash STRING NOT NULL,
  schema_hash STRING NOT NULL,
  created_at TIMESTAMP NOT NULL
) USING DELTA"""


def table_name(catalog, schema, name):
    if catalog:
        return f"{catalog}.{schema}.{name}"
    return f"{schema}.{name}"


def version_identity(row):
    return (
        str(row.get("version_id")),
        str(row.get("prompt_version")),
        str(row.get("schema_version")),
        str(row.get("model")),
        str(row.get("prompt_hash")),
        str(row.get("schema_hash")),
    )


def apply_version_merge(existing_rows, new_rows):
    """Pure version MERGE: same tuple/version_id is one row; keep created_at."""
    result = [dict(row) for row in existing_rows or []]
    seen = {version_identity(row): index for index, row in enumerate(result)}
    for incoming in new_rows or []:
        identity = version_identity(incoming)
        if identity in seen:
            continue
        row = dict(incoming)
        row.setdefault("created_at", datetime.now(timezone.utc))
        result.append(row)
        seen[identity] = len(result) - 1
    return result


def versions_ddl(table):
    return VERSION_DDL.format(table=table)


def version_merge_sql(table, view_name="_ai_extraction_version_src"):
    return (
        f"MERGE INTO {table} AS t\n"
        f"USING {view_name} AS s\n"
        "ON  t.version_id = s.version_id\n"
        "AND t.prompt_version = s.prompt_version\n"
        "AND t.schema_version = s.schema_version\n"
        "AND t.model = s.model\n"
        "AND t.prompt_hash = s.prompt_hash\n"
        "AND t.schema_hash = s.schema_hash\n"
        "WHEN NOT MATCHED THEN INSERT (\n"
        "  version_id, prompt_version, schema_version, model,\n"
        "  prompt_hash, schema_hash, created_at\n"
        ")\n"
        "VALUES (\n"
        "  s.version_id, s.prompt_version, s.schema_version, s.model,\n"
        "  s.prompt_hash, s.schema_hash, s.created_at\n"
        ")"
    )


def version_dataframe(spark, version):
    from pyspark.sql import types as T

    schema = T.StructType(
        [
            T.StructField("version_id", T.StringType(), False),
            T.StructField("prompt_version", T.StringType(), False),
            T.StructField("schema_version", T.StringType(), False),
            T.StructField("model", T.StringType(), False),
            T.StructField("prompt_hash", T.StringType(), False),
            T.StructField("schema_hash", T.StringType(), False),
            T.StructField("created_at", T.TimestampType(), False),
        ]
    )
    row = {column: version.get(column) for column in VERSION_COLUMNS}
    if not isinstance(row.get("created_at"), datetime):
        row["created_at"] = datetime.now(timezone.utc)
    return spark.createDataFrame([tuple(row[column] for column in VERSION_COLUMNS)], schema)


def ensure_version(spark, version, catalog=None, schema=OPS_SCHEMA):
    """Create the versions table if missing and MERGE one version row."""
    table = table_name(catalog, schema, VERSIONS_NAME)
    spark.sql(versions_ddl(table))
    view_name = "_ai_extraction_version_src"
    version_dataframe(spark, version).createOrReplaceTempView(view_name)
    try:
        spark.sql(version_merge_sql(table, view_name))
    finally:
        spark.catalog.dropTempView(view_name)
    return table
