"""Audit metrics and deterministic human-review sample (T-09 / RF-10).

The run row in ``ops.ai_extraction_runs`` is written by ``storage.sync_extraction``
(T-05); this module adds the deterministic review sample, its persistent table
``ops.ai_review`` and the view ``gold.v_ai_review_sample``, plus the run-summary
check helper. Sampling is a pure hash ordering (reproducible for the same
offers and seed) and every text shown to a reviewer is scrubbed of emails and
phones. Proper-name detection remains ``[NO VERIFICADO]`` and is handled by the
human review.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from ai_extraction import validate

REVIEW_SEED = "ai-review-v1"
DEFAULT_SAMPLE_SIZE = 12
PROPER_NAME_DETECTION = "[NO VERIFICADO]"
REVIEW_STATUSES = ("pending", "ok", "fix", "reject")
ERROR_RATE_WARNING_THRESHOLD = 0.20
DEFAULT_CAP_RUN_EUR = 0.25

REVIEW_TABLE = "ai_review"
REVIEW_VIEW = "v_ai_review_sample"

REVIEW_COLUMNS = (
    "review_id",
    "sample_key",
    "run_id",
    "source_scraper",
    "job_id",
    "description_hash",
    "version_id",
    "field",
    "item",
    "value",
    "evidence",
    "confidence",
    "must_have",
    "review_status",
    "review_notes",
    "reviewed_at",
    "selected_at",
)

REVIEW_DATA_COLUMNS = (
    "sample_key",
    "run_id",
    "source_scraper",
    "job_id",
    "description_hash",
    "version_id",
    "field",
    "item",
    "value",
    "evidence",
    "confidence",
    "must_have",
    "selected_at",
)

REVIEW_DDL = """CREATE TABLE IF NOT EXISTS {table} (
  review_id STRING NOT NULL,
  sample_key STRING NOT NULL,
  run_id STRING,
  source_scraper STRING,
  job_id STRING,
  description_hash STRING,
  version_id STRING,
  field STRING,
  item STRING,
  value STRING,
  evidence STRING,
  confidence STRING,
  must_have BOOLEAN,
  review_status STRING NOT NULL,
  review_notes STRING,
  reviewed_at TIMESTAMP,
  selected_at TIMESTAMP
) USING DELTA"""

REVIEW_VIEW_SQL = """CREATE OR REPLACE VIEW {view} AS
SELECT review_id, sample_key, run_id, source_scraper, job_id,
       description_hash, version_id, field, item, value, evidence,
       confidence, must_have, review_status, review_notes, reviewed_at,
       selected_at
FROM {table}"""

REVIEW_VIEW_COLUMNS = (
    "review_id",
    "sample_key",
    "run_id",
    "source_scraper",
    "job_id",
    "description_hash",
    "version_id",
    "field",
    "item",
    "value",
    "evidence",
    "confidence",
    "must_have",
    "review_status",
    "review_notes",
    "reviewed_at",
    "selected_at",
)


def _hash(text):
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def sample_key(source_scraper, job_id, description_hash, seed=REVIEW_SEED):
    """Deterministic pseudo-random key of one offer."""
    return _hash(f"{seed}|{source_scraper}|{job_id}|{description_hash}")


def _clean(value):
    if value is None:
        return None
    text = " ".join(str(value).replace("\x00", " ").split())
    return text or None


def _safe(value):
    text = _clean(value)
    return None if text is None else validate.redact_pii(text)


def _load_json(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip():
        try:
            loaded = validate.loads_strict(value)
        except ValueError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return {}


def _timestamp(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value.strip():
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def _not_abstained(value):
    return value is not None and str(value).strip().lower() not in ("", "unknown", "none")


def flatten_normalized(normalized):
    """Yield ``(field, item, value, evidence, confidence, must_have)`` tuples.

    Only real values are emitted (abstentions and ``unknown`` are skipped) so
    every review row shows something the model actually extracted. The
    contract default ``contract.schedule=full_time`` (T-02b) can appear without
    explicit evidence; it is still shown to the reviewer with the same block
    evidence (or ``null``) because gold uses that normalized value.
    """
    data = normalized if isinstance(normalized, dict) else {}
    tuples = []
    seniority = data.get("seniority") if isinstance(data.get("seniority"), dict) else {}
    if _not_abstained(seniority.get("v")) and seniority.get("v") != "Unknown":
        tuples.append(("seniority", "", seniority.get("v"), seniority.get("e"), seniority.get("c"), None))
    years = data.get("years") if isinstance(data.get("years"), dict) else {}
    if years.get("min") is not None or years.get("max") is not None:
        lo = years.get("min")
        hi = years.get("max")
        value = f"min={lo};max={hi}"
        tuples.append(("years", "", value, years.get("e"), years.get("c"), None))
    education = data.get("education") if isinstance(data.get("education"), dict) else {}
    if _not_abstained(education.get("level")):
        tuples.append(("education.level", "", education.get("level"), education.get("e"), education.get("c"), None))
    if _not_abstained(education.get("field")):
        tuples.append(("education.field", "", education.get("field"), education.get("e"), education.get("c"), None))
    for field, name_key in (
        ("certifications", "name"),
        ("skills", "name"),
        ("benefits", "name"),
        ("languages", "name"),
    ):
        for item in data.get(field) or []:
            if not isinstance(item, dict) or not _not_abstained(item.get(name_key)):
                continue
            name = item.get(name_key)
            if field == "skills":
                must = item.get("must")
                value = "must" if must is True else ("nice" if must is False else "unspecified")
                tuples.append((field, name, value, item.get("e"), item.get("c"), must if isinstance(must, bool) else None))
            elif field == "languages":
                level = item.get("level") if _not_abstained(item.get("level")) else None
                tuples.append((field, name, level or name, item.get("e"), item.get("c"), None))
            else:
                tuples.append((field, name, name, item.get("e"), item.get("c"), None))
    contract = data.get("contract") if isinstance(data.get("contract"), dict) else {}
    if _not_abstained(contract.get("type")):
        tuples.append(("contract.type", "", contract.get("type"), contract.get("e"), contract.get("c"), None))
    if _not_abstained(contract.get("schedule")):
        tuples.append(("contract.schedule", "", contract.get("schedule"), contract.get("e"), contract.get("c"), None))
    usage = data.get("ai_usage") if isinstance(data.get("ai_usage"), dict) else {}
    if isinstance(usage.get("uses"), bool):
        tuples.append(("ai_usage.uses", "", str(usage.get("uses")).lower(), usage.get("e"), usage.get("c"), None))
    if _not_abstained(usage.get("type")):
        tuples.append(("ai_usage.type", "", usage.get("type"), usage.get("e"), usage.get("c"), None))
    salary = data.get("salary_mentioned") if isinstance(data.get("salary_mentioned"), dict) else {}
    if salary.get("mentioned") is True:
        value = _not_abstained(salary.get("raw")) and str(salary.get("raw")) or ""
        if not value:
            lo = salary.get("min")
            hi = salary.get("max")
            value = f"{lo}-{hi} {salary.get('currency') or ''} {salary.get('period') or ''}".strip()
        tuples.append(("salary_mentioned", "", value, salary.get("e"), salary.get("c"), None))
    return tuples


def build_review_sample(
    offers,
    descriptions,
    *,
    run_id=None,
    sample_size=DEFAULT_SAMPLE_SIZE,
    seed=REVIEW_SEED,
    now=None,
):
    """Build the deterministic review sample (pure, no Spark, no I/O).

    Offers are eligible when their ``(description_hash, version_id)`` points to
    an ``ok`` extraction. Eligibility is ordered by :func:`sample_key`; the
    first ``sample_size`` distinct descriptions are selected (offers sharing a
    description show the same value/evidence, so they are reviewed once).
    Every text value/evidence is scrubbed with :func:`validate.redact_pii`.
    """
    sample_size = max(0, int(sample_size))
    selected_at = _timestamp(now)
    descs = {}
    for description in descriptions or []:
        if description.get("status") != "ok":
            continue
        key = (str(description.get("description_hash")), str(description.get("version_id")))
        descs[key] = description
    candidates = []
    seen_offers = set()
    for offer in offers or []:
        source = _clean(offer.get("source_scraper"))
        job_id = _clean(offer.get("job_id"))
        if not source or not job_id:
            continue
        offer_key = (source, job_id)
        if offer_key in seen_offers:
            continue
        seen_offers.add(offer_key)
        description_hash = str(offer.get("description_hash"))
        version_id = str(offer.get("version_id"))
        description = descs.get((description_hash, version_id))
        if description is None:
            continue
        key = sample_key(source, job_id, description_hash, seed=seed)
        candidates.append((key, source, job_id, description_hash, version_id, description))
    candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    rows = []
    selected_offers = []
    selected_descriptions = set()
    for key, source, job_id, description_hash, version_id, description in candidates:
        if len(selected_offers) >= sample_size:
            break
        if description_hash in selected_descriptions:
            continue
        selected_descriptions.add(description_hash)
        normalized = _load_json(description.get("normalized_json"))
        offer_rows = []
        for field, item, value, evidence, confidence, must_have in flatten_normalized(normalized):
            safe_value = _safe(value)
            if safe_value is None:
                continue
            safe_item = _safe(item) or ""
            safe_evidence = _safe(evidence)
            safe_confidence = _safe(confidence)
            identity = "|".join(
                [
                    seed,
                    source,
                    job_id,
                    description_hash,
                    field,
                    safe_item,
                    safe_value,
                ]
            )
            offer_rows.append(
                {
                    "review_id": _hash(identity)[:24],
                    "sample_key": key,
                    "run_id": None if run_id is None else str(run_id),
                    "source_scraper": source,
                    "job_id": job_id,
                    "description_hash": description_hash,
                    "version_id": version_id,
                    "field": field,
                    "item": safe_item,
                    "value": safe_value,
                    "evidence": safe_evidence,
                    "confidence": safe_confidence,
                    "must_have": must_have,
                    "review_status": "pending",
                    "review_notes": None,
                    "reviewed_at": None,
                    "selected_at": selected_at,
                }
            )
        if offer_rows:
            rows.extend(offer_rows)
            selected_offers.append((source, job_id, description_hash))
    return {
        "rows": rows,
        "sample_review_count": len(selected_offers),
        "offers": [
            {"source_scraper": source, "job_id": job_id, "description_hash": digest}
            for source, job_id, digest in selected_offers
        ],
    }


def apply_review_merge(existing_rows, new_rows):
    """Pure MERGE by ``review_id``; human review columns are preserved."""
    result = [dict(row) for row in existing_rows or []]
    index = {str(row.get("review_id")): position for position, row in enumerate(result)}
    for incoming in new_rows or []:
        key = str(incoming.get("review_id"))
        if key in index:
            current = result[index[key]]
            merged = dict(current)
            for column in REVIEW_DATA_COLUMNS:
                merged[column] = incoming.get(column)
            merged.setdefault("review_status", current.get("review_status") or "pending")
            merged.setdefault("review_notes", current.get("review_notes"))
            merged.setdefault("reviewed_at", current.get("reviewed_at"))
            result[index[key]] = merged
        else:
            row = dict(incoming)
            row.setdefault("review_status", "pending")
            row.setdefault("review_notes", None)
            row.setdefault("reviewed_at", None)
            result.append(row)
            index[key] = len(result) - 1
    return result


def review_table_name(catalog, schema="ops"):
    from ai_extraction.storage import table_name

    return table_name(catalog, schema, REVIEW_TABLE)


def review_view_name(catalog, schema="gold"):
    from ai_extraction.storage import table_name

    return table_name(catalog, schema, REVIEW_VIEW)


def review_merge_sql(table, view_name="_ai_review_src"):
    assignments = ",\n".join(f"  {column} = s.{column}" for column in REVIEW_DATA_COLUMNS)
    columns = ", ".join(REVIEW_COLUMNS)
    return (
        f"MERGE INTO {table} AS t\n"
        f"USING {view_name} AS s\n"
        "ON t.review_id = s.review_id\n"
        "WHEN MATCHED THEN UPDATE SET\n"
        f"{assignments}\n"
        f"WHEN NOT MATCHED THEN INSERT ({columns})\n"
        f"VALUES ({', '.join(f's.{column}' for column in REVIEW_COLUMNS)})"
    )


def build_run_check(run_row, *, cap_run_eur=DEFAULT_CAP_RUN_EUR, error_rate_threshold=ERROR_RATE_WARNING_THRESHOLD):
    """Build the ``ai_extraction_status`` check for Publish_Run_Summary.

    ``ok`` is true for ``status in ('ok', 'degraded')`` when the cost is
    within the run cap and both reconciliation identities hold. A
    ``degraded`` run stays visible through ``status``/``degraded``/``warning``
    without making the closing task red; a missing row or ``error`` status
    fails the check.
    """
    if not isinstance(run_row, dict) or not run_row:
        return {
            "ok": False,
            "status": None,
            "degraded": False,
            "cost_estimate_eur": None,
            "cap_run_eur": float(cap_run_eur),
            "cost_within_cap": False,
            "reconciliation_ok": False,
            "descriptions_error": None,
            "descriptions_queued": None,
            "error_rate": None,
            "error_rate_above_threshold": False,
            "warning": False,
            "missing": True,
        }

    def _int(name):
        value = run_row.get(name)
        if isinstance(value, bool):
            return 0
        try:
            return 0 if value is None else int(value)
        except (TypeError, ValueError):
            return 0

    def _num(name):
        value = run_row.get(name)
        if isinstance(value, bool):
            return None
        try:
            return None if value is None else float(value)
        except (TypeError, ValueError):
            return None

    status = run_row.get("status")
    cost = _num("cost_estimate_eur")
    pending = _int("descriptions_pending")
    ok = _int("descriptions_ok")
    error = _int("descriptions_error")
    skipped = _int("descriptions_skipped")
    queued = _int("descriptions_queued")
    offers_pending = _int("offers_pending")
    mapped = _int("offers_mapped")
    offers_queued = _int("offers_queued")
    rec_desc = pending == ok + error + skipped + queued
    rec_offers = offers_pending == mapped + offers_queued
    reconciliation_ok = rec_desc and rec_offers
    within_cap = cost is not None and cost <= float(cap_run_eur) + 1e-9
    attempted = ok + error
    error_rate = None if attempted == 0 else error / attempted
    above = error_rate is not None and error_rate > float(error_rate_threshold)
    ok_check = status in ("ok", "degraded") and within_cap and reconciliation_ok
    return {
        "ok": ok_check,
        "status": status,
        "degraded": status == "degraded",
        "cost_estimate_eur": cost,
        "cap_run_eur": float(cap_run_eur),
        "cost_within_cap": within_cap,
        "reconciliation_ok": reconciliation_ok,
        "descriptions_error": error,
        "descriptions_queued": queued,
        "error_rate": error_rate,
        "error_rate_above_threshold": above,
        "warning": status == "degraded" or above,
        "missing": False,
    }


def _review_schema():
    from pyspark.sql import types as T

    return T.StructType(
        [
            T.StructField("review_id", T.StringType(), False),
            T.StructField("sample_key", T.StringType(), False),
            T.StructField("run_id", T.StringType(), True),
            T.StructField("source_scraper", T.StringType(), True),
            T.StructField("job_id", T.StringType(), True),
            T.StructField("description_hash", T.StringType(), True),
            T.StructField("version_id", T.StringType(), True),
            T.StructField("field", T.StringType(), True),
            T.StructField("item", T.StringType(), True),
            T.StructField("value", T.StringType(), True),
            T.StructField("evidence", T.StringType(), True),
            T.StructField("confidence", T.StringType(), True),
            T.StructField("must_have", T.BooleanType(), True),
            T.StructField("review_status", T.StringType(), False),
            T.StructField("review_notes", T.StringType(), True),
            T.StructField("reviewed_at", T.TimestampType(), True),
            T.StructField("selected_at", T.TimestampType(), True),
        ]
    )


def sync_review_sample(spark, rows, *, catalog=None, ops_schema="ops", gold_schema="gold"):
    """Create/MERGE ``ops.ai_review`` and replace the review view."""
    table = review_table_name(catalog, ops_schema)
    view = review_view_name(catalog, gold_schema)
    spark.sql(REVIEW_DDL.format(table=table))
    values = []
    for row in rows or []:
        run_row = []
        for column in REVIEW_COLUMNS:
            value = row.get(column)
            if column in ("reviewed_at", "selected_at") and value is not None:
                value = _timestamp(value)
            if column == "review_status" and value is None:
                value = "pending"
            run_row.append(value)
        values.append(tuple(run_row))
    frame = spark.createDataFrame(values, _review_schema())
    frame.createOrReplaceTempView("_ai_review_src")
    try:
        spark.sql(review_merge_sql(table))
    finally:
        spark.catalog.dropTempView("_ai_review_src")
    spark.sql(REVIEW_VIEW_SQL.format(view=view, table=table))
    return {"table": table, "view": view, "rows": len(values)}


def snapshot_payload(run_row, review_rows=None):
    """JSON-serializable snapshot consumed by ``cli.py metrics --last``."""
    def _serialize(value):
        if isinstance(value, datetime):
            return value.isoformat()
        return value

    run = {key: _serialize(value) for key, value in (run_row or {}).items()}
    rows = []
    for row in review_rows or []:
        rows.append({key: _serialize(value) for key, value in row.items()})
    return {"run": run, "sample": rows}
