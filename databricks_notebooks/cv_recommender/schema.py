"""Pure data schemas for the CV recommender contract (standard library only).

The schemas describe the structured records exchanged by the recommender:
offer profiles (never carrying internal offer text), in-memory CV queries,
recommendations, offline evaluation reports and the artifact metadata.
Validation functions return human-readable error lists instead of raising.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass
from typing import Any

SCHEMA_VERSION = 1
GATE_STATUSES = ("promoted", "challenger", "rejected")
LANGUAGES = ("es", "en")
MAX_SALARY_EUR = 1_000_000

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
GIT_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
MODEL_VERSION_RE = re.compile(r"^v\d{8}-[0-9a-f]{8}$")

_PREFERENCES = ("country", "work_mode", "seniority", "min_salary_eur")


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: Any) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, ValueError):
        return False


def join_path(path: str, name: str) -> str:
    return f"{path}.{name}" if path else name


def check_object(record: Any, path: str, required, optional=()):
    """Check a JSON object against a closed required/optional key union."""
    if not isinstance(record, dict):
        return [f"{path or 'objeto'}: debe ser un objeto JSON"]
    errors = []
    allowed = set(required) | set(optional)
    for key in required:
        if key not in record:
            errors.append(f"{join_path(path, key)}: campo obligatorio ausente")
    for key in record:
        if not isinstance(key, str):
            errors.append(f"{path or 'objeto'}: clave no textual no permitida")
        elif key not in allowed:
            errors.append(f"{join_path(path, key)}: campo no permitido")
    return errors


def check_string(value: Any, path: str, *, nullable: bool = False, non_empty: bool = True, max_length: int | None = None):
    if value is None:
        return [] if nullable else [f"{path}: no puede ser nulo"]
    if not isinstance(value, str):
        return [f"{path}: debe ser una cadena"]
    if non_empty and not value.strip():
        return [f"{path}: no puede estar vacío"]
    if max_length is not None and len(value) > max_length:
        return [f"{path}: supera {max_length} caracteres"]
    return []


def check_single_line(value: Any, path: str, *, nullable: bool = False, non_empty: bool = True, max_length: int | None = None):
    errors = check_string(value, path, nullable=nullable, non_empty=non_empty, max_length=max_length)
    if isinstance(value, str) and ("\n" in value or "\r" in value):
        errors.append(f"{path}: no puede contener saltos de línea")
    return errors


def check_number(value: Any, path: str, *, nullable: bool = False, minimum: float | None = None, maximum: float | None = None):
    if value is None:
        return [] if nullable else [f"{path}: no puede ser nulo"]
    if not is_number(value):
        return [f"{path}: debe ser un número finito"]
    errors = []
    if minimum is not None and value < minimum:
        errors.append(f"{path}: es menor que {minimum}")
    if maximum is not None and value > maximum:
        errors.append(f"{path}: es mayor que {maximum}")
    return errors


def check_bool(value: Any, path: str):
    if not isinstance(value, bool):
        return [f"{path}: debe ser booleano"]
    return []


def check_date(value: Any, path: str, *, nullable: bool = False):
    if value is None:
        return [] if nullable else [f"{path}: no puede ser nulo"]
    if not isinstance(value, str) or not DATE_RE.match(value):
        return [f"{path}: debe ser una fecha YYYY-MM-DD"]
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return [f"{path}: no es una fecha válida"]
    return []


def check_timestamp_utc(value: Any, path: str):
    if not isinstance(value, str) or not value.strip():
        return [f"{path}: debe ser una marca temporal ISO-8601 UTC"]
    text = value.strip()
    try:
        parsed = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return [f"{path}: debe ser una marca temporal ISO-8601 UTC"]
    if parsed.tzinfo is None or parsed.utcoffset() != dt.timedelta(0):
        return [f"{path}: la marca temporal debe estar en UTC"]
    if "T" not in text and " " not in text:
        return [f"{path}: debe incluir fecha y hora ISO-8601"]
    return []


def check_sha256(value: Any, path: str):
    if not isinstance(value, str) or not SHA256_RE.match(value):
        return [f"{path}: debe ser un SHA-256 hexadecimal de 64 caracteres"]
    return []


def check_git_commit(value: Any, path: str):
    if not isinstance(value, str) or not GIT_COMMIT_RE.match(value):
        return [f"{path}: debe ser un commit hexadecimal de 7 a 40 caracteres"]
    return []


# --- OfferProfile ----------------------------------------------------------
OFFER_PROFILE_REQUIRED = ("job_id", "role_category", "skills")
OFFER_PROFILE_OPTIONAL = (
    "seniority",
    "country",
    "work_mode",
    "salary_min_eur",
    "salary_max_eur",
    "posted_date",
    "employment_type",
)


def validate_offer_profile(record: Any, path: str = ""):
    """Validate an internal offer profile (no description_clean or free text)."""
    errors = check_object(record, path, OFFER_PROFILE_REQUIRED, OFFER_PROFILE_OPTIONAL)
    if not isinstance(record, dict):
        return errors
    for key in ("job_id", "role_category"):
        if key in record:
            errors.extend(check_string(record[key], join_path(path, key)))
    for key in ("seniority", "country", "work_mode", "employment_type"):
        if key in record:
            errors.extend(check_string(record[key], join_path(path, key), nullable=True))
    for key in ("salary_min_eur", "salary_max_eur"):
        if key in record:
            errors.extend(
                check_number(
                    record[key],
                    join_path(path, key),
                    nullable=True,
                    minimum=0,
                    maximum=MAX_SALARY_EUR,
                )
            )
    min_salary = record.get("salary_min_eur")
    max_salary = record.get("salary_max_eur")
    if is_number(min_salary) and is_number(max_salary) and min_salary > max_salary:
        errors.append(f"{join_path(path, 'salary_min_eur')}: no puede superar salary_max_eur")
    if "posted_date" in record:
        errors.extend(check_date(record["posted_date"], join_path(path, "posted_date"), nullable=True))
    if "skills" in record:
        skills = record["skills"]
        skills_path = join_path(path, "skills")
        if not isinstance(skills, list):
            errors.append(f"{skills_path}: debe ser una lista")
        else:
            for index, skill in enumerate(skills):
                errors.extend(check_single_line(skill, f"{skills_path}[{index}]"))
    return errors


# --- CvQuery ---------------------------------------------------------------
CV_QUERY_REQUIRED = ("skills", "taxonomy_version")
CV_QUERY_OPTIONAL = ("language", "years_experience", "preferences")


def _validate_cv_evidence(value: Any, path: str):
    errors = check_object(value, path, ("start", "end", "snippet_redacted"))
    if not isinstance(value, dict):
        return errors
    start = value.get("start")
    end = value.get("end")
    if "start" in value and (not is_int(start) or start < 0):
        errors.append(f"{join_path(path, 'start')}: debe ser un entero >= 0")
    if "end" in value and (not is_int(end) or end < 0):
        errors.append(f"{join_path(path, 'end')}: debe ser un entero >= 0")
    if is_int(start) and is_int(end) and end < start:
        errors.append(f"{join_path(path, 'end')}: no puede ser menor que start")
    if "snippet_redacted" in value:
        errors.extend(
            check_single_line(
                value["snippet_redacted"],
                join_path(path, "snippet_redacted"),
                max_length=120,
                non_empty=False,
            )
        )
    return errors


def _validate_cv_skill(value: Any, path: str):
    errors = check_object(value, path, ("skill", "evidence"))
    if not isinstance(value, dict):
        return errors
    if "skill" in value:
        errors.extend(check_single_line(value["skill"], join_path(path, "skill")))
    if "evidence" in value:
        errors.extend(_validate_cv_evidence(value["evidence"], join_path(path, "evidence")))
    return errors


def _validate_preferences(value: Any, path: str):
    errors = check_object(value, path, (), _PREFERENCES)
    if not isinstance(value, dict):
        return errors
    for key in ("country", "work_mode", "seniority"):
        if key in value:
            errors.extend(check_single_line(value[key], join_path(path, key), nullable=True))
    if "min_salary_eur" in value:
        errors.extend(
            check_number(
                value["min_salary_eur"],
                join_path(path, "min_salary_eur"),
                nullable=True,
                minimum=0,
                maximum=MAX_SALARY_EUR,
            )
        )
    return errors


def validate_cv_query(record: Any, path: str = ""):
    """Validate an in-memory CV query (never persisted)."""
    errors = check_object(record, path, CV_QUERY_REQUIRED, CV_QUERY_OPTIONAL)
    if not isinstance(record, dict):
        return errors
    if "language" in record:
        language = record["language"]
        if language is not None and language not in LANGUAGES:
            errors.append(f"{join_path(path, 'language')}: debe ser 'es', 'en' o null")
    if "skills" in record:
        skills = record["skills"]
        skills_path = join_path(path, "skills")
        if not isinstance(skills, list):
            errors.append(f"{skills_path}: debe ser una lista")
        else:
            for index, item in enumerate(skills):
                errors.extend(_validate_cv_skill(item, f"{skills_path}[{index}]"))
    if "years_experience" in record:
        errors.extend(
            check_number(
                record["years_experience"],
                join_path(path, "years_experience"),
                nullable=True,
                minimum=0,
                maximum=80,
            )
        )
    if "preferences" in record and record["preferences"] is not None:
        errors.extend(_validate_preferences(record["preferences"], join_path(path, "preferences")))
    if "taxonomy_version" in record:
        errors.extend(check_string(record["taxonomy_version"], join_path(path, "taxonomy_version")))
    return errors


# --- Recommendation --------------------------------------------------------
RECOMMENDATION_REQUIRED = (
    "rank",
    "job_id",
    "score",
    "score_breakdown",
    "matched_skills",
    "missing_skills",
    "salary_range",
    "apply_url",
    "model_version",
    "data_date",
)
SALARY_RANGE_REQUIRED = ("status", "n", "coverage")
SALARY_RANGE_OPTIONAL = ("min_eur", "max_eur", "median_eur", "reason")


def _validate_score_breakdown(value: Any, path: str):
    if not isinstance(value, dict):
        return [f"{path}: debe ser un objeto JSON"]
    errors = []
    if not value:
        errors.append(f"{path}: no puede estar vacío")
    for key, item in value.items():
        key_path = join_path(path, str(key))
        if key == "version":
            errors.extend(check_string(item, key_path))
        else:
            errors.extend(check_number(item, key_path))
    return errors


def _validate_matched_skill(value: Any, path: str):
    errors = check_object(value, path, ("skill", "offer_field"), ("cv_evidence_redacted",))
    if not isinstance(value, dict):
        return errors
    if "skill" in value:
        errors.extend(check_single_line(value["skill"], join_path(path, "skill")))
    if "offer_field" in value:
        errors.extend(check_single_line(value["offer_field"], join_path(path, "offer_field")))
    if "cv_evidence_redacted" in value:
        errors.extend(
            check_single_line(
                value["cv_evidence_redacted"],
                join_path(path, "cv_evidence_redacted"),
                nullable=True,
                max_length=120,
                non_empty=False,
            )
        )
    return errors


def validate_salary_range(value: Any, path: str = "salary_range"):
    """Validate salary output: usable range or explicit abstention without figures."""
    errors = check_object(value, path, SALARY_RANGE_REQUIRED, SALARY_RANGE_OPTIONAL)
    if not isinstance(value, dict):
        return errors
    status = value.get("status")
    if status not in ("ok", "abstained"):
        errors.append(f"{join_path(path, 'status')}: debe ser 'ok' o 'abstained'")
    if "n" in value and (not is_int(value["n"]) or value["n"] < 0):
        errors.append(f"{join_path(path, 'n')}: debe ser un entero >= 0")
    if "coverage" in value:
        errors.extend(
            check_number(value["coverage"], join_path(path, "coverage"), minimum=0, maximum=1)
        )
    if "reason" in value:
        errors.extend(
            check_single_line(value["reason"], join_path(path, "reason"), nullable=True)
        )
    if status == "ok":
        for key in ("min_eur", "max_eur", "median_eur"):
            if key not in value:
                errors.append(f"{join_path(path, key)}: campo obligatorio ausente para status 'ok'")
            else:
                errors.extend(
                    check_number(
                        value[key],
                        join_path(path, key),
                        minimum=0,
                        maximum=MAX_SALARY_EUR,
                    )
                )
        min_eur = value.get("min_eur")
        median_eur = value.get("median_eur")
        max_eur = value.get("max_eur")
        if is_number(min_eur) and is_number(max_eur) and min_eur > max_eur:
            errors.append(f"{join_path(path, 'min_eur')}: no puede superar max_eur")
        if is_number(min_eur) and is_number(median_eur) and median_eur < min_eur:
            errors.append(f"{join_path(path, 'median_eur')}: no puede ser menor que min_eur")
        if is_number(median_eur) and is_number(max_eur) and median_eur > max_eur:
            errors.append(f"{join_path(path, 'median_eur')}: no puede superar max_eur")
    elif status == "abstained":
        for key in ("min_eur", "max_eur", "median_eur"):
            if key in value:
                errors.append(
                    f"{join_path(path, key)}: no debe incluir cifras cuando status es 'abstained'"
                )
        reason = value.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            errors.append(
                f"{join_path(path, 'reason')}: campo obligatorio no vacío para status 'abstained'"
            )
    return errors


def validate_recommendation(record: Any, path: str = ""):
    """Validate the public recommendation output of retrieval/ranking."""
    errors = check_object(record, path, RECOMMENDATION_REQUIRED)
    if not isinstance(record, dict):
        return errors
    if "rank" in record and (not is_int(record["rank"]) or record["rank"] < 1):
        errors.append(f"{join_path(path, 'rank')}: debe ser un entero >= 1")
    if "job_id" in record:
        errors.extend(check_string(record["job_id"], join_path(path, "job_id")))
    if "score" in record:
        errors.extend(check_number(record["score"], join_path(path, "score")))
    if "score_breakdown" in record:
        errors.extend(
            _validate_score_breakdown(record["score_breakdown"], join_path(path, "score_breakdown"))
        )
    if "matched_skills" in record:
        matched = record["matched_skills"]
        matched_path = join_path(path, "matched_skills")
        if not isinstance(matched, list):
            errors.append(f"{matched_path}: debe ser una lista")
        else:
            for index, item in enumerate(matched):
                errors.extend(_validate_matched_skill(item, f"{matched_path}[{index}]"))
    if "missing_skills" in record:
        missing = record["missing_skills"]
        missing_path = join_path(path, "missing_skills")
        if not isinstance(missing, list):
            errors.append(f"{missing_path}: debe ser una lista")
        else:
            for index, item in enumerate(missing):
                errors.extend(check_single_line(item, f"{missing_path}[{index}]"))
    if "salary_range" in record:
        errors.extend(validate_salary_range(record["salary_range"], join_path(path, "salary_range")))
    if "apply_url" in record:
        errors.extend(
            check_single_line(record["apply_url"], join_path(path, "apply_url"), nullable=True)
        )
    if "model_version" in record:
        errors.extend(check_string(record["model_version"], join_path(path, "model_version")))
    if "data_date" in record:
        errors.extend(check_date(record["data_date"], join_path(path, "data_date")))
    return errors


# --- EvalReport ------------------------------------------------------------
EVAL_REPORT_REQUIRED = (
    "schema_version",
    "model_version",
    "data_date",
    "bank_version",
    "thresholds_version",
    "metrics",
    "passed",
    "failures",
)
# Additive keys emitted by the T-13 (`eval_v2`) real-path evaluation. They are
# optional so v1 reports (eight keys) keep validating.
EVAL_REPORT_OPTIONAL = (
    "evaluation_version",
    "holdout_metrics",
    "segment_metrics",
    "diagnostics",
)
EVAL_SEGMENT_FIELDS = ("language", "role", "seniority", "style")
EVAL_RANKING_METRICS = ("recall_at_10", "precision_at_5", "mrr", "ndcg_at_10")
EVAL_DIAGNOSTIC_SOURCES = ("bank", "holdout")
EVAL_REQUIRED_METRICS = (
    "recall_at_10",
    "precision_at_5",
    "mrr",
    "ndcg_at_10",
    "skill_coverage",
    "unknown_skill_rate",
)
EVAL_ABSTENTION_METRICS = ("abstention_accuracy", "abstention_rate")
EVAL_ALLOWED_METRICS = set(EVAL_REQUIRED_METRICS) | set(EVAL_ABSTENTION_METRICS) | {
    "determinism_ok"
}


def _validate_holdout_metrics(value: Any, path: str):
    required = (
        "queries",
        "leakage_free",
        "recall_at_10",
        "precision_at_5",
        "mrr",
        "ndcg_at_10",
        "hidden_skill_recovery_at_5",
    )
    optional = (
        "queries_total",
        "queries_skipped_no_relevant",
        "abstained_queries",
        "origin_excluded",
        "ranking_depth",
    )
    errors = check_object(value, path, required, optional)
    if not isinstance(value, dict):
        return errors
    for key in (
        "queries",
        "queries_total",
        "queries_skipped_no_relevant",
        "abstained_queries",
    ):
        if key in value and (not is_int(value[key]) or value[key] < 0):
            errors.append(f"{join_path(path, key)}: debe ser un entero >= 0")
    for key in ("leakage_free", "origin_excluded"):
        if key in value:
            errors.extend(check_bool(value[key], join_path(path, key)))
    if "ranking_depth" in value and (
        not is_int(value["ranking_depth"]) or value["ranking_depth"] < 1
    ):
        errors.append(f"{join_path(path, 'ranking_depth')}: debe ser un entero >= 1")
    for key in EVAL_RANKING_METRICS + ("hidden_skill_recovery_at_5",):
        if key in value:
            errors.extend(
                check_number(value[key], join_path(path, key), minimum=0, maximum=1)
            )
    return errors


def _validate_segment_metrics(value: Any, path: str):
    if not isinstance(value, dict):
        return [f"{path}: debe ser un objeto JSON"]
    errors: list[str] = []
    for field, buckets in value.items():
        field_path = join_path(path, str(field))
        if field not in EVAL_SEGMENT_FIELDS:
            errors.append(f"{field_path}: campo de segmento no permitido")
            continue
        if not isinstance(buckets, dict):
            errors.append(f"{field_path}: debe ser un objeto JSON")
            continue
        for label, entry in buckets.items():
            entry_path = join_path(field_path, str(label))
            errors.extend(check_object(entry, entry_path, ("n", "metrics")))
            if not isinstance(entry, dict):
                continue
            if "n" in entry and (not is_int(entry["n"]) or entry["n"] < 0):
                errors.append(f"{join_path(entry_path, 'n')}: debe ser un entero >= 0")
            if "metrics" not in entry:
                continue
            metrics = entry["metrics"]
            metrics_path = join_path(entry_path, "metrics")
            if not isinstance(metrics, dict):
                errors.append(f"{metrics_path}: debe ser un objeto JSON")
                continue
            for metric, stats in metrics.items():
                stats_path = join_path(metrics_path, str(metric))
                if metric not in EVAL_RANKING_METRICS:
                    errors.append(f"{stats_path}: métrica de segmento no permitida")
                    continue
                errors.extend(
                    check_object(stats, stats_path, ("value", "ci_low", "ci_high"))
                )
                if not isinstance(stats, dict):
                    continue
                bounds = {}
                for key in ("value", "ci_low", "ci_high"):
                    if key not in stats:
                        continue
                    errors.extend(
                        check_number(
                            stats[key], join_path(stats_path, key), minimum=0, maximum=1
                        )
                    )
                    if is_number(stats[key]):
                        bounds[key] = float(stats[key])
                if len(bounds) == 3 and not (
                    bounds["ci_low"] <= bounds["value"] <= bounds["ci_high"]
                ):
                    errors.append(
                        f"{stats_path}: el intervalo debe contener la media "
                        "(ci_low <= value <= ci_high)"
                    )
    return errors


def _validate_diagnostic_counts(value: Any, path: str):
    errors = check_object(value, path, ("grade1", "grade2"))
    if not isinstance(value, dict):
        return errors
    for key in ("grade1", "grade2"):
        if key in value and (not is_int(value[key]) or value[key] < 0):
            errors.append(f"{join_path(path, key)}: debe ser un entero >= 0")
    return errors


def _validate_diagnostic_query(value: Any, path: str):
    required = (
        "query_id",
        "source",
        "split",
        "skills",
        "query_skill_coverage",
        "relevant_total",
        "first_relevant_rank",
        "abstained",
        "abstention_reason",
        "metrics",
        "failure_reason",
    )
    optional = ("segment", "relevant_by_role", "relevant_by_country")
    errors = check_object(value, path, required, optional)
    if not isinstance(value, dict):
        return errors
    for key in ("query_id", "split"):
        if key in value:
            errors.extend(check_single_line(value[key], join_path(path, key)))
    if "source" in value and value["source"] not in EVAL_DIAGNOSTIC_SOURCES:
        errors.append(f"{join_path(path, 'source')}: debe ser bank u holdout")
    if "skills" in value:
        skills = value["skills"]
        if not isinstance(skills, list):
            errors.append(f"{join_path(path, 'skills')}: debe ser una lista")
        else:
            for index, skill in enumerate(skills):
                errors.extend(
                    check_single_line(skill, f"{join_path(path, 'skills')}[{index}]")
                )
    if "query_skill_coverage" in value:
        coverage = value["query_skill_coverage"]
        coverage_path = join_path(path, "query_skill_coverage")
        errors.extend(check_object(coverage, coverage_path, ("covered", "total", "rate")))
        if isinstance(coverage, dict):
            for key in ("covered", "total"):
                if key in coverage and (
                    not is_int(coverage[key]) or coverage[key] < 0
                ):
                    errors.append(
                        f"{join_path(coverage_path, key)}: debe ser un entero >= 0"
                    )
            if "rate" in coverage:
                errors.extend(
                    check_number(
                        coverage["rate"],
                        join_path(coverage_path, "rate"),
                        minimum=0,
                        maximum=1,
                    )
                )
    if "relevant_total" in value and (
        not is_int(value["relevant_total"]) or value["relevant_total"] < 0
    ):
        errors.append(f"{join_path(path, 'relevant_total')}: debe ser un entero >= 0")
    if value.get("first_relevant_rank") is not None and (
        not is_int(value["first_relevant_rank"]) or value["first_relevant_rank"] < 1
    ):
        errors.append(
            f"{join_path(path, 'first_relevant_rank')}: debe ser un entero >= 1 o nulo"
        )
    if "abstained" in value:
        errors.extend(check_bool(value["abstained"], join_path(path, "abstained")))
    for key in ("abstention_reason", "failure_reason"):
        if key in value:
            errors.extend(
                check_single_line(
                    value[key], join_path(path, key), nullable=True, max_length=120
                )
            )
    if "metrics" in value:
        metrics = value["metrics"]
        metrics_path = join_path(path, "metrics")
        errors.extend(check_object(metrics, metrics_path, EVAL_RANKING_METRICS))
        if isinstance(metrics, dict):
            for key in EVAL_RANKING_METRICS:
                if key in metrics:
                    errors.extend(
                        check_number(
                            metrics[key],
                            join_path(metrics_path, key),
                            minimum=0,
                            maximum=1,
                        )
                    )
    if "segment" in value and value["segment"] is not None:
        segment = value["segment"]
        segment_path = join_path(path, "segment")
        errors.extend(check_object(segment, segment_path, EVAL_SEGMENT_FIELDS))
        if isinstance(segment, dict):
            for key in EVAL_SEGMENT_FIELDS:
                if key in segment:
                    errors.extend(
                        check_single_line(segment[key], join_path(segment_path, key))
                    )
    if "relevant_by_role" in value and value["relevant_by_role"] is not None:
        errors.extend(
            _validate_diagnostic_counts(
                value["relevant_by_role"], join_path(path, "relevant_by_role")
            )
        )
    if value.get("relevant_by_country") is not None:
        country = value["relevant_by_country"]
        country_path = join_path(path, "relevant_by_country")
        errors.extend(check_object(country, country_path, ("same_country", "other_countries")))
        if isinstance(country, dict):
            for key in ("same_country", "other_countries"):
                if key in country and (not is_int(country[key]) or country[key] < 0):
                    errors.append(
                        f"{join_path(country_path, key)}: debe ser un entero >= 0"
                    )
    return errors


def _validate_diagnostics(value: Any, path: str):
    required = (
        "queries_total",
        "bank_queries",
        "holdout_queries",
        "failed_queries",
        "failure_counts",
        "queries",
    )
    errors = check_object(value, path, required, ("evaluation_version",))
    if not isinstance(value, dict):
        return errors
    if "evaluation_version" in value:
        errors.extend(
            check_string(value["evaluation_version"], join_path(path, "evaluation_version"))
        )
    for key in ("queries_total", "bank_queries", "holdout_queries", "failed_queries"):
        if key in value and (not is_int(value[key]) or value[key] < 0):
            errors.append(f"{join_path(path, key)}: debe ser un entero >= 0")
    if "failure_counts" in value:
        counts = value["failure_counts"]
        counts_path = join_path(path, "failure_counts")
        if not isinstance(counts, dict):
            errors.append(f"{counts_path}: debe ser un objeto JSON")
        else:
            for reason, count in counts.items():
                if not isinstance(reason, str) or not reason.strip():
                    errors.append(
                        f"{counts_path}: las claves deben ser motivos no vacíos"
                    )
                elif not is_int(count) or count < 0:
                    errors.append(
                        f"{join_path(counts_path, reason)}: debe ser un entero >= 0"
                    )
    if "queries" in value:
        queries = value["queries"]
        queries_path = join_path(path, "queries")
        if not isinstance(queries, list):
            errors.append(f"{queries_path}: debe ser una lista")
        else:
            for index, item in enumerate(queries):
                errors.extend(
                    _validate_diagnostic_query(item, f"{queries_path}[{index}]")
                )
    return errors


def validate_eval_report(record: Any, path: str = ""):
    """Validate the offline evaluation report (synthetic bank aggregates only)."""
    errors = check_object(record, path, EVAL_REPORT_REQUIRED, EVAL_REPORT_OPTIONAL)
    if not isinstance(record, dict):
        return errors
    if "evaluation_version" in record:
        errors.extend(
            check_string(record["evaluation_version"], join_path(path, "evaluation_version"))
        )
    if "holdout_metrics" in record:
        errors.extend(
            _validate_holdout_metrics(
                record["holdout_metrics"], join_path(path, "holdout_metrics")
            )
        )
    if "segment_metrics" in record:
        errors.extend(
            _validate_segment_metrics(
                record["segment_metrics"], join_path(path, "segment_metrics")
            )
        )
    if "diagnostics" in record:
        errors.extend(
            _validate_diagnostics(record["diagnostics"], join_path(path, "diagnostics"))
        )
    if "schema_version" in record:
        if not is_int(record["schema_version"]) or record["schema_version"] != SCHEMA_VERSION:
            errors.append(f"{join_path(path, 'schema_version')}: debe ser el entero {SCHEMA_VERSION}")
    if "model_version" in record:
        errors.extend(check_string(record["model_version"], join_path(path, "model_version")))
    if "data_date" in record:
        errors.extend(check_date(record["data_date"], join_path(path, "data_date")))
    for key in ("bank_version", "thresholds_version"):
        if key in record:
            errors.extend(check_string(record[key], join_path(path, key)))
    if "metrics" in record:
        metrics = record["metrics"]
        metrics_path = join_path(path, "metrics")
        if not isinstance(metrics, dict):
            errors.append(f"{metrics_path}: debe ser un objeto JSON")
        else:
            for key in EVAL_REQUIRED_METRICS + ("determinism_ok",):
                if key not in metrics:
                    errors.append(f"{join_path(metrics_path, key)}: campo obligatorio ausente")
            if not any(key in metrics for key in EVAL_ABSTENTION_METRICS):
                errors.append(
                    f"{metrics_path}: debe declarar abstention_accuracy o abstention_rate"
                )
            for key, item in metrics.items():
                item_path = join_path(metrics_path, str(key))
                if key not in EVAL_ALLOWED_METRICS:
                    errors.append(f"{item_path}: métrica no permitida")
                elif key == "determinism_ok":
                    errors.extend(check_bool(item, item_path))
                else:
                    errors.extend(check_number(item, item_path))
    if "passed" in record:
        errors.extend(check_bool(record["passed"], join_path(path, "passed")))
    if "failures" in record:
        failures = record["failures"]
        failures_path = join_path(path, "failures")
        if not isinstance(failures, list):
            errors.append(f"{failures_path}: debe ser una lista")
        else:
            for index, item in enumerate(failures):
                errors.extend(check_single_line(item, f"{failures_path}[{index}]"))
    return errors


# --- ModelArtifactMeta (meta.json) -----------------------------------------
MODEL_ARTIFACT_META_REQUIRED = (
    "schema_version",
    "model_version",
    "data_date",
    "trained_at",
    "git_commit",
    "taxonomy_version",
    "ranking_version",
    "thresholds_version",
    "embedding_dim",
    "seed",
    "artifact_sha256",
    "content_sha256",
    "size_bytes",
    "gate_status",
    "metrics",
)
MODEL_ARTIFACT_META_OPTIONAL = ("previous_version",)


def _validate_meta_metrics(value: Any, path: str):
    if not isinstance(value, dict):
        return [f"{path}: debe ser un objeto numérico"]
    errors = []
    for key, item in value.items():
        key_path = join_path(path, str(key))
        if not is_number(item):
            errors.append(f"{key_path}: debe ser un número finito")
    return errors


def validate_model_artifact_meta(record: Any, path: str = ""):
    """Validate meta.json (artifact metadata, hashes and evaluation summary)."""
    errors = check_object(record, path, MODEL_ARTIFACT_META_REQUIRED, MODEL_ARTIFACT_META_OPTIONAL)
    if not isinstance(record, dict):
        return errors
    if "schema_version" in record:
        if not is_int(record["schema_version"]) or record["schema_version"] != SCHEMA_VERSION:
            errors.append(f"{join_path(path, 'schema_version')}: debe ser el entero {SCHEMA_VERSION}")
    if "model_version" in record:
        value = record["model_version"]
        if not isinstance(value, str) or not MODEL_VERSION_RE.match(value):
            errors.append(
                f"{join_path(path, 'model_version')}: formato esperado vYYYYMMDD-xxxxxxxx"
            )
    if "data_date" in record:
        errors.extend(check_date(record["data_date"], join_path(path, "data_date")))
    if "trained_at" in record:
        errors.extend(check_timestamp_utc(record["trained_at"], join_path(path, "trained_at")))
    if "git_commit" in record:
        errors.extend(check_git_commit(record["git_commit"], join_path(path, "git_commit")))
    for key in ("taxonomy_version", "ranking_version", "thresholds_version"):
        if key in record:
            errors.extend(check_string(record[key], join_path(path, key)))
    if "embedding_dim" in record and (
        not is_int(record["embedding_dim"]) or record["embedding_dim"] <= 0
    ):
        errors.append(f"{join_path(path, 'embedding_dim')}: debe ser un entero > 0")
    if "seed" in record and not is_int(record["seed"]):
        errors.append(f"{join_path(path, 'seed')}: debe ser un entero")
    for key in ("artifact_sha256", "content_sha256"):
        if key in record:
            errors.extend(check_sha256(record[key], join_path(path, key)))
    if "size_bytes" in record and (not is_int(record["size_bytes"]) or record["size_bytes"] <= 0):
        errors.append(f"{join_path(path, 'size_bytes')}: debe ser un entero > 0")
    if "gate_status" in record and record["gate_status"] not in GATE_STATUSES:
        errors.append(f"{join_path(path, 'gate_status')}: estado no permitido")
    if "metrics" in record:
        errors.extend(_validate_meta_metrics(record["metrics"], join_path(path, "metrics")))
    if "previous_version" in record and record["previous_version"] is not None:
        value = record["previous_version"]
        if not isinstance(value, str) or not MODEL_VERSION_RE.match(value):
            errors.append(
                f"{join_path(path, 'previous_version')}: formato esperado vYYYYMMDD-xxxxxxxx"
            )
    return errors


# --- Dataclass containers --------------------------------------------------
@dataclass(frozen=True)
class OfferProfile:
    job_id: str
    role_category: str
    skills: tuple[str, ...] = ()
    seniority: str | None = None
    country: str | None = None
    work_mode: str | None = None
    salary_min_eur: float | None = None
    salary_max_eur: float | None = None
    posted_date: str | None = None
    employment_type: str | None = None

    def to_dict(self):
        return {
            "job_id": self.job_id,
            "role_category": self.role_category,
            "skills": list(self.skills),
            "seniority": self.seniority,
            "country": self.country,
            "work_mode": self.work_mode,
            "salary_min_eur": self.salary_min_eur,
            "salary_max_eur": self.salary_max_eur,
            "posted_date": self.posted_date,
            "employment_type": self.employment_type,
        }


@dataclass(frozen=True)
class CvQuery:
    skills: tuple[dict, ...] = ()
    taxonomy_version: str = ""
    language: str | None = None
    years_experience: float | None = None
    preferences: dict | None = None

    def to_dict(self):
        return {
            "language": self.language,
            "skills": [dict(item) for item in self.skills],
            "years_experience": self.years_experience,
            "preferences": dict(self.preferences) if self.preferences is not None else None,
            "taxonomy_version": self.taxonomy_version,
        }


@dataclass(frozen=True)
class Recommendation:
    rank: int
    job_id: str
    score: float
    score_breakdown: dict
    matched_skills: tuple[dict, ...] = ()
    missing_skills: tuple[str, ...] = ()
    salary_range: dict | None = None
    apply_url: str | None = None
    model_version: str = ""
    data_date: str = ""

    def to_dict(self):
        return {
            "rank": self.rank,
            "job_id": self.job_id,
            "score": self.score,
            "score_breakdown": dict(self.score_breakdown),
            "matched_skills": [dict(item) for item in self.matched_skills],
            "missing_skills": list(self.missing_skills),
            "salary_range": dict(self.salary_range) if self.salary_range is not None else None,
            "apply_url": self.apply_url,
            "model_version": self.model_version,
            "data_date": self.data_date,
        }


@dataclass(frozen=True)
class EvalReport:
    schema_version: int
    model_version: str
    data_date: str
    bank_version: str
    thresholds_version: str
    metrics: dict
    passed: bool
    failures: tuple[str, ...] = ()

    def to_dict(self):
        return {
            "schema_version": self.schema_version,
            "model_version": self.model_version,
            "data_date": self.data_date,
            "bank_version": self.bank_version,
            "thresholds_version": self.thresholds_version,
            "metrics": dict(self.metrics),
            "passed": self.passed,
            "failures": list(self.failures),
        }


@dataclass(frozen=True)
class ModelArtifactMeta:
    schema_version: int
    model_version: str
    data_date: str
    trained_at: str
    git_commit: str
    taxonomy_version: str
    ranking_version: str
    thresholds_version: str
    embedding_dim: int
    seed: int
    artifact_sha256: str
    content_sha256: str
    size_bytes: int
    gate_status: str
    metrics: dict
    previous_version: str | None = None

    def to_dict(self):
        return {
            "schema_version": self.schema_version,
            "model_version": self.model_version,
            "data_date": self.data_date,
            "trained_at": self.trained_at,
            "git_commit": self.git_commit,
            "taxonomy_version": self.taxonomy_version,
            "ranking_version": self.ranking_version,
            "thresholds_version": self.thresholds_version,
            "embedding_dim": self.embedding_dim,
            "seed": self.seed,
            "artifact_sha256": self.artifact_sha256,
            "content_sha256": self.content_sha256,
            "size_bytes": self.size_bytes,
            "gate_status": self.gate_status,
            "metrics": dict(self.metrics),
            "previous_version": self.previous_version,
        }
