"""Offline tests for the synthetic bank, offline evaluation and thresholds (spec 017, T-05/T-13).

Standard library + pytest only; no Spark, no network and no numpy requirement
(the core path is also exercised with numpy imports blocked). Every test name
includes one of the official ``-k`` keywords of the phase-1 filter (metrics,
threshold, synthetic, holdout) or of the T-13/RF-17 filter (real, diagnostics,
split, leakage, bank).
"""
import ast
import builtins
import copy
import datetime
import hashlib
import json
import math
import os
import random
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    cli,
    contract,
    embedding,
    evaluate,
    features,
    ranking,
    retrieval,
    salary,
    schema,
    taxonomy,
)
from cv_recommender.extract import extract_cv, redact_pii  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
BANK_DIR = PACKAGE_DIR / "fixtures" / "synthetic_cvs"
ARTIFACT_FIXTURE = BANK_DIR / "artifact_fixture.json"
OFFERS_FIXTURE = PACKAGE_DIR / "fixtures" / "offers" / "synthetic_offers.json"
TODAY = datetime.date(2026, 12, 27)

EXPECTED_ROLES = (
    "Analytics Engineer",
    "Data (Other)",
    "Data Analyst & BI",
    "Data Engineer",
    "Data Scientist",
    "Machine Learning & AI",
    "Other",
)
EXPECTED_COUNTRIES = (
    "Ireland",
    "Netherlands",
    "Spain",
    "Switzerland",
    "United States",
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
# ``BASELINE_METRICS`` above is the frozen T-05 baseline recorded in
# ``thresholds_v1.json`` and in the fixture artifact ``gate_metrics``. Since
# T-13 the default evaluation uses the real retrieval+ranking path
# (``evaluation_version="eval_v2"``), whose deterministic fixture values are:
EVAL_V2_METRICS = {
    "recall_at_10": 0.966667,
    "precision_at_5": 0.413333,
    "mrr": 1.0,
    "ndcg_at_10": 0.896947,
    "skill_coverage": 0.827586,
    "unknown_skill_rate": 0.036364,
    "abstention_accuracy": 1.0,
    "determinism_ok": True,
}
EVAL_V2_HOLDOUT_METRICS = {
    "queries": 14,
    "queries_total": 15,
    "queries_skipped_no_relevant": 1,
    "abstained_queries": 0,
    "leakage_free": True,
    "origin_excluded": True,
    "ranking_depth": 50,
    "recall_at_10": 0.801832,
    "precision_at_5": 0.514286,
    "mrr": 0.716667,
    "ndcg_at_10": 0.660778,
    "hidden_skill_recovery_at_5": 0.857143,
}
HOLDOUT_SEED = 20261227
HOLDOUT_DIGEST = "5cbe05ccdf9c6e68c37870d5c14cbd144e99bd0b2e8debbebdb5bf407113b3e1"
REPORT_KEYS = {
    "schema_version",
    "model_version",
    "data_date",
    "bank_version",
    "thresholds_version",
    "metrics",
    "passed",
    "failures",
}
REPORT_KEYS_V2 = REPORT_KEYS | {
    "evaluation_version",
    "holdout_metrics",
    "segment_metrics",
}
EVAL_METRIC_KEYS = set(schema.EVAL_REQUIRED_METRICS) | {
    "abstention_accuracy",
    "determinism_ok",
}
FORBIDDEN_TEXT = (
    "SYNTHETIC INTERNAL TEXT - MUST NOT BE INDEXED",
    "description_clean",
    "source_scraper",
    "company_name",
    "job_url",
)


@pytest.fixture(scope="module")
def tax():
    return taxonomy.load_taxonomy()


@pytest.fixture(scope="module")
def contract_config():
    return contract.load_config(PACKAGE_DIR)


@pytest.fixture(scope="module")
def thresholds_config():
    return evaluate.load_thresholds_config(CONFIG_DIR)


@pytest.fixture(scope="module")
def bank():
    return evaluate.load_bank(BANK_DIR)


@pytest.fixture(scope="module")
def artifact_raw():
    return ARTIFACT_FIXTURE.read_bytes()


@pytest.fixture(scope="module")
def artifact(artifact_raw):
    return contract.loads_strict(artifact_raw.decode("utf-8"))


@pytest.fixture(scope="module")
def offers():
    return json.loads(OFFERS_FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def profiles(offers, tax):
    return features.build_offer_profiles(offers, tax)


@pytest.fixture(scope="module")
def manifest_raw():
    return json.loads((BANK_DIR / "manifest.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def outcome(bank, artifact, tax, thresholds_config):
    return evaluate.evaluate_bank(bank, artifact, tax, thresholds_config)


def _canonical(payload):
    return contract.canonical_json_bytes(payload)


def _write_json(path, payload):
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _write_canonical(path, payload):
    path.write_bytes(contract.canonical_json_bytes(payload))


def _valid_artifact(artifact, **changes):
    payload = copy.deepcopy(artifact)
    for key, value in changes.items():
        if value is None:
            payload.pop(key, None)
        else:
            payload[key] = value
    if "content_sha256" in payload and changes:
        payload["content_sha256"] = contract.content_hash(payload)
    return payload


def _hardened_thresholds(thresholds_config, **bounds):
    payload = copy.deepcopy(thresholds_config)
    for metric, rule in bounds.items():
        payload["metric_bounds"][metric] = dict(rule)
    payload["baseline"]["metrics"] = {
        "recall_at_10": 1.0,
        "precision_at_5": 1.0,
        "mrr": 1.0,
        "ndcg_at_10": 1.0,
        "skill_coverage": 1.0,
        "unknown_skill_rate": 0.0,
        "abstention_accuracy": 1.0,
        "determinism_ok": True,
    }
    return payload


def _degraded_artifact(artifact):
    payload = copy.deepcopy(artifact)
    model = payload["model"]
    for entry in model["offer_index"]:
        entry["skill_ids"] = []
    dim = payload["embedding_dim"]
    model["embeddings"]["skill"] = [[0] * dim for _ in model["embeddings"]["skill"]]
    model["embeddings"]["role"] = [[0] * dim for _ in model["embeddings"]["role"]]
    payload["content_sha256"] = contract.content_hash(payload)
    return payload


# --- Pure metric primitives -------------------------------------------------
def test_metrics_recall_precision_and_mrr_hand_calculated():
    ranked = ["a", "b", "c", "d"]
    assert evaluate.recall_at_k(ranked, ["b", "d"], 2) == pytest.approx(0.5)
    assert evaluate.recall_at_k(ranked, ["b", "d"], 1) == 0.0
    assert evaluate.recall_at_k(ranked, ["b", "d"], 4) == 1.0
    assert evaluate.recall_at_k(ranked, [], 3) == 0.0
    assert evaluate.precision_at_k(ranked, ["b", "d", "e"], 2) == pytest.approx(0.5)
    assert evaluate.precision_at_k(ranked, ["b", "d", "e"], 4) == pytest.approx(0.5)
    assert evaluate.precision_at_k(ranked, ["b", "d", "e"], 5) == pytest.approx(0.4)
    assert evaluate.precision_at_k(ranked, ["a"], 1) == 1.0
    assert evaluate.reciprocal_rank(ranked, ["c"]) == pytest.approx(1 / 3)
    assert evaluate.reciprocal_rank(ranked, ["a", "b"]) == 1.0
    assert evaluate.reciprocal_rank(ranked, ["z"]) == 0.0
    rankings = [(ranked, ["a"]), (ranked, ["c"])]
    expected_mrr = (1.0 + 1 / 3) / 2
    assert evaluate.mean_reciprocal_rank(rankings) == pytest.approx(expected_mrr)
    assert evaluate.mrr(rankings) == pytest.approx(expected_mrr)
    assert evaluate.mean_reciprocal_rank([]) == 0.0


def test_metrics_ndcg_graded_hand_calculated_and_ties():
    relevance = {"a": 2, "b": 1, "c": 0}
    ranked = ["b", "a", "c"]
    expected_dcg = 1.0 / math.log2(2) + 3.0 / math.log2(3)
    expected_idcg = 3.0 + 1.0 / math.log2(3)
    assert evaluate.ndcg_at_k(ranked, relevance, 3) == pytest.approx(
        expected_dcg / expected_idcg
    )
    # Ideal order gives nDCG 1.0 even when the ranked list is reversed.
    assert evaluate.ndcg_at_k(["a", "b", "c"], relevance, 3) == pytest.approx(1.0)
    binary = {"a": 1, "b": 1}
    ranked_binary = ["x", "a", "b"]
    expected_binary = (1.0 / math.log2(3)) / (1.0 + 1.0 / math.log2(3))
    assert evaluate.ndcg_at_k(ranked_binary, binary, 2) == pytest.approx(expected_binary)
    expected_full = (1.0 / math.log2(3) + 1.0 / math.log2(4)) / (
        1.0 + 1.0 / math.log2(3)
    )
    assert evaluate.ndcg_at_k(ranked_binary, binary, 10) == pytest.approx(expected_full)
    assert evaluate.ndcg_at_k(ranked, {}, 3) == 0.0
    # Zero-grade documents do not contribute to DCG/IDCG.
    assert evaluate.ndcg_at_k(["c", "a"], relevance, 2) == pytest.approx(
        (3.0 / math.log2(3)) / (3.0 + 1.0 / math.log2(3))
    )
    # Tied grades are handled deterministically (doc_id ordering) and are stable.
    tied = {"b": 1, "a": 1, "c": 1}
    assert evaluate.ndcg_at_k(["c", "b", "a"], tied, 3) == pytest.approx(1.0)
    assert evaluate.ndcg_at_k(["b", "a"], tied, 1) == pytest.approx(1.0)
    assert evaluate.ndcg_at_k(["b", "a"], tied, 1) == evaluate.ndcg_at_k(
        ["a", "b"], tied, 1
    )


def test_metrics_primitives_edge_cases_and_validation():
    ranked = ["a", "b"]
    for bad_k in (0, -1, 1.5, True, "1"):
        with pytest.raises(evaluate.EvaluationError):
            evaluate.recall_at_k(ranked, ["a"], bad_k)
        with pytest.raises(evaluate.EvaluationError):
            evaluate.precision_at_k(ranked, ["a"], bad_k)
        with pytest.raises(evaluate.EvaluationError):
            evaluate.ndcg_at_k(ranked, {"a": 1}, bad_k)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.recall_at_k(["a", "a"], ["a"], 1)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.precision_at_k("ab", ["a"], 1)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.reciprocal_rank(["a"], [1])
    with pytest.raises(evaluate.EvaluationError):
        evaluate.ndcg_at_k(["a"], {"a": -1}, 1)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.ndcg_at_k(["a"], {"a": float("nan")}, 1)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.ndcg_at_k(["a"], ["a"], 1)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.mean_reciprocal_rank([("a",)])
    # Recall/precision with fewer ranked items than k use |relevant| and k.
    assert evaluate.recall_at_k(["a"], ["a", "b"], 5) == pytest.approx(0.5)
    assert evaluate.precision_at_k(["a"], ["a"], 5) == pytest.approx(0.2)


# --- Thresholds configuration ----------------------------------------------
def test_thresholds_config_is_strict_and_records_valid_baseline(thresholds_config):
    loaded = evaluate.load_thresholds_config(CONFIG_DIR)
    assert loaded == thresholds_config == evaluate.get_default_thresholds_config()
    assert set(thresholds_config) == {"thresholds_version", "metric_bounds", "baseline"}
    assert thresholds_config["thresholds_version"] == evaluate.THRESHOLDS_VERSION == "thresholds_v1"
    assert evaluate.validate_thresholds_config(thresholds_config) == []
    bounds = thresholds_config["metric_bounds"]
    assert set(bounds) == EVAL_METRIC_KEYS
    assert bounds["recall_at_10"] == {"min": 0.85}
    assert bounds["precision_at_5"] == {"min": 0.22}
    assert bounds["mrr"] == {"min": 0.85}
    assert bounds["ndcg_at_10"] == {"min": 0.8}
    assert bounds["skill_coverage"] == {"min": 0.8}
    assert bounds["unknown_skill_rate"] == {"max": 0.08}
    assert bounds["abstention_accuracy"] == {"min": 0.9}
    assert bounds["determinism_ok"] == {"equals": True}
    baseline = thresholds_config["baseline"]
    assert set(baseline) == {"bank_version", "model_version", "metrics"}
    assert baseline["bank_version"] == "synthetic_cvs_v1"
    assert baseline["model_version"] == "v20261216-1a2b3c4d"
    assert set(baseline["metrics"]) == EVAL_METRIC_KEYS
    for metric, value in BASELINE_METRICS.items():
        if metric == "determinism_ok":
            assert baseline["metrics"][metric] is True
        else:
            assert baseline["metrics"][metric] == pytest.approx(value)
    # Bounds satisfy the recorded baseline.
    assert evaluate.check_thresholds(baseline["metrics"], thresholds_config) == []
    # The bundled config is returned as an independent copy.
    mutated = evaluate.get_default_thresholds_config()
    mutated["metric_bounds"]["mrr"]["min"] = 0.0
    assert evaluate.load_thresholds_config(CONFIG_DIR)["metric_bounds"]["mrr"]["min"] == 0.85


def test_thresholds_validation_rejects_bad_keys_types_versions_and_ranges(thresholds_config):
    def mutate(mutator):
        payload = copy.deepcopy(thresholds_config)
        mutator(payload)
        return payload

    cases = [
        mutate(lambda c: c.update({"extra": 1})),
        mutate(lambda c: c.pop("baseline")),
        mutate(lambda c: c.update({"thresholds_version": "thresholds_v2"})),
        mutate(lambda c: c.update({"thresholds_version": 1})),
        mutate(lambda c: c.update({"metric_bounds": []})),
        mutate(lambda c: c["metric_bounds"].pop("mrr")),
        mutate(lambda c: c["metric_bounds"].pop("abstention_accuracy")),
        mutate(lambda c: c["metric_bounds"].update({"accuracy": {"min": 0.5}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": 0.9})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": 0.5, "target": 0.9}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"equals": 1}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": "0.9"}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": True}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": float("nan")}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": float("inf")}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": -0.01}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": 0.9, "max": 1.01}})),
        mutate(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": 0.9, "max": 0.5}})),
        mutate(lambda c: c["metric_bounds"].update({"determinism_ok": {"min": 0.5}})),
        mutate(lambda c: c["metric_bounds"].update({"determinism_ok": {"equals": False}})),
        mutate(lambda c: c["metric_bounds"].update({"determinism_ok": {"equals": "true"}})),
        mutate(lambda c: c["metric_bounds"].update({"determinism_ok": {}})),
        mutate(lambda c: c["baseline"].pop("bank_version")),
        mutate(lambda c: c["baseline"].update({"bank_version": ""})),
        mutate(lambda c: c["baseline"].update({"model_version": "v1"})),
        mutate(lambda c: c["baseline"].update({"model_version": 123})),
        mutate(lambda c: c["baseline"].update({"extra": 1})),
        mutate(lambda c: c["baseline"]["metrics"].pop("mrr")),
        mutate(lambda c: c["baseline"]["metrics"].update({"mrr": "1.0"})),
        mutate(lambda c: c["baseline"]["metrics"].update({"mrr": float("nan")})),
        mutate(lambda c: c["baseline"]["metrics"].update({"mrr": 1.5})),
        mutate(lambda c: c["baseline"]["metrics"].update({"determinism_ok": "yes"})),
        mutate(lambda c: c["baseline"]["metrics"].update({"extra_metric": 0.5})),
        mutate(lambda c: c["baseline"]["metrics"].update({"recall_at_10": 0.1})),
        mutate(
            lambda c: c["baseline"].update(
                {
                    "metrics": {
                        "recall_at_10": 0.98,
                        "precision_at_5": 0.3,
                        "mrr": 1.0,
                        "ndcg_at_10": 0.94,
                        "skill_coverage": 0.88,
                        "unknown_skill_rate": 0.03,
                        "abstention_rate": 0.2,
                        "determinism_ok": True,
                    }
                }
            )
        ),
        mutate(
            lambda c: c["baseline"].update(
                {
                    "metrics": {
                        "recall_at_10": 0.98,
                        "precision_at_5": 0.3,
                        "mrr": 1.0,
                        "ndcg_at_10": 0.94,
                        "skill_coverage": 0.88,
                        "unknown_skill_rate": 0.03,
                        "abstention_accuracy": 0.0,
                        "determinism_ok": True,
                    }
                }
            )
        ),
    ]
    for payload in cases:
        errors = evaluate.validate_thresholds_config(payload)
        assert errors, payload
    assert evaluate.validate_thresholds_config("not an object") != []
    # Baseline perfect metrics pass coherence even when bounds are strict.
    hardened = _hardened_thresholds(
        thresholds_config,
        recall_at_10={"min": 1.0},
        precision_at_5={"min": 1.0},
    )
    assert evaluate.validate_thresholds_config(hardened) == []
    # An incoherent baseline that does not satisfy the bounds is rejected.
    incoherent = copy.deepcopy(hardened)
    incoherent["baseline"]["metrics"]["recall_at_10"] = 0.5
    errors = evaluate.validate_thresholds_config(incoherent)
    assert any("línea base" in error for error in errors)


def test_thresholds_load_rejects_invalid_json_and_duplicate_keys(tmp_path, thresholds_config):
    directory = tmp_path / "config"
    directory.mkdir()
    (directory / "thresholds_v1.json").write_text("{", encoding="utf-8")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(directory)
    (directory / "thresholds_v1.json").write_text(
        '{"thresholds_version": "thresholds_v1", "thresholds_version": "thresholds_v1"}',
        encoding="utf-8",
    )
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(directory)
    bad = copy.deepcopy(thresholds_config)
    bad["unexpected"] = True
    _write_json(directory / "thresholds_v1.json", bad)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(directory)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(tmp_path / "missing")
    _write_json(directory / "thresholds_v1.json", thresholds_config)
    assert evaluate.load_thresholds_config(directory) == thresholds_config


def test_thresholds_check_failures_and_report_without_thresholds(
    artifact, bank, thresholds_config, tax
):
    failing = {
        "recall_at_10": 0.1,
        "precision_at_5": 0.1,
        "mrr": 0.5,
        "ndcg_at_10": 0.5,
        "skill_coverage": 0.5,
        "unknown_skill_rate": 0.5,
        "abstention_accuracy": 0.5,
        "determinism_ok": False,
    }
    failures = evaluate.check_thresholds(failing, thresholds_config)
    assert len(failures) == 8
    joined = " | ".join(failures)
    for metric in failing:
        assert metric in joined
    assert all("\n" not in failure for failure in failures)
    assert evaluate.check_thresholds(BASELINE_METRICS, thresholds_config) == []
    determinism_only = dict(BASELINE_METRICS, determinism_ok=False)
    only = evaluate.check_thresholds(determinism_only, thresholds_config)
    assert len(only) == 1 and "determinism_ok" in only[0]
    invalid = copy.deepcopy(thresholds_config)
    invalid["thresholds_version"] = "thresholds_v2"
    with pytest.raises(evaluate.EvaluationError):
        evaluate.check_thresholds(BASELINE_METRICS, invalid)
    metrics = dict(BASELINE_METRICS)
    report = evaluate.build_report(
        artifact=artifact,
        bank_version=bank.bank_version,
        thresholds_version=artifact["thresholds_version"],
        metrics=metrics,
        thresholds=None,
    )
    assert set(report) == REPORT_KEYS
    assert report["passed"] is True
    assert report["failures"] == []
    assert schema.validate_eval_report(report) == []
    passed_report = evaluate.build_report(
        artifact=artifact,
        bank_version=bank.bank_version,
        thresholds_version=thresholds_config["thresholds_version"],
        metrics=metrics,
        thresholds=thresholds_config,
    )
    assert passed_report["passed"] is True
    failed_report = evaluate.build_report(
        artifact=artifact,
        bank_version=bank.bank_version,
        thresholds_version=thresholds_config["thresholds_version"],
        metrics=failing,
        thresholds=thresholds_config,
    )
    assert failed_report["passed"] is False
    assert len(failed_report["failures"]) == 8
    assert schema.validate_eval_report(failed_report) == []
    with pytest.raises(evaluate.EvaluationError):
        evaluate.build_report(
            artifact=artifact,
            bank_version=bank.bank_version,
            thresholds_version=thresholds_config["thresholds_version"],
            metrics=dict(metrics, extra_metric=1.0),
            thresholds=thresholds_config,
        )
    without_thresholds = evaluate.evaluate(bank, artifact, tax, thresholds=None)
    assert without_thresholds["passed"] is True
    assert without_thresholds["failures"] == []
    assert without_thresholds["thresholds_version"] == artifact["thresholds_version"]
    assert schema.validate_eval_report(without_thresholds) == []


def test_thresholds_validation_rejects_unemitted_abstention_rate(
    bank, artifact, tax, thresholds_config
):
    payload = copy.deepcopy(thresholds_config)
    rule = payload["metric_bounds"].pop("abstention_accuracy")
    payload["metric_bounds"]["abstention_rate"] = {"max": 1.0}
    payload["baseline"]["metrics"].pop("abstention_accuracy")
    payload["baseline"]["metrics"]["abstention_rate"] = 0.210526
    assert rule == {"min": 0.9}
    errors = evaluate.validate_thresholds_config(payload)
    assert errors
    joined = " | ".join(errors)
    assert "abstention_rate" in joined
    assert "no emitida" in joined
    assert any("abstention_accuracy" in error for error in errors)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.check_thresholds(BASELINE_METRICS, payload)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.evaluate_bank(bank, artifact, tax, payload)
    only_bounds = copy.deepcopy(thresholds_config)
    only_bounds["metric_bounds"].pop("abstention_accuracy")
    only_bounds["metric_bounds"]["abstention_rate"] = {"max": 1.0}
    assert evaluate.validate_thresholds_config(only_bounds) != []


def test_thresholds_artifact_mismatch_fails_evaluation(bank, artifact, tax, thresholds_config):
    mismatch = _valid_artifact(artifact, thresholds_version="thresholds_v2")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.evaluate_bank(bank, mismatch, tax, thresholds_config)
    report = evaluate.evaluate(bank, mismatch, tax, thresholds=None)
    assert report["thresholds_version"] == "thresholds_v2"
    assert report["passed"] is True
    assert schema.validate_eval_report(report) == []
    tax_mismatch = _valid_artifact(artifact, taxonomy_version="taxonomy_v9")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.evaluate_bank(bank, tax_mismatch, tax, thresholds_config)
    missing_version = _valid_artifact(artifact, model_version=None)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.evaluate_bank(bank, missing_version, tax, thresholds_config)
    not_object = ["not", "an", "artifact"]
    with pytest.raises(evaluate.EvaluationError):
        evaluate.evaluate_bank(bank, not_object, tax, thresholds_config)


# --- Synthetic bank ---------------------------------------------------------
def test_synthetic_bank_manifest_counts_and_no_pii(manifest_raw, contract_config):
    assert manifest_raw["bank_version"] == "synthetic_cvs_v1"
    assert manifest_raw["holdout_seed"] == HOLDOUT_SEED
    cases = manifest_raw["cases"]
    assert len(cases) == 19
    assert sum(1 for case in cases if case["kind"] == "signal") == 15
    assert sum(1 for case in cases if case["kind"] == "ood") == 2
    assert sum(1 for case in cases if case["kind"] == "no_signal") == 2
    assert {case["language"] for case in cases} == {"es", "en"}
    listed_files = {case["file"] for case in cases}
    present_cv_files = {path.name for path in BANK_DIR.glob("cv-*.txt")}
    assert listed_files == present_cv_files
    assert "artifact_fixture.json" not in listed_files
    assert "manifest.json" not in listed_files
    for case in cases:
        assert set(case) == {
            "case_id",
            "file",
            "language",
            "kind",
            "expected_role",
            "expected_skills",
            "expected_country",
            "expect_abstention",
        }
    assert features.scan_forbidden_content(manifest_raw, contract_config) == []
    digits_9 = re.compile(r"(?<!\d)\d{9}(?!\d)")
    for case in cases:
        text = (BANK_DIR / case["file"]).read_text(encoding="utf-8")
        assert redact_pii(text) == text, case["file"]
        assert "@" not in text
        assert "http://" not in text and "https://" not in text and "www." not in text
        assert not digits_9.search(text)
        assert not re.search(r"\d{3}[\s.\-]\d{3}[\s.\-]\d{3}", text)
        assert not re.search(r"(?<![A-Za-z0-9])\d{8}[A-Za-z](?![A-Za-z0-9])", text)
        assert "C:\\" not in text and "/Users/" not in text
        assert "SYNTHETIC INTERNAL TEXT" not in text
        assert len(text.strip()) > 0


def test_synthetic_bank_labels_match_extraction_and_cover_roles_countries(
    bank, offers, tax
):
    offer_roles = {offer["role_category"] for offer in offers}
    offer_countries = {
        offer["country"]
        for offer in offers
        if offer["country"] not in (None, "(Not specified)")
    }
    assert offer_roles == set(EXPECTED_ROLES)
    assert offer_countries == set(EXPECTED_COUNTRIES)
    seen_roles = set()
    seen_countries = set()
    for case in bank.cases:
        result = extract_cv(case.text, tax)
        assert result.language == case.language, case.case_id
        assert set(result.skill_names) == set(case.expected_skills), case.case_id
        assert len(result.skill_names) == len(set(result.skill_names))
        assert list(case.expected_skills) == sorted(case.expected_skills)
        for skill in case.expected_skills:
            assert skill in tax.skill_names
        if case.kind == "signal":
            assert case.expected_role in EXPECTED_ROLES
            assert case.expected_role in offer_roles
            assert case.expected_country in EXPECTED_COUNTRIES
            assert case.expected_country in offer_countries
            assert case.expect_abstention is False
            assert result.skill_names
            assert result.unknown_count == 0
            assert result.unknown_rate == 0.0
            seen_roles.add(case.expected_role)
            seen_countries.add(case.expected_country)
        elif case.kind == "ood":
            assert case.expected_role is None and case.expected_country is None
            assert case.expected_skills == () and case.expect_abstention is True
            assert result.skill_names == ()
            assert result.unknown_count > 0
            assert result.unknown_rate == 1.0
        else:
            assert case.kind == "no_signal"
            assert case.expected_role is None and case.expected_country is None
            assert case.expected_skills == () and case.expect_abstention is True
            assert result.skill_names == ()
            assert result.candidate_count == 0
            assert result.unknown_rate == 0.0
    assert seen_roles == set(EXPECTED_ROLES)
    assert seen_countries == set(EXPECTED_COUNTRIES)


def test_synthetic_bank_manifest_validation_rejects_bad_cases(manifest_raw, tmp_path):
    def mutate(mutator):
        payload = copy.deepcopy(manifest_raw)
        mutator(payload)
        return payload

    signal_index = next(
        index for index, case in enumerate(manifest_raw["cases"]) if case["kind"] == "signal"
    )
    ood_index = next(
        index for index, case in enumerate(manifest_raw["cases"]) if case["kind"] == "ood"
    )

    def signal(c):
        return c["cases"][signal_index]

    def ood(c):
        return c["cases"][ood_index]

    assert evaluate.validate_bank_manifest(manifest_raw) == []
    cases = [
        mutate(lambda c: c.update({"extra": 1})),
        mutate(lambda c: c.pop("bank_version")),
        mutate(lambda c: c.update({"holdout_seed": -1})),
        mutate(lambda c: c.update({"holdout_seed": True})),
        mutate(lambda c: c.update({"holdout_seed": "20261227"})),
        mutate(lambda c: c.update({"cases": []})),
        mutate(lambda c: c.update({"cases": "nope"})),
        mutate(lambda c: c["cases"].__setitem__(0, "not-an-object")),
        mutate(lambda c: signal(c).update({"extra": True})),
        mutate(lambda c: signal(c).pop("expected_country")),
        mutate(lambda c: signal(c).update({"language": "fr"})),
        mutate(lambda c: signal(c).update({"kind": "other"})),
        mutate(lambda c: signal(c).update({"expect_abstention": True})),
        mutate(lambda c: ood(c).update({"expect_abstention": False})),
        mutate(lambda c: signal(c).update({"expected_role": "Unknown Role"})),
        mutate(lambda c: signal(c).update({"expected_role": None})),
        mutate(lambda c: signal(c).update({"expected_country": None})),
        mutate(lambda c: signal(c).update({"expected_country": ""})),
        mutate(lambda c: ood(c).update({"expected_role": "Other"})),
        mutate(lambda c: ood(c).update({"expected_country": "Spain"})),
        mutate(lambda c: signal(c).update({"expected_skills": []})),
        mutate(lambda c: ood(c).update({"expected_skills": ["Python"]})),
        mutate(lambda c: signal(c).update({"expected_skills": ["Python", "Python"]})),
        mutate(lambda c: signal(c).update({"expected_skills": [123]})),
        mutate(lambda c: signal(c).update({"expected_skills": ["Py\nthon"]})),
        mutate(lambda c: signal(c).update({"case_id": "a\nb"})),
        mutate(lambda c: signal(c).update({"file": "../evil.txt"})),
        mutate(lambda c: signal(c).update({"file": "C:\\evil.txt"})),
        mutate(lambda c: signal(c).update({"file": "cv-de-es.md"})),
        mutate(lambda c: c["cases"][1].update({"case_id": signal(c)["case_id"]})),
        mutate(lambda c: c["cases"][1].update({"file": signal(c)["file"]})),
    ]
    for payload in cases:
        errors = evaluate.validate_bank_manifest(payload)
        assert errors, payload
    assert evaluate.validate_bank_manifest("not a manifest") != []
    directory = tmp_path / "bad-bank"
    directory.mkdir()
    _write_json(directory / "manifest.json", cases[1])
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_bank(directory)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_bank(tmp_path / "missing-bank")
    invalid_json = directory / "manifest.json"
    invalid_json.write_text("{", encoding="utf-8")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_bank(directory)


def test_synthetic_bank_loader_only_loads_manifest_cases(manifest_raw, tmp_path):
    manifest = copy.deepcopy(manifest_raw)
    signal_case = next(case for case in manifest_raw["cases"] if case["kind"] == "signal")
    no_signal_case = next(
        case for case in manifest_raw["cases"] if case["kind"] == "no_signal"
    )
    directory = tmp_path / "bank"
    directory.mkdir()
    for case in (signal_case, no_signal_case):
        shutil.copyfile(BANK_DIR / case["file"], directory / case["file"])
    (directory / "cv-unlisted.txt").write_text("Python SQL Apache Spark\n", encoding="utf-8")
    manifest["bank_version"] = "tmp-bank"
    manifest["holdout_seed"] = 7
    manifest["cases"] = [copy.deepcopy(signal_case), copy.deepcopy(no_signal_case)]
    _write_json(directory / "manifest.json", manifest)
    loaded = evaluate.load_bank(directory)
    assert loaded.bank_version == "tmp-bank"
    assert loaded.holdout_seed == 7
    assert [case.case_id for case in loaded.cases] == [
        signal_case["case_id"],
        no_signal_case["case_id"],
    ]
    for case in loaded.cases:
        expected_text = (BANK_DIR / case.file).read_text(encoding="utf-8")
        assert case.text == expected_text
    assert all(case.file != "cv-unlisted.txt" for case in loaded.cases)
    (directory / no_signal_case["file"]).unlink()
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_bank(directory)
    (directory / no_signal_case["file"]).write_text("   \n", encoding="utf-8")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_bank(directory)


def test_synthetic_bank_abstention_and_unknown_rates(outcome):
    details = outcome.details
    assert details["cases_total"] == 19
    assert details["cases_signal"] == 15
    assert details["cases_ood"] == 2
    assert details["cases_no_signal"] == 2
    for record in details["cases"]:
        if record["kind"] == "signal":
            assert record["abstained"] is False
            assert record["expect_abstention"] is False
            assert record["extracted_skills"]
            assert record["unknown_count"] == 0
        elif record["kind"] == "ood":
            assert record["abstained"] is True
            assert record["expect_abstention"] is True
            assert record["extracted_skills"] == []
            assert record["unknown_count"] > 0
            assert record["unknown_rate"] == 1.0
        else:
            assert record["abstained"] is True
            assert record["expect_abstention"] is True
            assert record["extracted_skills"] == []
            assert record["candidate_count"] == 0
            assert record["unknown_rate"] == 0.0
    assert details["abstention"] == {
        "correct": 19,
        "total": 19,
        "abstained": 4,
        "abstention_rate": pytest.approx(4 / 19, abs=1e-6),
    }
    assert outcome.report["metrics"]["abstention_accuracy"] == 1.0
    assert details["unknown"] == {"unknown_count": 6, "candidate_count": 165}
    assert outcome.report["metrics"]["unknown_skill_rate"] == pytest.approx(
        6 / 165, abs=1e-6
    )


def test_synthetic_bank_artifact_fixture_is_contract_valid_and_reproducible(
    artifact_raw, artifact, contract_config, offers, tax
):
    assert ARTIFACT_FIXTURE.read_bytes() == contract.canonical_json_bytes(artifact)
    assert contract.loads_strict(artifact_raw.decode("utf-8")) == artifact
    assert contract.validate_artifact(
        artifact, contract_config, raw_bytes=artifact_raw, today=TODAY
    ) == []
    assert features.scan_forbidden_content(artifact, contract_config) == []
    raw_text = artifact_raw.decode("utf-8")
    for marker in FORBIDDEN_TEXT:
        assert marker not in raw_text
    assert len(artifact_raw) == 21234
    assert len(artifact_raw) < 2_097_152
    assert artifact["taxonomy_version"] == "v1"
    assert artifact["taxonomy_version"] == tax.taxonomy_version
    assert artifact["thresholds_version"] == evaluate.THRESHOLDS_VERSION
    assert artifact["model_version"] == "v20261216-1a2b3c4d"
    assert schema.MODEL_VERSION_RE.match(artifact["model_version"])
    assert artifact["data_date"] == "2026-12-16"
    assert artifact["content_sha256"] == contract.content_hash(artifact)
    assert len(artifact["model"]["offer_index"]) == 16
    for entry in artifact["model"]["offer_index"]:
        assert "source_scraper" not in entry
        assert set(entry) <= set(contract.OFFER_INDEX_ALLOWED)
    profiles = features.build_offer_profiles(offers, tax)
    sections = embedding.build_model_sections(
        profiles,
        taxonomy=tax,
        config=features.load_features_config(CONFIG_DIR),
        backend="pure",
        ranking_weights=artifact["model"]["ranking_weights"],
    )
    assert sections["taxonomy_version"] == "v1"
    assert sections["embedding_dim"] == artifact["embedding_dim"] == 4
    assert sections["seed"] == artifact["seed"] == 42
    assert _canonical(sections["model"]) == _canonical(artifact["model"])
    for key in ("recall_at_10", "precision_at_5", "mrr", "ndcg_at_10"):
        assert artifact["gate_metrics"][key] == pytest.approx(BASELINE_METRICS[key])
    rebuilt = dict(artifact)
    rebuilt["content_sha256"] = contract.content_hash(rebuilt)
    assert rebuilt["content_sha256"] == artifact["content_sha256"]


def test_synthetic_bank_evaluation_detects_degraded_artifact(
    bank, artifact, tax, thresholds_config, contract_config
):
    degraded = _degraded_artifact(artifact)
    assert contract.validate_artifact(
        degraded,
        contract_config,
        raw_bytes=contract.canonical_json_bytes(degraded),
        today=TODAY,
    ) == []
    degraded_outcome = evaluate.evaluate_bank(bank, degraded, tax, thresholds_config)
    report = degraded_outcome.report
    assert report["passed"] is False
    assert report["failures"]
    assert schema.validate_eval_report(report) == []
    joined = " | ".join(report["failures"])
    assert "recall_at_10" in joined or "precision_at_5" in joined
    assert report["metrics"]["determinism_ok"] is True
    assert report["metrics"]["recall_at_10"] < BASELINE_METRICS["recall_at_10"]
    without_thresholds = evaluate.evaluate(bank, degraded, tax, thresholds=None)
    assert without_thresholds["passed"] is True
    assert without_thresholds["failures"] == []
    assert schema.validate_eval_report(without_thresholds) == []


# --- Holdout generator ------------------------------------------------------
def test_holdout_generator_is_deterministic_and_seeded(profiles, tax):
    first = evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED)
    second = evaluate.generate_skill_holdout(list(reversed(profiles)), tax, HOLDOUT_SEED)
    assert first == second
    state = random.getstate()
    random.seed(999)
    random.random()
    third = evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED)
    assert third == first
    assert random.getstate() != state  # sanity: test did move the global RNG
    before = random.getstate()
    evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED)
    assert random.getstate() == before
    other = evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED + 1)
    assert [item["job_id"] for item in other] == [item["job_id"] for item in first]
    assert any(
        left["hidden_skills"] != right["hidden_skills"]
        for left, right in zip(first, other)
    )
    canonical = json.dumps(
        first, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    assert hashlib.sha256(canonical).hexdigest() == HOLDOUT_DIGEST
    assert len(first) == 15
    assert [item["job_id"] for item in first] == sorted(item["job_id"] for item in first)
    for item in first:
        assert set(item) == {"job_id", "query_skills", "hidden_skills"}
        assert set(item["hidden_skills"]).isdisjoint(item["query_skills"])
        assert item["hidden_skills"] and item["query_skills"]


def test_holdout_generator_validation_and_fixture_queries(profiles, tax):
    queries = evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED)
    order = {name: index for index, name in enumerate(tax.skill_names)}
    profile_by_job = {profile.job_id: profile for profile in profiles}
    assert all(item["job_id"] != "synth-offer-16" for item in queries)
    for item in queries:
        profile = profile_by_job[item["job_id"]]
        original = sorted(set(profile.skills), key=order.__getitem__)
        combined = set(item["query_skills"]) | set(item["hidden_skills"])
        assert combined == set(original)
        assert len(item["hidden_skills"]) == max(1, len(original) // 3)
        assert item["hidden_skills"] == sorted(item["hidden_skills"], key=order.__getitem__)
        assert item["query_skills"] == sorted(item["query_skills"], key=order.__getitem__)
    for bad_seed in (-1, True, "20261227", 1.5):
        with pytest.raises(evaluate.EvaluationError):
            evaluate.generate_skill_holdout(profiles, tax, bad_seed)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.generate_skill_holdout(profiles, "not-a-taxonomy", 1)
    bad_profile = schema.OfferProfile(
        job_id="offer-bad",
        role_category="Data Engineer",
        skills=("Python", "Not A Catalog Skill"),
    )
    with pytest.raises(evaluate.EvaluationError):
        evaluate.generate_skill_holdout([bad_profile], tax, 1)
    duplicated = [profiles[0], profiles[0]]
    with pytest.raises(evaluate.EvaluationError):
        evaluate.generate_skill_holdout(duplicated, tax, 1)
    no_eligible = schema.OfferProfile(
        job_id="offer-empty", role_category="Other", skills=("Python",)
    )
    assert evaluate.generate_skill_holdout([no_eligible], tax, 1) == []


def test_holdout_queries_are_aggregated_with_bank_queries(
    outcome, profiles, tax
):
    details = outcome.details
    queries = details["queries"]
    assert len(queries) == details["retrieval_queries"] == 30
    bank_queries = [query for query in queries if query["source"] == "bank"]
    holdout_queries = [query for query in queries if query["source"] == "holdout"]
    assert len(bank_queries) == details["signal_queries"] == 15
    assert len(holdout_queries) == details["holdout_queries"] == 15
    assert len({query["query_id"] for query in queries}) == 30
    holdout = details["holdout"]
    assert holdout["seed"] == HOLDOUT_SEED
    assert holdout["leakage_free"] is True and holdout["origin_excluded"] is True
    assert holdout["queries_generated"] == 15
    assert holdout["queries_selected"] == 15
    assert holdout["queries_evaluated"] == 14
    assert holdout["queries_skipped_no_relevant"] == 1
    assert holdout["abstained_queries"] == 0
    holdout_records = holdout["queries"]
    assert len(holdout_records) == 15
    profile_by_job = {profile.job_id: profile for profile in profiles}
    for record in holdout_records:
        assert record["origin_excluded"] is True
        assert record["origin_in_ranking"] is False
        origin = record["job_id"]
        diagnostic = next(
            query
            for query in holdout_queries
            if query["query_id"] == f"holdout:{origin}"
        )
        assert record["hidden_skills"] == sorted(
            record["hidden_skills"], key={name: i for i, name in enumerate(tax.skill_names)}.__getitem__
        )
        if record["first_relevant_rank"] is None:
            assert diagnostic["failure_reason"] == "no_relevant_offers"
            assert record["hidden_skill_recovery_at_5"] == 0.0
        else:
            assert diagnostic["relevant_total"] > 0
            assert record["abstained"] is False
    # Holdout metrics are reported separately (never mixed into gated metrics).
    report_holdout = outcome.report["holdout_metrics"]
    assert report_holdout["queries"] == 14
    assert report_holdout["leakage_free"] is True
    assert report_holdout["hidden_skill_recovery_at_5"] == pytest.approx(0.857143, abs=1e-6)
    assert report_holdout["recall_at_10"] == pytest.approx(0.801832, abs=1e-6)
    for name in ("recall_at_10", "precision_at_5", "mrr", "ndcg_at_10"):
        values = [
            query["metrics"][name]
            for query in outcome.details["queries"]
            if query["source"] == "holdout" and query["failure_reason"] != "no_relevant_offers"
        ]
        assert report_holdout[name] == pytest.approx(sum(values) / len(values), abs=2e-6)
    # Gated (bank) metrics are never computed over the holdout queries.
    bank_values = [
        query["metrics"]["recall_at_10"] for query in bank_queries
    ]
    assert outcome.report["metrics"]["recall_at_10"] == pytest.approx(
        sum(bank_values) / len(bank_values), abs=2e-6
    )
    # A holdout record only refers to real profile job ids (no leakage copy).
    for record in holdout_records:
        assert record["job_id"] in profile_by_job


# --- Offline evaluation and report -----------------------------------------
def test_metrics_evaluation_aggregation_matches_per_query_values(outcome):
    report = outcome.report
    details = outcome.details
    assert report["metrics"]["determinism_ok"] is True
    assert details["determinism"] == {"runs": 2, "identical": True}
    assert details["evaluation_version"] == evaluate.EVALUATION_VERSION == "eval_v2"
    assert details["cases_total"] == 19
    assert details["retrieval_queries"] == 30
    assert details["skill_coverage"]["covered"] == 120
    assert details["skill_coverage"]["total"] == 145
    assert details["skill_coverage"]["indexable_skills"] == 40
    assert report["metrics"]["skill_coverage"] == pytest.approx(120 / 145, abs=1e-6)
    bank_queries = [
        query for query in details["queries"] if query["source"] == "bank"
    ]
    assert len(bank_queries) == 15
    for name in ("recall_at_10", "precision_at_5", "mrr", "ndcg_at_10"):
        mean_value = sum(query["metrics"][name] for query in bank_queries) / len(
            bank_queries
        )
        assert report["metrics"][name] == pytest.approx(mean_value, abs=2e-6)
        assert 0.0 <= report["metrics"][name] <= 1.0
    for query in bank_queries:
        assert set(query["metrics"]) == set(evaluate.SEGMENT_METRIC_KEYS)
        assert query["query_id"].startswith("case:")
        assert query["relevant_total"] > 0
        assert set(query["segment"]) == {"language", "role", "seniority", "style"}
        assert query["query_skill_coverage"]["total"] > 0
    graded_queries = [
        query
        for query in bank_queries
        if query["relevant_by_role"]["grade2"] > 0
    ]
    assert graded_queries
    assert report["metrics"]["abstention_accuracy"] == 1.0
    assert report["metrics"]["unknown_skill_rate"] == pytest.approx(6 / 165, abs=1e-6)


def test_metrics_evaluation_report_is_schema_valid_and_baseline_metrics(
    outcome, artifact, bank
):
    report = outcome.report
    assert set(report) == REPORT_KEYS_V2
    assert "diagnostics" not in report
    assert schema.validate_eval_report(report) == []
    assert report["schema_version"] == 1
    assert report["evaluation_version"] == "eval_v2"
    assert report["model_version"] == artifact["model_version"]
    assert report["data_date"] == artifact["data_date"]
    assert report["bank_version"] == bank.bank_version == "synthetic_cvs_v1"
    assert report["thresholds_version"] == "thresholds_v1"
    assert report["passed"] is True
    assert report["failures"] == []
    metrics = report["metrics"]
    assert set(metrics) == EVAL_METRIC_KEYS
    assert metrics["determinism_ok"] is True
    assert len(metrics) == 8
    for key, value in metrics.items():
        if key == "determinism_ok":
            assert isinstance(value, bool)
        else:
            assert isinstance(value, (int, float)) and math.isfinite(value)
            assert 0.0 <= value <= 1.0
    for key, expected in EVAL_V2_METRICS.items():
        if key == "determinism_ok":
            assert metrics[key] is True
        else:
            assert metrics[key] == pytest.approx(expected, abs=1e-6)
    for key, expected in EVAL_V2_HOLDOUT_METRICS.items():
        if isinstance(expected, bool) or isinstance(expected, int):
            assert report["holdout_metrics"][key] == expected
        elif isinstance(expected, str):
            assert report["holdout_metrics"][key] == expected
        else:
            assert report["holdout_metrics"][key] == pytest.approx(expected, abs=1e-6)
    assert _canonical(report) == _canonical(
        evaluate.evaluate_bank(
            bank, artifact, taxonomy.load_taxonomy(), evaluate.load_thresholds_config(CONFIG_DIR)
        ).report
    )


def test_metrics_determinism_ok_and_cross_process_hashseed(
    bank, artifact, tax, artifact_raw
):
    first = evaluate.evaluate_bank(bank, artifact, tax, None)
    second = evaluate.evaluate_bank(bank, artifact, tax, None)
    assert _canonical(first.report) == _canonical(second.report)
    assert _canonical(first.details) == _canonical(second.details)
    assert first.report["metrics"]["determinism_ok"] is True
    script = (
        "import json, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from cv_recommender import contract, evaluate, taxonomy\n"
        "bank = evaluate.load_bank(sys.argv[2])\n"
        "raw = open(sys.argv[3], 'rb').read()\n"
        "artifact = contract.loads_strict(raw.decode('utf-8'))\n"
        "tax = taxonomy.load_taxonomy()\n"
        "outcome = evaluate.evaluate_bank(bank, artifact, tax, None)\n"
        "print(json.dumps({'report': outcome.report, 'details': outcome.details}, "
        "sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False))\n"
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
                str(BANK_DIR),
                str(ARTIFACT_FIXTURE),
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        assert completed.returncode == 0, completed.stderr
        outputs.append(completed.stdout)
    assert outputs[0] == outputs[1]
    payload = json.loads(outputs[0])
    assert payload["report"] == first.report
    assert payload["details"] == first.details


def test_metrics_real_path_ranking_is_bounded_and_tie_breaks_by_job_id(artifact, tax):
    query = {
        "language": "en",
        "skills": [
            {"skill": name, "evidence": {"start": 0, "end": 1, "snippet_redacted": ""}}
            for name in ("Python", "SQL")
        ],
        "years_experience": None,
        "preferences": None,
        "taxonomy_version": tax.taxonomy_version,
    }
    result = evaluate.rank_query(artifact, query, tax)
    assert result["abstained"] is False
    ranked = result["ranked_job_ids"]
    assert len(ranked) == 16
    assert len(set(ranked)) == 16
    assert result["retrieval_version"] == "retrieval_v1"
    assert result["rerank_version"] == "rerank_v1"
    assert result["salary_version"] == "salary_v1"
    # Deterministic and identical to calling the real retrieve+rerank path.
    assert evaluate.rank_query(artifact, query, tax)["ranked_job_ids"] == ranked
    retrieval_result = retrieval.retrieve(
        artifact,
        query,
        offers=None,
        config=retrieval.get_default_retrieval_config(),
        top_n=evaluate.EVAL_RETRIEVAL_TOP_N,
        backend="pure",
    )
    ranking_result = ranking.rerank(
        artifact,
        query,
        retrieval_result,
        offers=None,
        config=ranking.get_default_rerank_config(),
        top_k=evaluate.EVAL_RERANK_TOP_K,
        as_of=artifact["data_date"],
        backend="pure",
    )
    assert ranked == [item["job_id"] for item in ranking_result.recommendations]
    # Ties break by job_id: a byte-identical duplicate profile ranks right after
    # the lower job_id (same scores, deterministic ordering).
    modified = copy.deepcopy(artifact)
    duplicate = copy.deepcopy(modified["model"]["offer_index"][0])
    original_id = duplicate["job_id"]
    duplicate["job_id"] = "synth-offer-00"
    modified["model"]["offer_index"].append(duplicate)
    tied = evaluate.rank_query(modified, query, tax)["ranked_job_ids"]
    assert set(tied) == set(ranked) | {"synth-offer-00"}
    assert tied.index("synth-offer-00") + 1 == tied.index(original_id)
    # No signal abstains explicitly (real retrieval path).
    empty_query = {
        "language": None,
        "skills": [],
        "years_experience": None,
        "preferences": None,
        "taxonomy_version": tax.taxonomy_version,
    }
    empty = evaluate.rank_query(artifact, empty_query, tax)
    assert empty["abstained"] is True
    assert empty["abstention_reason"] == "no_known_skills"
    assert empty["ranked_job_ids"] == []
    with pytest.raises(evaluate.EvaluationError):
        evaluate.rank_query({"model": {}}, query, tax)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.rank_query(
            artifact,
            {
                "language": None,
                "skills": [
                    {"skill": "", "evidence": {"start": 0, "end": 0, "snippet_redacted": ""}}
                ],
                "years_experience": None,
                "preferences": None,
                "taxonomy_version": tax.taxonomy_version,
            },
            tax,
        )


def test_metrics_core_evaluation_is_offline_and_numpy_free(
    bank, artifact, tax, thresholds_config, monkeypatch, capsys
):
    def imported_parts(text):
        modules = set()
        parts = set()

        def record(name):
            modules.add(name)
            parts.update(part for part in name.split(".") if part)

        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    record(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if module:
                    record(module)
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    record(f"{module}.{alias.name}" if module else alias.name)
        return modules, parts

    forbidden_modules = {
        "numpy",
        "pandas",
        "pyspark",
        "spark",
        "databricks",
        "ai_extraction",
        "mlflow",
        "requests",
        "urllib",
        "http",
        "socket",
        "subprocess",
        "embedding",
        "Prepare_Gold",
    }
    source = (PACKAGE_DIR / "evaluate.py").read_text(encoding="utf-8")
    _imported_modules, imported = imported_parts(source)
    assert imported.isdisjoint(forbidden_modules), imported & forbidden_modules
    # The AST check must catch internal submodules imported via ``from``.
    _probe_modules, probe_parts = imported_parts(
        "from cv_recommender import embedding\n"
        "from cv_recommender.embedding import build_model_sections\n"
        "from cv_recommender import Prepare_Gold, ai_extraction\n"
        "import cv_recommender.embedding\n"
    )
    assert probe_parts & forbidden_modules == {"embedding", "Prepare_Gold", "ai_extraction"}

    def blocked_io(*args, **kwargs):
        raise AssertionError("disk or network access attempted during core evaluation")

    # Warm the bundled versioned configs (retrieval/rerank/salary) before the
    # block: the evaluator itself reads no file and opens no socket while scoring.
    retrieval.get_default_retrieval_config()
    ranking.get_default_rerank_config()
    salary.get_default_salary_config()

    with monkeypatch.context() as patch:
        patch.setattr(socket, "socket", blocked_io)
        patch.setattr(builtins, "open", blocked_io)
        patch.setattr(Path, "read_text", blocked_io)
        patch.setattr(Path, "write_text", blocked_io)
        outcome = evaluate.evaluate_bank(bank, artifact, tax, thresholds_config)
    assert outcome.report["passed"] is True
    assert outcome.report["metrics"]["determinism_ok"] is True

    real_import = builtins.__import__

    def blocked_import(name, *args, **kwargs):
        if name == "numpy" or name.startswith("numpy."):
            raise ImportError("numpy blocked for the pure evaluation path")
        return real_import(name, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "__import__", blocked_import)
        rc = cli.main(
            [
                "eval",
                "--bank",
                str(BANK_DIR),
                "--artifact",
                str(ARTIFACT_FIXTURE),
                "--require-thresholds",
            ]
        )
    assert rc == 0
    captured = capsys.readouterr()
    assert "Evaluación válida" in captured.out


# --- CLI eval ----------------------------------------------------------------
def test_threshold_cli_eval_returns_zero_with_fixture_artifact(tmp_path):
    report_path = tmp_path / "eval_report.json"
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    completed = subprocess.run(
        [
            sys.executable,
            str(PACKAGE_DIR / "cli.py"),
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--require-thresholds",
            "--report",
            str(report_path),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    assert "Evaluación válida" in completed.stdout
    assert "umbrales cumplidos" in completed.stdout
    assert "Métricas:" in completed.stdout
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert schema.validate_eval_report(report) == []
    assert report["passed"] is True
    assert report["failures"] == []
    for key, value in EVAL_V2_METRICS.items():
        if key == "determinism_ok":
            assert report["metrics"][key] is True
        else:
            assert report["metrics"][key] == pytest.approx(value, abs=1e-6)
    report_text = report_path.read_text(encoding="utf-8")
    assert "Ingeniería" not in report_text
    assert "Python" not in report_text
    assert "@" not in report_text


def test_threshold_cli_eval_returns_one_when_thresholds_fail(
    tmp_path, thresholds_config, artifact, contract_config, capsys
):
    hardened = _hardened_thresholds(
        thresholds_config,
        recall_at_10={"min": 1.0},
        precision_at_5={"min": 1.0},
    )
    assert evaluate.validate_thresholds_config(hardened) == []
    thresholds_path = tmp_path / "hardened.json"
    _write_json(thresholds_path, hardened)
    report_path = tmp_path / "failed_report.json"
    rc = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--thresholds",
            str(thresholds_path),
            "--require-thresholds",
            "--report",
            str(report_path),
        ]
    )
    captured = capsys.readouterr()
    assert rc == 1
    assert "umbrales no cumplidos" in captured.out
    assert "recall_at_10" in captured.out
    assert captured.err == ""
    failed_report = json.loads(report_path.read_text(encoding="utf-8"))
    assert schema.validate_eval_report(failed_report) == []
    assert failed_report["passed"] is False
    assert failed_report["failures"]
    # Without --require-thresholds a valid evaluation exits 0 even if the gate fails.
    rc = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--thresholds",
            str(thresholds_path),
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0
    assert "umbrales no cumplidos" in captured.out

    degraded_path = tmp_path / "degraded_artifact.json"
    degraded = _degraded_artifact(artifact)
    assert contract.validate_artifact(
        degraded,
        contract_config,
        raw_bytes=contract.canonical_json_bytes(degraded),
        today=TODAY,
    ) == []
    _write_canonical(degraded_path, degraded)
    rc = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(degraded_path),
            "--require-thresholds",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 1
    assert "umbrales no cumplidos" in captured.out


def test_threshold_cli_eval_report_is_schema_valid_and_deterministic(
    tmp_path, artifact, bank, tax, thresholds_config, capsys
):
    first_path = tmp_path / "first.json"
    second_path = tmp_path / "second.json"
    for path in (first_path, second_path):
        rc = cli.main(
            [
                "eval",
                "--bank",
                str(BANK_DIR),
                "--artifact",
                str(ARTIFACT_FIXTURE),
                "--require-thresholds",
                "--report",
                str(path),
            ]
        )
        assert rc == 0
        capsys.readouterr()
    first_bytes = first_path.read_bytes()
    assert first_bytes == second_path.read_bytes()
    report = contract.loads_strict(first_bytes.decode("utf-8"))
    assert schema.validate_eval_report(report) == []
    expected = evaluate.evaluate_bank(bank, artifact, tax, thresholds_config).report
    assert report == expected
    assert first_bytes.endswith(b"\n")
    assert b"\r" not in first_bytes


def test_threshold_cli_eval_returns_two_on_impossible_inputs(
    tmp_path, artifact, contract_config, bank, manifest_raw, capsys
):
    bad_artifact_path = tmp_path / "bad_artifact.json"
    invalid_contract = copy.deepcopy(artifact)
    invalid_contract["description_clean"] = "forbidden"
    _write_json(bad_artifact_path, invalid_contract)
    invalid_json_path = tmp_path / "invalid.json"
    invalid_json_path.write_text("{", encoding="utf-8")
    mismatch_path = tmp_path / "thresholds_mismatch.json"
    _write_json(
        mismatch_path,
        _valid_artifact(artifact, thresholds_version="thresholds_v2"),
    )
    tax_mismatch_path = tmp_path / "taxonomy_mismatch.json"
    _write_json(
        tax_mismatch_path,
        _valid_artifact(artifact, taxonomy_version="taxonomy_v9"),
    )
    bad_thresholds_path = tmp_path / "bad_thresholds.json"
    _write_json(bad_thresholds_path, {"thresholds_version": "thresholds_v1"})
    unemitted_thresholds = copy.deepcopy(
        evaluate.get_default_thresholds_config()
    )
    unemitted_thresholds["metric_bounds"].pop("abstention_accuracy")
    unemitted_thresholds["metric_bounds"]["abstention_rate"] = {"max": 1.0}
    unemitted_thresholds["baseline"]["metrics"].pop("abstention_accuracy")
    unemitted_thresholds["baseline"]["metrics"]["abstention_rate"] = 0.210526
    unemitted_thresholds_path = tmp_path / "unemitted_thresholds.json"
    _write_json(unemitted_thresholds_path, unemitted_thresholds)

    bad_bank_dir = tmp_path / "bad-bank"
    bad_bank_dir.mkdir()
    bad_manifest = copy.deepcopy(manifest_raw)
    bad_manifest["cases"] = [copy.deepcopy(manifest_raw["cases"][0])]
    bad_manifest["cases"][0]["expected_skills"] = ["Python"]
    (bad_bank_dir / "cv-bad.txt").write_text(
        (BANK_DIR / "cv-no-signal-es.txt").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    bad_manifest["cases"][0]["file"] = "cv-bad.txt"
    _write_json(bad_bank_dir / "manifest.json", bad_manifest)
    assert (
        evaluate.load_bank(bad_bank_dir).cases[0].case_id
        == manifest_raw["cases"][0]["case_id"]
    )

    invocations = [
        ["--bank", str(tmp_path / "missing-bank"), "--artifact", str(ARTIFACT_FIXTURE)],
        ["--bank", str(bad_bank_dir), "--artifact", str(ARTIFACT_FIXTURE)],
        ["--bank", str(BANK_DIR), "--artifact", str(tmp_path / "missing.json")],
        ["--bank", str(BANK_DIR), "--artifact", str(invalid_json_path)],
        ["--bank", str(BANK_DIR), "--artifact", str(bad_artifact_path)],
        [
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--thresholds",
            str(bad_thresholds_path),
        ],
        [
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--thresholds",
            str(unemitted_thresholds_path),
        ],
        ["--bank", str(BANK_DIR), "--artifact", str(mismatch_path)],
        ["--bank", str(BANK_DIR), "--artifact", str(tax_mismatch_path)],
    ]
    for argv in invocations:
        rc = cli.main(["eval", *argv])
        captured = capsys.readouterr()
        assert rc == 2, argv
        assert "Evaluación imposible" in captured.err, argv
    # A valid contract artifact with a mismatched thresholds version is impossible
    # for evaluation, not a contract failure.
    assert contract.validate_artifact(
        contract.loads_strict(mismatch_path.read_text(encoding="utf-8")),
        contract_config,
        today=TODAY,
    ) == []
    assert contract.validate_artifact(
        contract.loads_strict(tax_mismatch_path.read_text(encoding="utf-8")),
        contract_config,
        today=TODAY,
    ) == []
    assert evaluate.load_bank(BANK_DIR).bank_version == bank.bank_version


# --- T-13: realistic evaluation (real path, splits, segments, leakage) ------
def test_eval_leakage_holdout_origin_is_never_indexed(artifact, tax, profiles, bank):
    queries = evaluate.generate_skill_holdout(profiles, tax, bank.holdout_seed)
    assert len(queries) == 15
    profile_by_job = {profile.job_id: profile for profile in profiles}
    for item in queries:
        origin = item["job_id"]
        query = {
            "language": None,
            "skills": [
                {
                    "skill": name,
                    "evidence": {"start": 0, "end": 0, "snippet_redacted": ""},
                }
                for name in item["query_skills"]
            ],
            "years_experience": None,
            "preferences": None,
            "taxonomy_version": tax.taxonomy_version,
        }
        # The old design scored the origin inside its own index: it always
        # ranked first (self-leakage).
        leaked = evaluate.rank_query(artifact, query, tax)
        assert leaked["ranked_job_ids"].index(origin) + 1 == 1
        # The leakage-free evaluation index excludes the origin offer.
        index = [profile for profile in profiles if profile.job_id != origin]
        assert all(profile.job_id != origin for profile in index)
        assert len(index) == len(profiles) - 1
        clean = evaluate.rank_query(artifact, query, tax, offers=index)
        assert origin not in clean["ranked_job_ids"]
        assert set(clean["ranked_job_ids"]) == set(profile_by_job) - {origin}
    outcome = evaluate.evaluate_bank(bank, artifact, tax, None)
    holdout = outcome.details["holdout"]
    assert holdout["leakage_free"] is True
    assert holdout["origin_excluded"] is True
    assert holdout["queries_generated"] == 15
    assert holdout["queries_evaluated"] == 14
    assert len(holdout["queries"]) == 15
    assert all(record["origin_excluded"] is True for record in holdout["queries"])
    assert all(record["origin_in_ranking"] is False for record in holdout["queries"])
    assert outcome.report["holdout_metrics"]["leakage_free"] is True
    assert outcome.report["holdout_metrics"]["origin_excluded"] is True


def test_eval_split_assignment_is_deterministic_and_stratified(bank):
    splits = evaluate.assign_bank_splits(bank.cases)
    assert set(splits) == {case.case_id for case in bank.cases}
    assert splits == evaluate.assign_bank_splits(list(reversed(bank.cases)))
    assert set(splits.values()) <= set(evaluate.EVAL_SPLITS)
    counts = {name: 0 for name in evaluate.EVAL_SPLITS}
    signal_counts = {name: 0 for name in evaluate.EVAL_SPLITS}
    negative_counts = {name: 0 for name in evaluate.EVAL_SPLITS}
    for case in bank.cases:
        split = splits[case.case_id]
        counts[split] += 1
        if case.kind == "signal":
            signal_counts[split] += 1
        else:
            negative_counts[split] += 1
    assert counts == {"calibration": 7, "validation": 6, "test": 6}
    assert signal_counts == {"calibration": 5, "validation": 5, "test": 5}
    # Negative cases (ood + no_signal) spread across the three splits.
    assert sorted(negative_counts.values()) == [1, 1, 2]
    assert sum(counts.values()) == len(bank.cases)
    # An explicit split in the manifest always wins.
    explicit = [
        evaluate.BankCase(
            case_id=case.case_id,
            file=case.file,
            language=case.language,
            kind=case.kind,
            expected_role=case.expected_role,
            expected_skills=case.expected_skills,
            expected_country=case.expected_country,
            expect_abstention=case.expect_abstention,
            text=case.text,
            split="test",
        )
        for case in bank.cases
    ]
    assert set(evaluate.assign_bank_splits(explicit).values()) == {"test"}
    bad = [
        evaluate.BankCase(
            case_id="bad-split",
            file=bank.cases[0].file,
            language="en",
            kind="signal",
            expected_role="Data Engineer",
            expected_skills=("Python",),
            expected_country="Spain",
            expect_abstention=False,
            text="Python SQL",
            split="holdout",
        )
    ]
    with pytest.raises(evaluate.EvaluationError):
        evaluate.assign_bank_splits(bad)
    for bad_seed in (-1, True, "20261231", 1.5):
        with pytest.raises(evaluate.EvaluationError):
            evaluate.assign_bank_splits(bank.cases, seed=bad_seed)
    job_ids = ["synth-offer-%02d" % index for index in range(1, 16)]
    holdout_splits = [evaluate.assign_holdout_split(job_id) for job_id in job_ids]
    assert set(holdout_splits) <= set(evaluate.EVAL_SPLITS)
    assert holdout_splits == [
        evaluate.assign_holdout_split(job_id) for job_id in job_ids
    ]
    assert len(set(holdout_splits)) == 3


def test_eval_split_filter_changes_query_set_and_report(artifact, tax, bank, outcome):
    assert outcome.details["splits"]["available"] == {
        "calibration": 7,
        "validation": 6,
        "test": 6,
    }
    assert outcome.details["splits"]["selected"] == list(evaluate.EVAL_SPLITS)
    validation = evaluate.evaluate_bank(bank, artifact, tax, None, splits=["validation"])
    details = validation.details
    assert details["splits"]["selected"] == ["validation"]
    assert details["cases_total"] == 6
    assert details["cases_signal"] == 5
    assert all(record["split"] == "validation" for record in details["cases"])
    assert all(query["split"] == "validation" for query in details["queries"])
    assert details["signal_queries"] == 5
    assert details["holdout_queries"] == 9
    assert all(
        evaluate.assign_holdout_split(record["job_id"]) == "validation"
        for record in details["holdout"]["queries"]
    )
    assert validation.report["metrics"]["skill_coverage"] == pytest.approx(0.88, abs=1e-6)
    assert validation.report["metrics"]["recall_at_10"] == pytest.approx(0.9, abs=1e-6)
    assert schema.validate_eval_report(validation.report) == []
    calibration = evaluate.evaluate_bank(bank, artifact, tax, None, splits=["calibration"])
    assert calibration.details["cases_total"] == 7
    assert calibration.details["cases_signal"] == 5
    assert calibration.details["holdout_queries"] == 3
    assert calibration.report["metrics"]["skill_coverage"] < 0.8
    test_split = evaluate.evaluate_bank(bank, artifact, tax, None, splits=["test"])
    assert test_split.details["cases_total"] == 6
    assert test_split.details["holdout_queries"] == 3
    union = evaluate.evaluate_bank(
        bank, artifact, tax, None, splits=["calibration", "test"]
    )
    assert union.details["cases_total"] == 7 + 6
    assert union.report["metrics"] != calibration.report["metrics"]
    for bad in (["bogus"], [], "validation"):
        with pytest.raises(evaluate.EvaluationError):
            evaluate.evaluate_bank(bank, artifact, tax, None, splits=bad)


def test_eval_segment_filter_narrows_bank_cases_and_drops_holdout(artifact, tax, bank):
    es_only = evaluate.evaluate_bank(
        bank, artifact, tax, None, segments={"language": "es"}
    )
    details = es_only.details
    assert details["segments"] == {"language": "es"}
    assert details["cases_total"] == 9
    assert details["cases_signal"] == 7
    assert all(record["language"] == "es" for record in details["cases"])
    assert details["holdout_queries"] == 0
    assert details["holdout"]["queries"] == []
    assert es_only.report["holdout_metrics"]["queries"] == 0
    assert es_only.report["holdout_metrics"]["leakage_free"] is True
    assert sorted(es_only.report["segment_metrics"]["language"]) == ["es"]
    assert es_only.report["segment_metrics"]["language"]["es"]["n"] == 7
    assert schema.validate_eval_report(es_only.report) == []
    # A selection without signal queries is rejected explicitly.
    with pytest.raises(evaluate.EvaluationError):
        evaluate.evaluate_bank(bank, artifact, tax, None, segments={"kind": "ood"})
    for bad in ({"unknown": "x"}, {"language": ""}, {"language": 3}, "language=es"):
        with pytest.raises(evaluate.EvaluationError):
            evaluate.evaluate_bank(bank, artifact, tax, None, segments=bad)


def test_eval_diagnostics_segment_metrics_n_and_deterministic_bootstrap(artifact, tax, bank, outcome):
    report = outcome.report
    segments = report["segment_metrics"]
    assert set(segments) == {"language", "role", "seniority", "style"}
    bank_queries = [query for query in outcome.details["queries"] if query["source"] == "bank"]
    for field in ("language", "role", "seniority", "style"):
        assert sum(entry["n"] for entry in segments[field].values()) == len(bank_queries)
        for label, entry in segments[field].items():
            assert entry["n"] >= 1
            assert set(entry["metrics"]) == set(evaluate.SEGMENT_METRIC_KEYS)
            for metric, stats in entry["metrics"].items():
                assert set(stats) == {"value", "ci_low", "ci_high"}
                assert 0.0 <= stats["ci_low"] <= stats["value"] <= stats["ci_high"] <= 1.0
                values = [
                    query["metrics"][metric]
                    for query in bank_queries
                    if query["segment"][field] == label
                ]
                assert stats["value"] == pytest.approx(sum(values) / len(values), abs=2e-6)
    # The v1 bank has no style/seniority labels: they stay explicit and honest.
    assert list(segments["style"]) == ["unspecified"]
    assert list(segments["seniority"]) == ["unspecified"]
    assert sorted(segments["language"]) == ["en", "es"]
    assert schema.validate_eval_report(report) == []
    # Bootstrap primitive: deterministic, bounded, degenerate cases handled.
    assert evaluate.bootstrap_ci([]) == {"value": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    assert evaluate.bootstrap_ci([0.4]) == {"value": 0.4, "ci_low": 0.4, "ci_high": 0.4}
    first = evaluate.bootstrap_ci([0.0, 1.0, 1.0, 0.5], replicas=200, seed=7, label="x")
    second = evaluate.bootstrap_ci([0.0, 1.0, 1.0, 0.5], replicas=200, seed=7, label="x")
    assert first == second
    assert 0.0 <= first["ci_low"] <= first["value"] <= first["ci_high"] <= 1.0
    assert first["value"] == pytest.approx(0.625, abs=1e-6)
    assert evaluate.bootstrap_ci([0.0] * 4, replicas=10, seed=1, label="zero") == {
        "value": 0.0,
        "ci_low": 0.0,
        "ci_high": 0.0,
    }
    # Same evaluation -> identical segment metrics (deterministic).
    again = evaluate.evaluate_bank(bank, artifact, tax, None).report["segment_metrics"]
    assert _canonical(again) == _canonical(segments)


def test_eval_diagnostics_block_per_query_and_report(artifact, tax, bank, outcome):
    assert "diagnostics" not in outcome.report
    assert "diagnostics" not in evaluate.evaluate_bank(bank, artifact, tax, None).report
    diagnosed = evaluate.evaluate_bank(bank, artifact, tax, None, diagnostics=True)
    report = diagnosed.report
    assert schema.validate_eval_report(report) == []
    block = report["diagnostics"]
    assert block["evaluation_version"] == "eval_v2"
    assert block["queries_total"] == 30
    assert block["bank_queries"] == 15
    assert block["holdout_queries"] == 15
    records = block["queries"]
    assert len(records) == 30
    assert len({record["query_id"] for record in records}) == 30
    failed = [record for record in records if record["failure_reason"] is not None]
    assert block["failed_queries"] == len(failed) > 0
    assert sum(block["failure_counts"].values()) == block["failed_queries"]
    for reason, count in block["failure_counts"].items():
        assert sum(1 for record in failed if record["failure_reason"] == reason) == count
    for record in records:
        assert set(record) == {
            "query_id",
            "source",
            "split",
            "segment",
            "skills",
            "query_skill_coverage",
            "relevant_total",
            "relevant_by_role",
            "relevant_by_country",
            "first_relevant_rank",
            "abstained",
            "abstention_reason",
            "metrics",
            "failure_reason",
        }
        assert record["split"] in evaluate.EVAL_SPLITS
        assert record["abstained"] is False
        assert record["abstention_reason"] is None
        coverage = record["query_skill_coverage"]
        assert coverage["covered"] <= coverage["total"]
        assert set(coverage) == {"covered", "total", "rate"}
        assert coverage["rate"] == pytest.approx(
            coverage["covered"] / coverage["total"], abs=1e-6
        )
        metrics = record["metrics"]
        assert set(metrics) == set(evaluate.SEGMENT_METRIC_KEYS)
        if record["failure_reason"] is None:
            assert record["first_relevant_rank"] == 1
            assert metrics["mrr"] == 1.0
        elif record["failure_reason"] == "no_relevant_offers":
            assert record["relevant_total"] == 0
            assert record["first_relevant_rank"] is None
            assert metrics == {name: 0.0 for name in evaluate.SEGMENT_METRIC_KEYS}
        else:
            assert record["failure_reason"].startswith("first_relevant_rank:")
            rank = int(record["failure_reason"].split(":", 1)[1])
            assert record["first_relevant_rank"] == rank > 1
            assert metrics["mrr"] == pytest.approx(1.0 / rank, abs=1e-6)
            assert record["relevant_total"] > 0
    bank_records = [record for record in records if record["source"] == "bank"]
    holdout_records = [record for record in records if record["source"] == "holdout"]
    assert len(bank_records) == 15 and len(holdout_records) == 15
    assert all(record["segment"] is not None for record in bank_records)
    assert all(record["segment"] is None for record in holdout_records)
    assert all(record["relevant_by_country"] is not None for record in bank_records)
    assert all(record["relevant_by_country"] is None for record in holdout_records)
    for record in bank_records:
        totals = record["relevant_by_role"]
        assert totals["grade1"] + totals["grade2"] == record["relevant_total"]
        country = record["relevant_by_country"]
        assert country["same_country"] == totals["grade2"]
        assert country["other_countries"] == totals["grade1"]
    assert _canonical(diagnosed.details["diagnostics"]) == _canonical(block)


def test_eval_uses_real_retrieval_ranking_path(artifact, tax, bank, outcome):
    assert evaluate.EVALUATION_VERSION == "eval_v2"
    assert not hasattr(evaluate, "rank_offers")
    case = next(case for case in bank.cases if case.case_id == "de-es")
    extraction = extract_cv(case.text, tax)
    query = extraction.to_cv_query()
    retrieval_result = retrieval.retrieve(
        artifact,
        query,
        offers=None,
        config=retrieval.get_default_retrieval_config(),
        top_n=evaluate.EVAL_RETRIEVAL_TOP_N,
        backend="pure",
    )
    ranking_result = ranking.rerank(
        artifact,
        query,
        retrieval_result,
        offers=None,
        config=ranking.get_default_rerank_config(),
        top_k=evaluate.EVAL_RERANK_TOP_K,
        as_of=artifact["data_date"],
        backend="pure",
    )
    ranked_ids = [item["job_id"] for item in ranking_result.recommendations]
    assert evaluate.rank_query(artifact, query, tax)["ranked_job_ids"] == ranked_ids
    relevance = {}
    for profile in evaluate.offer_profiles_from_artifact(artifact):
        if profile.role_category != case.expected_role:
            continue
        relevance[profile.job_id] = 2 if profile.country == case.expected_country else 1
    relevant_ids = set(relevance)
    manual = {
        "recall_at_10": evaluate.recall_at_k(ranked_ids, relevant_ids, evaluate.RECALL_K),
        "precision_at_5": evaluate.precision_at_k(ranked_ids, relevant_ids, evaluate.PRECISION_K),
        "mrr": evaluate.reciprocal_rank(ranked_ids, relevant_ids),
        "ndcg_at_10": evaluate.ndcg_at_k(ranked_ids, relevance, evaluate.NDCG_K),
    }
    recorded = next(
        record
        for record in outcome.details["queries"]
        if record["query_id"] == f"case:{case.case_id}"
    )
    for name in evaluate.SEGMENT_METRIC_KEYS:
        assert recorded["metrics"][name] == pytest.approx(manual[name], abs=1e-6)
    assert recorded["metrics"]["mrr"] == 1.0
    # Preferences are hard filters plus rerank components through the real path.
    preferences_query = dict(query)
    preferences_query["preferences"] = {"country": "Spain"}
    filtered = evaluate.rank_query(artifact, preferences_query, tax)
    assert filtered["filters_applied"]["filters"] == {"country": ["Spain"]}
    assert (
        filtered["filters_applied"]["eligible_offers"]
        < filtered["filters_applied"]["total_offers"]
    )
    by_id = {
        profile.job_id: profile
        for profile in evaluate.offer_profiles_from_artifact(artifact)
    }
    assert all(by_id[job_id].country == "Spain" for job_id in filtered["ranked_job_ids"])
    # years_experience feeds the seniority component of the rerank config.
    experienced_query = dict(query)
    experienced_query["years_experience"] = 12.0
    assert evaluate.rank_query(artifact, experienced_query, tax)["ranked_job_ids"]


def test_eval_bank_manifest_optional_t13_fields(tmp_path, manifest_raw, artifact, tax, bank):
    manifest = copy.deepcopy(manifest_raw)
    signal = next(case for case in manifest["cases"] if case["kind"] == "signal")
    signal.update(
        {
            "split": "test",
            "style": "bullets",
            "expected_seniority": "Senior",
            "years_experience": 6.0,
            "preferences": {"country": "Spain", "min_salary_eur": 30000},
        }
    )
    assert evaluate.validate_bank_manifest(manifest) == []
    directory = tmp_path / "bank"
    directory.mkdir()
    for case in manifest["cases"]:
        shutil.copyfile(BANK_DIR / case["file"], directory / case["file"])
    _write_json(directory / "manifest.json", manifest)
    loaded = evaluate.load_bank(directory)
    chosen = next(case for case in loaded.cases if case.case_id == signal["case_id"])
    assert chosen.split == "test"
    assert chosen.style == "bullets"
    assert chosen.expected_seniority == "Senior"
    assert chosen.years_experience == 6.0
    assert chosen.preferences == {"country": "Spain", "min_salary_eur": 30000}
    other = next(case for case in loaded.cases if case.case_id != signal["case_id"])
    assert other.split is None and other.style is None and other.preferences is None
    bad_changes = [
        {"split": "holdout"},
        {"style": "bad\nstyle"},
        {"style": ""},
        {"expected_seniority": 3},
        {"years_experience": 81},
        {"years_experience": -1},
        {"years_experience": "6"},
        {"preferences": {"country": "Spain", "unknown": 1}},
        {"preferences": {"min_salary_eur": 2_000_000}},
        {"preferences": {"country": ""}},
        {"preferences": "Spain"},
    ]
    for change in bad_changes:
        payload = copy.deepcopy(manifest)
        next(
            case for case in payload["cases"] if case["case_id"] == signal["case_id"]
        ).update(change)
        assert evaluate.validate_bank_manifest(payload), change
    # The v1 manifest stays untouched and optional-free.
    assert all(
        "split" not in case and "style" not in case for case in manifest_raw["cases"]
    )


def test_eval_case_years_and_preferences_reach_the_real_path(artifact, tax, bank):
    signal = next(case for case in bank.cases if case.case_id == "ae-en")
    preferences_case = evaluate.BankCase(
        case_id="ae-en-es-pref",
        file=signal.file,
        language=signal.language,
        kind="signal",
        expected_role=signal.expected_role,
        expected_skills=signal.expected_skills,
        expected_country=signal.expected_country,
        expect_abstention=False,
        text=signal.text,
        split="validation",
        style="prose",
        expected_seniority="Senior",
        years_experience=6.0,
        preferences={"country": "Spain"},
    )
    sub_bank = evaluate.SyntheticBank(
        bank_version="tmp_bank", holdout_seed=bank.holdout_seed, cases=(preferences_case,)
    )
    outcome = evaluate.evaluate_bank(sub_bank, artifact, tax, None, diagnostics=True)
    record = outcome.details["queries"][0]
    assert record["query_id"] == "case:ae-en-es-pref"
    assert record["split"] == "validation"
    assert record["segment"] == {
        "language": "en",
        "role": "Analytics Engineer",
        "seniority": "Senior",
        "style": "prose",
    }
    # The country preference is a hard filter: relevance shrinks to Spain offers.
    assert record["relevant_total"] == 1
    assert record["relevant_by_country"] == {"same_country": 1, "other_countries": 0}
    assert outcome.details["cases"][0]["years_experience"] == 6.0
    assert outcome.details["cases"][0]["preferences"] == {"country": "Spain"}
    assert outcome.report["segment_metrics"]["seniority"]["Senior"]["n"] == 1
    assert outcome.report["segment_metrics"]["style"]["prose"]["n"] == 1
    uncut = evaluate.BankCase(
        case_id="ae-en-all",
        file=signal.file,
        language=signal.language,
        kind="signal",
        expected_role=signal.expected_role,
        expected_skills=signal.expected_skills,
        expected_country=signal.expected_country,
        expect_abstention=False,
        text=signal.text,
        split="validation",
    )
    all_bank = evaluate.SyntheticBank(
        bank_version="tmp_bank", holdout_seed=bank.holdout_seed, cases=(uncut,)
    )
    all_outcome = evaluate.evaluate_bank(all_bank, artifact, tax, None)
    assert all_outcome.details["queries"][0]["relevant_total"] == 2
    assert all_outcome.details["queries"][0]["segment"]["seniority"] == "unspecified"
    assert all_outcome.details["queries"][0]["segment"]["style"] == "unspecified"


def test_eval_holdout_generator_is_bounded_for_large_corpora(profiles, tax):
    full = evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED)
    assert len(full) == 15
    assert (
        evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED, max_queries=15)
        == full
    )
    assert evaluate.HOLDOUT_MAX_QUERIES >= 15
    bounded = evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED, max_queries=4)
    assert len(bounded) == 4
    assert bounded == evaluate.generate_skill_holdout(
        list(reversed(profiles)), tax, HOLDOUT_SEED, max_queries=4
    )
    full_ids = [item["job_id"] for item in full]
    bounded_ids = [item["job_id"] for item in bounded]
    assert bounded_ids == sorted(bounded_ids)
    assert bounded_ids == [full_ids[0], full_ids[3], full_ids[7], full_ids[11]]
    for bad in (0, -1, True, "4", 1.5):
        with pytest.raises(evaluate.EvaluationError):
            evaluate.generate_skill_holdout(profiles, tax, HOLDOUT_SEED, max_queries=bad)


def test_eval_real_report_v1_compatibility_and_optional_blocks(
    artifact, bank, thresholds_config
):
    metrics = dict(EVAL_V2_METRICS)
    v1_report = evaluate.build_report(
        artifact=artifact,
        bank_version=bank.bank_version,
        thresholds_version=thresholds_config["thresholds_version"],
        metrics=metrics,
        thresholds=thresholds_config,
    )
    assert set(v1_report) == REPORT_KEYS
    assert schema.validate_eval_report(v1_report) == []
    assert "evaluation_version" not in v1_report
    bad_blocks = [
        ("evaluation_version", 1),
        ("holdout_metrics", {"queries": 1}),
        ("holdout_metrics", "nope"),
        ("segment_metrics", {"unknown": {}}),
        ("segment_metrics", {"language": {"es": {"n": 1}}}),
        (
            "segment_metrics",
            {
                "language": {
                    "es": {
                        "n": 1,
                        "metrics": {
                            "mrr": {"value": 1.0, "ci_low": 0.5, "ci_high": 0.7}
                        },
                    }
                }
            },
        ),
        (
            "segment_metrics",
            {
                "language": {
                    "es": {
                        "n": 1,
                        "metrics": {
                            "accuracy": {"value": 1.0, "ci_low": 1.0, "ci_high": 1.0}
                        },
                    }
                }
            },
        ),
        ("diagnostics", {"queries_total": 1}),
        (
            "diagnostics",
            {
                "queries_total": 1,
                "bank_queries": 1,
                "holdout_queries": 0,
                "failed_queries": 0,
                "failure_counts": {"x": -1},
                "queries": [],
            },
        ),
    ]
    for key, value in bad_blocks:
        payload = copy.deepcopy(v1_report)
        payload[key] = value
        assert schema.validate_eval_report(payload), (key, value)
    good = copy.deepcopy(v1_report)
    good["evaluation_version"] = "eval_v2"
    good["holdout_metrics"] = dict(EVAL_V2_HOLDOUT_METRICS)
    good["segment_metrics"] = {
        "language": {
            "es": {
                "n": 1,
                "metrics": {"mrr": {"value": 1.0, "ci_low": 1.0, "ci_high": 1.0}},
            }
        }
    }
    assert schema.validate_eval_report(good) == []


def test_cli_eval_split_and_diagnostics_options(tmp_path, capsys):
    report_path = tmp_path / "validation_report.json"
    rc = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--split",
            "validation",
            "--diagnostics",
            "--report",
            str(report_path),
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0, captured.err
    assert captured.err == ""
    assert "Evaluación válida" in captured.out
    assert "evaluation_version=eval_v2" in captured.out
    assert "Selección: splits=validation" in captured.out
    assert "Holdout sin fuga (leave-one-out)" in captured.out
    assert "Diagnóstico: consultas=14, banco=5, holdout=9" in captured.out
    assert "Segmento language:" in captured.out
    assert "fallo holdout:synth-offer-11: first_relevant_rank:3" in captured.out
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert schema.validate_eval_report(report) == []
    assert report["evaluation_version"] == "eval_v2"
    assert "diagnostics" in report and "segment_metrics" in report and "holdout_metrics" in report
    expected = evaluate.evaluate_bank(
        evaluate.load_bank(BANK_DIR),
        contract.loads_strict(ARTIFACT_FIXTURE.read_bytes().decode("utf-8")),
        taxonomy.load_taxonomy(),
        evaluate.get_default_thresholds_config(),
        splits=["validation"],
        diagnostics=True,
    ).report
    assert report == expected

    # Repeated --split unions the selections; --segment filters bank cases.
    rc = cli.main(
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
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0
    assert "Selección: splits=calibration,validation" in captured.out
    rc = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--segment",
            "language=es",
            "--diagnostics",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0
    assert "Selección: segmentos=language=es" in captured.out
    assert "Diagnóstico: consultas=7, banco=7, holdout=0" in captured.out


def test_cli_eval_split_thresholds_and_errors(tmp_path, capsys):
    # Calibration alone misses skill_coverage >= 0.80 (honest split signal).
    rc = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--split",
            "calibration",
            "--require-thresholds",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 1
    assert "umbrales no cumplidos" in captured.out
    assert "skill_coverage" in captured.out
    rc = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_FIXTURE),
            "--split",
            "test",
            "--require-thresholds",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0
    assert "umbrales cumplidos" in captured.out
    impossible = [
        ["--split", "holdout"],
        ["--split", "validation", "--segment", "unknown=x"],
        ["--split", "validation", "--segment", "language"],
        ["--split", "validation", "--segment", "language="],
        ["--segment", "kind=ood"],
    ]
    for extra in impossible:
        rc = cli.main(
            [
                "eval",
                "--bank",
                str(BANK_DIR),
                "--artifact",
                str(ARTIFACT_FIXTURE),
                *extra,
            ]
        )
        captured = capsys.readouterr()
        assert rc == 2, extra
        assert "Evaluación imposible" in captured.err, extra


def test_real_corpus_audit_builder_is_sanitized_and_deterministic(contract_config):
    from cv_recommender import corpus_audit

    roles = ["Data Engineer", "Data Analyst & BI", "Data Scientist", "Other"]
    records = []
    pairs = []
    for index in range(1, 41):
        job_id = "90000000%d" % index  # 9-digit ids like the real false positives
        records.append(
            {
                "job_id": job_id,
                "role_category": roles[index % 4],
                "seniority": "Senior" if index % 2 else "Junior",
                "country": "Spain" if index % 3 else "Netherlands",
                "work_mode": "Remote" if index % 2 else "Hybrid",
                "posted_date": "2026-12-%02d" % (1 + index % 15),
                "salary_min_eur": float(30000 + index * 100) if index % 4 else None,
                "salary_max_eur": float(40000 + index * 100) if index % 4 else None,
                "salary_mid_eur": float(35000 + index * 100) if index % 4 else None,
            }
        )
        for skill in (["Python", "SQL"], ["Python", "Power BI"], ["Unknown Skill", "Python"], [])[
            index % 4
        ]:
            pairs.append({"job_id": job_id, "skill": skill})
    skills_by_job = {}
    for pair in pairs:
        skills_by_job.setdefault(pair["job_id"], []).append(pair["skill"])
    taxonomy_skills = ["Python", "SQL", "Power BI", "Spark"]
    report = corpus_audit.build_audit_report(
        records=records,
        skill_pairs=pairs,
        taxonomy_skills=taxonomy_skills,
        sample={
            "fetched": 40,
            "scanned": 30,
            "indexed": 28,
            "skipped_unsafe": 2,
            "skip_reasons": {"contract_scanner": 2},
        },
        data_date="2026-12-16",
        generated_at="2026-12-31T00:00:00Z",
        catalog="job_offers_dev",
        prior_runs=[
            {
                "run_id": "7b87376a49f34da6a642a08c60b2dae5",
                "status": "FINISHED",
                "params": {
                    "model_version": "v20261216-e9e0a589",
                    "data_date": "2026-12-16",
                    "description_clean": "leak",
                },
                "metrics": {"recall_at_10": 0.771111, "mrr": 0.625163, "secret": 1.0},
            },
            {
                # MLflow run ids are operational identifiers too: a long digit
                # run must survive the sanitizer (same rule as ops run ids).
                "run_id": "202612310000123456789",
                "status": "FINISHED",
                "params": {"model_version": "v20261216-c0df61e1"},
                "metrics": {"recall_at_10": 0.05},
            },
            {"run_id": "bad id with spaces", "status": "FINISHED", "metrics": {}},
        ],
        ops_runs=[
            {
                "run_id": "490782787207524",
                "run_status": "ok",
                "model_version": "v20261216-d25f82ea",
                "data_date": "2026-12-16",
                "gate_status": "rejected",
                "recall_at_10": 0.771111,
                "offers_indexed": 1000,
                "alerts": ["gate_rejected", "freshness_stale"],
                "gate_reason": "free text should be dropped",
            }
        ],
    )
    assert report["audit_version"] == corpus_audit.AUDIT_VERSION
    assert report["sanitized"] is True
    assert report["offers_total"] == 40
    assert report["distributions"]["role_category"]["total"] == 40
    assert report["distributions"]["role_category"]["distinct"] == 4
    assert report["skills"]["pairs_total"] == 60
    assert report["skills"]["unknown_skill_rate"] == pytest.approx(10 / 60, abs=1e-6)
    assert report["salary"]["offers_with_usable_salary"] == 30
    assert report["salary"]["coverage"] == pytest.approx(0.75, abs=1e-6)
    assert report["sample"]["skipped_unsafe"] == 2
    assert report["sample"]["skipped_rate_scanned"] == pytest.approx(2 / 30, abs=1e-6)
    assert report["sample"]["skipped_rate_fetched"] == pytest.approx(2 / 40, abs=1e-6)
    assert "description_clean" not in json.dumps(report)
    assert "secret" not in json.dumps(report)
    assert "gate_reason" not in json.dumps(report)
    assert report["prior_runs"][0]["metrics"] == {
        "recall_at_10": 0.771111,
        "mrr": 0.625163,
    }
    assert report["prior_runs"][0]["run_id"] == "7b87376a49f34da6a642a08c60b2dae5"
    # MLflow run ids use the same identifier sanitizer as ops run ids.
    assert report["prior_runs"][1]["run_id"] == "202612310000123456789"
    assert report["prior_runs"][1]["metrics"] == {"recall_at_10": 0.05}
    assert report["prior_runs"][2]["run_id"] == ""
    assert report["ops_runs"][0]["metrics"] == {"recall_at_10": 0.771111}
    assert report["ops_runs"][0]["counts"] == {"offers_indexed": 1000}
    assert report["ops_runs"][0]["run_id"] == "490782787207524"
    assert features.scan_forbidden_content(report, contract_config) == []
    assert corpus_audit.safe_label("+34 600 123 456") == corpus_audit.UNSPECIFIED_LABEL
    assert corpus_audit.safe_label("900000001") == corpus_audit.UNSPECIFIED_LABEL
    assert corpus_audit.safe_label("user@example.invalid") == corpus_audit.UNSPECIFIED_LABEL
    assert corpus_audit.safe_label("2026-12-16", "") == "2026-12-16"
    # Operational run ids are long digit strings: kept as identifiers, sanitized
    # of anything that is not an identifier character.
    assert corpus_audit._safe_identifier("490782787207524") == "490782787207524"
    assert corpus_audit._safe_identifier("7b87376a49f34da6a642a08c60b2dae5") == (
        "7b87376a49f34da6a642a08c60b2dae5"
    )
    assert corpus_audit._safe_identifier("user@example.invalid") == ""
    assert corpus_audit._safe_identifier("bad id with spaces") == ""

    first = corpus_audit.build_fixture(
        records,
        skills_by_job=skills_by_job,
        taxonomy_skills=taxonomy_skills,
        data_date="2026-12-16",
        generated_at="2026-12-31T00:00:00Z",
        max_profiles=12,
    )
    second = corpus_audit.build_fixture(
        list(reversed(records)),
        skills_by_job=skills_by_job,
        taxonomy_skills=taxonomy_skills,
        data_date="2026-12-16",
        generated_at="2026-12-31T00:00:00Z",
        max_profiles=12,
    )
    assert first["manifest"] == second["manifest"]
    assert first["profiles"] == second["profiles"]
    manifest = first["manifest"]
    profiles = first["profiles"]
    assert manifest["corpus_version"] == corpus_audit.FIXTURE_VERSION == "real_corpus_v1"
    assert manifest["profiles"] == len(profiles) <= 12
    assert manifest["profiles_sha256"] == hashlib.sha256(first["profiles_bytes"]).hexdigest()
    assert manifest["profiles_bytes"] == len(first["profiles_bytes"])
    assert [profile["job_id"] for profile in profiles] == [
        "real-%04d" % index for index in range(1, len(profiles) + 1)
    ]
    serialized = json.dumps(profiles)
    assert "90000000" not in serialized  # original job ids never leave the sampler
    for profile in profiles:
        assert set(profile) == set(corpus_audit.FIXTURE_PROFILE_FIELDS)
        assert set(profile) <= set(corpus_audit.FIXTURE_PROFILE_FIELDS)
        assert profile["skills"]
        assert all(skill in taxonomy_skills for skill in profile["skills"])
    assert features.scan_forbidden_content(manifest, contract_config) == []
    assert features.scan_forbidden_content({"profiles": profiles}, contract_config) == []
    # Byte bound trims the sample deterministically.
    bounded = corpus_audit.build_fixture(
        records,
        skills_by_job=skills_by_job,
        taxonomy_skills=taxonomy_skills,
        data_date="2026-12-16",
        generated_at="2026-12-31T00:00:00Z",
        max_profiles=12,
        max_bytes=600,
    )
    assert len(bounded["profiles_bytes"]) <= 600
    assert bounded["manifest"]["trimmed_by_size"] > 0
    assert bounded["manifest"]["profiles"] == len(bounded["profiles"])


def test_real_corpus_fixture_is_pseudonymized_and_scans_clean(contract_config):
    from cv_recommender import corpus_audit

    directory = PACKAGE_DIR / "fixtures" / "real_corpus"
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    payload = (directory / manifest["profiles_file"]).read_bytes()
    profiles = [
        json.loads(line)
        for line in payload.decode("utf-8").splitlines()
        if line.strip()
    ]
    assert manifest["corpus_version"] == corpus_audit.FIXTURE_VERSION == "real_corpus_v1"
    assert manifest["profiles"] == len(profiles) > 0
    assert manifest["profiles"] <= corpus_audit.FIXTURE_MAX_PROFILES
    assert payload == corpus_audit.profiles_to_jsonl(profiles)
    assert manifest["profiles_bytes"] == len(payload) <= corpus_audit.FIXTURE_MAX_BYTES
    assert manifest["profiles_sha256"] == hashlib.sha256(payload).hexdigest()
    assert schema.check_date(manifest["data_date"], "data_date") == []
    assert "pseudonym" in manifest["privacy"]
    assert "job_id" in manifest["fields"]
    assert manifest["fields"] == list(corpus_audit.FIXTURE_PROFILE_FIELDS)
    assert [profile["job_id"] for profile in profiles] == [
        "real-%04d" % index for index in range(1, len(profiles) + 1)
    ]
    for profile in profiles:
        assert set(profile) == set(corpus_audit.FIXTURE_PROFILE_FIELDS)
        assert profile["skills"]
        assert profile["role_category"] and profile["country"]
        for forbidden in ("title", "company", "job_url", "url", "description"):
            assert forbidden not in profile
    assert features.scan_forbidden_content(manifest, contract_config) == []
    # Privacy scan covers every sampled profile (not a sample of the sample).
    assert features.scan_forbidden_content({"profiles": profiles}, contract_config) == []
    for field in ("role_category", "country", "seniority", "work_mode"):
        assert sum(
            entry["count"] for entry in manifest["distribution"][field]["top"]
        ) + manifest["distribution"][field]["other_count"] == len(profiles)
    assert manifest["salary"]["profiles_with_salary"] + (
        len(profiles) - manifest["salary"]["profiles_with_salary"]
    ) == len(profiles)


def test_real_corpus_fixture_is_not_git_ignored():
    """The pseudonymized fixture must stay versionable (regression guard).

    ``profiles.jsonl`` matches the global ``*.jsonl`` ignore rule; the explicit
    negation in ``.gitignore`` keeps it out of the ignore list so the atomic
    commit really includes the 600-profile fixture that ``manifest.json``
    hashes.
    """
    directory = PACKAGE_DIR / "fixtures" / "real_corpus"
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    profile_path = directory / manifest["profiles_file"]
    assert profile_path.is_file()
    relative = profile_path.relative_to(REPO_ROOT).as_posix()
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "*.jsonl" in gitignore
    assert f"!{relative}" in gitignore
    negation = gitignore.index(f"!{relative}")
    assert negation > gitignore.index("*.jsonl")
    git = shutil.which("git")
    if not (git and (REPO_ROOT / ".git").exists()):
        return  # exported tree without git metadata: the rule check above stands
    ignored = subprocess.run(
        [git, "check-ignore", "-q", "--", relative],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ignored.returncode == 1, ignored.stdout + ignored.stderr
    tracked = subprocess.run(
        [git, "ls-files", "--error-unmatch", "--", relative],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    untracked = subprocess.run(
        [git, "ls-files", "--others", "--exclude-standard", "--", relative],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert tracked.returncode == 0 or relative in untracked.stdout.splitlines()


def test_real_notebook_trainer_isolation_and_audit_helpers_structure():
    """AST guard for the dev run #1 regression (audit helpers inside _trainer).

    The T-13 audit helpers must live at ``_run_build`` level, never nested
    inside ``_trainer``, and no audit helper may assign a local named
    ``result`` (that shadowed the ``TrainingResult`` and degraded the run).
    """
    notebook = json.loads(
        (NOTEBOOKS_DIR / "cv_recommender_build.ipynb").read_text(encoding="utf-8")
    )
    code_cells = [
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    ]
    assert len(code_cells) >= 3
    for cell in code_cells:
        compile(cell, "notebook-cell", "exec")
    combined = "\n".join(code_cells)
    for forbidden in ("spark.sql(", "%sql", "description_clean", "today=None"):
        assert forbidden not in combined
    cell = next(text for text in code_cells if "def _run_build" in text)
    tree = ast.parse(cell)
    run_build = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_run_build"
    )
    helpers = {
        node.name: node
        for node in run_build.body
        if isinstance(node, ast.FunctionDef)
    }
    # _trainer is exactly: train -> capture -> return the TrainingResult.
    trainer = helpers["_trainer"]
    assert [type(stmt).__name__ for stmt in trainer.body] == [
        "Assign",
        "Assign",
        "Return",
    ]
    assert isinstance(trainer.body[0].targets[0], ast.Name)
    assert trainer.body[0].targets[0].id == "result"
    assert isinstance(trainer.body[0].value, ast.Call)
    assert ast.unparse(trainer.body[0].value.func) == "training.train_candidate"
    assert ast.unparse(trainer.body[1].targets[0]).replace("'", '"') == (
        'captured_result["result"]'
    )
    assert isinstance(trainer.body[2].value, ast.Name)
    assert trainer.body[2].value.id == "result"
    assert not any(
        isinstance(node, (ast.FunctionDef, ast.ClassDef))
        for node in ast.walk(trainer)
        if node is not trainer
    )
    # Audit helpers are siblings of _trainer at _run_build level, no nesting.
    for name in (
        "_audit_full_corpus",
        "_prior_mlflow_runs",
        "_prior_ops_rows",
        "_write_audit_files",
        "_run_corpus_audit",
    ):
        assert name in helpers, name
        nested = [
            child.name
            for child in ast.walk(helpers[name])
            if isinstance(child, ast.FunctionDef) and child is not helpers[name]
        ]
        assert nested == [], (name, nested)
    # _run_corpus_audit returns audit_summary and never shadows `result`.
    audit = helpers["_run_corpus_audit"]
    assigned = {
        target.id
        for node in ast.walk(audit)
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    assert "audit_summary" in assigned
    assert "result" not in assigned
    assert any(
        isinstance(node, ast.Return)
        and isinstance(node.value, ast.Name)
        and node.value.id == "audit_summary"
        for node in ast.walk(audit)
    )
    # _write_audit_files returns (written_paths, files) so the artifacts can
    # travel in summary.audit.files.
    assert any(
        isinstance(node, ast.Return)
        and isinstance(node.value, ast.Tuple)
        and len(node.value.elts) == 2
        for node in ast.walk(helpers["_write_audit_files"])
    )
    # The build attaches the audit to `summary`, never to `result`.
    audit_assignments = [
        stmt
        for stmt in run_build.body
        if isinstance(stmt, ast.Assign)
        and ast.unparse(stmt.targets[0]).replace("'", '"') == 'summary["audit"]'
    ]
    assert len(audit_assignments) == 1
    value = audit_assignments[0].value
    assert isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
    assert value.func.id == "_run_corpus_audit"
    # The final cell exits with the full summary (audit.files included) while
    # stdout prints a compact copy without the fixture payload.
    last_cell = code_cells[-1]
    assert "try:" in last_cell and "except Exception as exc:" in last_cell
    assert "dbutils.notebook.exit(json.dumps(summary" in last_cell
    assert 'if key != "files"' in last_cell
    assert "print(json.dumps(_printable" in last_cell


def test_eval_leakage_flags_are_derived_from_holdout_records(
    artifact, tax, bank, monkeypatch
):
    clean = evaluate.evaluate_bank(bank, artifact, tax, None, splits=["validation"])
    records = clean.details["holdout"]["queries"]
    assert records
    assert all(record["origin_excluded"] is True for record in records)
    assert all(record["origin_in_ranking"] is False for record in records)
    assert clean.report["holdout_metrics"]["leakage_free"] is True
    assert clean.report["holdout_metrics"]["origin_excluded"] is True
    assert clean.details["holdout"]["leakage_free"] is True
    assert clean.details["holdout"]["origin_excluded"] is True
    real_rank = evaluate._rank_with_context

    def leaky_rank(context, query, *, offers=None):
        result = real_rank(context, query, offers=offers)
        if offers is not None:
            excluded = sorted(
                {profile.job_id for profile in context.profiles}
                - {profile.job_id for profile in offers}
            )
            if excluded:
                result = dict(result)
                result["ranked_job_ids"] = [excluded[0]] + list(
                    result["ranked_job_ids"]
                )
        return result

    with monkeypatch.context() as patch:
        patch.setattr(evaluate, "_rank_with_context", leaky_rank)
        leaked = evaluate.evaluate_bank(bank, artifact, tax, None, splits=["validation"])
    # A simulated regression (origin back in the ranking) is reported honestly:
    # the index still excludes it, but the evaluation is no longer leakage-free.
    assert leaked.report["holdout_metrics"]["origin_excluded"] is True
    assert leaked.report["holdout_metrics"]["leakage_free"] is False
    assert leaked.details["holdout"]["origin_excluded"] is True
    assert leaked.details["holdout"]["leakage_free"] is False
    leaked_records = leaked.details["holdout"]["queries"]
    assert any(record["origin_in_ranking"] is True for record in leaked_records)
    assert all(record["origin_excluded"] is True for record in leaked_records)
