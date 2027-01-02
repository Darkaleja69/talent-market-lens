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
import dataclasses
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
    report,
    retrieval,
    salary,
    schema,
    taxonomy,
    training,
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
EVAL_V2_HOLDOUT_METRICS = {
    "queries": 11,
    "queries_total": 15,
    "queries_skipped_no_relevant": 1,
    "abstained_queries": 0,
    "leakage_free": True,
    "origin_excluded": True,
    "ranking_depth": 50,
    "recall_at_10": 0.782051,
    "precision_at_5": 0.509091,
    "mrr": 0.75303,
    "ndcg_at_10": 0.681996,
    "hidden_skill_recovery_at_5": 0.818182,
}
# Explicit evaluation of all three splits (kept for CLI --split regressions);
# T-17 selects rerank_v2 through the artifact ranking_version.
EVAL_V2_ALL_SPLITS_METRICS = {
    "recall_at_10": 0.966667,
    "precision_at_5": 0.4,
    "mrr": 1.0,
    "ndcg_at_10": 0.896384,
    "skill_coverage": 0.827586,
    "unknown_skill_rate": 0.036364,
    "abstention_accuracy": 1.0,
    "determinism_ok": True,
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
    # The frozen v1 fixture bank/artifact regression anchors keep taxonomy v1;
    # T-17 activates taxonomy v2 by default (covered by the v2 tests below).
    return taxonomy.load_taxonomy(taxonomy_version="v1")


@pytest.fixture(scope="module")
def contract_config():
    return contract.load_config(PACKAGE_DIR)


@pytest.fixture(scope="module")
def thresholds_config():
    return evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1")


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
    assert evaluate.THRESHOLDS_VERSION == "thresholds_v2"
    loaded_v1 = evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1")
    assert loaded_v1 == thresholds_config == evaluate.get_thresholds_config("thresholds_v1")
    assert set(thresholds_config) == {"thresholds_version", "metric_bounds", "baseline"}
    assert thresholds_config["thresholds_version"] == "thresholds_v1"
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
    # T-17 default: thresholds_v2 with explicit v2 provenance (bank, taxonomy,
    # configs and calibration/validation splits; the test split is reserved).
    default = evaluate.load_thresholds_config(CONFIG_DIR)
    assert default == evaluate.get_default_thresholds_config()
    assert default["thresholds_version"] == "thresholds_v2"
    assert evaluate.validate_thresholds_config(default) == []
    assert set(default["metric_bounds"]) == EVAL_METRIC_KEYS
    assert default["metric_bounds"] == {
        "recall_at_10": {"min": 0.25},
        "precision_at_5": {"min": 0.22},
        "mrr": {"min": 0.4},
        "ndcg_at_10": {"min": 0.25},
        "skill_coverage": {"min": 0.6},
        "unknown_skill_rate": {"max": 0.08},
        "abstention_accuracy": {"min": 0.9},
        "determinism_ok": {"equals": True},
    }
    v2_baseline = default["baseline"]
    assert v2_baseline["bank_version"] == "synthetic_cvs_v2"
    assert v2_baseline["splits"] == ["calibration", "validation"]
    assert v2_baseline["taxonomy_version"] == "v2"
    assert v2_baseline["configs"] == {
        "features": "features_v2",
        "ranking": "ranking_v2",
        "retrieval": "retrieval_v2",
        "rerank": "rerank_v2",
    }
    assert evaluate.check_thresholds(v2_baseline["metrics"], default) == []
    assert v2_baseline["metrics"]["unknown_skill_rate"] == pytest.approx(0.06591)
    assert v2_baseline["metrics"]["abstention_accuracy"] == 1.0
    assert v2_baseline["metrics"]["determinism_ok"] is True
    # The bundled configs are returned as independent copies.
    mutated = evaluate.get_default_thresholds_config()
    mutated["metric_bounds"]["mrr"]["min"] = 0.0
    assert evaluate.load_thresholds_config(CONFIG_DIR)["metric_bounds"]["mrr"]["min"] == 0.4
    mutated_v1 = evaluate.get_thresholds_config("thresholds_v1")
    mutated_v1["metric_bounds"]["mrr"]["min"] = 0.0
    assert evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1")["metric_bounds"]["mrr"]["min"] == 0.85


def test_thresholds_v2_validation_requires_v2_provenance_and_rejects_test_split():
    default = evaluate.load_thresholds_config(CONFIG_DIR)
    assert default["thresholds_version"] == "thresholds_v2"
    assert evaluate.validate_thresholds_config(default) == []
    v1 = evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1")
    assert evaluate.validate_thresholds_config(v1) == []

    def mutated(mutator):
        payload = copy.deepcopy(default)
        mutator(payload)
        return payload

    bad_payloads = [
        mutated(lambda c: c.update({"thresholds_version": "thresholds_v3"})),
        mutated(lambda c: c["baseline"].update({"bank_version": "synthetic_cvs_v1"})),
        mutated(lambda c: c["baseline"].update({"taxonomy_version": "v1"})),
        mutated(
            lambda c: c["baseline"].update(
                {
                    "configs": {
                        "features": "features_v1",
                        "ranking": "ranking_v2",
                        "retrieval": "retrieval_v2",
                        "rerank": "rerank_v2",
                    }
                }
            )
        ),
        mutated(
            lambda c: c["baseline"].update(
                {"splits": ["calibration", "validation", "test"]}
            )
        ),
        mutated(lambda c: c["baseline"].update({"splits": ["calibration"]})),
        mutated(lambda c: c["baseline"].pop("splits")),
        mutated(lambda c: c["baseline"].pop("taxonomy_version")),
        mutated(lambda c: c["baseline"].pop("configs")),
        mutated(lambda c: c["baseline"]["metrics"].update({"recall_at_10": 0.1})),
        mutated(lambda c: c["metric_bounds"].update({"recall_at_10": {"min": 0.9}})),
        mutated(lambda c: c["baseline"].update({"extra_provenance": True})),
    ]
    for payload in bad_payloads:
        errors = evaluate.validate_thresholds_config(payload)
        assert errors, payload
    test_split_errors = evaluate.validate_thresholds_config(
        mutated(
            lambda c: c["baseline"].update(
                {"splits": ["calibration", "validation", "test"]}
            )
        )
    )
    assert any("test" in error and "reservado" in error for error in test_split_errors)


def test_thresholds_validation_rejects_bad_keys_types_versions_and_ranges(thresholds_config):
    def mutate(mutator):
        payload = copy.deepcopy(thresholds_config)
        mutator(payload)
        return payload

    cases = [
        mutate(lambda c: c.update({"extra": 1})),
        mutate(lambda c: c.pop("baseline")),
        mutate(lambda c: c.update({"thresholds_version": "thresholds_v3"})),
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
        evaluate.load_thresholds_config(directory, "thresholds_v1")
    (directory / "thresholds_v1.json").write_text(
        '{"thresholds_version": "thresholds_v1", "thresholds_version": "thresholds_v1"}',
        encoding="utf-8",
    )
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(directory, "thresholds_v1")
    bad = copy.deepcopy(thresholds_config)
    bad["unexpected"] = True
    _write_json(directory / "thresholds_v1.json", bad)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(directory, "thresholds_v1")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(tmp_path / "missing", "thresholds_v1")
    _write_json(directory / "thresholds_v1.json", thresholds_config)
    assert evaluate.load_thresholds_config(directory, "thresholds_v1") == thresholds_config
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v3")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.get_thresholds_config("thresholds_v3")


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
    invalid["thresholds_version"] = "thresholds_v3"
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
    assert details["cases_total"] == 13
    assert details["cases_signal"] == 10
    assert details["cases_ood"] == 1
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
        "correct": 13,
        "total": 13,
        "abstained": 3,
        "abstention_rate": pytest.approx(3 / 13, abs=1e-6),
    }
    assert outcome.report["metrics"]["abstention_accuracy"] == 1.0
    assert details["unknown"] == {"unknown_count": 3, "candidate_count": 103}
    assert outcome.report["metrics"]["unknown_skill_rate"] == pytest.approx(
        3 / 103, abs=1e-6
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
    assert artifact["thresholds_version"] == "thresholds_v1"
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
        config=features.load_features_config(CONFIG_DIR, "v1"),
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
    assert len(queries) == details["retrieval_queries"] == 22
    bank_queries = [query for query in queries if query["source"] == "bank"]
    holdout_queries = [query for query in queries if query["source"] == "holdout"]
    assert len(bank_queries) == details["signal_queries"] == 10
    assert len(holdout_queries) == details["holdout_queries"] == 12
    assert len({query["query_id"] for query in queries}) == 22
    holdout = details["holdout"]
    assert holdout["seed"] == HOLDOUT_SEED
    assert holdout["leakage_free"] is True and holdout["origin_excluded"] is True
    assert holdout["queries_generated"] == 15
    assert holdout["queries_selected"] == 12
    assert holdout["queries_evaluated"] == 11
    assert holdout["queries_skipped_no_relevant"] == 1
    assert holdout["abstained_queries"] == 0
    holdout_records = holdout["queries"]
    assert len(holdout_records) == 12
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
    assert report_holdout["queries"] == 11
    assert report_holdout["leakage_free"] is True
    assert report_holdout["hidden_skill_recovery_at_5"] == pytest.approx(0.818182, abs=1e-6)
    assert report_holdout["recall_at_10"] == pytest.approx(0.782051, abs=1e-6)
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
    assert details["cases_total"] == 13
    assert details["retrieval_queries"] == 22
    assert details["skill_coverage"]["covered"] == 76
    assert details["skill_coverage"]["total"] == 97
    assert details["skill_coverage"]["indexable_skills"] == 40
    assert report["metrics"]["skill_coverage"] == pytest.approx(76 / 97, abs=1e-6)
    bank_queries = [
        query for query in details["queries"] if query["source"] == "bank"
    ]
    assert len(bank_queries) == 10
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
    assert report["metrics"]["unknown_skill_rate"] == pytest.approx(3 / 103, abs=1e-6)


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
    # Default calibration+validation honestly misses skill_coverage >= 0.80.
    assert report["passed"] is False
    assert report["failures"] == ["skill_coverage=0.783505 < mínimo 0.8"]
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
            bank,
            artifact,
            taxonomy.load_taxonomy(taxonomy_version="v1"),
            evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1"),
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
        "tax = taxonomy.load_taxonomy(taxonomy_version=artifact['taxonomy_version'])\n"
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
    assert result["retrieval_version"] == "retrieval_v2"
    assert result["rerank_version"] == "rerank_v2"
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
        outcome = evaluate.evaluate_bank(
            bank, artifact, tax, thresholds_config, splits=["validation"]
        )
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
                "--split",
                "validation",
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
            "--split",
            "calibration",
            "--split",
            "validation",
            "--split",
            "test",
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
    for key, value in EVAL_V2_ALL_SPLITS_METRICS.items():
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
                "--split",
                "calibration",
                "--split",
                "validation",
                "--split",
                "test",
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
    expected = evaluate.evaluate_bank(
        bank, artifact, tax, thresholds_config, splits=list(evaluate.EVAL_SPLITS)
    ).report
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
        _valid_artifact(artifact, thresholds_version="thresholds_v9"),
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
    assert holdout["queries_evaluated"] == 11
    assert len(holdout["queries"]) == 12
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
    assert outcome.details["splits"]["selected"] == list(
        evaluate.DEFAULT_EVAL_SPLITS
    )
    assert outcome.details["splits"]["selected"] == ["calibration", "validation"]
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
    assert details["cases_total"] == 5
    assert details["cases_signal"] == 4
    assert all(record["language"] == "es" for record in details["cases"])
    assert details["holdout_queries"] == 0
    assert details["holdout"]["queries"] == []
    assert es_only.report["holdout_metrics"]["queries"] == 0
    assert es_only.report["holdout_metrics"]["leakage_free"] is True
    assert sorted(es_only.report["segment_metrics"]["language"]) == ["es"]
    assert es_only.report["segment_metrics"]["language"]["es"]["n"] == 4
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
    assert block["queries_total"] == 22
    assert block["bank_queries"] == 10
    assert block["holdout_queries"] == 12
    records = block["queries"]
    assert len(records) == 22
    assert len({record["query_id"] for record in records}) == 22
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
    assert len(bank_records) == 10 and len(holdout_records) == 12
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


def test_eval_uses_real_retrieval_ranking_path(artifact, tax, bank):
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
    full_outcome = evaluate.evaluate_bank(
        bank, artifact, tax, None, splits=list(evaluate.EVAL_SPLITS)
    )
    recorded = next(
        record
        for record in full_outcome.details["queries"]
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
        taxonomy.load_taxonomy(taxonomy_version="v1"),
        evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1"),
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
    assert "Diagnóstico: consultas=4, banco=4, holdout=0" in captured.out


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


def test_eval_bank_manifest_allowlist_eval_splits_and_jsonl_loader(
    tmp_path, manifest_raw, bank, artifact, tax
):
    assert bank.eval_splits == evaluate.DEFAULT_EVAL_SPLITS == (
        "calibration",
        "validation",
    )
    assert bank.relevance_rule is None
    signal_case = next(
        case for case in manifest_raw["cases"] if case["case_id"] == "de-en"
    )
    no_signal_case = next(
        case for case in manifest_raw["cases"] if case["kind"] == "no_signal"
    )
    # Unknown manifest keys and bad eval_splits/relevance values are rejected.
    for key, value in (
        ("extra", 1),
        ("eval_splits", []),
        ("eval_splits", ["validation", "validation"]),
        ("eval_splits", ["holdout"]),
        ("eval_splits", ["test"]),
        ("eval_splits", ["calibration", "test"]),
        ("eval_splits", ["validation", "test"]),
        ("eval_splits", "validation"),
        ("relevance_rule", "unknown_rule"),
        ("relevance_rule", 3),
        ("cvs_file", "../evil.jsonl"),
        ("cvs_file", "cvs.txt"),
        ("cvs_file", "sub/cvs.jsonl"),
        ("taxonomy_version", ""),
        ("taxonomy_version", "v2\nv3"),
        ("generator_version", 4),
        ("split_counts", {"unknown": 1}),
        ("split_counts", {"calibration": -1}),
        ("split_counts", {"calibration": True}),
        ("split_counts", "3"),
    ):
        payload = copy.deepcopy(manifest_raw)
        payload[key] = value
        assert evaluate.validate_bank_manifest(payload), (key, value)
    for bad_splits in (["test"], ["calibration", "test"], ["validation", "test"]):
        bad_payload = copy.deepcopy(manifest_raw)
        bad_payload["eval_splits"] = bad_splits
        errors = evaluate.validate_bank_manifest(bad_payload)
        assert any(
            "test" in error and "reservado" in error for error in errors
        ), (bad_splits, errors)
    optional_keys = {
        "eval_splits": ["calibration", "validation"],
        "relevance_rule": "skills_role_bounded_v1",
        "taxonomy_version": "v2",
        "cvs_file": "cvs.jsonl",
        "generator_version": "synthetic_cvs_v2_generator_v1",
        "split_counts": {"calibration": 1, "validation": 1},
    }
    payload = copy.deepcopy(manifest_raw)
    payload.update(optional_keys)
    for case in payload["cases"]:
        case.pop("file", None)
        case["id"] = case.pop("case_id")
        case["expected_abstention"] = case.pop("expect_abstention")
        case.pop("kind", None)
    assert evaluate.validate_bank_manifest(payload) == []
    # Case aliases are mutually exclusive.
    ambiguous = copy.deepcopy(payload)
    ambiguous["cases"][0]["case_id"] = ambiguous["cases"][0]["id"]
    assert evaluate.validate_bank_manifest(ambiguous)
    ambiguous = copy.deepcopy(payload)
    ambiguous["cases"][0]["expect_abstention"] = False
    assert evaluate.validate_bank_manifest(ambiguous)

    directory = tmp_path / "jsonl-bank"
    directory.mkdir()
    directory_payload = copy.deepcopy(payload)
    directory_payload["cases"] = [
        copy.deepcopy(next(item for item in payload["cases"] if item["id"] == signal_case["case_id"])),
        copy.deepcopy(next(item for item in payload["cases"] if item["id"] == no_signal_case["case_id"])),
    ]
    for item in directory_payload["cases"]:
        item["split"] = "validation"
    directory_payload["eval_splits"] = ["validation"]
    (directory / "cvs.jsonl").write_text(
        json.dumps(
            {"id": signal_case["case_id"], "content": (BANK_DIR / signal_case["file"]).read_text(encoding="utf-8")},
            ensure_ascii=False,
        )
        + "\n"
        + json.dumps(
            {"id": no_signal_case["case_id"], "content": (BANK_DIR / no_signal_case["file"]).read_text(encoding="utf-8")},
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    _write_json(directory / "manifest.json", directory_payload)
    loaded = evaluate.load_bank(directory)
    assert loaded.eval_splits == ("validation",)
    assert loaded.relevance_rule == "skills_role_bounded_v1"
    assert [case.case_id for case in loaded.cases] == [
        signal_case["case_id"],
        no_signal_case["case_id"],
    ]
    assert loaded.cases[0].kind == "signal"
    assert loaded.cases[0].expect_abstention is False
    assert loaded.cases[0].file == "cvs.jsonl"
    assert loaded.cases[1].kind == "ood"  # derived from expected_abstention true
    assert loaded.cases[1].expect_abstention is True
    assert loaded.cases[0].text == (BANK_DIR / signal_case["file"]).read_text(
        encoding="utf-8"
    )
    # The loaded eval_splits is honoured by the default evaluation selection.
    outcome = evaluate.evaluate_bank(loaded, artifact, tax, None)
    assert outcome.details["splits"]["selected"] == ["validation"]
    # Missing CV, duplicate id, empty/malformed/extra-key JSONL lines fail clearly.
    good_lines = (directory / "cvs.jsonl").read_text(encoding="utf-8")
    (directory / "cvs.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.load_bank(directory)
    (directory / "cvs.jsonl").write_text(
        good_lines + good_lines.splitlines()[0] + "\n", encoding="utf-8"
    )
    with pytest.raises(evaluate.EvaluationError) as excinfo:
        evaluate.load_bank(directory)
    assert "duplicado" in str(excinfo.value)
    for bad_text in ("{not json}\n", "\n", '{"id": "x"}\n', '{"id": "x", "content": "y"}\n'):
        (directory / "cvs.jsonl").write_text(bad_text, encoding="utf-8")
        with pytest.raises(evaluate.EvaluationError):
            evaluate.load_bank(directory)
    # v1 .txt files keep working; _BANK_FILE_RE accepts .txt and .jsonl only.
    assert evaluate._BANK_FILE_RE.match("cv-ae-en.txt")
    assert evaluate._BANK_FILE_RE.match("cvs.jsonl")
    assert not evaluate._BANK_FILE_RE.match("../cvs.jsonl")
    assert not evaluate._BANK_FILE_RE.match("cvs.md")


def test_eval_bank_manifest_rejects_null_or_empty_case_id_and_id(manifest_raw):
    for field_name in ("case_id", "id"):
        for bad_value, fragment in ((None, "nulo"), ("", "vacío")):
            payload = copy.deepcopy(manifest_raw)
            if field_name == "id":
                payload["cvs_file"] = "cvs.jsonl"
                for case in payload["cases"]:
                    case.pop("file", None)
                    case["id"] = case.pop("case_id")
                    case["expected_abstention"] = case.pop("expect_abstention")
            payload["cases"][0][field_name] = bad_value
            errors = evaluate.validate_bank_manifest(payload)
            assert errors, (field_name, bad_value)
            assert any(
                "case_id" in error and fragment in error for error in errors
            ), (field_name, bad_value, errors)
    # load_bank also rejects a v1 manifest with a null case_id.
    payload = copy.deepcopy(manifest_raw)
    payload["cases"][0]["case_id"] = None
    assert any(
        "case_id" in error and "nulo" in error
        for error in evaluate.validate_bank_manifest(payload)
    )


def test_eval_bilingual_case_keeps_segment_and_ranks_without_language(
    artifact, tax, monkeypatch
):
    text = (
        "Experiencia profesional con Python y SQL para proyectos de datos. "
        "Professional experience with Python and SQL and English."
    )
    extraction = extract_cv(text, tax)
    assert extraction.language in ("es", "en")
    case = evaluate.BankCase(
        case_id="bilingual-01",
        file="cvs.jsonl",
        language="bilingual",
        kind="signal",
        expected_role="Data Engineer",
        expected_skills=tuple(sorted(extraction.skill_names)),
        expected_country="Spain",
        expect_abstention=False,
        text=text,
        split="validation",
        style="mixed",
        expected_seniority="Senior",
        years_experience=5.0,
    )
    sub_bank = evaluate.SyntheticBank(
        bank_version="synthetic_cvs_v2",
        holdout_seed=7,
        cases=(case,),
        eval_splits=("validation",),
    )
    captured_queries = []
    real_rank = evaluate._rank_with_context

    def capturing_rank(context, query, *, offers=None):
        captured_queries.append(copy.deepcopy(query))
        return real_rank(context, query, offers=offers)

    with monkeypatch.context() as patch:
        patch.setattr(evaluate, "_rank_with_context", capturing_rank)
        outcome = evaluate.evaluate_bank(sub_bank, artifact, tax, None, diagnostics=True)
    assert schema.validate_eval_report(outcome.report) == []
    assert captured_queries
    assert all(query["language"] is None for query in captured_queries)
    assert outcome.details["cases"][0]["language"] == "bilingual"
    assert outcome.details["queries"][0]["segment"]["language"] == "bilingual"
    assert outcome.report["segment_metrics"]["language"]["bilingual"]["n"] == 1
    # schema keeps CvQuery languages to es/en (bilingual is a bank-only label).
    assert schema.LANGUAGES == ("es", "en")
    assert evaluate.BANK_LANGUAGES == ("es", "en", "bilingual")


def test_eval_relevance_rule_is_bounded_and_v1_rule_unchanged():
    profiles = []
    for index in range(30):
        profiles.append(
            schema.OfferProfile(
                job_id=f"offer-{index:03d}",
                role_category="Data Engineer",
                skills=("Python",),
                country="Spain" if index < 10 else "Netherlands",
                seniority="Senior",
            )
        )
    case = evaluate.BankCase(
        case_id="relevance-case",
        file="cvs.jsonl",
        language="en",
        kind="signal",
        expected_role="Data Engineer",
        expected_skills=("Python", "SQL"),
        expected_country="Spain",
        expect_abstention=False,
        text="Python SQL",
    )
    # v1 rule (no relevance_rule) is unchanged: all role offers, country graded.
    v1_grades, grade1, grade2, same_country = evaluate.case_relevance(
        profiles, case, None
    )
    assert len(v1_grades) == 30
    assert (grade1, grade2, same_country) == (20, 10, 10)
    assert sum(1 for grade in v1_grades.values() if grade == 2) == 10
    # Bounded rule: role + >=1 shared skill, grade 2 for same country or >=2
    # shared skills, cut deterministically to the top RELEVANCE_MAX.
    assert evaluate.RELEVANCE_MAX == 20
    bounded, grade1, grade2, same_country = evaluate.case_relevance(
        profiles, case, "skills_role_bounded_v1"
    )
    assert len(bounded) == evaluate.RELEVANCE_MAX == 20
    assert (grade1, grade2, same_country) == (10, 10, 10)
    expected_ids = [
        f"offer-{index:03d}" for index in range(10)
    ] + [f"offer-{index:03d}" for index in range(10, 20)]
    assert list(bounded) == sorted(expected_ids)
    assert all(bounded[job_id] == 2 for job_id in expected_ids[:10])
    assert all(bounded[job_id] == 1 for job_id in expected_ids[10:])
    # Order independent and deterministic.
    reversed_grades, *_ = evaluate.case_relevance(
        list(reversed(profiles)), case, "skills_role_bounded_v1"
    )
    assert reversed_grades == bounded
    # No shared skill -> no relevant offers; empty expected_skills falls back to role.
    no_shared = dataclasses.replace(case, expected_skills=("Kotlin",))
    assert evaluate.case_relevance(profiles, no_shared, "skills_role_bounded_v1")[0] == {}
    fallback = dataclasses.replace(case, expected_skills=())
    fallback_grades, fallback_g1, fallback_g2, _ = evaluate.case_relevance(
        profiles, fallback, "skills_role_bounded_v1"
    )
    assert len(fallback_grades) == 20
    assert (fallback_g1, fallback_g2) == (10, 10)
    # >=2 shared expected skills grades 2 even in another country.
    two_skill_profiles = [
        schema.OfferProfile(
            job_id="multi-01",
            role_category="Data Engineer",
            skills=("Python", "SQL"),
            country="Netherlands",
        ),
        schema.OfferProfile(
            job_id="multi-02",
            role_category="Data Engineer",
            skills=("Python",),
            country="Netherlands",
        ),
    ]
    two_skill_case = dataclasses.replace(
        case, expected_skills=("Python", "SQL"), expected_country="Spain"
    )
    grades, g1, g2, same = evaluate.case_relevance(
        two_skill_profiles, two_skill_case, "skills_role_bounded_v1"
    )
    assert grades == {"multi-01": 2, "multi-02": 1}
    assert (g1, g2, same) == (1, 1, 0)


def test_eval_small_index_skips_no_relevant_and_training_reserves_test(
    bank, artifact, tax, thresholds_config, offers
):
    good_text = "Python SQL"
    good_extraction = extract_cv(good_text, tax)
    good_case = evaluate.BankCase(
        case_id="good-case",
        file="cvs.jsonl",
        language="en",
        kind="signal",
        expected_role="Data Engineer",
        expected_skills=tuple(sorted(good_extraction.skill_names)),
        expected_country="Spain",
        expect_abstention=False,
        text=good_text,
        split="validation",
    )
    skipped_case = evaluate.BankCase(
        case_id="skipped-case",
        file="cvs.jsonl",
        language="en",
        kind="signal",
        expected_role="Data Engineer",
        expected_skills=("Design Thinking",),
        expected_country="Spain",
        expect_abstention=False,
        text="Design Thinking",
        split="validation",
    )
    two_bank = evaluate.SyntheticBank(
        bank_version="tmp_bank",
        holdout_seed=bank.holdout_seed,
        cases=(good_case, skipped_case),
        eval_splits=("validation",),
        relevance_rule="skills_role_bounded_v1",
    )
    outcome = evaluate.evaluate_bank(two_bank, artifact, tax, None, diagnostics=True)
    details = outcome.details
    assert details["cases_total"] == 2
    assert details["cases_signal"] == 2
    assert details["signal_queries"] == 1
    assert details["skipped_no_relevant"] == {"bank": 1, "holdout": 1}
    assert details["holdout_queries"] == 9
    bank_queries = [
        query for query in details["queries"] if query["source"] == "bank"
    ]
    assert [query["query_id"] for query in bank_queries] == ["case:good-case"]
    assert schema.validate_eval_report(outcome.report) == []
    assert outcome.report["metrics"]["determinism_ok"] is True
    assert outcome.report["segment_metrics"]["role"].get("Data Engineer")["n"] == 1
    only_skipped = dataclasses.replace(two_bank, cases=(skipped_case,))
    with pytest.raises(evaluate.EvaluationError) as excinfo:
        evaluate.evaluate_bank(only_skipped, artifact, tax, None)
    assert "no hay consultas de señal" in str(excinfo.value)

    # training.train_candidate: default eval_splits uses bank.eval_splits;
    # explicit eval_splits works and never allows test.
    train_base = dict(
        contract_config=contract.load_config(PACKAGE_DIR),
        features_config=features.load_features_config(CONFIG_DIR, "v1"),
        thresholds=thresholds_config,
        ranking_config=training.load_ranking_config(CONFIG_DIR, "ranking_v1"),
        data_date="2026-12-16",
        git_commit="1a2b3c4",
        trained_at="2026-12-16T02:30:00Z",
        backend="pure",
        today=TODAY,
    )
    for bad_splits in (
        ["test"],
        ["calibration", "validation", "test"],
        ["unknown"],
        [],
        "validation",
        (item for item in ["validation"]),
    ):
        with pytest.raises(training.TrainingError):
            training.train_candidate(
                offers, bank, tax, eval_splits=bad_splits, **train_base
            )
    validation_bank = dataclasses.replace(bank, eval_splits=("validation",))
    default_result = training.train_candidate(offers, validation_bank, tax, **train_base)
    explicit_result = training.train_candidate(
        offers, bank, tax, eval_splits=["validation"], **train_base
    )
    assert default_result.report["metrics"] == explicit_result.report["metrics"]
    assert default_result.report["metrics"]["recall_at_10"] == pytest.approx(
        0.9, abs=1e-6
    )
    assert default_result.report["metrics"]["skill_coverage"] == pytest.approx(
        0.88, abs=1e-6
    )
    assert default_result.report["passed"] is True
    # Default on the v1 bank (no eval_splits in manifest) = calibration+validation.
    default_two_splits = training.train_candidate(offers, bank, tax, **train_base)
    expected_eval = evaluate.evaluate_bank(
        bank,
        default_two_splits.artifact,
        tax,
        thresholds_config,
        splits=["calibration", "validation"],
    ).report
    assert default_two_splits.report["metrics"] == expected_eval["metrics"]
    assert "test" not in default_two_splits.report.get("details", {})
    # A bank whose eval_splits includes test is rejected by default by the
    # evaluator and by training; only an explicit splits=... (CLI --split test)
    # may evaluate the reserved split.
    test_bank = dataclasses.replace(bank, eval_splits=("calibration", "test"))
    with pytest.raises(evaluate.EvaluationError) as eval_excinfo:
        evaluate.evaluate_bank(test_bank, artifact, tax, None)
    assert "test" in str(eval_excinfo.value) and "reservado" in str(eval_excinfo.value)
    with pytest.raises(training.TrainingError) as excinfo:
        training.train_candidate(offers, test_bank, tax, **train_base)
    assert "test" in str(excinfo.value)
    test_only = dataclasses.replace(bank, eval_splits=("test",))
    with pytest.raises(evaluate.EvaluationError):
        evaluate.evaluate_bank(test_only, artifact, tax, None)
    assert evaluate.evaluate_bank(
        test_bank, artifact, tax, None, splits=["test"]
    ).report["passed"] is True


def test_real_notebook_bank_v2_eval_splits_and_corpus_policy_structure():
    """AST guard for the T-14 notebook wiring.

    Fixes bank_dir=synthetic_cvs_v2, the eval_splits widget default
    (calibration,validation) and its test/unknown rejection, the corpus policy
    calls (select_offers/apply_salary_plausibility/load_corpus_policy), the
    candidate multiplier limit and that eval_splits reaches build_and_publish
    without ever evaluating the reserved test split by default.
    """
    notebook = json.loads(
        (NOTEBOOKS_DIR / "cv_recommender_build.ipynb").read_text(encoding="utf-8")
    )
    code_cells = [
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    ]
    for cell in code_cells:
        compile(cell, "notebook-cell", "exec")
    tree = ast.parse("\n".join(code_cells))
    run_build = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_run_build"
    )
    # bank_dir points to the v2 fixture bank.
    bank_assign = next(
        node
        for node in ast.walk(run_build)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "bank_dir"
            for target in node.targets
        )
    )
    assert ast.unparse(bank_assign.value) == (
        "package_dir / 'fixtures' / 'synthetic_cvs_v2'"
    )
    # eval_splits widget with default calibration,validation.
    widget_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "text"
        and len(node.args) >= 2
        and all(isinstance(arg, ast.Constant) for arg in node.args[:2])
    ]
    assert any(
        [arg.value for arg in call.args[:2]]
        == ["eval_splits", "calibration,validation"]
        for call in widget_calls
    )
    eval_text_assign = next(
        node
        for node in ast.walk(run_build)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "eval_splits_text"
            for target in node.targets
        )
    )
    eval_text_src = ast.unparse(eval_text_assign.value)
    assert "_widget('eval_splits', 'calibration,validation')" in eval_text_src
    # Unknown and test splits are rejected with _degraded_final.
    reject_ifs = [
        node
        for node in ast.walk(run_build)
        if isinstance(node, ast.If)
    ]
    unknown_if = next(
        node
        for node in reject_ifs
        if ast.unparse(node.test) == "split_name not in evaluate.EVAL_SPLITS"
    )
    test_if = next(
        node
        for node in reject_ifs
        if ast.unparse(node.test) == "split_name == 'test'"
    )
    for guard in (unknown_if, test_if):
        assert any(
            isinstance(stmt, ast.Return)
            and stmt.value is not None
            and isinstance(stmt.value, ast.Call)
            and ast.unparse(stmt.value.func) == "_degraded_final"
            for stmt in guard.body
        )
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "append"
        and ast.unparse(node.func.value) == "eval_splits"
        for node in ast.walk(run_build)
    )
    # Corpus policy is actually applied: salary plausibility, stratified
    # selection with max_offers and the candidate_multiplier read limit.
    called = {
        ast.unparse(node.func)
        for node in ast.walk(run_build)
        if isinstance(node, ast.Call)
    }
    assert {
        "corpus_policy.load_corpus_policy",
        "corpus_policy.apply_salary_plausibility",
        "corpus_policy.select_offers",
    } <= called
    select_call = next(
        node
        for node in ast.walk(run_build)
        if isinstance(node, ast.Call)
        and ast.unparse(node.func) == "corpus_policy.select_offers"
    )
    assert any(keyword.arg == "max_offers" for keyword in select_call.keywords)
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "limit"
        and "candidate_multiplier" in ast.unparse(node.args[0])
        for node in ast.walk(run_build)
    )
    # eval_splits is propagated to build_and_publish and never hardcoded test.
    publish_call = next(
        node
        for node in ast.walk(run_build)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "build_and_publish"
    )
    keywords = {keyword.arg: ast.unparse(keyword.value) for keyword in publish_call.keywords}
    assert keywords.get("eval_splits") == "eval_splits"
    assert keywords.get("bank") == "bank"
    assert "test" not in eval_text_src


def test_bank_salary_cache_preserves_ranking_results_and_salary_ranges(
    artifact, tax, profiles
):
    salary_cfg = salary.get_default_salary_config()
    cache = salary.build_salary_cache(profiles, config=salary_cfg)
    for profile in profiles:
        direct = salary.estimate_salary_range(
            profile, profiles, config=salary_cfg
        )
        cached = salary.estimate_salary_range(
            profile, profiles, config=salary_cfg, salary_cache=cache
        )
        assert cached == direct, profile.job_id
    # A corpus without the target segment (or an empty cache) matches direct.
    subset = list(profiles[:-1])
    subset_cache = salary.build_salary_cache(subset, config=salary_cfg)
    empty_cache = salary.build_salary_cache([], config=salary_cfg)
    for profile in profiles:
        assert salary.estimate_salary_range(
            profile, subset, config=salary_cfg, salary_cache=subset_cache
        ) == salary.estimate_salary_range(profile, subset, config=salary_cfg)
        assert salary.estimate_salary_range(
            profile, profiles, config=salary_cfg, salary_cache=empty_cache
        ) == salary.estimate_salary_range(profile, [], config=salary_cfg)
    query = extract_cv("Python SQL", tax).to_cv_query()
    retrieval_result = retrieval.retrieve(
        artifact,
        query,
        config=retrieval.get_default_retrieval_config(),
        top_n=evaluate.EVAL_RETRIEVAL_TOP_N,
        backend="pure",
    )
    direct_rank = ranking.rerank(
        artifact,
        query,
        retrieval_result,
        config=ranking.get_default_rerank_config(),
        salary_config=salary_cfg,
        top_k=evaluate.EVAL_RERANK_TOP_K,
        backend="pure",
        as_of=artifact["data_date"],
    )
    cached_rank = ranking.rerank(
        artifact,
        query,
        retrieval_result,
        config=ranking.get_default_rerank_config(),
        salary_config=salary_cfg,
        top_k=evaluate.EVAL_RERANK_TOP_K,
        backend="pure",
        as_of=artifact["data_date"],
        salary_cache=cache,
    )
    assert contract.canonical_json_bytes(cached_rank.to_dict()) == (
        contract.canonical_json_bytes(direct_rank.to_dict())
    )
    assert any(
        item["salary_range"]["status"] == "ok"
        for item in cached_rank.recommendations
    ) or any(
        item["salary_range"]["status"] == "abstained"
        for item in cached_rank.recommendations
    )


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


# --- Calibration harness (T-15) --------------------------------------------
CALIBRATION_OFFER_FIELDS = (
    "job_id",
    "role_category",
    "skills",
    "seniority",
    "country",
    "work_mode",
    "salary_min_eur",
    "salary_max_eur",
)


def _write_calibration_corpus(directory, offers, data_date="2026-12-16"):
    directory.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(
            {key: offer[key] for key in CALIBRATION_OFFER_FIELDS if key in offer},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        for offer in offers
    ]
    payload = "\n".join(lines) + "\n"
    (directory / "profiles.jsonl").write_text(payload, encoding="utf-8", newline="\n")
    manifest = {
        "corpus_version": "tmp_calibration_corpus",
        "data_date": data_date,
        "profiles": len(offers),
        "profiles_sha256": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return directory


def _calibration_case(
    identifier,
    cv_text,
    split,
    tax,
    *,
    role="Data Engineer",
    country="Spain",
    style="prose",
    language="en",
    mismatch=False,
):
    extracted = sorted(extract_cv(cv_text, tax).skill_names)
    expected = ["Excel"] if mismatch else extracted
    return {
        "id": identifier,
        "text": cv_text,
        "entry": {
            "id": identifier,
            "split": split,
            "language": language,
            "style": style,
            "kind": "signal",
            "expected_role": role,
            "expected_seniority": "Mid-Senior",
            "expected_country": country,
            "expected_skills": expected,
            "expected_abstention": False,
            "years_experience": 4,
        },
    }


def _write_calibration_bank(directory, cases):
    directory.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(
            {"content": case["text"], "id": case["id"]},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        for case in cases
    ]
    (directory / "cvs.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    manifest = {
        "bank_version": "tmp_calibration_bank",
        "holdout_seed": 20261227,
        "cases": [copy.deepcopy(case["entry"]) for case in cases],
        "eval_splits": ["calibration", "validation"],
        "relevance_rule": "skills_role_bounded_v1",
        "cvs_file": "cvs.jsonl",
        "taxonomy_version": "v1",
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return directory


def _tiny_calibration_grid(
    candidate_ids=("baseline_v1", "weighted_sum_70_30", "rerank_skills_heavy"),
    grid_version="calibration_grid_v2",
):
    grid = copy.deepcopy(
        evaluate.load_calibration_grid(CONFIG_DIR, grid_version=grid_version)
    )
    by_id = {candidate["id"]: candidate for candidate in grid["candidates"]}
    grid["candidates"] = [
        copy.deepcopy(by_id[candidate_id]) for candidate_id in candidate_ids
    ]
    grid["budget"] = {
        "max_candidates": 5,
        "max_feature_variants": 1,
        "max_validation_candidates": 2,
    }
    grid["selection"]["max_validation_candidates"] = 2
    grid["selection"]["min_segment_n"] = 1
    return grid


def _calibration_fixture(tmp_path, tax, offers):
    corpus_dir = _write_calibration_corpus(tmp_path / "corpus", offers)
    cases = [
        _calibration_case(
            "cal-a",
            "Python SQL Spark Databricks Airflow ETL Azure Docker",
            "calibration",
            tax,
            country="Spain",
        ),
        _calibration_case(
            "cal-b",
            "Python SQL Spark Airflow",
            "calibration",
            tax,
            country="Ireland",
            style="bullets",
        ),
        _calibration_case(
            "val-a",
            "Python SQL Spark Linux Terraform",
            "validation",
            tax,
            country="Spain",
            style="short",
        ),
        _calibration_case(
            "val-b",
            "Python SQL Spark Azure CI/CD",
            "validation",
            tax,
            country="Ireland",
            style="long",
        ),
        _calibration_case(
            "test-reserved-a",
            "RESERVED TEST SPLIT PYTHON",
            "test",
            tax,
            mismatch=True,
        ),
        _calibration_case(
            "test-reserved-b",
            "RESERVED TEST SPLIT SQL",
            "test",
            tax,
            mismatch=True,
        ),
    ]
    bank_dir = _write_calibration_bank(tmp_path / "bank", cases)
    grid = _tiny_calibration_grid()
    grid_path = tmp_path / "grid.json"
    _write_json(grid_path, grid)
    return corpus_dir, bank_dir, grid_path, grid


def _calibration_summary_fixture(metrics=None, holdout=None, segment_overrides=None):
    base_metrics = {
        "recall_at_10": 0.9,
        "precision_at_5": 0.5,
        "mrr": 0.9,
        "ndcg_at_10": 0.9,
        "skill_coverage": 0.8,
        "unknown_skill_rate": 0.1,
        "abstention_accuracy": 1.0,
    }
    base_metrics.update(metrics or {})
    holdout_block = {
        "recall_at_10": 0.8,
        "hidden_skill_recovery_at_5": 0.8,
        "leakage_free": True,
        "origin_excluded": True,
    }
    holdout_block.update(holdout or {})

    def bucket(value, n=25):
        return {
            "n": n,
            "metrics": {
                name: {"value": value, "ci_low": value, "ci_high": value}
                for name in evaluate.SEGMENT_METRIC_KEYS
            },
        }

    segment_metrics = {
        "language": {"en": bucket(0.8), "es": bucket(0.8)},
        "role": {"Data Engineer": bucket(0.8)},
        "seniority": {"Mid-Senior": bucket(0.8)},
        "style": {"prose": bucket(0.8)},
    }
    for (field, value), (score_value, n) in (segment_overrides or {}).items():
        segment_metrics.setdefault(field, {})[value] = bucket(score_value, n)
    return {
        "metrics": base_metrics,
        "holdout": holdout_block,
        "segment_metrics": segment_metrics,
        "queries": {},
        "score": 0.8,
    }


def _fake_calibration_outcome(split, quality):
    metrics = {
        "recall_at_10": quality,
        "precision_at_5": quality,
        "mrr": quality,
        "ndcg_at_10": quality,
        "skill_coverage": 0.8,
        "unknown_skill_rate": 0.1,
        "abstention_accuracy": 1.0,
    }

    def bucket():
        return {
            "n": 30,
            "metrics": {
                name: {"value": quality, "ci_low": quality, "ci_high": quality}
                for name in evaluate.SEGMENT_METRIC_KEYS
            },
        }

    return {
        "metrics": metrics,
        "details": {
            "evaluation_version": evaluate.EVALUATION_VERSION,
            "cases_total": 2,
            "cases_signal": 2,
            "signal_queries": 2,
            "holdout_queries": 1,
            "skipped_no_relevant": {"bank": 0, "holdout": 0},
            "splits": {
                "available": {"calibration": 2, "validation": 2, "test": 0},
                "selected": [split],
            },
        },
        "holdout_metrics": {
            "queries": 1,
            "queries_total": 1,
            "queries_skipped_no_relevant": 0,
            "abstained_queries": 0,
            "leakage_free": True,
            "origin_excluded": True,
            "ranking_depth": 50,
            "recall_at_10": quality,
            "precision_at_5": quality,
            "mrr": quality,
            "ndcg_at_10": quality,
            "hidden_skill_recovery_at_5": quality,
        },
        "segment_metrics": {
            "language": {"en": bucket()},
            "role": {"Data Engineer": bucket()},
            "seniority": {"Mid-Senior": bucket()},
            "style": {"prose": bucket()},
        },
        "diagnostics": {"queries": []},
    }


def test_calibration_grid_is_preregistered_and_bounded():
    grid = evaluate.load_calibration_grid(
        CONFIG_DIR, grid_version="calibration_grid_v2"
    )
    raw = (CONFIG_DIR / evaluate.CALIBRATION_GRID_FILENAME).read_text(encoding="utf-8")
    assert "\r" not in raw and "/Users/" not in raw
    assert evaluate.validate_calibration_grid(grid) == []
    assert grid["grid_version"] == evaluate.CALIBRATION_GRID_VERSION == "calibration_grid_v2"
    assert grid["allowed_splits"] == ["calibration", "validation"]
    assert "test" not in grid["allowed_splits"]
    selection = grid["selection"]
    assert selection["calibration_split"] == "calibration"
    assert selection["confirmation_split"] == "validation"
    assert selection["ranking_metrics"] == list(evaluate.SEGMENT_METRIC_KEYS)
    assert selection["score"] == "mean_of_ranking_metrics"
    assert selection["tie_breakers"] == list(evaluate.CALIBRATION_TIE_BREAKERS)
    assert (
        1
        <= selection["max_validation_candidates"]
        <= grid["budget"]["max_validation_candidates"]
        <= 5
    )
    candidates = grid["candidates"]
    assert len(candidates) == 15
    assert len(candidates) <= grid["budget"]["max_candidates"] <= 16
    assert len({candidate["id"] for candidate in candidates}) == len(candidates)
    assert grid["baseline_candidate"] == "baseline_v1"
    baseline = next(c for c in candidates if c["id"] == "baseline_v1")
    assert baseline["overrides"] == {}
    assert baseline["features"] == "features_v1"
    assert baseline["ranking"] == "ranking_v1"
    assert baseline["retrieval"] == "retrieval_v1"
    assert baseline["rerank"] == "rerank_v1"
    feature_variants = {
        json.dumps(
            [candidate["features"], candidate["overrides"].get("features")],
            sort_keys=True,
        )
        for candidate in candidates
    }
    assert len(feature_variants) <= grid["budget"]["max_feature_variants"] <= 3
    overrides = [candidate["overrides"] for candidate in candidates]
    assert any(set(item) == {"ranking"} for item in overrides)
    assert any(item.get("retrieval", {}).get("fusion_method") == "rrf" for item in overrides)
    assert any(item.get("retrieval", {}).get("skill_weighting") == "idf" for item in overrides)
    assert any("min_hybrid_score" in item.get("retrieval", {}) for item in overrides)
    assert any("seniority_bands" in item.get("rerank", {}) for item in overrides)
    assert any("weights" in item.get("rerank", {}) for item in overrides)
    assert any("bm25" in item.get("features", {}) for item in overrides)
    assert any("embedding" in item.get("features", {}) for item in overrides)
    assert any(
        set(candidate["overrides"].get("rerank", {}).get("weights", {}))
        >= {"location", "salary"}
        for candidate in candidates
    )
    # The confirmatory round keeps the same criterion and only v1/v2 splits;
    # it is the default grid of the harness (it backs the persisted selection).
    confirmatory = evaluate.load_calibration_grid(CONFIG_DIR)
    assert evaluate.validate_calibration_grid(confirmatory) == []
    assert confirmatory["grid_version"] == "calibration_grid_v2b"
    assert evaluate.CALIBRATION_DEFAULT_GRID_VERSION == "calibration_grid_v2b"
    assert evaluate.CALIBRATION_DEFAULT_GRID_FILENAME == "calibration_grid_v2b.json"
    assert confirmatory["allowed_splits"] == ["calibration", "validation"]
    assert confirmatory["selection"]["ranking_metrics"] == selection["ranking_metrics"]
    assert confirmatory["selection"]["tie_breakers"] == selection["tie_breakers"]
    assert len(confirmatory["candidates"]) <= confirmatory["budget"]["max_candidates"] <= 16


def test_calibration_grid_rejects_test_split_unbounded_and_version_overrides():
    grid = evaluate.load_calibration_grid(
        CONFIG_DIR, grid_version="calibration_grid_v2"
    )

    def rejected(mutator):
        payload = copy.deepcopy(grid)
        mutator(payload)
        assert evaluate.validate_calibration_grid(payload)

    rejected(lambda g: g.update({"allowed_splits": ["calibration", "test"]}))
    rejected(lambda g: g.update({"allowed_splits": ["calibration"]}))
    rejected(lambda g: g.update({"allowed_splits": ["calibration", "validation", "test"]}))
    rejected(lambda g: g["selection"].update({"calibration_split": "test"}))
    rejected(lambda g: g["selection"].update({"confirmation_split": "test"}))
    rejected(lambda g: g["selection"].update({"ranking_metrics": ["recall_at_10", "test"]}))
    rejected(lambda g: g["selection"].update({"max_validation_candidates": 6}))
    rejected(lambda g: g["selection"].update({"max_validation_candidates": 4}))
    rejected(lambda g: g["selection"].update({"tie_breakers": ["mrr"]}))
    rejected(lambda g: g["selection"].update({"min_segment_n": 0}))
    rejected(lambda g: g["selection"].update({"global_tolerance": -0.1}))
    rejected(lambda g: g["selection"].update({"holdout_metrics": ["secret_metric"]}))
    rejected(lambda g: g["selection"].update({"segment_fields": ["test"]}))
    rejected(lambda g: g["budget"].update({"max_candidates": 5}))
    rejected(lambda g: g["budget"].update({"max_feature_variants": 2}))
    rejected(lambda g: g["budget"].update({"max_candidates": 64}))
    rejected(lambda g: g.update({"grid_version": "calibration_grid_v9"}))
    rejected(lambda g: g.update({"baseline_candidate": "missing_candidate"}))
    rejected(
        lambda g: g["candidates"][0]["overrides"].update(
            {"features": {"features_version": "v3"}}
        )
    )
    rejected(
        lambda g: g["candidates"][0]["overrides"].update(
            {"ranking": {"ranking_version": "ranking_v3"}}
        )
    )
    rejected(lambda g: g["candidates"][0]["overrides"].update({"unknown": {"x": 1}}))
    rejected(lambda g: g["candidates"][0].update({"features": "taxonomy_v2"}))
    # Unknown base config versions are rejected (only supported versions pass).
    for kind, bad_name in (
        ("features", "features_v9"),
        ("ranking", "ranking_v9"),
        ("retrieval", "retrieval_v9"),
        ("rerank", "rerank_v9"),
    ):
        rejected(lambda g, k=kind, v=bad_name: g["candidates"][1].update({k: v}))
    rejected(lambda g: g["candidates"][12].update({"features": "features_v9"}))
    rejected(lambda g: g["candidates"][1].update({"id": g["candidates"][0]["id"]}))
    rejected(lambda g: g.update({"extra": True}))
    rejected(lambda g: g["candidates"].append(copy.deepcopy(g["candidates"][0])))
    assert evaluate.validate_calibration_grid([])
    assert evaluate.validate_calibration_grid({})


def test_eval_taxonomy_v2_artifact_and_bank_label_superset_compatibility(offers):
    tax_v2 = taxonomy.load_taxonomy(taxonomy_version="v2")
    thresholds_v2 = evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v2")
    contract_config = contract.load_config(PACKAGE_DIR)
    artifact, raw = training.build_calibration_artifact(
        offers,
        tax_v2,
        features_config=features.load_features_config(CONFIG_DIR, "v2"),
        ranking_config=training.load_ranking_config(CONFIG_DIR, "ranking_v2"),
        thresholds_config=thresholds_v2,
        contract_config=contract_config,
        bank_version="synthetic_cvs_v2",
        data_date="2026-12-16",
        backend="pure",
    )
    assert artifact["taxonomy_version"] == "v2"
    assert artifact["ranking_version"] == "ranking_v2"
    assert artifact["thresholds_version"] == "thresholds_v2"
    assert artifact["model"]["ranking_weights"]["version"] == "ranking_v2"
    assert contract.validate_artifact(
        artifact, contract_config, raw_bytes=raw, today=TODAY
    ) == []
    good_case = evaluate.BankCase(
        case_id="tax-v2-subset",
        file="cvs.jsonl",
        language="en",
        kind="signal",
        expected_role="Data Engineer",
        expected_skills=("Python",),
        expected_country="Spain",
        expect_abstention=False,
        text="Python SQL Spark",
        split="calibration",
    )
    bank_v1_labels = evaluate.SyntheticBank(
        bank_version="synthetic_cvs_v2",
        holdout_seed=20261227,
        cases=(good_case,),
        eval_splits=("calibration", "validation"),
        relevance_rule="skills_role_bounded_v1",
        taxonomy_version="v1",
    )
    outcome = evaluate.evaluate_bank(bank_v1_labels, artifact, tax_v2, None)
    assert outcome.report["metrics"]["determinism_ok"] is True
    assert outcome.details["cases"][0]["extracted_skills"] == ["Python", "SQL", "Spark"]
    # Missing expected skills under the active taxonomy remain a bank error.
    missing_case = dataclasses.replace(good_case, expected_skills=("Kotlin",))
    bad_bank = evaluate.SyntheticBank(
        bank_version="synthetic_cvs_v2",
        holdout_seed=20261227,
        cases=(missing_case,),
        eval_splits=("calibration", "validation"),
        relevance_rule="skills_role_bounded_v1",
        taxonomy_version="v1",
    )
    with pytest.raises(evaluate.EvaluationError) as excinfo:
        evaluate.evaluate_bank(bad_bank, artifact, tax_v2, None)
    assert "expected_skills" in str(excinfo.value)


def test_eval_and_report_select_configs_by_artifact_ranking_version(artifact, tax):
    query = {
        "language": "en",
        "skills": [
            {"skill": "Python", "evidence": {"start": 0, "end": 6, "snippet_redacted": ""}},
            {"skill": "SQL", "evidence": {"start": 7, "end": 10, "snippet_redacted": ""}},
        ],
        "years_experience": None,
        "preferences": None,
        "taxonomy_version": "v1",
    }
    v2_payload = report.build_report(artifact, query, backend="pure")
    assert v2_payload["ranking_version"] == "ranking_v2"
    assert v2_payload["retrieval_version"] == "retrieval_v2"
    assert v2_payload["rerank_version"] == "rerank_v2"
    compat = copy.deepcopy(artifact)
    compat["ranking_version"] = "ranking_v1"
    compat["model"]["ranking_weights"]["version"] = "ranking_v1"
    compat["content_sha256"] = contract.content_hash(compat)
    v1_payload = report.build_report(compat, query, backend="pure")
    assert v1_payload["ranking_version"] == "ranking_v1"
    assert v1_payload["retrieval_version"] == "retrieval_v1"
    assert v1_payload["rerank_version"] == "rerank_v1"
    v2_rank = evaluate.rank_query(artifact, query, tax)
    assert v2_rank["retrieval_version"] == "retrieval_v2"
    assert v2_rank["rerank_version"] == "rerank_v2"
    v1_rank = evaluate.rank_query(compat, query, tax)
    assert v1_rank["retrieval_version"] == "retrieval_v1"
    assert v1_rank["rerank_version"] == "rerank_v1"
    unknown = copy.deepcopy(artifact)
    unknown["ranking_version"] = "ranking_v9"
    unknown["model"]["ranking_weights"]["version"] = "ranking_v9"
    unknown["content_sha256"] = contract.content_hash(unknown)
    with pytest.raises(report.ReportError):
        report.build_report(unknown, query, backend="pure")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.rank_query(unknown, query, tax)


def test_real_notebook_activates_v2_configs_taxonomy_thresholds_and_publish():
    notebook = json.loads(
        (NOTEBOOKS_DIR / "cv_recommender_build.ipynb").read_text(encoding="utf-8")
    )
    combined = "\n".join(
        "".join(cell.get("source", []))
        for cell in notebook["cells"]
        if cell.get("cell_type") == "code"
    )
    for token in (
        'features.load_features_config(config_dir, "v2")',
        'evaluate.load_thresholds_config(config_dir, "thresholds_v2")',
        'training.load_ranking_config(config_dir, "ranking_v2")',
        'publish.load_publish_config(config_dir, thresholds, "publish_v2")',
        'taxonomy.load_taxonomy(config_dir, taxonomy_version="v2")',
        '"publish_version": "publish_v2"',
    ):
        assert token in combined, token


def test_calibration_grid_overrides_resolve_to_validated_configs():
    grid = evaluate.load_calibration_grid(
        CONFIG_DIR, grid_version="calibration_grid_v2"
    )
    by_id = {candidate["id"]: candidate for candidate in grid["candidates"]}
    base = evaluate.resolve_grid_candidate(by_id["baseline_v1"], CONFIG_DIR)
    assert base["features"] == features.load_features_config(CONFIG_DIR, "v1")
    assert base["ranking"] == training.load_ranking_config(CONFIG_DIR, "ranking_v1")
    assert base["retrieval"] == retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v1")
    assert base["rerank"] == ranking.load_rerank_config(CONFIG_DIR, "rerank_v1")
    weighted = evaluate.resolve_grid_candidate(by_id["weighted_sum_70_30"], CONFIG_DIR)
    assert weighted["ranking"]["weights"] == {"bm25": 0.7, "vector": 0.3}
    assert weighted["ranking"]["ranking_version"] == "ranking_v1"
    idf = evaluate.resolve_grid_candidate(by_id["skill_idf"], CONFIG_DIR)
    assert idf["retrieval"]["skill_weighting"] == "idf"
    rrf = evaluate.resolve_grid_candidate(by_id["rrf_k20"], CONFIG_DIR)
    assert rrf["retrieval"]["fusion_method"] == "rrf"
    assert rrf["retrieval"]["rrf_k"] == 20
    dim8 = evaluate.resolve_grid_candidate(by_id["features_dim8"], CONFIG_DIR)
    assert dim8["features"]["embedding"]["dim"] == 8
    assert dim8["features"]["embedding"]["seed"] == 42
    assert dim8["features"]["features_version"] == "v1"
    for mutator in (
        lambda c: c["overrides"].update({"ranking": {"weights": {"bm25": 1.0, "vector": -1.0}}}),
        lambda c: c["overrides"].update({"rerank": {"not_a_key": 1}}),
        lambda c: c["overrides"].update({"retrieval": {"fusion_method": "max"}}),
        lambda c: c.update({"retrieval": "retrieval_v9"}),
    ):
        broken = copy.deepcopy(by_id["baseline_v1"])
        mutator(broken)
        with pytest.raises(evaluate.EvaluationError):
            evaluate.resolve_grid_candidate(broken, CONFIG_DIR)


def test_calibration_constraints_guard_global_segments_and_holdout():
    criterion = evaluate.load_calibration_grid(CONFIG_DIR)["selection"]
    baseline = _calibration_summary_fixture()
    assert evaluate._calibration_constraints(baseline, baseline, criterion) == {
        "passed": True,
        "violations": [],
    }
    within = _calibration_summary_fixture(metrics={"precision_at_5": 0.495})
    assert evaluate._calibration_constraints(within, baseline, criterion)["passed"] is True
    improved = _calibration_summary_fixture(
        metrics={"recall_at_10": 0.95, "mrr": 0.95, "ndcg_at_10": 0.95}
    )
    assert evaluate._calibration_constraints(improved, baseline, criterion)["passed"] is True
    worse_recall = _calibration_summary_fixture(metrics={"recall_at_10": 0.85})
    result = evaluate._calibration_constraints(worse_recall, baseline, criterion)
    assert not result["passed"]
    assert any(item.startswith("recall_at_10=") for item in result["violations"])
    worse_coverage = _calibration_summary_fixture(metrics={"skill_coverage": 0.7})
    assert not evaluate._calibration_constraints(worse_coverage, baseline, criterion)["passed"]
    noisier_unknown = _calibration_summary_fixture(metrics={"unknown_skill_rate": 0.2})
    result = evaluate._calibration_constraints(noisier_unknown, baseline, criterion)
    assert any(item.startswith("unknown_skill_rate=") for item in result["violations"])
    abstains = _calibration_summary_fixture(metrics={"abstention_accuracy": 0.99})
    result = evaluate._calibration_constraints(abstains, baseline, criterion)
    assert any(item.startswith("abstention_accuracy=") for item in result["violations"])
    leaked = _calibration_summary_fixture(holdout={"leakage_free": False})
    result = evaluate._calibration_constraints(leaked, baseline, criterion)
    assert any("fuga" in item for item in result["violations"])
    worse_holdout = _calibration_summary_fixture(holdout={"recall_at_10": 0.75})
    result = evaluate._calibration_constraints(worse_holdout, baseline, criterion)
    assert any(item.startswith("holdout.recall_at_10=") for item in result["violations"])
    worse_holdout_recovery = _calibration_summary_fixture(
        holdout={"hidden_skill_recovery_at_5": 0.7}
    )
    result = evaluate._calibration_constraints(
        worse_holdout_recovery, baseline, criterion
    )
    assert any(
        item.startswith("holdout.hidden_skill_recovery_at_5=")
        for item in result["violations"]
    )
    # Segment guard: n >= min_segment_n (20) and drop beyond 0.03 is flagged.
    small_drop = _calibration_summary_fixture(
        segment_overrides={("language", "en"): (0.78, 25)}
    )
    assert evaluate._calibration_constraints(small_drop, baseline, criterion)["passed"] is True
    big_drop = _calibration_summary_fixture(
        segment_overrides={("language", "en"): (0.75, 25)}
    )
    result = evaluate._calibration_constraints(big_drop, baseline, criterion)
    assert any(item.startswith("language=en:") for item in result["violations"])
    too_small = _calibration_summary_fixture(
        segment_overrides={("language", "es"): (0.4, 19)}
    )
    assert evaluate._calibration_constraints(too_small, baseline, criterion)["passed"] is True
    new_segment = _calibration_summary_fixture(
        segment_overrides={("style", "noisy"): (0.1, 40)}
    )
    assert evaluate._calibration_constraints(new_segment, baseline, criterion)["passed"] is True
    baseline_small = _calibration_summary_fixture(
        segment_overrides={("language", "es"): (0.8, 19)}
    )
    candidate = _calibration_summary_fixture(
        segment_overrides={("language", "es"): (0.2, 30)}
    )
    assert evaluate._calibration_constraints(candidate, baseline_small, criterion)["passed"] is True


def test_calibration_harness_never_touches_test_split_and_is_byte_deterministic(
    tmp_path, tax, offers, monkeypatch
):
    corpus_dir, bank_dir, grid_path, grid = _calibration_fixture(tmp_path, tax, offers)
    real_extract = evaluate.extract_cv

    def guarded_extract(cv_text, taxonomy_argument):
        assert "RESERVED TEST SPLIT" not in cv_text, (
            "la calibración no debe inspeccionar el split test"
        )
        return real_extract(cv_text, taxonomy_argument)

    with monkeypatch.context() as patch:
        patch.setattr(evaluate, "extract_cv", guarded_extract)
        first = evaluate.calibrate(
            CONFIG_DIR, corpus_dir=corpus_dir, bank_dir=bank_dir, grid_path=grid_path
        )
        second = evaluate.calibrate(
            CONFIG_DIR, corpus_dir=corpus_dir, bank_dir=bank_dir, grid_path=grid_path
        )
    first_bytes = evaluate.calibration_report_bytes(first)
    second_bytes = evaluate.calibration_report_bytes(second)
    assert first_bytes == second_bytes
    assert hashlib.sha256(first_bytes).hexdigest() == hashlib.sha256(second_bytes).hexdigest()
    report = first
    assert report["calibration_version"] == evaluate.CALIBRATION_VERSION == "calibration_v1"
    assert report["splits_used"] == ["calibration", "validation"]
    assert report["test_split_measured"] is False
    assert report["bank_cases_excluded"] == {"test": 2}
    assert report["bank_cases_used"] == {"calibration": 2, "validation": 2}
    assert report["grid_version"] == grid["grid_version"]
    assert report["grid"]["file"] == "grid.json"
    assert report["grid"]["content_sha256"] == hashlib.sha256(
        contract.canonical_json_bytes(grid)
    ).hexdigest()
    assert report["corpus"]["content_sha256"] == hashlib.sha256(
        (corpus_dir / "profiles.jsonl").read_bytes()
    ).hexdigest()
    assert report["corpus"]["profiles"] == len(offers)
    assert report["corpus"]["data_date"] == "2026-12-16"
    assert report["baseline_candidate"] == "baseline_v1"
    assert report["determinism"]["identical"] is True
    assert "baseline_v1" in report["determinism"]["checked"]
    assert [entry["id"] for entry in report["candidates"]] == [
        "baseline_v1",
        "weighted_sum_70_30",
        "rerank_skills_heavy",
    ]
    validation_ids = report["selection"]["validation_evaluated"]
    for entry in report["candidates"]:
        calibration = entry["calibration"]
        assert set(calibration["metrics"]) == set(evaluate.CALIBRATION_METRIC_KEYS)
        assert calibration["queries"]["cases_total"] == 2
        assert calibration["queries"]["splits_available"]["test"] == 0
        assert calibration["queries"]["splits_available"]["calibration"] == 2
        assert calibration["queries"]["splits_available"]["validation"] == 2
        expected_score = round(
            sum(calibration["metrics"][name] for name in evaluate.SEGMENT_METRIC_KEYS)
            / 4.0,
            6,
        )
        assert calibration["score"] == pytest.approx(expected_score, abs=1e-9)
        assert set(calibration["segment_metrics"]) == {
            "language",
            "role",
            "seniority",
            "style",
        }
        for field_metrics in calibration["segment_metrics"].values():
            for bucket in field_metrics.values():
                assert bucket["n"] >= 1
                for name in evaluate.SEGMENT_METRIC_KEYS:
                    interval = bucket["metrics"][name]
                    assert interval["ci_low"] <= interval["value"] <= interval["ci_high"]
        assert calibration["holdout"]["leakage_free"] is True
        assert calibration["holdout"]["origin_excluded"] is True
        assert isinstance(calibration["constraints"]["passed"], bool)
        if entry["id"] == "baseline_v1" or entry["id"] in validation_ids:
            assert entry["validation"] is not None
            assert entry["validation"]["queries"]["splits_available"]["test"] == 0
            assert entry["validation"]["queries"]["cases_total"] == 2
        else:
            assert entry["validation"] is None
    selected = report["selection"]["selected_candidate"]
    assert selected == "baseline_v1" or selected in validation_ids
    if selected != "baseline_v1":
        assert selected in report["determinism"]["checked"]
    assert "RESERVED TEST SPLIT" not in first_bytes.decode("utf-8")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.calibrate(
            CONFIG_DIR, corpus_dir=tmp_path / "missing", bank_dir=bank_dir, grid_path=grid_path
        )


def test_calibration_selects_improvement_confirmed_on_validation(
    tmp_path, tax, offers, monkeypatch
):
    corpus_dir, bank_dir, grid_path, _grid = _calibration_fixture(tmp_path, tax, offers)
    calls = []

    def fake_evaluate_once(bank, artifact, taxonomy_argument, context, *, splits, segments):
        split = splits[0]
        ranking_weights = context.artifact["model"]["ranking_weights"]
        improved = float(ranking_weights["bm25"]) == 0.7
        calls.append((split, improved))
        return _fake_calibration_outcome(split, 0.95 if improved else 0.9)

    with monkeypatch.context() as patch:
        patch.setattr(evaluate, "_evaluate_once", fake_evaluate_once)
        report = evaluate.calibrate(
            CONFIG_DIR, corpus_dir=corpus_dir, bank_dir=bank_dir, grid_path=grid_path
        )
    assert report["selection"]["selected_candidate"] == "weighted_sum_70_30"
    assert report["selection"]["selected_is_baseline"] is False
    assert report["selection"]["calibration_ranked"] == ["weighted_sum_70_30"]
    assert report["selection"]["validation_evaluated"] == ["weighted_sum_70_30"]
    assert report["selection"]["validation_confirmed"] == ["weighted_sum_70_30"]
    assert report["determinism"]["checked"] == ["baseline_v1", "weighted_sum_70_30"]
    statuses = {entry["id"]: entry["status"] for entry in report["candidates"]}
    assert statuses == {
        "baseline_v1": "baseline",
        "weighted_sum_70_30": "selected",
        "rerank_skills_heavy": "not_confirmed",
    }
    assert ("calibration", True) in calls and ("validation", True) in calls

    # A candidate that only improves calibration (worse on validation) is discarded.
    def fake_overfit(bank, artifact, taxonomy_argument, context, *, splits, segments):
        split = splits[0]
        ranking_weights = context.artifact["model"]["ranking_weights"]
        improved = float(ranking_weights["bm25"]) == 0.7
        if split == "calibration":
            quality = 0.95 if improved else 0.9
        else:
            quality = 0.85 if improved else 0.9
        return _fake_calibration_outcome(split, quality)

    with monkeypatch.context() as patch:
        patch.setattr(evaluate, "_evaluate_once", fake_overfit)
        overfit = evaluate.calibrate(
            CONFIG_DIR, corpus_dir=corpus_dir, bank_dir=bank_dir, grid_path=grid_path
        )
    assert overfit["selection"]["selected_candidate"] == "baseline_v1"
    assert overfit["selection"]["selected_is_baseline"] is True
    assert overfit["selection"]["validation_confirmed"] == []
    assert overfit["selection"]["reason"] == "baseline_kept_no_candidate_confirmed_on_validation"
    statuses = {entry["id"]: entry["status"] for entry in overfit["candidates"]}
    assert statuses["weighted_sum_70_30"] == "rejected_validation"
    assert overfit["determinism"]["checked"] == ["baseline_v1"]


def test_calibration_selection_record_matches_grid_and_v2_configs(tmp_path):
    selection = evaluate.load_calibration_selection(CONFIG_DIR)
    raw = (CONFIG_DIR / evaluate.CALIBRATION_SELECTION_FILENAME).read_text(
        encoding="utf-8"
    )
    assert "\r" not in raw and "/Users/" not in raw and ":\\" not in raw
    assert selection["selection_version"] == evaluate.CALIBRATION_SELECTION_VERSION
    assert selection["selection_version"] == "calibration_selection_v2"
    assert selection["grid_version"] == evaluate.CALIBRATION_DEFAULT_GRID_VERSION
    assert selection["grid_version"] == "calibration_grid_v2b"
    assert isinstance(selection["note"], str) and selection["note"]
    grid = evaluate.load_calibration_grid(
        CONFIG_DIR, grid_version=selection["grid_version"]
    )
    assert evaluate.load_calibration_grid(CONFIG_DIR) == grid
    grid_sha256 = hashlib.sha256(contract.canonical_json_bytes(grid)).hexdigest()
    assert selection["grid_sha256"] == grid_sha256
    candidate_ids = {candidate["id"] for candidate in grid["candidates"]}
    selected_id = selection["selected_candidate"]
    assert selected_id in candidate_ids
    assert selected_id != grid["baseline_candidate"]
    candidate = next(
        item for item in grid["candidates"] if item["id"] == selected_id
    )
    resolved = evaluate.resolve_grid_candidate(candidate, CONFIG_DIR)
    version_bumps = {
        "features": ("features_version", "v2"),
        "ranking": ("ranking_version", "ranking_v2"),
        "retrieval": ("retrieval_version", "retrieval_v2"),
        "rerank": ("rerank_version", "rerank_v2"),
    }
    persisted = {
        "features": features.load_features_config(CONFIG_DIR, "v2"),
        "ranking": training.load_ranking_config(CONFIG_DIR, "ranking_v2"),
        "retrieval": retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v2"),
        "rerank": ranking.load_rerank_config(CONFIG_DIR, "rerank_v2"),
    }
    for kind, (version_key, version_value) in version_bumps.items():
        expected = copy.deepcopy(resolved[kind])
        expected[version_key] = version_value
        if kind == "features":
            # T-17 activates taxonomy v2 in features_v2 without changing the
            # feature parameters selected in T-15.
            expected["taxonomy_version"] = "v2"
        assert persisted[kind] == expected
        assert contract.canonical_json_bytes(persisted[kind]) == contract.canonical_json_bytes(
            expected
        )
    assert selection["configs"] == {
        "features": "features_v2.json",
        "ranking": "ranking_v2.json",
        "retrieval": "retrieval_v2.json",
        "rerank": "rerank_v2.json",
    }
    assert len(selection["report_sha256"]) == 64
    assert all(char in "0123456789abcdef" for char in selection["report_sha256"])
    # The persisted v2 bundle is validated by the module validators and keeps
    # v1 as the default configuration.
    assert features.validate_features_config(persisted["features"]) == []
    assert training.validate_ranking_config(persisted["ranking"]) == []
    assert retrieval.validate_retrieval_config(persisted["retrieval"]) == []
    assert ranking.validate_rerank_config(persisted["rerank"]) == []
    assert (
        persisted["rerank"]["weights"]
        != ranking.load_rerank_config(CONFIG_DIR, "rerank_v1")["weights"]
    )
    assert persisted["rerank"]["weights"] == ranking.load_rerank_config(
        CONFIG_DIR, "rerank_v2"
    )["weights"]
    for mutator in (
        lambda s: s.update({"selection_version": "calibration_selection_v1"}),
        lambda s: s.update({"grid_version": "calibration_grid_v9"}),
        lambda s: s.update({"grid_sha256": "not-a-hash"}),
        lambda s: s.update({"selected_candidate": "Baseline v1"}),
        lambda s: s["configs"].update({"rerank": "rerank_v1.json"}),
        lambda s: s.update({"note": "linea 1\nlinea 2"}),
        lambda s: s.update({"extra": True}),
    ):
        broken = copy.deepcopy(selection)
        mutator(broken)
        assert evaluate.validate_calibration_selection(broken)
    assert evaluate.validate_calibration_selection([])
    # Cross-check against the referenced grid: a forged canonical hash or a
    # candidate that is not in the grid is rejected.
    forged_hash = copy.deepcopy(selection)
    forged_hash["grid_sha256"] = "0" * 64
    cross_errors = evaluate.validate_calibration_selection(forged_hash, grid=grid)
    assert any("grid_sha256" in item for item in cross_errors)
    forged_candidate = copy.deepcopy(selection)
    forged_candidate["selected_candidate"] = "no_existe"
    cross_errors = evaluate.validate_calibration_selection(
        forged_candidate, grid=grid
    )
    assert any("selected_candidate" in item for item in cross_errors)
    assert evaluate.validate_calibration_selection(selection, grid=grid) == []
    # The loader also checks the persisted v2 configs of the selected
    # candidate and rejects forged hash / unknown candidate / drifted config.
    copied = tmp_path / "config_copy"
    shutil.copytree(CONFIG_DIR, copied)
    selection_copy = copied / evaluate.CALIBRATION_SELECTION_FILENAME
    original_text = selection_copy.read_text(encoding="utf-8")
    forged_hash = copy.deepcopy(selection)
    forged_hash["grid_sha256"] = "0" * 64
    selection_copy.write_text(json.dumps(forged_hash), encoding="utf-8")
    with pytest.raises(evaluate.EvaluationError) as excinfo:
        evaluate.load_calibration_selection(copied)
    assert "grid_sha256" in str(excinfo.value)
    forged_candidate = copy.deepcopy(selection)
    forged_candidate["selected_candidate"] = "no_existe"
    selection_copy.write_text(json.dumps(forged_candidate), encoding="utf-8")
    with pytest.raises(evaluate.EvaluationError) as excinfo:
        evaluate.load_calibration_selection(copied)
    assert "selected_candidate" in str(excinfo.value)
    selection_copy.write_text(original_text, encoding="utf-8")
    assert evaluate.load_calibration_selection(copied) == selection
    rerank_copy = copied / "rerank_v2.json"
    rerank_payload = json.loads(rerank_copy.read_text(encoding="utf-8"))
    rerank_payload["weights"]["hybrid"] = 0.44
    rerank_copy.write_text(json.dumps(rerank_payload), encoding="utf-8")
    with pytest.raises(evaluate.EvaluationError) as excinfo:
        evaluate.load_calibration_selection(copied)
    assert "rerank_v2.json" in str(excinfo.value)
