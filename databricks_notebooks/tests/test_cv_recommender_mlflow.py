"""Offline tests for reproducible training and MLflow tracking/registry (spec 017, T-06).

Standard library + pytest only; no network, Spark, MLflow or numpy requirement.
Every test name includes one of the official ``-k`` keywords in lowercase:
``log``, ``register``, ``version`` or ``lineage``.
"""
import ast
import builtins
import copy
import dataclasses
import datetime
import hashlib
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    cli,
    contract,
    evaluate,
    features,
    mlflow_tracking,
    schema,
    taxonomy,
    training,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
BANK_DIR = PACKAGE_DIR / "fixtures" / "synthetic_cvs"
ARTIFACT_FIXTURE = BANK_DIR / "artifact_fixture.json"
OFFERS_FIXTURE = PACKAGE_DIR / "fixtures" / "offers" / "synthetic_offers.json"
CONVERGENCE_PATH = REPO_ROOT / "specs" / "017-CV-Recommender" / "convergence.md"

TRAIN_DATA_DATE = "2026-12-16"
TRAIN_COMMIT = "1a2b3c4"
TRAINED_AT = "2026-12-16T02:30:00Z"
TODAY = datetime.date(2026, 12, 27)

# Deterministic metrics of the real retrieval+ranking evaluation (eval_v2) on
# the v1 fixture bank + fixture artifact (T-13).
# Default evaluation (bank.eval_splits = calibration + validation, never test).
EVAL_V2_METRICS = {
    "recall_at_10": 0.95,
    "precision_at_5": 0.42,
    "mrr": 1.0,
    "ndcg_at_10": 0.862836,
    "skill_coverage": 0.783505,
    "unknown_skill_rate": 0.029126,
    "abstention_accuracy": 1.0,
    "determinism_ok": True,
}
FORBIDDEN_TEXT = (
    "SYNTHETIC INTERNAL TEXT",
    "description_clean",
    "source_scraper",
    "company_name",
    "job_url",
)


@pytest.fixture(scope="module")
def tax():
    # The frozen v1 fixture bank/artifact regression anchors use v1 configs;
    # T-17 activates v2 by default (covered in eval/publish/CLI tests).
    return taxonomy.load_taxonomy(taxonomy_version="v1")


@pytest.fixture(scope="module")
def contract_config():
    return contract.load_config(PACKAGE_DIR)


@pytest.fixture(scope="module")
def features_config():
    return features.load_features_config(CONFIG_DIR, "v1")


@pytest.fixture(scope="module")
def thresholds_config():
    return evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1")


@pytest.fixture(scope="module")
def ranking_config():
    return training.load_ranking_config(CONFIG_DIR, "ranking_v1")


@pytest.fixture(scope="module")
def bank():
    return evaluate.load_bank(BANK_DIR)


@pytest.fixture(scope="module")
def offers():
    return json.loads(OFFERS_FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def fixture_artifact():
    return json.loads(ARTIFACT_FIXTURE.read_text(encoding="utf-8"))


def _train(
    *,
    offers,
    bank,
    tax,
    contract_config,
    features_config,
    thresholds_config,
    ranking_config,
    data_date=TRAIN_DATA_DATE,
    git_commit=TRAIN_COMMIT,
    trained_at=TRAINED_AT,
    today=TODAY,
    backend="pure",
):
    return training.train_candidate(
        offers,
        bank,
        tax,
        contract_config=contract_config,
        features_config=features_config,
        thresholds=thresholds_config,
        ranking_config=ranking_config,
        data_date=data_date,
        git_commit=git_commit,
        trained_at=trained_at,
        backend=backend,
        today=today,
    )


@pytest.fixture(scope="module")
def result(
    offers,
    bank,
    tax,
    contract_config,
    features_config,
    thresholds_config,
    ranking_config,
):
    return _train(
        offers=offers,
        bank=bank,
        tax=tax,
        contract_config=contract_config,
        features_config=features_config,
        thresholds_config=thresholds_config,
        ranking_config=ranking_config,
    )


def _module_level_import_modules(tree):
    """Collect imports executed at module import time (including try/if blocks)."""
    modules = set()
    stack = list(ast.iter_child_nodes(tree))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name)
            continue
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module:
                modules.add(module)
            for alias in node.names:
                name = f"{module}.{alias.name}" if module else alias.name
                modules.add(name)
            continue
        stack.extend(ast.iter_child_nodes(node))
    return modules


@pytest.fixture(scope="module")
def model_name():
    return mlflow_tracking.registered_model_name("job_offers_dev")


class RecordingClient:
    """Fake injectable tracking client recording every call offline."""

    def __init__(self, fail_at=None, error_message="synthetic failure"):
        self.calls = []
        self.fail_at = fail_at
        self.error_message = error_message
        self.run_id = "run-synthetic-0001"

    def _record(self, method, *args):
        self.calls.append((method, copy.deepcopy(args)))
        if self.fail_at == method:
            raise RuntimeError(self.error_message)

    def start_run(self, experiment_name):
        self._record("start_run", experiment_name)
        return self.run_id

    def log_params(self, run_id, params):
        self._record("log_params", run_id, dict(params))

    def log_metrics(self, run_id, metrics):
        self._record("log_metrics", run_id, dict(metrics))

    def log_artifacts(self, run_id, artifacts):
        self._record(
            "log_artifacts", run_id, {name: bytes(data) for name, data in artifacts.items()}
        )

    def register_model_version(self, model_name, run_id, artifact_path):
        self._record("register_model_version", model_name, run_id, artifact_path)
        return "7"

    def set_model_alias(self, model_name, alias, version):
        self._record("set_model_alias", model_name, alias, version)

    def end_run(self, run_id):
        self._record("end_run", run_id)


# --- Training candidate and evaluation -------------------------------------
def test_train_candidate_logs_valid_versioned_artifact_and_report(
    result, fixture_artifact, contract_config
):
    artifact = result.artifact
    assert (
        contract.validate_artifact(
            artifact,
            contract_config,
            raw_bytes=result.artifact_bytes,
            today=TODAY,
        )
        == []
    )
    assert features.scan_forbidden_content(artifact, contract_config) == []
    assert schema.validate_eval_report(result.report) == []
    assert set(schema.EVAL_REPORT_REQUIRED) <= set(result.report)
    assert set(result.report) <= set(schema.EVAL_REPORT_REQUIRED) | set(
        schema.EVAL_REPORT_OPTIONAL
    )
    assert result.report["evaluation_version"] == "eval_v2"
    assert "diagnostics" not in result.report
    assert "details" not in result.report
    # Default calibration+validation misses skill_coverage >= 0.80 honestly.
    assert result.report["passed"] is False
    assert result.report["failures"] == ["skill_coverage=0.783505 < mínimo 0.8"]
    assert result.report["model_version"] == result.model_version
    assert result.report["data_date"] == TRAIN_DATA_DATE
    assert schema.MODEL_VERSION_RE.fullmatch(result.model_version)
    assert result.model_version.startswith("v20261216-")
    assert artifact["model_version"] == result.model_version
    assert artifact["schema_version"] == schema.SCHEMA_VERSION == 1
    assert artifact["data_date"] == TRAIN_DATA_DATE
    assert artifact["trained_at"] == TRAINED_AT
    assert artifact["git_commit"] == TRAIN_COMMIT
    assert artifact["taxonomy_version"] == "v1"
    assert artifact["ranking_version"] == "ranking_v1"
    assert artifact["thresholds_version"] == "thresholds_v1"
    assert artifact["embedding_dim"] == 4
    assert artifact["seed"] == 42
    assert artifact["gate_status"] == "challenger"
    expected_model = copy.deepcopy(fixture_artifact["model"])
    # The fixture artifact now carries the v2 ranking version (T-16); the
    # training fixture still uses the v1 default config, and only the version
    # label differs (the numeric weights are identical).
    expected_model["ranking_weights"]["version"] = "ranking_v1"
    assert artifact["model"] == expected_model
    assert "features_version" not in artifact
    assert "features_version" not in artifact["model"]
    assert (
        artifact["content_sha256"]
        == contract.content_hash(artifact)
        == result.content_sha256
    )
    assert result.artifact_bytes == contract.canonical_json_bytes(artifact)
    assert result.report_bytes == contract.canonical_json_bytes(result.report)
    assert len(result.artifact_bytes) == result.artifact_size_bytes <= 2_097_152
    expected_gate = {
        key: value
        for key, value in result.report["metrics"].items()
        if key != "determinism_ok"
    }
    assert artifact["gate_metrics"] == expected_gate
    assert all(schema.is_number(value) for value in artifact["gate_metrics"].values())
    for key, value in EVAL_V2_METRICS.items():
        if key == "determinism_ok":
            assert result.report["metrics"][key] is True
        else:
            assert result.report["metrics"][key] == pytest.approx(value, abs=1e-6)
    assert result.params["model_version"] == result.model_version
    assert result.params["content_sha256"] == result.content_sha256


def test_train_candidate_version_determinism_byte_for_byte(
    result,
    offers,
    bank,
    tax,
    contract_config,
    features_config,
    thresholds_config,
    ranking_config,
):
    common = dict(
        bank=bank,
        tax=tax,
        contract_config=contract_config,
        features_config=features_config,
        thresholds_config=thresholds_config,
        ranking_config=ranking_config,
    )
    second = _train(offers=offers, **common)
    assert second.artifact_bytes == result.artifact_bytes
    assert second.report_bytes == result.report_bytes
    assert second.model_version == result.model_version
    assert second.content_sha256 == result.content_sha256
    assert second.params == result.params
    reversed_result = _train(offers=list(reversed(offers)), **common)
    assert reversed_result.artifact_bytes == result.artifact_bytes
    assert reversed_result.report_bytes == result.report_bytes
    assert reversed_result.model_version == result.model_version


def test_train_candidate_version_determinism_across_hash_seeds(
    result, offers, bank, tax, contract_config, features_config, thresholds_config, ranking_config
):
    script = (
        "import datetime, hashlib, json, sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from cv_recommender import contract, evaluate, features, taxonomy, training\n"
        "package = Path(sys.argv[2])\n"
        "offers = json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))\n"
        "tax = taxonomy.load_taxonomy(package / 'config', taxonomy_version='v1')\n"
        "cc = contract.load_config(package)\n"
        "fc = features.load_features_config(package / 'config', 'v1')\n"
        "th = evaluate.load_thresholds_config(package / 'config', 'thresholds_v1')\n"
        "rc = training.load_ranking_config(package / 'config', 'ranking_v1')\n"
        "bank = evaluate.load_bank(Path(sys.argv[4]))\n"
        "res = training.train_candidate(offers, bank, tax, contract_config=cc, "
        "features_config=fc, thresholds=th, ranking_config=rc, "
        "data_date='2026-12-16', git_commit='1a2b3c4', "
        "trained_at='2026-12-16T02:30:00Z', today=datetime.date(2026, 12, 27))\n"
        "print(json.dumps({'artifact': hashlib.sha256(res.artifact_bytes).hexdigest(), "
        "'report': hashlib.sha256(res.report_bytes).hexdigest(), "
        "'version': res.model_version, 'params': res.params}, sort_keys=True))\n"
    )
    outputs = []
    for seed in ("1", "987654321"):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = seed
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                str(NOTEBOOKS_DIR),
                str(PACKAGE_DIR),
                str(OFFERS_FIXTURE),
                str(BANK_DIR),
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
        )
        assert completed.returncode == 0, completed.stderr
        outputs.append(completed.stdout)
    assert outputs[0] == outputs[1]
    payload = json.loads(outputs[0])
    assert payload["artifact"] == hashlib.sha256(result.artifact_bytes).hexdigest()
    assert payload["report"] == hashlib.sha256(result.report_bytes).hexdigest()
    assert payload["version"] == result.model_version
    assert payload["params"] == result.params


def test_train_candidate_version_hash_rule_and_reacts_to_lineage_content(
    result,
    offers,
    bank,
    tax,
    contract_config,
    features_config,
    thresholds_config,
    ranking_config,
):
    documented_payload = {
        "schema_version": result.artifact["schema_version"],
        "data_date": result.artifact["data_date"],
        "git_commit": result.artifact["git_commit"],
        "taxonomy_version": result.artifact["taxonomy_version"],
        "features_version": result.lineage["features_version"],
        "ranking_version": result.artifact["ranking_version"],
        "thresholds_version": result.artifact["thresholds_version"],
        "embedding_dim": result.artifact["embedding_dim"],
        "seed": result.artifact["seed"],
        "backend": result.lineage["backend"],
        "bank_version": result.bank_version,
        "ranking_weights": result.artifact["model"]["ranking_weights"],
        "model": result.artifact["model"],
        "gate_metrics": result.artifact["gate_metrics"],
    }
    digest = hashlib.sha256(contract.canonical_json_bytes(documented_payload)).hexdigest()
    assert result.model_version == f"v20261216-{digest[:8]}"
    assert (
        training.compute_model_version(
            schema_version=result.artifact["schema_version"],
            data_date=result.artifact["data_date"],
            git_commit=result.artifact["git_commit"],
            taxonomy_version=result.artifact["taxonomy_version"],
            features_version=result.lineage["features_version"],
            ranking_version=result.artifact["ranking_version"],
            thresholds_version=result.artifact["thresholds_version"],
            embedding_dim=result.artifact["embedding_dim"],
            seed=result.artifact["seed"],
            backend=result.lineage["backend"],
            bank_version=result.bank_version,
            ranking_weights=result.artifact["model"]["ranking_weights"],
            model=result.artifact["model"],
            gate_metrics=result.artifact["gate_metrics"],
        )
        == result.model_version
    )
    common = dict(
        offers=offers,
        bank=bank,
        tax=tax,
        contract_config=contract_config,
        features_config=features_config,
        thresholds_config=thresholds_config,
        ranking_config=ranking_config,
    )
    retimed = _train(trained_at="2026-12-16T03:00:00Z", **common)
    assert retimed.model_version == result.model_version
    assert retimed.content_sha256 == result.content_sha256
    assert retimed.artifact_bytes != result.artifact_bytes
    assert retimed.report_bytes == result.report_bytes
    changed_commit = _train(git_commit="abcdef1", **common)
    assert changed_commit.model_version != result.model_version
    assert changed_commit.content_sha256 != result.content_sha256
    assert changed_commit.artifact["model"] == result.artifact["model"]
    changed_date = _train(
        data_date="2026-12-17",
        trained_at="2026-12-17T00:00:00Z",
        **common,
    )
    assert changed_date.model_version.startswith("v20261217-")
    assert changed_date.model_version != result.model_version
    changed_offers = copy.deepcopy(offers)
    changed_offers[0]["skills"] = [
        skill for skill in changed_offers[0]["skills"] if skill != "Spark"
    ]
    changed_model = _train(**{**common, "offers": changed_offers})
    assert changed_offers != offers
    assert changed_model.artifact["model"] != result.artifact["model"]
    assert changed_model.model_version != result.model_version


def test_train_candidate_lineage_trained_at_default_and_validation(
    result,
    offers,
    bank,
    tax,
    contract_config,
    features_config,
    thresholds_config,
    ranking_config,
):
    common = dict(
        offers=offers,
        bank=bank,
        tax=tax,
        contract_config=contract_config,
        features_config=features_config,
        thresholds_config=thresholds_config,
        ranking_config=ranking_config,
    )
    default = _train(trained_at=None, **common)
    assert default.artifact["trained_at"] == "2026-12-16T00:00:00Z"
    assert default.lineage["trained_at"] == "2026-12-16T00:00:00Z"
    assert default.model_version == result.model_version
    assert default.content_sha256 == result.content_sha256
    assert default.report_bytes == result.report_bytes
    assert result.lineage == {
        "schema_version": 1,
        "data_date": TRAIN_DATA_DATE,
        "trained_at": TRAINED_AT,
        "git_commit": TRAIN_COMMIT,
        "model_version": result.model_version,
        "content_sha256": result.content_sha256,
        "taxonomy_version": "v1",
        "features_version": "v1",
        "ranking_version": "ranking_v1",
        "thresholds_version": "thresholds_v1",
        "embedding_dim": 4,
        "seed": 42,
        "scale": 1000,
        "backend": "pure",
        "bank_version": "synthetic_cvs_v1",
        "k1": 1.5,
        "b": 0.75,
        "artifact_size_bytes": len(result.artifact_bytes),
    }
    assert set(result.params) == set(training.TRACKING_PARAM_KEYS)
    assert all(isinstance(value, str) for value in result.params.values())
    assert result.params["seed"] == "42"
    assert result.params["embedding_dim"] == "4"
    assert result.params["scale"] == "1000"
    assert result.params["backend"] == "pure"
    assert result.params["bank_version"] == "synthetic_cvs_v1"
    assert result.params["k1"] == "1.5"
    assert result.params["b"] == "0.75"
    with pytest.raises(training.TrainingError):
        _train(data_date="16-12-2026", **common)
    marker = "SYNTHETIC_LINEAGE_MARKER"
    with pytest.raises(training.TrainingError) as excinfo:
        _train(git_commit=marker, **common)
    assert marker not in str(excinfo.value)
    with pytest.raises(training.TrainingError):
        _train(trained_at="not-a-timestamp", **common)
    with pytest.raises(training.TrainingError):
        _train(today="not-a-date", **common)
    with pytest.raises(training.TrainingError):
        _train(data_date="2026-12-28", today=TODAY, **common)
    with pytest.raises(training.TrainingError):
        training.resolve_trained_at("2026-02-30")


def test_train_candidate_lineage_core_is_offline_without_disk_or_network(
    result,
    offers,
    bank,
    tax,
    contract_config,
    features_config,
    thresholds_config,
    ranking_config,
    monkeypatch,
):
    def blocked(*args, **kwargs):
        raise AssertionError("disk or network access attempted during training core")

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "open", blocked)
        patch.setattr(Path, "read_text", blocked)
        patch.setattr(Path, "write_text", blocked)
        patch.setattr(Path, "read_bytes", blocked)
        patch.setattr(Path, "write_bytes", blocked)
        patch.setattr(socket, "socket", blocked)
        fresh = _train(
            offers=offers,
            bank=bank,
            tax=tax,
            contract_config=contract_config,
            features_config=features_config,
            thresholds_config=thresholds_config,
            ranking_config=ranking_config,
        )
    assert fresh.artifact_bytes == result.artifact_bytes
    assert fresh.report_bytes == result.report_bytes


def test_ranking_config_version_validation(ranking_config, tmp_path):
    ranking_v2 = training.load_ranking_config(CONFIG_DIR, "ranking_v2")
    assert training.validate_ranking_config(ranking_config) == []
    assert training.ranking_weights_from_config(ranking_config) == {
        "version": "ranking_v1",
        "bm25": 0.6,
        "vector": 0.4,
    }
    assert training.ranking_weights_from_config(ranking_v2) == {
        "version": "ranking_v2",
        "bm25": 0.6,
        "vector": 0.4,
    }
    assert training.RANKING_VERSION == "ranking_v2"
    assert training.get_default_ranking_config() == ranking_v2
    assert training.get_ranking_config("ranking_v1") == ranking_config
    assert training.get_ranking_config("ranking_v2") == ranking_v2
    copy_config = training.get_default_ranking_config()
    copy_config["weights"]["bm25"] = 1.0
    assert ranking_config["weights"]["bm25"] == 0.6
    bad_configs = [
        None,
        {},
        {"ranking_version": "ranking_v1"},
        # ranking_v2 is supported since T-15; ranking_v3 is not.
        {"ranking_version": "ranking_v3", "weights": {"bm25": 0.6, "vector": 0.4}},
        {"ranking_version": "ranking_v1", "weights": {"bm25": -1, "vector": 0.4}},
        {"ranking_version": "ranking_v1", "weights": {"bm25": 0, "vector": 0}},
        {"ranking_version": "ranking_v1", "weights": {"bm25": 0.6}},
        {"ranking_version": "ranking_v1", "weights": {"bm25": 0.6, "vector": 0.4, "x": 1}},
        {"ranking_version": "ranking_v1", "weights": {"bm25": True, "vector": 0.4}},
        {"ranking_version": "ranking_v1", "weights": {"bm25": 0.6, "vector": 0.4}, "x": 1},
    ]
    for payload in bad_configs:
        assert training.validate_ranking_config(payload, "ranking_v1.json") != []
    bad_file = tmp_path / "ranking_v2.json"
    bad_file.write_text("{not json", encoding="utf-8")
    with pytest.raises(training.TrainingError):
        training.load_ranking_config(tmp_path)
    bad_file.write_text(
        json.dumps(
            {
                "ranking_version": "ranking_v2",
                "weights": {"bm25": 0.6, "vector": 0.4},
                "extra": 1,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(training.TrainingError):
        training.load_ranking_config(tmp_path)
    with pytest.raises(training.TrainingError):
        training.load_ranking_config(tmp_path / "missing")


# --- MLflow tracking payload and fake client -------------------------------
def test_tracking_log_calls_fake_client_with_closed_payload(result):
    client = RecordingClient()
    outcome = mlflow_tracking.log_training_run(
        result, client=client, catalog="job_offers_dev"
    )
    expected_model = "job_offers_dev.ops.talent_market_lens_cv_recommender"
    assert [method for method, _args in client.calls] == [
        "start_run",
        "log_params",
        "log_metrics",
        "log_artifacts",
        "register_model_version",
        "set_model_alias",
        "end_run",
    ]
    calls = {method: args for method, args in client.calls}
    assert calls["start_run"] == (mlflow_tracking.EXPERIMENT_NAME,)
    assert mlflow_tracking.EXPERIMENT_NAME == "talent-market-lens/cv-recommender"
    assert calls["log_params"] == ("run-synthetic-0001", result.params)
    logged_params = calls["log_params"][1]
    assert set(logged_params) == set(training.TRACKING_PARAM_KEYS)
    assert all(isinstance(value, str) for value in logged_params.values())
    assert all("\n" not in value and "\r" not in value for value in logged_params.values())
    logged_metrics = calls["log_metrics"][1]
    assert calls["log_metrics"][0] == "run-synthetic-0001"
    assert set(logged_metrics) == set(result.report["metrics"]) | {"artifact_size_bytes"}
    assert logged_metrics["determinism_ok"] == 1
    assert isinstance(logged_metrics["determinism_ok"], int)
    assert logged_metrics["artifact_size_bytes"] == len(result.artifact_bytes)
    for key, value in result.report["metrics"].items():
        if key != "determinism_ok":
            assert logged_metrics[key] == pytest.approx(value, abs=0.0)
    artifacts = calls["log_artifacts"][1]
    assert calls["log_artifacts"][0] == "run-synthetic-0001"
    assert set(artifacts) == {"recommender.json", "eval_report.json"}
    assert artifacts["recommender.json"] == result.artifact_bytes
    assert artifacts["eval_report.json"] == result.report_bytes
    assert json.loads(artifacts["eval_report.json"].decode("utf-8")) == result.report
    assert "details" not in artifacts["eval_report.json"].decode("utf-8")
    assert calls["register_model_version"] == (
        expected_model,
        "run-synthetic-0001",
        "recommender.json",
    )
    assert calls["set_model_alias"] == (expected_model, "challenger", "7")
    assert calls["end_run"] == ("run-synthetic-0001",)
    assert "champion" not in repr(client.calls).lower()
    assert outcome.backend == "mlflow"
    assert outcome.experiment == mlflow_tracking.EXPERIMENT_NAME
    assert outcome.run_id == "run-synthetic-0001"
    assert outcome.model_name == expected_model
    assert outcome.model_version == result.model_version
    assert outcome.registry_version == "7"
    assert outcome.alias == "challenger"
    assert outcome.params == result.params
    assert outcome.metrics == logged_metrics
    assert outcome.artifact_names == ("recommender.json", "eval_report.json")
    assert outcome.manifest is None


def test_register_model_version_alias_challenger_never_touches_champion(result, capsys):
    assert mlflow_tracking.MODEL_NAME == "talent_market_lens_cv_recommender"
    assert mlflow_tracking.CHALLENGER_ALIAS == "challenger"
    assert mlflow_tracking.EXPERIMENT_NAME == "talent-market-lens/cv-recommender"
    assert mlflow_tracking.TRACKING_URI == "databricks"
    assert mlflow_tracking.REGISTRY_URI == "databricks-uc"
    assert (
        mlflow_tracking.registered_model_name()
        == "job_offers.ops.talent_market_lens_cv_recommender"
    )
    assert (
        mlflow_tracking.registered_model_name("job_offers_dev")
        == "job_offers_dev.ops.talent_market_lens_cv_recommender"
    )
    for bad_catalog in ("", "bad-catalog", "a.b", "white space", None, "../x"):
        with pytest.raises(mlflow_tracking.MlflowTrackingError):
            mlflow_tracking.registered_model_name(bad_catalog)
    client = RecordingClient()
    outcome = mlflow_tracking.log_training_run(
        result, client=client, catalog="job_offers_dev"
    )
    alias_calls = [
        args for method, args in client.calls if method == "set_model_alias"
    ]
    assert alias_calls == [
        (
            "job_offers_dev.ops.talent_market_lens_cv_recommender",
            "challenger",
            "7",
        )
    ]
    assert all(
        arg != "champion"
        for _method, args in client.calls
        for arg in args
        if isinstance(arg, str)
    )
    assert "champion" not in repr(client.calls).lower()
    assert outcome.alias == "challenger"
    assert "champion" not in repr(outcome).lower()


def test_log_tracking_payload_scan_has_no_forbidden_content_or_secrets(
    result, bank, contract_config
):
    payload = mlflow_tracking.build_tracking_payload(result)
    assert features.scan_forbidden_content(payload.params, contract_config) == []
    for name in mlflow_tracking.ARTIFACT_FILENAMES:
        parsed = contract.loads_strict(payload.artifacts[name].decode("utf-8"))
        assert features.scan_forbidden_content(parsed, contract_config) == []
    assert set(payload.metrics) <= mlflow_tracking.ALLOWED_TRACKING_METRIC_KEYS
    assert all(
        not isinstance(value, (str, bytes)) for value in payload.metrics.values()
    )
    assert payload.params["content_sha256"] == result.content_sha256
    for value in payload.params.values():
        assert "@" not in value
        assert "http" not in value
        assert "C:\\" not in value and "/Users/" not in value
        assert "SharedAccessSignature" not in value
        assert "Bearer" not in value
        assert "dapi" not in value.lower() and "dose" not in value.lower()
    artifact_text = payload.artifacts["recommender.json"].decode("utf-8")
    report_text = payload.artifacts["eval_report.json"].decode("utf-8")
    for marker in FORBIDDEN_TEXT:
        assert marker not in artifact_text
        assert marker not in report_text
    for case in bank.cases:
        assert case.text not in artifact_text
        assert case.text not in report_text
    assert "@" not in artifact_text
    assert "@" not in report_text
    assert contract.canonical_json_bytes(
        contract.loads_strict(artifact_text)
    ) == payload.artifacts["recommender.json"]
    assert contract.canonical_json_bytes(
        contract.loads_strict(report_text)
    ) == payload.artifacts["eval_report.json"]

    bad_params = dict(result.params)
    bad_params["data_date"] = "synthetic-person@example.invalid"
    bad = dataclasses.replace(result, params=bad_params)
    with pytest.raises(mlflow_tracking.MlflowTrackingError) as excinfo:
        mlflow_tracking.build_tracking_payload(bad)
    assert "synthetic-person@example.invalid" not in str(excinfo.value)
    extra_params = dict(result.params)
    extra_params["unexpected"] = "x"
    extra = dataclasses.replace(result, params=extra_params)
    with pytest.raises(mlflow_tracking.MlflowTrackingError):
        mlflow_tracking.build_tracking_payload(extra)


def test_mlflow_import_is_lazy_and_blocked_mlflow_training_logs_offline(
    result,
    offers,
    bank,
    tax,
    contract_config,
    features_config,
    thresholds_config,
    ranking_config,
    monkeypatch,
):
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
        "ai_extraction",
        "Prepare_Gold",
    }
    for filename in ("training.py", "mlflow_tracking.py"):
        source = (PACKAGE_DIR / filename).read_text(encoding="utf-8")
        tree = ast.parse(source)
        modules = _module_level_import_modules(tree)
        parts = set()
        for module in modules:
            parts.add(module.split(".")[0])
        assert parts.isdisjoint(forbidden), (filename, parts & forbidden)

    script = (
        "import sys\n"
        "class Blocker:\n"
        "    def find_spec(self, fullname, path=None, target=None):\n"
        "        if fullname.split('.')[0] in ('numpy', 'mlflow'):\n"
        "            raise ImportError('blocked for offline test')\n"
        "        return None\n"
        "sys.meta_path.insert(0, Blocker())\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from cv_recommender import mlflow_tracking, training\n"
        "assert 'numpy' not in sys.modules\n"
        "assert 'mlflow' not in sys.modules\n"
        "print(mlflow_tracking.EXPERIMENT_NAME, training.RANKING_VERSION)\n"
    )
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [sys.executable, "-c", script, str(NOTEBOOKS_DIR)],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "talent-market-lens/cv-recommender ranking_v2"

    real_import = builtins.__import__

    def blocked_import(name, *args, **kwargs):
        if name.split(".")[0] in {"numpy", "mlflow"}:
            raise ImportError("blocked for offline test")
        return real_import(name, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "__import__", blocked_import)
        fresh = _train(
            offers=offers,
            bank=bank,
            tax=tax,
            contract_config=contract_config,
            features_config=features_config,
            thresholds_config=thresholds_config,
            ranking_config=ranking_config,
        )
        client = RecordingClient()
        outcome = mlflow_tracking.log_training_run(fresh, client=client)
        assert outcome.backend == "mlflow"
        real_client = mlflow_tracking.DatabricksMlflowClient()
        with pytest.raises(mlflow_tracking.MlflowTrackingError) as excinfo:
            real_client.start_run(mlflow_tracking.EXPERIMENT_NAME)
    assert fresh.artifact_bytes == result.artifact_bytes
    assert "MLflow no está disponible" in str(excinfo.value)


# --- Local fallback registry ----------------------------------------------
def test_local_registry_version_manifest_idempotent_and_new_content(
    result,
    model_name,
    contract_config,
    tmp_path,
):
    registry = mlflow_tracking.LocalArtifactRegistry(tmp_path)
    first = registry.publish(result, model_name=model_name)
    assert first.created is True
    assert first.alias_updated is True
    assert first.version == result.model_version
    assert first.alias == "challenger"
    version_dir = tmp_path / "models" / model_name / result.model_version
    assert (version_dir / "recommender.json").read_bytes() == result.artifact_bytes
    assert (version_dir / "eval_report.json").read_bytes() == result.report_bytes
    manifest_bytes = (version_dir / "manifest.json").read_bytes()
    assert manifest_bytes == contract.canonical_json_bytes(first.manifest)
    manifest = contract.loads_strict(manifest_bytes.decode("utf-8"))
    assert set(manifest) == set(mlflow_tracking.MANIFEST_KEYS)
    assert mlflow_tracking.validate_manifest(manifest) == []
    assert features.scan_forbidden_content(manifest, contract_config) == []
    assert manifest["model_name"] == model_name
    assert manifest["version"] == result.model_version
    assert manifest["alias"] == "challenger"
    assert manifest["content_sha256"] == result.content_sha256
    assert manifest["artifact_sha256"] == hashlib.sha256(
        result.artifact_bytes
    ).hexdigest()
    assert manifest["size_bytes"] == len(result.artifact_bytes)
    assert manifest["data_date"] == TRAIN_DATA_DATE
    assert manifest["trained_at"] == TRAINED_AT
    assert manifest["git_commit"] == TRAIN_COMMIT
    assert manifest["schema_version"] == 1
    assert manifest["taxonomy_version"] == "v1"
    assert manifest["features_version"] == "v1"
    assert manifest["ranking_version"] == "ranking_v1"
    assert manifest["thresholds_version"] == "thresholds_v1"
    assert manifest["embedding_dim"] == 4
    assert manifest["seed"] == 42
    assert manifest["backend"] == "pure"
    assert manifest["bank_version"] == "synthetic_cvs_v1"
    assert manifest["metrics"] == mlflow_tracking.build_tracking_payload(result).metrics
    alias_path = (
        tmp_path / "models" / model_name / "aliases" / "challenger.json"
    )
    alias_bytes = alias_path.read_bytes()
    alias = registry.load_alias(model_name)
    assert alias_bytes == contract.canonical_json_bytes(alias)
    assert mlflow_tracking.validate_alias_pointer(alias) == []
    assert features.scan_forbidden_content(alias, contract_config) == []
    assert alias == {
        "alias": "challenger",
        "model_name": model_name,
        "version": result.model_version,
        "content_sha256": result.content_sha256,
        "artifact_sha256": manifest["artifact_sha256"],
        "size_bytes": manifest["size_bytes"],
        "data_date": TRAIN_DATA_DATE,
        "git_commit": TRAIN_COMMIT,
    }
    assert registry.load_manifest(model_name, result.model_version) == manifest

    second = registry.publish(result, model_name=model_name)
    assert second.created is False
    assert second.alias_updated is False
    assert second.manifest == manifest
    assert (version_dir / "recommender.json").read_bytes() == result.artifact_bytes
    assert (version_dir / "manifest.json").read_bytes() == manifest_bytes
    assert alias_path.read_bytes() == alias_bytes

    alt = training.train_candidate(
        json.loads(OFFERS_FIXTURE.read_text(encoding="utf-8")),
        evaluate.load_bank(BANK_DIR),
        taxonomy.load_taxonomy(),
        contract_config=contract_config,
        features_config=features.load_features_config(CONFIG_DIR),
        thresholds=evaluate.load_thresholds_config(CONFIG_DIR),
        ranking_config=training.load_ranking_config(CONFIG_DIR),
        data_date="2026-12-17",
        git_commit="abcdef1",
        trained_at="2026-12-17T00:00:00Z",
        today=TODAY,
    )
    assert alt.model_version != result.model_version
    third = registry.publish(alt, model_name=model_name)
    assert third.created is True
    assert third.alias_updated is True
    assert third.version == alt.model_version
    alt_dir = tmp_path / "models" / model_name / alt.model_version
    assert (alt_dir / "recommender.json").read_bytes() == alt.artifact_bytes
    assert (version_dir / "recommender.json").read_bytes() == result.artifact_bytes
    updated_alias = registry.load_alias(model_name)
    assert updated_alias["version"] == alt.model_version
    assert updated_alias["content_sha256"] == alt.content_sha256
    assert updated_alias["artifact_sha256"] == hashlib.sha256(
        alt.artifact_bytes
    ).hexdigest()


def test_local_registry_version_immutability_and_invalid_register_inputs(
    result, model_name, tmp_path, contract_config
):
    registry = mlflow_tracking.LocalArtifactRegistry(tmp_path)
    registry.publish(result, model_name=model_name)
    version_dir = tmp_path / "models" / model_name / result.model_version
    original_artifact = (version_dir / "recommender.json").read_bytes()
    manifest = json.loads((version_dir / "manifest.json").read_text(encoding="utf-8"))
    tampered = copy.deepcopy(manifest)
    tampered["content_sha256"] = "0" * 64
    (version_dir / "manifest.json").write_bytes(contract.canonical_json_bytes(tampered))
    with pytest.raises(mlflow_tracking.LocalRegistryError) as excinfo:
        registry.publish(result, model_name=model_name)
    assert "contenido distinto" in str(excinfo.value)
    assert (version_dir / "recommender.json").read_bytes() == original_artifact

    other_root = tmp_path / "corrupt-root"
    other_registry = mlflow_tracking.LocalArtifactRegistry(other_root)
    other_registry.publish(result, model_name=model_name)
    other_dir = other_root / "models" / model_name / result.model_version
    (other_dir / "recommender.json").write_bytes(b"tampered")
    with pytest.raises(mlflow_tracking.LocalRegistryError) as excinfo:
        other_registry.publish(result, model_name=model_name)
    assert "corrupta" in str(excinfo.value)
    assert (other_dir / "recommender.json").read_bytes() == b"tampered"

    with pytest.raises(mlflow_tracking.MlflowTrackingError):
        registry.publish(result, model_name=model_name, alias="champion")
    with pytest.raises(mlflow_tracking.LocalRegistryError):
        registry.publish(result, model_name="../evil")
    with pytest.raises(mlflow_tracking.LocalRegistryError):
        mlflow_tracking.LocalArtifactRegistry(tmp_path / "empty").load_alias(model_name)
    with pytest.raises(mlflow_tracking.LocalRegistryError):
        registry.load_manifest(model_name, "not-a-version")
    blocker = tmp_path / "blocker-file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(mlflow_tracking.LocalRegistryError):
        mlflow_tracking.LocalArtifactRegistry(blocker / "root").publish(
            result, model_name=model_name
        )


def test_local_registry_version_rejects_tampered_eval_report_without_overwrite(
    result, model_name, tmp_path
):
    registry = mlflow_tracking.LocalArtifactRegistry(tmp_path)
    first = registry.publish(result, model_name=model_name)
    assert first.created is True
    version_dir = tmp_path / "models" / model_name / result.model_version
    report_path = version_dir / "eval_report.json"
    artifact_path = version_dir / "recommender.json"
    manifest_path = version_dir / "manifest.json"
    alias_path = tmp_path / "models" / model_name / "aliases" / "challenger.json"
    original_artifact = artifact_path.read_bytes()
    original_manifest = manifest_path.read_bytes()
    original_alias = alias_path.read_bytes()
    tampered = b"tampered-report"
    report_path.write_bytes(tampered)
    with pytest.raises(mlflow_tracking.LocalRegistryError) as excinfo:
        registry.publish(result, model_name=model_name)
    assert "corrupta" in str(excinfo.value)
    assert report_path.read_bytes() == tampered
    assert artifact_path.read_bytes() == original_artifact
    assert manifest_path.read_bytes() == original_manifest
    assert alias_path.read_bytes() == original_alias
    alias_path.unlink()
    with pytest.raises(mlflow_tracking.LocalRegistryError):
        registry.publish(result, model_name=model_name)
    assert not alias_path.exists()
    assert report_path.read_bytes() == tampered


def test_fallback_on_registry_failure_logs_local_manifest_without_secrets(
    result, model_name, tmp_path, contract_config
):
    marker = "SYNTHETIC_CREDENTIAL_MARKER_NEVER_LEAK_9f3a"
    secret_message = (
        f"SharedAccessSignature sig={marker}&se=2099 "
        f"dapi{marker} C:\\Users\\synthetic\\{marker}.txt"
    )
    client = RecordingClient(
        fail_at="register_model_version", error_message=secret_message
    )
    registry = mlflow_tracking.LocalArtifactRegistry(tmp_path)
    outcome = mlflow_tracking.log_training_run(
        result,
        client=client,
        catalog="job_offers_dev",
        fallback_registry=registry,
    )
    assert outcome.backend == "local_fallback"
    assert outcome.experiment is None
    assert outcome.run_id is None
    assert outcome.model_name == model_name
    assert outcome.model_version == result.model_version
    assert outcome.registry_version == result.model_version
    assert outcome.alias == "challenger"
    assert outcome.manifest == registry.load_manifest(model_name, result.model_version)
    assert [method for method, _args in client.calls] == [
        "start_run",
        "log_params",
        "log_metrics",
        "log_artifacts",
        "register_model_version",
        "end_run",
    ]
    version_dir = tmp_path / "models" / model_name / result.model_version
    assert (version_dir / "recommender.json").read_bytes() == result.artifact_bytes
    assert (version_dir / "eval_report.json").read_bytes() == result.report_bytes
    manifest = registry.load_manifest(model_name, result.model_version)
    assert mlflow_tracking.validate_manifest(manifest) == []
    assert features.scan_forbidden_content(manifest, contract_config) == []
    alias = registry.load_alias(model_name)
    assert alias["version"] == result.model_version
    persisted = (
        (version_dir / "manifest.json").read_bytes()
        + (version_dir / "recommender.json").read_bytes()
        + (version_dir / "eval_report.json").read_bytes()
        + contract.canonical_json_bytes(alias)
    )
    assert marker.encode("utf-8") not in persisted
    assert marker not in repr(outcome)
    assert marker not in json.dumps(outcome.params)
    assert marker not in json.dumps(outcome.metrics)
    assert "SharedAccessSignature" not in repr(outcome)
    assert "dapi" not in repr(outcome).lower()

    fallback_only = mlflow_tracking.log_training_run(
        result, client=None, catalog="job_offers_dev", fallback_registry=registry
    )
    assert fallback_only.backend == "local_fallback"
    assert fallback_only.manifest == outcome.manifest


def test_fallback_error_sanitizes_registry_failure_and_logs_generic_error(result):
    marker = "SYNTHETIC_CREDENTIAL_MARKER_ERROR_NEVER_LEAK_4b2c"
    secret_message = (
        f"Bearer {marker} email=synthetic-person@example.invalid "
        f"dose{marker} /Users/synthetic/{marker}"
    )
    client = RecordingClient(fail_at="set_model_alias", error_message=secret_message)
    with pytest.raises(mlflow_tracking.MlflowTrackingError) as excinfo:
        mlflow_tracking.log_training_run(result, client=client)
    error = excinfo.value
    for text in (str(error), repr(error)):
        assert marker not in text
        assert "SharedAccessSignature" not in text
        assert "synthetic-person@example.invalid" not in text
        assert "/Users/" not in text
        assert "Bearer" not in text
        assert "dose" not in text.lower()
    assert error.__cause__ is None
    context = error.__context__
    assert context is None or marker not in repr(context)
    assert [method for method, _args in client.calls][-2:] == [
        "set_model_alias",
        "end_run",
    ]
    assert client.calls[-1][0] == "end_run"


# --- Offline CLI compatibility ---------------------------------------------
def test_cli_validate_eval_and_convergence_versions_without_mlflow(capsys):
    assert (
        cli.main(
            [
                "validate",
                "--config-dir",
                str(PACKAGE_DIR),
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert "Contrato válido" in output
    assert cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--split",
            "calibration",
            "--split",
            "validation",
            "--split",
            "test",
            "--require-thresholds",
        ]
    ) == 0
    output = capsys.readouterr().out
    assert "Evaluación válida" in output
    assert "umbrales cumplidos" in output
    assert (
        cli.main(
            [
                "convergence",
                "--check",
                str(CONVERGENCE_PATH),
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert "Matriz de convergencia válida" in output
