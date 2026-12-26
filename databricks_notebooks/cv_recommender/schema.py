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
    "source_scraper",
)


def validate_offer_profile(record: Any, path: str = ""):
    """Validate an internal offer profile (no description_clean or free text)."""
    errors = check_object(record, path, OFFER_PROFILE_REQUIRED, OFFER_PROFILE_OPTIONAL)
    if not isinstance(record, dict):
        return errors
    for key in ("job_id", "role_category"):
        if key in record:
            errors.extend(check_string(record[key], join_path(path, key)))
    for key in ("seniority", "country", "work_mode", "employment_type", "source_scraper"):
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


def validate_eval_report(record: Any, path: str = ""):
    """Validate the offline evaluation report (synthetic bank aggregates only)."""
    errors = check_object(record, path, EVAL_REPORT_REQUIRED)
    if not isinstance(record, dict):
        return errors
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
    source_scraper: str | None = None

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
            "source_scraper": self.source_scraper,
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
