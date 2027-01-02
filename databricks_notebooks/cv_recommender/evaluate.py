"""Offline evaluation for the CV recommender (spec 017, T-05; real path T-13).

Pure standard library and offline. The module defines the versioned threshold
configuration, pure retrieval metric primitives, the deterministic skill
holdout generator, the synthetic-bank loader/validator and the evaluation
report. Since T-13 (``evaluation_version="eval_v2"``) the bank and the holdout
are scored through the real ``retrieval.retrieve`` + ``ranking.rerank`` path
with the versioned configs selected by the artifact ``ranking_version``
(``retrieval_v2``/``rerank_v2``/``salary_v1`` by default since T-17;
``retrieval_v1``/``rerank_v1``/``salary_v1`` for ``ranking_v1``), the
holdout excludes the origin offer from the evaluation index (no self-leakage),
and the report adds per-split/segment metrics with deterministic bootstrap
intervals plus optional per-query diagnostics. Since T-15 the module also
hosts the pre-registered offline calibration harness (``calibrate``): its
bounded grid is decided only on the ``calibration``/``validation`` splits and
the reserved ``test`` split is filtered out before any extraction or scoring.
Core evaluation receives in-memory objects and an explicit taxonomy; only the
``load_*`` helpers touch disk, and nothing requires ``numpy``.
"""
from __future__ import annotations

import copy
import functools
import hashlib
import math
import random
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping, Sequence

from cv_recommender import contract, features, schema
from cv_recommender.extract import extract_cv
from cv_recommender.taxonomy import (
    SUPPORTED_TAXONOMY_VERSIONS,
    Taxonomy,
    get_default_taxonomy,
)

# Since T-17 the bundled default thresholds are v2 (calibrated on bank v2 with
# v2 configs and taxonomy v2 in calibration/validation); v1 stays loadable.
THRESHOLDS_VERSION = "thresholds_v2"
THRESHOLDS_VERSIONS = ("thresholds_v1", "thresholds_v2")
THRESHOLDS_CONFIG_FILENAMES = {
    "thresholds_v1": "thresholds_v1.json",
    "thresholds_v2": "thresholds_v2.json",
}
THRESHOLDS_CONFIG_FILENAME = THRESHOLDS_CONFIG_FILENAMES[THRESHOLDS_VERSION]
CONFIG_DIR = Path(__file__).resolve().parent / "config"

BANK_MANIFEST_FILENAME = "manifest.json"
BANK_VERSION = "synthetic_cvs_v1"
BANK_KINDS = ("signal", "ood", "no_signal")
BANK_LANGUAGES = ("es", "en", "bilingual")
BANK_CASE_REQUIRED = (
    "case_id",
    "file",
    "language",
    "kind",
    "expected_role",
    "expected_skills",
    "expected_country",
    "expect_abstention",
)
# Optional manifest fields added by T-13 (v1 manifests keep working unchanged).
BANK_CASE_OPTIONAL = (
    "split",
    "style",
    "expected_seniority",
    "years_experience",
    "preferences",
)
# Optional manifest-level fields (v2 bank: JSONL CVs, eval_splits, relevance).
BANK_MANIFEST_REQUIRED = ("bank_version", "holdout_seed", "cases")
BANK_MANIFEST_OPTIONAL = (
    "eval_splits",
    "relevance_rule",
    "taxonomy_version",
    "cvs_file",
    "generator_version",
    "split_counts",
)
BANK_CASE_ALIASES = ("id", "expected_abstention")
BANK_RELEVANCE_RULES = ("skills_role_bounded_v1",)
BANK_PREFERENCE_KEYS = ("country", "work_mode", "seniority", "min_salary_eur")
EVALUATION_VERSION = "eval_v2"
EVAL_SPLITS = ("calibration", "validation", "test")
# The job/gate never evaluates the reserved ``test`` split implicitly; v1
# manifests without ``eval_splits`` default to calibration + validation.
DEFAULT_EVAL_SPLITS = ("calibration", "validation")
RELEVANCE_MAX = 20
SPLIT_SEED = 20261231
SEGMENT_FIELDS = ("language", "role", "seniority", "style", "country", "kind")
SEGMENT_METRIC_KEYS = ("recall_at_10", "precision_at_5", "mrr", "ndcg_at_10")
SEGMENT_SPEC = "unspecified"
BOOTSTRAP_REPLICAS = 1000
BOOTSTRAP_SEED = 20261231
CONFIDENCE_LEVEL = 0.95
# Real scoring path bounded depth (candidate pool from retrieval and rerank
# recommendations kept for ranking metrics). MRR is exact up to this depth.
EVAL_RETRIEVAL_TOP_N = 50
EVAL_RERANK_TOP_K = 50
HOLDOUT_MAX_QUERIES = 40
KNOWN_ROLES = (
    "Analytics Engineer",
    "Data (Other)",
    "Data Analyst & BI",
    "Data Engineer",
    "Data Scientist",
    "Machine Learning & AI",
    "Other",
)
_BANK_FILE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*\.(?:txt|jsonl)$")

RECALL_K = 10
PRECISION_K = 5
NDCG_K = 10
REPORT_METRIC_DIGITS = 6
SCORE_DIGITS = 12
# Metrics actually emitted by the evaluator; the thresholds validator accepts
# only this closed set even though the EvalReport schema also allows
# abstention_rate as an alternative abstention metric.
THRESHOLD_METRIC_KEYS = schema.EVAL_REQUIRED_METRICS + (
    "abstention_accuracy",
    "determinism_ok",
)
_THRESHOLD_METRIC_KEY_SET = frozenset(THRESHOLD_METRIC_KEYS)

_THRESHOLD_ROOT_KEYS = ("thresholds_version", "metric_bounds", "baseline")
_BASELINE_KEYS = ("bank_version", "model_version", "metrics")
_BASELINE_OPTIONAL_KEYS = ("splits", "taxonomy_version", "configs")
_THRESHOLDS_V2_BASELINE_CONFIGS = {
    "features": "features_v2",
    "ranking": "ranking_v2",
    "retrieval": "retrieval_v2",
    "rerank": "rerank_v2",
}


class EvaluationError(ValueError):
    """Readable evaluation/configuration error (user-facing message in Spanish)."""


# --- Threshold configuration ----------------------------------------------
def _format_number(value: float) -> str:
    text = f"{float(value):.6f}".rstrip("0").rstrip(".")
    return text or "0"


def _validate_rule(metric: str, rule: Any, prefix: str) -> list[str]:
    if not isinstance(rule, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    if not rule:
        errors.append(f"{prefix}: regla vacía")
    if metric == "determinism_ok":
        for key in rule:
            if key != "equals":
                errors.append(f"{prefix}.{key}: campo no permitido")
        if "equals" not in rule:
            errors.append(f"{prefix}.equals: campo obligatorio ausente")
        else:
            value = rule["equals"]
            if not isinstance(value, bool):
                errors.append(f"{prefix}.equals: debe ser booleano")
            elif value is not True:
                errors.append(f"{prefix}.equals: regla incoherente, debe exigir true")
        return errors
    allowed = ("min", "max")
    for key in rule:
        if key not in allowed:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if not any(key in rule for key in allowed):
        errors.append(f"{prefix}: debe declarar min o max")
    numeric: dict[str, float] = {}
    for key in allowed:
        if key not in rule:
            continue
        value = rule[key]
        if not schema.is_number(value):
            errors.append(f"{prefix}.{key}: debe ser un número finito")
        elif value < 0 or value > 1:
            errors.append(f"{prefix}.{key}: debe estar entre 0 y 1")
        else:
            numeric[key] = float(value)
    if len(numeric) == 2 and numeric["min"] > numeric["max"]:
        errors.append(f"{prefix}: min no puede superar max")
    return errors


def _unemitted_metric_error(key: str, path: str) -> str:
    if key in schema.EVAL_ABSTENTION_METRICS:
        return f"{path}: métrica no emitida por la evaluación; debe usar abstention_accuracy"
    return f"{path}: métrica no emitida por la evaluación"


def _validate_metric_bounds(value: Any, prefix: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in THRESHOLD_METRIC_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in schema.EVAL_ALLOWED_METRICS:
            errors.append(f"{prefix}.{key}: métrica no permitida")
            continue
        if key not in _THRESHOLD_METRIC_KEY_SET:
            errors.append(_unemitted_metric_error(key, f"{prefix}.{key}"))
            continue
        errors.extend(_validate_rule(key, value[key], f"{prefix}.{key}"))
    return errors


def _validate_baseline_metrics(value: Any, prefix: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in THRESHOLD_METRIC_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key, item in value.items():
        item_path = f"{prefix}.{key}"
        if key not in schema.EVAL_ALLOWED_METRICS:
            errors.append(f"{item_path}: métrica no permitida")
        elif key not in _THRESHOLD_METRIC_KEY_SET:
            errors.append(_unemitted_metric_error(key, item_path))
        elif key == "determinism_ok":
            errors.extend(schema.check_bool(item, item_path))
        else:
            errors.extend(schema.check_number(item, item_path, minimum=0, maximum=1))
    return errors


def _validate_baseline(value: Any, prefix: str, version: Any = None) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    allowed = _BASELINE_KEYS + _BASELINE_OPTIONAL_KEYS
    for key in _BASELINE_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in allowed:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if "bank_version" in value:
        errors.extend(schema.check_string(value["bank_version"], f"{prefix}.bank_version"))
    if "model_version" in value:
        model_version = value["model_version"]
        if not isinstance(model_version, str) or not schema.MODEL_VERSION_RE.match(model_version):
            errors.append(f"{prefix}.model_version: formato esperado vYYYYMMDD-xxxxxxxx")
    if "splits" in value:
        errors.extend(
            _validate_splits_list(
                value["splits"], f"{prefix}.splits", allow_test=False
            )
        )
    if "taxonomy_version" in value:
        taxonomy_version = value["taxonomy_version"]
        if taxonomy_version not in SUPPORTED_TAXONOMY_VERSIONS:
            errors.append(
                f"{prefix}.taxonomy_version: debe ser uno de "
                f"{', '.join(SUPPORTED_TAXONOMY_VERSIONS)}"
            )
    if "configs" in value:
        configs = value["configs"]
        if not isinstance(configs, dict):
            errors.append(f"{prefix}.configs: debe ser un objeto JSON")
        else:
            for kind in ("features", "ranking", "retrieval", "rerank"):
                if kind not in configs:
                    errors.append(f"{prefix}.configs.{kind}: campo obligatorio ausente")
            for kind, name in configs.items():
                if kind not in ("features", "ranking", "retrieval", "rerank"):
                    errors.append(f"{prefix}.configs.{kind}: campo no permitido")
                elif not isinstance(name, str) or not name.strip():
                    errors.append(f"{prefix}.configs.{kind}: debe ser texto no vacío")
    if "metrics" in value:
        errors.extend(_validate_baseline_metrics(value["metrics"], f"{prefix}.metrics"))
    if not errors and version == "thresholds_v2":
        expected_bank = "synthetic_cvs_v2"
        if value.get("bank_version") != expected_bank:
            errors.append(
                f"{prefix}.bank_version: thresholds_v2 exige '{expected_bank}'"
            )
        if value.get("taxonomy_version") != "v2":
            errors.append(
                f"{prefix}.taxonomy_version: thresholds_v2 exige 'v2'"
            )
        if value.get("splits") != ["calibration", "validation"]:
            errors.append(
                f"{prefix}.splits: thresholds_v2 exige ['calibration', 'validation'] "
                "(el split test está reservado)"
            )
        if value.get("configs") != _THRESHOLDS_V2_BASELINE_CONFIGS:
            errors.append(
                f"{prefix}.configs: thresholds_v2 exige "
                f"{_THRESHOLDS_V2_BASELINE_CONFIGS}"
            )
    return errors


def validate_thresholds_config(
    payload: Any, source: str = THRESHOLDS_CONFIG_FILENAME
) -> list[str]:
    """Validate the versioned thresholds configuration and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in _THRESHOLD_ROOT_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in _THRESHOLD_ROOT_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "thresholds_version" in payload:
        version = payload["thresholds_version"]
        if not isinstance(version, str) or version not in THRESHOLDS_VERSIONS:
            errors.append(
                f"{source}.thresholds_version: versión no soportada "
                f"(usa {', '.join(THRESHOLDS_VERSIONS)})"
            )
    if "metric_bounds" in payload:
        errors.extend(_validate_metric_bounds(payload["metric_bounds"], f"{source}.metric_bounds"))
    if "baseline" in payload:
        errors.extend(
            _validate_baseline(
                payload["baseline"], f"{source}.baseline", payload.get("thresholds_version")
            )
        )
    if errors:
        return errors
    bounds = payload["metric_bounds"]
    baseline = payload["baseline"]["metrics"]
    if set(bounds) != set(baseline):
        errors.append(
            f"{source}.baseline.metrics: debe declarar exactamente las mismas métricas "
            "que metric_bounds"
        )
        return errors
    for failure in _threshold_failures(baseline, payload):
        errors.append(
            f"{source}.baseline.metrics: la línea base no cumple los umbrales ({failure})"
        )
    return errors


def load_thresholds_config(
    config_dir: Path | str | None = None,
    thresholds_version: str = THRESHOLDS_VERSION,
) -> dict:
    """Load and validate a versioned thresholds config using strict JSON.

    The default is ``thresholds_v2``; ``thresholds_v1`` stays selectable.
    """
    if thresholds_version not in THRESHOLDS_VERSIONS:
        raise EvaluationError(
            "thresholds_version no soportada: usa " + " o ".join(THRESHOLDS_VERSIONS)
        )
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / THRESHOLDS_CONFIG_FILENAMES[thresholds_version]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise EvaluationError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise EvaluationError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_thresholds_config(payload, path.name)
    if errors:
        raise EvaluationError("; ".join(errors))
    if payload.get("thresholds_version") != thresholds_version:
        raise EvaluationError(
            f"{path.name}.thresholds_version: el fichero declara "
            f"'{payload.get('thresholds_version')}' y se esperaba '{thresholds_version}'"
        )
    return payload


@functools.lru_cache(maxsize=len(THRESHOLDS_VERSIONS))
def _bundled_thresholds_config(thresholds_version: str = THRESHOLDS_VERSION) -> dict:
    return load_thresholds_config(CONFIG_DIR, thresholds_version)


def get_default_thresholds_config() -> dict:
    """Return an independent copy of the bundled default (v2) thresholds."""
    return copy.deepcopy(_bundled_thresholds_config(THRESHOLDS_VERSION))


def get_thresholds_config(thresholds_version: str = THRESHOLDS_VERSION) -> dict:
    """Return an independent copy of the bundled thresholds for a version."""
    if thresholds_version not in THRESHOLDS_VERSIONS:
        raise EvaluationError(
            "thresholds_version no soportada: usa " + " o ".join(THRESHOLDS_VERSIONS)
        )
    return copy.deepcopy(_bundled_thresholds_config(thresholds_version))


def _threshold_failures(metrics: Mapping[str, Any], thresholds: Mapping[str, Any]) -> list[str]:
    bounds = thresholds.get("metric_bounds") if isinstance(thresholds, Mapping) else None
    if not isinstance(bounds, Mapping):
        raise EvaluationError("umbrales inválidos: falta metric_bounds")
    failures: list[str] = []
    for metric in sorted(bounds):
        rule = bounds[metric]
        if not isinstance(rule, Mapping):
            raise EvaluationError(f"umbrales inválidos: regla de {metric}")
        if metric not in metrics:
            failures.append(f"{metric}: métrica ausente en la evaluación")
            continue
        value = metrics[metric]
        if metric == "determinism_ok":
            expected = rule.get("equals")
            if value != expected:
                failures.append(
                    f"determinism_ok={str(value)} no cumple equals {str(expected)}"
                )
            continue
        if not schema.is_number(value):
            failures.append(f"{metric}: valor no numérico o no finito")
            continue
        if "min" in rule and value < rule["min"]:
            failures.append(
                f"{metric}={_format_number(value)} < mínimo {_format_number(rule['min'])}"
            )
        if "max" in rule and value > rule["max"]:
            failures.append(
                f"{metric}={_format_number(value)} > máximo {_format_number(rule['max'])}"
            )
    return failures


def check_thresholds(metrics: Mapping[str, Any], thresholds_config: Mapping[str, Any]) -> list[str]:
    """Return readable threshold failures for ``metrics`` (empty list if passed)."""
    errors = validate_thresholds_config(thresholds_config)
    if errors:
        raise EvaluationError("umbrales inválidos: " + "; ".join(errors))
    return _threshold_failures(metrics, thresholds_config)


# --- Synthetic bank --------------------------------------------------------
@dataclass(frozen=True)
class BankCase:
    """One labelled synthetic CV case (text lives only in memory)."""

    case_id: str
    file: str
    language: str
    kind: str
    expected_role: str | None
    expected_skills: tuple[str, ...]
    expected_country: str | None
    expect_abstention: bool
    text: str
    split: str | None = None
    style: str | None = None
    expected_seniority: str | None = None
    years_experience: float | None = None
    preferences: dict | None = None


@dataclass(frozen=True)
class SyntheticBank:
    """Versioned synthetic CV bank loaded from its manifest."""

    bank_version: str
    holdout_seed: int
    cases: tuple[BankCase, ...]
    eval_splits: tuple[str, ...] = DEFAULT_EVAL_SPLITS
    relevance_rule: str | None = None
    # Taxonomy that labels ``expected_skills`` (legacy manifests without the
    # field were labelled with v1; the frozen v2 bank declares "v1").
    taxonomy_version: str | None = None


def _validate_case_preferences(value: Any, prefix: str) -> list[str]:
    errors = schema.check_object(value, prefix, (), BANK_PREFERENCE_KEYS)
    if not isinstance(value, dict):
        return errors
    for key in ("country", "work_mode", "seniority"):
        if key in value:
            errors.extend(
                schema.check_single_line(value[key], f"{prefix}.{key}", nullable=True)
            )
    if "min_salary_eur" in value:
        errors.extend(
            schema.check_number(
                value["min_salary_eur"],
                f"{prefix}.min_salary_eur",
                nullable=True,
                minimum=0,
                maximum=schema.MAX_SALARY_EUR,
            )
        )
    return errors


def _validate_splits_list(
    value: Any, path: str, *, allow_test: bool = True
) -> list[str]:
    if not isinstance(value, list) or not value:
        return [f"{path}: debe ser una lista no vacía de splits"]
    errors: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(value):
        if not isinstance(item, str) or item not in EVAL_SPLITS:
            errors.append(
                f"{path}[{index}]: split desconocido (usa calibration, validation o test)"
            )
        elif not allow_test and item == "test":
            errors.append(
                f"{path}[{index}]: el split 'test' está reservado y no puede "
                "incluirse en eval_splits (solo se evalúa con --split test explícito)"
            )
        elif item in seen:
            errors.append(f"{path}[{index}]: split duplicado ({item})")
        else:
            seen.add(item)
    return errors


def _case_identity(item: Mapping[str, Any]) -> tuple[str | None, bool]:
    has_case_id = "case_id" in item
    has_id = "id" in item
    if has_case_id and has_id:
        return None, False
    if has_case_id:
        return item.get("case_id"), True
    if has_id:
        return item.get("id"), True
    return None, False


def _case_abstention(item: Mapping[str, Any]) -> tuple[Any, Any]:
    primary = item.get("expect_abstention")
    alias = item.get("expected_abstention")
    return primary, alias


def _validate_case(
    item: Any, prefix: str, *, jsonl_mode: bool = False
) -> list[str]:
    if not isinstance(item, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    allowed = set(BANK_CASE_REQUIRED) | set(BANK_CASE_OPTIONAL) | set(BANK_CASE_ALIASES)
    required = [
        "language",
        "expected_role",
        "expected_skills",
        "expected_country",
    ]
    if not jsonl_mode and "kind" not in item:
        errors.append(f"{prefix}.kind: campo obligatorio ausente")
    if not jsonl_mode and "file" not in item:
        errors.append(f"{prefix}.file: campo obligatorio ausente")
    if "expect_abstention" not in item and "expected_abstention" not in item:
        errors.append(f"{prefix}.expect_abstention: campo obligatorio ausente")
    for key in required:
        if key not in item:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in item:
        if key not in allowed:
            errors.append(f"{prefix}.{key}: campo no permitido")
    case_id, identity_ok = _case_identity(item)
    if not identity_ok:
        if "case_id" in item and "id" in item:
            errors.append(
                f"{prefix}: declara case_id o id, no ambos"
            )
        else:
            errors.append(f"{prefix}.case_id: campo obligatorio ausente (o id)")
    else:
        errors.extend(schema.check_single_line(case_id, f"{prefix}.case_id"))
    if "split" in item and item["split"] not in EVAL_SPLITS:
        errors.append(f"{prefix}.split: debe ser calibration, validation o test")
    if "style" in item:
        errors.extend(
            schema.check_single_line(
                item["style"], f"{prefix}.style", max_length=40
            )
        )
    if "expected_seniority" in item:
        errors.extend(
            schema.check_single_line(
                item["expected_seniority"], f"{prefix}.expected_seniority", nullable=True
            )
        )
    if "years_experience" in item:
        errors.extend(
            schema.check_number(
                item["years_experience"],
                f"{prefix}.years_experience",
                nullable=True,
                minimum=0,
                maximum=80,
            )
        )
    if "preferences" in item and item["preferences"] is not None:
        errors.extend(
            _validate_case_preferences(item["preferences"], f"{prefix}.preferences")
        )
    if "file" in item:
        file_name = item["file"]
        if not isinstance(file_name, str) or not _BANK_FILE_RE.match(file_name):
            errors.append(
                f"{prefix}.file: debe ser un nombre relativo seguro "
                "'<nombre>.txt' o '<nombre>.jsonl'"
            )
    if "language" in item and item["language"] not in BANK_LANGUAGES:
        errors.append(f"{prefix}.language: debe ser 'es', 'en' o 'bilingual'")
    kind = item.get("kind")
    if "kind" in item and kind not in BANK_KINDS:
        errors.append(f"{prefix}.kind: debe ser signal, ood o no_signal")
    primary_abstention, alias_abstention = _case_abstention(item)
    if "expect_abstention" in item and "expected_abstention" in item:
        errors.append(
            f"{prefix}: declara expect_abstention o expected_abstention, no ambos"
        )
    abstention = (
        primary_abstention
        if "expect_abstention" in item
        else alias_abstention
    )
    if ("expect_abstention" in item or "expected_abstention" in item):
        if not isinstance(abstention, bool):
            errors.append(f"{prefix}.expect_abstention: debe ser booleano")
        elif "kind" not in item:
            kind = "signal" if abstention is False else "ood"
        if isinstance(abstention, bool):
            if kind == "signal" and abstention is not False:
                errors.append(
                    f"{prefix}.expect_abstention: regla incoherente, signal no debe abstenerse"
                )
            elif kind in ("ood", "no_signal") and abstention is not True:
                errors.append(
                    f"{prefix}.expect_abstention: regla incoherente, {kind} debe abstenerse"
                )
    if "expected_role" in item:
        role = item["expected_role"]
        if kind == "signal":
            if not isinstance(role, str) or role not in KNOWN_ROLES:
                errors.append(
                    f"{prefix}.expected_role: debe ser uno de los 7 roles de las ofertas fixture"
                )
        elif role is not None:
            errors.append(f"{prefix}.expected_role: debe ser null para {kind}")
    if "expected_country" in item:
        country = item["expected_country"]
        if kind == "signal":
            errors.extend(schema.check_single_line(country, f"{prefix}.expected_country"))
        elif country is not None:
            errors.append(f"{prefix}.expected_country: debe ser null para {kind}")
    if "expected_skills" in item:
        skills = item["expected_skills"]
        skills_path = f"{prefix}.expected_skills"
        if not isinstance(skills, list):
            errors.append(f"{skills_path}: debe ser una lista")
        else:
            for index, skill in enumerate(skills):
                errors.extend(schema.check_single_line(skill, f"{skills_path}[{index}]"))
            if len(set(skills)) != len(skills):
                errors.append(f"{skills_path}: no puede contener skills duplicadas")
            if kind == "signal" and not skills:
                errors.append(f"{skills_path}: signal debe declarar skills esperadas")
            if kind in ("ood", "no_signal") and skills:
                errors.append(f"{skills_path}: {kind} debe declarar skills esperadas vacías")
    return errors


def validate_bank_manifest(payload: Any, source: str = BANK_MANIFEST_FILENAME) -> list[str]:
    """Validate the synthetic bank manifest and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in BANK_MANIFEST_REQUIRED:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in BANK_MANIFEST_REQUIRED and key not in BANK_MANIFEST_OPTIONAL:
            errors.append(f"{source}.{key}: campo no permitido")
    if "bank_version" in payload:
        errors.extend(schema.check_single_line(payload["bank_version"], f"{source}.bank_version"))
    if "holdout_seed" in payload:
        seed = payload["holdout_seed"]
        if not schema.is_int(seed) or seed < 0:
            errors.append(f"{source}.holdout_seed: debe ser un entero >= 0")
    if "eval_splits" in payload:
        errors.extend(
            _validate_splits_list(
                payload["eval_splits"], f"{source}.eval_splits", allow_test=False
            )
        )
    if "relevance_rule" in payload:
        rule = payload["relevance_rule"]
        if not isinstance(rule, str) or rule not in BANK_RELEVANCE_RULES:
            errors.append(
                f"{source}.relevance_rule: regla de relevancia no soportada"
            )
    for key in ("taxonomy_version", "generator_version"):
        if key in payload:
            errors.extend(
                schema.check_single_line(
                    payload[key], f"{source}.{key}", max_length=80
                )
            )
    if "cvs_file" in payload:
        cvs_file = payload["cvs_file"]
        if (
            not isinstance(cvs_file, str)
            or not _BANK_FILE_RE.match(cvs_file)
            or not cvs_file.endswith(".jsonl")
        ):
            errors.append(
                f"{source}.cvs_file: debe ser un nombre relativo seguro '<nombre>.jsonl'"
            )
    if "split_counts" in payload:
        counts = payload["split_counts"]
        if not isinstance(counts, dict):
            errors.append(f"{source}.split_counts: debe ser un objeto JSON")
        else:
            for key, value in counts.items():
                if key not in EVAL_SPLITS:
                    errors.append(
                        f"{source}.split_counts.{key}: split desconocido"
                    )
                elif not schema.is_int(value) or value < 0:
                    errors.append(
                        f"{source}.split_counts.{key}: debe ser un entero >= 0"
                    )
    jsonl_mode = "cvs_file" in payload
    cases = payload.get("cases")
    if "cases" in payload:
        if not isinstance(cases, list) or not cases:
            errors.append(f"{source}.cases: debe ser una lista no vacía")
        else:
            seen_ids: set[str] = set()
            seen_files: set[str] = set()
            for index, item in enumerate(cases):
                prefix = f"{source}.cases[{index}]"
                errors.extend(_validate_case(item, prefix, jsonl_mode=jsonl_mode))
                if not isinstance(item, dict):
                    continue
                case_id, identity_ok = _case_identity(item)
                if identity_ok and isinstance(case_id, str):
                    if case_id in seen_ids:
                        errors.append(f"{prefix}.case_id: identificador duplicado")
                    seen_ids.add(case_id)
                file_name = item.get("file")
                if isinstance(file_name, str):
                    if file_name in seen_files:
                        errors.append(f"{prefix}.file: fichero duplicado")
                    seen_files.add(file_name)
    return errors


def _parse_jsonl_cvs(path: Path, filename: str) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise EvaluationError(
            f"banco inválido: no se pudo leer {filename}: {reason}"
        ) from None
    contents: dict[str, str] = {}
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise EvaluationError(
                f"banco inválido: {filename}: línea {line_number} vacía"
            )
        try:
            entry = contract.loads_strict(line)
        except ValueError as exc:
            raise EvaluationError(
                f"banco inválido: {filename}: línea {line_number}: JSON no válido ({exc})"
            ) from None
        if not isinstance(entry, dict) or set(entry) != {"id", "content"}:
            raise EvaluationError(
                f"banco inválido: {filename}: línea {line_number}: debe declarar id y content"
            )
        cv_id = entry.get("id")
        content = entry.get("content")
        if not isinstance(cv_id, str) or not cv_id.strip():
            raise EvaluationError(
                f"banco inválido: {filename}: línea {line_number}: id inválido"
            )
        if not isinstance(content, str):
            raise EvaluationError(
                f"banco inválido: {filename}: línea {line_number}: content inválido"
            )
        if cv_id in contents:
            raise EvaluationError(
                f"banco inválido: {filename}: id duplicado ({cv_id})"
            )
        contents[cv_id] = content
    return contents


def load_bank(bank_dir: Path | str) -> SyntheticBank:
    """Load ``manifest.json`` and only the CV files listed in it."""
    base = Path(bank_dir)
    manifest_path = base / BANK_MANIFEST_FILENAME
    try:
        text = manifest_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise EvaluationError(
            f"banco inválido: no se pudo leer {BANK_MANIFEST_FILENAME}: {reason}"
        ) from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise EvaluationError(
            f"banco inválido: {BANK_MANIFEST_FILENAME}: JSON no válido ({exc})"
        ) from None
    errors = validate_bank_manifest(payload, BANK_MANIFEST_FILENAME)
    if errors:
        raise EvaluationError("banco inválido: " + "; ".join(errors))
    jsonl_mode = "cvs_file" in payload
    jsonl_contents: dict[str, str] = {}
    if jsonl_mode:
        cvs_file = payload["cvs_file"]
        jsonl_contents = _parse_jsonl_cvs(base / cvs_file, cvs_file)
    cases: list[BankCase] = []
    for item in payload["cases"]:
        case_id, _identity_ok = _case_identity(item)
        if jsonl_mode:
            file_name = item.get("file") or payload["cvs_file"]
            cv_text = jsonl_contents.get(case_id)
            if cv_text is None:
                raise EvaluationError(
                    f"banco inválido: no hay CV para '{case_id}' en {payload['cvs_file']}"
                )
        else:
            file_name = item["file"]
            file_path = base / file_name
            try:
                cv_text = file_path.read_text(encoding="utf-8")
            except OSError as exc:
                reason = exc.strerror or "error de lectura"
                raise EvaluationError(
                    f"banco inválido: no se pudo leer el CV {file_name}: {reason}"
                ) from None
        if not cv_text.strip():
            raise EvaluationError(f"banco inválido: el CV {file_name} está vacío")
        preferences = item.get("preferences")
        if "expect_abstention" in item:
            expect_abstention = item["expect_abstention"]
        else:
            expect_abstention = item["expected_abstention"]
        kind = item.get("kind")
        if kind is None:
            kind = "signal" if expect_abstention is False else "ood"
        cases.append(
            BankCase(
                case_id=case_id,
                file=file_name,
                language=item["language"],
                kind=kind,
                expected_role=item["expected_role"],
                expected_skills=tuple(item["expected_skills"]),
                expected_country=item["expected_country"],
                expect_abstention=expect_abstention,
                text=cv_text,
                split=item.get("split"),
                style=item.get("style"),
                expected_seniority=item.get("expected_seniority"),
                years_experience=item.get("years_experience"),
                preferences=dict(preferences) if preferences is not None else None,
            )
        )
    eval_splits = tuple(payload.get("eval_splits") or DEFAULT_EVAL_SPLITS)
    taxonomy_version = payload.get("taxonomy_version") or "v1"
    return SyntheticBank(
        bank_version=payload["bank_version"],
        holdout_seed=payload["holdout_seed"],
        cases=tuple(cases),
        eval_splits=eval_splits,
        relevance_rule=payload.get("relevance_rule"),
        taxonomy_version=taxonomy_version,
    )


# --- Pure retrieval metric primitives -------------------------------------
def _round(value: float, digits: int) -> float:
    rounded = round(float(value), digits)
    return 0.0 if rounded == 0 else rounded


def _validate_k(k: Any) -> int:
    if not schema.is_int(k) or k <= 0:
        raise EvaluationError("k debe ser un entero > 0")
    return k


def _validated_ids(values: Any, label: str, *, allow_unordered: bool = False) -> list[str]:
    allowed = (Sequence, set, frozenset) if allow_unordered else (Sequence,)
    if isinstance(values, (str, bytes)) or not isinstance(values, allowed):
        raise EvaluationError(f"{label}: debe ser una secuencia de identificadores")
    items: list[str] = []
    for index, item in enumerate(values):
        if not isinstance(item, str) or not item.strip():
            raise EvaluationError(f"{label}[{index}]: debe ser una cadena no vacía")
        items.append(item)
    return items


def _validated_ranked(ranked_ids: Any) -> list[str]:
    ranked = _validated_ids(ranked_ids, "ranked_ids")
    if len(set(ranked)) != len(ranked):
        raise EvaluationError("ranked_ids: no puede contener identificadores duplicados")
    return ranked


def _validated_relevant(relevant_ids: Any) -> set[str]:
    return set(_validated_ids(relevant_ids, "relevant_ids", allow_unordered=True))


def recall_at_k(ranked_ids: Sequence[str], relevant_ids: Sequence[str], k: int) -> float:
    """Recall@k: relevant items in the top ``k`` divided by all relevant items."""
    k = _validate_k(k)
    ranked = _validated_ranked(ranked_ids)
    relevant = _validated_relevant(relevant_ids)
    if not relevant:
        return 0.0
    hits = sum(1 for item in ranked[:k] if item in relevant)
    return hits / len(relevant)


def precision_at_k(ranked_ids: Sequence[str], relevant_ids: Sequence[str], k: int) -> float:
    """Precision@k: relevant items in the top ``k`` divided by ``k``."""
    k = _validate_k(k)
    ranked = _validated_ranked(ranked_ids)
    relevant = _validated_relevant(relevant_ids)
    hits = sum(1 for item in ranked[:k] if item in relevant)
    return hits / k


def reciprocal_rank(ranked_ids: Sequence[str], relevant_ids: Sequence[str]) -> float:
    """Reciprocal rank of the first relevant item in the full ranking."""
    ranked = _validated_ranked(ranked_ids)
    relevant = _validated_relevant(relevant_ids)
    for rank, item in enumerate(ranked, start=1):
        if item in relevant:
            return 1.0 / rank
    return 0.0


def mean_reciprocal_rank(rankings: Sequence[tuple[Sequence[str], Sequence[str]]]) -> float:
    """Mean reciprocal rank (MRR) over ``(ranked_ids, relevant_ids)`` queries."""
    if isinstance(rankings, (str, bytes)) or not isinstance(rankings, Sequence):
        raise EvaluationError("rankings: debe ser una secuencia de consultas")
    if not rankings:
        return 0.0
    total = 0.0
    for index, query in enumerate(rankings):
        if not isinstance(query, (tuple, list)) or len(query) != 2:
            raise EvaluationError(f"rankings[{index}]: debe ser (ranked_ids, relevant_ids)")
        total += reciprocal_rank(query[0], query[1])
    return total / len(rankings)


mrr = mean_reciprocal_rank


def ndcg_at_k(ranked_ids: Sequence[str], relevance: Mapping[str, Any], k: int) -> float:
    """Graded nDCG@k with exponential gain ``2**grade - 1``.

    ``relevance`` maps document ids to non-negative grades (absent or zero means
    non-relevant). The ideal ranking sorts known documents by descending grade
    with deterministic ``doc_id`` tie-breaks. An empty relevance set returns
    ``0.0``.
    """
    k = _validate_k(k)
    ranked = _validated_ranked(ranked_ids)
    if not isinstance(relevance, Mapping):
        raise EvaluationError("relevance: debe ser un mapa doc_id -> grado")
    grades: dict[str, float] = {}
    for doc_id, grade in relevance.items():
        if not isinstance(doc_id, str) or not doc_id.strip():
            raise EvaluationError("relevance: los identificadores deben ser cadenas no vacías")
        if not schema.is_number(grade) or grade < 0:
            raise EvaluationError("relevance: los grados deben ser números finitos >= 0")
        grades[doc_id] = float(grade)

    def gain(grade: float) -> float:
        return 2.0**grade - 1.0

    dcg = 0.0
    for rank, doc_id in enumerate(ranked[:k], start=1):
        grade = grades.get(doc_id, 0.0)
        if grade > 0:
            dcg += gain(grade) / math.log2(rank + 1)
    ideal = sorted(
        (doc_id for doc_id, grade in grades.items() if grade > 0),
        key=lambda doc_id: (-grades[doc_id], doc_id),
    )
    idcg = 0.0
    for rank, doc_id in enumerate(ideal[:k], start=1):
        idcg += gain(grades[doc_id]) / math.log2(rank + 1)
    if idcg <= 0:
        return 0.0
    return dcg / idcg


# --- Deterministic splits, bootstrap and leakage-free holdout --------------
def _stable_digest(*parts: str) -> int:
    """Deterministic 64-bit digest (never the process ``hash()``)."""
    payload = ":".join(parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def _stratum_key(case: BankCase) -> str:
    return "signal" if case.kind == "signal" else "negative"


def assign_bank_splits(
    cases: Sequence[BankCase], seed: int = SPLIT_SEED
) -> dict[str, str]:
    """Deterministic stratified calibration/validation/test assignment.

    An explicit ``split`` in the manifest always wins. Cases without it are
    grouped in two strata (``signal`` and ``negative`` = ood + no_signal),
    ordered by a stable digest of ``case_id`` and dealt round-robin over the
    three splits, with a deterministic per-stratum rotation so negative cases
    spread across splits even in small banks.
    """
    if not schema.is_int(seed) or seed < 0:
        raise EvaluationError("seed de splits debe ser un entero >= 0")
    assignment: dict[str, str] = {}
    strata: dict[str, list[BankCase]] = {}
    for case in cases:
        if case.split:
            if case.split not in EVAL_SPLITS:
                raise EvaluationError(
                    f"banco inválido: {case.case_id}: split desconocido ({case.split})"
                )
            assignment[case.case_id] = case.split
        else:
            strata.setdefault(_stratum_key(case), []).append(case)
    for key in sorted(strata):
        ordered = sorted(
            strata[key],
            key=lambda case: (
                _stable_digest("eval_split_order_v1", str(seed), case.case_id),
                case.case_id,
            ),
        )
        offset = _stable_digest("eval_split_offset_v1", str(seed), key) % len(EVAL_SPLITS)
        rotation = EVAL_SPLITS[offset:] + EVAL_SPLITS[:offset]
        for index, case in enumerate(ordered):
            assignment[case.case_id] = rotation[index % len(EVAL_SPLITS)]
    return assignment


def assign_holdout_split(job_id: str, seed: int = SPLIT_SEED) -> str:
    """Deterministic split for a holdout query (derived from origin job_id)."""
    return EVAL_SPLITS[
        _stable_digest("eval_holdout_split_v1", str(seed), job_id) % len(EVAL_SPLITS)
    ]


def _percentile_index(size: int, quantile: float) -> int:
    position = int(round(quantile * (size - 1)))
    return min(size - 1, max(0, position))


def bootstrap_ci(
    values: Sequence[float],
    *,
    replicas: int = BOOTSTRAP_REPLICAS,
    seed: int = BOOTSTRAP_SEED,
    label: str = "",
) -> dict:
    """Deterministic bootstrap CI (95%) of the mean of ``values``.

    The RNG is local (``random.Random`` seeded from ``seed`` + ``label``), so
    the interval is reproducible and never touches the global RNG.
    """
    count = len(values)
    if count == 0:
        return {"value": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    mean = sum(float(value) for value in values) / count
    if count == 1:
        rounded = _round(mean, REPORT_METRIC_DIGITS)
        return {"value": rounded, "ci_low": rounded, "ci_high": rounded}
    rng = random.Random(_stable_digest("eval_bootstrap_v1", str(seed), label))
    samples: list[float] = []
    for _replica in range(replicas):
        total = 0.0
        for _index in range(count):
            total += float(values[rng.randrange(count)])
        samples.append(total / count)
    samples.sort()
    alpha = (1.0 - CONFIDENCE_LEVEL) / 2.0
    low = samples[_percentile_index(replicas, alpha)]
    high = samples[_percentile_index(replicas, 1.0 - alpha)]
    return {
        "value": _round(mean, REPORT_METRIC_DIGITS),
        "ci_low": _round(low, REPORT_METRIC_DIGITS),
        "ci_high": _round(high, REPORT_METRIC_DIGITS),
    }


# --- Deterministic skill holdout generator --------------------------------
def generate_skill_holdout(
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy,
    seed: int,
    *,
    max_queries: int = HOLDOUT_MAX_QUERIES,
) -> list[dict]:
    """Generate deterministic hidden-skill queries from an offer corpus.

    Offers are processed sorted by ``job_id`` with a local
    ``random.Random(seed)`` (never the process ``hash()`` or global RNG). For
    each offer with at least two catalogued skills, ``max(1, n // 3)`` skills
    are hidden; hidden and query skills are returned in taxonomy order. When
    more than ``max_queries`` offers are eligible, a deterministic evenly
    spaced subset (in ``job_id`` order) bounds the number of queries so large
    corpora stay within the job timeout. The holdout expectation is checked
    against the corpus *excluding* the origin offer (leave-one-out, see
    ``_evaluate_once``): the origin is never part of the evaluation index.
    """
    if not schema.is_int(seed) or seed < 0:
        raise EvaluationError("seed debe ser un entero >= 0")
    if not schema.is_int(max_queries) or max_queries < 1:
        raise EvaluationError("max_queries debe ser un entero >= 1")
    if not isinstance(taxonomy, Taxonomy):
        raise EvaluationError("taxonomy debe ser una instancia de Taxonomy")
    profiles = features.build_offer_profiles(offers, taxonomy)
    order = {name: index for index, name in enumerate(taxonomy.skill_names)}
    seen_ids: set[str] = set()
    ordered: list[schema.OfferProfile] = []
    for profile in sorted(profiles, key=lambda item: item.job_id):
        if profile.job_id in seen_ids:
            raise EvaluationError(f"job_id duplicado en el holdout: {profile.job_id}")
        seen_ids.add(profile.job_id)
        ordered.append(profile)
    rng = random.Random(seed)
    queries: list[dict] = []
    for profile in ordered:
        unknown = [skill for skill in profile.skills if skill not in order]
        if unknown:
            raise EvaluationError(
                f"holdout: la oferta {profile.job_id} contiene skills fuera de la taxonomía"
            )
    eligible = [profile for profile in ordered if len(set(profile.skills)) >= 2]
    if len(eligible) > max_queries:
        selected = {
            (index * len(eligible)) // max_queries for index in range(max_queries)
        }
        eligible = [
            profile for position, profile in enumerate(eligible) if position in selected
        ]
    for profile in eligible:
        skills = sorted(set(profile.skills), key=order.__getitem__)
        hide_count = max(1, len(skills) // 3)
        hidden_set = set(rng.sample(skills, hide_count))
        hidden = [skill for skill in skills if skill in hidden_set]
        visible = [skill for skill in skills if skill not in hidden_set]
        queries.append(
            {
                "job_id": profile.job_id,
                "query_skills": visible,
                "hidden_skills": hidden,
            }
        )
    return queries


# --- Artifact model context and real scoring path --------------------------
def _scoring_modules():
    """Lazy import of retrieval/ranking/salary (avoids an import cycle)."""
    from cv_recommender import ranking, retrieval, salary

    return retrieval, ranking, salary


@dataclass(frozen=True)
class _ScoringContext:
    artifact: Mapping[str, Any]
    taxonomy: Taxonomy
    profiles: tuple[schema.OfferProfile, ...]
    profile_by_job: Mapping[str, schema.OfferProfile]
    retrieval_config: dict
    rerank_config: dict
    salary_config: dict
    skill_names: frozenset[str]
    indexable_skills: frozenset[str]
    top_n: int
    top_k: int
    backend: str
    as_of: str | None
    salary_cache: Mapping[Any, Any] | None = None


def _resolved_skill_vocab(model: Mapping[str, Any]) -> tuple[list[str], dict[Any, int]]:
    vocab = model.get("skill_vocab")
    if not isinstance(vocab, list) or not vocab:
        raise EvaluationError("artefacto inválido: model.skill_vocab debe ser una lista no vacía")
    names: list[str] = []
    id_to_index: dict[Any, int] = {}
    for index, item in enumerate(vocab):
        if not isinstance(item, Mapping):
            raise EvaluationError(f"artefacto inválido: model.skill_vocab[{index}]")
        name = item.get("name")
        item_id = item.get("id")
        if not isinstance(name, str) or not name.strip():
            raise EvaluationError(
                f"artefacto inválido: model.skill_vocab[{index}].name"
            )
        valid_id = (schema.is_int(item_id) and item_id >= 0) or (
            isinstance(item_id, str) and bool(item_id.strip())
        )
        if not valid_id:
            raise EvaluationError(
                f"artefacto inválido: model.skill_vocab[{index}].id"
            )
        if item_id in id_to_index:
            raise EvaluationError("artefacto inválido: id de skill duplicado en skill_vocab")
        if name in names:
            raise EvaluationError("artefacto inválido: nombre de skill duplicado en skill_vocab")
        id_to_index[item_id] = index
        names.append(name)
    return names, id_to_index


def offer_profiles_from_artifact(artifact: Mapping[str, Any]) -> list[schema.OfferProfile]:
    """Reconstruct job_id-sorted offer profiles from ``model.offer_index``."""
    if not isinstance(artifact, Mapping):
        raise EvaluationError("artefacto inválido: debe ser un objeto JSON")
    model = artifact.get("model")
    if not isinstance(model, Mapping):
        raise EvaluationError("artefacto inválido: falta model")
    skill_names, id_to_index = _resolved_skill_vocab(model)
    offer_index = model.get("offer_index")
    if not isinstance(offer_index, list) or not offer_index:
        raise EvaluationError(
            "artefacto inválido: model.offer_index debe ser una lista no vacía"
        )
    profiles: list[schema.OfferProfile] = []
    seen_ids: set[str] = set()
    for index, item in enumerate(offer_index):
        prefix = f"model.offer_index[{index}]"
        if not isinstance(item, Mapping):
            raise EvaluationError(f"artefacto inválido: {prefix}: debe ser un objeto")
        job_id = item.get("job_id")
        if not isinstance(job_id, str) or not job_id.strip():
            raise EvaluationError(f"artefacto inválido: {prefix}.job_id")
        if job_id in seen_ids:
            raise EvaluationError("artefacto inválido: job_id duplicado en offer_index")
        seen_ids.add(job_id)
        role = item.get("role_category")
        if not isinstance(role, str) or not role.strip():
            raise EvaluationError(
                f"artefacto inválido: {prefix}.role_category es obligatorio para evaluar"
            )
        raw_skill_ids = item.get("skill_ids", [])
        if not isinstance(raw_skill_ids, list):
            raise EvaluationError(f"artefacto inválido: {prefix}.skill_ids debe ser una lista")
        indexes: list[int] = []
        for skill_id in raw_skill_ids:
            try:
                found = id_to_index.get(skill_id)
            except TypeError:
                found = None
            if found is None:
                raise EvaluationError(
                    f"artefacto inválido: {prefix}.skill_ids referencia un id desconocido"
                )
            indexes.append(found)
        skills = [skill_names[position] for position in sorted(set(indexes))]
        record: dict[str, Any] = {
            "job_id": job_id,
            "role_category": role,
            "skills": skills,
        }
        for key in (
            "seniority",
            "country",
            "work_mode",
            "salary_min_eur",
            "salary_max_eur",
            "posted_date",
            "employment_type",
        ):
            if key in item:
                record[key] = item[key]
        errors = schema.validate_offer_profile(record)
        if errors:
            raise EvaluationError(
                f"artefacto inválido: {prefix}: " + "; ".join(errors)
            )
        profiles.append(
            schema.OfferProfile(
                job_id=job_id,
                role_category=role,
                skills=tuple(skills),
                seniority=record.get("seniority"),
                country=record.get("country"),
                work_mode=record.get("work_mode"),
                salary_min_eur=record.get("salary_min_eur"),
                salary_max_eur=record.get("salary_max_eur"),
                posted_date=record.get("posted_date"),
                employment_type=record.get("employment_type"),
            )
        )
    profiles.sort(key=lambda profile: profile.job_id)
    return profiles


def _build_scoring_context(
    artifact: Mapping[str, Any],
    taxonomy: Taxonomy,
    *,
    retrieval_config: Mapping[str, Any] | None = None,
    rerank_config: Mapping[str, Any] | None = None,
    salary_config: Mapping[str, Any] | None = None,
    backend: str = "pure",
    top_n: int = EVAL_RETRIEVAL_TOP_N,
    top_k: int = EVAL_RERANK_TOP_K,
    as_of: str | None = None,
) -> _ScoringContext:
    retrieval_module, ranking_module, salary_module = _scoring_modules()
    if not isinstance(artifact, Mapping):
        raise EvaluationError("artefacto inválido: debe ser un objeto JSON")
    if not isinstance(taxonomy, Taxonomy):
        raise EvaluationError("taxonomy debe ser una instancia de Taxonomy")
    if artifact.get("taxonomy_version") != taxonomy.taxonomy_version:
        raise EvaluationError(
            "artefacto incoherente: taxonomy_version no coincide con la taxonomía"
        )
    if not schema.is_int(top_n) or top_n < 1:
        raise EvaluationError("top_n de evaluación debe ser un entero >= 1")
    if not schema.is_int(top_k) or top_k < 1:
        raise EvaluationError("top_k de evaluación debe ser un entero >= 1")
    try:
        if retrieval_config is None:
            resolved_retrieval = retrieval_module.retrieval_config_for_ranking_version(
                artifact.get("ranking_version")
            )
        else:
            resolved_retrieval = retrieval_module.resolve_retrieval_config(
                retrieval_config
            )
        if rerank_config is None:
            resolved_rerank = ranking_module.rerank_config_for_ranking_version(
                artifact.get("ranking_version")
            )
        else:
            resolved_rerank = ranking_module.resolve_rerank_config(rerank_config)
        resolved_salary = salary_module.resolve_salary_config(salary_config)
        tables = retrieval_module.model_tables(artifact)
        profiles = tuple(retrieval_module.offers_from_artifact(artifact))
    except (
        retrieval_module.RetrievalError,
        ranking_module.RankingError,
        salary_module.SalaryError,
    ) as exc:
        raise EvaluationError(str(exc)) from None
    if not profiles:
        raise EvaluationError("artefacto inválido: offer_index vacío")
    try:
        salary_cache = salary_module.build_salary_cache(
            profiles, config=resolved_salary
        )
    except salary_module.SalaryError as exc:
        raise EvaluationError(str(exc)) from None
    skill_names = frozenset(tables["skill_names"])
    idf_keys = frozenset((tables["bm25"] or {}).get("idf", {}).keys())
    return _ScoringContext(
        artifact=artifact,
        taxonomy=taxonomy,
        profiles=profiles,
        profile_by_job={profile.job_id: profile for profile in profiles},
        retrieval_config=resolved_retrieval,
        rerank_config=resolved_rerank,
        salary_config=resolved_salary,
        skill_names=skill_names,
        indexable_skills=frozenset(skill_names & idf_keys),
        top_n=top_n,
        top_k=top_k,
        backend=backend,
        as_of=as_of,
        salary_cache=salary_cache,
    )


def _query_dict(
    skills: Sequence[str],
    taxonomy_version: str,
    *,
    language: str | None = None,
    years_experience: float | None = None,
    preferences: Mapping[str, Any] | None = None,
) -> dict:
    validate_skills = _validated_ids(skills, "query_skills")
    return {
        "language": language,
        "skills": [
            {
                "skill": skill,
                "evidence": {"start": 0, "end": 0, "snippet_redacted": ""},
            }
            for skill in validate_skills
        ],
        "years_experience": years_experience,
        "preferences": dict(preferences) if preferences is not None else None,
        "taxonomy_version": taxonomy_version,
    }


def rank_query(
    artifact: Mapping[str, Any],
    query: Any,
    taxonomy: Taxonomy,
    *,
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile] | None = None,
    top_n: int = EVAL_RETRIEVAL_TOP_N,
    top_k: int = EVAL_RERANK_TOP_K,
    config: Mapping[str, Any] | None = None,
    rerank_config: Mapping[str, Any] | None = None,
    salary_config: Mapping[str, Any] | None = None,
    backend: str = "pure",
    as_of: str | None = None,
) -> dict:
    """Score a query through the real ``retrieval.retrieve`` + ``ranking.rerank`` path.

    ``offers`` overrides the artifact ``model.offer_index`` corpus (used by the
    leave-one-out holdout to exclude the origin offer). ``config`` /
    ``rerank_config`` / ``salary_config`` accept explicit versioned configs;
    when omitted the retrieval/rerank pair is selected from the artifact
    ``ranking_version`` (``ranking_v1`` -> v1, ``ranking_v2`` -> v2) for
    operational parity with the public page. Returns a JSON-serializable dict
    with the ranked job ids (rerank order),
    the abstention state and the candidate/retrieval metadata; no free text.
    """
    context = _build_scoring_context(
        artifact,
        taxonomy,
        retrieval_config=config,
        rerank_config=rerank_config,
        salary_config=salary_config,
        backend=backend,
        top_n=top_n,
        top_k=top_k,
        as_of=as_of,
    )
    return _rank_with_context(context, query, offers=offers)


def _rank_with_context(
    context: _ScoringContext,
    query: Any,
    *,
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile] | None = None,
) -> dict:
    retrieval_module, ranking_module, salary_module = _scoring_modules()
    corpus = context.profiles if offers is None else offers
    try:
        if offers is None:
            salary_cache = context.salary_cache
        else:
            salary_cache = salary_module.build_salary_cache(
                corpus, config=context.salary_config
            )
        retrieval_result = retrieval_module.retrieve(
            context.artifact,
            query,
            offers=corpus,
            config=context.retrieval_config,
            top_n=context.top_n,
            backend=context.backend,
        )
        ranking_result = ranking_module.rerank(
            context.artifact,
            query,
            retrieval_result,
            offers=corpus,
            config=context.rerank_config,
            salary_config=context.salary_config,
            top_k=context.top_k,
            as_of=context.as_of,
            backend=context.backend,
            salary_cache=salary_cache,
        )
    except (
        retrieval_module.RetrievalError,
        ranking_module.RankingError,
        salary_module.SalaryError,
    ) as exc:
        raise EvaluationError(str(exc)) from None
    return {
        "abstained": bool(ranking_result.abstained),
        "abstention_reason": ranking_result.abstention_reason,
        "retrieval_abstained": bool(retrieval_result.abstained),
        "retrieval_abstention_reason": retrieval_result.abstention_reason,
        "candidates": len(retrieval_result.candidates),
        "filters_applied": copy.deepcopy(retrieval_result.filters_applied),
        "ranked_job_ids": [item["job_id"] for item in ranking_result.recommendations],
        "ranking_depth": ranking_result.top_k,
        "retrieval_version": retrieval_result.retrieval_version,
        "rerank_version": ranking_result.rerank_version,
        "salary_version": ranking_result.salary_version,
    }


def build_report(
    *,
    artifact: Mapping[str, Any],
    bank_version: str,
    thresholds_version: str,
    metrics: Mapping[str, Any],
    thresholds: Mapping[str, Any] | None = None,
    evaluation_version: str | None = None,
    holdout_metrics: Mapping[str, Any] | None = None,
    segment_metrics: Mapping[str, Any] | None = None,
    diagnostics: Mapping[str, Any] | None = None,
) -> dict:
    """Build and schema-validate the evaluation report dict.

    The v1 keys are always present; ``evaluation_version``, ``holdout_metrics``,
    ``segment_metrics`` and ``diagnostics`` are optional additive keys emitted
    by the T-13 (``eval_v2``) real-path evaluation.
    """
    if thresholds is not None:
        errors = validate_thresholds_config(thresholds)
        if errors:
            raise EvaluationError("umbrales inválidos: " + "; ".join(errors))
        failures = _threshold_failures(metrics, thresholds)
    else:
        failures = []
    report = {
        "schema_version": schema.SCHEMA_VERSION,
        "model_version": artifact.get("model_version"),
        "data_date": artifact.get("data_date"),
        "bank_version": bank_version,
        "thresholds_version": thresholds_version,
        "metrics": dict(metrics),
        "passed": not failures,
        "failures": list(failures),
    }
    if evaluation_version is not None:
        report["evaluation_version"] = evaluation_version
    if holdout_metrics is not None:
        report["holdout_metrics"] = copy.deepcopy(dict(holdout_metrics))
    if segment_metrics is not None:
        report["segment_metrics"] = copy.deepcopy(dict(segment_metrics))
    if diagnostics is not None:
        report["diagnostics"] = copy.deepcopy(dict(diagnostics))
    errors = schema.validate_eval_report(report)
    if errors:
        raise EvaluationError("informe de evaluación inválido: " + "; ".join(errors))
    return report


# --- Selection, segments and diagnostics -----------------------------------
def _validate_selection(
    splits: Sequence[str] | None, segments: Mapping[str, Any] | None
) -> tuple[tuple[str, ...] | None, dict[str, str]]:
    resolved_splits: tuple[str, ...] | None = None
    if splits is not None:
        if isinstance(splits, (str, bytes)) or not isinstance(splits, Sequence):
            raise EvaluationError("splits debe ser una secuencia de splits del banco")
        selected: list[str] = []
        for index, item in enumerate(splits):
            if not isinstance(item, str) or item not in EVAL_SPLITS:
                raise EvaluationError(
                    f"splits[{index}]: split desconocido (usa calibration, validation o test)"
                )
            if item not in selected:
                selected.append(item)
        if not selected:
            raise EvaluationError("splits no puede estar vacío")
        resolved_splits = tuple(selected)
    resolved_segments: dict[str, str] = {}
    if segments is not None:
        if not isinstance(segments, Mapping):
            raise EvaluationError("segments debe ser un objeto JSON")
        for key, value in segments.items():
            if key not in SEGMENT_FIELDS:
                raise EvaluationError(
                    f"segmento no permitido: {key} (usa {', '.join(SEGMENT_FIELDS)})"
                )
            if not isinstance(value, str) or not value.strip():
                raise EvaluationError(f"segmento {key} inválido: debe ser texto no vacío")
            resolved_segments[key] = value.strip()
    return resolved_splits, resolved_segments


def _case_segment(case: BankCase) -> dict[str, str]:
    return {
        "language": case.language,
        "role": case.expected_role or SEGMENT_SPEC,
        "seniority": case.expected_seniority or SEGMENT_SPEC,
        "style": case.style or SEGMENT_SPEC,
        "country": case.expected_country or SEGMENT_SPEC,
        "kind": case.kind,
    }


def _query_skill_coverage(skills: Sequence[str], indexable: frozenset[str]) -> dict:
    total = len(skills)
    covered = sum(1 for skill in skills if skill in indexable)
    return {
        "covered": covered,
        "total": total,
        "rate": _round(covered / total, REPORT_METRIC_DIGITS) if total else 0.0,
    }


def _failure_reason(
    *,
    abstained: bool,
    abstention_reason: str | None,
    relevant_total: int,
    first_relevant_rank: int | None,
) -> str | None:
    if abstained:
        return "abstained:" + (abstention_reason or "unknown")
    if relevant_total <= 0:
        return "no_relevant_offers"
    if first_relevant_rank is None:
        return "relevant_not_ranked"
    if first_relevant_rank > 1:
        return f"first_relevant_rank:{first_relevant_rank}"
    return None


def _query_metrics(
    ranked_ids: Sequence[str],
    relevance: Mapping[str, int],
) -> dict[str, float]:
    relevant_ids = set(relevance)
    return {
        "recall_at_10": recall_at_k(ranked_ids, relevant_ids, RECALL_K),
        "precision_at_5": precision_at_k(ranked_ids, relevant_ids, PRECISION_K),
        "mrr": reciprocal_rank(ranked_ids, relevant_ids),
        "ndcg_at_10": ndcg_at_k(ranked_ids, relevance, NDCG_K),
    }


def _first_relevant_rank(ranked_ids: Sequence[str], relevant_ids: set[str]) -> int | None:
    for rank, job_id in enumerate(ranked_ids, start=1):
        if job_id in relevant_ids:
            return rank
    return None


def _build_segment_metrics(records: Sequence[dict]) -> dict:
    fields: dict[str, dict] = {}
    for field in ("language", "role", "seniority", "style"):
        buckets: dict[str, list[dict]] = {}
        for record in records:
            buckets.setdefault(record["segment"][field], []).append(record)
        field_metrics: dict[str, dict] = {}
        for value in sorted(buckets):
            items = buckets[value]
            entry = {"n": len(items), "metrics": {}}
            for metric in SEGMENT_METRIC_KEYS:
                values = [item["raw_metrics"][metric] for item in items]
                entry["metrics"][metric] = bootstrap_ci(
                    values, label=f"{field}:{value}:{metric}"
                )
            field_metrics[value] = entry
        fields[field] = field_metrics
    return fields


def _rounded_metrics(raw: Mapping[str, float]) -> dict:
    return {
        name: _round(value, REPORT_METRIC_DIGITS) for name, value in raw.items()
    }


def case_relevance(
    eligible: Sequence[schema.OfferProfile],
    case: BankCase,
    relevance_rule: str | None = None,
) -> tuple[dict[str, int], int, int, int]:
    """Return ``(grades, grade1, grade2, same_country)`` for one bank case.

    The default v1 rule is role match graded by country (grade 2 when the
    expected country matches, else 1). ``skills_role_bounded_v1`` additionally
    requires at least one shared expected skill (falling back to the role rule
    when ``expected_skills`` is empty), grades 2 when the expected country
    matches or at least two expected skills are shared, and bounds the relevant
    set deterministically to the top ``RELEVANCE_MAX`` offers by
    ``(-grade, job_id)``. No rule means no bounding (v1 manifests unchanged).
    """
    expected_skills = set(case.expected_skills)
    use_skills = relevance_rule == "skills_role_bounded_v1" and bool(expected_skills)
    grades: dict[str, int] = {}
    country_matches: set[str] = set()
    for profile in eligible:
        if profile.role_category != case.expected_role:
            continue
        country_match = (
            case.expected_country is not None
            and profile.country == case.expected_country
        )
        if use_skills:
            shared = len(expected_skills & set(profile.skills))
            if shared <= 0:
                continue
            grade = 2 if (country_match or shared >= 2) else 1
        else:
            grade = 2 if country_match else 1
        grades[profile.job_id] = grade
        if country_match:
            country_matches.add(profile.job_id)
    if relevance_rule == "skills_role_bounded_v1" and len(grades) > RELEVANCE_MAX:
        ordered = sorted(grades.items(), key=lambda item: (-item[1], item[0]))
        grades = {job_id: grade for job_id, grade in ordered[:RELEVANCE_MAX]}
    same_country = sum(1 for job_id in grades if job_id in country_matches)
    grade2 = sum(1 for grade in grades.values() if grade == 2)
    grade1 = len(grades) - grade2
    return grades, grade1, grade2, same_country


# --- Evaluation ------------------------------------------------------------
def _evaluate_once(
    bank: SyntheticBank,
    artifact: Mapping[str, Any],
    taxonomy: Taxonomy,
    context: _ScoringContext,
    *,
    splits: tuple[str, ...] | None,
    segments: Mapping[str, str],
) -> dict:
    retrieval_module, _ranking_module, _salary_module = _scoring_modules()
    split_by_case = assign_bank_splits(bank.cases)
    available_splits = {name: 0 for name in EVAL_SPLITS}
    for case in bank.cases:
        available_splits[split_by_case[case.case_id]] += 1

    case_records: list[dict] = []
    extracted_by_case: dict[str, tuple[str, ...]] = {}
    query_by_case: dict[str, dict] = {}
    selected_cases: list[tuple[BankCase, str, dict[str, str]]] = []
    declared_taxonomy = bank.taxonomy_version or "v1"
    active_taxonomy = taxonomy.taxonomy_version
    for case in bank.cases:
        extraction = extract_cv(case.text, taxonomy)
        extracted = tuple(extraction.skill_names)
        expected_set = set(case.expected_skills)
        # Same taxonomy: exact label match. Activated taxonomy newer than the
        # bank labels (v1 -> v2): a richer catalog legitimately extracts extra
        # skills, so every expected skill must be preserved (subset) while new
        # canonical skills are allowed; missing expected skills remain an error.
        if active_taxonomy == declared_taxonomy:
            coherent = set(extracted) == expected_set
        else:
            coherent = expected_set.issubset(set(extracted))
        if not coherent:
            raise EvaluationError(
                f"banco inválido: {case.case_id}: las skills extraídas no coinciden "
                f"con expected_skills (taxonomía activa {active_taxonomy}, "
                f"etiquetas del banco {declared_taxonomy})"
            )
        abstained = not extracted
        query_by_case[case.case_id] = extraction.to_cv_query()
        split = split_by_case[case.case_id]
        segment = _case_segment(case)
        record = {
            "case_id": case.case_id,
            "split": split,
            "kind": case.kind,
            "language": case.language,
            "style": case.style,
            "expected_role": case.expected_role,
            "expected_seniority": case.expected_seniority,
            "expected_country": case.expected_country,
            "expected_skills": list(case.expected_skills),
            "extracted_skills": list(extracted),
            "years_experience": case.years_experience,
            "preferences": copy.deepcopy(case.preferences),
            "expect_abstention": case.expect_abstention,
            "abstained": abstained,
            "unknown_count": extraction.unknown_count,
            "candidate_count": extraction.candidate_count,
            "unknown_rate": _round(extraction.unknown_rate, REPORT_METRIC_DIGITS),
        }
        extracted_by_case[case.case_id] = extracted
        case_records.append(record)
        if splits is not None and split not in splits:
            continue
        if segments and any(segment.get(key) != value for key, value in segments.items()):
            continue
        selected_cases.append((case, split, segment))
    selected_ids = {case.case_id for case, _split, _segment in selected_cases}
    selected_records = [
        record for record in case_records if record["case_id"] in selected_ids
    ]
    signal_cases = [
        (case, split, segment)
        for case, split, segment in selected_cases
        if case.kind == "signal"
    ]

    bank_query_records: list[dict] = []
    diagnostics: list[dict] = []
    coverage_total = 0
    coverage_covered = 0
    bank_skipped_no_relevant = 0
    for case, split, segment in signal_cases:
        query = dict(query_by_case[case.case_id])
        if case.language == "bilingual":
            # Bilingual CVs keep the "bilingual" segment label but rank with
            # no language preference (CvQuery.LANGUAGES stays es/en).
            query["language"] = None
        if case.years_experience is not None:
            query["years_experience"] = case.years_experience
        if case.preferences is not None:
            query["preferences"] = dict(case.preferences)
        try:
            eligible, _filters = retrieval_module.eligible_offers(
                context.profiles, preferences=query["preferences"]
            )
        except retrieval_module.RetrievalError as exc:
            raise EvaluationError(str(exc)) from None
        relevance, grade1, grade2, same_country = case_relevance(
            eligible, case, bank.relevance_rule
        )
        if not relevance:
            # Small indices (e.g. the 16-offer fixture) may have no eligible
            # relevant offer for a case: skip it and keep it out of denominators.
            bank_skipped_no_relevant += 1
            continue
        ranked = _rank_with_context(context, query)
        ranked_ids = ranked["ranked_job_ids"]
        raw_metrics = _query_metrics(ranked_ids, relevance)
        first_rank = _first_relevant_rank(ranked_ids, set(relevance))
        query_skills = list(extracted_by_case[case.case_id])
        coverage = _query_skill_coverage(query_skills, context.indexable_skills)
        coverage_total += len(query_skills)
        coverage_covered += coverage["covered"]
        failure = _failure_reason(
            abstained=ranked["abstained"],
            abstention_reason=ranked["abstention_reason"],
            relevant_total=len(relevance),
            first_relevant_rank=first_rank,
        )
        bank_query_records.append(
            {
                "query_id": f"case:{case.case_id}",
                "source": "bank",
                "split": split,
                "segment": {
                    "language": segment["language"],
                    "role": segment["role"],
                    "seniority": segment["seniority"],
                    "style": segment["style"],
                },
                "raw_metrics": raw_metrics,
            }
        )
        diagnostics.append(
            {
                "query_id": f"case:{case.case_id}",
                "source": "bank",
                "split": split,
                "segment": {
                    "language": segment["language"],
                    "role": segment["role"],
                    "seniority": segment["seniority"],
                    "style": segment["style"],
                },
                "skills": query_skills,
                "query_skill_coverage": coverage,
                "relevant_total": len(relevance),
                "relevant_by_role": {"grade1": grade1, "grade2": grade2},
                "relevant_by_country": {
                    "same_country": same_country,
                    "other_countries": len(relevance) - same_country,
                },
                "first_relevant_rank": first_rank,
                "abstained": ranked["abstained"],
                "abstention_reason": ranked["abstention_reason"],
                "metrics": _rounded_metrics(raw_metrics),
                "failure_reason": failure,
            }
        )
    if not bank_query_records:
        raise EvaluationError(
            "no hay consultas de señal del banco para la selección indicada"
        )

    holdout_queries = generate_skill_holdout(
        context.profiles, taxonomy, bank.holdout_seed
    )
    holdout_records: list[dict] = []
    holdout_raw: dict[str, list[float]] = {name: [] for name in SEGMENT_METRIC_KEYS}
    raw_recoveries: list[float] = []
    holdout_selected = 0
    holdout_skipped = 0
    holdout_abstained = 0
    holdout_diagnostics: list[dict] = []
    if not segments:
        for holdout in holdout_queries:
            origin = holdout["job_id"]
            split = assign_holdout_split(origin)
            if splits is not None and split not in splits:
                continue
            holdout_selected += 1
            skills = list(holdout["query_skills"])
            hidden = list(holdout["hidden_skills"])
            index = tuple(
                profile for profile in context.profiles if profile.job_id != origin
            )
            index_ids = {profile.job_id for profile in index}
            query = _query_dict(skills, taxonomy.taxonomy_version)
            ranked = _rank_with_context(context, query, offers=index)
            ranked_ids = ranked["ranked_job_ids"]
            hidden_set = set(hidden)
            relevance = {}
            grade1 = 0
            grade2 = 0
            for profile in index:
                overlap = len(hidden_set & set(profile.skills))
                if overlap <= 0:
                    continue
                if overlap == len(hidden_set):
                    relevance[profile.job_id] = 2
                    grade2 += 1
                else:
                    relevance[profile.job_id] = 1
                    grade1 += 1
            coverage = _query_skill_coverage(skills, context.indexable_skills)
            top_skills: set[str] = set()
            for job_id in ranked_ids[:PRECISION_K]:
                top_skills.update(context.profile_by_job[job_id].skills)
            recovered = (
                sum(1 for skill in hidden if skill in top_skills) / len(hidden)
                if hidden
                else 0.0
            )
            if not relevance:
                holdout_skipped += 1
                failure = "no_relevant_offers"
                first_rank = None
                raw_metrics = {name: 0.0 for name in SEGMENT_METRIC_KEYS}
            else:
                raw_metrics = _query_metrics(ranked_ids, relevance)
                first_rank = _first_relevant_rank(ranked_ids, set(relevance))
                failure = _failure_reason(
                    abstained=ranked["abstained"],
                    abstention_reason=ranked["abstention_reason"],
                    relevant_total=len(relevance),
                    first_relevant_rank=first_rank,
                )
                for name in SEGMENT_METRIC_KEYS:
                    holdout_raw[name].append(raw_metrics[name])
                raw_recoveries.append(recovered)
            if ranked["abstained"]:
                holdout_abstained += 1
            holdout_diagnostics.append(
                {
                    "query_id": f"holdout:{origin}",
                    "source": "holdout",
                    "split": split,
                    "segment": None,
                    "skills": skills,
                    "query_skill_coverage": coverage,
                    "relevant_total": len(relevance),
                    "relevant_by_role": {"grade1": grade1, "grade2": grade2},
                    "relevant_by_country": None,
                    "first_relevant_rank": first_rank,
                    "abstained": ranked["abstained"],
                    "abstention_reason": ranked["abstention_reason"],
                    "metrics": _rounded_metrics(raw_metrics),
                    "failure_reason": failure,
                }
            )
            holdout_records.append(
                {
                    "job_id": origin,
                    "split": split,
                    "query_skills": skills,
                    "hidden_skills": hidden,
                    "origin_excluded": origin not in index_ids,
                    "origin_in_ranking": origin in ranked_ids,
                    "abstained": ranked["abstained"],
                    "first_relevant_rank": first_rank,
                    "hidden_skill_recovery_at_5": _round(
                        recovered, REPORT_METRIC_DIGITS
                    ),
                }
            )

    aggregate = {
        name: _round(
            sum(record["raw_metrics"][name] for record in bank_query_records)
            / len(bank_query_records),
            REPORT_METRIC_DIGITS,
        )
        for name in SEGMENT_METRIC_KEYS
    }
    skill_coverage = (
        _round(coverage_covered / coverage_total, REPORT_METRIC_DIGITS)
        if coverage_total
        else 0.0
    )
    unknown_total = sum(record["unknown_count"] for record in selected_records)
    candidate_total = sum(record["candidate_count"] for record in selected_records)
    unknown_rate = (
        _round(unknown_total / candidate_total, REPORT_METRIC_DIGITS)
        if candidate_total
        else 0.0
    )
    total_cases = len(selected_records)
    correct_abstentions = sum(
        1
        for record in selected_records
        if record["abstained"] == record["expect_abstention"]
    )
    abstained_total = sum(1 for record in selected_records if record["abstained"])
    abstention_accuracy = (
        _round(correct_abstentions / total_cases, REPORT_METRIC_DIGITS)
        if total_cases
        else 0.0
    )
    metrics = {
        "recall_at_10": aggregate["recall_at_10"],
        "precision_at_5": aggregate["precision_at_5"],
        "mrr": aggregate["mrr"],
        "ndcg_at_10": aggregate["ndcg_at_10"],
        "skill_coverage": skill_coverage,
        "unknown_skill_rate": unknown_rate,
        "abstention_accuracy": abstention_accuracy,
    }
    segment_metrics = _build_segment_metrics(bank_query_records)
    holdout_evaluated = len(holdout_records) - holdout_skipped
    # Derived from the actual holdout records (never hard-coded): the origin
    # offer must be absent from each evaluation index and from each ranking.
    # Both flags are vacuously true when a segment filter excludes the holdout.
    origin_excluded = all(
        record["origin_excluded"] for record in holdout_records
    )
    leakage_free = origin_excluded and not any(
        record["origin_in_ranking"] for record in holdout_records
    )
    holdout_metrics = {
        "queries": holdout_evaluated,
        "queries_total": len(holdout_queries),
        "queries_skipped_no_relevant": holdout_skipped,
        "abstained_queries": holdout_abstained,
        "leakage_free": leakage_free,
        "origin_excluded": origin_excluded,
        "ranking_depth": context.top_k,
    }
    for name in SEGMENT_METRIC_KEYS:
        values = holdout_raw[name]
        holdout_metrics[name] = (
            _round(sum(values) / len(values), REPORT_METRIC_DIGITS) if values else 0.0
        )
    holdout_metrics["hidden_skill_recovery_at_5"] = (
        _round(sum(raw_recoveries) / len(raw_recoveries), REPORT_METRIC_DIGITS)
        if raw_recoveries
        else 0.0
    )
    all_diagnostics = diagnostics + holdout_diagnostics
    failure_counts: dict[str, int] = {}
    for record in all_diagnostics:
        reason = record["failure_reason"]
        if reason is not None:
            failure_counts[reason] = failure_counts.get(reason, 0) + 1
    queries_diagnostics = {
        "evaluation_version": EVALUATION_VERSION,
        "queries_total": len(all_diagnostics),
        "bank_queries": len(diagnostics),
        "holdout_queries": len(holdout_diagnostics),
        "failed_queries": sum(failure_counts.values()),
        "failure_counts": {key: failure_counts[key] for key in sorted(failure_counts)},
        "queries": all_diagnostics,
    }
    details = {
        "evaluation_version": EVALUATION_VERSION,
        "bank_version": bank.bank_version,
        "cases_total": total_cases,
        "cases_signal": len(signal_cases),
        "cases_ood": sum(1 for record in selected_records if record["kind"] == "ood"),
        "cases_no_signal": sum(
            1 for record in selected_records if record["kind"] == "no_signal"
        ),
        "splits": {
            "available": available_splits,
            "selected": list(splits) if splits is not None else list(DEFAULT_EVAL_SPLITS),
        },
        "segments": dict(segments),
        "holdout_seed": bank.holdout_seed,
        "signal_queries": len(diagnostics),
        "holdout_queries": len(holdout_diagnostics),
        "retrieval_queries": len(all_diagnostics),
        "skipped_no_relevant": {
            "bank": bank_skipped_no_relevant,
            "holdout": holdout_skipped,
        },
        "abstention": {
            "correct": correct_abstentions,
            "total": total_cases,
            "abstained": abstained_total,
            "abstention_rate": (
                _round(abstained_total / total_cases, REPORT_METRIC_DIGITS)
                if total_cases
                else 0.0
            ),
        },
        "unknown": {
            "unknown_count": unknown_total,
            "candidate_count": candidate_total,
        },
        "skill_coverage": {
            "covered": coverage_covered,
            "total": coverage_total,
            "indexable_skills": len(context.indexable_skills),
        },
        "cases": selected_records,
        "queries": all_diagnostics,
        "diagnostics": queries_diagnostics,
        "segment_metrics": segment_metrics,
        "holdout": {
            "seed": bank.holdout_seed,
            "leakage_free": leakage_free,
            "origin_excluded": origin_excluded,
            "queries_generated": len(holdout_queries),
            "queries_selected": holdout_selected,
            "queries_evaluated": holdout_evaluated,
            "queries_skipped_no_relevant": holdout_skipped,
            "abstained_queries": holdout_abstained,
            "hidden_skill_recovery_at_5": holdout_metrics[
                "hidden_skill_recovery_at_5"
            ],
            "metrics": {
                name: holdout_metrics[name] for name in SEGMENT_METRIC_KEYS
            },
            "queries": holdout_records,
        },
    }
    return {
        "metrics": metrics,
        "details": details,
        "holdout_metrics": holdout_metrics,
        "segment_metrics": segment_metrics,
        "diagnostics": queries_diagnostics,
    }


@dataclass(frozen=True)
class EvaluationOutcome:
    """Schema-validated report plus in-memory diagnostics (never the CV text)."""

    report: dict
    details: dict


def evaluate_bank(
    bank: SyntheticBank,
    artifact: Mapping[str, Any],
    taxonomy: Taxonomy,
    thresholds: Mapping[str, Any] | None = None,
    *,
    splits: Sequence[str] | None = None,
    segments: Mapping[str, Any] | None = None,
    diagnostics: bool = False,
    retrieval_config: Mapping[str, Any] | None = None,
    rerank_config: Mapping[str, Any] | None = None,
    salary_config: Mapping[str, Any] | None = None,
    backend: str = "pure",
    top_n: int = EVAL_RETRIEVAL_TOP_N,
    top_k: int = EVAL_RERANK_TOP_K,
) -> EvaluationOutcome:
    """Evaluate a synthetic bank through the real retrieval+ranking path.

    Bank signal queries and the leave-one-out skill holdout are scored with
    ``retrieval.retrieve`` + ``ranking.rerank`` and the versioned configs
    selected from the artifact ``ranking_version`` (``ranking_v1`` -> v1,
    ``ranking_v2`` -> v2; ``salary_v1``; ``backend="pure"`` by default to stay
    offline and numpy-free), or explicit configs when provided. ``splits`` selects a subset of
    ``calibration``/``validation``/``test``; when omitted it evaluates
    ``bank.eval_splits`` (default calibration + validation, never ``test``
    implicitly) and ``segments`` filters bank cases by
    language/role/seniority/style/country/kind. ``diagnostics=True`` adds the
    per-query diagnostics block to the report.

    The evaluation runs twice on the same inputs and sets ``determinism_ok``
    from the byte-identical canonical serialization of rankings and metrics.
    Without ``thresholds`` the report has ``passed=True`` and ``failures=[]``.
    """
    if not isinstance(bank, SyntheticBank):
        raise EvaluationError("bank debe ser una instancia de SyntheticBank")
    if not isinstance(artifact, Mapping):
        raise EvaluationError("artefacto inválido: debe ser un objeto JSON")
    if not isinstance(taxonomy, Taxonomy):
        raise EvaluationError("taxonomy debe ser una instancia de Taxonomy")
    for key in ("model_version", "data_date", "thresholds_version", "taxonomy_version"):
        value = artifact.get(key)
        if not isinstance(value, str) or not value.strip():
            raise EvaluationError(f"artefacto inválido: falta {key}")
    if thresholds is not None:
        errors = validate_thresholds_config(thresholds)
        if errors:
            raise EvaluationError("umbrales inválidos: " + "; ".join(errors))
        thresholds_version = thresholds["thresholds_version"]
        if artifact["thresholds_version"] != thresholds_version:
            raise EvaluationError(
                "artefacto incoherente: thresholds_version "
                f"'{artifact['thresholds_version']}' no coincide con la configuración "
                f"'{thresholds_version}'"
            )
    else:
        thresholds_version = artifact["thresholds_version"]
    if bank.relevance_rule is not None and bank.relevance_rule not in BANK_RELEVANCE_RULES:
        raise EvaluationError(
            "banco inválido: regla de relevancia no soportada"
        )
    resolved_splits, resolved_segments = _validate_selection(splits, segments)
    if resolved_splits is None:
        if isinstance(bank.eval_splits, (str, bytes)) or not isinstance(
            bank.eval_splits, (tuple, list)
        ):
            raise EvaluationError("eval_splits del banco debe ser una lista de splits")
        resolved_splits = tuple(bank.eval_splits)
        split_errors = _validate_splits_list(
            list(resolved_splits), "eval_splits", allow_test=False
        )
        if split_errors:
            raise EvaluationError("; ".join(split_errors))
    context = _build_scoring_context(
        artifact,
        taxonomy,
        retrieval_config=retrieval_config,
        rerank_config=rerank_config,
        salary_config=salary_config,
        backend=backend,
        top_n=top_n,
        top_k=top_k,
        as_of=artifact["data_date"],
    )
    first = _evaluate_once(
        bank,
        artifact,
        taxonomy,
        context,
        splits=resolved_splits,
        segments=resolved_segments,
    )
    second = _evaluate_once(
        bank,
        artifact,
        taxonomy,
        context,
        splits=resolved_splits,
        segments=resolved_segments,
    )
    deterministic = contract.canonical_json_bytes(first) == contract.canonical_json_bytes(
        second
    )
    metrics = dict(first["metrics"])
    metrics["determinism_ok"] = bool(deterministic)
    report = build_report(
        artifact=artifact,
        bank_version=bank.bank_version,
        thresholds_version=thresholds_version,
        metrics=metrics,
        thresholds=thresholds,
        evaluation_version=EVALUATION_VERSION,
        holdout_metrics=first["holdout_metrics"],
        segment_metrics=first["segment_metrics"],
        diagnostics=first["diagnostics"] if diagnostics else None,
    )
    details = first["details"]
    details["determinism"] = {"runs": 2, "identical": bool(deterministic)}
    return EvaluationOutcome(report=report, details=details)


def evaluate(
    bank: SyntheticBank,
    artifact: Mapping[str, Any],
    taxonomy: Taxonomy,
    thresholds: Mapping[str, Any] | None = None,
    **selection: Any,
) -> dict:
    """Return only the schema-validated evaluation report dict."""
    return evaluate_bank(bank, artifact, taxonomy, thresholds, **selection).report


# --- Calibration harness (T-15) -------------------------------------------
# Pre-registered, bounded grid over versioned configs evaluated only on the
# ``calibration`` and ``validation`` splits. The reserved ``test`` split is
# never extracted, scored or measured here: those cases are filtered out
# before any evaluation runs and the report declares ``test_split_measured``
# as ``false``.
CALIBRATION_VERSION = "calibration_v1"
CALIBRATION_GRID_VERSION = "calibration_grid_v2"
# Versioned pre-registered grids: ``calibration_grid_v2`` is the initial grid
# and ``calibration_grid_v2b`` is the bounded confirmatory round registered
# after documenting the round-1 descartes (same ranking criterion; it reuses
# validation and raises max_validation_candidates 3 -> 5, see the selection
# record note). The harness defaults to the grid that backs the persisted
# selection.
CALIBRATION_GRID_FILES = {
    "calibration_grid_v2": "calibration_grid_v2.json",
    "calibration_grid_v2b": "calibration_grid_v2b.json",
}
CALIBRATION_GRID_VERSIONS = tuple(CALIBRATION_GRID_FILES)
CALIBRATION_DEFAULT_GRID_VERSION = "calibration_grid_v2b"
CALIBRATION_GRID_FILENAME = CALIBRATION_GRID_FILES[CALIBRATION_GRID_VERSION]
CALIBRATION_DEFAULT_GRID_FILENAME = CALIBRATION_GRID_FILES[
    CALIBRATION_DEFAULT_GRID_VERSION
]
CALIBRATION_SELECTION_VERSION = "calibration_selection_v2"
CALIBRATION_SELECTION_FILENAME = "calibration_selection_v2.json"
CALIBRATION_ALLOWED_SPLITS = ("calibration", "validation")
CALIBRATION_CONFIG_KINDS = ("features", "ranking", "retrieval", "rerank")
CALIBRATION_VERSION_KEYS = {
    "features": "features_version",
    "ranking": "ranking_version",
    "retrieval": "retrieval_version",
    "rerank": "rerank_version",
}
CALIBRATION_METRIC_KEYS = (
    "recall_at_10",
    "precision_at_5",
    "mrr",
    "ndcg_at_10",
    "skill_coverage",
    "unknown_skill_rate",
    "abstention_accuracy",
)
CALIBRATION_HOLDOUT_METRIC_KEYS = (
    "recall_at_10",
    "precision_at_5",
    "mrr",
    "ndcg_at_10",
    "hidden_skill_recovery_at_5",
)
CALIBRATION_SEGMENT_FIELDS = ("language", "role", "seniority", "style")
CALIBRATION_TIE_BREAKERS = ("mrr", "ndcg_at_10", "baseline_preference", "candidate_id")
CALIBRATION_SCORE_MODES = ("mean_of_ranking_metrics",)
CALIBRATION_GRID_ROOT_KEYS = (
    "grid_version",
    "description",
    "allowed_splits",
    "selection",
    "budget",
    "baseline_candidate",
    "candidates",
)
CALIBRATION_BUDGET_KEYS = (
    "max_candidates",
    "max_feature_variants",
    "max_validation_candidates",
)
CALIBRATION_CRITERION_KEYS = (
    "calibration_split",
    "confirmation_split",
    "ranking_metrics",
    "score",
    "global_tolerance",
    "segment_tolerance",
    "segment_fields",
    "min_segment_n",
    "holdout_metrics",
    "holdout_tolerance",
    "abstention_tolerance",
    "min_calibration_gain",
    "min_validation_gain",
    "tie_breakers",
    "max_validation_candidates",
)
CALIBRATION_CANDIDATE_KEYS = (
    "id",
    "features",
    "ranking",
    "retrieval",
    "rerank",
    "overrides",
)
CALIBRATION_SELECTION_REQUIRED_KEYS = (
    "selection_version",
    "grid_version",
    "grid_sha256",
    "selected_candidate",
    "report_sha256",
    "configs",
)
CALIBRATION_SELECTION_KEYS = CALIBRATION_SELECTION_REQUIRED_KEYS + ("note",)
CALIBRATION_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
CALIBRATION_GIT_COMMIT = "0000000"
CALIBRATION_CORPUS_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "real_corpus"
)
CALIBRATION_BANK_DIR = (
    Path(__file__).resolve().parent / "fixtures" / "synthetic_cvs_v2"
)
CALIBRATION_STATUS_BASELINE = "baseline"
CALIBRATION_STATUS_SELECTED = "selected"
CALIBRATION_STATUS_REJECTED_CALIBRATION = "rejected_calibration"
CALIBRATION_STATUS_NOT_CONFIRMED = "not_confirmed"
CALIBRATION_STATUS_REJECTED_VALIDATION = "rejected_validation"
CALIBRATION_STATUS_VALIDATED_NOT_SELECTED = "validated_not_selected"


def _calibration_modules():
    """Lazy import of the config/training modules used by the calibration harness.

    ``embedding`` is never imported here: the candidate artifact is assembled
    by ``training.build_calibration_artifact`` so this module stays numpy and
    embedding free, like the core evaluation path.
    """
    from cv_recommender import ranking as ranking_module
    from cv_recommender import retrieval as retrieval_module
    from cv_recommender import training as training_module

    return ranking_module, retrieval_module, training_module


def _supported_base_configs() -> dict[str, tuple[str, ...]]:
    """Base config names the harness can really load (code + versioned files).

    Derived from the version tuples of each module, so a grid referencing an
    unknown version (e.g. ``features_v9``) is rejected instead of accepted by a
    loose pattern.
    """
    ranking_module, retrieval_module, training_module = _calibration_modules()
    return {
        "features": tuple(
            f"features_{version}" for version in features.FEATURES_VERSIONS
        ),
        "ranking": tuple(training_module.RANKING_VERSIONS),
        "retrieval": tuple(retrieval_module.RETRIEVAL_VERSIONS),
        "rerank": tuple(ranking_module.RERANK_VERSIONS),
    }


def _validate_calibration_tolerance(value: Any, path: str) -> list[str]:
    if not schema.is_number(value) or value < 0 or value > 1:
        return [f"{path}: debe ser un número finito entre 0 y 1"]
    return []


def _validate_calibration_criterion(value: Any, prefix: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in CALIBRATION_CRITERION_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in CALIBRATION_CRITERION_KEYS:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if "calibration_split" in value and value["calibration_split"] != "calibration":
        errors.append(f"{prefix}.calibration_split: debe ser 'calibration'")
    if "confirmation_split" in value and value["confirmation_split"] != "validation":
        errors.append(f"{prefix}.confirmation_split: debe ser 'validation'")
    if "ranking_metrics" in value and value["ranking_metrics"] != list(SEGMENT_METRIC_KEYS):
        errors.append(
            f"{prefix}.ranking_metrics: debe ser exactamente "
            f"{list(SEGMENT_METRIC_KEYS)} (el split 'test' no se mide aquí)"
        )
    if "score" in value and value["score"] not in CALIBRATION_SCORE_MODES:
        errors.append(
            f"{prefix}.score: debe ser uno de {', '.join(CALIBRATION_SCORE_MODES)}"
        )
    for key in ("global_tolerance", "segment_tolerance", "holdout_tolerance", "abstention_tolerance"):
        if key in value:
            errors.extend(
                _validate_calibration_tolerance(value[key], f"{prefix}.{key}")
            )
    for key in ("min_calibration_gain", "min_validation_gain"):
        if key in value:
            gain = value[key]
            if not schema.is_number(gain) or gain < 0:
                errors.append(f"{prefix}.{key}: debe ser un número finito >= 0")
    if "segment_fields" in value:
        fields = value["segment_fields"]
        if not isinstance(fields, list) or not fields:
            errors.append(f"{prefix}.segment_fields: debe ser una lista no vacía")
        else:
            seen: set[str] = set()
            for index, field in enumerate(fields):
                if field not in CALIBRATION_SEGMENT_FIELDS:
                    errors.append(
                        f"{prefix}.segment_fields[{index}]: debe ser uno de "
                        + ", ".join(CALIBRATION_SEGMENT_FIELDS)
                    )
                elif field in seen:
                    errors.append(f"{prefix}.segment_fields[{index}]: duplicado")
                else:
                    seen.add(field)
    if "holdout_metrics" in value:
        metrics = value["holdout_metrics"]
        if not isinstance(metrics, list) or not metrics:
            errors.append(f"{prefix}.holdout_metrics: debe ser una lista no vacía")
        else:
            seen_metrics: set[str] = set()
            for index, metric in enumerate(metrics):
                if metric not in CALIBRATION_HOLDOUT_METRIC_KEYS:
                    errors.append(
                        f"{prefix}.holdout_metrics[{index}]: debe ser uno de "
                        + ", ".join(CALIBRATION_HOLDOUT_METRIC_KEYS)
                    )
                elif metric in seen_metrics:
                    errors.append(f"{prefix}.holdout_metrics[{index}]: duplicado")
                else:
                    seen_metrics.add(metric)
    if "min_segment_n" in value:
        min_n = value["min_segment_n"]
        if not schema.is_int(min_n) or min_n < 1:
            errors.append(f"{prefix}.min_segment_n: debe ser un entero >= 1")
    if "tie_breakers" in value and value["tie_breakers"] != list(CALIBRATION_TIE_BREAKERS):
        errors.append(
            f"{prefix}.tie_breakers: debe ser exactamente {list(CALIBRATION_TIE_BREAKERS)}"
        )
    if "max_validation_candidates" in value:
        limit = value["max_validation_candidates"]
        if not schema.is_int(limit) or limit < 1 or limit > 5:
            errors.append(
                f"{prefix}.max_validation_candidates: debe ser un entero entre 1 y 5"
            )
    return errors


def _validate_calibration_budget(value: Any, prefix: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in CALIBRATION_BUDGET_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in CALIBRATION_BUDGET_KEYS:
            errors.append(f"{prefix}.{key}: campo no permitido")
    limits = {
        "max_candidates": (1, 32),
        "max_feature_variants": (1, 4),
        "max_validation_candidates": (1, 5),
    }
    for key, (low, high) in limits.items():
        if key not in value:
            continue
        item = value[key]
        if not schema.is_int(item) or item < low or item > high:
            errors.append(
                f"{prefix}.{key}: debe ser un entero entre {low} y {high}"
            )
    return errors


def _override_version_key_errors(patch: Any, prefix: str) -> list[str]:
    if not isinstance(patch, dict):
        return []
    errors: list[str] = []
    for key, value in patch.items():
        if isinstance(key, str) and key.endswith("_version"):
            errors.append(
                f"{prefix}.{key}: los overrides no pueden cambiar la versión de la config"
            )
        if isinstance(value, dict):
            errors.extend(_override_version_key_errors(value, f"{prefix}.{key}"))
    return errors


def _validate_calibration_candidate(
    item: Any, prefix: str, supported_configs: Mapping[str, Sequence[str]]
) -> list[str]:
    if not isinstance(item, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in CALIBRATION_CANDIDATE_KEYS:
        if key not in item:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in item:
        if key not in CALIBRATION_CANDIDATE_KEYS:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if "id" in item:
        candidate_id = item["id"]
        if not isinstance(candidate_id, str) or not CALIBRATION_ID_RE.match(candidate_id):
            errors.append(
                f"{prefix}.id: debe ser un identificador en minúsculas ([a-z][a-z0-9_])"
            )
    for kind in CALIBRATION_CONFIG_KINDS:
        if kind not in item:
            continue
        base_name = item[kind]
        allowed = tuple(supported_configs.get(kind, ()))
        if not isinstance(base_name, str) or base_name not in allowed:
            errors.append(
                f"{prefix}.{kind}: config base no soportada (usa "
                + ", ".join(allowed)
                + ")"
            )
    if "overrides" in item:
        overrides = item["overrides"]
        if not isinstance(overrides, dict):
            errors.append(f"{prefix}.overrides: debe ser un objeto JSON")
        else:
            for kind, patch in overrides.items():
                if kind not in CALIBRATION_CONFIG_KINDS:
                    errors.append(
                        f"{prefix}.overrides.{kind}: solo se permiten "
                        + ", ".join(CALIBRATION_CONFIG_KINDS)
                    )
                elif not isinstance(patch, dict) or not patch:
                    errors.append(
                        f"{prefix}.overrides.{kind}: debe ser un objeto JSON no vacío"
                    )
                else:
                    errors.extend(
                        _override_version_key_errors(
                            patch, f"{prefix}.overrides.{kind}"
                        )
                    )
    return errors


def validate_calibration_grid(
    payload: Any, source: str = CALIBRATION_GRID_FILENAME
) -> list[str]:
    """Validate the pre-registered, bounded calibration grid (never ``test``)."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in CALIBRATION_GRID_ROOT_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in CALIBRATION_GRID_ROOT_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "grid_version" in payload and payload["grid_version"] not in CALIBRATION_GRID_VERSIONS:
        errors.append(
            f"{source}.grid_version: debe ser uno de {', '.join(CALIBRATION_GRID_VERSIONS)}"
        )
    if "description" in payload:
        errors.extend(
            schema.check_single_line(
                payload["description"], f"{source}.description", max_length=240
            )
        )
    if "allowed_splits" in payload and payload["allowed_splits"] != list(
        CALIBRATION_ALLOWED_SPLITS
    ):
        errors.append(
            f"{source}.allowed_splits: debe ser exactamente "
            f"{list(CALIBRATION_ALLOWED_SPLITS)} (el split 'test' está reservado)"
        )
    criterion = payload.get("selection")
    if "selection" in payload:
        errors.extend(
            _validate_calibration_criterion(criterion, f"{source}.selection")
        )
    budget = payload.get("budget")
    if "budget" in payload:
        errors.extend(_validate_calibration_budget(budget, f"{source}.budget"))
    if isinstance(criterion, dict) and isinstance(budget, dict):
        criterion_limit = criterion.get("max_validation_candidates")
        budget_limit = budget.get("max_validation_candidates")
        if (
            schema.is_int(criterion_limit)
            and schema.is_int(budget_limit)
            and criterion_limit > budget_limit
        ):
            errors.append(
                f"{source}.selection.max_validation_candidates: supera el presupuesto "
                f"({budget_limit})"
            )
    baseline_candidate = payload.get("baseline_candidate")
    if "baseline_candidate" in payload:
        errors.extend(
            schema.check_single_line(
                baseline_candidate,
                f"{source}.baseline_candidate",
                max_length=41,
            )
        )
    candidates = payload.get("candidates")
    if "candidates" in payload:
        if not isinstance(candidates, list) or not candidates:
            errors.append(f"{source}.candidates: debe ser una lista no vacía")
        else:
            supported_configs = _supported_base_configs()
            ids: list[str] = []
            feature_variants: set[bytes] = set()
            for index, candidate in enumerate(candidates):
                errors.extend(
                    _validate_calibration_candidate(
                        candidate,
                        f"{source}.candidates[{index}]",
                        supported_configs,
                    )
                )
                if not isinstance(candidate, dict):
                    continue
                candidate_id = candidate.get("id")
                if isinstance(candidate_id, str):
                    if candidate_id in ids:
                        errors.append(
                            f"{source}.candidates[{index}].id: identificador duplicado"
                        )
                    ids.append(candidate_id)
                overrides = candidate.get("overrides")
                features_override = (
                    overrides.get("features")
                    if isinstance(overrides, dict)
                    else None
                )
                try:
                    feature_variants.add(
                        contract.canonical_json_bytes(
                            {
                                "base": candidate.get("features"),
                                "overrides": features_override,
                            }
                        )
                    )
                except (TypeError, ValueError):
                    continue
            if (
                isinstance(budget, dict)
                and schema.is_int(budget.get("max_candidates"))
                and len(candidates) > budget["max_candidates"]
            ):
                errors.append(
                    f"{source}.candidates: la rejilla declara {len(candidates)} "
                    f"candidatos y el presupuesto máximo es {budget['max_candidates']}"
                )
            if (
                isinstance(budget, dict)
                and schema.is_int(budget.get("max_feature_variants"))
                and len(feature_variants) > budget["max_feature_variants"]
            ):
                errors.append(
                    f"{source}.candidates: la rejilla declara {len(feature_variants)} "
                    "variantes de features y el presupuesto máximo es "
                    f"{budget['max_feature_variants']}"
                )
            if (
                isinstance(baseline_candidate, str)
                and ids
                and baseline_candidate not in ids
            ):
                errors.append(
                    f"{source}.baseline_candidate: debe ser el id de un candidato de la rejilla"
                )
    return errors


def load_calibration_grid(
    config_dir: Path | str | None = None,
    grid_path: Path | str | None = None,
    grid_version: str = CALIBRATION_DEFAULT_GRID_VERSION,
) -> dict:
    """Load and validate a pre-registered calibration grid (strict JSON).

    The default is the grid that backs the persisted selection
    (``calibration_grid_v2b``); pass ``grid_version="calibration_grid_v2"``
    to load the initial round-1 grid.
    """
    if grid_version not in CALIBRATION_GRID_VERSIONS:
        raise EvaluationError(
            "grid_version no soportada: usa " + " o ".join(CALIBRATION_GRID_VERSIONS)
        )
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = (
        Path(grid_path)
        if grid_path is not None
        else base / CALIBRATION_GRID_FILES[grid_version]
    )
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise EvaluationError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise EvaluationError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_calibration_grid(payload, path.name)
    if errors:
        raise EvaluationError("; ".join(errors))
    return payload


def validate_calibration_selection(
    payload: Any,
    source: str = CALIBRATION_SELECTION_FILENAME,
    *,
    grid: Mapping[str, Any] | None = None,
) -> list[str]:
    """Validate the versioned record of the pre-registered selection.

    ``grid`` optionally cross-checks the record against the referenced grid:
    ``grid_version`` must match, ``grid_sha256`` must be the canonical hash of
    that grid and ``selected_candidate`` must exist in its candidate list.
    """
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in CALIBRATION_SELECTION_REQUIRED_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in CALIBRATION_SELECTION_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "note" in payload:
        errors.extend(
            schema.check_single_line(
                payload["note"], f"{source}.note", max_length=240
            )
        )
    if "selection_version" in payload and (
        payload["selection_version"] != CALIBRATION_SELECTION_VERSION
    ):
        errors.append(
            f"{source}.selection_version: debe ser '{CALIBRATION_SELECTION_VERSION}'"
        )
    if "grid_version" in payload and payload["grid_version"] not in CALIBRATION_GRID_VERSIONS:
        errors.append(
            f"{source}.grid_version: debe ser uno de {', '.join(CALIBRATION_GRID_VERSIONS)}"
        )
    for key in ("grid_sha256", "report_sha256"):
        if key in payload:
            errors.extend(schema.check_sha256(payload[key], f"{source}.{key}"))
    if "selected_candidate" in payload:
        selected = payload["selected_candidate"]
        if not isinstance(selected, str) or not CALIBRATION_ID_RE.match(selected):
            errors.append(
                f"{source}.selected_candidate: debe ser un identificador en minúsculas"
            )
    if "configs" in payload:
        configs = payload["configs"]
        expected = {
            kind: f"{kind}_v2.json" for kind in CALIBRATION_CONFIG_KINDS
        }
        if configs != expected:
            errors.append(
                f"{source}.configs: debe ser exactamente {expected}"
            )
    if grid is not None:
        if not isinstance(grid, Mapping):
            errors.append(f"{source}: la rejilla de referencia debe ser un objeto JSON")
        else:
            if (
                "grid_version" in payload
                and grid.get("grid_version") != payload["grid_version"]
            ):
                errors.append(
                    f"{source}.grid_version: no coincide con la rejilla referenciada"
                )
            try:
                expected_grid_hash = hashlib.sha256(
                    contract.canonical_json_bytes(dict(grid))
                ).hexdigest()
            except (TypeError, ValueError):
                expected_grid_hash = None
                errors.append(
                    f"{source}: no se pudo calcular el hash canónico de la rejilla"
                )
            if (
                expected_grid_hash is not None
                and "grid_sha256" in payload
                and payload["grid_sha256"] != expected_grid_hash
            ):
                errors.append(
                    f"{source}.grid_sha256: no corresponde al hash canónico de la "
                    "rejilla referenciada"
                )
            grid_candidates = grid.get("candidates")
            candidate_ids = (
                {
                    item.get("id")
                    for item in grid_candidates
                    if isinstance(item, Mapping)
                }
                if isinstance(grid_candidates, list)
                else set()
            )
            if (
                "selected_candidate" in payload
                and payload["selected_candidate"] not in candidate_ids
            ):
                errors.append(
                    f"{source}.selected_candidate: no existe en la rejilla "
                    "referenciada"
                )
    return errors


def _selection_config_errors(
    payload: Mapping[str, Any], grid: Mapping[str, Any], base_dir: Path
) -> list[str]:
    """Cross-check the selection record against its grid and persisted configs.

    The selected candidate is resolved from the referenced grid and its four
    versioned configs (overrides merged) are compared with the persisted
    ``*_v2.json`` files ignoring only the version field, which must match the
    version encoded in the file name.
    """
    errors: list[str] = []
    selected_id = payload.get("selected_candidate")
    candidates = [
        item for item in grid.get("candidates", []) if isinstance(item, Mapping)
    ]
    candidate = next(
        (item for item in candidates if item.get("id") == selected_id), None
    )
    if candidate is None:
        return [
            f"{CALIBRATION_SELECTION_FILENAME}.selected_candidate: no existe en "
            "la rejilla referenciada"
        ]
    try:
        resolved = resolve_grid_candidate(candidate, base_dir)
    except (ValueError, TypeError) as exc:
        return [
            f"{CALIBRATION_SELECTION_FILENAME}: no se pudo resolver el candidato "
            f"seleccionado '{selected_id}': {exc}"
        ]
    configs = payload.get("configs")
    if not isinstance(configs, Mapping):
        return errors
    for kind in CALIBRATION_CONFIG_KINDS:
        filename = configs.get(kind)
        if not isinstance(filename, str):
            continue
        path = base_dir / filename
        if not path.is_file():
            errors.append(
                f"{filename}: fichero referenciado por "
                f"{CALIBRATION_SELECTION_FILENAME} ausente"
            )
            continue
        try:
            persisted = contract.loads_strict(
                path.read_text(encoding="utf-8-sig")
            )
        except (OSError, ValueError) as exc:
            errors.append(f"{filename}: no se pudo leer ({exc})")
            continue
        if not isinstance(persisted, dict):
            errors.append(f"{filename}: debe ser un objeto JSON")
            continue
        version_key = CALIBRATION_VERSION_KEYS[kind]
        expected_version = (
            filename[: -len(".json")].split("_", 1)[1]
            if kind == "features"
            else filename[: -len(".json")]
        )
        if persisted.get(version_key) != expected_version:
            errors.append(
                f"{filename}.{version_key}: debe ser '{expected_version}'"
            )
        # T-17 activates taxonomy v2 in features_v2 without changing the
        # features/ranking/retrieval/rerank parameters selected in T-15; the
        # taxonomy_version axis is versioned with the features bundle itself
        # and validated by features.validate_features_config elsewhere.
        ignored_keys = {version_key}
        if kind == "features":
            ignored_keys.add("taxonomy_version")
        expected = {
            key: value
            for key, value in resolved[kind].items()
            if key not in ignored_keys
        }
        actual = {
            key: value
            for key, value in persisted.items()
            if key not in ignored_keys
        }
        try:
            same = contract.canonical_json_bytes(expected) == contract.canonical_json_bytes(
                actual
            )
        except (TypeError, ValueError):
            same = False
        if not same:
            errors.append(
                f"{filename}: no coincide con el candidato seleccionado "
                f"'{selected_id}' de la rejilla"
            )
    return errors


def load_calibration_selection(
    config_dir: Path | str | None = None,
) -> dict:
    """Load and validate ``calibration_selection_v2.json`` (strict JSON).

    Beyond the structural validation, the record is cross-checked with the
    grid it references (``grid_version``, ``grid_sha256`` and
    ``selected_candidate``) and with the persisted ``*_v2.json`` configs of
    the selected candidate.
    """
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / CALIBRATION_SELECTION_FILENAME
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise EvaluationError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise EvaluationError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_calibration_selection(payload, path.name)
    if errors:
        raise EvaluationError("; ".join(errors))
    grid = load_calibration_grid(base, grid_version=payload["grid_version"])
    cross_errors = validate_calibration_selection(
        payload, path.name, grid=grid
    )
    if cross_errors:
        raise EvaluationError("; ".join(cross_errors))
    config_errors = _selection_config_errors(payload, grid, base)
    if config_errors:
        raise EvaluationError("; ".join(config_errors))
    return payload


def _deep_merge_overrides(base: Any, overrides: Mapping[str, Any], prefix: str) -> Any:
    """Deterministically merge a grid override patch into a base config copy."""
    if not isinstance(base, dict):
        raise EvaluationError(
            f"override inválido en {prefix}: la config base no es un objeto JSON"
        )
    merged = copy.deepcopy(base)
    for key, value in overrides.items():
        if key not in merged:
            raise EvaluationError(
                f"override inválido en {prefix}: la clave '{key}' no existe en la config base"
            )
        if isinstance(value, Mapping):
            target = merged[key]
            if target is None:
                merged[key] = copy.deepcopy(dict(value))
            elif isinstance(target, dict):
                merged[key] = _deep_merge_overrides(
                    target, value, f"{prefix}.{key}"
                )
            else:
                raise EvaluationError(
                    f"override inválido en {prefix}.{key}: la config base no es un objeto JSON"
                )
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def resolve_grid_candidate(
    candidate: Mapping[str, Any], config_dir: Path | str | None = None
) -> dict:
    """Resolve one grid candidate into its four validated config payloads.

    Base configs come from the versioned files in ``config_dir``; the
    candidate ``overrides`` are deep-merged (never version fields) and every
    merged payload is re-validated with its module validator.
    """
    if not isinstance(candidate, Mapping):
        raise EvaluationError("candidato inválido: debe ser un objeto JSON")
    ranking_module, retrieval_module, training_module = _calibration_modules()
    base_dir = Path(config_dir) if config_dir is not None else CONFIG_DIR
    overrides = candidate.get("overrides") or {}
    if not isinstance(overrides, Mapping):
        raise EvaluationError("candidato inválido: overrides debe ser un objeto JSON")
    features_base = candidate.get("features")
    if not isinstance(features_base, str) or not features_base.startswith("features_v"):
        raise EvaluationError("candidato inválido: features debe ser features_v<n>")
    features_version = features_base.split("_", 1)[1]
    resolved: dict[str, dict] = {}
    features_cfg = features.load_features_config(base_dir, features_version)
    features_cfg = _deep_merge_overrides(
        features_cfg, overrides.get("features") or {}, "features"
    )
    errors = features.validate_features_config(features_cfg)
    if errors:
        raise EvaluationError("configuración de features inválida: " + "; ".join(errors))
    resolved["features"] = features_cfg
    loaders = {
        "ranking": (
            lambda: training_module.load_ranking_config(
                base_dir, candidate["ranking"]
            ),
            training_module.validate_ranking_config,
        ),
        "retrieval": (
            lambda: retrieval_module.load_retrieval_config(
                base_dir, candidate["retrieval"]
            ),
            retrieval_module.validate_retrieval_config,
        ),
        "rerank": (
            lambda: ranking_module.load_rerank_config(
                base_dir, candidate["rerank"]
            ),
            ranking_module.validate_rerank_config,
        ),
    }
    for kind in ("ranking", "retrieval", "rerank"):
        loader, validator = loaders[kind]
        try:
            base_config = loader()
        except ValueError as exc:
            raise EvaluationError(
                f"configuración de {kind} inválida: {exc}"
            ) from None
        merged = _deep_merge_overrides(
            base_config, overrides.get(kind) or {}, kind
        )
        findings = validator(merged)
        if findings:
            raise EvaluationError(
                f"configuración de {kind} inválida: " + "; ".join(findings)
            )
        resolved[kind] = merged
    return resolved


def load_calibration_corpus(
    corpus_dir: Path | str | None = None, data_date: str | None = None
) -> dict:
    """Load the pseudonymized offer profiles (JSONL) and their metadata."""
    base = Path(corpus_dir) if corpus_dir is not None else CALIBRATION_CORPUS_DIR
    profiles_path = base if base.is_file() else base / "profiles.jsonl"
    directory = profiles_path.parent
    try:
        raw = profiles_path.read_bytes()
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise EvaluationError(
            f"corpus inválido: no se pudo leer {profiles_path.name}: {reason}"
        ) from None
    profiles_sha256 = hashlib.sha256(raw).hexdigest()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise EvaluationError("corpus inválido: profiles.jsonl no es UTF-8") from None
    records: list[dict] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise EvaluationError(
                f"corpus inválido: profiles.jsonl: línea {line_number} vacía"
            )
        try:
            entry = contract.loads_strict(line)
        except ValueError as exc:
            raise EvaluationError(
                f"corpus inválido: profiles.jsonl: línea {line_number}: JSON no válido ({exc})"
            ) from None
        if not isinstance(entry, dict):
            raise EvaluationError(
                f"corpus inválido: profiles.jsonl: línea {line_number}: debe ser un objeto JSON"
            )
        records.append(entry)
    if not records:
        raise EvaluationError("corpus inválido: profiles.jsonl no contiene perfiles")
    manifest_path = directory / "manifest.json"
    manifest: dict | None = None
    if manifest_path.is_file():
        try:
            manifest_payload = contract.loads_strict(
                manifest_path.read_text(encoding="utf-8-sig")
            )
        except (OSError, ValueError) as exc:
            raise EvaluationError(
                f"corpus inválido: manifest.json: {exc}"
            ) from None
        if not isinstance(manifest_payload, dict):
            raise EvaluationError(
                "corpus inválido: manifest.json debe ser un objeto JSON"
            )
        manifest = manifest_payload
        declared_hash = manifest.get("profiles_sha256")
        if isinstance(declared_hash, str) and declared_hash != profiles_sha256:
            raise EvaluationError(
                "corpus inválido: profiles.jsonl no coincide con profiles_sha256 del manifiesto"
            )
        declared_count = manifest.get("profiles")
        if schema.is_int(declared_count) and declared_count != len(records):
            raise EvaluationError(
                "corpus inválido: el número de perfiles no coincide con el manifiesto"
            )
    resolved_date = data_date if data_date is not None else (manifest or {}).get("data_date")
    date_errors = schema.check_date(resolved_date, "data_date")
    if date_errors:
        raise EvaluationError("corpus inválido: " + "; ".join(date_errors))
    return {
        "records": records,
        "profiles": len(records),
        "profiles_sha256": profiles_sha256,
        "data_date": resolved_date,
    }


def _ranking_score(metrics: Mapping[str, Any], ranking_metrics: Sequence[str]) -> float:
    values = [float(metrics[name]) for name in ranking_metrics]
    return _round(sum(values) / len(values), REPORT_METRIC_DIGITS)


def _segment_score(entry: Mapping[str, Any], ranking_metrics: Sequence[str]) -> float:
    values = [float(entry["metrics"][name]["value"]) for name in ranking_metrics]
    return sum(values) / len(values)


def _calibration_constraints(
    candidate: Mapping[str, Any],
    baseline: Mapping[str, Any],
    criterion: Mapping[str, Any],
) -> dict:
    """Pre-registered guard rails compared against the baseline candidate."""
    violations: list[str] = []
    global_tolerance = float(criterion["global_tolerance"])
    ranking_metrics = list(criterion["ranking_metrics"])
    candidate_metrics = candidate["metrics"]
    baseline_metrics = baseline["metrics"]
    for metric in ranking_metrics + ["skill_coverage"]:
        limit = float(baseline_metrics[metric]) - global_tolerance
        if float(candidate_metrics[metric]) < limit:
            violations.append(
                f"{metric}={_format_number(candidate_metrics[metric])} < "
                f"base-tol={_format_number(limit)}"
            )
    if float(candidate_metrics["unknown_skill_rate"]) > float(
        baseline_metrics["unknown_skill_rate"]
    ) + global_tolerance:
        violations.append(
            f"unknown_skill_rate={_format_number(candidate_metrics['unknown_skill_rate'])}"
        )
    abstention_limit = float(baseline_metrics["abstention_accuracy"]) - float(
        criterion["abstention_tolerance"]
    )
    if float(candidate_metrics["abstention_accuracy"]) < abstention_limit:
        violations.append(
            f"abstention_accuracy={_format_number(candidate_metrics['abstention_accuracy'])}"
        )
    candidate_holdout = candidate["holdout"]
    baseline_holdout = baseline["holdout"]
    if not candidate_holdout.get("leakage_free", False):
        violations.append("holdout: fuga detectada (leakage_free=false)")
    holdout_tolerance = float(criterion["holdout_tolerance"])
    for metric in criterion["holdout_metrics"]:
        limit = float(baseline_holdout[metric]) - holdout_tolerance
        if float(candidate_holdout[metric]) < limit:
            violations.append(
                f"holdout.{metric}={_format_number(candidate_holdout[metric])} < "
                f"base-tol={_format_number(limit)}"
            )
    min_n = int(criterion["min_segment_n"])
    segment_tolerance = float(criterion["segment_tolerance"])
    for field in criterion["segment_fields"]:
        candidate_field = candidate["segment_metrics"].get(field, {})
        baseline_field = baseline["segment_metrics"].get(field, {})
        for value in sorted(candidate_field):
            bucket = candidate_field[value]
            if int(bucket["n"]) < min_n:
                continue
            baseline_bucket = baseline_field.get(value)
            if baseline_bucket is None or int(baseline_bucket["n"]) < min_n:
                continue
            candidate_score = _segment_score(bucket, ranking_metrics)
            baseline_score = _segment_score(baseline_bucket, ranking_metrics)
            if candidate_score < baseline_score - segment_tolerance:
                violations.append(
                    f"{field}={value}: score "
                    f"{_format_number(_round(candidate_score, REPORT_METRIC_DIGITS))} < "
                    f"base-tol={_format_number(_round(baseline_score - segment_tolerance, REPORT_METRIC_DIGITS))}"
                )
    return {"passed": not violations, "violations": violations}


def _calibration_summary(outcome: Mapping[str, Any], criterion: Mapping[str, Any]) -> dict:
    details = outcome["details"]
    raw_metrics = outcome["metrics"]
    metrics = {name: raw_metrics[name] for name in CALIBRATION_METRIC_KEYS}
    holdout_raw = outcome["holdout_metrics"]
    holdout_keys = [
        "queries",
        "queries_total",
        "queries_skipped_no_relevant",
        "abstained_queries",
        "leakage_free",
        "origin_excluded",
    ]
    for name in criterion["holdout_metrics"]:
        if name not in holdout_keys:
            holdout_keys.append(name)
    holdout = {name: holdout_raw[name] for name in holdout_keys}
    return {
        "metrics": metrics,
        "holdout": holdout,
        "segment_metrics": outcome["segment_metrics"],
        "queries": {
            "cases_total": details["cases_total"],
            "cases_signal": details["cases_signal"],
            "signal_queries": details["signal_queries"],
            "holdout_queries": details["holdout_queries"],
            "skipped_no_relevant": details["skipped_no_relevant"],
            "splits_available": details["splits"]["available"],
        },
        "score": _ranking_score(metrics, criterion["ranking_metrics"]),
    }


def calibrate(
    config_dir: Path | str | None = None,
    *,
    corpus_dir: Path | str | None = None,
    bank_dir: Path | str | None = None,
    grid_path: Path | str | None = None,
    data_date: str | None = None,
    backend: str = "pure",
) -> dict:
    """Run the pre-registered offline calibration grid (calibration/validation).

    Decisions are taken only on the ``calibration`` split (candidate filtering
    and ranking) and confirmed on the ``validation`` split; the reserved
    ``test`` split is filtered out before any evaluation and never extracted,
    scored or measured. Returns a canonical-JSON-serializable report with, per
    candidate, the resolved configs, artifact hash/size, global metrics,
    holdout summary, per-segment metrics with ``n`` and deterministic bootstrap
    intervals, the pre-registered score and guard-rail constraints, plus the
    selection decision.
    """
    ranking_module, retrieval_module, training_module = _calibration_modules()
    base_dir = Path(config_dir) if config_dir is not None else CONFIG_DIR
    grid_file = (
        Path(grid_path)
        if grid_path is not None
        else base_dir / CALIBRATION_DEFAULT_GRID_FILENAME
    )
    try:
        grid_raw = grid_file.read_bytes()
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise EvaluationError(
            f"rejilla de calibración inválida: no se pudo leer {grid_file.name}: {reason}"
        ) from None
    try:
        grid = contract.loads_strict(grid_raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise EvaluationError(
            f"rejilla de calibración inválida: JSON no válido ({exc})"
        ) from None
    grid_errors = validate_calibration_grid(grid, grid_file.name)
    if grid_errors:
        raise EvaluationError("rejilla de calibración inválida: " + "; ".join(grid_errors))
    grid_sha256 = hashlib.sha256(contract.canonical_json_bytes(grid)).hexdigest()
    criterion = grid["selection"]
    allowed_splits = tuple(grid["allowed_splits"])
    if allowed_splits != CALIBRATION_ALLOWED_SPLITS or "test" in allowed_splits:
        raise EvaluationError(
            "rejilla de calibración inválida: solo se admiten los splits "
            f"{list(CALIBRATION_ALLOWED_SPLITS)}"
        )

    try:
        contract_config = contract.load_config(base_dir / contract.CONFIG_FILENAME)
    except (OSError, ValueError) as exc:
        raise EvaluationError(
            f"configuración del contrato inválida: {exc}"
        ) from None
    contract_errors = contract.validate_config(contract_config)
    if contract_errors:
        raise EvaluationError(
            "configuración del contrato inválida: " + "; ".join(contract_errors)
        )
    # The pre-registered T-15 calibration grid was measured with thresholds_v1
    # and taxonomy v1; pinning them keeps its canonical report reproducible.
    thresholds_config = load_thresholds_config(base_dir, "thresholds_v1")
    salary_path = base_dir / "salary_v1.json"
    salary_payload = None
    if salary_path.is_file():
        try:
            salary_payload = contract.loads_strict(
                salary_path.read_text(encoding="utf-8-sig")
            )
        except (OSError, ValueError) as exc:
            raise EvaluationError(f"salary_v1.json: JSON no válido ({exc})") from None
    _retrieval_module, _ranking_module, salary_module = _scoring_modules()
    try:
        salary_config = salary_module.resolve_salary_config(salary_payload)
    except ValueError as exc:
        raise EvaluationError(str(exc)) from None

    bank = load_bank(bank_dir if bank_dir is not None else CALIBRATION_BANK_DIR)
    if "test" in tuple(bank.eval_splits):
        raise EvaluationError(
            "banco inválido: el split 'test' está reservado y no puede incluirse "
            "en eval_splits de la calibración"
        )
    split_by_case = assign_bank_splits(bank.cases)
    kept_cases: list[BankCase] = []
    used_counts: dict[str, int] = {name: 0 for name in allowed_splits}
    excluded_counts: dict[str, int] = {}
    for case in bank.cases:
        split = split_by_case[case.case_id]
        if split in allowed_splits:
            # Pin the assigned split so re-evaluation keeps the exact partition.
            kept_cases.append(replace(case, split=split))
            used_counts[split] += 1
        else:
            excluded_counts[split] = excluded_counts.get(split, 0) + 1
    if not kept_cases:
        raise EvaluationError(
            "banco inválido: no hay casos en los splits de calibración/validación"
        )
    filtered_bank = SyntheticBank(
        bank_version=bank.bank_version,
        holdout_seed=bank.holdout_seed,
        cases=tuple(kept_cases),
        eval_splits=allowed_splits,
        relevance_rule=bank.relevance_rule,
        taxonomy_version=bank.taxonomy_version,
    )

    corpus = load_calibration_corpus(corpus_dir, data_date)

    resolved_candidates: dict[str, dict] = {}
    for candidate in grid["candidates"]:
        resolved_candidates[candidate["id"]] = resolve_grid_candidate(
            candidate, base_dir
        )
    baseline_id = grid["baseline_candidate"]
    v1_configs = {
        "features": features.load_features_config(base_dir, "v1"),
        "ranking": training_module.load_ranking_config(base_dir, "ranking_v1"),
        "retrieval": retrieval_module.load_retrieval_config(base_dir, "retrieval_v1"),
        "rerank": ranking_module.load_rerank_config(base_dir, "rerank_v1"),
    }
    for kind in CALIBRATION_CONFIG_KINDS:
        if contract.canonical_json_bytes(
            resolved_candidates[baseline_id][kind]
        ) != contract.canonical_json_bytes(v1_configs[kind]):
            raise EvaluationError(
                f"rejilla inválida: el candidato baseline '{baseline_id}' debe usar "
                f"la configuración v1 de {kind}"
            )
    candidate_taxonomies = {
        cfg["features"]["taxonomy_version"]
        for cfg in resolved_candidates.values()
    }
    if len(candidate_taxonomies) != 1:
        raise EvaluationError(
            "rejilla inválida: los candidatos deben compartir taxonomy_version"
        )
    loaded_taxonomy = get_default_taxonomy(candidate_taxonomies.pop())

    artifact_cache: dict[str, dict] = {}

    def artifact_for(cfg: Mapping[str, Any]) -> dict:
        key = hashlib.sha256(
            contract.canonical_json_bytes(
                {"features": cfg["features"], "ranking": cfg["ranking"]}
            )
        ).hexdigest()
        if key not in artifact_cache:
            try:
                artifact, artifact_bytes = training_module.build_calibration_artifact(
                    corpus["records"],
                    loaded_taxonomy,
                    features_config=cfg["features"],
                    ranking_config=cfg["ranking"],
                    thresholds_config=thresholds_config,
                    contract_config=contract_config,
                    bank_version=bank.bank_version,
                    data_date=corpus["data_date"],
                    backend=backend,
                )
            except training_module.TrainingError as exc:
                raise EvaluationError(str(exc)) from None
            artifact_cache[key] = {
                "artifact": artifact,
                "artifact_sha256": hashlib.sha256(artifact_bytes).hexdigest(),
                "content_sha256": artifact["content_sha256"],
                "size_bytes": len(artifact_bytes),
                "model_version": artifact["model_version"],
                "embedding_dim": artifact["embedding_dim"],
            }
        return artifact_cache[key]

    def measure(cfg: Mapping[str, Any], split: str) -> dict:
        if split not in CALIBRATION_ALLOWED_SPLITS:
            raise EvaluationError(
                f"split no permitido en calibración: {split} "
                f"(solo {', '.join(CALIBRATION_ALLOWED_SPLITS)})"
            )
        artifact_entry = artifact_for(cfg)
        context = _build_scoring_context(
            artifact_entry["artifact"],
            loaded_taxonomy,
            retrieval_config=cfg["retrieval"],
            rerank_config=cfg["rerank"],
            salary_config=salary_config,
            backend=backend,
            top_n=EVAL_RETRIEVAL_TOP_N,
            top_k=EVAL_RERANK_TOP_K,
            as_of=corpus["data_date"],
        )
        return _evaluate_once(
            filtered_bank,
            artifact_entry["artifact"],
            loaded_taxonomy,
            context,
            splits=(split,),
            segments={},
        )

    calibration_split = criterion["calibration_split"]
    confirmation_split = criterion["confirmation_split"]
    outcomes: dict[tuple[str, str], dict] = {}
    entries: dict[str, dict] = {}
    baseline_cfg = resolved_candidates[baseline_id]
    outcomes[(baseline_id, calibration_split)] = measure(baseline_cfg, calibration_split)
    for candidate in grid["candidates"]:
        candidate_id = candidate["id"]
        cfg = resolved_candidates[candidate_id]
        if candidate_id != baseline_id:
            outcomes[(candidate_id, calibration_split)] = measure(
                cfg, calibration_split
            )
        artifact_entry = artifact_for(cfg)
        entries[candidate_id] = {
            "id": candidate_id,
            "configs": {
                kind: copy.deepcopy(cfg[kind]) for kind in CALIBRATION_CONFIG_KINDS
            },
            "artifact": {
                "artifact_sha256": artifact_entry["artifact_sha256"],
                "content_sha256": artifact_entry["content_sha256"],
                "size_bytes": artifact_entry["size_bytes"],
                "model_version": artifact_entry["model_version"],
                "embedding_dim": artifact_entry["embedding_dim"],
            },
            "calibration": _calibration_summary(
                outcomes[(candidate_id, calibration_split)], criterion
            ),
            "validation": None,
            "status": CALIBRATION_STATUS_NOT_CONFIRMED,
        }
    baseline_entry = entries[baseline_id]
    for candidate in grid["candidates"]:
        candidate_id = candidate["id"]
        entry = entries[candidate_id]
        entry["calibration"]["constraints"] = _calibration_constraints(
            entry["calibration"], baseline_entry["calibration"], criterion
        )
        if candidate_id == baseline_id:
            entry["status"] = CALIBRATION_STATUS_BASELINE

    determinism_checked = [baseline_id]
    baseline_repeat = measure(baseline_cfg, calibration_split)
    if contract.canonical_json_bytes(baseline_repeat) != contract.canonical_json_bytes(
        outcomes[(baseline_id, calibration_split)]
    ):
        raise EvaluationError(
            "calibración no determinista: la pasada repetida del baseline difiere"
        )

    baseline_score = float(baseline_entry["calibration"]["score"])
    min_calibration_gain = float(criterion["min_calibration_gain"])
    eligible_ids: list[str] = []
    for candidate in grid["candidates"]:
        candidate_id = candidate["id"]
        if candidate_id == baseline_id:
            continue
        entry = entries[candidate_id]
        if not entry["calibration"]["constraints"]["passed"]:
            entry["status"] = CALIBRATION_STATUS_REJECTED_CALIBRATION
            continue
        if float(entry["calibration"]["score"]) <= baseline_score + min_calibration_gain:
            entry["status"] = CALIBRATION_STATUS_NOT_CONFIRMED
            continue
        eligible_ids.append(candidate_id)

    def ranking_key(candidate_id: str) -> tuple:
        calibration_block = entries[candidate_id]["calibration"]
        score = float(calibration_block["score"])
        mrr_value = float(calibration_block["metrics"]["mrr"])
        ndcg_value = float(calibration_block["metrics"]["ndcg_at_10"])
        return (
            -score,
            -mrr_value,
            -ndcg_value,
            0 if candidate_id == baseline_id else 1,
            candidate_id,
        )

    ranked_ids = sorted(eligible_ids, key=ranking_key)
    validation_limit = int(criterion["max_validation_candidates"])
    validation_ids = ranked_ids[:validation_limit]

    outcomes[(baseline_id, confirmation_split)] = measure(
        baseline_cfg, confirmation_split
    )
    baseline_validation = _calibration_summary(
        outcomes[(baseline_id, confirmation_split)], criterion
    )
    baseline_validation["constraints"] = {"passed": True, "violations": []}
    baseline_entry["validation"] = baseline_validation
    min_validation_gain = float(criterion["min_validation_gain"])
    confirmed_ids: list[str] = []
    for candidate_id in validation_ids:
        outcome = measure(resolved_candidates[candidate_id], confirmation_split)
        outcomes[(candidate_id, confirmation_split)] = outcome
        summary = _calibration_summary(outcome, criterion)
        constraints = _calibration_constraints(
            summary, baseline_validation, criterion
        )
        summary["constraints"] = constraints
        entries[candidate_id]["validation"] = summary
        confirmed = constraints["passed"] and float(summary["score"]) > float(
            baseline_validation["score"]
        ) + min_validation_gain
        entries[candidate_id]["status"] = (
            CALIBRATION_STATUS_VALIDATED_NOT_SELECTED
            if confirmed
            else CALIBRATION_STATUS_REJECTED_VALIDATION
        )
        if confirmed:
            confirmed_ids.append(candidate_id)

    if confirmed_ids:
        selected_id = confirmed_ids[0]
        entries[selected_id]["status"] = CALIBRATION_STATUS_SELECTED
        selection_reason = "highest_ranked_candidate_confirmed_on_validation"
    else:
        selected_id = baseline_id
        selection_reason = (
            "baseline_kept_no_candidate_confirmed_on_validation"
            if validation_ids
            else "baseline_kept_no_candidate_improved_calibration"
        )
        baseline_entry["status"] = CALIBRATION_STATUS_BASELINE
    if selected_id != baseline_id:
        determinism_checked.append(selected_id)
        selected_repeat = measure(
            resolved_candidates[selected_id], calibration_split
        )
        if contract.canonical_json_bytes(
            selected_repeat
        ) != contract.canonical_json_bytes(
            outcomes[(selected_id, calibration_split)]
        ):
            raise EvaluationError(
                "calibración no determinista: la pasada repetida del candidato "
                "seleccionado difiere"
            )

    report = {
        "calibration_version": CALIBRATION_VERSION,
        "grid_version": grid["grid_version"],
        "grid": {
            "file": grid_file.name,
            "content_sha256": grid_sha256,
        },
        "bank_version": bank.bank_version,
        "taxonomy_version": loaded_taxonomy.taxonomy_version,
        "splits_used": list(CALIBRATION_ALLOWED_SPLITS),
        "test_split_measured": False,
        "bank_cases_used": {
            name: used_counts[name] for name in CALIBRATION_ALLOWED_SPLITS
        },
        "bank_cases_excluded": {
            split: excluded_counts[split] for split in sorted(excluded_counts)
        },
        "corpus": {
            "profiles": corpus["profiles"],
            "content_sha256": corpus["profiles_sha256"],
            "data_date": corpus["data_date"],
        },
        "criterion": copy.deepcopy(criterion),
        "baseline_candidate": baseline_id,
        "candidates": [
            entries[candidate["id"]] for candidate in grid["candidates"]
        ],
        "selection": {
            "selected_candidate": selected_id,
            "selected_is_baseline": selected_id == baseline_id,
            "calibration_ranked": list(ranked_ids),
            "validation_evaluated": list(validation_ids),
            "validation_confirmed": list(confirmed_ids),
            "reason": selection_reason,
        },
        "determinism": {
            "checked": determinism_checked,
            "identical": True,
        },
    }
    scan_errors = features.scan_forbidden_content(report, contract_config)
    if scan_errors:
        raise EvaluationError(
            "informe de calibración con contenido prohibido: " + "; ".join(scan_errors)
        )
    return report


def calibration_report_bytes(report: Mapping[str, Any]) -> bytes:
    """Canonical UTF-8 JSON bytes of a calibration report (byte-reproducible)."""
    try:
        return contract.canonical_json_bytes(report)
    except (TypeError, ValueError):
        raise EvaluationError(
            "el informe de calibración no es serializable como JSON canónico"
        ) from None
