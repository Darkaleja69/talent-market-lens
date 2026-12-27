"""Offline tests for the promotion gate and immutable publication (spec 017, T-07).

Standard library + pytest only; no network, Spark, SQL, Databricks CLI or
MLflow requirement. Every test name includes one of the official ``-k``
keywords in lowercase: ``gate``, ``version``, ``meta``, ``rollback``,
``fail_soft``, ``bundle_task`` or ``idempotent``.
"""
import ast
import copy
import dataclasses
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    contract,
    evaluate,
    features,
    mlflow_tracking,
    publish,
    schema,
    taxonomy,
    training,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
BANK_DIR = PACKAGE_DIR / "fixtures" / "synthetic_cvs"
OFFERS_FIXTURE = PACKAGE_DIR / "fixtures" / "offers" / "synthetic_offers.json"
JOB_YML = REPO_ROOT / "resources" / "elt.job.yml"
NOTEBOOK_PATH = NOTEBOOKS_DIR / "cv_recommender_build.ipynb"
EVIDENCE_PATH = REPO_ROOT / "specs" / "017-CV-Recommender" / "evidence" / "t07-publish.md"

TRAIN_DATA_DATE = "2026-12-16"
TRAIN_COMMIT = "1a2b3c4"
TRAINED_AT = "2026-12-16T02:30:00Z"
TODAY = "2026-12-27"
EXPORT_PREFIX = "gold/web_export_dev"
SECOND_VERSION = "v20261216-abcdef12"
FORBIDDEN_MARKERS = (
    "SYNTHETIC INTERNAL TEXT",
    "SYNTHETIC TITLE",
    "SYNTHETIC COMPANY",
    "SYNTHETIC URL",
    "description_clean",
    "company_name",
)

BASELINE_METRICS = {
    "recall_at_10": 0.983333,
    "precision_at_5": 0.293333,
    "mrr": 1.0,
    "ndcg_at_10": 0.944933,
    "skill_coverage": 0.880952,
    "unknown_skill_rate": 0.036364,
    "abstention_accuracy": 1.0,
    "determinism_ok": True,
}
CHAMPION_NUMERIC_METRICS = {
    key: value for key, value in BASELINE_METRICS.items() if key != "determinism_ok"
}


@pytest.fixture(scope="module")
def env():
    environment = SimpleNamespace(
        offers=json.loads(OFFERS_FIXTURE.read_text(encoding="utf-8")),
        bank=evaluate.load_bank(BANK_DIR),
        tax=taxonomy.load_taxonomy(),
        contract_config=contract.load_config(PACKAGE_DIR),
        features_config=features.load_features_config(CONFIG_DIR),
        thresholds=evaluate.load_thresholds_config(CONFIG_DIR),
        ranking_config=training.load_ranking_config(CONFIG_DIR),
        publish_config=publish.load_publish_config(CONFIG_DIR),
    )
    environment.result = training.train_candidate(
        environment.offers,
        environment.bank,
        environment.tax,
        contract_config=environment.contract_config,
        features_config=environment.features_config,
        thresholds=environment.thresholds,
        ranking_config=environment.ranking_config,
        data_date=TRAIN_DATA_DATE,
        git_commit=TRAIN_COMMIT,
        trained_at=TRAINED_AT,
        backend="pure",
        today=TODAY,
    )
    return environment


@pytest.fixture(scope="module")
def result(env):
    return env.result


class _FakeTracker:
    def __init__(self, *, fail=False, backend="mlflow", registry_version="1", error=None):
        self.calls = []
        self.fail = fail
        self.backend = backend
        self.registry_version = registry_version
        self.error = error

    def __call__(self, result, *, catalog, experiment_name):
        self.calls.append(
            {
                "catalog": catalog,
                "experiment_name": experiment_name,
                "model_version": result.model_version,
            }
        )
        if self.fail:
            marker = self.error or RuntimeError(
                "SYNTHETIC_CREDENTIAL_MARKER secret-token /Users/synthetic/private"
            )
            raise marker
        return SimpleNamespace(
            backend=self.backend,
            experiment=experiment_name or mlflow_tracking.EXPERIMENT_NAME,
            run_id="run-0001",
            model_name=mlflow_tracking.registered_model_name(catalog),
            model_version=result.model_version,
            registry_version=self.registry_version,
            alias="challenger",
            artifact_names=("recommender.json", "eval_report.json"),
            params=dict(result.params),
        )


def _champion(metrics=None, version="v20261216-aaaaaaaa"):
    values = dict(CHAMPION_NUMERIC_METRICS if metrics is None else metrics)
    return publish.ChampionRecord(
        version=version,
        artifact={"model_version": version},
        artifact_bytes=b"{}",
        meta={"model_version": version},
        metrics=values,
        content_sha256="a" * 64,
        artifact_sha256="b" * 64,
        size_bytes=2,
        data_date="2026-12-10",
    )


def _published_artifact(
    result,
    *,
    model_version=None,
    gate_metrics_patch=None,
    trained_at=None,
    ranking_bm25=None,
):
    artifact = copy.deepcopy(result.artifact)
    if model_version is not None:
        artifact["model_version"] = model_version
    if gate_metrics_patch:
        artifact["gate_metrics"].update(gate_metrics_patch)
    if trained_at is not None:
        artifact["trained_at"] = trained_at
    if ranking_bm25 is not None:
        artifact["model"]["ranking_weights"]["bm25"] = ranking_bm25
    artifact["content_sha256"] = contract.content_hash(artifact)
    artifact_bytes = contract.canonical_json_bytes(artifact)
    report = copy.deepcopy(result.report)
    if model_version is not None:
        report["model_version"] = model_version
    report_bytes = contract.canonical_json_bytes(report)
    lineage = dict(result.lineage)
    if model_version is not None:
        lineage["model_version"] = model_version
    lineage["content_sha256"] = artifact["content_sha256"]
    return dataclasses.replace(
        result,
        artifact=artifact,
        artifact_bytes=artifact_bytes,
        report=report,
        report_bytes=report_bytes,
        metrics=dict(report["metrics"]),
        lineage=lineage,
        model_version=model_version if model_version is not None else result.model_version,
        content_sha256=artifact["content_sha256"],
    )


def _with_metrics(result, **metric_overrides):
    report = copy.deepcopy(result.report)
    report["metrics"].update(metric_overrides)
    metrics = dict(report["metrics"])
    artifact = copy.deepcopy(result.artifact)
    gate_metrics = dict(artifact.get("gate_metrics", {}))
    for key, value in metric_overrides.items():
        if key != "determinism_ok":
            gate_metrics[key] = value
    artifact["gate_metrics"] = gate_metrics
    artifact["content_sha256"] = contract.content_hash(artifact)
    artifact_bytes = contract.canonical_json_bytes(artifact)
    lineage = dict(result.lineage)
    lineage["content_sha256"] = artifact["content_sha256"]
    return dataclasses.replace(
        result,
        artifact=artifact,
        artifact_bytes=artifact_bytes,
        report=report,
        report_bytes=contract.canonical_json_bytes(report),
        metrics=metrics,
        lineage=lineage,
        content_sha256=artifact["content_sha256"],
    )


def _with_data_date(result, data_date, model_version):
    artifact = copy.deepcopy(result.artifact)
    artifact["data_date"] = data_date
    artifact["model_version"] = model_version
    artifact["content_sha256"] = contract.content_hash(artifact)
    artifact_bytes = contract.canonical_json_bytes(artifact)
    report = copy.deepcopy(result.report)
    report["data_date"] = data_date
    report["model_version"] = model_version
    report_bytes = contract.canonical_json_bytes(report)
    lineage = dict(result.lineage)
    lineage["data_date"] = data_date
    lineage["model_version"] = model_version
    lineage["content_sha256"] = artifact["content_sha256"]
    return dataclasses.replace(
        result,
        artifact=artifact,
        artifact_bytes=artifact_bytes,
        report=report,
        report_bytes=report_bytes,
        metrics=dict(report["metrics"]),
        lineage=lineage,
        model_version=model_version,
        content_sha256=artifact["content_sha256"],
    )


def _call_build(env, storage, result_obj=None, **overrides):
    trainer = overrides.pop(
        "trainer", lambda *args, **kwargs: result_obj if result_obj is not None else env.result
    )
    kwargs = {
        "offers": env.offers,
        "bank": env.bank,
        "taxonomy_obj": env.tax,
        "contract_config": env.contract_config,
        "features_config": env.features_config,
        "thresholds": env.thresholds,
        "ranking_config": env.ranking_config,
        "publish_config": env.publish_config,
        "data_date": TRAIN_DATA_DATE,
        "git_commit": TRAIN_COMMIT,
        "trained_at": TRAINED_AT,
        "backend": "pure",
        "today": TODAY,
        "storage": storage,
        "export_prefix": EXPORT_PREFIX,
        "catalog": "job_offers_dev",
        "experiment_name": None,
        "trainer": trainer,
        "tracker": _FakeTracker(),
        "champion_loader": None,
        "promote_champion": None,
        "now": lambda: "2026-12-27T10:00:00Z",
    }
    kwargs.update(overrides)
    return publish.build_and_publish(**kwargs)


def _file_map(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


# --- Configuration and gate ------------------------------------------------
def test_meta_publish_config_v1_is_versioned_and_matches_thresholds(env):
    config = publish.load_publish_config(CONFIG_DIR)
    assert publish.validate_publish_config(config, env.thresholds) == []
    assert config["publish_version"] == "publish_v1"
    comparison = config["champion_comparison"]
    assert set(comparison) == set(env.thresholds["metric_bounds"])
    assert comparison["unknown_skill_rate"]["direction"] == "lower_is_better"
    assert comparison["determinism_ok"]["direction"] == "must_be_true"
    assert comparison["determinism_ok"]["tolerance"] == 0
    for metric in (
        "recall_at_10",
        "precision_at_5",
        "mrr",
        "ndcg_at_10",
        "skill_coverage",
        "abstention_accuracy",
    ):
        assert comparison[metric]["direction"] == "higher_is_better"
        assert comparison[metric]["tolerance"] == 0.01
    assert features.scan_forbidden_content(config) == []


def test_meta_publish_config_rejects_bad_direction_tolerance_and_extra_keys(env):
    bad_direction = copy.deepcopy(env.publish_config)
    bad_direction["champion_comparison"]["unknown_skill_rate"]["direction"] = "higher_is_better"
    errors = publish.validate_publish_config(bad_direction, env.thresholds)
    assert any("unknown_skill_rate" in error and "lower_is_better" in error for error in errors)

    bad_tolerance = copy.deepcopy(env.publish_config)
    bad_tolerance["champion_comparison"]["recall_at_10"]["tolerance"] = -0.1
    errors = publish.validate_publish_config(bad_tolerance, env.thresholds)
    assert any("tolerance" in error for error in errors)

    bad_version = copy.deepcopy(env.publish_config)
    bad_version["publish_version"] = "publish_v2"
    assert publish.validate_publish_config(bad_version, env.thresholds)

    extra_metric = copy.deepcopy(env.publish_config)
    extra_metric["champion_comparison"]["artifact_size_bytes"] = {
        "direction": "higher_is_better",
        "tolerance": 0.01,
    }
    errors = publish.validate_publish_config(extra_metric, env.thresholds)
    assert any("artifact_size_bytes" in error for error in errors)


def test_gate_passes_without_champion_and_rejects_threshold_failures(env):
    decision = publish.assess_gate(
        BASELINE_METRICS,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-01c10dc8",
    )
    assert decision.passed is True
    assert decision.gate_status == "promoted"
    assert decision.threshold_failures == ()
    assert decision.regressions == ()
    assert decision.champion_version is None

    low_recall = dict(BASELINE_METRICS)
    low_recall["recall_at_10"] = 0.5
    failed = publish.assess_gate(
        low_recall,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-01c10dc8",
    )
    assert failed.passed is False
    assert failed.gate_status == "rejected"
    assert any("recall_at_10" in failure for failure in failed.threshold_failures)

    not_deterministic = dict(BASELINE_METRICS)
    not_deterministic["determinism_ok"] = False
    failed_det = publish.assess_gate(
        not_deterministic,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-01c10dc8",
    )
    assert failed_det.passed is False
    assert any("determinism_ok" in failure for failure in failed_det.threshold_failures)


def test_gate_champion_tolerance_rules_and_inclusive_boundary(env):
    champion = _champion()

    within = dict(BASELINE_METRICS)
    within["recall_at_10"] = 0.98
    decision = publish.assess_gate(
        within,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-00000001",
        champion=champion,
    )
    assert decision.passed is True
    assert decision.champion_version == champion.version
    assert "recall_at_10" in decision.compared_metrics

    boundary = dict(BASELINE_METRICS)
    boundary["recall_at_10"] = 0.983333 - 0.01
    decision_boundary = publish.assess_gate(
        boundary,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-00000001",
        champion=champion,
    )
    assert decision_boundary.passed is True

    worse = dict(BASELINE_METRICS)
    worse["recall_at_10"] = 0.983333 - 0.02
    rejected = publish.assess_gate(
        worse,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-00000001",
        champion=champion,
    )
    assert rejected.passed is False
    assert rejected.gate_status == "rejected"
    assert any("recall_at_10" in item for item in rejected.regressions)

    better = dict(BASELINE_METRICS)
    better["recall_at_10"] = 0.99
    better["unknown_skill_rate"] = 0.01
    accepted = publish.assess_gate(
        better,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-00000001",
        champion=champion,
    )
    assert accepted.passed is True

    worse_unknown = dict(BASELINE_METRICS)
    worse_unknown["unknown_skill_rate"] = 0.036364 + 0.02
    rejected_unknown = publish.assess_gate(
        worse_unknown,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-00000001",
        champion=champion,
    )
    assert rejected_unknown.passed is False
    assert any("unknown_skill_rate" in item for item in rejected_unknown.regressions)


def test_gate_determinism_is_mandatory_and_champion_missing_metric_is_not_regression(env):
    champion_without_determinism = _champion()
    assert "determinism_ok" not in champion_without_determinism.metrics
    decision = publish.assess_gate(
        BASELINE_METRICS,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-00000001",
        champion=champion_without_determinism,
    )
    assert decision.passed is True
    assert "determinism_ok" not in decision.compared_metrics

    false_determinism = dict(BASELINE_METRICS)
    false_determinism["determinism_ok"] = False
    rejected = publish.assess_gate(
        false_determinism,
        env.thresholds,
        env.publish_config,
        candidate_version="v20261216-00000001",
        champion=champion_without_determinism,
    )
    assert rejected.passed is False
    assert any("determinism_ok" in item for item in rejected.threshold_failures)


# --- Paths, meta and publication contract ----------------------------------
def test_version_and_meta_paths_follow_contract_config(env):
    config = env.contract_config
    version = "v20261216-01c10dc8"
    assert (
        publish.versioned_artifact_path(config, version)
        == f"gold/recommender_model/{version}/recommender.json"
    )
    assert (
        publish.versioned_meta_path(config, version)
        == f"gold/recommender_model/{version}/meta.json"
    )
    assert (
        publish.public_artifact_path(config, EXPORT_PREFIX)
        == "gold/web_export_dev/recommender.json"
    )
    assert publish.latest_path(config) == "gold/recommender_model/latest.json"
    for bad_prefix in ("", "/abs/path", "../escape", "gold/../web_export", "a\\b", "a:b"):
        with pytest.raises(publish.PublishError):
            publish.public_artifact_path(config, bad_prefix)
    with pytest.raises(publish.PublishError):
        publish.versioned_artifact_path(config, "not-a-version")


def test_meta_json_has_contract_hashes_freshness_and_latest_pointer(env, result, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    outcome = publish.publish_versioned(
        result,
        storage=storage,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        previous_version=None,
        today=TODAY,
    )
    assert outcome.version_created is True
    assert outcome.public_updated is True
    assert outcome.latest_updated is True
    artifact_bytes = storage.read_bytes(outcome.versioned_artifact_path)
    meta_bytes = storage.read_bytes(outcome.versioned_meta_path)
    artifact = contract.loads_strict(artifact_bytes.decode("utf-8"))
    meta = contract.loads_strict(meta_bytes.decode("utf-8"))
    latest = contract.loads_strict(
        storage.read_bytes(outcome.latest_path).decode("utf-8")
    )
    assert contract.validate_artifact(
        artifact, env.contract_config, raw_bytes=artifact_bytes, today=TODAY
    ) == []
    assert contract.validate_pair(
        artifact, meta, artifact_bytes, env.contract_config, today=TODAY
    ) == []
    assert contract.validate_meta(
        meta, env.contract_config, today=TODAY, raw_bytes=meta_bytes
    ) == []
    assert schema.validate_model_artifact_meta(meta) == []
    assert publish.validate_latest_pointer(latest, env.contract_config) == []
    assert features.scan_forbidden_content(artifact) == []
    assert features.scan_forbidden_content(meta) == []
    assert features.scan_forbidden_content(latest) == []

    expected_meta_keys = set(env.contract_config["meta_required"]) | {"previous_version"}
    assert set(meta) == expected_meta_keys
    assert meta["schema_version"] == result.artifact["schema_version"]
    assert meta["model_version"] == result.model_version
    assert meta["data_date"] == TRAIN_DATA_DATE
    assert meta["trained_at"] == TRAINED_AT
    assert meta["git_commit"] == TRAIN_COMMIT
    assert meta["taxonomy_version"] == result.artifact["taxonomy_version"]
    assert meta["ranking_version"] == result.artifact["ranking_version"]
    assert meta["thresholds_version"] == result.artifact["thresholds_version"]
    assert meta["embedding_dim"] == result.artifact["embedding_dim"]
    assert meta["seed"] == result.artifact["seed"]
    assert meta["gate_status"] == "promoted"
    assert meta["previous_version"] is None
    assert meta["content_sha256"] == artifact["content_sha256"]
    assert meta["artifact_sha256"] == hashlib.sha256(artifact_bytes).hexdigest()
    assert meta["size_bytes"] == len(artifact_bytes)
    assert meta["size_bytes"] <= env.contract_config["limits"]["artifact_max_bytes"]
    expected_metrics = {
        key: value
        for key, value in result.report["metrics"].items()
        if key != "determinism_ok"
    }
    assert meta["metrics"] == expected_metrics
    assert all(isinstance(value, (int, float)) for value in meta["metrics"].values())
    assert artifact["gate_status"] == "promoted"
    assert latest == {
        "schema_version": meta["schema_version"],
        "model_version": meta["model_version"],
        "gate_status": "promoted",
        "content_sha256": meta["content_sha256"],
        "artifact_sha256": meta["artifact_sha256"],
        "size_bytes": meta["size_bytes"],
        "data_date": meta["data_date"],
        "trained_at": meta["trained_at"],
        "git_commit": meta["git_commit"],
        "taxonomy_version": meta["taxonomy_version"],
        "ranking_version": meta["ranking_version"],
        "thresholds_version": meta["thresholds_version"],
    }
    files = _file_map(tmp_path)
    assert set(files) == {
        f"gold/recommender_model/{result.model_version}/recommender.json",
        f"gold/recommender_model/{result.model_version}/meta.json",
        "gold/recommender_model/latest.json",
        "gold/web_export_dev/recommender.json",
    }
    assert files["gold/web_export_dev/recommender.json"] == artifact_bytes
    assert "gold/web_export_dev/meta.json" not in files
    assert files[f"gold/recommender_model/{result.model_version}/meta.json"] == meta_bytes


def test_meta_published_artifact_recomputes_content_hash_but_keeps_version(result):
    published_artifact, published_bytes = publish.build_published_artifact(
        result, contract.load_config(PACKAGE_DIR), today=TODAY
    )
    assert result.artifact["gate_status"] == "challenger"
    assert published_artifact["gate_status"] == "promoted"
    assert published_artifact["model_version"] == result.model_version
    assert published_artifact["content_sha256"] != result.content_sha256
    assert published_artifact["content_sha256"] == contract.content_hash(published_artifact)
    assert published_bytes == contract.canonical_json_bytes(published_artifact)
    assert result.artifact["content_sha256"] == result.content_sha256


def test_idempotent_first_and_second_build_keep_single_version(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    hook_calls = []
    hook = lambda model_name, version: hook_calls.append((model_name, version))
    first = _call_build(env, storage, result_obj=env.result, promote_champion=hook)
    assert first.status == "published"
    assert first.gate_status == "promoted"
    assert first.champion_promoted is True
    assert first.publication["version_created"] is True
    files_first = _file_map(tmp_path)
    assert len([name for name in files_first if name.endswith("/recommender.json") and "recommender_model/" in name]) == 1

    second = _call_build(env, storage, result_obj=env.result, promote_champion=hook)
    assert second.status == "published"
    assert second.gate_status == "promoted"
    assert second.publication["version_created"] is False
    assert second.publication["public_updated"] is False
    assert second.publication["latest_updated"] is False
    assert second.publication["previous_version"] is None
    assert _file_map(tmp_path) == files_first
    assert len(hook_calls) == 2
    assert hook_calls[0] == hook_calls[1]

    different_trained_at = _published_artifact(env.result, trained_at="2026-12-16T09:00:00Z")
    third = _call_build(env, storage, result_obj=different_trained_at, promote_champion=hook)
    assert third.status == "published"
    assert third.publication["version_created"] is False
    assert third.publication["public_updated"] is False
    assert third.publication["latest_updated"] is False
    assert _file_map(tmp_path) == files_first
    meta = contract.loads_strict(
        storage.read_bytes(third.publication["versioned_meta_path"]).decode("utf-8")
    )
    assert meta["trained_at"] == TRAINED_AT


def test_idempotent_version_rejects_different_content_without_overwrite(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(tmp_path)
    conflicting = _published_artifact(env.result, ranking_bm25=0.5)
    assert conflicting.model_version == env.result.model_version
    assert conflicting.content_sha256 != env.result.content_sha256
    with pytest.raises(publish.PublicationConflictError):
        publish.publish_versioned(
            conflicting,
            storage=storage,
            config=env.contract_config,
            export_prefix=EXPORT_PREFIX,
            today=TODAY,
        )
    outcome = _call_build(env, storage, result_obj=conflicting)
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert "contenido distinto" in outcome.reason
    assert _file_map(tmp_path) == files_before


def test_version_idempotent_rejects_tampered_existing_meta_metrics(env, result, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    outcome = publish.publish_versioned(
        result,
        storage=storage,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        today=TODAY,
    )
    meta_path = tmp_path / outcome.versioned_meta_path
    meta = contract.loads_strict(meta_path.read_text(encoding="utf-8"))
    meta["metrics"]["recall_at_10"] = 999.0
    meta_path.write_bytes(contract.canonical_json_bytes(meta))
    with pytest.raises(publish.PublicationConflictError) as direct_error:
        publish.publish_versioned(
            result,
            storage=storage,
            config=env.contract_config,
            export_prefix=EXPORT_PREFIX,
            today=TODAY,
        )
    assert "gate_metrics" in str(direct_error.value)
    latest_rel = publish.latest_path(env.contract_config)
    (tmp_path / latest_rel).unlink()
    files_before = _file_map(tmp_path)
    assert latest_rel not in files_before
    tracker = _FakeTracker()
    hook_calls = []
    failed = _call_build(
        env,
        storage,
        result_obj=result,
        tracker=tracker,
        promote_champion=lambda model_name, version: hook_calls.append((model_name, version)),
    )
    assert failed.status == "degraded"
    assert failed.publication is None
    assert failed.champion_version is None
    assert "gate_metrics" in failed.reason
    assert len(tracker.calls) == 1
    assert hook_calls == []
    assert _file_map(tmp_path) == files_before
    assert not (tmp_path / latest_rel).exists()


def test_version_incomplete_existing_publication_fails_soft_without_overwrite(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    meta_rel = first.publication["versioned_meta_path"]
    (tmp_path / meta_rel).unlink()
    artifact_rel = first.publication["versioned_artifact_path"]
    artifact_before = (tmp_path / artifact_rel).read_bytes()
    outcome = _call_build(env, storage, result_obj=env.result)
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert "incompleta" in outcome.reason
    assert (tmp_path / artifact_rel).read_bytes() == artifact_before
    assert not (tmp_path / meta_rel).exists()


# --- Gate decisions on publication -----------------------------------------
def test_gate_rejected_keeps_champion_and_does_not_publish(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    publish_first = _call_build(env, storage, result_obj=env.result)
    assert publish_first.status == "published"
    files_before = _file_map(tmp_path)
    hook_calls = []
    tracker = _FakeTracker(registry_version="2")
    worse_result = _with_metrics(
        _published_artifact(env.result, model_version=SECOND_VERSION),
        recall_at_10=0.90,
    )
    outcome = _call_build(
        env,
        storage,
        result_obj=worse_result,
        tracker=tracker,
        promote_champion=lambda model_name, version: hook_calls.append((model_name, version)),
    )
    assert outcome.status == "rejected"
    assert outcome.gate_status == "rejected"
    assert outcome.model_version == SECOND_VERSION
    assert outcome.publication is None
    assert outcome.champion_version == env.result.model_version
    assert outcome.champion_promoted is False
    assert "gate rechazado" in outcome.reason
    assert outcome.decision["gate_status"] == "rejected"
    assert any("recall_at_10" in item for item in outcome.decision["regressions"])
    assert hook_calls == []
    assert len(tracker.calls) == 1
    assert _file_map(tmp_path) == files_before
    assert not (tmp_path / f"gold/recommender_model/{SECOND_VERSION}").exists()


def test_gate_rejected_without_champion_publishes_nothing(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    worse = _with_metrics(env.result, precision_at_5=0.05)
    outcome = _call_build(env, storage, result_obj=worse)
    assert outcome.status == "rejected"
    assert outcome.gate_status == "rejected"
    assert outcome.champion_version is None
    assert outcome.publication is None
    assert any("precision_at_5" in item for item in outcome.decision["threshold_failures"])
    assert _file_map(tmp_path) == {}


def test_gate_rejected_long_reason_decision_keeps_clipped_reason(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    worse = _with_metrics(
        env.result,
        mrr=0.5,
        ndcg_at_10=0.5,
        precision_at_5=0.05,
        recall_at_10=0.5,
    )
    outcome = _call_build(env, storage, result_obj=worse)
    assert outcome.status == "rejected"
    assert len(outcome.reason) > 120
    assert outcome.decision["reason"].startswith("gate rechazado:")
    assert outcome.decision["reason"] != "motivo saneado por contenido no permitido"
    assert len(outcome.decision["reason"]) <= 120
    assert len(outcome.decision["threshold_failures"]) == 4
    assert features.scan_forbidden_content(outcome.decision) == []
    assert _file_map(tmp_path) == {}


# --- Fail-soft containment -------------------------------------------------
def test_fail_soft_training_failure_preserves_champion_and_sanitizes_reason(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(tmp_path)
    marker = "SYNTHETIC_SECRET_MARKER /Users/synthetic/private token=abcd"

    def failing_trainer(*args, **kwargs):
        raise RuntimeError(marker)

    outcome = _call_build(env, storage, trainer=failing_trainer)
    assert outcome.status == "degraded"
    assert outcome.gate_status is None
    assert outcome.publication is None
    assert outcome.champion_version == env.result.model_version
    assert outcome.champion_promoted is False
    assert "entrenamiento" in outcome.reason
    assert "RuntimeError" in outcome.reason
    assert "SYNTHETIC_SECRET_MARKER" not in outcome.reason
    assert "/Users/" not in outcome.reason
    assert "token=" not in outcome.reason
    assert "\n" not in outcome.reason
    assert outcome.decision["status"] == "degraded"
    assert features.scan_forbidden_content(outcome.decision) == []
    assert _file_map(tmp_path) == files_before


def test_fail_soft_incoherent_metrics_result_preserves_champion(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(tmp_path)
    incoherent = dataclasses.replace(
        env.result,
        metrics=dict(env.result.metrics, recall_at_10=1.0),
    )
    assert incoherent.metrics["recall_at_10"] != incoherent.report["metrics"]["recall_at_10"]
    with pytest.raises(publish.PublishError):
        publish.publish_versioned(
            incoherent,
            storage=storage,
            config=env.contract_config,
            export_prefix=EXPORT_PREFIX,
            today=TODAY,
        )
    tracker = _FakeTracker()
    hook_calls = []
    outcome = _call_build(
        env,
        storage,
        result_obj=incoherent,
        tracker=tracker,
        promote_champion=lambda model_name, version: hook_calls.append((model_name, version)),
    )
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert outcome.champion_version == env.result.model_version
    assert "metrics" in outcome.reason
    assert "informe" in outcome.reason
    assert tracker.calls == []
    assert hook_calls == []
    assert _file_map(tmp_path) == files_before


def test_fail_soft_incoherent_gate_metrics_result_preserves_champion(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(tmp_path)
    incoherent = _published_artifact(env.result, gate_metrics_patch={"mrr": 0.5})
    assert incoherent.artifact["gate_metrics"]["mrr"] != incoherent.report["metrics"]["mrr"]
    with pytest.raises(publish.PublishError):
        publish.publish_versioned(
            incoherent,
            storage=storage,
            config=env.contract_config,
            export_prefix=EXPORT_PREFIX,
            today=TODAY,
        )
    tracker = _FakeTracker()
    hook_calls = []
    outcome = _call_build(
        env,
        storage,
        result_obj=incoherent,
        tracker=tracker,
        promote_champion=lambda model_name, version: hook_calls.append((model_name, version)),
    )
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert outcome.champion_version == env.result.model_version
    assert "gate_metrics" in outcome.reason
    assert tracker.calls == []
    assert hook_calls == []
    assert _file_map(tmp_path) == files_before


def test_fail_soft_tracking_failure_preserves_champion_and_no_publication(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(tmp_path)
    tracker = _FakeTracker(fail=True)
    outcome = _call_build(env, storage, result_obj=env.result, tracker=tracker)
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert outcome.champion_version == env.result.model_version
    assert "MLflow" in outcome.reason
    assert "SYNTHETIC_CREDENTIAL_MARKER" not in outcome.reason
    assert "/Users/" not in outcome.reason
    assert features.scan_forbidden_content(outcome.decision) == []
    assert _file_map(tmp_path) == files_before
    assert len(tracker.calls) == 1


def test_fail_soft_local_fallback_backend_is_rejected_without_publication(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    tracker = _FakeTracker(backend="local_fallback")
    outcome = _call_build(env, storage, result_obj=env.result, tracker=tracker)
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert outcome.champion_promoted is False
    assert "respaldo local" in outcome.reason
    assert _file_map(tmp_path) == {}


def test_fail_soft_gate_config_error_degrades_before_training(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(tmp_path)
    called = []

    def spy_trainer(*args, **kwargs):
        called.append(True)
        return env.result

    bad_config = copy.deepcopy(env.publish_config)
    bad_config["champion_comparison"]["recall_at_10"]["direction"] = "lower_is_better"
    outcome = _call_build(
        env,
        storage,
        publish_config=bad_config,
        trainer=spy_trainer,
    )
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert "configuración de publicación inválida" in outcome.reason
    assert called == []
    assert _file_map(tmp_path) == files_before


def test_fail_soft_storage_write_failure_preserves_champion(env, tmp_path):
    base_root = tmp_path / "base"
    storage = publish.FileSystemPublicationStorage(base_root)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(base_root)

    class FailingStorage:
        def __init__(self, delegate):
            self.delegate = delegate

        def exists(self, path):
            return self.delegate.exists(path)

        def read_bytes(self, path):
            return self.delegate.read_bytes(path)

        def write_bytes(self, path, data):
            raise publish.StorageError("escritura simulada fallida")

    candidate = _published_artifact(env.result, model_version=SECOND_VERSION)
    outcome = _call_build(env, FailingStorage(storage), result_obj=candidate)
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert outcome.champion_version == env.result.model_version
    assert "escritura simulada fallida" in outcome.reason
    assert str(tmp_path) not in json.dumps(outcome.to_dict(), ensure_ascii=False)
    assert _file_map(base_root) == files_before


def test_fail_soft_champion_promotion_hook_failure_reports_degraded(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    marker = "SYNTHETIC_PROMOTION_SECRET /home/user/key"

    def failing_hook(model_name, version):
        raise RuntimeError(marker)

    outcome = _call_build(env, storage, result_obj=env.result, promote_champion=failing_hook)
    assert outcome.status == "degraded"
    assert outcome.gate_status == "promoted"
    assert outcome.champion_promoted is False
    assert outcome.publication is not None
    assert outcome.publication["version_created"] is True
    assert "promoción" in outcome.reason
    assert "SYNTHETIC_PROMOTION_SECRET" not in outcome.reason
    assert "/home/user/" not in outcome.reason
    assert outcome.decision["promotion_error"] == outcome.reason
    champion = publish.load_champion_from_storage(
        storage, env.contract_config, today=TODAY
    )
    assert champion is not None
    assert champion.version == env.result.model_version


def test_fail_soft_future_data_date_with_injected_clock_preserves_champion(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    files_before = _file_map(tmp_path)
    future = _with_data_date(env.result, "2099-12-31", "v20991231-01c10dc8")
    hook_calls = []
    tracker = _FakeTracker()
    outcome = _call_build(
        env,
        storage,
        result_obj=future,
        today=None,
        clock=lambda: "2026-12-27",
        tracker=tracker,
        promote_champion=lambda model_name, version: hook_calls.append((model_name, version)),
    )
    assert outcome.status == "degraded"
    assert outcome.gate_status is None
    assert outcome.publication is None
    assert "data_date" in outcome.reason
    assert len(tracker.calls) == 1
    assert hook_calls == []
    assert _file_map(tmp_path) == files_before
    champion = publish.load_champion_from_storage(
        storage, env.contract_config, today=TODAY
    )
    assert champion is not None
    assert champion.version == env.result.model_version


def test_fail_soft_champion_resolution_error_blocks_publication(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    first = _call_build(env, storage, result_obj=env.result)
    assert first.status == "published"
    latest_rel = first.publication["latest_path"]
    latest_bytes = storage.read_bytes(latest_rel)
    pointer = contract.loads_strict(latest_bytes.decode("utf-8"))
    pointer["content_sha256"] = "0" * 64
    storage.write_bytes(latest_rel, contract.canonical_json_bytes(pointer))
    files_before = _file_map(tmp_path)
    called = []

    def spy_trainer(*args, **kwargs):
        called.append(True)
        return env.result

    outcome = _call_build(env, storage, trainer=spy_trainer)
    assert outcome.status == "degraded"
    assert outcome.publication is None
    assert "latest" in outcome.reason or "campeón" in outcome.reason
    assert called == []
    assert _file_map(tmp_path) == files_before


# --- Champion resolution (INFO-2) ------------------------------------------
def test_champion_resolution_from_storage_validates_version_and_hashes(env, result, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path / "valid")
    outcome = publish.publish_versioned(
        result,
        storage=storage,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        today=TODAY,
    )
    champion = publish.load_champion_from_storage(
        storage, env.contract_config, today=TODAY
    )
    assert champion is not None
    assert champion.version == result.model_version
    assert champion.content_sha256 == outcome.content_sha256
    assert champion.artifact_sha256 == outcome.artifact_sha256
    assert champion.size_bytes == outcome.size_bytes
    assert champion.metrics == {
        key: value
        for key, value in result.report["metrics"].items()
        if key != "determinism_ok"
    }

    missing_storage = publish.FileSystemPublicationStorage(tmp_path / "empty")
    assert publish.load_champion_from_storage(missing_storage, env.contract_config) is None

    missing_version = publish.FileSystemPublicationStorage(tmp_path / "missing_version")
    publish.publish_versioned(
        result,
        storage=missing_version,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        today=TODAY,
    )
    pointer_rel = publish.latest_path(env.contract_config)
    pointer = contract.loads_strict(
        missing_version.read_bytes(pointer_rel).decode("utf-8")
    )
    pointer["model_version"] = "v20261216-ffffffff"
    missing_version.write_bytes(pointer_rel, contract.canonical_json_bytes(pointer))
    with pytest.raises(publish.ChampionError):
        publish.load_champion_from_storage(missing_version, env.contract_config)

    tampered_artifact = publish.FileSystemPublicationStorage(tmp_path / "tampered_artifact")
    tampered_outcome = publish.publish_versioned(
        result,
        storage=tampered_artifact,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        today=TODAY,
    )
    original = tampered_artifact.read_bytes(tampered_outcome.versioned_artifact_path)
    tampered_artifact.write_bytes(
        tampered_outcome.versioned_artifact_path, original + b" "
    )
    with pytest.raises(publish.ChampionError):
        publish.load_champion_from_storage(tampered_artifact, env.contract_config)

    tampered_meta = publish.FileSystemPublicationStorage(tmp_path / "tampered_meta")
    tampered_meta_outcome = publish.publish_versioned(
        result,
        storage=tampered_meta,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        today=TODAY,
    )
    meta = contract.loads_strict(
        tampered_meta.read_bytes(tampered_meta_outcome.versioned_meta_path).decode("utf-8")
    )
    meta["artifact_sha256"] = "f" * 64
    tampered_meta.write_bytes(
        tampered_meta_outcome.versioned_meta_path, contract.canonical_json_bytes(meta)
    )
    with pytest.raises(publish.ChampionError):
        publish.load_champion_from_storage(tampered_meta, env.contract_config)


def test_meta_champion_resolution_rejects_tampered_metrics(env, result, tmp_path):
    tampered_metrics = publish.FileSystemPublicationStorage(tmp_path / "tampered_metrics")
    tampered_metrics_outcome = publish.publish_versioned(
        result,
        storage=tampered_metrics,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        today=TODAY,
    )
    metrics_meta = contract.loads_strict(
        tampered_metrics.read_bytes(tampered_metrics_outcome.versioned_meta_path).decode("utf-8")
    )
    metrics_meta["metrics"]["recall_at_10"] = 999.0
    tampered_metrics.write_bytes(
        tampered_metrics_outcome.versioned_meta_path,
        contract.canonical_json_bytes(metrics_meta),
    )
    with pytest.raises(publish.ChampionError) as metrics_error:
        publish.load_champion_from_storage(
            tampered_metrics, env.contract_config, today=TODAY
        )
    assert "gate_metrics" in str(metrics_error.value)
    files_before = _file_map(tmp_path / "tampered_metrics")
    called = []

    def spy_trainer(*args, **kwargs):
        called.append(True)
        return env.result

    failed = _call_build(env, tampered_metrics, trainer=spy_trainer)
    assert failed.status == "degraded"
    assert failed.publication is None
    assert "gate_metrics" in failed.reason
    assert called == []
    assert _file_map(tmp_path / "tampered_metrics") == files_before


def test_champion_resolution_from_local_registry_validates_alias_version_artifact(
    env, result, tmp_path
):
    model_name = mlflow_tracking.registered_model_name("job_offers_dev")
    registry = mlflow_tracking.LocalArtifactRegistry(tmp_path / "registry_valid")
    published = registry.publish(result, model_name=model_name, alias="challenger")
    assert published.version == result.model_version
    champion = publish.load_champion_from_local_registry(
        registry,
        model_name,
        env.contract_config,
        alias="challenger",
        today=TODAY,
    )
    assert champion.version == result.model_version
    assert champion.artifact["model_version"] == result.model_version
    assert champion.artifact_sha256 == published.manifest["artifact_sha256"]
    assert champion.size_bytes == published.manifest["size_bytes"]
    assert champion.source == "local_alias"

    corrupt_registry = mlflow_tracking.LocalArtifactRegistry(tmp_path / "registry_corrupt")
    corrupt_published = corrupt_registry.publish(
        result, model_name=model_name, alias="challenger"
    )
    artifact_path = (
        tmp_path
        / "registry_corrupt"
        / "models"
        / model_name
        / corrupt_published.version
        / "recommender.json"
    )
    artifact_path.write_bytes(artifact_path.read_bytes() + b" ")
    with pytest.raises(publish.ChampionError):
        publish.load_champion_from_local_registry(
            corrupt_registry,
            model_name,
            env.contract_config,
            alias="challenger",
            today=TODAY,
        )

    missing_registry = mlflow_tracking.LocalArtifactRegistry(tmp_path / "registry_missing")
    missing_published = missing_registry.publish(
        result, model_name=model_name, alias="challenger"
    )
    (tmp_path / "registry_missing" / "models" / model_name / missing_published.version / "recommender.json").unlink()
    with pytest.raises(publish.ChampionError):
        publish.load_champion_from_local_registry(
            missing_registry,
            model_name,
            env.contract_config,
            alias="challenger",
            today=TODAY,
        )


def test_version_local_champion_rejects_tampered_manifest_metrics(
    env, result, tmp_path
):
    model_name = mlflow_tracking.registered_model_name("job_offers_dev")
    registry = mlflow_tracking.LocalArtifactRegistry(tmp_path / "registry_tampered_metrics")
    published = registry.publish(result, model_name=model_name, alias="challenger")
    manifest_path = (
        tmp_path
        / "registry_tampered_metrics"
        / "models"
        / model_name
        / published.version
        / "manifest.json"
    )
    manifest = contract.loads_strict(manifest_path.read_text(encoding="utf-8"))
    manifest["metrics"]["recall_at_10"] = 0.0
    manifest_path.write_bytes(contract.canonical_json_bytes(manifest))
    with pytest.raises(publish.ChampionError) as manifest_error:
        publish.load_champion_from_local_registry(
            registry,
            model_name,
            env.contract_config,
            alias="challenger",
            today=TODAY,
        )
    assert "gate_metrics" in str(manifest_error.value)


def test_version_default_freshness_rejects_future_data_date(env, result, tmp_path):
    future = _with_data_date(result, "2099-12-31", "v20991231-01c10dc8")
    storage = publish.FileSystemPublicationStorage(tmp_path / "future")
    with pytest.raises(publish.PublishError) as future_error:
        publish.publish_versioned(
            future,
            storage=storage,
            config=env.contract_config,
            export_prefix=EXPORT_PREFIX,
            today=None,
        )
    assert "data_date" in str(future_error.value)
    assert _file_map(tmp_path / "future") == {}

    with pytest.raises(publish.PublishError):
        publish.build_published_artifact(
            future, env.contract_config, clock=lambda: "2026-12-27"
        )

    clock_storage = publish.FileSystemPublicationStorage(tmp_path / "clock")
    with pytest.raises(publish.PublishError):
        publish.publish_versioned(
            result,
            storage=clock_storage,
            config=env.contract_config,
            export_prefix=EXPORT_PREFIX,
            today=None,
            clock=lambda: "2026-12-01",
        )
    assert _file_map(tmp_path / "clock") == {}

    champion_storage = publish.FileSystemPublicationStorage(tmp_path / "champion")
    publish.publish_versioned(
        result,
        storage=champion_storage,
        config=env.contract_config,
        export_prefix=EXPORT_PREFIX,
        today=TODAY,
    )
    with pytest.raises(publish.ChampionError):
        publish.load_champion_from_storage(
            champion_storage,
            env.contract_config,
            today=None,
            clock=lambda: "2026-12-01",
        )
    loaded = publish.load_champion_from_storage(
        champion_storage,
        env.contract_config,
        today=None,
        clock=lambda: "2026-12-27",
    )
    assert loaded is not None
    assert loaded.version == result.model_version


def test_meta_wrapper_passes_utc_today_to_publication():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    code_text = "\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    )
    assert "now_dt = dt.datetime.now(dt.timezone.utc)" in code_text
    assert "today_value = now_dt.date().isoformat()" in code_text
    assert 'probe["today_utc"] = today_value' in code_text
    assert "today=today_value" in code_text
    assert code_text.count("today=today_value") >= 2
    assert "today=None" not in code_text
    assert "today=data_date" not in code_text


# --- Bundle task and no-network core ---------------------------------------
def test_bundle_task_wires_cv_recommender_after_gold_and_web_export():
    text = JOB_YML.read_text(encoding="utf-8")
    block_start = text.index("- task_key: Build_CV_Recommender")
    block_end = text.index("- task_key: Publish_Run_Summary")
    block = text[block_start:block_end]
    assert "job_cluster_key: tm-lens-job" in block
    assert "notebook_path: ${workspace.file_path}/databricks_notebooks/cv_recommender_build.ipynb" in block
    assert "timeout_seconds: 300" in block
    assert "run_if: ALL_SUCCESS" in block
    assert "sql_warehouse_id" not in block
    assert "sql_task" not in block
    depends = block[: block.index("notebook_task:")]
    assert "- task_key: Gold_Complete_Catalog" in depends
    assert "- task_key: Build_for_Web-Dashboard" in depends
    for parameter in (
        "catalog: ${var.catalog}",
        "storage_account: ${var.storage_account}",
        "container: ${var.container}",
        "export_prefix: ${var.export_prefix}",
        "git_commit: ${bundle.git.commit}",
    ):
        assert parameter in block
    summary_block = text[block_end:]
    assert "- task_key: Build_CV_Recommender" in summary_block
    assert "run_if: ALL_DONE" in summary_block
    assert "timeout_seconds: 1800" in text
    assert "value: 1500" in text
    assert "job_cluster_key: tm-lens-job" in text
    assert NOTEBOOK_PATH.is_file()


def test_bundle_task_notebook_fail_soft_contract_and_no_description_clean():
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    code_cells = [
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    ]
    code_text = "\n".join(code_cells)
    for widget in (
        'dbutils.widgets.text("catalog"',
        'dbutils.widgets.text("storage_account"',
        'dbutils.widgets.text("container"',
        'dbutils.widgets.text("export_prefix"',
    ):
        assert widget in code_text
    assert "dbutils.notebook.exit(json.dumps(summary" in code_text
    assert "try:" in code_cells[-1] and "except Exception as exc:" in code_cells[-1]
    assert "publish.build_and_publish(" in code_text
    assert "fallback_registry=None" in code_text
    assert "spark.sql(" not in code_text
    assert "%sql" not in code_text
    assert "description_clean" not in code_text
    assert "WorkModeBucket" in code_text
    assert "dim_skill_list" in code_text
    assert "fact_offer_skills" in code_text
    assert "fact_offers" in code_text
    assert "set_registered_model_alias" in code_text
    assert '"champion", str(registry_version)' in code_text


def test_core_gate_and_version_module_has_no_network_or_mlflow_imports():
    source = (PACKAGE_DIR / "publish.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_roots = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported_roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            imported_roots.add(module.split(".")[0])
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
    forbidden_modules = {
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
    assert imported_roots.isdisjoint(forbidden_modules)
    assert "mlflow" not in source.split("import", 1)[0]


def test_meta_artifacts_and_decision_have_no_secrets_pii_or_absolute_paths(env, tmp_path):
    storage = publish.FileSystemPublicationStorage(tmp_path)
    outcome = _call_build(env, storage, result_obj=env.result)
    assert outcome.status == "published"
    files = _file_map(tmp_path)
    root_text = str(tmp_path)
    for name, data in files.items():
        text = data.decode("utf-8")
        assert name.endswith((".json",))
        assert root_text not in text
        assert "/Users/" not in text
        assert not re.search(r"[A-Za-z]:\\\\", text)
        assert not re.search(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)
        assert "SharedAccessSignature" not in text
        assert "sig=" not in text
        for marker in FORBIDDEN_MARKERS:
            assert marker not in text
    outcome_text = json.dumps(outcome.to_dict(), ensure_ascii=False)
    assert root_text not in outcome_text
    assert "/Users/" not in outcome_text
    assert "SYNTHETIC INTERNAL TEXT" not in outcome_text
    assert outcome.decision["decided_at"] == "2026-12-27T10:00:00Z"
    assert features.scan_forbidden_content(outcome.decision) == []
    missing_storage = publish.FileSystemPublicationStorage(tmp_path / "nested")
    with pytest.raises(publish.StorageError) as error:
        missing_storage.read_bytes("gold/missing.json")
    assert root_text not in str(error.value)
    assert "gold/missing.json" in str(error.value)


def test_meta_evidence_has_no_secrets_or_absolute_paths_when_present():
    if not EVIDENCE_PATH.is_file():
        pytest.fail("falta la evidencia t07-publish.md")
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
