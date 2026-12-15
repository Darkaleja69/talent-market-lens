"""T-05 tests: content cache, offer map, run metrics and reconciliation.

Pure tests simulate the MERGE semantics of ``storage.py``; the optional Spark
integration test is skipped when a local Delta session cannot start.
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import contract, runner, storage  # noqa: E402
from _ai_fixtures import DESCRIPTION, valid_extraction  # noqa: E402
from test_ai_runner import FakeModel, _offer, _run  # noqa: E402


def _desc_row(hash_value, version_id, status="ok", **extra):
    row = {
        "description_hash": hash_value,
        "version_id": version_id,
        "status": status,
        "validation_status": "ok" if status == "ok" else "invalid",
        "extraction_json": '{"x": 1}' if status == "ok" else None,
        "normalized_json": '{"x": 1}' if status == "ok" else None,
        "error": None if status == "ok" else "failed",
        "attempts": 1,
        "input_tokens": 100,
        "output_tokens": 50,
        "cost_estimate_eur": 0.01,
        "latency_ms": 10.0,
        "cache_hit": False,
        "extracted_at": datetime(2026, 12, 15, tzinfo=timezone.utc),
    }
    row.update(extra)
    return row


def _offer_row(job_id, description_hash, version_id, seen=None, source="linkedin"):
    timestamp = seen or datetime(2026, 12, 15, tzinfo=timezone.utc)
    return {
        "source_scraper": source,
        "job_id": job_id,
        "description_hash": description_hash,
        "version_id": version_id,
        "first_seen_at": timestamp,
        "last_seen_at": timestamp,
    }


def _result_for(offers, model=None, **kwargs):
    model = model or FakeModel(default=valid_extraction())
    kwargs.setdefault("max_workers", 1)
    kwargs.setdefault("sleep_fn", lambda _: None)
    return _run(offers, model, **kwargs)


def test_ddl_and_column_contracts_cover_all_tables():
    assert storage.DESCRIPTION_COLUMNS[0:2] == ("description_hash", "version_id")
    assert "version_id" in storage.DESCRIPTION_COLUMNS
    assert "extraction_json" in storage.DESCRIPTION_COLUMNS
    assert "normalized_json" in storage.DESCRIPTION_COLUMNS
    assert storage.OFFER_COLUMNS[0:2] == ("source_scraper", "job_id")
    assert "description_hash" in storage.OFFER_COLUMNS
    assert "version_id" in storage.OFFER_COLUMNS
    assert "first_seen_at" in storage.OFFER_COLUMNS
    assert "last_seen_at" in storage.OFFER_COLUMNS
    assert "version_id" in storage.RUN_COLUMNS
    for column in (
        "descriptions_pending",
        "descriptions_ok",
        "descriptions_error",
        "descriptions_skipped",
        "descriptions_queued",
        "offers_mapped",
        "offers_queued",
        "input_tokens",
        "output_tokens",
        "cost_estimate_eur",
        "latency_p50_ms",
        "latency_p95_ms",
        "cache_hits",
        "status",
        "sample_review_count",
    ):
        assert column in storage.RUN_COLUMNS
    for column in storage.DESCRIPTION_COLUMNS:
        assert column in storage.DESCRIPTION_DDL
    for column in storage.OFFER_COLUMNS:
        assert column in storage.OFFER_DDL
    for column in storage.RUN_COLUMNS:
        assert column in storage.RUNS_DDL
    assert storage.table_name("job_offers", "ops", "ai_extraction_versions") == (
        "job_offers.ops.ai_extraction_versions"
    )


def test_double_merge_of_description_does_not_duplicate_rows():
    version_id = "abc123"
    row = _desc_row("hash1", version_id)
    rows = storage.apply_description_merge([], [row, dict(row)])
    assert len(rows) == 1
    rows = storage.apply_description_merge(rows, [dict(row)])
    assert len(rows) == 1
    sql = storage.description_merge_sql("job_offers.silver.ai_description_extraction")
    assert "ON  t.description_hash = s.description_hash" in sql
    assert "AND t.version_id = s.version_id" in sql
    assert "WHEN MATCHED AND t.status <> 'ok'" in sql
    assert "WHEN NOT MATCHED THEN INSERT" in sql


def test_same_contract_tuple_twice_creates_one_version_row():
    version = runner.build_contract_version()
    versions = storage.apply_version_merge([], [version, version])
    versions = storage.apply_version_merge(versions, [version])
    assert len(versions) == 1
    assert versions[0]["version_id"] == version["version_id"]


def test_changed_prompt_hash_adds_version_and_keeps_old_extraction():
    old = runner.build_contract_version()
    new = runner.build_contract_version(
        prompt_bytes=contract.PROMPT_PATH.read_bytes() + b"\n# changed"
    )
    assert old["version_id"] != new["version_id"]
    versions = storage.apply_version_merge([], [old, new])
    assert len(versions) == 2
    old_row = _desc_row("h1", old["version_id"], extraction_json='{"old": true}')
    new_row = _desc_row("h1", new["version_id"], extraction_json='{"new": true}')
    descriptions = storage.apply_description_merge([], [old_row])
    descriptions = storage.apply_description_merge(descriptions, [new_row])
    assert len(descriptions) == 2
    by_version = {row["version_id"]: row for row in descriptions}
    assert by_version[old["version_id"]]["extraction_json"] == '{"old": true}'
    assert by_version[new["version_id"]]["extraction_json"] == '{"new": true}'


def test_changed_description_creates_new_row_for_same_version():
    version_id = "v1"
    rows = storage.apply_description_merge(
        [], [_desc_row("hash-old", version_id), _desc_row("hash-new", version_id)]
    )
    assert len(rows) == 2
    assert {row["description_hash"] for row in rows} == {"hash-old", "hash-new"}


def test_error_is_retried_and_ok_does_not_get_overwritten():
    version_id = "v1"
    error_row = _desc_row("h1", version_id, status="error", error="HTTP 503")
    rows = storage.apply_description_merge([], [error_row])
    assert rows[0]["status"] == "error"
    ok_row = _desc_row("h1", version_id, status="ok", attempts=2)
    rows = storage.apply_description_merge(rows, [ok_row])
    assert len(rows) == 1
    assert rows[0]["status"] == "ok"
    assert rows[0]["attempts"] == 2
    # A later error or cache-hit rerun cannot overwrite an accepted extraction.
    rows = storage.apply_description_merge(
        rows, [_desc_row("h1", version_id, status="error", error="later")]
    )
    assert rows[0]["status"] == "ok"
    assert rows[0]["error"] is None
    rows = storage.apply_description_merge(
        rows, [_desc_row("h1", version_id, status="ok", cache_hit=True)]
    )
    assert rows[0]["cache_hit"] is False


def test_queued_descriptions_are_not_persisted_as_error():
    version_id = "v1"
    queued = _desc_row("h1", version_id, status="queued", error=None)
    rows = storage.apply_description_merge([], [queued])
    assert rows == []


def test_rerun_same_version_is_cache_hit_with_storage_helpers():
    model = FakeModel(default=valid_extraction())
    offers = [_offer("a")]
    first = _result_for(offers, model)
    version_id = first["version"]["version_id"]
    cached = runner.cache_from_descriptions(first["descriptions"], version_id)
    second_model = FakeModel(default=valid_extraction())
    second = _result_for(offers, second_model, cached=cached)
    assert len(model.calls) == 1
    assert second_model.calls == []
    assert second["summary"]["cache_hits"] == 1
    assert second["summary"]["model_calls"] == 0
    rows = storage.apply_description_merge([], first["descriptions"])
    rows = storage.apply_description_merge(rows, second["descriptions"])
    assert len(rows) == 1
    assert rows[0]["cache_hit"] is False


def test_same_description_two_offers_share_one_extraction_and_two_maps():
    result = _result_for([_offer("a"), _offer("b", source="multi_site")])
    descriptions = storage.apply_description_merge([], result["descriptions"])
    offer_rows = storage.offer_map_rows(result["offers"])
    offers = storage.apply_offer_merge([], offer_rows)
    assert len(descriptions) == 1
    assert len(offers) == 2
    assert {row["description_hash"] for row in offers} == {
        descriptions[0]["description_hash"]
    }
    assert {row["version_id"] for row in offers} == {
        descriptions[0]["version_id"]
    }


def test_offer_map_merge_preserves_first_seen_and_updates_last_seen():
    first = datetime(2026, 12, 1, tzinfo=timezone.utc)
    second = datetime(2026, 12, 15, tzinfo=timezone.utc)
    rows = storage.apply_offer_merge(
        [], [_offer_row("a", "h1", "v1", seen=first)]
    )
    rows = storage.apply_offer_merge(
        rows, [_offer_row("a", "h2", "v2", seen=second)]
    )
    rows = storage.apply_offer_merge(
        rows, [_offer_row("a", "h2", "v2", seen=second)]
    )
    assert len(rows) == 1
    assert rows[0]["description_hash"] == "h2"
    assert rows[0]["version_id"] == "v2"
    assert rows[0]["first_seen_at"] == first
    assert rows[0]["last_seen_at"] == second
    sql = storage.offer_merge_sql("job_offers.silver.ai_offer_extraction")
    assert "ON  t.source_scraper = s.source_scraper" in sql
    assert "AND t.job_id = s.job_id" in sql
    assert "first_seen_at = s.first_seen_at" not in sql


def test_join_to_version_recovers_prompt_schema_and_model():
    version = runner.build_contract_version()
    versions = storage.apply_version_merge([], [version])
    descriptions = storage.apply_description_merge(
        [], [_desc_row("h1", version["version_id"])]
    )
    metadata = storage.version_metadata(versions, descriptions[0]["version_id"])
    assert metadata == {
        "version_id": version["version_id"],
        "prompt_version": contract.PROMPT_VERSION,
        "schema_version": contract.SCHEMA_VERSION,
        "model": contract.ENDPOINT,
    }
    assert storage.version_metadata(versions, "missing") is None


def test_run_row_has_metrics_and_merge_is_one_row_per_run():
    result = _result_for([_offer("a")])
    row = storage.build_run_row(
        result["summary"],
        run_id="123",
        job_id="job-1",
        task_key="AI_Description_Extraction",
        endpoint=contract.ENDPOINT,
    )
    assert row["run_id"] == "123"
    assert row["version_id"] == result["version"]["version_id"]
    assert row["status"] == "ok"
    assert row["descriptions_ok"] == 1
    assert row["offers_mapped"] == 1
    assert row["input_tokens"] > 0
    assert row["cost_estimate_eur"] > 0
    assert row["latency_p50_ms"] is not None
    assert row["sample_review_count"] == 0
    rows = storage.apply_run_merge([], [row])
    updated = dict(row, status="degraded", descriptions_error=1)
    rows = storage.apply_run_merge(rows, [updated])
    assert len(rows) == 1
    assert rows[0]["status"] == "degraded"
    sql = storage.run_merge_sql("job_offers.ops.ai_extraction_runs")
    assert "ON t.run_id = s.run_id" in sql
    assert "WHEN MATCHED THEN UPDATE SET *" in sql
    assert "WHEN NOT MATCHED THEN INSERT *" in sql


def test_degraded_run_is_visible_in_run_row():
    result = _result_for(
        [_offer("a")],
        FakeModel(default=runner.ModelCallError("HTTP 503", status=503)),
        max_retries=0,
    )
    row = storage.build_run_row(result["summary"], run_id="r1", endpoint=contract.ENDPOINT)
    assert row["status"] == "degraded"
    assert row["descriptions_error"] == 1
    assert row["error_summary"]


def test_reconciliation_with_queue_skipped_and_maps():
    offers = [
        _offer("ok", description=DESCRIPTION),
        _offer("empty", description=""),
        _offer("queued", description=DESCRIPTION + " third"),
    ]
    result = _result_for(offers, cap_run_eur=0.004)
    summary = result["summary"]
    reconciliation = storage.reconcile_counts(summary)
    assert reconciliation["ok"] is True
    assert reconciliation["descriptions_ok"] is True
    assert reconciliation["offers_ok"] is True
    assert summary["descriptions_pending"] == (
        summary["descriptions_ok"]
        + summary["descriptions_error"]
        + summary["descriptions_skipped"]
        + summary["descriptions_queued"]
    )
    assert summary["offers_pending"] == (
        summary["offers_mapped"] + summary["offers_queued"]
    )
    # Only non-queued descriptions and mapped offers are persisted.
    descriptions = storage.apply_description_merge([], result["descriptions"])
    offers_rows = storage.offer_map_rows(result["offers"])
    assert len(descriptions) == 2  # ok + skipped; queued is not persisted
    assert len(offers_rows) == summary["offers_mapped"]
    bad = dict(summary, descriptions_queued=summary["descriptions_queued"] + 1)
    assert storage.reconcile_counts(bad)["ok"] is False
    bad_offers = dict(summary, offers_queued=summary["offers_queued"] + 1)
    assert storage.reconcile_counts(bad_offers)["ok"] is False


def test_sync_extraction_orchestrates_all_merges_with_a_fake_spark():
    class FakeCatalog:
        def __init__(self):
            self.dropped = []

        def dropTempView(self, name):
            self.dropped.append(name)

    class FakeFrame:
        def __init__(self, spark, rows, schema=None):
            self.spark = spark
            self.rows = rows

        def createOrReplaceTempView(self, name):
            self.spark.views[name] = self.rows

    class FakeSpark:
        def __init__(self):
            self.sql_calls = []
            self.views = {}
            self.catalog = FakeCatalog()

        def createDataFrame(self, rows, schema=None):
            return FakeFrame(self, rows, schema)

        def sql(self, statement):
            self.sql_calls.append(statement)

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(storage, "_version_dataframe", lambda spark, version: FakeFrame(spark, [version]))
    monkeypatch.setattr(storage, "_description_schema", lambda: None)
    monkeypatch.setattr(storage, "_offer_schema", lambda: None)
    monkeypatch.setattr(storage, "_run_schema", lambda: None)
    try:
        spark = FakeSpark()
        result = _result_for([_offer("a")])
        outcome = storage.sync_extraction(
            spark,
            result,
            run_id="run-1",
            catalog="job_offers",
            job_id="job-1",
            task_key="AI_Description_Extraction",
        )
    finally:
        monkeypatch.undo()
    assert outcome["version_table"] == "job_offers.ops.ai_extraction_versions"
    assert outcome["description_table"] == "job_offers.silver.ai_description_extraction"
    assert outcome["offer_table"] == "job_offers.silver.ai_offer_extraction"
    assert outcome["runs_table"] == "job_offers.ops.ai_extraction_runs"
    creates = [sql for sql in spark.sql_calls if sql.startswith("CREATE TABLE IF NOT EXISTS")]
    merges = [sql for sql in spark.sql_calls if sql.startswith("MERGE INTO")]
    assert len(creates) == 4
    assert len(merges) == 4
    assert spark.catalog.dropped == [
        "_ai_extraction_version_src",
        "_ai_description_src",
        "_ai_offer_src",
        "_ai_run_src",
    ]
