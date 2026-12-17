"""Evaluation tests: deterministic metrics, thresholds and split handling.

The gold is synthetic, in memory or in a temporary JSONL, and the predictions
are the reference extraction plus controlled defects. No network is used.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _ai_fixtures import (  # noqa: E402
    DESCRIPTION,
    abstained_extraction,
    gold_record,
    prediction_record,
    valid_extraction,
)
from ai_extraction import cli, eval as evaluation  # noqa: E402

SECOND_DESCRIPTION = "Junior analyst. Python required."


def _second_extraction():
    extraction = abstained_extraction()
    extraction["seniority"] = {
        "v": "Junior",
        "c": "high",
        "e": "Junior analyst",
        "r": None,
    }
    extraction["skills"] = [
        {"name": "Python", "must": True, "c": "high", "e": "Python required"}
    ]
    return extraction


def _gold():
    return [
        gold_record("s1", valid_extraction()),
        gold_record(
            "s2",
            {"seniority": {"v": "Junior"}, "skills": [{"name": "Python", "must": True}]},
            description=SECOND_DESCRIPTION,
        ),
    ]


def _predictions():
    return [
        prediction_record("s1", valid_extraction()),
        prediction_record("s2", _second_extraction()),
    ]


def test_eval_passes_with_matching_gold():
    report = evaluation.evaluate(_gold(), _predictions(), split="test")
    assert report["passed"] is True
    assert report["failures"] == []
    assert report["samples"] == 2
    assert report["evidence_check"] == "substring"
    metrics = report["metrics"]
    assert metrics["schema_valid_rate"] == 1.0
    assert metrics["evidence_valid_rate"] == 1.0
    assert metrics["hallucination_rate"] == 0.0
    assert metrics["skills_f1"] == 1.0
    assert metrics["skills_must_f1"] == 1.0
    assert metrics["seniority_accuracy"] == 1.0
    assert metrics["years_within_1_accuracy"] == 1.0
    assert metrics["education_accuracy"] == 1.0
    assert metrics["languages_f1"] == 1.0
    assert metrics["benefits_f1"] == 1.0
    assert metrics["contract_accuracy"] == 1.0
    assert metrics["ai_usage_accuracy"] == 1.0
    assert metrics["salary_accuracy"] == 1.0
    assert metrics["coverage"] == 1.0
    assert metrics["abstention_rate"] == 0.0


def test_eval_measures_missing_skills_as_recall_loss():
    predictions = _predictions()
    predictions[0]["extraction"] = valid_extraction()
    predictions[0]["extraction"]["skills"] = [
        {"name": "Python", "must": True, "c": "high", "e": "Python is required"}
    ]
    report = evaluation.evaluate(
        _gold(), predictions, split="test", thresholds={"skills_f1": 0.8}
    )
    assert report["metrics"]["skills_f1"] == pytest.approx(2 / 3)
    assert report["metrics"]["skills_must_f1"] == 1.0
    assert any(failure["metric"] == "skills_f1" for failure in report["failures"])


def test_eval_fails_when_a_threshold_is_not_met():
    report = evaluation.evaluate(
        _gold(), _predictions(), split="test", thresholds={"skills_f1": 1.01}
    )
    assert report["passed"] is False
    assert report["failures"] == [
        {
            "metric": "skills_f1",
            "value": 1.0,
            "threshold": 1.01,
            "reason": "expected >= 1.01",
        }
    ]


def test_eval_fails_when_a_metric_is_not_computed():
    report = evaluation.evaluate(
        _gold(), _predictions(), split="test", thresholds={"unknown_metric": 1}
    )
    assert report["passed"] is False
    assert report["failures"][0]["reason"] == "metric_not_computed"


def test_eval_without_description_does_not_fake_evidence_metrics():
    gold = [
        gold_record("s1", valid_extraction(), description=None),
        gold_record("s2", {"seniority": {"v": "Junior"}}, description=None),
    ]
    predictions = _predictions()
    predictions[0]["extraction"] = valid_extraction()
    predictions[0]["extraction"]["years"]["e"] = "this evidence is not in the text"

    report = evaluation.evaluate(
        gold,
        predictions,
        split="test",
        thresholds={"evidence_valid_rate": 0.98, "hallucination_rate": 0.02},
    )
    assert report["evidence_check"] == "structural"
    assert report["metrics"]["evidence_valid_rate"] is None
    assert report["metrics"]["hallucination_rate"] is None
    assert set(report["unverified_metrics"]) == {
        "evidence_valid_rate",
        "hallucination_rate",
    }
    assert report["passed"] is False
    assert {failure["metric"] for failure in report["failures"]} == {
        "evidence_valid_rate",
        "hallucination_rate",
    }
    assert all(
        failure["reason"] == "evidence_not_verifiable_without_description"
        for failure in report["failures"]
    )

    # Metrics that do not need the source text can still pass on their own.
    report = evaluation.evaluate(
        gold,
        predictions,
        split="test",
        thresholds={"schema_valid_rate": 0.9, "coverage": 0.9},
    )
    assert report["passed"] is True
    assert report["metrics"]["schema_valid_rate"] == 1.0


def test_eval_detects_hallucinated_evidence_with_description():
    predictions = _predictions()
    predictions[0]["extraction"] = valid_extraction()
    predictions[0]["extraction"]["years"]["min"] = 7
    predictions[0]["extraction"]["years"]["max"] = 9
    predictions[0]["extraction"]["years"]["e"] = "7-9 years of experience"
    report = evaluation.evaluate(_gold(), predictions, split="test")
    assert report["evidence_check"] == "substring"
    assert report["metrics"]["schema_valid_rate"] == 1.0
    assert report["metrics"]["evidence_valid_rate"] == pytest.approx(14 / 15)
    assert report["metrics"]["hallucination_rate"] == pytest.approx(1 / 15)
    assert report["values_extracted"] == 15
    assert report["values_with_invalid_evidence"] == 1
    assert any(failure["metric"] == "evidence_valid_rate" for failure in report["failures"])


def test_eval_metrics_are_value_level_for_partial_and_total_evidence_failures():
    gold = [gold_record("s1", valid_extraction())]
    loose = {
        "schema_valid_rate": 1.0,
        "coverage": 0.0,
        "evidence_valid_rate": 0.0,
        "hallucination_rate": 1.0,
    }

    partial = valid_extraction()
    partial["years"]["min"] = 7
    partial["years"]["max"] = 9
    partial["years"]["e"] = "7-9 years of experience"
    report = evaluation.evaluate(
        gold, [prediction_record("s1", partial)], split="test", thresholds=loose
    )
    assert report["metrics"]["schema_valid_rate"] == 1.0
    assert report["metrics"]["coverage"] == 1.0
    assert report["values_extracted"] == 13
    assert report["values_with_invalid_evidence"] == 1
    assert report["metrics"]["evidence_valid_rate"] == pytest.approx(12 / 13)
    assert report["metrics"]["hallucination_rate"] == pytest.approx(1 / 13)
    assert report["passed"] is True

    # A description that contains none of the predicted values: the repair
    # cannot find a valid fragment, so every value keeps invalid evidence.
    unrelated_gold = [
        gold_record(
            "s1",
            valid_extraction(),
            description="A completely unrelated description about gardening and cooking.",
        )
    ]
    report = evaluation.evaluate(
        unrelated_gold,
        [prediction_record("s1", valid_extraction())],
        split="test",
        thresholds=loose,
    )
    assert report["metrics"]["schema_valid_rate"] == 1.0
    assert report["metrics"]["coverage"] == 0.0
    assert report["values_extracted"] == 13
    assert report["values_with_invalid_evidence"] == 13
    assert report["metrics"]["evidence_valid_rate"] == 0.0
    assert report["metrics"]["hallucination_rate"] == 1.0
    assert report["passed"] is True

    # With no extracted values the evidence rate is defined as 0.0 (documented).
    report = evaluation.evaluate(
        gold,
        [prediction_record("s1", abstained_extraction())],
        split="test",
        thresholds={**loose, "hallucination_rate": 0.0},
    )
    assert report["values_extracted"] == 0
    assert report["metrics"]["coverage"] == 0.0
    assert report["metrics"]["evidence_valid_rate"] == 0.0
    assert report["metrics"]["hallucination_rate"] == 0.0
    assert report["metrics"]["abstention_rate"] == 1.0


def test_eval_coverage_counts_only_accepted_values():
    invalid_salary = {
        "mentioned": True,
        "raw": "Competitive salary",
        "min": None,
        "max": None,
        "currency": None,
        "period": "unknown",
        "c": "high",
        "e": "Competitive salary",
        "r": "no amount",
    }
    salary_gold = [
        gold_record(
            "s1", {}, description="Competitive salary offered."
        )
    ]
    salary_only = abstained_extraction()
    salary_only["salary_mentioned"] = invalid_salary
    report = evaluation.evaluate(
        salary_gold,
        [prediction_record("s1", salary_only)],
        split="test",
        thresholds={"coverage": 0.0},
    )
    assert report["metrics"]["coverage"] == 0.0
    assert report["values_extracted"] == 1
    assert report["values_accepted"] == 0

    missing_reason = abstained_extraction()
    missing_reason["contract"] = {
        "type": "unknown",
        "schedule": "full_time",
        "c": "high",
        "e": "Permanent contract",
        "r": None,
    }
    missing_gold = [
        gold_record("s1", {}, description="Permanent contract offered.")
    ]
    report = evaluation.evaluate(
        missing_gold,
        [prediction_record("s1", missing_reason)],
        split="test",
        thresholds={"coverage": 0.0},
    )
    assert report["metrics"]["coverage"] == 0.0
    assert report["values_extracted"] == 1
    assert report["values_accepted"] == 0

    pii = abstained_extraction()
    pii["skills"] = [
        {"name": "jobs@example.com", "must": True, "c": "high", "e": "Python required"}
    ]
    pii_gold = [gold_record("s1", {}, description="Python required.")]
    report = evaluation.evaluate(
        pii_gold,
        [prediction_record("s1", pii)],
        split="test",
        thresholds={"coverage": 0.0},
    )
    assert report["metrics"]["coverage"] == 0.0
    assert report["values_extracted"] == 0
    assert report["values_accepted"] == 0
    assert "jobs@example.com" not in json.dumps(report)

    mixed = abstained_extraction()
    mixed["skills"] = [
        {"name": "Python", "must": True, "c": "high", "e": "Python required"}
    ]
    mixed["salary_mentioned"] = invalid_salary
    mixed_gold = [
        gold_record(
            "s1", {}, description="Python required. Competitive salary offered."
        )
    ]
    report = evaluation.evaluate(
        mixed_gold,
        [prediction_record("s1", mixed)],
        split="test",
        thresholds={"coverage": 1.0},
    )
    assert report["metrics"]["coverage"] == 1.0
    assert report["values_extracted"] == 2
    assert report["values_accepted"] == 1


def test_eval_years_tolerance_and_mismatch():
    gold = [gold_record("s1", valid_extraction())]

    within = valid_extraction()
    within["years"]["min"] = 4
    within["years"]["max"] = 6
    report = evaluation.evaluate(
        gold,
        [prediction_record("s1", within)],
        split="test",
        thresholds={"years_within_1_accuracy": 0.8},
    )
    assert report["metrics"]["years_within_1_accuracy"] == 1.0
    assert report["passed"] is True

    outside = valid_extraction()
    outside["years"]["min"] = 7
    outside["years"]["max"] = 8
    report = evaluation.evaluate(
        gold,
        [prediction_record("s1", outside)],
        split="test",
        thresholds={"years_within_1_accuracy": 0.8},
    )
    assert report["metrics"]["years_within_1_accuracy"] == 0.0
    assert report["passed"] is False


def test_eval_counts_missing_and_duplicate_predictions():
    predictions = [prediction_record("s1", valid_extraction())] * 2
    report = evaluation.evaluate(_gold(), predictions, split="test")
    assert report["predictions_missing"] == ["s2"]
    assert report["predictions_duplicated_ids"] == 1
    assert report["metrics"]["schema_valid_rate"] == 0.5
    assert report["metrics"]["coverage"] == 0.5
    # A missing prediction has no values: it is visible in schema/coverage, not
    # in the value-level evidence rate.
    assert report["values_extracted"] == 13
    assert report["metrics"]["evidence_valid_rate"] == 1.0
    assert report["predictions_matched"] == 1


def test_eval_filters_by_split():
    extra = gold_record("s-dev", valid_extraction(), split="dev")
    gold = _gold() + [extra]
    report = evaluation.evaluate(gold, _predictions(), split="test")
    assert report["samples"] == 2
    assert report["split"] == "test"


def test_eval_reports_usage_latency_and_cost():
    predictions = _predictions()
    usage = {"input_tokens": 2300, "output_tokens": 700, "model": "gpt-oss-20b"}
    predictions[0]["usage"] = {**usage, "latency_ms": 100}
    predictions[1]["usage"] = {**usage, "latency_ms": 300}
    report = evaluation.evaluate(_gold(), predictions, split="test")
    assert report["metrics"]["latency_p50_ms"] == 100
    assert report["metrics"]["latency_p95_ms"] == 300
    assert report["metrics"]["cost_per_1000_eur"] == pytest.approx(
        1000 * ((2300 * 0.07) + (700 * 0.30)) / 1_000_000 / 1.08
    )


def test_eval_requires_a_non_empty_split():
    with pytest.raises(ValueError):
        evaluation.evaluate(_gold(), _predictions(), split="dev")


def _write_jsonl(path, records):
    path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records) + "\n",
        encoding="utf-8",
    )


def test_eval_cli_writes_the_report(tmp_path, capsys):
    gold_path = tmp_path / "gold.jsonl"
    predictions_path = tmp_path / "predictions.jsonl"
    thresholds_path = tmp_path / "thresholds.json"
    report_path = tmp_path / "report.json"
    _write_jsonl(gold_path, _gold())
    _write_jsonl(predictions_path, _predictions())
    thresholds_path.write_text(json.dumps({"skills_f1": 0.8}), encoding="utf-8")

    code = cli.main(
        [
            "eval",
            "--gold",
            str(gold_path),
            "--predictions",
            str(predictions_path),
            "--split",
            "test",
            "--thresholds",
            str(thresholds_path),
            "--report",
            str(report_path),
        ]
    )
    capsys.readouterr()
    assert code == 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["passed"] is True
    assert report["metrics"]["skills_f1"] == 1.0

    thresholds_path.write_text(json.dumps({"skills_f1": 1.01}), encoding="utf-8")
    code = cli.main(
        [
            "eval",
            "--gold",
            str(gold_path),
            "--predictions",
            str(predictions_path),
            "--thresholds",
            str(thresholds_path),
            "--report",
            str(report_path),
        ]
    )
    capsys.readouterr()
    assert code == 1
