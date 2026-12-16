"""T-06 tests: 19 AI scalars and bridges in gold without regressions.

Pure tests cover the 19-column contract, scalar mapping, abstentions,
confidence minimum, version/source precedence and offer-without-AI behavior.
The Spark integration test (when pyspark is installed) builds gold from
DataFrames and checks granularity, null preservation and bridge rows.
"""
import datetime as dt
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import Prepare_Gold as g  # noqa: E402
from ai_extraction import contract, gold, normalize, storage  # noqa: E402
from _ai_fixtures import DESCRIPTION, abstained_extraction, valid_extraction  # noqa: E402

try:
    from pyspark.sql import SparkSession
    from pyspark.sql import types as T
    _HAS_PYSPARK = True
except ImportError:  # pragma: no cover - Spark test skips without pyspark
    SparkSession = T = None
    _HAS_PYSPARK = False

requires_spark = pytest.mark.skipif(not _HAS_PYSPARK,
                                    reason="pyspark no instalado")

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 15, 10, 0, tzinfo=UTC)


def _description_row(hash_value, version_id, extraction, status="ok",
                     extracted_at=T0):
    normalized = normalize.normalize_extraction(extraction) if extraction else {}
    return {
        "description_hash": hash_value,
        "version_id": version_id,
        "status": status,
        "validation_status": "ok" if status == "ok" else "invalid",
        "extraction_json": json.dumps(extraction) if extraction is not None else None,
        "normalized_json": json.dumps(normalized) if extraction is not None else None,
        "error": None if status == "ok" else "failed",
        "attempts": 1,
        "input_tokens": 10,
        "output_tokens": 5,
        "cost_estimate_eur": 0.01,
        "latency_ms": 1.0,
        "cache_hit": False,
        "extracted_at": extracted_at,
    }


def _map_row(job_id, hash_value, version_id, source="Linkedin"):
    return {
        "source_scraper": source,
        "job_id": job_id,
        "description_hash": hash_value,
        "version_id": version_id,
        "first_seen_at": T0,
        "last_seen_at": T0,
    }


def _version_row(version_id="v6abc", prompt_version="v6",
                 model=contract.ENDPOINT):
    return {
        "version_id": version_id,
        "prompt_version": prompt_version,
        "schema_version": "v1",
        "model": model,
        "prompt_hash": "ph",
        "schema_hash": "sh",
        "created_at": T0,
    }


def _offer(job_id="1", source="Linkedin"):
    return {"job_id": job_id, "source_scraper": source,
            "description_clean": DESCRIPTION}


# ---------------------------------------------------------------------------
# Contract: 19 scalars, bridges and contract coverage
# ---------------------------------------------------------------------------


def test_ai_scalar_columns_are_the_19_contract_columns():
    expected = [
        "ai_seniority", "ai_years_min", "ai_years_max", "ai_education_level",
        "ai_education_field", "ai_contract_type", "ai_contract_schedule",
        "ai_usage_type", "ai_uses_ai", "ai_salary_mentioned", "ai_salary_raw",
        "ai_salary_min", "ai_salary_max", "ai_salary_currency",
        "ai_salary_period", "ai_confidence", "ai_prompt_version", "ai_model",
        "ai_extracted_at",
    ]
    assert list(gold.AI_SCALAR_COLUMNS) == expected
    assert len(gold.AI_SCALAR_COLUMNS) == 19
    assert len(set(gold.AI_SCALAR_COLUMNS)) == 19
    assert set(gold.AI_SCALAR_TYPES) == set(expected)
    for column in expected:
        assert column in gold.AI_SCALAR_DDL
    assert list(g.FACT_OFFERS_COLUMNS) == [
        *g.FACT_OFFERS_COLUMNS[:29], *expected
    ]
    assert len(g.FACT_OFFERS_COLUMNS) == 48


def test_bridge_contracts_and_ddl_cover_the_plan_columns():
    assert gold.BRIDGE_COLUMNS["fact_offer_skills_ai"] == (
        "JobID", "Skill", "MustHave", "Evidence", "Confidence",
        "PromptVersion", "Model", "ExtractedAt",
    )
    assert gold.BRIDGE_COLUMNS["fact_offer_languages"] == (
        "JobID", "Language", "Level", "Evidence", "Confidence",
    )
    assert gold.BRIDGE_COLUMNS["fact_offer_certifications"] == (
        "JobID", "Certification", "Evidence", "Confidence",
    )
    assert gold.BRIDGE_COLUMNS["fact_offer_benefits"] == (
        "JobID", "Benefit", "Evidence", "Confidence",
    )
    for name, columns in gold.BRIDGE_COLUMNS.items():
        ddl = gold.BRIDGE_DDL[name]
        assert "{table}" in ddl
        for column in columns:
            assert column in ddl
    sql = gold.skills_all_view_sql(
        "cat.gold.v_fact_offer_skills_all",
        "cat.gold.fact_offer_skills",
        "cat.gold.fact_offer_skills_ai",
    )
    assert "UNION ALL" in sql
    assert "'regex' AS source" in sql and "'llm' AS source" in sql
    assert "CAST(NULL AS BOOLEAN) AS MustHave" in sql
    assert set(gold.SKILLS_ALL_VIEW_COLUMNS) == {
        "JobID", "Skill", "MustHave", "Evidence", "Confidence", "source"
    }


def test_every_contract_field_has_a_scalar_column_or_bridge():
    assert set(gold.CONTRACT_COVERAGE) == set(contract.CONTRACT_FIELDS)
    destinations = set()
    for fields in gold.CONTRACT_COVERAGE.values():
        destinations.update(fields)
    assert destinations <= set(gold.AI_SCALAR_COLUMNS) | set(gold.BRIDGE_COLUMNS)


# ---------------------------------------------------------------------------
# Pure scalar mapping, abstention and confidence
# ---------------------------------------------------------------------------


def test_valid_extraction_maps_all_scalars_and_min_confidence():
    row = gold.offer_ai_row(
        _offer(),
        [_map_row("1", "h1", "v6abc")],
        [_description_row("h1", "v6abc", valid_extraction())],
        [_version_row()],
    )
    assert row == {
        "ai_seniority": "Senior",
        "ai_years_min": 3,
        "ai_years_max": 5,
        "ai_education_level": "bachelor",
        "ai_education_field": "Computer Science",
        "ai_contract_type": "permanent",
        "ai_contract_schedule": "full_time",
        "ai_usage_type": "build",
        "ai_uses_ai": True,
        "ai_salary_mentioned": True,
        "ai_salary_raw": "40k-55k EUR",
        "ai_salary_min": 40000.0,
        "ai_salary_max": 55000.0,
        "ai_salary_currency": "EUR",
        "ai_salary_period": "YEAR",
        # valid_extraction has medium certification/skill entries.
        "ai_confidence": "medium",
        "ai_prompt_version": "v6",
        "ai_model": contract.ENDPOINT,
        "ai_extracted_at": T0,
    }


def test_abstained_extraction_keeps_default_schedule_and_null_values():
    row = gold.offer_ai_row(
        _offer(),
        [_map_row("1", "h1", "v6abc")],
        [_description_row("h1", "v6abc", abstained_extraction())],
        [_version_row()],
    )
    assert row["ai_seniority"] is None
    assert row["ai_years_min"] is None and row["ai_years_max"] is None
    assert row["ai_education_level"] is None
    assert row["ai_contract_type"] is None
    assert row["ai_contract_schedule"] == "full_time"
    assert row["ai_usage_type"] is None and row["ai_uses_ai"] is None
    assert row["ai_salary_mentioned"] is False
    assert row["ai_salary_period"] is None
    # The default full_time schedule and abstentions do not count.
    assert row["ai_confidence"] is None
    assert row["ai_prompt_version"] == "v6"
    assert row["ai_model"] == contract.ENDPOINT


def test_ai_confidence_is_the_minimum_across_accepted_values():
    extraction = valid_extraction()
    extraction["skills"][0]["c"] = "low"
    row = gold.offer_ai_row(
        _offer(),
        [_map_row("1", "h1", "v6abc")],
        [_description_row("h1", "v6abc", extraction)],
        [_version_row()],
    )
    assert row["ai_confidence"] == "low"


def test_rerun_same_version_reuses_extraction_without_duplicating_gold():
    descriptions = [_description_row("h1", "v6abc", valid_extraction())]
    maps = [_map_row("1", "h1", "v6abc")]
    first = gold.offer_ai_row(_offer(), maps, descriptions, [_version_row()])
    # An idempotent rerun merges the same description/map again: one row each.
    merged_descriptions = storage.apply_description_merge([], descriptions)
    merged_descriptions = storage.apply_description_merge(
        merged_descriptions, descriptions
    )
    merged_maps = storage.apply_offer_merge([], maps)
    merged_maps = storage.apply_offer_merge(merged_maps, maps)
    assert len(merged_descriptions) == 1
    assert len(merged_maps) == 1
    second = gold.offer_ai_row(
        _offer(), merged_maps, merged_descriptions, [_version_row()]
    )
    assert second == first
    # Gold keeps one row per offer key: attaching scalars does not multiply it.
    gold_rows = [{"job_id": "1", "source_scraper": "Linkedin", **second}]
    assert len({(row["source_scraper"], row["job_id"]) for row in gold_rows}) == 1


def test_offer_without_ai_is_all_null_and_never_removed():
    row = gold.offer_ai_row(_offer(), [], [], [])
    assert row == {column: None for column in gold.AI_SCALAR_COLUMNS}


def test_two_versions_prefers_latest_ok_and_ignores_errors():
    old = valid_extraction()
    new = valid_extraction()
    new["seniority"] = {
        "v": "Executive", "c": "high", "e": "Senior Data Engineer", "r": None
    }
    later = T0 + dt.timedelta(hours=1)
    descriptions = [
        _description_row("h1", "v-old", old, extracted_at=T0),
        _description_row("h1", "v-new", new, extracted_at=later),
        _description_row("h1", "v-error", None, status="error",
                         extracted_at=later + dt.timedelta(hours=1)),
    ]
    versions = [
        _version_row("v-old", "v5", "old-model"),
        _version_row("v-new", "v6", contract.ENDPOINT),
    ]
    row = gold.offer_ai_row(
        _offer(),
        [_map_row("1", "h1", "v-old")],
        descriptions,
        versions,
    )
    assert row["ai_seniority"] == "Executive"
    assert row["ai_prompt_version"] == "v6"
    assert row["ai_model"] == contract.ENDPOINT
    assert row["ai_extracted_at"] == later


def test_latest_ok_version_wins_even_with_lower_confidence():
    old = valid_extraction()
    old["seniority"] = {
        "v": "Senior", "c": "high", "e": "Senior Data Engineer", "r": None
    }
    new = valid_extraction()
    new["seniority"] = {
        "v": "Executive", "c": "high", "e": "Senior Data Engineer", "r": None
    }
    new["skills"][0]["c"] = "low"
    later = T0 + dt.timedelta(hours=1)
    descriptions = [
        _description_row("h1", "v-old", old, extracted_at=T0),
        _description_row("h1", "v-new", new, extracted_at=later),
    ]
    versions = [
        _version_row("v-old", "v5", "old-model"),
        _version_row("v-new", "v6", contract.ENDPOINT),
    ]
    row = gold.offer_ai_row(
        _offer(),
        [_map_row("1", "h1", "v-new")],
        descriptions,
        versions,
    )
    assert row["ai_prompt_version"] == "v6"
    assert row["ai_seniority"] == "Executive"
    assert row["ai_confidence"] == "low"
    assert row["ai_extracted_at"] == later


def test_missing_extraction_json_does_not_count_default_schedule_confidence():
    normalized = normalize.normalize_extraction(abstained_extraction())
    row = gold.offer_ai_row(
        _offer(),
        [_map_row("1", "h1", "v6abc")],
        [{
            **_description_row("h1", "v6abc", abstained_extraction()),
            "extraction_json": None,
            "normalized_json": json.dumps(normalized),
        }],
        [_version_row()],
    )
    assert row["ai_contract_schedule"] == "full_time"
    assert row["ai_confidence"] is None


def test_winning_source_is_preferred_and_other_source_is_fallback():
    winner = valid_extraction()
    winner["seniority"] = {
        "v": "Senior", "c": "high", "e": "Senior Data Engineer", "r": None
    }
    other = valid_extraction()
    other["seniority"] = {
        "v": "Junior", "c": "high", "e": "Senior Data Engineer", "r": None
    }
    descriptions = [
        _description_row("h-winner", "v1", winner, extracted_at=T0),
        _description_row("h-other", "v1", other,
                         extracted_at=T0 + dt.timedelta(hours=2)),
    ]
    versions = [_version_row("v1")]
    maps = [
        _map_row("1", "h-winner", "v1", source="Linkedin"),
        _map_row("1", "h-other", "v1", source="Multi_site"),
    ]
    row = gold.offer_ai_row(
        _offer("1", source="Linkedin"), maps, descriptions, versions
    )
    assert row["ai_seniority"] == "Senior"

    # If the winning source has no ok extraction, any ok from another source
    # is used (preferring confidence, then recency).
    maps[0]["description_hash"] = "h-missing"
    fallback = gold.offer_ai_row(
        _offer("1", source="Linkedin"), maps, descriptions, versions
    )
    assert fallback["ai_seniority"] == "Junior"

    # No ok extraction at all -> NULLs, never an exception.
    missing = gold.offer_ai_row(
        _offer("1", source="Linkedin"),
        maps,
        [_description_row("h-winner", "v1", winner, status="error")],
        versions,
    )
    assert missing["ai_seniority"] is None
    assert missing["ai_prompt_version"] is None


def test_missing_version_row_does_not_break_the_offer():
    row = gold.offer_ai_row(
        _offer(),
        [_map_row("1", "h1", "v-missing")],
        [_description_row("h1", "v-missing", valid_extraction())],
        [],
    )
    assert row["ai_seniority"] == "Senior"
    assert row["ai_prompt_version"] is None
    assert row["ai_model"] is None
    assert row["ai_extracted_at"] == T0


def test_bridge_rows_cover_skills_languages_certifications_benefits():
    selected = gold.select_offer_extraction(
        _offer(),
        [_map_row("1", "h1", "v6abc")],
        [_description_row("h1", "v6abc", valid_extraction())],
        [_version_row()],
    )
    bridges = gold.bridge_rows_for_selection("1", selected)
    assert {row["Skill"] for row in bridges["fact_offer_skills_ai"]} == {
        "Python", "SQL", "Spark"
    }
    python = next(
        row for row in bridges["fact_offer_skills_ai"] if row["Skill"] == "Python"
    )
    assert python["MustHave"] is True
    assert python["PromptVersion"] == "v6"
    assert python["Model"] == contract.ENDPOINT
    assert python["ExtractedAt"] == T0
    assert bridges["fact_offer_languages"] == [{
        "JobID": "1", "Language": "English", "Level": "C1",
        "Evidence": "English C1", "Confidence": "high",
    }]
    assert bridges["fact_offer_certifications"][0]["Certification"] == (
        "AWS Certified Data Engineer"
    )
    assert {row["Benefit"] for row in bridges["fact_offer_benefits"]} == {
        "health_insurance", "pension"
    }
    empty = gold.bridge_rows_for_selection("1", None)
    assert all(rows == [] for rows in empty.values())


def test_bridge_rows_dedupe_repeated_skill_and_normalize_values():
    extraction = valid_extraction()
    extraction["skills"].append(
        {"name": "python", "must": True, "c": "high", "e": "Python is required"}
    )
    selected = gold.select_offer_extraction(
        _offer(),
        [_map_row("1", "h1", "v1")],
        [_description_row("h1", "v1", extraction)],
        [_version_row("v1")],
    )
    bridges = gold.bridge_rows_for_selection("1", selected)
    names = [row["Skill"] for row in bridges["fact_offer_skills_ai"]]
    assert names.count("Python") == 1


# ---------------------------------------------------------------------------
# Spark integration (skipped only when pyspark is unavailable)
# ---------------------------------------------------------------------------


if _HAS_PYSPARK:
    OFFER_SCHEMA = T.StructType([
        T.StructField("job_id", T.StringType(), True),
        T.StructField("title", T.StringType(), True),
        T.StructField("company_name", T.StringType(), True),
        T.StructField("location_city", T.StringType(), True),
        T.StructField("location_region", T.StringType(), True),
        T.StructField("location_country", T.StringType(), True),
        T.StructField("posted_date", T.DateType(), True),
        T.StructField("work_mode", T.StringType(), True),
        T.StructField("salary_currency", T.StringType(), True),
        T.StructField("salary_min_annual", T.DoubleType(), True),
        T.StructField("salary_max_annual", T.DoubleType(), True),
        T.StructField("description_clean", T.StringType(), True),
        T.StructField("skills", T.StringType(), True),
        T.StructField("source_scraper", T.StringType(), True),
    ])
    DESCRIPTION_SCHEMA = T.StructType([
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
    ])
    MAP_SCHEMA = T.StructType([
        T.StructField("source_scraper", T.StringType(), False),
        T.StructField("job_id", T.StringType(), False),
        T.StructField("description_hash", T.StringType(), False),
        T.StructField("version_id", T.StringType(), False),
        T.StructField("first_seen_at", T.TimestampType(), False),
        T.StructField("last_seen_at", T.TimestampType(), False),
    ])
    VERSION_SCHEMA = T.StructType([
        T.StructField("version_id", T.StringType(), False),
        T.StructField("prompt_version", T.StringType(), False),
        T.StructField("schema_version", T.StringType(), False),
        T.StructField("model", T.StringType(), False),
        T.StructField("prompt_hash", T.StringType(), False),
        T.StructField("schema_hash", T.StringType(), False),
        T.StructField("created_at", T.TimestampType(), False),
    ])


def _spark_frames(spark):
    offers = spark.createDataFrame(
        [
            ("1", "Senior Data Engineer", "Acme", "Madrid", "Madrid", "Spain",
             dt.date(2026, 12, 1), "remote", "EUR", 40000.0, 55000.0,
             DESCRIPTION, "Python|SQL", "Linkedin"),
            ("2", "Analyst", "Beta", "Barcelona", "Catalonia", "Spain",
             dt.date(2026, 12, 2), "hybrid", "EUR", 30000.0, 36000.0,
             "Offer without AI extraction.", "SQL", "Indeed"),
        ],
        schema=OFFER_SCHEMA,
    )
    descriptions = spark.createDataFrame(
        [
            ("h1", "v6abc", "ok", "ok", json.dumps(valid_extraction()),
             json.dumps(normalize.normalize_extraction(valid_extraction())),
             None, 1, 10, 5, 0.01, 1.0, False, T0),
        ],
        schema=DESCRIPTION_SCHEMA,
    )
    maps = spark.createDataFrame(
        [("Linkedin", "1", "h1", "v6abc", T0, T0)], schema=MAP_SCHEMA
    )
    versions = spark.createDataFrame(
        [("v6abc", "v6", "v1", contract.ENDPOINT, "ph", "sh", T0)],
        schema=VERSION_SCHEMA,
    )
    return offers, {
        "offer_maps": maps,
        "descriptions": descriptions,
        "versions": versions,
    }


@pytest.fixture(scope="module")
def spark():
    if not _HAS_PYSPARK:  # pragma: no cover
        pytest.skip("pyspark no instalado")
    import os
    import tempfile
    import time

    active = SparkSession.getActiveSession()
    if active is not None:
        yield active
        return
    os.environ["PYSPARK_PYTHON"] = sys.executable
    os.environ["PYSPARK_DRIVER_PYTHON"] = sys.executable
    warehouse = tempfile.mkdtemp(prefix="spark-warehouse-ai-gold-")
    ipv4 = "-Djava.net.preferIPv4Stack=true"
    session = (
        SparkSession.builder
        .master("local[1]")
        .appName("ai-gold-integration-tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.sql.warehouse.dir", warehouse)
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.driver.extraJavaOptions", ipv4)
        .config("spark.executor.extraJavaOptions", ipv4)
        .config("spark.python.worker.timeout", "180")
        .config("spark.network.timeout", "300")
        .config("spark.executorEnv.PYSPARK_PYTHON", sys.executable)
        .getOrCreate()
    )
    for _ in range(3):
        try:
            session.sparkContext.parallelize(range(8), 1).map(lambda x: x).count()
            break
        except Exception:  # noqa: BLE001
            time.sleep(5)
    yield session
    session.stop()


@requires_spark
def test_spark_build_gold_keeps_granularity_null_offers_and_bridges(spark):
    offers, ai_tables = _spark_frames(spark)
    tables = g.build_gold(spark, offers, ai_tables=ai_tables)

    fact = tables["fact_offers"]
    assert set(gold.AI_SCALAR_COLUMNS) <= set(fact.columns)
    assert fact.count() == 2
    rows = {row["job_id"]: row for row in fact.collect()}
    assert set(rows) == {"1", "2"}
    assert rows["1"]["ai_seniority"] == "Senior"
    assert rows["1"]["ai_contract_schedule"] == "full_time"
    assert rows["1"]["ai_confidence"] == "medium"
    assert rows["1"]["ai_prompt_version"] == "v6"
    assert rows["1"]["ai_model"] == contract.ENDPOINT
    assert rows["2"]["ai_seniority"] is None
    assert rows["2"]["ai_prompt_version"] is None
    assert rows["2"]["ai_extracted_at"] is None

    assert {
        (row["JobID"], row["Skill"], row["MustHave"])
        for row in tables["fact_offer_skills_ai"].collect()
    } == {("1", "Python", True), ("1", "SQL", False), ("1", "Spark", False)}
    assert tables["fact_offer_languages"].count() == 1
    assert tables["fact_offer_certifications"].count() == 1
    assert tables["fact_offer_benefits"].count() == 2

    # Regex skills stay untouched and one row per offer+skill.
    regex = tables["fact_offer_skills"]
    assert {(row["JobID"], row["Skill"]) for row in regex.collect()} == {
        ("1", "Python"), ("1", "SQL"), ("2", "SQL")
    }


@requires_spark
def test_spark_gold_without_ai_tables_keeps_offers_and_empty_bridges(spark):
    offers, _ = _spark_frames(spark)
    tables = g.build_gold(spark, offers, ai_tables=None)
    assert tables["fact_offers"].count() == 2
    row = tables["fact_offers"].filter("job_id = '1'").collect()[0]
    for column in gold.AI_SCALAR_COLUMNS:
        assert row[column] is None
    for name in gold.BRIDGE_COLUMNS:
        assert tables[name].count() == 0
        assert tuple(tables[name].columns) == tuple(gold.BRIDGE_COLUMNS[name])


@requires_spark
def test_spark_skills_all_view_unions_regex_and_llm(spark):
    # Test the union semantics with temporary views and the same projection
    # used by ``create_skills_all_view``.
    offers, ai_tables = _spark_frames(spark)
    tables = g.build_gold(spark, offers, ai_tables=ai_tables)
    tables["fact_offer_skills"].createOrReplaceTempView("_regex_skills")
    tables["fact_offer_skills_ai"].createOrReplaceTempView("_ai_skills")
    sql = gold.skills_all_view_sql("_skills_all", "_regex_skills", "_ai_skills")
    # Temporary views need a temporary view to stay local to this session.
    spark.sql(sql.replace("CREATE OR REPLACE VIEW",
                          "CREATE OR REPLACE TEMP VIEW"))
    rows = spark.table("_skills_all").collect()
    regex_rows = [row for row in rows if row["source"] == "regex"]
    llm_rows = [row for row in rows if row["source"] == "llm"]
    assert len(regex_rows) == 3
    assert all(row["MustHave"] is None for row in regex_rows)
    assert len(llm_rows) == 3
    assert {(row["JobID"], row["Skill"]) for row in llm_rows} == {
        ("1", "Python"), ("1", "SQL"), ("1", "Spark")
    }
