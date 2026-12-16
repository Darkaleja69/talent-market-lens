"""Gold-layer integration for the governed AI extraction (T-06).

The silver tables are content-addressed: ``silver.ai_offer_extraction`` maps an
offer to ``(description_hash, version_id)`` and ``silver.ai_description_extraction``
stores one extraction per ``(description_hash, version_id)``.  Gold exposes:

* the 19 nullable scalar ``ai_*`` columns in ``gold.fact_offers``; and
* four bridge tables (skills, languages, certifications, benefits) plus the
  ``v_fact_offer_skills_all`` view that unions regex skills (``source=regex``)
  with AI skills (``source=llm``).

Selection rule: prefer the extraction of the offer's winning ``source_scraper``
and, when that source has no ``ok`` extraction, any ``ok`` extraction ordered by
confidence (highest first) and recency.  Among versions of the same description
the latest ``ok`` row wins, preferring the version referenced by the offer map
as a tie-breaker.  Offers without a usable extraction keep ``NULL`` in every
``ai_*`` column and never disappear from ``fact_offers``.

Pure helpers mirror the Spark expressions so the selection, mapping and DDL
contracts are testable without Spark; PySpark is imported lazily.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ai_extraction import normalize

AI_SCALAR_COLUMNS = (
    "ai_seniority",
    "ai_years_min",
    "ai_years_max",
    "ai_education_level",
    "ai_education_field",
    "ai_contract_type",
    "ai_contract_schedule",
    "ai_usage_type",
    "ai_uses_ai",
    "ai_salary_mentioned",
    "ai_salary_raw",
    "ai_salary_min",
    "ai_salary_max",
    "ai_salary_currency",
    "ai_salary_period",
    "ai_confidence",
    "ai_prompt_version",
    "ai_model",
    "ai_extracted_at",
)

AI_SCALAR_TYPES = {
    "ai_seniority": "string",
    "ai_years_min": "int",
    "ai_years_max": "int",
    "ai_education_level": "string",
    "ai_education_field": "string",
    "ai_contract_type": "string",
    "ai_contract_schedule": "string",
    "ai_usage_type": "string",
    "ai_uses_ai": "boolean",
    "ai_salary_mentioned": "boolean",
    "ai_salary_raw": "string",
    "ai_salary_min": "double",
    "ai_salary_max": "double",
    "ai_salary_currency": "string",
    "ai_salary_period": "string",
    "ai_confidence": "string",
    "ai_prompt_version": "string",
    "ai_model": "string",
    "ai_extracted_at": "timestamp",
}

_SQL_TYPES = {
    "string": "STRING",
    "int": "INT",
    "boolean": "BOOLEAN",
    "double": "DOUBLE",
    "timestamp": "TIMESTAMP",
}

# 19-column DDL fragment for gold.fact_offers (nullable, additive).
AI_SCALAR_DDL = ",\n  ".join(
    f"{column} {_SQL_TYPES[AI_SCALAR_TYPES[column]]}"
    for column in AI_SCALAR_COLUMNS
)

BRIDGE_COLUMNS = {
    "fact_offer_skills_ai": (
        "JobID",
        "Skill",
        "MustHave",
        "Evidence",
        "Confidence",
        "PromptVersion",
        "Model",
        "ExtractedAt",
    ),
    "fact_offer_languages": (
        "JobID",
        "Language",
        "Level",
        "Evidence",
        "Confidence",
    ),
    "fact_offer_certifications": (
        "JobID",
        "Certification",
        "Evidence",
        "Confidence",
    ),
    "fact_offer_benefits": (
        "JobID",
        "Benefit",
        "Evidence",
        "Confidence",
    ),
}

BRIDGE_DDL = {
    "fact_offer_skills_ai": """CREATE TABLE IF NOT EXISTS {table} (
  JobID STRING,
  Skill STRING,
  MustHave BOOLEAN,
  Evidence STRING,
  Confidence STRING,
  PromptVersion STRING,
  Model STRING,
  ExtractedAt TIMESTAMP
) USING DELTA""",
    "fact_offer_languages": """CREATE TABLE IF NOT EXISTS {table} (
  JobID STRING,
  Language STRING,
  Level STRING,
  Evidence STRING,
  Confidence STRING
) USING DELTA""",
    "fact_offer_certifications": """CREATE TABLE IF NOT EXISTS {table} (
  JobID STRING,
  Certification STRING,
  Evidence STRING,
  Confidence STRING
) USING DELTA""",
    "fact_offer_benefits": """CREATE TABLE IF NOT EXISTS {table} (
  JobID STRING,
  Benefit STRING,
  Evidence STRING,
  Confidence STRING
) USING DELTA""",
}

SKILLS_ALL_VIEW_COLUMNS = (
    "JobID",
    "Skill",
    "MustHave",
    "Evidence",
    "Confidence",
    "source",
)

SKILLS_ALL_VIEW_SQL = """CREATE OR REPLACE VIEW {view} AS
SELECT JobID, Skill, CAST(NULL AS BOOLEAN) AS MustHave,
       CAST(NULL AS STRING) AS Evidence, CAST(NULL AS STRING) AS Confidence,
       'regex' AS source
FROM {regex_table}
UNION ALL
SELECT JobID, Skill, MustHave, Evidence, Confidence, 'llm' AS source
FROM {ai_table}"""

# Every contract field is represented in gold either as a scalar column or as
# a bridge table; used by the schema-coverage test.
CONTRACT_COVERAGE = {
    "seniority": ("ai_seniority",),
    "years": ("ai_years_min", "ai_years_max"),
    "education": ("ai_education_level", "ai_education_field"),
    "certifications": ("fact_offer_certifications",),
    "languages": ("fact_offer_languages",),
    "skills": ("fact_offer_skills_ai",),
    "benefits": ("fact_offer_benefits",),
    "contract": ("ai_contract_type", "ai_contract_schedule"),
    "ai_usage": ("ai_usage_type", "ai_uses_ai"),
    "salary_mentioned": (
        "ai_salary_mentioned",
        "ai_salary_raw",
        "ai_salary_min",
        "ai_salary_max",
        "ai_salary_currency",
        "ai_salary_period",
    ),
}


def _load_json(value):
    if isinstance(value, str):
        if not value.strip():
            return {}
        try:
            loaded = json.loads(value)
        except ValueError:
            return {}
        return loaded if isinstance(loaded, dict) else {}
    return value if isinstance(value, dict) else {}


def _timestamp(value):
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
    return None


def _scalar_columns_from_normalized(normalized):
    """Map a normalized extraction to the 16 value/confidence scalar columns.

    Abstentions map to ``NULL`` except ``ai_salary_mentioned``: the contract
    boolean ``false`` is a real answer (salary not mentioned), while an absent
    extraction leaves it ``NULL``.  ``ai_contract_schedule`` keeps the
    normalized value (including the contract's ``full_time`` default).
    """
    data = normalized if isinstance(normalized, dict) else {}
    seniority = data.get("seniority") if isinstance(data.get("seniority"), dict) else {}
    years = data.get("years") if isinstance(data.get("years"), dict) else {}
    education = data.get("education") if isinstance(data.get("education"), dict) else {}
    contract = data.get("contract") if isinstance(data.get("contract"), dict) else {}
    usage = data.get("ai_usage") if isinstance(data.get("ai_usage"), dict) else {}
    salary = (
        data.get("salary_mentioned")
        if isinstance(data.get("salary_mentioned"), dict)
        else {}
    )

    seniority_value = seniority.get("v")
    if seniority_value in (None, "Unknown"):
        seniority_value = None
    education_level = education.get("level")
    if education_level in (None, "unknown"):
        education_level = None
    contract_type = contract.get("type")
    if contract_type in (None, "unknown"):
        contract_type = None
    usage_type = usage.get("type")
    if usage_type in (None, "unknown"):
        usage_type = None
    period = salary.get("period")
    if period in (None, "unknown"):
        period = None
    uses = usage.get("uses")
    mentioned = salary.get("mentioned")
    return {
        "ai_seniority": seniority_value,
        "ai_years_min": years.get("min"),
        "ai_years_max": years.get("max"),
        "ai_education_level": education_level,
        "ai_education_field": education.get("field") or None,
        "ai_contract_type": contract_type,
        "ai_contract_schedule": contract.get("schedule"),
        "ai_usage_type": usage_type,
        "ai_uses_ai": uses if isinstance(uses, bool) else None,
        "ai_salary_mentioned": mentioned if isinstance(mentioned, bool) else None,
        "ai_salary_raw": salary.get("raw") or None,
        "ai_salary_min": salary.get("min"),
        "ai_salary_max": salary.get("max"),
        "ai_salary_currency": salary.get("currency") or None,
        "ai_salary_period": period,
    }


def _confidence_from_normalized(normalized, raw_schedule=None):
    """Mirror ``normalize.extraction_confidence`` from a normalized dict.

    Used when the raw ``extraction_json`` is absent (only ``normalized_json``
    is available) and for Spark parity: the default ``full_time`` schedule is
    not counted unless the raw schedule was explicit or the type is declared.
    """
    data = normalized if isinstance(normalized, dict) else {}
    values = []
    seniority = data.get("seniority") if isinstance(data.get("seniority"), dict) else {}
    if seniority.get("v") not in (None, "Unknown"):
        values.append(seniority.get("c"))
    years = data.get("years") if isinstance(data.get("years"), dict) else {}
    if years.get("min") is not None or years.get("max") is not None:
        values.append(years.get("c"))
    education = data.get("education") if isinstance(data.get("education"), dict) else {}
    if education.get("level") not in (None, "unknown") or education.get("field"):
        values.append(education.get("c"))
    for field in ("certifications", "languages", "skills", "benefits"):
        for item in data.get(field) or []:
            if isinstance(item, dict):
                values.append(item.get("c"))
    contract = data.get("contract") if isinstance(data.get("contract"), dict) else {}
    raw_key = None if raw_schedule is None else str(raw_schedule).strip().lower()
    raw_explicit = raw_key not in (None, "", "unknown")
    if contract.get("type") not in (None, "unknown") or raw_explicit:
        values.append(contract.get("c"))
    usage = data.get("ai_usage") if isinstance(data.get("ai_usage"), dict) else {}
    if usage.get("uses") is not None or usage.get("type") not in (None, "unknown"):
        values.append(usage.get("c"))
    salary = (
        data.get("salary_mentioned")
        if isinstance(data.get("salary_mentioned"), dict)
        else {}
    )
    if salary.get("mentioned"):
        values.append(salary.get("c"))
    return normalize.aggregate_confidence(values)


def _candidate_confidence(extraction, normalized):
    if extraction:
        return normalize.extraction_confidence(extraction)
    return _confidence_from_normalized(normalized, raw_schedule=None)


def scalar_columns(extraction, normalized=None):
    """Build all 16 value/confidence scalars from an extraction (pure).

    When only ``normalized`` is given (no raw extraction), the default
    ``full_time`` schedule is not counted towards ``ai_confidence``, matching
    the Spark path where ``extraction_json`` is null.
    """
    if normalized is None:
        normalized = normalize.normalize_extraction(extraction)
    columns = _scalar_columns_from_normalized(normalized)
    columns["ai_confidence"] = _candidate_confidence(extraction, normalized)
    return {column: columns.get(column) for column in AI_SCALAR_COLUMNS[:16]}


def _confidence_rank(value):
    return normalize.CONFIDENCE_RANK.get(value, 0)


def select_offer_extraction(offer, offer_maps, descriptions, versions):
    """Select the extraction for one offer using the gold precedence rule.

    Returns ``None`` when no ``ok`` extraction is reachable.  Otherwise returns
    a dict with the source/job key, ``normalized``, raw ``extraction``,
    metadata and ``extracted_at``.
    """
    job_id = None if offer.get("job_id") is None else str(offer.get("job_id"))
    source = None if offer.get("source_scraper") is None else str(offer.get("source_scraper"))
    candidates = []
    for mapping in offer_maps or []:
        if str(mapping.get("job_id")) != job_id:
            continue
        description_hash = mapping.get("description_hash")
        map_version = None if mapping.get("version_id") is None else str(mapping.get("version_id"))
        for row in descriptions or []:
            if row.get("status") != "ok":
                continue
            if str(row.get("description_hash")) != str(description_hash):
                continue
            normalized = _load_json(row.get("normalized_json"))
            extraction = _load_json(row.get("extraction_json"))
            confidence = _candidate_confidence(extraction, normalized)
            extracted_at = _timestamp(row.get("extracted_at")) or datetime.min.replace(
                tzinfo=timezone.utc
            )
            row_version = None if row.get("version_id") is None else str(row.get("version_id"))
            source_match = 1 if str(mapping.get("source_scraper")) == source else 0
            candidates.append(
                {
                    "source_match": source_match,
                    # For the winning source, recency chooses the latest ok
                    # version; confidence only breaks the fallback across
                    # sources/hashes.
                    "fallback_confidence_rank": (
                        0 if source_match else _confidence_rank(confidence)
                    ),
                    "confidence_rank": _confidence_rank(confidence),
                    "extracted_at": extracted_at,
                    "version_match": 1 if row_version == map_version else 0,
                    "version_id": row_version or "",
                    "description_hash": str(description_hash),
                    "map_source": str(mapping.get("source_scraper")),
                    "normalized": normalized,
                    "extraction": extraction,
                    "version_id_value": row_version,
                }
            )
    if not candidates:
        return None
    best = max(
        candidates,
        key=lambda item: (
            item["source_match"],
            item["fallback_confidence_rank"],
            item["extracted_at"],
            item["version_match"],
            item["confidence_rank"],
            item["version_id"],
            item["description_hash"],
        ),
    )
    meta = storage_version_metadata(versions, best["version_id_value"])
    return {
        "source_scraper": source,
        "job_id": job_id,
        "description_hash": best["description_hash"],
        "version_id": best["version_id_value"],
        "normalized": best["normalized"],
        "extraction": best["extraction"],
        "extracted_at": _timestamp(best["extracted_at"])
        if best["extracted_at"] != datetime.min.replace(tzinfo=timezone.utc)
        else None,
        "prompt_version": meta["prompt_version"] if meta else None,
        "model": meta["model"] if meta else None,
    }


def method_source(value):
    return None if value is None else str(value)


def storage_version_metadata(versions, version_id):
    for row in versions or []:
        if str(row.get("version_id")) == str(version_id):
            return {
                "prompt_version": row.get("prompt_version"),
                "model": row.get("model"),
            }
    return None


def offer_ai_row(offer, offer_maps, descriptions, versions):
    """Return the 19 AI scalar columns for one offer (pure)."""
    selected = select_offer_extraction(offer, offer_maps, descriptions, versions)
    if selected is None:
        return {column: None for column in AI_SCALAR_COLUMNS}
    columns = scalar_columns(selected["extraction"], selected["normalized"])
    columns["ai_prompt_version"] = selected["prompt_version"]
    columns["ai_model"] = selected["model"]
    columns["ai_extracted_at"] = selected["extracted_at"]
    return {column: columns.get(column) for column in AI_SCALAR_COLUMNS}


def bridge_rows_for_selection(job_id, selected):
    """Return the four bridge row lists for one selected extraction."""
    if selected is None:
        return {name: [] for name in BRIDGE_COLUMNS}
    normalized = selected.get("normalized") or {}
    prompt_version = selected.get("prompt_version")
    model = selected.get("model")
    extracted_at = selected.get("extracted_at")
    skills = [
        {
            "JobID": str(job_id),
            "Skill": item.get("name"),
            "MustHave": item.get("must"),
            "Evidence": item.get("e"),
            "Confidence": item.get("c"),
            "PromptVersion": prompt_version,
            "Model": model,
            "ExtractedAt": extracted_at,
        }
        for item in normalized.get("skills", [])
        if isinstance(item, dict) and item.get("name")
    ]
    languages = [
        {
            "JobID": str(job_id),
            "Language": item.get("name"),
            "Level": item.get("level"),
            "Evidence": item.get("e"),
            "Confidence": item.get("c"),
        }
        for item in normalized.get("languages", [])
        if isinstance(item, dict) and item.get("name")
    ]
    certifications = [
        {
            "JobID": str(job_id),
            "Certification": item.get("name"),
            "Evidence": item.get("e"),
            "Confidence": item.get("c"),
        }
        for item in normalized.get("certifications", [])
        if isinstance(item, dict) and item.get("name")
    ]
    benefits = [
        {
            "JobID": str(job_id),
            "Benefit": item.get("name"),
            "Evidence": item.get("e"),
            "Confidence": item.get("c"),
        }
        for item in normalized.get("benefits", [])
        if isinstance(item, dict) and item.get("name")
    ]
    return {
        "fact_offer_skills_ai": skills,
        "fact_offer_languages": languages,
        "fact_offer_certifications": certifications,
        "fact_offer_benefits": benefits,
    }


def skills_all_view_sql(view_table, regex_table, ai_table):
    return SKILLS_ALL_VIEW_SQL.format(
        view=view_table, regex_table=regex_table, ai_table=ai_table
    )


# ---------------------------------------------------------------------------
# Spark helpers (lazy PySpark imports)
# ---------------------------------------------------------------------------


def _normalized_schema():
    from pyspark.sql import types as T

    return T.StructType(
        [
            T.StructField(
                "seniority",
                T.StructType(
                    [
                        T.StructField("v", T.StringType()),
                        T.StructField("c", T.StringType()),
                    ]
                ),
            ),
            T.StructField(
                "years",
                T.StructType(
                    [
                        T.StructField("min", T.IntegerType()),
                        T.StructField("max", T.IntegerType()),
                        T.StructField("c", T.StringType()),
                    ]
                ),
            ),
            T.StructField(
                "education",
                T.StructType(
                    [
                        T.StructField("level", T.StringType()),
                        T.StructField("field", T.StringType()),
                        T.StructField("c", T.StringType()),
                    ]
                ),
            ),
            T.StructField(
                "certifications",
                T.ArrayType(
                    T.StructType(
                        [
                            T.StructField("name", T.StringType()),
                            T.StructField("c", T.StringType()),
                            T.StructField("e", T.StringType()),
                        ]
                    )
                ),
            ),
            T.StructField(
                "languages",
                T.ArrayType(
                    T.StructType(
                        [
                            T.StructField("name", T.StringType()),
                            T.StructField("level", T.StringType()),
                            T.StructField("c", T.StringType()),
                            T.StructField("e", T.StringType()),
                        ]
                    )
                ),
            ),
            T.StructField(
                "skills",
                T.ArrayType(
                    T.StructType(
                        [
                            T.StructField("name", T.StringType()),
                            T.StructField("must", T.BooleanType()),
                            T.StructField("c", T.StringType()),
                            T.StructField("e", T.StringType()),
                        ]
                    )
                ),
            ),
            T.StructField(
                "benefits",
                T.ArrayType(
                    T.StructType(
                        [
                            T.StructField("name", T.StringType()),
                            T.StructField("c", T.StringType()),
                            T.StructField("e", T.StringType()),
                        ]
                    )
                ),
            ),
            T.StructField(
                "contract",
                T.StructType(
                    [
                        T.StructField("type", T.StringType()),
                        T.StructField("schedule", T.StringType()),
                        T.StructField("c", T.StringType()),
                    ]
                ),
            ),
            T.StructField(
                "ai_usage",
                T.StructType(
                    [
                        T.StructField("uses", T.BooleanType()),
                        T.StructField("type", T.StringType()),
                        T.StructField("c", T.StringType()),
                    ]
                ),
            ),
            T.StructField(
                "salary_mentioned",
                T.StructType(
                    [
                        T.StructField("mentioned", T.BooleanType()),
                        T.StructField("raw", T.StringType()),
                        T.StructField("min", T.DoubleType()),
                        T.StructField("max", T.DoubleType()),
                        T.StructField("currency", T.StringType()),
                        T.StructField("period", T.StringType()),
                        T.StructField("c", T.StringType()),
                    ]
                ),
            ),
        ]
    )


def _confidence_expression(F, norm, raw_schedule):
    def array_conf(field):
        array = norm.getField(field)
        values = F.transform(array, lambda item: item.getField("c"))
        return F.coalesce(F.filter(values, lambda value: value.isNotNull()), F.array())

    scalar_conf = F.array(
        F.when(
            norm.getField("seniority").getField("v").isNotNull()
            & (norm.getField("seniority").getField("v") != "Unknown"),
            norm.getField("seniority").getField("c"),
        ),
        F.when(
            norm.getField("years").getField("min").isNotNull()
            | norm.getField("years").getField("max").isNotNull(),
            norm.getField("years").getField("c"),
        ),
        F.when(
            (
                norm.getField("education").getField("level").isNotNull()
                & (norm.getField("education").getField("level") != "unknown")
            )
            | norm.getField("education").getField("field").isNotNull(),
            norm.getField("education").getField("c"),
        ),
        F.when(
            (
                norm.getField("contract").getField("type").isNotNull()
                & (norm.getField("contract").getField("type") != "unknown")
            )
            | (raw_schedule.isNotNull() & (raw_schedule != "unknown")),
            norm.getField("contract").getField("c"),
        ),
        F.when(
            norm.getField("ai_usage").getField("uses").isNotNull()
            | (
                norm.getField("ai_usage").getField("type").isNotNull()
                & (norm.getField("ai_usage").getField("type") != "unknown")
            ),
            norm.getField("ai_usage").getField("c"),
        ),
        F.when(
            norm.getField("salary_mentioned").getField("mentioned") == F.lit(True),
            norm.getField("salary_mentioned").getField("c"),
        ),
    )
    all_conf = F.concat(
        scalar_conf,
        array_conf("certifications"),
        array_conf("languages"),
        array_conf("skills"),
        array_conf("benefits"),
    )
    return (
        F.when(F.array_contains(all_conf, "low"), F.lit("low"))
        .when(F.array_contains(all_conf, "medium"), F.lit("medium"))
        .when(F.array_contains(all_conf, "high"), F.lit("high"))
    )


def _selection_frame(offers, offer_maps, descriptions, versions):
    from pyspark.sql import Window
    from pyspark.sql import functions as F

    offer_keys = offers.select(
        F.col("source_scraper").cast("string").alias("_offer_source"),
        F.col("job_id").cast("string").alias("_offer_job_id"),
    ).distinct()
    maps = offer_maps.select(
        F.col("source_scraper").cast("string").alias("_map_source"),
        F.col("job_id").cast("string").alias("_map_job_id"),
        F.col("description_hash").cast("string").alias("_map_hash"),
        F.col("version_id").cast("string").alias("_map_version"),
    )
    ok_descriptions = descriptions.filter(F.col("status") == "ok").select(
        F.col("description_hash").cast("string").alias("_desc_hash"),
        F.col("version_id").cast("string").alias("_desc_version"),
        F.col("normalized_json").cast("string").alias("_desc_normalized"),
        F.col("extraction_json").cast("string").alias("_desc_extraction"),
        F.col("extracted_at").alias("_desc_extracted_at"),
    )
    joined = (
        offer_keys.join(
            maps,
            maps["_map_job_id"] == offer_keys["_offer_job_id"],
            "left",
        )
        .join(
            ok_descriptions,
            ok_descriptions["_desc_hash"] == maps["_map_hash"],
            "left",
        )
    )
    norm = F.from_json(F.col("_desc_normalized"), _normalized_schema())
    raw_schedule = F.when(
        F.col("_desc_extraction").isNotNull(),
        F.lower(F.trim(F.get_json_object(F.col("_desc_extraction"), "$.contract.schedule"))),
    )
    confidence = _confidence_expression(F, norm, raw_schedule)
    joined = (
        joined.withColumn("_norm", norm)
        .withColumn("_confidence", confidence)
        .withColumn(
            "_has_ok",
            F.when(F.col("_desc_hash").isNotNull(), F.lit(1)).otherwise(F.lit(0)),
        )
        .withColumn(
            "_source_match",
            F.when(F.col("_map_source") == F.col("_offer_source"), F.lit(1)).otherwise(
                F.lit(0)
            ),
        )
        .withColumn(
            "_confidence_rank",
            F.when(F.col("_confidence") == "high", F.lit(3))
            .when(F.col("_confidence") == "medium", F.lit(2))
            .when(F.col("_confidence") == "low", F.lit(1))
            .otherwise(F.lit(0)),
        )
        .withColumn(
            "_fallback_confidence_rank",
            F.when(F.col("_source_match") == 1, F.lit(0)).otherwise(
                F.col("_confidence_rank")
            ),
        )
        .withColumn(
            "_version_match",
            F.when(F.col("_desc_version") == F.col("_map_version"), F.lit(1)).otherwise(
                F.lit(0)
            ),
        )
    )
    order = Window.partitionBy("_offer_source", "_offer_job_id").orderBy(
        F.col("_has_ok").desc(),
        F.col("_source_match").desc(),
        F.col("_fallback_confidence_rank").desc(),
        F.col("_desc_extracted_at").desc_nulls_last(),
        F.col("_version_match").desc(),
        F.col("_confidence_rank").desc(),
        F.col("_desc_version").desc_nulls_last(),
        F.col("_map_hash").asc_nulls_last(),
        F.col("_map_source").asc_nulls_last(),
    )
    best = (
        joined.withColumn("_rn", F.row_number().over(order))
        .filter(F.col("_rn") == 1)
        .drop("_rn")
    )
    version_meta = versions.select(
        F.col("version_id").cast("string").alias("_meta_version"),
        F.col("prompt_version").cast("string").alias("_prompt_version"),
        F.col("model").cast("string").alias("_model"),
    )
    return best.join(
        version_meta, version_meta["_meta_version"] == best["_desc_version"], "left"
    )


def _select_scalars(F, best):
    norm = F.col("_norm")
    seniority = norm.getField("seniority")
    years = norm.getField("years")
    education = norm.getField("education")
    contract = norm.getField("contract")
    usage = norm.getField("ai_usage")
    salary = norm.getField("salary_mentioned")
    return best.select(
        F.col("_offer_source").cast("string").alias("source_scraper"),
        F.col("_offer_job_id").cast("string").alias("job_id"),
        F.when(
            seniority.getField("v").isNotNull() & (seniority.getField("v") != "Unknown"),
            seniority.getField("v"),
        ).alias("ai_seniority"),
        years.getField("min").alias("ai_years_min"),
        years.getField("max").alias("ai_years_max"),
        F.when(
            education.getField("level").isNotNull()
            & (education.getField("level") != "unknown"),
            education.getField("level"),
        ).alias("ai_education_level"),
        F.when(
            education.getField("field").isNotNull()
            & (education.getField("field") != ""),
            education.getField("field"),
        ).alias("ai_education_field"),
        F.when(
            contract.getField("type").isNotNull()
            & (contract.getField("type") != "unknown"),
            contract.getField("type"),
        ).alias("ai_contract_type"),
        contract.getField("schedule").alias("ai_contract_schedule"),
        F.when(
            usage.getField("type").isNotNull() & (usage.getField("type") != "unknown"),
            usage.getField("type"),
        ).alias("ai_usage_type"),
        usage.getField("uses").alias("ai_uses_ai"),
        salary.getField("mentioned").alias("ai_salary_mentioned"),
        F.when(
            salary.getField("raw").isNotNull() & (salary.getField("raw") != ""),
            salary.getField("raw"),
        ).alias("ai_salary_raw"),
        salary.getField("min").cast("double").alias("ai_salary_min"),
        salary.getField("max").cast("double").alias("ai_salary_max"),
        F.when(
            salary.getField("currency").isNotNull()
            & (salary.getField("currency") != ""),
            salary.getField("currency"),
        ).alias("ai_salary_currency"),
        F.when(
            salary.getField("period").isNotNull()
            & (salary.getField("period") != "unknown"),
            salary.getField("period"),
        ).alias("ai_salary_period"),
        F.col("_confidence").alias("ai_confidence"),
        F.col("_prompt_version").alias("ai_prompt_version"),
        F.col("_model").alias("ai_model"),
        F.col("_desc_extracted_at").alias("ai_extracted_at"),
    )


def _bridge_frames(best):
    from pyspark.sql import functions as F

    norm = F.col("_norm")
    base = best.select(
        F.col("_offer_job_id").cast("string").alias("JobID"),
        norm,
        F.col("_prompt_version").alias("PromptVersion"),
        F.col("_model").alias("Model"),
        F.col("_desc_extracted_at").alias("ExtractedAt"),
    )
    skills = (
        base.select(
            F.col("JobID"),
            F.explode(F.col("_norm").getField("skills")).alias("_item"),
            F.col("PromptVersion"),
            F.col("Model"),
            F.col("ExtractedAt"),
        )
        .select(
            F.col("JobID"),
            F.col("_item").getField("name").alias("Skill"),
            F.col("_item").getField("must").alias("MustHave"),
            F.col("_item").getField("e").alias("Evidence"),
            F.col("_item").getField("c").alias("Confidence"),
            F.col("PromptVersion"),
            F.col("Model"),
            F.col("ExtractedAt"),
        )
        .where(F.col("Skill").isNotNull())
        .dropDuplicates(["JobID", "Skill"])
    )
    languages = (
        base.select(
            F.col("JobID"),
            F.explode(F.col("_norm").getField("languages")).alias("_item"),
        )
        .select(
            F.col("JobID"),
            F.col("_item").getField("name").alias("Language"),
            F.col("_item").getField("level").alias("Level"),
            F.col("_item").getField("e").alias("Evidence"),
            F.col("_item").getField("c").alias("Confidence"),
        )
        .where(F.col("Language").isNotNull())
        .dropDuplicates(["JobID", "Language"])
    )
    certifications = (
        base.select(
            F.col("JobID"),
            F.explode(F.col("_norm").getField("certifications")).alias("_item"),
        )
        .select(
            F.col("JobID"),
            F.col("_item").getField("name").alias("Certification"),
            F.col("_item").getField("e").alias("Evidence"),
            F.col("_item").getField("c").alias("Confidence"),
        )
        .where(F.col("Certification").isNotNull())
        .dropDuplicates(["JobID", "Certification"])
    )
    benefits = (
        base.select(
            F.col("JobID"),
            F.explode(F.col("_norm").getField("benefits")).alias("_item"),
        )
        .select(
            F.col("JobID"),
            F.col("_item").getField("name").alias("Benefit"),
            F.col("_item").getField("e").alias("Evidence"),
            F.col("_item").getField("c").alias("Confidence"),
        )
        .where(F.col("Benefit").isNotNull())
        .dropDuplicates(["JobID", "Benefit"])
    )
    return {
        "fact_offer_skills_ai": skills,
        "fact_offer_languages": languages,
        "fact_offer_certifications": certifications,
        "fact_offer_benefits": benefits,
    }


def empty_bridge_tables(spark):
    """Typed empty bridge DataFrames (gold keeps its contract without AI)."""
    from pyspark.sql import types as T

    specs = {
        "fact_offer_skills_ai": [
            ("JobID", T.StringType()),
            ("Skill", T.StringType()),
            ("MustHave", T.BooleanType()),
            ("Evidence", T.StringType()),
            ("Confidence", T.StringType()),
            ("PromptVersion", T.StringType()),
            ("Model", T.StringType()),
            ("ExtractedAt", T.TimestampType()),
        ],
        "fact_offer_languages": [
            ("JobID", T.StringType()),
            ("Language", T.StringType()),
            ("Level", T.StringType()),
            ("Evidence", T.StringType()),
            ("Confidence", T.StringType()),
        ],
        "fact_offer_certifications": [
            ("JobID", T.StringType()),
            ("Certification", T.StringType()),
            ("Evidence", T.StringType()),
            ("Confidence", T.StringType()),
        ],
        "fact_offer_benefits": [
            ("JobID", T.StringType()),
            ("Benefit", T.StringType()),
            ("Evidence", T.StringType()),
            ("Confidence", T.StringType()),
        ],
    }
    return {
        name: spark.createDataFrame(
            [], T.StructType([T.StructField(n, t, True) for n, t in fields])
        )
        for name, fields in specs.items()
    }


def build_ai_outputs(spark, offers, offer_maps, descriptions, versions):
    """Build the scalar keyed frame and the four bridge frames in one pass."""
    best = _selection_frame(offers, offer_maps, descriptions, versions)
    scalars = _select_scalars(spark_functions(), best)
    return {"scalars": scalars, "tables": _bridge_frames(best)}


def spark_functions():
    from pyspark.sql import functions as F

    return F


def attach_scalars(offers, scalars):
    """Left-join the 19 AI scalar columns onto offers without duplicating rows."""
    for column in AI_SCALAR_COLUMNS:
        if column in offers.columns:
            offers = offers.drop(column)
    return offers.join(scalars, on=["source_scraper", "job_id"], how="left")


def load_ai_inputs(spark, catalog=None, silver_schema="silver", ops_schema="ops"):
    """Read the three silver/ops tables, or ``None`` when they do not exist."""
    from ai_extraction.storage import table_name

    names = {
        "offer_maps": table_name(catalog, silver_schema, "ai_offer_extraction"),
        "descriptions": table_name(catalog, silver_schema, "ai_description_extraction"),
        "versions": table_name(catalog, ops_schema, "ai_extraction_versions"),
    }
    if not all(spark.catalog.tableExists(name) for name in names.values()):
        return None
    return {key: spark.table(name) for key, name in names.items()}


def create_skills_all_view(spark, catalog=None, schema="gold"):
    """Create/replace the union view of regex and AI skills (with ``source``)."""
    from ai_extraction.storage import table_name

    regex_table = table_name(catalog, schema, "fact_offer_skills")
    ai_table = table_name(catalog, schema, "fact_offer_skills_ai")
    view = table_name(catalog, schema, "v_fact_offer_skills_all")
    spark.sql(skills_all_view_sql(view, regex_table, ai_table))
    return view
