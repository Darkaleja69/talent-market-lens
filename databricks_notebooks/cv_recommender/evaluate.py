"""Offline evaluation for the CV recommender (spec 017, T-05).

Pure standard library and offline. The module defines the versioned threshold
configuration, pure retrieval metric primitives, the deterministic skill
holdout generator, the synthetic-bank loader/validator and a bounded,
documented scoring path over the public artifact (BM25 + skill/role cosine
embeddings). It is deliberately smaller than the T-09 retrieval/ranking core:
no reranking, metadata filters, salary range or report formatting live here.
Core evaluation receives in-memory objects and an explicit taxonomy; only the
``load_*`` helpers touch disk, and nothing requires ``numpy``.
"""
from __future__ import annotations

import copy
import functools
import math
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from cv_recommender import contract, features, schema
from cv_recommender.extract import extract_cv
from cv_recommender.taxonomy import Taxonomy

THRESHOLDS_VERSION = "thresholds_v1"
THRESHOLDS_CONFIG_FILENAME = "thresholds_v1.json"
CONFIG_DIR = Path(__file__).resolve().parent / "config"

BANK_MANIFEST_FILENAME = "manifest.json"
BANK_VERSION = "synthetic_cvs_v1"
BANK_KINDS = ("signal", "ood", "no_signal")
BANK_LANGUAGES = ("es", "en")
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
KNOWN_ROLES = (
    "Analytics Engineer",
    "Data (Other)",
    "Data Analyst & BI",
    "Data Engineer",
    "Data Scientist",
    "Machine Learning & AI",
    "Other",
)
_BANK_FILE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*\.txt$")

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


def _validate_baseline(value: Any, prefix: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in _BASELINE_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in _BASELINE_KEYS:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if "bank_version" in value:
        errors.extend(schema.check_string(value["bank_version"], f"{prefix}.bank_version"))
    if "model_version" in value:
        model_version = value["model_version"]
        if not isinstance(model_version, str) or not schema.MODEL_VERSION_RE.match(model_version):
            errors.append(f"{prefix}.model_version: formato esperado vYYYYMMDD-xxxxxxxx")
    if "metrics" in value:
        errors.extend(_validate_baseline_metrics(value["metrics"], f"{prefix}.metrics"))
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
        if not isinstance(version, str) or version != THRESHOLDS_VERSION:
            errors.append(
                f"{source}.thresholds_version: versión no soportada "
                f"(se espera '{THRESHOLDS_VERSION}')"
            )
    if "metric_bounds" in payload:
        errors.extend(_validate_metric_bounds(payload["metric_bounds"], f"{source}.metric_bounds"))
    if "baseline" in payload:
        errors.extend(_validate_baseline(payload["baseline"], f"{source}.baseline"))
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


def load_thresholds_config(config_dir: Path | str | None = None) -> dict:
    """Load and validate ``thresholds_v1.json`` using strict JSON parsing."""
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / THRESHOLDS_CONFIG_FILENAME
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
    return payload


@functools.lru_cache(maxsize=1)
def _bundled_thresholds_config() -> dict:
    return load_thresholds_config(CONFIG_DIR)


def get_default_thresholds_config() -> dict:
    """Return an independent copy of the bundled thresholds configuration."""
    return copy.deepcopy(_bundled_thresholds_config())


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


@dataclass(frozen=True)
class SyntheticBank:
    """Versioned synthetic CV bank loaded from its manifest."""

    bank_version: str
    holdout_seed: int
    cases: tuple[BankCase, ...]


def _validate_case(item: Any, prefix: str) -> list[str]:
    if not isinstance(item, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in BANK_CASE_REQUIRED:
        if key not in item:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in item:
        if key not in BANK_CASE_REQUIRED:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if "case_id" in item:
        errors.extend(schema.check_single_line(item["case_id"], f"{prefix}.case_id"))
    if "file" in item:
        file_name = item["file"]
        if not isinstance(file_name, str) or not _BANK_FILE_RE.match(file_name):
            errors.append(
                f"{prefix}.file: debe ser un nombre relativo seguro '<nombre>.txt'"
            )
    if "language" in item and item["language"] not in BANK_LANGUAGES:
        errors.append(f"{prefix}.language: debe ser 'es' o 'en'")
    kind = item.get("kind")
    if "kind" in item and kind not in BANK_KINDS:
        errors.append(f"{prefix}.kind: debe ser signal, ood o no_signal")
    if "expect_abstention" in item:
        if not isinstance(item["expect_abstention"], bool):
            errors.append(f"{prefix}.expect_abstention: debe ser booleano")
        elif kind == "signal" and item["expect_abstention"] is not False:
            errors.append(
                f"{prefix}.expect_abstention: regla incoherente, signal no debe abstenerse"
            )
        elif kind in ("ood", "no_signal") and item["expect_abstention"] is not True:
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
    for key in ("bank_version", "holdout_seed", "cases"):
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in ("bank_version", "holdout_seed", "cases"):
            errors.append(f"{source}.{key}: campo no permitido")
    if "bank_version" in payload:
        errors.extend(schema.check_single_line(payload["bank_version"], f"{source}.bank_version"))
    if "holdout_seed" in payload:
        seed = payload["holdout_seed"]
        if not schema.is_int(seed) or seed < 0:
            errors.append(f"{source}.holdout_seed: debe ser un entero >= 0")
    cases = payload.get("cases")
    if "cases" in payload:
        if not isinstance(cases, list) or not cases:
            errors.append(f"{source}.cases: debe ser una lista no vacía")
        else:
            seen_ids: set[str] = set()
            seen_files: set[str] = set()
            for index, item in enumerate(cases):
                prefix = f"{source}.cases[{index}]"
                errors.extend(_validate_case(item, prefix))
                if not isinstance(item, dict):
                    continue
                case_id = item.get("case_id")
                if isinstance(case_id, str):
                    if case_id in seen_ids:
                        errors.append(f"{prefix}.case_id: identificador duplicado")
                    seen_ids.add(case_id)
                file_name = item.get("file")
                if isinstance(file_name, str):
                    if file_name in seen_files:
                        errors.append(f"{prefix}.file: fichero duplicado")
                    seen_files.add(file_name)
    return errors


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
    cases: list[BankCase] = []
    for item in payload["cases"]:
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
        cases.append(
            BankCase(
                case_id=item["case_id"],
                file=file_name,
                language=item["language"],
                kind=item["kind"],
                expected_role=item["expected_role"],
                expected_skills=tuple(item["expected_skills"]),
                expected_country=item["expected_country"],
                expect_abstention=item["expect_abstention"],
                text=cv_text,
            )
        )
    return SyntheticBank(
        bank_version=payload["bank_version"],
        holdout_seed=payload["holdout_seed"],
        cases=tuple(cases),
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


# --- Deterministic skill holdout generator --------------------------------
def generate_skill_holdout(
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy,
    seed: int,
) -> list[dict]:
    """Generate deterministic hidden-skill queries from an offer corpus.

    Offers are processed sorted by ``job_id`` with a local
    ``random.Random(seed)`` (never the process ``hash()`` or global RNG). For
    each offer with at least two catalogued skills, ``max(1, n // 3)`` skills
    are hidden; hidden and query skills are returned in taxonomy order. The
    expectation is that the origin offer is retrieved for its remaining skills.
    """
    if not schema.is_int(seed) or seed < 0:
        raise EvaluationError("seed debe ser un entero >= 0")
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
        skills = sorted(set(profile.skills), key=order.__getitem__)
        if len(skills) < 2:
            continue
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


# --- Artifact model context and bounded scoring ----------------------------
@dataclass(frozen=True)
class _ModelContext:
    profiles: tuple[schema.OfferProfile, ...]
    tokens_by_job: dict[str, list[str]]
    skill_names: tuple[str, ...]
    skill_index: dict[str, int]
    skill_vectors: tuple[tuple[float, ...], ...]
    role_vocab: tuple[str, ...]
    offer_vectors: dict[str, tuple[float, ...]]
    bm25_stats: Mapping[str, Any]
    idf_keys: frozenset[str]
    bm25_weight: float
    vector_weight: float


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


def _centroid(vectors: Sequence[Sequence[float]]) -> tuple[float, ...] | None:
    if not vectors:
        return None
    dim = len(vectors[0])
    sums = [0.0] * dim
    for vector in vectors:
        for index, value in enumerate(vector):
            sums[index] += value
    count = float(len(vectors))
    return tuple(total / count for total in sums)


def _cosine(left: Sequence[float] | None, right: Sequence[float] | None) -> float:
    if left is None or right is None:
        return 0.0
    dot = 0.0
    left_norm = 0.0
    right_norm = 0.0
    for a, b in zip(left, right):
        dot += a * b
        left_norm += a * a
        right_norm += b * b
    if left_norm <= 0.0 or right_norm <= 0.0:
        return 0.0
    value = dot / (math.sqrt(left_norm) * math.sqrt(right_norm))
    if value > 1.0:
        value = 1.0
    elif value < -1.0:
        value = -1.0
    return value


def _normalize_vectors(
    rows: Any, expected_count: int, dim: int, label: str
) -> tuple[tuple[float, ...], ...]:
    if not isinstance(rows, list):
        raise EvaluationError(f"artefacto inválido: {label} debe ser una lista de vectores")
    if len(rows) != expected_count:
        raise EvaluationError(
            f"artefacto inválido: {label} debe tener {expected_count} vectores"
        )
    result: list[tuple[float, ...]] = []
    for row_index, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != dim:
            raise EvaluationError(
                f"artefacto inválido: {label}[{row_index}] debe tener dimensión {dim}"
            )
        values: list[float] = []
        for component_index, value in enumerate(row):
            if not schema.is_number(value):
                raise EvaluationError(
                    f"artefacto inválido: {label}[{row_index}][{component_index}] "
                    "debe ser un número finito"
                )
            values.append(float(value))
        result.append(tuple(values))
    return tuple(result)


def _build_model_context(artifact: Mapping[str, Any], taxonomy: Taxonomy) -> _ModelContext:
    if not isinstance(artifact, Mapping):
        raise EvaluationError("artefacto inválido: debe ser un objeto JSON")
    if not isinstance(taxonomy, Taxonomy):
        raise EvaluationError("taxonomy debe ser una instancia de Taxonomy")
    model = artifact.get("model")
    if not isinstance(model, Mapping):
        raise EvaluationError("artefacto inválido: falta model")
    if artifact.get("taxonomy_version") != taxonomy.taxonomy_version:
        raise EvaluationError(
            "artefacto incoherente: taxonomy_version no coincide con la taxonomía"
        )
    profiles = offer_profiles_from_artifact(artifact)
    skill_names, _ = _resolved_skill_vocab(model)
    skill_index = {name: index for index, name in enumerate(skill_names)}
    tokens_by_job: dict[str, list[str]] = {}
    for profile in profiles:
        try:
            tokens_by_job[profile.job_id] = features.offer_tokens(profile)
        except features.FeaturesError as exc:
            raise EvaluationError(f"artefacto inválido: {exc}") from None
    bm25 = model.get("bm25")
    if not isinstance(bm25, Mapping):
        raise EvaluationError("artefacto inválido: model.bm25 debe ser un objeto")
    for key in ("idf", "avg_len", "k1", "b"):
        if key not in bm25:
            raise EvaluationError(f"artefacto inválido: model.bm25.{key} es obligatorio")
    idf = bm25.get("idf")
    if not isinstance(idf, Mapping):
        raise EvaluationError("artefacto inválido: model.bm25.idf debe ser un objeto")
    for token, value in idf.items():
        if not isinstance(token, str) or not token:
            raise EvaluationError("artefacto inválido: model.bm25.idf contiene un token inválido")
        if not schema.is_number(value):
            raise EvaluationError(
                f"artefacto inválido: model.bm25.idf.{token} debe ser un número finito"
            )
    avg_len = bm25.get("avg_len")
    k1 = bm25.get("k1")
    b_value = bm25.get("b")
    if not schema.is_number(avg_len) or avg_len <= 0:
        raise EvaluationError("artefacto inválido: model.bm25.avg_len debe ser > 0")
    if not schema.is_number(k1) or k1 <= 0:
        raise EvaluationError("artefacto inválido: model.bm25.k1 debe ser > 0")
    if not schema.is_number(b_value) or b_value < 0 or b_value > 1:
        raise EvaluationError("artefacto inválido: model.bm25.b debe estar entre 0 y 1")
    embeddings = model.get("embeddings")
    if not isinstance(embeddings, Mapping):
        raise EvaluationError("artefacto inválido: model.embeddings debe ser un objeto")
    dim = artifact.get("embedding_dim")
    if not schema.is_int(dim) or dim <= 0:
        raise EvaluationError("artefacto inválido: embedding_dim debe ser un entero > 0")
    skill_vectors = _normalize_vectors(
        embeddings.get("skill"), len(skill_names), dim, "model.embeddings.skill"
    )
    role_vocab_raw = model.get("role_vocab")
    if not isinstance(role_vocab_raw, list) or not role_vocab_raw:
        raise EvaluationError("artefacto inválido: model.role_vocab debe ser una lista no vacía")
    role_vocab = tuple(role_vocab_raw)
    for role_index, role in enumerate(role_vocab):
        if not isinstance(role, str) or not role.strip():
            raise EvaluationError(
                f"artefacto inválido: model.role_vocab[{role_index}]"
            )
    if len(set(role_vocab)) != len(role_vocab):
        raise EvaluationError("artefacto inválido: model.role_vocab contiene duplicados")
    role_vectors = _normalize_vectors(
        embeddings.get("role"), len(role_vocab), dim, "model.embeddings.role"
    )
    role_index = {role: index for index, role in enumerate(role_vocab)}
    ranking_weights = model.get("ranking_weights")
    if not isinstance(ranking_weights, Mapping):
        raise EvaluationError("artefacto inválido: model.ranking_weights debe ser un objeto")
    weights: dict[str, float] = {}
    for key in ("bm25", "vector"):
        if key not in ranking_weights:
            raise EvaluationError(
                f"artefacto inválido: model.ranking_weights.{key} es obligatorio"
            )
        value = ranking_weights[key]
        if not schema.is_number(value) or value < 0:
            raise EvaluationError(
                f"artefacto inválido: model.ranking_weights.{key} debe ser un número >= 0"
            )
        weights[key] = float(value)
    if weights["bm25"] + weights["vector"] <= 0:
        raise EvaluationError(
            "artefacto inválido: los pesos bm25 y vector no pueden ser ambos 0"
        )
    offer_vectors: dict[str, tuple[float, ...]] = {}
    for profile in profiles:
        role_position = role_index.get(profile.role_category)
        if role_position is None:
            raise EvaluationError(
                "artefacto inválido: role_vocab no cubre role_category "
                f"de la oferta {profile.job_id}"
            )
        vectors = [skill_vectors[skill_index[skill]] for skill in profile.skills]
        vectors.append(role_vectors[role_position])
        centroid = _centroid(vectors)
        if centroid is None:
            raise EvaluationError(f"artefacto inválido: oferta sin vector {profile.job_id}")
        offer_vectors[profile.job_id] = centroid
    return _ModelContext(
        profiles=tuple(profiles),
        tokens_by_job=tokens_by_job,
        skill_names=tuple(skill_names),
        skill_index=skill_index,
        skill_vectors=skill_vectors,
        role_vocab=role_vocab,
        offer_vectors=offer_vectors,
        bm25_stats=bm25,
        idf_keys=frozenset(idf.keys()),
        bm25_weight=weights["bm25"],
        vector_weight=weights["vector"],
    )


def _normalize_query_skills(query_skills: Any) -> list[str]:
    skills = _validated_ids(query_skills, "query_skills")
    return list(dict.fromkeys(skills))


def _rank_with_context(context: _ModelContext, query_skills: Sequence[str]) -> list[dict]:
    skills = _normalize_query_skills(query_skills)
    query_vectors = [
        context.skill_vectors[context.skill_index[skill]]
        for skill in skills
        if skill in context.skill_index
    ]
    query_vector = _centroid(query_vectors)
    results: list[dict] = []
    for profile in context.profiles:
        job_id = profile.job_id
        bm25_raw = features.bm25_score(
            skills, context.tokens_by_job[job_id], context.bm25_stats
        )
        if not math.isfinite(bm25_raw):
            raise EvaluationError(f"puntuación BM25 no finita para la oferta {job_id}")
        bm25_component = (bm25_raw / (1.0 + bm25_raw)) if bm25_raw > 0.0 else 0.0
        cosine = _cosine(query_vector, context.offer_vectors[job_id])
        vector_component = cosine if cosine > 0.0 else 0.0
        score = context.bm25_weight * bm25_component + context.vector_weight * vector_component
        results.append(
            {
                "job_id": job_id,
                "score": _round(score, SCORE_DIGITS),
                "bm25_score": _round(bm25_raw, SCORE_DIGITS),
                "vector_similarity": _round(cosine, SCORE_DIGITS),
            }
        )
    results.sort(key=lambda item: (-item["score"], item["job_id"]))
    return results


def rank_offers(
    artifact: Mapping[str, Any],
    query_skills: Sequence[str],
    taxonomy: Taxonomy,
) -> list[dict]:
    """Bounded deterministic ranking over the artifact offer index.

    Score = ``ranking_weights.bm25 * bm25/(1+bm25) + ranking_weights.vector *
    max(0, cosine)`` where the BM25 document is rebuilt from ``offer_index``
    through ``features.offer_tokens`` and the cosine compares the query skill
    centroid against the offer skill+role centroid. Ties break by ``job_id``.
    """
    context = _build_model_context(artifact, taxonomy)
    return _rank_with_context(context, query_skills)


# --- Evaluation report -----------------------------------------------------
def build_report(
    *,
    artifact: Mapping[str, Any],
    bank_version: str,
    thresholds_version: str,
    metrics: Mapping[str, Any],
    thresholds: Mapping[str, Any] | None = None,
) -> dict:
    """Build and schema-validate the evaluation report dict."""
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
    errors = schema.validate_eval_report(report)
    if errors:
        raise EvaluationError("informe de evaluación inválido: " + "; ".join(errors))
    return report


def _evaluate_once(
    bank: SyntheticBank, artifact: Mapping[str, Any], taxonomy: Taxonomy
) -> dict:
    context = _build_model_context(artifact, taxonomy)
    case_records: list[dict] = []
    extracted_by_case: dict[str, tuple[str, ...]] = {}
    signal_cases: list[BankCase] = []
    for case in bank.cases:
        extraction = extract_cv(case.text, taxonomy)
        extracted = tuple(extraction.skill_names)
        if set(extracted) != set(case.expected_skills):
            raise EvaluationError(
                f"banco inválido: {case.case_id}: las skills extraídas no coinciden "
                "con expected_skills"
            )
        abstained = not extracted
        case_records.append(
            {
                "case_id": case.case_id,
                "kind": case.kind,
                "language": case.language,
                "expected_role": case.expected_role,
                "expected_country": case.expected_country,
                "expected_skills": list(case.expected_skills),
                "extracted_skills": list(extracted),
                "expect_abstention": case.expect_abstention,
                "abstained": abstained,
                "unknown_count": extraction.unknown_count,
                "candidate_count": extraction.candidate_count,
                "unknown_rate": _round(extraction.unknown_rate, REPORT_METRIC_DIGITS),
            }
        )
        extracted_by_case[case.case_id] = extracted
        if case.kind == "signal":
            signal_cases.append(case)

    raw_metrics: dict[str, list[float]] = {
        "recall_at_10": [],
        "precision_at_5": [],
        "mrr": [],
        "ndcg_at_10": [],
    }
    queries: list[dict] = []
    for case in signal_cases:
        skills = list(extracted_by_case[case.case_id])
        ranking = _rank_with_context(context, skills)
        ranked_ids = [entry["job_id"] for entry in ranking]
        relevance: dict[str, int] = {}
        for profile in context.profiles:
            if profile.role_category != case.expected_role:
                grade = 0
            elif (
                case.expected_country is not None
                and profile.country == case.expected_country
            ):
                grade = 2
            else:
                grade = 1
            if grade > 0:
                relevance[profile.job_id] = grade
        if not relevance:
            raise EvaluationError(
                f"banco inválido: {case.case_id}: no hay ofertas relevantes "
                "para el rol esperado"
            )
        relevant_ids = set(relevance)
        query_metrics = {
            "recall_at_10": recall_at_k(ranked_ids, relevant_ids, RECALL_K),
            "precision_at_5": precision_at_k(ranked_ids, relevant_ids, PRECISION_K),
            "mrr": reciprocal_rank(ranked_ids, relevant_ids),
            "ndcg_at_10": ndcg_at_k(ranked_ids, relevance, NDCG_K),
        }
        for name, value in query_metrics.items():
            raw_metrics[name].append(value)
        queries.append(
            {
                "query_id": f"case:{case.case_id}",
                "source": "bank",
                "skills": skills,
                "ranked_job_ids": ranked_ids,
                "relevant_job_ids": sorted(relevant_ids),
                "relevance_grades": {job_id: relevance[job_id] for job_id in sorted(relevance)},
                "metrics": {
                    name: _round(value, REPORT_METRIC_DIGITS)
                    for name, value in query_metrics.items()
                },
            }
        )

    holdout_queries = generate_skill_holdout(
        context.profiles, taxonomy, bank.holdout_seed
    )
    profile_by_job = {profile.job_id: profile for profile in context.profiles}
    holdout_records: list[dict] = []
    raw_recoveries: list[float] = []
    for holdout in holdout_queries:
        origin = holdout["job_id"]
        skills = list(holdout["query_skills"])
        hidden = list(holdout["hidden_skills"])
        ranking = _rank_with_context(context, skills)
        ranked_ids = [entry["job_id"] for entry in ranking]
        relevance = {origin: 1}
        query_metrics = {
            "recall_at_10": recall_at_k(ranked_ids, {origin}, RECALL_K),
            "precision_at_5": precision_at_k(ranked_ids, {origin}, PRECISION_K),
            "mrr": reciprocal_rank(ranked_ids, {origin}),
            "ndcg_at_10": ndcg_at_k(ranked_ids, relevance, NDCG_K),
        }
        for name, value in query_metrics.items():
            raw_metrics[name].append(value)
        top_skills: set[str] = set()
        for job_id in ranked_ids[:PRECISION_K]:
            top_skills.update(profile_by_job[job_id].skills)
        recovered = (
            sum(1 for skill in hidden if skill in top_skills) / len(hidden)
            if hidden
            else 0.0
        )
        raw_recoveries.append(recovered)
        origin_rank = ranked_ids.index(origin) + 1
        queries.append(
            {
                "query_id": f"holdout:{origin}",
                "source": "holdout",
                "skills": skills,
                "ranked_job_ids": ranked_ids,
                "relevant_job_ids": [origin],
                "relevance_grades": relevance,
                "metrics": {
                    name: _round(value, REPORT_METRIC_DIGITS)
                    for name, value in query_metrics.items()
                },
            }
        )
        holdout_records.append(
            {
                "job_id": origin,
                "query_skills": skills,
                "hidden_skills": hidden,
                "origin_rank": origin_rank,
                "hidden_skill_recovery_at_5": _round(recovered, REPORT_METRIC_DIGITS),
            }
        )
    if not queries:
        raise EvaluationError("banco inválido: no hay consultas de recuperación")

    aggregate = {
        name: _round(sum(values) / len(values), REPORT_METRIC_DIGITS)
        for name, values in raw_metrics.items()
    }
    indexable = {name for name in context.skill_names if name in context.idf_keys}
    total_query_skills = 0
    covered_skills = 0
    for query in queries:
        total_query_skills += len(query["skills"])
        covered_skills += sum(1 for skill in query["skills"] if skill in indexable)
    skill_coverage = (
        _round(covered_skills / total_query_skills, REPORT_METRIC_DIGITS)
        if total_query_skills
        else 0.0
    )
    unknown_total = sum(record["unknown_count"] for record in case_records)
    candidate_total = sum(record["candidate_count"] for record in case_records)
    unknown_rate = (
        _round(unknown_total / candidate_total, REPORT_METRIC_DIGITS)
        if candidate_total
        else 0.0
    )
    total_cases = len(case_records)
    correct_abstentions = sum(
        1 for record in case_records if record["abstained"] == record["expect_abstention"]
    )
    abstained_total = sum(1 for record in case_records if record["abstained"])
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
    details = {
        "bank_version": bank.bank_version,
        "cases_total": total_cases,
        "cases_signal": len(signal_cases),
        "cases_ood": sum(1 for record in case_records if record["kind"] == "ood"),
        "cases_no_signal": sum(
            1 for record in case_records if record["kind"] == "no_signal"
        ),
        "holdout_seed": bank.holdout_seed,
        "signal_queries": len(signal_cases),
        "holdout_queries": len(holdout_records),
        "retrieval_queries": len(queries),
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
            "covered": covered_skills,
            "total": total_query_skills,
            "indexable_skills": len(indexable),
        },
        "cases": case_records,
        "queries": queries,
        "holdout": {
            "seed": bank.holdout_seed,
            "origin_top_1": sum(1 for record in holdout_records if record["origin_rank"] == 1),
            "origin_in_top_10": sum(
                1 for record in holdout_records if record["origin_rank"] <= RECALL_K
            ),
            "hidden_skill_recovery_at_5": (
                _round(sum(raw_recoveries) / len(raw_recoveries), REPORT_METRIC_DIGITS)
                if raw_recoveries
                else 0.0
            ),
            "queries": holdout_records,
        },
    }
    return {"metrics": metrics, "details": details}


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
) -> EvaluationOutcome:
    """Evaluate a synthetic bank against an in-memory artifact.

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
    first = _evaluate_once(bank, artifact, taxonomy)
    second = _evaluate_once(bank, artifact, taxonomy)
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
    )
    details = first["details"]
    details["determinism"] = {"runs": 2, "identical": bool(deterministic)}
    return EvaluationOutcome(report=report, details=details)


def evaluate(
    bank: SyntheticBank,
    artifact: Mapping[str, Any],
    taxonomy: Taxonomy,
    thresholds: Mapping[str, Any] | None = None,
) -> dict:
    """Return only the schema-validated evaluation report dict."""
    return evaluate_bank(bank, artifact, taxonomy, thresholds).report
