"""Deterministic evaluation of extraction contract v1 against a gold set.

Gold records: ``{"sample_id", "split", "expected", "description"?}``. The
``expected`` object may be a full contract or a partial one: a field is scored
only when it is present in ``expected``. ``description`` is optional; when it is
absent the evidence check is structural (presence, length, PII) and the report
says so with ``evidence_check="structural"``. Predictions: ``{"sample_id",
"extraction", "usage"?}``; missing predictions count as invalid and as having no
accepted values.

Formulas (micro-averaged, deterministic):

- ``schema_valid_rate`` (row level): schema-valid predictions / gold samples of
  the split.
- ``evidence_valid_rate`` (value level): values with valid evidence / extracted
  values, i.e. ``1 - invalid_values / values``. If the split extracts no values,
  the rate is defined as ``0.0`` and the report shows ``values_extracted=0``;
  coverage/abstention explain why there is nothing to measure.
- ``hallucination_rate`` (value level): extracted values with invalid evidence /
  extracted values of schema-valid predictions.
- ``coverage``: gold samples with at least one accepted value
  (``accepted_value_count > 0``) / gold samples. A value with a missing reason,
  a salary error, PII or invalid evidence is not accepted.
- ``abstention_rate``: predictions with no accepted value / predictions present.
- skills/languages/benefits F1: micro precision/recall over sets; a missing side
  counts as an empty set and an empty comparison scores 1.0. Skill sets use the
  canonical name; must-have F1 uses only items with ``must=true``.
- ``seniority_accuracy``: exact canonical ``seniority.v``.
- ``years_within_1_accuracy``: expected min (or max) non-null and predicted
  within ±1 year, with ``null`` matching ``null``.
- ``education_accuracy``: exact canonical ``education.level`` (free-text
  ``field`` is not scored exactly).
- ``contract_accuracy``: every expected contract type/schedule matches.
- ``ai_usage_accuracy``: expected type and/or uses match.
- ``salary_accuracy``: ``mentioned`` matches; when expected mentions salary,
  period (unless ``unknown``), currency (when labelled) and min/max (2 %
  tolerance, ``null`` matching ``null``) also match.
- ``latency_p50_ms``, ``latency_p95_ms`` and ``cost_per_1000_eur`` are reported
  only when ``usage`` provides them; they are not enforced unless they appear in
  the thresholds file.

When the gold split carries no ``description``/``description_clean`` (or only
some rows do), substring evidence cannot be measured: both evidence metrics are
reported as ``null`` and listed in ``unverified_metrics``. If their thresholds
are active, the evaluation fails instead of passing on a structural check.

Threshold keys not starting with ``_`` are enforced; unknown metrics fail rather
than pass silently. ``hallucination_rate``, ``abstention_rate``, latencies and
cost are upper bounds; the rest are lower bounds.
"""
from __future__ import annotations

import math
from pathlib import Path

from ai_extraction import contract, cost, normalize, validate

LOWER_IS_BETTER = {
    "hallucination_rate",
    "abstention_rate",
    "latency_p50_ms",
    "latency_p95_ms",
    "cost_per_1000_eur",
}


def read_jsonl(path):
    records = []
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if line:
                records.append(validate.loads_strict(line))
    return records


def _percentile(values, percentile):
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(math.ceil(percentile / 100 * len(ordered))) - 1))
    return ordered[index]


def _prf(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def _update_sets(totals, predicted, expected):
    totals["tp"] += len(predicted & expected)
    totals["fp"] += len(predicted - expected)
    totals["fn"] += len(expected - predicted)
    totals["samples"] += 1


def _ratio(numerator, denominator):
    return None if denominator == 0 else numerator / denominator


def _within(value, expected, tolerance=1):
    if expected is None:
        return value is None
    return value is not None and abs(value - expected) <= tolerance


def _money_matches(value, expected):
    if expected is None:
        return value is None
    return value is not None and abs(value - expected) <= max(1.0, 0.02 * abs(expected))


def _field_sets(extraction, field):
    items = extraction.get(field) or []
    if field == "languages":
        return {
            (item.get("name"), item.get("level"))
            for item in items
            if item.get("name") is not None
        }
    return {item.get("name") for item in items if item.get("name") is not None}


def _skill_sets(extraction, must_only=False):
    items = extraction.get("skills") or []
    return {
        item.get("name")
        for item in items
        if item.get("name") is not None and (not must_only or item.get("must") is True)
    }


def evaluate(gold, predictions, split="test", thresholds=None):
    """Evaluate predictions against a gold split and enforce the thresholds."""
    thresholds = thresholds if thresholds is not None else contract.load_thresholds()
    samples = [record for record in gold if str(record.get("split")) == split]
    if not samples:
        raise ValueError(f"no gold samples for split {split!r}")

    prediction_by_id = {}
    duplicates = 0
    for prediction in predictions:
        sample_id = prediction.get("sample_id")
        if sample_id is None:
            continue
        if sample_id in prediction_by_id:
            duplicates += 1
        prediction_by_id[sample_id] = prediction

    sets = {
        "skills": {"tp": 0, "fp": 0, "fn": 0, "samples": 0},
        "skills_must": {"tp": 0, "fp": 0, "fn": 0, "samples": 0},
        "languages": {"tp": 0, "fp": 0, "fn": 0, "samples": 0},
        "benefits": {"tp": 0, "fp": 0, "fn": 0, "samples": 0},
    }
    # scalar[name] = [scored samples, correct samples]
    scalar = {
        "seniority": [0, 0],
        "years": [0, 0],
        "education": [0, 0],
        "contract": [0, 0],
        "ai_usage": [0, 0],
        "salary": [0, 0],
    }
    schema_valid = 0
    values = 0
    invalid_values = 0
    accepted_values_total = 0
    covered = 0
    abstained = 0
    predictions_present = 0
    matched_ids = []
    missing_ids = []
    with_description = 0
    latencies = []
    usage_costs = []

    for record in samples:
        sample_id = record.get("sample_id")
        description = record.get("description") or record.get("description_clean")
        if isinstance(description, str) and description.strip():
            with_description += 1
        else:
            description = None
        raw_expected = record.get("expected") or {}
        expected = normalize.normalize_extraction(raw_expected)

        prediction = prediction_by_id.get(sample_id)
        if prediction is None:
            missing_ids.append(sample_id)
            result = {
                "status": "invalid",
                "errors": [{"path": "root", "error": "missing_prediction"}],
                "value_count": 0,
                "invalid_value_count": 0,
                "normalized": {},
                "abstained_fields": [],
            }
        else:
            predictions_present += 1
            matched_ids.append(sample_id)
            result = validate.validate_extraction(
                prediction.get("extraction"), description=description
            )
            usage = prediction.get("usage") or {}
            if isinstance(usage.get("latency_ms"), (int, float)):
                latencies.append(float(usage["latency_ms"]))
            if isinstance(usage.get("input_tokens"), (int, float)) and isinstance(
                usage.get("output_tokens"), (int, float)
            ):
                try:
                    usage_costs.append(
                        cost.unit_cost_eur(
                            usage["input_tokens"],
                            usage["output_tokens"],
                            usage.get("model") or contract.MODEL,
                        )
                    )
                except ValueError:
                    pass

        schema_ok = result.get("schema_valid", result["status"] != "invalid")
        if schema_ok:
            schema_valid += 1
            values += result["value_count"]
            invalid_values += result["invalid_value_count"]
        accepted_values = result.get("accepted_value_count", 0)
        accepted_values_total += accepted_values
        if accepted_values > 0:
            covered += 1
        if result["status"] == "abstained":
            abstained += 1

        predicted = result["normalized"] if schema_ok else {}

        if isinstance(raw_expected.get("skills"), list):
            _update_sets(sets["skills"], _skill_sets(predicted), _skill_sets(expected))
            _update_sets(
                sets["skills_must"],
                _skill_sets(predicted, must_only=True),
                _skill_sets(expected, must_only=True),
            )
        for field in ("languages", "benefits"):
            if isinstance(raw_expected.get(field), list):
                _update_sets(sets[field], _field_sets(predicted, field), _field_sets(expected, field))

        expected_seniority = raw_expected.get("seniority")
        if isinstance(expected_seniority, dict) and "v" in expected_seniority:
            scalar["seniority"][0] += 1
            if predicted.get("seniority", {}).get("v") == expected.get("seniority", {}).get("v"):
                scalar["seniority"][1] += 1

        expected_years = raw_expected.get("years")
        if isinstance(expected_years, dict) and (
            expected_years.get("min") is not None or expected_years.get("max") is not None
        ):
            predicted_years = predicted.get("years", {})
            if _within(predicted_years.get("min"), expected["years"]["min"]) and _within(
                predicted_years.get("max"), expected["years"]["max"]
            ):
                scalar["years"][1] += 1
            scalar["years"][0] += 1

        expected_education = raw_expected.get("education")
        if isinstance(expected_education, dict) and "level" in expected_education:
            scalar["education"][0] += 1
            if predicted.get("education", {}).get("level") == expected.get("education", {}).get("level"):
                scalar["education"][1] += 1

        expected_contract = raw_expected.get("contract")
        if isinstance(expected_contract, dict) and any(
            expected_contract.get(key) is not None for key in ("type", "schedule")
        ):
            predicted_contract = predicted.get("contract", {})
            checks = [
                predicted_contract.get(key) == expected["contract"].get(key)
                for key in ("type", "schedule")
                if expected_contract.get(key) is not None
            ]
            scalar["contract"][0] += 1
            scalar["contract"][1] += int(all(checks))

        expected_ai = raw_expected.get("ai_usage")
        if isinstance(expected_ai, dict) and (
            expected_ai.get("type") is not None or expected_ai.get("uses") is not None
        ):
            predicted_ai = predicted.get("ai_usage", {})
            checks = []
            if expected_ai.get("type") is not None:
                checks.append(predicted_ai.get("type") == expected["ai_usage"].get("type"))
            if expected_ai.get("uses") is not None:
                checks.append(predicted_ai.get("uses") == expected["ai_usage"].get("uses"))
            scalar["ai_usage"][0] += 1
            scalar["ai_usage"][1] += int(all(checks))

        expected_salary = raw_expected.get("salary_mentioned")
        if isinstance(expected_salary, dict) and "mentioned" in expected_salary:
            predicted_salary = predicted.get("salary_mentioned", {})
            normal_salary = expected.get("salary_mentioned", {})
            checks = [predicted_salary.get("mentioned") == normal_salary.get("mentioned")]
            if normal_salary.get("mentioned"):
                if expected_salary.get("period") not in (None, "unknown"):
                    checks.append(predicted_salary.get("period") == normal_salary.get("period"))
                if expected_salary.get("currency") is not None:
                    checks.append(predicted_salary.get("currency") == normal_salary.get("currency"))
                for key in ("min", "max"):
                    if key in expected_salary:
                        checks.append(_money_matches(predicted_salary.get(key), normal_salary.get(key)))
            scalar["salary"][0] += 1
            scalar["salary"][1] += int(all(checks))

    n = len(samples)
    metrics = {
        "schema_valid_rate": schema_valid / n,
        "evidence_valid_rate": (
            (values - invalid_values) / values if values else 0.0
        ),
        "hallucination_rate": (invalid_values / values) if values else 0.0,
        "seniority_accuracy": _ratio(*reversed(scalar["seniority"])),
        "years_within_1_accuracy": _ratio(*reversed(scalar["years"])),
        "education_accuracy": _ratio(*reversed(scalar["education"])),
        "contract_accuracy": _ratio(*reversed(scalar["contract"])),
        "ai_usage_accuracy": _ratio(*reversed(scalar["ai_usage"])),
        "salary_accuracy": _ratio(*reversed(scalar["salary"])),
        "coverage": covered / n,
        "abstention_rate": _ratio(abstained, predictions_present),
    }
    for name, totals in sets.items():
        precision, recall, f1 = _prf(totals["tp"], totals["fp"], totals["fn"])
        metrics[f"{name}_f1"] = f1 if totals["samples"] else None
        metrics[f"{name}_precision"] = precision if totals["samples"] else None
        metrics[f"{name}_recall"] = recall if totals["samples"] else None
    metrics["latency_p50_ms"] = _percentile(latencies, 50)
    metrics["latency_p95_ms"] = _percentile(latencies, 95)
    metrics["cost_per_1000_eur"] = (
        1000 * sum(usage_costs) / len(usage_costs) if usage_costs else None
    )

    if with_description == 0:
        evidence_check = "structural"
    elif with_description == n:
        evidence_check = "substring"
    else:
        evidence_check = "partial"

    unverified_metrics = []
    if evidence_check != "substring":
        # Substring evidence cannot be checked without the source text: do not
        # report a green rate that was never measured.
        unverified_metrics = ["evidence_valid_rate", "hallucination_rate"]
        metrics["evidence_valid_rate"] = None
        metrics["hallucination_rate"] = None

    failures = check_thresholds(metrics, thresholds)
    for failure in failures:
        if failure["metric"] in unverified_metrics:
            failure["reason"] = "evidence_not_verifiable_without_description"
    active_thresholds = {
        key: value for key, value in thresholds.items() if not key.startswith("_")
    }
    return {
        "split": split,
        "samples": n,
        "predictions_matched": len(matched_ids),
        "predictions_missing": missing_ids,
        "predictions_duplicated_ids": duplicates,
        "predictions_unmatched": len(
            [key for key in prediction_by_id if key not in {r.get("sample_id") for r in samples}]
        ),
        "evidence_check": evidence_check,
        "unverified_metrics": unverified_metrics,
        "values_extracted": values,
        "values_with_invalid_evidence": invalid_values,
        "values_accepted": accepted_values_total,
        "metrics": metrics,
        "thresholds": active_thresholds,
        "failures": failures,
        "passed": not failures,
    }


def check_thresholds(metrics, thresholds):
    """Return the thresholds not met (unknown metrics fail, they do not pass)."""
    failures = []
    for key, limit in thresholds.items():
        if key.startswith("_"):
            continue
        value = metrics.get(key)
        lower_is_better = key in LOWER_IS_BETTER
        if value is None:
            failures.append(
                {"metric": key, "value": None, "threshold": limit, "reason": "metric_not_computed"}
            )
            continue
        if lower_is_better:
            passed = value <= limit
            direction = "<="
        else:
            passed = value >= limit
            direction = ">="
        if not passed:
            failures.append(
                {
                    "metric": key,
                    "value": value,
                    "threshold": limit,
                    "reason": f"expected {direction} {limit}",
                }
            )
    return failures


def evaluate_files(gold_path, predictions_path, split="test", thresholds_path=None):
    thresholds = (
        contract.load_thresholds(thresholds_path)
        if thresholds_path is not None
        else contract.load_thresholds()
    )
    return evaluate(
        read_jsonl(gold_path),
        read_jsonl(predictions_path),
        split=split,
        thresholds=thresholds,
    )
