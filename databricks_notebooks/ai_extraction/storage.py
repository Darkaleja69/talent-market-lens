"""Delta storage DDL, idempotent MERGEs and pure merge simulations.

Tables:
* ``ops.ai_extraction_versions`` — contract versions (``version_id`` PK).
* ``silver.ai_description_extraction`` — content cache keyed by
  ``(description_hash, version_id)``, keeping raw JSON, normalized JSON with
  evidence and the FK to the version.
* ``silver.ai_offer_extraction`` — offer→description map keyed by
  ``(source_scraper, job_id)``.
* ``ops.ai_extraction_runs`` — one row per extraction run/metrics.

The pure helpers mirror the SQL MERGE rules, so the idempotency and
reconciliation logic is testable without Spark. Spark functions use lazy
PySpark imports.
"""
from __future__ import annotations

from datetime import datetime, timezone

OPS_SCHEMA = "ops"
SILVER_SCHEMA = "silver"

VERSIONS_NAME = "ai_extraction_versions"
DESCRIPTIONS_NAME = "ai_description_extraction"
OFFERS_NAME = "ai_offer_extraction"
RUNS_NAME = "ai_extraction_runs"

VERSION_COLUMNS = (
    "version_id",
    "prompt_version",
    "schema_version",
    "model",
    "prompt_hash",
    "schema_hash",
    "created_at",
)
DESCRIPTION_COLUMNS = (
    "description_hash",
    "version_id",
    "status",
    "validation_status",
    "extraction_json",
    "normalized_json",
    "error",
    "attempts",
    "input_tokens",
    "output_tokens",
    "cost_estimate_eur",
    "latency_ms",
    "cache_hit",
    "extracted_at",
)
OFFER_COLUMNS = (
    "source_scraper",
    "job_id",
    "description_hash",
    "version_id",
    "first_seen_at",
    "last_seen_at",
)
RUN_COLUMNS = (
    "run_id",
    "job_id",
    "task_key",
    "started_at",
    "finished_at",
    "status",
    "version_id",
    "endpoint",
    "offers_pending",
    "offers_mapped",
    "offers_queued",
    "descriptions_pending",
    "descriptions_ok",
    "descriptions_error",
    "descriptions_skipped",
    "descriptions_queued",
    "input_tokens",
    "output_tokens",
    "cost_estimate_usd",
    "cost_estimate_eur",
    "latency_p50_ms",
    "latency_p95_ms",
    "cache_hits",
    "error_summary",
    "sample_review_count",
)

VERSION_DDL = """CREATE TABLE IF NOT EXISTS {table} (
  version_id STRING NOT NULL,
  prompt_version STRING NOT NULL,
  schema_version STRING NOT NULL,
  model STRING NOT NULL,
  prompt_hash STRING NOT NULL,
  schema_hash STRING NOT NULL,
  created_at TIMESTAMP NOT NULL
) USING DELTA"""
DESCRIPTION_DDL = """CREATE TABLE IF NOT EXISTS {table} (
  description_hash STRING NOT NULL,
  version_id STRING NOT NULL,
  status STRING NOT NULL,
  validation_status STRING,
  extraction_json STRING,
  normalized_json STRING,
  error STRING,
  attempts INT NOT NULL,
  input_tokens BIGINT NOT NULL,
  output_tokens BIGINT NOT NULL,
  cost_estimate_eur DOUBLE NOT NULL,
  latency_ms DOUBLE NOT NULL,
  cache_hit BOOLEAN NOT NULL,
  extracted_at TIMESTAMP
) USING DELTA"""
OFFER_DDL = """CREATE TABLE IF NOT EXISTS {table} (
  source_scraper STRING NOT NULL,
  job_id STRING NOT NULL,
  description_hash STRING NOT NULL,
  version_id STRING NOT NULL,
  first_seen_at TIMESTAMP NOT NULL,
  last_seen_at TIMESTAMP NOT NULL
) USING DELTA"""
RUNS_DDL = """CREATE TABLE IF NOT EXISTS {table} (
  run_id STRING NOT NULL,
  job_id STRING,
  task_key STRING,
  started_at TIMESTAMP,
  finished_at TIMESTAMP,
  status STRING NOT NULL,
  version_id STRING NOT NULL,
  endpoint STRING NOT NULL,
  offers_pending BIGINT NOT NULL,
  offers_mapped BIGINT NOT NULL,
  offers_queued BIGINT NOT NULL,
  descriptions_pending BIGINT NOT NULL,
  descriptions_ok BIGINT NOT NULL,
  descriptions_error BIGINT NOT NULL,
  descriptions_skipped BIGINT NOT NULL,
  descriptions_queued BIGINT NOT NULL,
  input_tokens BIGINT NOT NULL,
  output_tokens BIGINT NOT NULL,
  cost_estimate_usd DOUBLE NOT NULL,
  cost_estimate_eur DOUBLE NOT NULL,
  latency_p50_ms DOUBLE,
  latency_p95_ms DOUBLE,
  cache_hits BIGINT NOT NULL,
  error_summary STRING,
  sample_review_count INT NOT NULL
) USING DELTA"""


def table_name(catalog, schema, name):
    if catalog:
        return f"{catalog}.{schema}.{name}"
    return f"{schema}.{name}"


def _as_datetime(value, default=None):
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value.strip():
        text = value.strip().replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(text)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except ValueError:
            pass
    return default or datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------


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


def version_metadata(versions, version_id):
    """Resolve prompt/schema/model through the ``version_id`` foreign key."""
    for row in versions or []:
        if row.get("version_id") == version_id:
            return {
                "version_id": row.get("version_id"),
                "prompt_version": row.get("prompt_version"),
                "schema_version": row.get("schema_version"),
                "model": row.get("model"),
            }
    return None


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


# ---------------------------------------------------------------------------
# Content cache: silver.ai_description_extraction
# ---------------------------------------------------------------------------


def apply_description_merge(existing_rows, new_rows):
    """Pure MERGE by ``(description_hash, version_id)``.

    ``ok`` rows are immutable (first accepted extraction wins); ``error`` and
    ``skipped`` rows can be updated by a later attempt; ``queued`` rows are
    not persisted. Duplicate incoming rows collapse to one row.
    """
    result = [dict(row) for row in existing_rows or []]
    index = {
        (str(row.get("description_hash")), str(row.get("version_id"))): position
        for position, row in enumerate(result)
    }
    for incoming in new_rows or []:
        if incoming.get("status") == "queued":
            continue
        key = (str(incoming.get("description_hash")), str(incoming.get("version_id")))
        if key in index:
            current = result[index[key]]
            if current.get("status") == "ok":
                continue
            result[index[key]] = dict(incoming)
        else:
            result.append(dict(incoming))
            index[key] = len(result) - 1
    return result


def description_merge_sql(table, view_name="_ai_description_src"):
    columns = ", ".join(DESCRIPTION_COLUMNS)
    assignments = ",\n".join(
        f"  {column} = s.{column}" for column in DESCRIPTION_COLUMNS[2:]
    )
    return (
        f"MERGE INTO {table} AS t\n"
        f"USING {view_name} AS s\n"
        "ON  t.description_hash = s.description_hash\n"
        "AND t.version_id = s.version_id\n"
        "WHEN MATCHED AND t.status <> 'ok' THEN UPDATE SET\n"
        f"{assignments}\n"
        f"WHEN NOT MATCHED THEN INSERT ({columns})\n"
        f"VALUES ({', '.join(f's.{column}' for column in DESCRIPTION_COLUMNS)})"
    )


# ---------------------------------------------------------------------------
# Offer map: silver.ai_offer_extraction
# ---------------------------------------------------------------------------


def offer_map_rows(offer_records, now=None):
    """Project runner offer records (``status=mapped``) to map table rows."""
    timestamp = _as_datetime(now)
    rows = []
    for record in offer_records or []:
        if record.get("status") != "mapped":
            continue
        rows.append(
            {
                "source_scraper": str(record["source_scraper"]),
                "job_id": str(record["job_id"]),
                "description_hash": str(record["description_hash"]),
                "version_id": str(record["version_id"]),
                "first_seen_at": _as_datetime(record.get("first_seen_at"), timestamp),
                "last_seen_at": _as_datetime(record.get("last_seen_at"), timestamp),
            }
        )
    return rows


def apply_offer_merge(existing_rows, new_rows, now=None):
    """Pure MERGE by ``(source_scraper, job_id)``; preserve ``first_seen_at``."""
    result = [dict(row) for row in existing_rows or []]
    index = {
        (str(row.get("source_scraper")), str(row.get("job_id"))): position
        for position, row in enumerate(result)
    }
    for incoming in new_rows or []:
        key = (str(incoming.get("source_scraper")), str(incoming.get("job_id")))
        last_seen = _as_datetime(incoming.get("last_seen_at"), _as_datetime(now))
        if key in index:
            row = result[index[key]]
            row["description_hash"] = incoming.get("description_hash")
            row["version_id"] = incoming.get("version_id")
            row["last_seen_at"] = last_seen
        else:
            result.append(
                {
                    "source_scraper": key[0],
                    "job_id": key[1],
                    "description_hash": incoming.get("description_hash"),
                    "version_id": incoming.get("version_id"),
                    "first_seen_at": _as_datetime(
                        incoming.get("first_seen_at"), last_seen
                    ),
                    "last_seen_at": last_seen,
                }
            )
            index[key] = len(result) - 1
    return result


def offer_merge_sql(table, view_name="_ai_offer_src"):
    columns = ", ".join(OFFER_COLUMNS)
    return (
        f"MERGE INTO {table} AS t\n"
        f"USING {view_name} AS s\n"
        "ON  t.source_scraper = s.source_scraper\n"
        "AND t.job_id = s.job_id\n"
        "WHEN MATCHED THEN UPDATE SET\n"
        "  description_hash = s.description_hash,\n"
        "  version_id = s.version_id,\n"
        "  last_seen_at = s.last_seen_at\n"
        f"WHEN NOT MATCHED THEN INSERT ({columns})\n"
        f"VALUES ({', '.join(f's.{column}' for column in OFFER_COLUMNS)})"
    )


# ---------------------------------------------------------------------------
# Run metrics: ops.ai_extraction_runs
# ---------------------------------------------------------------------------


def build_run_row(
    summary,
    run_id,
    job_id=None,
    task_key=None,
    endpoint=None,
    sample_review_count=0,
    started_at=None,
    finished_at=None,
):
    """Build one ``ops.ai_extraction_runs`` row from a runner summary."""
    if not str(run_id or "").strip():
        raise ValueError("run_id must be non-empty")
    if not str(summary.get("version_id") or "").strip():
        raise ValueError("summary must carry version_id")
    return {
        "run_id": str(run_id),
        "job_id": None if job_id is None else str(job_id),
        "task_key": None if task_key is None else str(task_key),
        "started_at": _as_datetime(started_at or summary.get("started_at")),
        "finished_at": _as_datetime(finished_at or summary.get("finished_at")),
        "status": str(summary.get("status") or "degraded"),
        "version_id": str(summary["version_id"]),
        "endpoint": str(endpoint or summary.get("endpoint") or "unknown"),
        "offers_pending": int(summary.get("offers_pending", 0)),
        "offers_mapped": int(summary.get("offers_mapped", 0)),
        "offers_queued": int(summary.get("offers_queued", 0)),
        "descriptions_pending": int(summary.get("descriptions_pending", 0)),
        "descriptions_ok": int(summary.get("descriptions_ok", 0)),
        "descriptions_error": int(summary.get("descriptions_error", 0)),
        "descriptions_skipped": int(summary.get("descriptions_skipped", 0)),
        "descriptions_queued": int(summary.get("descriptions_queued", 0)),
        "input_tokens": int(summary.get("input_tokens", 0)),
        "output_tokens": int(summary.get("output_tokens", 0)),
        "cost_estimate_usd": float(summary.get("cost_estimate_usd", 0.0)),
        "cost_estimate_eur": float(summary.get("cost_estimate_eur", 0.0)),
        "latency_p50_ms": summary.get("latency_p50_ms"),
        "latency_p95_ms": summary.get("latency_p95_ms"),
        "cache_hits": int(summary.get("cache_hits", 0)),
        "error_summary": summary.get("error_summary"),
        "sample_review_count": int(sample_review_count or 0),
    }


def apply_run_merge(existing_rows, new_rows):
    """Pure upsert by ``run_id``: one row per run."""
    result = [dict(row) for row in existing_rows or []]
    index = {str(row.get("run_id")): position for position, row in enumerate(result)}
    for incoming in new_rows or []:
        key = str(incoming.get("run_id"))
        if key in index:
            result[index[key]] = dict(incoming)
        else:
            result.append(dict(incoming))
            index[key] = len(result) - 1
    return result


def run_merge_sql(table, view_name="_ai_run_src"):
    return (
        f"MERGE INTO {table} AS t\n"
        f"USING {view_name} AS s\n"
        "ON t.run_id = s.run_id\n"
        "WHEN MATCHED THEN UPDATE SET *\n"
        "WHEN NOT MATCHED THEN INSERT *"
    )


def reconcile_counts(summary):
    """Check the RF-4/RF-10 reconciliation identities on counts."""
    descriptions_ok = (
        int(summary.get("descriptions_pending", 0))
        == int(summary.get("descriptions_ok", 0))
        + int(summary.get("descriptions_error", 0))
        + int(summary.get("descriptions_skipped", 0))
        + int(summary.get("descriptions_queued", 0))
    )
    offers_ok = (
        int(summary.get("offers_pending", 0))
        == int(summary.get("offers_mapped", 0)) + int(summary.get("offers_queued", 0))
    )
    return {
        "ok": descriptions_ok and offers_ok,
        "descriptions_ok": descriptions_ok,
        "offers_ok": offers_ok,
    }


# ---------------------------------------------------------------------------
# Spark helpers (lazy PySpark imports)
# ---------------------------------------------------------------------------


def _string(value):
    return None if value is None else str(value)


def _description_schema():
    from pyspark.sql import types as T

    return T.StructType(
        [
            T.StructField("description_hash", T.StringType(), False),
            T.StructField("version_id", T.StringType(), False),
            T.StructField("status", T.StringType(), False),
            T.StructField("validation_status", T.StringType(), True),
            T.StructField("extraction_json", T.StringType(), True),
            T.StructField("normalized_json", T.StringType(), True),
            T.StructField("error", T.StringType(), True),
            T.StructField("attempts", T.IntegerType(), False),
            T.StructField("input_tokens", T.LongType(), False),
            T.StructField("output_tokens", T.LongType(), False),
            T.StructField("cost_estimate_eur", T.DoubleType(), False),
            T.StructField("latency_ms", T.DoubleType(), False),
            T.StructField("cache_hit", T.BooleanType(), False),
            T.StructField("extracted_at", T.TimestampType(), True),
        ]
    )


def _offer_schema():
    from pyspark.sql import types as T

    return T.StructType(
        [
            T.StructField("source_scraper", T.StringType(), False),
            T.StructField("job_id", T.StringType(), False),
            T.StructField("description_hash", T.StringType(), False),
            T.StructField("version_id", T.StringType(), False),
            T.StructField("first_seen_at", T.TimestampType(), False),
            T.StructField("last_seen_at", T.TimestampType(), False),
        ]
    )


def _version_dataframe(spark, version):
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
    row["created_at"] = _as_datetime(row.get("created_at"))
    return spark.createDataFrame(
        [tuple(row[column] for column in VERSION_COLUMNS)], schema
    )


def _run_schema():
    from pyspark.sql import types as T

    return T.StructType(
        [
            T.StructField("run_id", T.StringType(), False),
            T.StructField("job_id", T.StringType(), True),
            T.StructField("task_key", T.StringType(), True),
            T.StructField("started_at", T.TimestampType(), True),
            T.StructField("finished_at", T.TimestampType(), True),
            T.StructField("status", T.StringType(), False),
            T.StructField("version_id", T.StringType(), False),
            T.StructField("endpoint", T.StringType(), False),
            T.StructField("offers_pending", T.LongType(), False),
            T.StructField("offers_mapped", T.LongType(), False),
            T.StructField("offers_queued", T.LongType(), False),
            T.StructField("descriptions_pending", T.LongType(), False),
            T.StructField("descriptions_ok", T.LongType(), False),
            T.StructField("descriptions_error", T.LongType(), False),
            T.StructField("descriptions_skipped", T.LongType(), False),
            T.StructField("descriptions_queued", T.LongType(), False),
            T.StructField("input_tokens", T.LongType(), False),
            T.StructField("output_tokens", T.LongType(), False),
            T.StructField("cost_estimate_usd", T.DoubleType(), False),
            T.StructField("cost_estimate_eur", T.DoubleType(), False),
            T.StructField("latency_p50_ms", T.DoubleType(), True),
            T.StructField("latency_p95_ms", T.DoubleType(), True),
            T.StructField("cache_hits", T.LongType(), False),
            T.StructField("error_summary", T.StringType(), True),
            T.StructField("sample_review_count", T.IntegerType(), False),
        ]
    )


def _merge(spark, ddl, dataframe, merge_sql, view_name):
    spark.sql(ddl)
    dataframe.createOrReplaceTempView(view_name)
    try:
        spark.sql(merge_sql)
    finally:
        spark.catalog.dropTempView(view_name)


def ensure_version(spark, version, catalog=None, schema=OPS_SCHEMA):
    """Create the versions table if missing and MERGE one version row."""
    table = table_name(catalog, schema, VERSIONS_NAME)
    _merge(
        spark,
        versions_ddl(table),
        _version_dataframe(spark, version),
        version_merge_sql(table),
        "_ai_extraction_version_src",
    )
    return table


def merge_descriptions(spark, records, catalog=None, schema=SILVER_SCHEMA):
    rows = []
    for record in records or []:
        if record.get("status") == "queued":
            continue
        rows.append(
            (
                str(record["description_hash"]),
                str(record["version_id"]),
                str(record["status"]),
                _string(record.get("validation_status")),
                _string(record.get("extraction_json")),
                _string(record.get("normalized_json")),
                _string(record.get("error")),
                int(record.get("attempts", 0)),
                int(record.get("input_tokens", 0)),
                int(record.get("output_tokens", 0)),
                float(record.get("cost_estimate_eur", 0.0)),
                float(record.get("latency_ms", 0.0)),
                bool(record.get("cache_hit", False)),
                _as_datetime(record.get("extracted_at")),
            )
        )
    table = table_name(catalog, schema, DESCRIPTIONS_NAME)
    _merge(
        spark,
        DESCRIPTION_DDL.format(table=table),
        spark.createDataFrame(rows, _description_schema()) if rows else spark.createDataFrame([], _description_schema()),
        description_merge_sql(table),
        "_ai_description_src",
    )
    return table


def merge_offers(spark, records, catalog=None, schema=SILVER_SCHEMA, now=None):
    rows = [
        (
            row["source_scraper"],
            row["job_id"],
            row["description_hash"],
            row["version_id"],
            _as_datetime(row["first_seen_at"]),
            _as_datetime(row["last_seen_at"]),
        )
        for row in offer_map_rows(records, now=now)
    ]
    table = table_name(catalog, schema, OFFERS_NAME)
    _merge(
        spark,
        OFFER_DDL.format(table=table),
        spark.createDataFrame(rows, _offer_schema()) if rows else spark.createDataFrame([], _offer_schema()),
        offer_merge_sql(table),
        "_ai_offer_src",
    )
    return table


def merge_run(spark, row, catalog=None, schema=OPS_SCHEMA):
    missing = [column for column in RUN_COLUMNS if column not in row]
    if missing:
        raise ValueError("missing run columns: " + ", ".join(missing))
    values = []
    for column in RUN_COLUMNS:
        value = row[column]
        if column in ("started_at", "finished_at") and value is not None:
            value = _as_datetime(value)
        values.append(value)
    table = table_name(catalog, schema, RUNS_NAME)
    _merge(
        spark,
        RUNS_DDL.format(table=table),
        spark.createDataFrame([tuple(values)], _run_schema()),
        run_merge_sql(table),
        "_ai_run_src",
    )
    return table


def month_to_date_cost(spark, catalog=None, schema=OPS_SCHEMA, now=None):
    """Estimated EUR spent by extraction runs started in the current month.

    Reads ``ops.ai_extraction_runs`` through the job Spark session (no SQL
    warehouse); a missing table means no previous spend (0.0).
    """
    from ai_extraction import cost

    table = table_name(catalog, schema, RUNS_NAME)
    if not spark.catalog.tableExists(table):
        return 0.0
    rows = [
        row.asDict(recursive=True)
        for row in spark.sql(
            f"SELECT started_at, finished_at, cost_estimate_eur FROM {table}"
        ).collect()
    ]
    return cost.month_to_date_eur(rows, now=now)


def load_cached_descriptions(spark, version_id, catalog=None, schema=SILVER_SCHEMA):
    """Load ``ok`` extraction records for one version as a runner cache."""
    table = table_name(catalog, schema, DESCRIPTIONS_NAME)
    if not spark.catalog.tableExists(table):
        return {}
    columns = ", ".join(DESCRIPTION_COLUMNS)
    cached = {}
    for row in spark.sql(
        f"SELECT {columns} FROM {table} "
        f"WHERE version_id = '{str(version_id).replace(chr(39), chr(39) * 2)}' "
        "AND status = 'ok'"
    ).collect():
        record = row.asDict()
        record["cache_hit"] = True
        cached[(str(record["description_hash"]), str(record["version_id"]))] = record
    return cached


def sync_extraction(
    spark,
    result,
    run_id,
    catalog=None,
    job_id=None,
    task_key=None,
    endpoint=None,
    sample_review_count=0,
    now=None,
):
    """Ensure version, merge extractions/maps and upsert the run metrics row."""
    version = result["version"]
    summary = result["summary"]
    endpoint = endpoint or version.get("model")
    ensure_version(spark, version, catalog=catalog)
    merge_descriptions(spark, result["descriptions"], catalog=catalog)
    merge_offers(spark, result["offers"], catalog=catalog, now=now)
    run_row = build_run_row(
        summary,
        run_id,
        job_id=job_id,
        task_key=task_key,
        endpoint=endpoint,
        sample_review_count=sample_review_count,
        started_at=summary.get("started_at"),
        finished_at=summary.get("finished_at"),
    )
    merge_run(spark, run_row, catalog=catalog)
    return {
        "version_table": table_name(catalog, OPS_SCHEMA, VERSIONS_NAME),
        "description_table": table_name(catalog, SILVER_SCHEMA, DESCRIPTIONS_NAME),
        "offer_table": table_name(catalog, SILVER_SCHEMA, OFFERS_NAME),
        "runs_table": table_name(catalog, OPS_SCHEMA, RUNS_NAME),
        "run_row": run_row,
    }
