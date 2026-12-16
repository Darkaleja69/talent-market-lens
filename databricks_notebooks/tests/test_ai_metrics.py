"""T-09 tests: run audit metrics, review sample and summary check."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import cli, metrics, normalize, storage, validate  # noqa: E402
from _ai_fixtures import DESCRIPTION, valid_extraction  # noqa: E402


def _offers(*pairs):
    return [
        {
            "source_scraper": source,
            "job_id": job_id,
            "description_hash": f"hash-{job_id}",
            "version_id": "v1",
        }
        for source, job_id in pairs
    ]


def _descriptions(*job_ids, extraction=None, evidence=None):
    normalized = normalize.normalize_extraction(extraction or valid_extraction())
    if evidence is not None:
        normalized["seniority"]["e"] = evidence
    return [
        {
            "description_hash": f"hash-{job_id}",
            "version_id": "v1",
            "status": "ok",
            "normalized_json": json.dumps(normalized),
            "extraction_json": json.dumps(extraction or valid_extraction()),
        }
        for job_id in job_ids
    ]


def _run_row(**extra):
    row = {
        "run_id": "259935718052639",
        "job_id": "320947022571947",
        "task_key": "AI_Description_Extraction",
        "started_at": datetime(2026, 12, 16, 17, 0, tzinfo=timezone.utc),
        "finished_at": datetime(2026, 12, 16, 17, 1, tzinfo=timezone.utc),
        "status": "ok",
        "version_id": "fc9f1338c5387b36",
        "endpoint": "databricks-meta-llama-3-3-70b-instruct",
        "offers_pending": 10,
        "offers_mapped": 8,
        "offers_queued": 2,
        "descriptions_pending": 6,
        "descriptions_ok": 4,
        "descriptions_error": 1,
        "descriptions_skipped": 0,
        "descriptions_queued": 1,
        "input_tokens": 12000,
        "output_tokens": 1800,
        "cost_estimate_usd": 0.0094,
        "cost_estimate_eur": 0.0087,
        "latency_p50_ms": 9000.0,
        "latency_p95_ms": 14000.0,
        "cache_hits": 2,
        "error_summary": "one row failed",
        "sample_review_count": 10,
    }
    row.update(extra)
    return row


def test_ddl_and_view_contract_for_ai_review():
    assert metrics.REVIEW_TABLE == "ai_review"
    assert metrics.REVIEW_VIEW == "v_ai_review_sample"
    assert metrics.review_table_name("job_offers") == "job_offers.ops.ai_review"
    assert metrics.review_view_name("job_offers") == "job_offers.gold.v_ai_review_sample"
    for column in metrics.REVIEW_COLUMNS:
        assert column in metrics.REVIEW_DDL
    assert "review_status" in metrics.REVIEW_COLUMNS
    assert "review_notes" in metrics.REVIEW_COLUMNS
    assert "gold.v_ai_review_sample" in metrics.REVIEW_VIEW_SQL.format(
        view="gold.v_ai_review_sample", table="ops.ai_review"
    )
    assert "value" in metrics.REVIEW_VIEW_COLUMNS
    assert "evidence" in metrics.REVIEW_VIEW_COLUMNS
    assert "confidence" in metrics.REVIEW_VIEW_COLUMNS
    sql = metrics.review_merge_sql("job_offers.ops.ai_review")
    assert "MERGE INTO job_offers.ops.ai_review AS t" in sql
    assert "ON t.review_id = s.review_id" in sql
    assert "review_notes" not in sql.split("WHEN MATCHED THEN UPDATE SET")[1].split(
        "WHEN NOT MATCHED"
    )[0]


def test_run_row_is_unique_per_run_and_keeps_tokens_cost_latency_and_degraded():
    row = _run_row(status="degraded", descriptions_error=1)
    rows = storage.apply_run_merge([], [row])
    rows = storage.apply_run_merge(rows, [dict(row)])
    assert len(rows) == 1
    assert rows[0]["run_id"] == row["run_id"]
    assert rows[0]["version_id"] == "fc9f1338c5387b36"
    assert rows[0]["input_tokens"] == 12000
    assert rows[0]["output_tokens"] == 1800
    assert rows[0]["cost_estimate_eur"] == 0.0087
    assert rows[0]["latency_p50_ms"] == 9000.0
    assert rows[0]["latency_p95_ms"] == 14000.0
    assert rows[0]["cache_hits"] == 2
    assert rows[0]["status"] == "degraded"
    assert rows[0]["sample_review_count"] == 10
    assert storage.reconcile_counts(rows[0])["ok"] is True


def test_sample_is_deterministic_reproducible_and_limit_respected():
    offers = _offers(
        ("linkedin", "4"),
        ("linkedin", "2"),
        ("indeed", "3"),
        ("glassdoor", "1"),
    )
    descriptions = _descriptions("1", "2", "3", "4")
    first = metrics.build_review_sample(
        offers, descriptions, sample_size=2, seed="seed-a", now="2026-12-16T12:00:00Z"
    )
    shuffled = list(reversed(offers))
    second = metrics.build_review_sample(
        shuffled,
        list(reversed(descriptions)),
        sample_size=2,
        seed="seed-a",
        now="2026-12-16T12:00:00Z",
    )
    assert first["sample_review_count"] == 2
    assert first["rows"] == second["rows"]
    assert len(first["rows"]) > 0
    assert first["sample_review_count"] == len({r["sample_key"] for r in first["rows"]})
    assert all(
        row["field"] and row["value"] is not None and row["evidence"] is not None
        for row in first["rows"]
    )
    other = metrics.build_review_sample(
        offers, descriptions, sample_size=2, seed="seed-b"
    )
    assert other["offers"] != first["offers"]


def test_sample_uses_one_offer_per_description_and_skips_non_ok():
    offers = _offers(("linkedin", "1"), ("linkedin", "2"), ("linkedin", "3"))
    for offer in offers[1:]:
        offer["description_hash"] = offers[0]["description_hash"]
    descriptions = _descriptions("1")
    descriptions[0]["description_hash"] = offers[0]["description_hash"]
    sample = metrics.build_review_sample(offers, descriptions, sample_size=5)
    assert sample["sample_review_count"] == 1
    descriptions[0]["status"] = "error"
    empty = metrics.build_review_sample(offers, descriptions, sample_size=5)
    assert empty["sample_review_count"] == 0
    assert empty["rows"] == []


def test_review_merge_preserves_human_review_columns_and_does_not_duplicate():
    sample = metrics.build_review_sample(
        _offers(("linkedin", "1")),
        _descriptions("1"),
        run_id="run-1",
        sample_size=1,
    )
    rows = sample["rows"]
    assert len(rows) == len({row["review_id"] for row in rows})
    existing = [dict(rows[0], review_status="fix", review_notes="revisar years", reviewed_at=datetime(2026, 12, 16, 13, 0, tzinfo=timezone.utc))]
    merged = metrics.apply_review_merge(existing, [dict(row, run_id="run-2") for row in rows])
    merged = metrics.apply_review_merge(merged, [dict(row, run_id="run-2") for row in rows])
    first = [row for row in merged if row["review_id"] == rows[0]["review_id"]][0]
    assert len(merged) == len(rows)
    assert first["review_status"] == "fix"
    assert first["review_notes"] == "revisar years"
    assert first["reviewed_at"] == datetime(2026, 12, 16, 13, 0, tzinfo=timezone.utc)
    assert first["run_id"] == "run-2"


def test_sample_redacts_email_and_phone_and_documents_proper_names():
    extraction = valid_extraction()
    extraction["seniority"]["e"] = "Contact jobs@example.com or +34 600 123 456"
    normalized = normalize.normalize_extraction(extraction)
    descriptions = [
        {
            "description_hash": "hash-1",
            "version_id": "v1",
            "status": "ok",
            "normalized_json": json.dumps(normalized),
        }
    ]
    sample = metrics.build_review_sample(
        _offers(("linkedin", "1")), descriptions, sample_size=1
    )
    assert sample["rows"]
    for row in sample["rows"]:
        for column in ("item", "value", "evidence", "confidence"):
            assert validate.find_pii(row[column] or "") == []
    seniority = [row for row in sample["rows"] if row["field"] == "seniority"][0]
    assert "[redacted]" in seniority["evidence"]
    assert metrics.PROPER_NAME_DETECTION == "[NO VERIFICADO]"
    assert "[NO VERIFICADO]" in (metrics.__doc__ or "")


def test_redact_pii_keeps_text_without_contacts_and_masks_both():
    assert validate.redact_pii("Senior Data Engineer") == "Senior Data Engineer"
    redacted = validate.redact_pii("mail a.b@example.com phone +34 600 123 456")
    assert "example.com" not in redacted
    assert "600 123 456" not in redacted
    assert redacted.count("[redacted]") == 2


def test_build_run_check_accepts_ok_and_degraded_and_flags_warning():
    ok = metrics.build_run_check(_run_row(status="ok"))
    assert ok["ok"] is True
    assert ok["degraded"] is False
    assert ok["error_rate"] == pytest.approx(0.2)
    assert ok["error_rate_above_threshold"] is False  # boundary is not > 20 %
    assert ok["warning"] is False
    above = metrics.build_run_check(
        _run_row(
            status="ok",
            descriptions_ok=3,
            descriptions_error=2,
            descriptions_pending=6,
        )
    )
    assert above["error_rate_above_threshold"] is True
    assert above["warning"] is True
    degraded = metrics.build_run_check(_run_row(status="degraded", descriptions_error=1))
    assert degraded["ok"] is True
    assert degraded["degraded"] is True
    assert degraded["warning"] is True
    clean = metrics.build_run_check(
        _run_row(
            status="ok",
            descriptions_ok=5,
            descriptions_error=0,
            descriptions_pending=5,
            descriptions_queued=0,
            offers_pending=8,
            offers_mapped=8,
            offers_queued=0,
        )
    )
    assert clean["ok"] is True
    assert clean["warning"] is False
    assert clean["error_rate"] == 0.0


def test_build_run_check_fails_for_missing_error_cost_over_cap_or_bad_reconciliation():
    missing = metrics.build_run_check(None)
    assert missing["ok"] is False
    assert missing["missing"] is True
    assert metrics.build_run_check(_run_row(status="error"))["ok"] is False
    over = metrics.build_run_check(_run_row(cost_estimate_eur=0.30), cap_run_eur=0.25)
    assert over["ok"] is False
    assert over["cost_within_cap"] is False
    broken = metrics.build_run_check(_run_row(descriptions_queued=7))
    assert broken["ok"] is False
    assert broken["reconciliation_ok"] is False


def test_run_metrics_summary_adds_ai_check_only_when_ai_run_is_given():
    import Run_Metrics as run_metrics

    base = run_metrics.build_checks(
        bronze_summary={
            "streams": [
                {"source": "indeed", "num_input_rows_total": 1},
                {"source": "infojobs", "num_input_rows_total": 1},
                {"source": "linkedin", "num_input_rows_total": 1},
                {"source": "multi_site", "num_input_rows_total": 1},
            ]
        },
        data_date="2026-12-16",
        pending={},
        now="2026-12-16T12:00:00Z",
    )
    assert "ai_extraction_status" not in base
    with_ai = run_metrics.build_checks(
        bronze_summary={
            "streams": [
                {"source": "indeed", "num_input_rows_total": 1},
                {"source": "infojobs", "num_input_rows_total": 1},
                {"source": "linkedin", "num_input_rows_total": 1},
                {"source": "multi_site", "num_input_rows_total": 1},
            ]
        },
        data_date="2026-12-16",
        pending={},
        now="2026-12-16T12:00:00Z",
        ai_run=_run_row(status="degraded"),
        ai_cap_run_eur=0.05,
    )
    assert with_ai["ai_extraction_status"]["ok"] is True
    assert with_ai["ai_extraction_status"]["degraded"] is True
    assert with_ai["ai_extraction_status"]["cap_run_eur"] == 0.05
    assert run_metrics.failed_checks(with_ai) == []


def test_sync_review_sample_creates_table_merges_and_replaces_view():
    class _Frame:
        def createOrReplaceTempView(self, name):
            self.name = name

    class _Catalog:
        def __init__(self):
            self.dropped = []

        def dropTempView(self, name):
            self.dropped.append(name)

    class _Spark:
        def __init__(self):
            self.sqls = []
            self.catalog = _Catalog()
            self.created = None

        def sql(self, statement):
            self.sqls.append(statement)

        def createDataFrame(self, rows, schema):
            self.created = (len(rows), [field.name for field in schema.fields])
            return _Frame()

    sample = metrics.build_review_sample(
        _offers(("linkedin", "1")), _descriptions("1"), run_id="run-1", sample_size=1
    )
    spark = _Spark()
    result = metrics.sync_review_sample(spark, sample["rows"], catalog="job_offers")
    assert result["table"] == "job_offers.ops.ai_review"
    assert result["view"] == "job_offers.gold.v_ai_review_sample"
    assert spark.created[0] == len(sample["rows"])
    assert "review_notes" in spark.created[1]
    assert spark.sqls[0].startswith("CREATE TABLE IF NOT EXISTS job_offers.ops.ai_review")
    assert any("MERGE INTO job_offers.ops.ai_review AS t" in sql for sql in spark.sqls)
    assert spark.sqls[-1].startswith("CREATE OR REPLACE VIEW job_offers.gold.v_ai_review_sample")
    assert spark.catalog.dropped == ["_ai_review_src"]


def test_summary_and_job_wire_ai_cap_and_check():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    notebook = json.loads(
        (root / "databricks_notebooks" / "run_summary.ipynb").read_text(encoding="utf-8")
    )
    code = "\n".join("".join(cell["source"]) for cell in notebook["cells"])
    assert 'dbutils.widgets.text("ai_cap_run_eur", "0.25")' in code
    assert "ops.ai_extraction_runs" in code
    assert "ai_run=ai_run" in code
    assert "ai_cap_run_eur=AI_CAP_RUN_EUR" in code
    job = (root / "resources" / "elt.job.yml").read_text(encoding="utf-8")
    summary_block = job[job.index("- task_key: Publish_Run_Summary") :]
    assert 'ai_cap_run_eur: "{{job.parameters.ai_cap_run_eur}}"' in summary_block


def test_ai_extraction_notebook_wires_sample_review_and_count():
    from pathlib import Path

    notebook = json.loads(
        (
            Path(__file__).resolve().parents[1] / "ai_extraction_build.ipynb"
        ).read_text(encoding="utf-8")
    )
    code = "\n".join("".join(cell["source"]) for cell in notebook["cells"])
    assert "metrics.build_review_sample(" in code
    assert "metrics.sync_review_sample(" in code
    assert 'sample_review_count=review_sample["sample_review_count"]' in code
    assert '"sample_review_count": review_sample["sample_review_count"]' in code
    assert '"review": review_sync["table"]' in code


def test_cli_metrics_last_prints_run_and_sample(tmp_path, capsys):
    sample = metrics.build_review_sample(
        _offers(("linkedin", "1")),
        _descriptions("1"),
        run_id="run-1",
        sample_size=1,
    )
    payload = metrics.snapshot_payload(
        _run_row(run_id="run-1", status="degraded", sample_review_count=1),
        sample["rows"],
    )
    path = tmp_path / "snapshot.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    code = cli.main(["metrics", "--last", "--input", str(path)])
    assert code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["run"]["run_id"] == "run-1"
    assert parsed["run"]["status"] == "degraded"
    assert parsed["run"]["cost_estimate_eur"] == 0.0087
    assert parsed["sample_rows"] == len(sample["rows"])
    assert parsed["sample"][0]["field"]
    assert "evidence" in parsed["sample"][0]
    assert "confidence" in parsed["sample"][0]
    assert parsed["sample_review_count"] == 1


def test_cli_metrics_last_without_snapshot_reports_pending(capsys, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("AI_METRICS_LAST", str(tmp_path / "missing.json"))
    code = cli.main(["metrics", "--last"])
    assert code == 3
    assert "no hay snapshot" in capsys.readouterr().err.lower()


def test_cli_metrics_last_rejects_bad_snapshot_and_returns_one_when_check_fails(
    tmp_path, capsys
):
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    assert cli.main(["metrics", "--last", "--input", str(bad)]) == 2
    capsys.readouterr()
    payload = metrics.snapshot_payload(_run_row(status="error"), [])
    path = tmp_path / "error.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert cli.main(["metrics", "--last", "--input", str(path)]) == 1
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["check"]["ok"] is False
    over = metrics.snapshot_payload(_run_row(cost_estimate_eur=0.06), [])
    over_path = tmp_path / "over.json"
    over_path.write_text(json.dumps(over), encoding="utf-8")
    assert cli.main(["metrics", "--last", "--input", str(over_path), "--cap-run-eur", "0.05"]) == 1
