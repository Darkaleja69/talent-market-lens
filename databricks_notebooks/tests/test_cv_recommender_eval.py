"""Offline tests for the synthetic bank, offline evaluation and thresholds (spec 017, T-05).

Standard library + pytest only; no Spark, no network and no numpy requirement
(the core path is also exercised with numpy imports blocked). Every test name
includes one of the official ``-k`` keywords: metrics, threshold, synthetic or
holdout.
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

from cv_recommender import cli, contract, embedding, evaluate, features, schema, taxonomy  # noqa: E402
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
    holdout_records = details["holdout"]["queries"]
    assert len(holdout_records) == 15
    assert details["holdout"]["seed"] == HOLDOUT_SEED
    assert details["holdout"]["origin_top_1"] == 15
    assert details["holdout"]["origin_in_top_10"] == 15
    assert details["holdout"]["hidden_skill_recovery_at_5"] == 1.0
    profile_by_job = {profile.job_id: profile for profile in profiles}
    for record in holdout_records:
        origin = record["job_id"]
        ranked = next(
            query["ranked_job_ids"]
            for query in holdout_queries
            if query["query_id"] == f"holdout:{origin}"
        )
        assert ranked.index(origin) + 1 == record["origin_rank"] == 1
        assert record["hidden_skills"] == sorted(
            record["hidden_skills"], key={name: i for i, name in enumerate(tax.skill_names)}.__getitem__
        )
        top_skills = set()
        for job_id in ranked[:5]:
            top_skills.update(profile_by_job[job_id].skills)
        assert set(record["hidden_skills"]) <= top_skills
        assert record["hidden_skill_recovery_at_5"] == 1.0
    for query in holdout_queries:
        assert query["relevant_job_ids"] == [query["query_id"].split(":", 1)[1]]
        assert query["metrics"] == {
            "recall_at_10": 1.0,
            "precision_at_5": 0.2,
            "mrr": 1.0,
            "ndcg_at_10": 1.0,
        }
    for name in ("recall_at_10", "precision_at_5", "mrr", "ndcg_at_10"):
        all_values = [query["metrics"][name] for query in queries]
        expected = round(sum(all_values) / len(all_values), 6)
        assert outcome.report["metrics"][name] == pytest.approx(expected, abs=2e-6)


# --- Offline evaluation and report -----------------------------------------
def test_metrics_evaluation_aggregation_matches_per_query_values(outcome):
    report = outcome.report
    details = outcome.details
    assert report["metrics"]["determinism_ok"] is True
    assert details["determinism"] == {"runs": 2, "identical": True}
    assert details["cases_total"] == 19
    assert details["retrieval_queries"] == 30
    assert details["skill_coverage"]["covered"] == 185
    assert details["skill_coverage"]["total"] == 210
    assert details["skill_coverage"]["indexable_skills"] == 40
    assert report["metrics"]["skill_coverage"] == pytest.approx(185 / 210, abs=1e-6)
    queries = details["queries"]
    for name in ("recall_at_10", "precision_at_5", "mrr", "ndcg_at_10"):
        mean_value = sum(query["metrics"][name] for query in queries) / len(queries)
        assert report["metrics"][name] == pytest.approx(mean_value, abs=2e-6)
        assert 0.0 <= report["metrics"][name] <= 1.0
    graded_queries = 0
    for query in queries:
        assert len(query["ranked_job_ids"]) == 16
        assert len(set(query["ranked_job_ids"])) == 16
        assert query["relevant_job_ids"]
        assert set(query["relevant_job_ids"]) <= set(query["ranked_job_ids"])
        if query["source"] == "bank":
            assert set(query["relevance_grades"]) == set(query["relevant_job_ids"])
            assert set(query["relevance_grades"].values()) <= {1, 2}
            if 2 in query["relevance_grades"].values():
                graded_queries += 1
    assert graded_queries > 0
    assert report["metrics"]["abstention_accuracy"] == 1.0
    assert report["metrics"]["unknown_skill_rate"] == pytest.approx(6 / 165, abs=1e-6)


def test_metrics_evaluation_report_is_schema_valid_and_baseline_metrics(
    outcome, artifact, bank
):
    report = outcome.report
    assert set(report) == REPORT_KEYS
    assert schema.validate_eval_report(report) == []
    assert report["schema_version"] == 1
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
    for key, expected in BASELINE_METRICS.items():
        if key == "determinism_ok":
            assert metrics[key] is True
        else:
            assert metrics[key] == pytest.approx(expected, abs=1e-6)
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


def test_metrics_ranking_is_bounded_and_tie_breaks_by_job_id(artifact, tax):
    ranking = evaluate.rank_offers(artifact, ["Python", "SQL"], tax)
    assert len(ranking) == 16
    for entry in ranking:
        assert 0.0 <= entry["score"] <= 1.0
        assert entry["bm25_score"] >= 0.0
        assert -1.0 <= entry["vector_similarity"] <= 1.0
    ordered = sorted(ranking, key=lambda item: (-item["score"], item["job_id"]))
    assert [entry["job_id"] for entry in ranking] == [
        entry["job_id"] for entry in ordered
    ]
    assert evaluate.rank_offers(artifact, ["Python", "SQL"], tax) == ranking
    empty_query = evaluate.rank_offers(artifact, [], tax)
    assert all(entry["score"] == 0.0 for entry in empty_query)
    assert [entry["job_id"] for entry in empty_query] == sorted(
        entry["job_id"] for entry in empty_query
    )
    modified = copy.deepcopy(artifact)
    duplicate = copy.deepcopy(modified["model"]["offer_index"][0])
    duplicate["job_id"] = "synth-offer-00"
    modified["model"]["offer_index"].append(duplicate)
    tied = evaluate.rank_offers(modified, ["Python", "SQL"], tax)
    by_id = {entry["job_id"]: entry for entry in tied}
    assert by_id["synth-offer-00"]["score"] == by_id["synth-offer-01"]["score"]
    ids = [entry["job_id"] for entry in tied]
    assert ids.index("synth-offer-00") < ids.index("synth-offer-01")
    with pytest.raises(evaluate.EvaluationError):
        evaluate.rank_offers({"model": {}}, ["Python"], tax)
    with pytest.raises(evaluate.EvaluationError):
        evaluate.rank_offers(artifact, ["Python", ""], tax)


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
    for key, value in BASELINE_METRICS.items():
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
