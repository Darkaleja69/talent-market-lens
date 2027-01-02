"""Offline tests for monitoring, drift, freshness and alerts (spec 017, T-08).

Standard library + pytest only; no network, Spark, SQL, Databricks CLI or
MLflow requirement. Every test name includes one of the official ``-k``
keywords in lowercase: ``ops``, ``drift``, ``freshness`` or ``alert``.
"""
import ast
import copy
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import contract, evaluate, features, monitor, schema  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
ARTIFACT_PATH = PACKAGE_DIR / "fixtures" / "synthetic_cvs" / "artifact_fixture.json"
OFFERS_PATH = PACKAGE_DIR / "fixtures" / "offers" / "synthetic_offers.json"
NOTEBOOK_PATH = NOTEBOOKS_DIR / "cv_recommender_build.ipynb"
EVIDENCE_PATH = REPO_ROOT / "specs" / "017-CV-Recommender" / "evidence" / "t08-monitor.md"

DATA_DATE = "2026-12-16"
TODAY_FRESH = "2026-12-18"
RECORDED_AT = "2026-12-18T10:00:00Z"
RUN_ID = "1054417408508777"
SECOND_RUN_ID = "1054417408508778"
THIRD_RUN_ID = "1054417408508779"


@pytest.fixture(scope="module")
def env():
    artifact_bytes = ARTIFACT_PATH.read_bytes()
    artifact = json.loads(artifact_bytes.decode("utf-8"))
    metrics = dict(artifact["gate_metrics"])
    metrics.setdefault("unknown_skill_rate", 0.036364)
    metrics["determinism_ok"] = True
    return SimpleNamespace(
        config=monitor.load_monitor_config(CONFIG_DIR),
        contract_config=contract.load_config(PACKAGE_DIR),
        thresholds=json.loads(
            (CONFIG_DIR / "thresholds_v1.json").read_text(encoding="utf-8")
        ),
        artifact=artifact,
        artifact_bytes=artifact_bytes,
        offers=json.loads(OFFERS_PATH.read_text(encoding="utf-8")),
        metrics=metrics,
    )


def _build(env, **overrides):
    kwargs = {
        "run_id": RUN_ID,
        "recorded_at": RECORDED_AT,
        "run_status": "published",
        "model_version": env.artifact["model_version"],
        "data_date": DATA_DATE,
        "gate_status": "promoted",
        "gate_reason": None,
        "metrics": dict(env.metrics),
        "counts": {
            "offers_total": 38863,
            "offers_corpus": 2000,
            "offers_indexed": len(env.offers),
            "offers_skipped": 23,
            "skills_taxonomy": 95,
        },
        "artifact": env.artifact,
        "artifact_bytes": env.artifact_bytes,
        "offers": env.offers,
        "duration_seconds": 120.0,
        "backend": "mlflow",
        "training_backend": "numpy",
        "taxonomy_version": "v1",
        "thresholds_version": "thresholds_v1",
        "bank_version": "synthetic_cvs_v1",
        "previous_row": None,
        "thresholds": env.thresholds,
        "config": env.config,
        "today": TODAY_FRESH,
    }
    kwargs.update(overrides)
    return monitor.build_operations_row(**kwargs)


def _row_for(env, **overrides):
    built = _build(env, **overrides)
    return built


def _copy_config(env):
    return copy.deepcopy(env.config)


# --- Configuration, schema and configuration helpers ------------------------
def test_ops_config_v1_is_versioned_and_matches_contract(env):
    config = monitor.load_monitor_config(CONFIG_DIR, env.contract_config)
    assert monitor.validate_monitor_config(config, contract_config=env.contract_config) == []
    assert config["monitor_version"] == "monitor_v1"
    assert config["ops_table"] == "ops.recommender_runs"
    assert config["ops_table"] == env.contract_config["ops_table"]
    assert config["freshness"]["max_data_age_days"] == 8
    assert config["drift"]["volume_delta_ratio"] == {"warning": 0.25, "high": 0.5}
    assert config["drift"]["skill_distribution_tv"] == {"warning": 0.15, "high": 0.3}
    assert config["metric_drops"]["unknown_skill_rate"]["direction"] == "lower_is_better"
    assert config["metric_drops"]["determinism_ok"] == {
        "direction": "must_be_true",
        "tolerance": 0.0,
    }
    assert config["cost"]["cluster_hourly_rate_eur"] == 0.75
    assert config["limits"]["max_text_length"] == 120
    assert features.scan_forbidden_content(config) == []
    default = monitor.get_default_monitor_config()
    default["cost"]["cluster_hourly_rate_eur"] = 99
    assert monitor.get_default_monitor_config()["cost"]["cluster_hourly_rate_eur"] == 0.75


def test_ops_config_validation_rejects_bad_values_and_extra_keys(env):
    bad = _copy_config(env)
    bad["extra"] = True
    assert any("extra" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["ops_table"] = "ops.other_table"
    assert any(
        "contract_v1.json" in error
        for error in monitor.validate_monitor_config(bad, contract_config=env.contract_config)
    )

    bad = _copy_config(env)
    bad["freshness"]["max_data_age_days"] = -1
    assert any("max_data_age_days" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["drift"]["volume_delta_ratio"] = {"warning": 0.5, "high": 0.5}
    assert any("warning" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["drift"]["skill_distribution_tv"]["high"] = 1.5
    assert any("high" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["metric_drops"]["unknown_skill_rate"]["direction"] = "higher_is_better"
    assert any("direction" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["metric_drops"]["determinism_ok"]["tolerance"] = 0.5
    assert any("determinism_ok" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["metric_drops"]["extra_metric"] = {"direction": "higher_is_better", "tolerance": 0}
    assert any("extra_metric" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["cost"]["cluster_hourly_rate_eur"] = 0
    assert any("cluster_hourly_rate_eur" in error for error in monitor.validate_monitor_config(bad))

    bad = _copy_config(env)
    bad["limits"]["max_text_length"] = 500
    assert any("max_text_length" in error for error in monitor.validate_monitor_config(bad))

    assert monitor.validate_monitor_config([], "x.json") == ["x.json: debe ser un objeto JSON"]


def test_ops_schema_columns_are_closed_ordered_and_typed(env):
    names = monitor.OPS_COLUMN_NAMES
    assert names == monitor.ops_column_names()
    assert len(names) == len(set(names)) == 42
    specs = monitor.ops_column_specs()
    assert len(specs) == len(monitor.OPS_COLUMNS)
    types = {name: logical for name, logical, _nullable in specs}
    assert types["run_id"] == "string"
    assert types["recall_at_10"] == "double"
    assert types["offers_indexed"] == "long"
    assert types["determinism_ok"] == "boolean"
    assert types["alerts"] == "array<string>"
    assert types["skill_distribution"] == "array<long>"
    assert types["drift_level"] == "string"
    nullable = {name: flag for name, _logical, flag in specs}
    assert nullable["model_version"] is True
    assert nullable["gate_reason"] is True
    assert nullable["run_id"] is False
    assert nullable["data_date"] is False
    assert nullable["alerts"] is False
    for required in (
        "monitor_version",
        "run_id",
        "recorded_at",
        "run_status",
        "data_date",
        "gate_status",
        "data_age_days",
        "drift_detected",
        "drift_level",
        "drift_detail",
        "alert_level",
        "alerts",
    ):
        assert nullable[required] is False
    assert monitor.ops_table_name("job_offers_dev", env.contract_config, env.config) == (
        "job_offers_dev.ops.recommender_runs"
    )
    with pytest.raises(monitor.MonitorError):
        monitor.ops_table_name("bad-catalog", env.contract_config, env.config)
    bad_config = _copy_config(env)
    bad_config["ops_table"] = "ops.other_runs"
    assert monitor.validate_monitor_config(bad_config) == []
    with pytest.raises(monitor.MonitorError):
        monitor.ops_table_name("job_offers_dev", env.contract_config, bad_config)


# --- Row building and validation -------------------------------------------
def test_ops_row_builds_valid_row_with_metrics_counts_hashes_and_cost(env):
    row = _build(env)
    assert tuple(row) == monitor.OPS_COLUMN_NAMES
    assert monitor.validate_operations_row(row, env.config) == []
    assert features.scan_forbidden_content(row) == []
    assert row["monitor_version"] == "monitor_v1"
    assert row["run_id"] == RUN_ID
    assert row["run_status"] == "published"
    assert row["model_version"] == env.artifact["model_version"]
    assert row["gate_status"] == "promoted"
    assert row["gate_reason"] is None
    for key, value in env.metrics.items():
        assert row[key] == value
    assert row["offers_total"] == 38863
    assert row["offers_corpus"] == 2000
    assert row["offers_indexed"] == len(env.offers)
    assert row["offers_skipped"] == 23
    assert row["skills_taxonomy"] == 95
    assert row["skills_indexed"] == sum(1 for value in row["skill_distribution"] if value > 0)
    assert row["skills_indexed"] > 0
    assert row["size_bytes"] == len(env.artifact_bytes)
    assert row["artifact_sha256"] == hashlib.sha256(env.artifact_bytes).hexdigest()
    assert row["content_sha256"] == env.artifact["content_sha256"]
    assert row["duration_seconds"] == 120.0
    assert row["estimated_cost_eur"] == 0.025
    assert row["backend"] == "mlflow"
    assert row["training_backend"] == "numpy"
    assert row["taxonomy_version"] == "v1"
    assert row["thresholds_version"] == "thresholds_v1"
    assert row["bank_version"] == "synthetic_cvs_v1"
    assert row["data_age_days"] == 2
    assert row["drift_detected"] is False
    assert row["drift_level"] == "none"
    assert row["previous_run_id"] is None
    assert row["alerts"] == []
    assert row["alert_level"] == "none"
    canonical = monitor.canonical_ops_json(row)
    assert contract.canonical_json_bytes(row) == canonical
    assert json.loads(canonical.decode("utf-8"))["run_id"] == RUN_ID


def test_ops_row_v2_thresholds_and_taxonomy_alerts(env):
    thresholds_v2 = evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v2")
    baseline_metrics = dict(thresholds_v2["baseline"]["metrics"])
    row = _build(
        env,
        taxonomy_version="v2",
        thresholds_version="thresholds_v2",
        bank_version="synthetic_cvs_v2",
        thresholds=thresholds_v2,
        metrics=baseline_metrics,
        counts={
            "offers_total": 38863,
            "offers_corpus": 2000,
            "offers_indexed": len(env.offers),
            "offers_skipped": 0,
            "skills_taxonomy": 140,
        },
    )
    assert monitor.validate_operations_row(row, env.config) == []
    assert row["taxonomy_version"] == "v2"
    assert row["thresholds_version"] == "thresholds_v2"
    assert row["bank_version"] == "synthetic_cvs_v2"
    assert row["skills_taxonomy"] == 140
    assert row["alerts"] == []
    assert row["alert_level"] == "none"
    noisy = _build(
        env,
        taxonomy_version="v2",
        thresholds_version="thresholds_v2",
        bank_version="synthetic_cvs_v2",
        thresholds=thresholds_v2,
        metrics=dict(baseline_metrics, unknown_skill_rate=0.15),
        counts={
            "offers_total": 38863,
            "offers_corpus": 2000,
            "offers_indexed": len(env.offers),
            "offers_skipped": 0,
            "skills_taxonomy": 140,
        },
    )
    assert "threshold_failed:unknown_skill_rate" in noisy["alerts"]
    assert noisy["alert_level"] == "warning"


def test_ops_row_rejects_missing_extra_keys_and_bad_types(env):
    row = _build(env)
    bad = dict(row)
    bad["extra_key"] = 1
    assert any("extra_key" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    del bad["alert_level"]
    assert any("alert_level" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["model_version"] = "bad-version"
    assert any("model_version" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["data_date"] = "2026-13-40"
    assert any("data_date" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["offers_indexed"] = -1
    assert any("offers_indexed" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["recall_at_10"] = 1.5
    assert any("recall_at_10" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["artifact_sha256"] = "not-a-hash"
    assert any("artifact_sha256" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["run_status"] = "published"
    bad["gate_status"] = "rejected"
    assert any("gate_status promoted" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["run_status"] = "rejected"
    bad["gate_status"] = "rejected"
    bad["model_version"] = None
    bad["size_bytes"] = None
    bad["artifact_sha256"] = None
    bad["content_sha256"] = None
    assert monitor.validate_operations_row(bad, env.config) == []

    bad = dict(row)
    bad["alerts"] = ["gate_rejected"]
    bad["alert_level"] = "warning"
    assert any("alert_level" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["alerts"] = ["run_degraded", "gate_rejected"]
    bad["alert_level"] = "critical"
    assert any("ordenados" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["alerts"] = ["gate_rejected", "gate_rejected"]
    bad["alert_level"] = "critical"
    assert any("duplicado" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["alerts"] = ["Bad Code"]
    bad["alert_level"] = "critical"
    assert any(
        "código de alerta inválido" in error
        for error in monitor.validate_operations_row(bad, env.config)
    )

    bad = dict(row)
    bad["skill_distribution"] = [1, -2]
    assert any("skill_distribution" in error for error in monitor.validate_operations_row(bad, env.config))

    bad = dict(row)
    bad["drift_detected"] = True
    assert any("drift_detected" in error for error in monitor.validate_operations_row(bad, env.config))

    with pytest.raises(monitor.MonitorError):
        _build(env, metrics={**env.metrics, "unknown_metric": 1.0})
    with pytest.raises(monitor.MonitorError):
        _build(env, counts={"offers_total": 1, "bad_count": 2})
    with pytest.raises(monitor.MonitorError):
        _build(env, counts={"offers_total": -1})
    with pytest.raises(monitor.MonitorError):
        _build(env, duration_seconds=-1)
    with pytest.raises(monitor.MonitorError):
        _build(env, run_id="")
    with pytest.raises(monitor.MonitorError):
        _build(env, run_status="unknown")
    with pytest.raises(monitor.MonitorError):
        _build(env, gate_status="unknown")
    with pytest.raises(monitor.MonitorError):
        _build(env, metrics={**env.metrics, "determinism_ok": "yes"})
    with pytest.raises(monitor.MonitorError):
        _build(env, model_version="v20261216-00000000")
    tampered = dict(env.artifact)
    tampered["model_version"] = "v20261216-deadbeef"
    with pytest.raises(monitor.MonitorError):
        _build(env, artifact=tampered)


def test_ops_row_rejects_forbidden_keys_and_sensitive_values(env):
    row = _build(env)
    bad = dict(row)
    bad["gate_reason"] = "contact SYNTHETIC_USER@EXAMPLE.COM or +34 600 123 123"
    errors = monitor.validate_operations_row(bad, env.config)
    assert any("ops.recommender_runs" in error for error in errors)

    bad = dict(row)
    bad["gate_reason"] = "see https://synthetic.example/resource"
    assert monitor.validate_operations_row(bad, env.config)

    bad = dict(row)
    bad["gate_reason"] = "reads /Users/synthetic/private/model"
    assert monitor.validate_operations_row(bad, env.config)

    bad = dict(row)
    bad["gate_reason"] = "sig=SYNTHETICSAS"
    assert monitor.validate_operations_row(bad, env.config)

    bad = dict(row)
    bad["description_clean"] = "synthetic internal text"
    errors = monitor.validate_operations_row(bad, env.config)
    assert any("description_clean" in error for error in errors)
    assert any("denylist" in error for error in errors)

    bad = dict(row)
    bad["backend"] = "Bearer SYNTHETIC_TOKEN"
    errors = monitor.validate_operations_row(bad, env.config)
    assert any("ops.recommender_runs" in error for error in errors)
    with pytest.raises(monitor.MonitorError):
        _build(env, backend="Bearer SYNTHETIC_TOKEN")

    for marker in ("name", "owner", "token", "cv_text"):
        bad = dict(row)
        bad[marker] = "synthetic"
        assert any(marker in error for error in monitor.validate_operations_row(bad, env.config))


def test_ops_row_gate_reason_is_sanitized_truncated_and_single_line(env):
    row = _build(env, gate_reason="gate rechazado: mrr=0.625163 < mínimo 0.85")
    assert row["gate_reason"] == "gate rechazado: mrr=0.625163 < mínimo 0.85"
    assert monitor.validate_operations_row(row, env.config) == []

    row = _build(
        env,
        gate_reason="contact SYNTHETIC_USER@EXAMPLE.COM /Users/synthetic/private",
    )
    assert row["gate_reason"] == "motivo saneado por contenido no permitido"
    assert monitor.validate_operations_row(row, env.config) == []

    long_reason = "gate rechazado: " + "; ".join(
        f"metric_{index}=0.123456 < mínimo 0.85" for index in range(12)
    )
    row = _build(env, gate_reason=long_reason)
    assert len(row["gate_reason"]) <= 120
    assert row["gate_reason"].endswith("...")
    assert "\n" not in row["gate_reason"]
    assert monitor.validate_operations_row(row, env.config) == []

    row = _build(env, gate_reason="line one\nline two\r\nline three")
    assert row["gate_reason"] == "line one line two line three"
    assert monitor.sanitize_reason(None) is None
    assert monitor.sanitize_reason("   ") is None
    assert monitor.sanitize_reason("x" * 200, 40).endswith("...")
    assert len(monitor.sanitize_reason("x" * 200, 40)) == 40


# --- Idempotency and previous-row helpers ----------------------------------
def test_ops_idempotency_detects_existing_run_ids_from_dicts_and_json(env):
    row = _build(env)
    rows = [row]
    assert monitor.existing_run_ids(rows) == {RUN_ID}
    assert monitor.is_duplicate_run(rows, RUN_ID) is True
    assert monitor.is_duplicate_run(rows, SECOND_RUN_ID) is False
    payload = json.dumps(rows, sort_keys=True)
    assert monitor.is_duplicate_run(payload, RUN_ID) is True
    assert monitor.is_duplicate_run([], RUN_ID) is False
    assert monitor.existing_run_ids(None) == set()
    with pytest.raises(monitor.MonitorError):
        monitor.is_duplicate_run(rows, "")
    with pytest.raises(monitor.MonitorError):
        monitor.is_duplicate_run(rows, None)
    duplicate = [dict(row), dict(row)]
    assert len(duplicate) == 2
    assert monitor.existing_run_ids(duplicate) == {RUN_ID}


def test_ops_previous_row_selection_excludes_current_and_orders_by_time(env):
    first = _build(env, run_id=RUN_ID, recorded_at="2026-12-18T10:00:00Z")
    second = _build(env, run_id=SECOND_RUN_ID, recorded_at="2026-12-19T10:00:00Z")
    third = _build(env, run_id=THIRD_RUN_ID, recorded_at="2026-12-20T10:00:00Z")
    rows = [third, first, second]
    previous = monitor.select_previous_row(rows, current_run_id="run-new")
    assert previous["run_id"] == THIRD_RUN_ID
    previous = monitor.select_previous_row(rows, current_run_id=THIRD_RUN_ID)
    assert previous["run_id"] == SECOND_RUN_ID
    previous = monitor.select_previous_row([first], current_run_id=RUN_ID)
    assert previous is None
    assert monitor.select_previous_row("[]", current_run_id=RUN_ID) is None
    as_json = json.dumps(rows)
    assert monitor.select_previous_row(as_json, current_run_id=THIRD_RUN_ID)["run_id"] == SECOND_RUN_ID
    tie = [
        {"run_id": "run-a", "recorded_at": "2026-12-20T10:00:00Z"},
        {"run_id": "run-b", "recorded_at": "2026-12-20T10:00:00Z"},
    ]
    assert monitor.select_previous_row(tie)["run_id"] == "run-b"
    assert monitor.select_previous_row([{"run_id": None}, {"recorded_at": "x"}]) is None


def test_ops_parse_rows_rejects_invalid_payloads():
    assert monitor.parse_ops_rows(None) == []
    assert monitor.parse_ops_rows({"run_id": "run-x"}) == [{"run_id": "run-x"}]
    assert monitor.parse_ops_rows(b'[{"run_id": "run-x"}]') == [{"run_id": "run-x"}]
    assert monitor.parse_ops_rows('[{"run_id": "run-x"}]') == [{"run_id": "run-x"}]
    with pytest.raises(monitor.MonitorError):
        monitor.parse_ops_rows("not-json")
    with pytest.raises(monitor.MonitorError):
        monitor.parse_ops_rows(123)
    with pytest.raises(monitor.MonitorError):
        monitor.parse_ops_rows([{"run_id": "run-x"}, "bad"])
    with pytest.raises(monitor.MonitorError):
        monitor.parse_ops_rows(b"\xff\xfe")


# --- Drift -----------------------------------------------------------------
def test_drift_baseline_first_run_without_previous_row_is_explicit(env):
    row = _build(env, previous_row=None)
    assert row["drift_detected"] is False
    assert row["drift_level"] == "none"
    assert row["previous_run_id"] is None
    assert row["volume_delta_ratio"] is None
    assert row["skill_distribution_tv"] is None
    assert "baseline" in row["drift_detail"]
    assert "sin run anterior" in row["drift_detail"]


def test_drift_stable_volume_and_skill_distribution_reports_none(env):
    previous = _build(env, run_id=RUN_ID)
    current = _build(env, run_id=SECOND_RUN_ID, previous_row=previous)
    assert current["previous_run_id"] == RUN_ID
    assert current["volume_delta_ratio"] == 0.0
    assert current["skill_distribution_tv"] == 0.0
    assert current["drift_detected"] is False
    assert current["drift_level"] == "none"
    assert "volume_delta=0" in current["drift_detail"]
    assert "skill_tv=0" in current["drift_detail"]
    assert monitor.validate_operations_row(current, env.config) == []


def test_drift_volume_change_triggers_warning_and_high_levels(env):
    def previous_row(indexed):
        return _build(
            env,
            run_id=RUN_ID,
            counts={
                "offers_total": 38863,
                "offers_corpus": 2000,
                "offers_indexed": indexed,
                "offers_skipped": 23,
                "skills_taxonomy": 95,
            },
        )

    warning = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts={"offers_total": 38863, "offers_corpus": 2000, "offers_indexed": 130, "offers_skipped": 23, "skills_taxonomy": 95},
        previous_row=previous_row(100),
    )
    assert warning["volume_delta_ratio"] == 0.3
    assert warning["drift_level"] == "warning"
    assert warning["drift_detected"] is True

    high = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts={"offers_total": 38863, "offers_corpus": 2000, "offers_indexed": 160, "offers_skipped": 23, "skills_taxonomy": 95},
        previous_row=previous_row(100),
    )
    assert high["volume_delta_ratio"] == 0.6
    assert high["drift_level"] == "high"
    assert high["drift_detected"] is True

    decrease = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts={"offers_total": 38863, "offers_corpus": 2000, "offers_indexed": 70, "offers_skipped": 23, "skills_taxonomy": 95},
        previous_row=previous_row(100),
    )
    assert decrease["volume_delta_ratio"] == -0.3
    assert decrease["drift_level"] == "warning"

    boundary = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts={"offers_total": 38863, "offers_corpus": 2000, "offers_indexed": 125, "offers_skipped": 23, "skills_taxonomy": 95},
        previous_row=previous_row(100),
    )
    assert boundary["volume_delta_ratio"] == 0.25
    assert boundary["drift_level"] == "warning"


def test_drift_skill_distribution_tv_triggers_warning_and_high_levels(env):
    counts = {
        "offers_total": 10,
        "offers_corpus": 10,
        "offers_indexed": 10,
        "offers_skipped": 0,
        "skills_taxonomy": 5,
    }
    previous = _build(
        env,
        run_id=RUN_ID,
        counts=counts,
        skill_distribution=[2, 2, 2, 2, 2],
        metrics=None,
        thresholds=None,
        run_status="rejected",
        gate_status="rejected",
        artifact=None,
        artifact_bytes=None,
        offers=None,
    )
    assert previous["skill_distribution"] == [2, 2, 2, 2, 2]
    warning = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts=counts,
        skill_distribution=[4, 2, 2, 1, 1],
        metrics=None,
        thresholds=None,
        run_status="rejected",
        gate_status="rejected",
        artifact=None,
        artifact_bytes=None,
        offers=None,
        previous_row=previous,
    )
    assert warning["skill_distribution_tv"] == 0.2
    assert warning["drift_level"] == "warning"
    assert warning["volume_delta_ratio"] == 0.0

    high = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts=counts,
        skill_distribution=[10, 0, 0, 0, 0],
        metrics=None,
        thresholds=None,
        run_status="rejected",
        gate_status="rejected",
        artifact=None,
        artifact_bytes=None,
        offers=None,
        previous_row=previous,
    )
    assert high["skill_distribution_tv"] == 0.8
    assert high["drift_level"] == "high"


def test_drift_total_variation_distance_normalizes_and_pads():
    assert monitor.total_variation_distance([1, 1], [1, 1]) == 0.0
    assert monitor.total_variation_distance([1, 0], [0, 1]) == 1.0
    assert monitor.total_variation_distance([2], [1, 1]) == 0.5
    assert monitor.total_variation_distance([0, 0], [1, 1]) is None
    assert monitor.total_variation_distance(None, [1, 1]) is None
    assert monitor.total_variation_distance([1, 1], None) is None
    assert monitor.total_variation_distance([], []) is None
    assert monitor.normalize_distribution([1, 3]) == [0.25, 0.75]
    with pytest.raises(monitor.MonitorError):
        monitor.normalize_distribution([1, -1])
    with pytest.raises(monitor.MonitorError):
        monitor.normalize_distribution("not-a-list")
    with pytest.raises(monitor.MonitorError):
        monitor.normalize_distribution([True, 1])


def test_drift_volume_delta_ratio_edge_cases():
    assert monitor.volume_delta_ratio(100, 130) == 0.3
    assert monitor.volume_delta_ratio(100, 70) == -0.3
    assert monitor.volume_delta_ratio(0, 0) == 0.0
    assert monitor.volume_delta_ratio(0, 5) is None
    assert monitor.volume_delta_ratio(None, 5) is None
    assert monitor.volume_delta_ratio(100, None) is None
    assert monitor.volume_delta_ratio(-1, 5) is None
    assert monitor.volume_delta_ratio(True, 5) is None


def test_drift_thresholds_from_config_are_respected(env):
    config = _copy_config(env)
    config["drift"]["volume_delta_ratio"] = {"warning": 0.05, "high": 0.2}
    previous = _build(env, run_id=RUN_ID)
    current = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts={
            "offers_total": 38863,
            "offers_corpus": 2000,
            "offers_indexed": 20,
            "offers_skipped": 23,
            "skills_taxonomy": 95,
        },
        previous_row=previous,
        config=config,
    )
    assert current["volume_delta_ratio"] == 0.25
    assert current["drift_level"] == "high"
    assert current["drift_detected"] is True
    assert monitor.validate_operations_row(current, config) == []


# --- Freshness and alerts --------------------------------------------------
def test_freshness_age_days_fresh_row_has_no_alert(env):
    row = _build(env, today="2026-12-20")
    assert row["data_age_days"] == 4
    assert "freshness_stale" not in row["alerts"]
    assert row["alert_level"] == "none"
    boundary = _build(env, today="2026-12-24")
    assert boundary["data_age_days"] == 8
    assert "freshness_stale" not in boundary["alerts"]


def test_freshness_stale_data_triggers_warning_alert(env):
    row = _build(env, today="2026-12-25")
    assert row["data_age_days"] == 9
    assert row["alerts"] == ["freshness_stale"]
    assert row["alert_level"] == "warning"
    assert monitor.validate_operations_row(row, env.config) == []
    very_old = _build(env, today="2027-01-10", run_status="rejected", gate_status="rejected")
    assert "freshness_stale" in very_old["alerts"]
    assert "gate_rejected" in very_old["alerts"]
    assert very_old["alert_level"] == "critical"


def test_freshness_uses_injected_clock_and_rejects_future_date(env):
    row = _build(env, today=None, clock=lambda: "2026-12-25")
    assert row["data_age_days"] == 9
    assert "freshness_stale" in row["alerts"]

    row = _build(env, today=None, clock=lambda: datetime.date(2026, 12, 20))
    assert row["data_age_days"] == 4

    row = _build(
        env,
        today=None,
        clock=lambda: datetime.datetime(2026, 12, 25, 10, 0, tzinfo=datetime.timezone.utc),
    )
    assert row["data_age_days"] == 9

    def failing_clock():
        raise AssertionError("clock must not be called when today is explicit")

    row = _build(env, today=TODAY_FRESH, clock=failing_clock)
    assert row["data_age_days"] == 2

    with pytest.raises(monitor.MonitorError):
        _build(env, today="2026-12-15")
    with pytest.raises(monitor.MonitorError):
        _build(env, today=None, clock=lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(monitor.MonitorError):
        _build(env, today="not-a-date")


def test_alert_gate_rejected_and_degraded_run_are_critical(env):
    rejected = _build(
        env,
        run_status="rejected",
        gate_status="rejected",
        gate_reason="gate rechazado: mrr=0.625163 < mínimo 0.85",
    )
    assert "gate_rejected" in rejected["alerts"]
    assert rejected["alert_level"] == "critical"
    assert monitor.validate_operations_row(rejected, env.config) == []
    assert rejected["gate_reason"].startswith("gate rechazado")

    degraded = _build(
        env,
        run_status="degraded",
        gate_status="degraded",
        gate_reason="error en entrenamiento (ValueError)",
        model_version=None,
        metrics=None,
        counts=None,
        artifact=None,
        artifact_bytes=None,
        offers=None,
        duration_seconds=None,
        thresholds=None,
    )
    assert degraded["alerts"] == ["run_degraded"]
    assert degraded["alert_level"] == "critical"
    assert degraded["model_version"] is None
    assert degraded["estimated_cost_eur"] is None
    assert degraded["size_bytes"] is None
    assert monitor.validate_operations_row(degraded, env.config) == []


def test_alert_metric_regression_against_previous_row(env):
    previous = _build(env, run_id=RUN_ID)
    metrics = dict(env.metrics)
    metrics["recall_at_10"] = round(env.metrics["recall_at_10"] - 0.05, 6)
    metrics["unknown_skill_rate"] = round(env.metrics["unknown_skill_rate"] + 0.02, 6)
    current = _build(env, run_id=SECOND_RUN_ID, metrics=metrics, previous_row=previous)
    assert current["alerts"] == [
        "metric_regression:recall_at_10",
        "metric_regression:unknown_skill_rate",
    ]
    assert current["alert_level"] == "warning"
    assert monitor.validate_operations_row(current, env.config) == []

    within = dict(env.metrics)
    within["recall_at_10"] = round(env.metrics["recall_at_10"] - 0.005, 6)
    current = _build(env, run_id=SECOND_RUN_ID, metrics=within, previous_row=previous)
    assert current["alerts"] == []
    assert current["alert_level"] == "none"


def test_alert_determinism_failure_is_critical(env):
    metrics = dict(env.metrics)
    metrics["determinism_ok"] = False
    row = _build(env, metrics=metrics)
    assert row["alerts"] == ["determinism_failed", "threshold_failed:determinism_ok"]
    assert row["alert_level"] == "critical"
    assert monitor.validate_operations_row(row, env.config) == []
    bad = dict(row)
    bad["alerts"] = []
    bad["alert_level"] = "none"
    assert any(
        "determinism_failed" in error
        for error in monitor.validate_operations_row(bad, env.config)
    )


def test_alert_threshold_failures_reported_when_thresholds_given(env):
    metrics = dict(env.metrics)
    metrics["recall_at_10"] = 0.5
    metrics["mrr"] = 0.5
    metrics["unknown_skill_rate"] = 0.2
    row = _build(
        env,
        run_status="rejected",
        gate_status="rejected",
        metrics=metrics,
        gate_reason="gate rechazado: umbrales",
    )
    assert row["alerts"] == [
        "gate_rejected",
        "threshold_failed:mrr",
        "threshold_failed:recall_at_10",
        "threshold_failed:unknown_skill_rate",
    ]
    assert row["alert_level"] == "critical"

    passing = _build(env)
    assert passing["alerts"] == []

    degraded = _build(
        env,
        run_status="degraded",
        gate_status="degraded",
        metrics=None,
        artifact=None,
        artifact_bytes=None,
        offers=None,
        thresholds=env.thresholds,
    )
    assert degraded["alerts"] == ["run_degraded"]


def test_alert_level_consistency_and_sorted_codes_validation(env):
    row = _build(env)
    assert monitor.alert_level_for([]) == "none"
    assert monitor.alert_level_for(["freshness_stale"]) == "warning"
    assert monitor.alert_level_for(["freshness_stale", "gate_rejected"]) == "critical"
    assert monitor.alert_level_for(["determinism_failed"]) == "critical"
    bad = dict(row)
    bad["alerts"] = ["metric_regression:mrr", "freshness_stale"]
    bad["alert_level"] = "warning"
    errors = monitor.validate_operations_row(bad, env.config)
    assert any("ordenados" in error for error in errors)
    ordered = dict(bad)
    ordered["alerts"] = list(reversed(bad["alerts"]))
    assert monitor.validate_operations_row(ordered, env.config) == []
    bad = dict(row)
    bad["alert_level"] = "fatal"
    assert any("alert_level" in error for error in monitor.validate_operations_row(bad, env.config))
    bad = dict(row)
    bad["alerts"] = [123]
    bad["alert_level"] = "warning"
    assert any(
        "código de alerta inválido" in error
        for error in monitor.validate_operations_row(bad, env.config)
    )


def test_ops_row_validation_mixed_alert_codes_returns_errors_not_type_error(env):
    row = _build(env)
    for mixed in (
        [123, "gate_rejected"],
        ["gate_rejected", None],
        [{"a": 1}, "x"],
        [True, "gate_rejected"],
    ):
        bad = dict(row)
        bad["alerts"] = mixed
        bad["alert_level"] = "critical"
        errors = monitor.validate_operations_row(bad, env.config)
        assert errors
        assert any("código de alerta inválido" in error for error in errors)
        assert not any("ordenados" in error for error in errors)


def test_alert_evaluate_alerts_direct_freshness_regression_and_future(env):
    row = _build(env, run_id=RUN_ID)
    result = monitor.evaluate_alerts(
        row, None, env.config, thresholds=env.thresholds, today="2026-12-20"
    )
    assert result == {"alerts": [], "alert_level": "none", "data_age_days": 4}

    stale = monitor.evaluate_alerts(
        row, None, env.config, thresholds=env.thresholds, today="2026-12-25"
    )
    assert stale["alerts"] == ["freshness_stale"]
    assert stale["alert_level"] == "warning"
    assert stale["data_age_days"] == 9

    metrics = dict(env.metrics)
    metrics["recall_at_10"] = round(env.metrics["recall_at_10"] - 0.05, 6)
    worse = _build(env, run_id=SECOND_RUN_ID, metrics=metrics)
    regression = monitor.evaluate_alerts(
        worse, row, env.config, thresholds=env.thresholds, today=TODAY_FRESH
    )
    assert regression["alerts"] == ["metric_regression:recall_at_10"]
    assert regression["alert_level"] == "warning"

    clocked = monitor.evaluate_alerts(
        row,
        None,
        env.config,
        thresholds=None,
        today=None,
        clock=lambda: "2026-12-25",
    )
    assert clocked["alerts"] == ["freshness_stale"]
    with pytest.raises(monitor.MonitorError):
        monitor.evaluate_alerts(row, None, env.config, today="2026-12-15")
    with pytest.raises(monitor.MonitorError):
        monitor.evaluate_alerts("not-a-row", None, env.config, today=TODAY_FRESH)


def test_alert_metric_drop_tolerance_inclusive_and_epsilon(env):
    previous = _build(env, run_id=RUN_ID)
    exact = dict(env.metrics)
    exact["recall_at_10"] = round(env.metrics["recall_at_10"] - 0.01, 6)
    row = _build(env, run_id=SECOND_RUN_ID, metrics=exact, previous_row=previous)
    assert row["alerts"] == []
    beyond = dict(env.metrics)
    beyond["recall_at_10"] = round(env.metrics["recall_at_10"] - 0.0101, 6)
    row = _build(env, run_id=SECOND_RUN_ID, metrics=beyond, previous_row=previous)
    assert row["alerts"] == ["metric_regression:recall_at_10"]
    lower = dict(env.metrics)
    lower["unknown_skill_rate"] = round(env.metrics["unknown_skill_rate"] + 0.01, 6)
    row = _build(env, run_id=SECOND_RUN_ID, metrics=lower, previous_row=previous)
    assert row["alerts"] == []
    lower_beyond = dict(env.metrics)
    lower_beyond["unknown_skill_rate"] = round(env.metrics["unknown_skill_rate"] + 0.0101, 6)
    row = _build(env, run_id=SECOND_RUN_ID, metrics=lower_beyond, previous_row=previous)
    assert row["alerts"] == ["metric_regression:unknown_skill_rate"]


# --- Cost, readback, skill distribution and row helpers --------------------
def test_ops_cost_estimate_from_duration_and_config(env):
    assert monitor.estimate_cost_eur(3600, env.config) == 0.75
    assert monitor.estimate_cost_eur(120, env.config) == 0.025
    assert monitor.estimate_cost_eur(0, env.config) == 0.0
    assert monitor.estimate_cost_eur(None, env.config) is None
    config = _copy_config(env)
    config["cost"]["cluster_hourly_rate_eur"] = 1.5
    assert monitor.estimate_cost_eur(7200, config) == 3.0
    with pytest.raises(monitor.MonitorError):
        monitor.estimate_cost_eur(-1, env.config)
    with pytest.raises(monitor.MonitorError):
        monitor.estimate_cost_eur("100", env.config)


def test_ops_readback_check_matches_and_reports_mismatches(env):
    row = _build(env)
    assert monitor.check_readback(row, [row], env.config) == {
        "ok": True,
        "rows_for_run": 1,
        "mismatched_columns": [],
    }
    assert monitor.check_readback(row, json.dumps([row]), env.config)["ok"] is True
    other = _build(env, run_id=SECOND_RUN_ID)
    assert monitor.check_readback(row, [other], env.config) == {
        "ok": False,
        "rows_for_run": 0,
        "mismatched_columns": [],
    }
    duplicate = monitor.check_readback(row, [row, dict(row)], env.config)
    assert duplicate["ok"] is False
    assert duplicate["rows_for_run"] == 2
    tampered = dict(row)
    tampered["alert_level"] = "critical"
    mismatch = monitor.check_readback(tampered, [row], env.config)
    assert mismatch["ok"] is False
    assert mismatch["mismatched_columns"] == ["alert_level"]
    altered = dict(row)
    altered["recall_at_10"] = round(row["recall_at_10"] + 0.5, 6)
    mismatch = monitor.check_readback(altered, [row], env.config)
    assert mismatch["mismatched_columns"] == ["recall_at_10"]
    with pytest.raises(monitor.MonitorError):
        monitor.check_readback("not-a-row", [row])


def test_ops_skills_distribution_from_offers_and_artifact():
    artifact = {
        "model": {
            "skill_vocab": [
                {"id": 0, "name": "Python"},
                {"id": 1, "name": "SQL"},
                {"id": 2, "name": "Java"},
            ]
        }
    }
    offers = [
        {"skills": ["Python", "SQL"]},
        {"skills": ["Python", "Python"]},
        {"skills": ["UnknownSkill"]},
        {"skills": []},
    ]
    assert monitor.skill_distribution_from_offers(offers, artifact) == [2, 1]
    assert monitor.skill_distribution_from_offers([], artifact) == [0, 0, 0]
    assert monitor.skill_distribution_from_offers(None, artifact) is None
    assert monitor.skill_distribution_from_offers(offers, {"model": {}}) is None
    with_index = {
        "model": {
            "offer_index": [
                {"job_id": "a", "skill_ids": [0, 2]},
                {"job_id": "b", "skill_ids": [0, 0]},
            ]
        }
    }
    assert monitor.skill_distribution_from_artifact(with_index) == [2, 0, 1]
    assert monitor.skill_distribution_from_artifact({"model": {}}) is None
    assert monitor.skill_distribution_from_artifact(None) is None


def test_ops_row_is_canonical_json_safe_without_pii_secrets_or_paths(env, tmp_path):
    row = _build(env)
    payload = monitor.canonical_ops_json(row)
    assert payload == monitor.canonical_ops_json(_build(env))
    text = payload.decode("utf-8")
    assert str(tmp_path) not in text
    assert "/Users/" not in text
    assert not re.search(r"[A-Za-z]:\\\\", text)
    assert not re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    assert "https://" not in text
    assert "SharedAccessSignature" not in text
    assert "sig=" not in text
    assert "Bearer" not in text
    assert "description_clean" not in text
    with pytest.raises(monitor.MonitorError):
        monitor.canonical_ops_json({"bad": object()})
    with pytest.raises(monitor.MonitorError):
        monitor.canonical_ops_json(["not", "a", "row"])


def test_ops_row_reads_previous_from_json_string_for_drift(env):
    counts = {
        "offers_total": 10,
        "offers_corpus": 10,
        "offers_indexed": 10,
        "offers_skipped": 0,
        "skills_taxonomy": 4,
    }
    previous = _build(
        env,
        run_id=RUN_ID,
        counts=counts,
        skill_distribution=[5, 5, 0, 0],
        metrics=None,
        thresholds=None,
        run_status="rejected",
        gate_status="rejected",
        artifact=None,
        artifact_bytes=None,
        offers=None,
    )
    payload = json.dumps([previous], sort_keys=True)
    selected = monitor.select_previous_row(payload, current_run_id=SECOND_RUN_ID)
    assert selected["run_id"] == RUN_ID
    current = _build(
        env,
        run_id=SECOND_RUN_ID,
        counts=counts,
        skill_distribution=[5, 0, 5, 0],
        metrics=None,
        thresholds=None,
        run_status="rejected",
        gate_status="rejected",
        artifact=None,
        artifact_bytes=None,
        offers=None,
        previous_row=selected,
    )
    assert current["skill_distribution_tv"] == 0.5
    assert current["drift_level"] == "high"


def test_ops_row_degraded_run_allows_missing_model_artifact(env):
    row = _build(
        env,
        run_status="degraded",
        gate_status="degraded",
        gate_reason="error en publicación versionada (StorageError)",
        model_version=None,
        metrics=None,
        counts=None,
        artifact=None,
        artifact_bytes=None,
        offers=None,
        duration_seconds=None,
        thresholds=None,
    )
    assert row["model_version"] is None
    assert row["recall_at_10"] is None
    assert row["offers_indexed"] is None
    assert row["skills_indexed"] is None
    assert row["size_bytes"] is None
    assert row["artifact_sha256"] is None
    assert row["content_sha256"] is None
    assert row["estimated_cost_eur"] is None
    assert row["skill_distribution"] is None
    assert monitor.validate_operations_row(row, env.config) == []
    assert monitor.canonical_ops_json(row)


def test_ops_core_has_no_network_spark_sql_or_mlflow_imports():
    source = (PACKAGE_DIR / "monitor.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            imported_roots.add((node.module or "").split(".")[0])
    allowed = {
        "__future__",
        "copy",
        "datetime",
        "hashlib",
        "re",
        "dataclasses",
        "pathlib",
        "typing",
        "cv_recommender",
    }
    assert imported_roots <= allowed
    forbidden = {
        "mlflow",
        "numpy",
        "pandas",
        "pyspark",
        "spark",
        "databricks",
        "requests",
        "urllib",
        "http",
        "socket",
        "subprocess",
    }
    assert imported_roots.isdisjoint(forbidden)
    assert "spark.sql(" not in source
    assert "%sql" not in source
    assert "description_clean" not in source
    assert "urlopen" not in source
    assert "requests." not in source


def test_ops_notebook_writes_spark_dataframe_without_sql_and_is_fail_soft():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    code_cells = [
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    ]
    code_text = "\n".join(code_cells)
    for required in (
        "monitor,",
        'dbutils.widgets.text("rollback_version", "")',
        "monitor.load_monitor_config(",
        "monitor.ops_table_name(",
        "monitor.is_duplicate_run(",
        "monitor.select_previous_row(",
        "monitor.build_operations_row(",
        "monitor.ops_column_specs()",
        "monitor.check_readback(",
        "spark.catalog.tableExists(ops_table)",
        "spark.createDataFrame(",
        "monitor.OPS_COLUMN_NAMES",
        "insertInto(ops_table)",
        'format("delta").mode("append").saveAsTable(ops_table)',
        'summary["monitor"]',
        "captured_result",
        "trainer=_trainer",
        "publish.rollback_to_version(",
        "alias_setter=_rollback_alias",
        "if rollback_version:",
        '"mode": "rollback"',
        "def _write_monitor_row(",
        "def _degraded_final(",
        "return _write_monitor_row(summary)",
        "publish.build_champion_alias_setter(",
        'run_data_date = summary.get("data_date") or today_value',
    ):
        assert required in code_text, required
    for forbidden in ("spark.sql(", "%sql", "description_clean", "today=None"):
        assert forbidden not in code_text
    monitor_tail = code_text[code_text.index('summary["monitor"] = {') :]
    assert "except Exception as exc:" in monitor_tail
    assert "row_written" in monitor_tail
    assert "duplicate" in monitor_tail
    assert "readback" in monitor_tail
    assert "drift" in monitor_tail
    assert "alerts" in monitor_tail
    assert "dbutils.notebook.exit(json.dumps(summary" in code_cells[-1]
    assert "try:" in code_cells[-1] and "except Exception as exc:" in code_cells[-1]
    for cell in code_cells:
        compile(cell, "notebook-cell", "exec")


def test_ops_notebook_degraded_paths_attempt_monitor_row_and_resolve_alias_numeric():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    code_cells = [
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    ]
    code_text = "\n".join(code_cells)
    assert code_text.count("return _degraded_final(") >= 10
    for reason in (
        "falta el parámetro obligatorio 'storage_account'",
        "falta el parámetro obligatorio 'container'",
        "falta el parámetro obligatorio 'export_prefix'",
        "falta el parámetro obligatorio 'git_commit'",
        "parámetro 'max_offers' inválido",
        "parámetro 'backend' inválido",
        "no se pudo cargar la configuración",
        "no se pudo cargar el banco sintético",
        "no hay ofertas elegibles en gold",
        "no hay ofertas compatibles con el contrato",
    ):
        assert reason in code_text, reason
    # Early paths without minimum data keep returning without an ops row.
    assert "return _degraded(\"falta el parámetro obligatorio 'catalog'\")" in code_text
    assert "return _degraded(\"el notebook necesita una sesión de Spark" in code_text
    assert "data_date válido desde el export o gold" in code_text
    assert "summary = _degraded(reason, status=status, gate_status=gate_status)" in code_text
    assert 'summary["monitor"]' in code_text
    # The rollback alias callback resolves model_version -> numeric registry version.
    alias_start = code_text.index("def _rollback_alias(")
    alias_end = code_text.index("rollback_outcome = publish.rollback_to_version(")
    alias_body = code_text[alias_start:alias_end]
    assert "publish.build_champion_alias_setter(" in alias_body
    assert "alias_setter(model_version)" in alias_body
    assert "set_registered_model_alias" not in alias_body
    assert "str(registry_version)" not in alias_body
    for forbidden in ("spark.sql(", "%sql", "today=None", "description_clean"):
        assert forbidden not in code_text
    for cell in code_cells:
        compile(cell, "notebook-cell", "exec")


def test_ops_evidence_has_no_secrets_or_absolute_paths_when_present():
    if not EVIDENCE_PATH.is_file():
        pytest.fail("falta la evidencia t08-monitor.md")
    text = EVIDENCE_PATH.read_text(encoding="utf-8")
    assert not re.search(r"[A-Za-z]:\\\\", text)
    assert "/Users/" not in text
    assert "abfss://" not in text
    assert "SharedAccessSignature" not in text
    assert not re.search(r"(?i)\bsig=", text)
    assert not re.search(r"(?i)\bsv=", text)
    assert not re.search(r"(?i)Bearer\s+", text)
    assert not re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
    assert "dapi" not in text.lower()
