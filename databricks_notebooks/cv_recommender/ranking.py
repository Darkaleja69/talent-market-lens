"""Traceable deterministic reranking for the CV recommender (spec 017, T-09).

Pure standard library and offline. Consumes a ``retrieval.RetrievalResult`` and
turns ranked candidates into schema-valid recommendations. Every weight and
parameter comes from the versioned rerank configuration (``rerank_v2.json`` by
default since T-17; ``rerank_v1.json`` stays selectable for rollback); components
are bounded to ``[0, 1]`` and combined as a weighted sum whose per-component
contributions are exposed in ``score_breakdown``. Skill evidence is traced to
the canonical CV skill name, the offer field and a deterministic position
reference ``"<skill> @ cv[start:end]"`` (no CV free text is ever copied); CV
evidence spans (start/end offsets) are preserved separately so the closed
recommendation schema is respected. ``as_of`` is an explicit injectable
reference date for freshness; precedence is explicit ``as_of``, then explicit
``data_date``, then ``artifact.data_date``; the clock is never read. ``numpy``
is optional and lazily imported only to compute role cosines; both backends
round components/contributions identically.
"""
from __future__ import annotations

import copy
import datetime as dt
import functools
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from cv_recommender import contract, features, retrieval, salary, schema

# Since T-17 the default rerank config is v2 (selected by T-15 calibration).
RERANK_VERSION = "rerank_v2"
# Versioned rerank configs supported by the loaders; v1 stays selectable.
RERANK_VERSIONS = ("rerank_v1", "rerank_v2")
RERANK_CONFIG_FILENAME = RERANK_VERSION + ".json"
# Operational parity with the public page (docs/recommender/engine_config.js):
# an artifact ranking_version selects its rerank config deterministically.
RANKING_VERSION_RERANK = {
    "ranking_v1": "rerank_v1",
    "ranking_v2": "rerank_v2",
}
CONFIG_DIR = Path(__file__).resolve().parent / "config"
SCORE_DIGITS = 6
EVIDENCE_REFERENCE_MAX_LENGTH = 120
_WEIGHT_KEYS = (
    "hybrid",
    "skills_matched",
    "skills_missing",
    "role",
    "seniority",
    "location",
    "salary",
    "freshness",
)
_ROOT_KEYS = (
    "rerank_version",
    "weights",
    "top_k",
    "neutral_component",
    "freshness_half_life_days",
    "seniority_bands",
)
_BAND_KEYS = ("label", "min_years", "max_years")


class RankingError(ValueError):
    """Readable ranking/configuration error (user-facing message in Spanish)."""


# --- Rerank configuration --------------------------------------------------
def _validate_weights(value: Any, prefix: str) -> list[str]:
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in _WEIGHT_KEYS:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in _WEIGHT_KEYS:
            errors.append(f"{prefix}.{key}: campo no permitido")
    positive_total = 0.0
    for key in _WEIGHT_KEYS:
        if key not in value:
            continue
        weight = value[key]
        if not schema.is_number(weight):
            errors.append(f"{prefix}.{key}: debe ser un número finito")
            continue
        numeric = float(weight)
        if key == "skills_missing":
            if numeric > 0:
                errors.append(f"{prefix}.skills_missing: debe ser <= 0")
        else:
            if numeric < 0:
                errors.append(f"{prefix}.{key}: debe ser >= 0")
            else:
                positive_total += numeric
    if positive_total <= 0:
        errors.append(f"{prefix}: al menos un peso positivo debe ser > 0")
    return errors


def _validate_bands(value: Any, prefix: str) -> list[str]:
    if not isinstance(value, list) or not value:
        return [f"{prefix}: debe ser una lista no vacía"]
    errors: list[str] = []
    labels: set[str] = set()
    previous_max: float | None = None
    for index, band in enumerate(value):
        band_path = f"{prefix}[{index}]"
        if not isinstance(band, dict):
            errors.append(f"{band_path}: debe ser un objeto JSON")
            previous_max = None
            continue
        for key in _BAND_KEYS:
            if key not in band:
                errors.append(f"{band_path}.{key}: campo obligatorio ausente")
        for key in band:
            if key not in _BAND_KEYS:
                errors.append(f"{band_path}.{key}: campo no permitido")
        label = band.get("label")
        if not isinstance(label, str) or not label.strip():
            errors.append(f"{band_path}.label: debe ser texto no vacío")
        elif "\n" in label or "\r" in label:
            errors.append(f"{band_path}.label: no puede tener saltos de línea")
        elif label in labels:
            errors.append(f"{band_path}.label: etiqueta duplicada")
        else:
            labels.add(label)
        low = band.get("min_years")
        high = band.get("max_years")
        low_ok = schema.is_number(low) and low >= 0
        if not low_ok:
            errors.append(f"{band_path}.min_years: debe ser un número finito >= 0")
        high_ok = high is None or (schema.is_number(high) and schema.is_number(low) and high > low)
        if not high_ok:
            errors.append(f"{band_path}.max_years: debe ser null o un número mayor que min_years")
        if index == 0:
            if low_ok and float(low) != 0.0:
                errors.append(f"{band_path}.min_years: la primera banda debe empezar en 0")
        elif previous_max is None or not low_ok or float(low) != previous_max:
            errors.append(
                f"{band_path}.min_years: debe coincidir con el max_years de la banda anterior"
            )
        if index == len(value) - 1:
            if high is not None:
                errors.append(f"{band_path}.max_years: la última banda debe ser abierta (null)")
            previous_max = None
        else:
            if high is None and "max_years" in band:
                errors.append(f"{band_path}.max_years: solo la última banda puede ser null")
                previous_max = None
            elif high_ok and schema.is_number(high):
                previous_max = float(high)
            else:
                previous_max = None
    return errors


def validate_rerank_config(
    payload: Any, source: str = RERANK_CONFIG_FILENAME
) -> list[str]:
    """Validate the versioned reranking configuration and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    for key in _ROOT_KEYS:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in _ROOT_KEYS:
            errors.append(f"{source}.{key}: campo no permitido")
    if "rerank_version" in payload and payload["rerank_version"] not in RERANK_VERSIONS:
        errors.append(
            f"{source}.rerank_version: debe ser uno de {', '.join(RERANK_VERSIONS)}"
        )
    if "weights" in payload:
        errors.extend(_validate_weights(payload["weights"], f"{source}.weights"))
    if "top_k" in payload:
        top_k = payload["top_k"]
        if not schema.is_int(top_k) or top_k < 1:
            errors.append(f"{source}.top_k: debe ser un entero >= 1")
    if "neutral_component" in payload:
        neutral = payload["neutral_component"]
        if not schema.is_number(neutral) or neutral < 0 or neutral > 1:
            errors.append(f"{source}.neutral_component: debe ser un número entre 0 y 1")
    if "freshness_half_life_days" in payload:
        half_life = payload["freshness_half_life_days"]
        if not schema.is_number(half_life) or half_life <= 0:
            errors.append(
                f"{source}.freshness_half_life_days: debe ser un número finito > 0"
            )
    if "seniority_bands" in payload:
        errors.extend(
            _validate_bands(payload["seniority_bands"], f"{source}.seniority_bands")
        )
    return errors


def load_rerank_config(
    config_dir: Path | str | None = None, rerank_version: str = RERANK_VERSION
) -> dict:
    """Load and validate a versioned rerank config using strict JSON parsing.

    The default is ``rerank_v2.json``; ``rerank_v1.json`` stays selectable for
    rollback and legacy fixtures. The file must declare its own version.
    """
    if rerank_version not in RERANK_VERSIONS:
        raise RankingError(
            "rerank_version no soportada: usa " + " o ".join(RERANK_VERSIONS)
        )
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / f"{rerank_version}.json"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise RankingError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise RankingError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_rerank_config(payload, path.name)
    if errors:
        raise RankingError("; ".join(errors))
    if payload["rerank_version"] != rerank_version:
        raise RankingError(
            f"{path.name}.rerank_version: el fichero declara "
            f"'{payload['rerank_version']}' y se esperaba '{rerank_version}'"
        )
    return payload


@functools.lru_cache(maxsize=len(RERANK_VERSIONS))
def _bundled_rerank_config(rerank_version: str = RERANK_VERSION) -> dict:
    return load_rerank_config(CONFIG_DIR, rerank_version)


def get_default_rerank_config() -> dict:
    """Return an independent copy of the bundled default (v2) rerank config."""
    return copy.deepcopy(_bundled_rerank_config(RERANK_VERSION))


def get_rerank_config(rerank_version: str = RERANK_VERSION) -> dict:
    """Return an independent copy of the bundled rerank config for a version."""
    if rerank_version not in RERANK_VERSIONS:
        raise RankingError(
            "rerank_version no soportada: usa " + " o ".join(RERANK_VERSIONS)
        )
    return copy.deepcopy(_bundled_rerank_config(rerank_version))


def resolve_rerank_config(config: Mapping[str, Any] | None = None) -> dict:
    """Validate an explicit reranking config or return the bundled default copy."""
    if config is None:
        return get_default_rerank_config()
    if not isinstance(config, Mapping):
        raise RankingError("configuración de reranking inválida: debe ser un objeto JSON")
    payload = dict(config)
    errors = validate_rerank_config(payload)
    if errors:
        raise RankingError("; ".join(errors))
    return payload


def rerank_config_for_ranking_version(
    ranking_version: Any, config_dir: Path | str | None = None
) -> dict:
    """Return the rerank config paired with an artifact ``ranking_version``.

    Mirrors the public page selection table (``ranking_v1`` -> ``rerank_v1``,
    ``ranking_v2`` -> ``rerank_v2``). A missing metadata value falls back to the
    bundled default; an unknown version is rejected.
    """
    if ranking_version is None:
        if config_dir is not None:
            return load_rerank_config(config_dir)
        return get_default_rerank_config()
    if not isinstance(ranking_version, str) or not ranking_version.strip():
        raise RankingError("ranking_version inválida: debe ser texto no vacío")
    selected = RANKING_VERSION_RERANK.get(ranking_version.strip())
    if selected is None:
        raise RankingError(
            f"ranking_version no soportada por el motor: {ranking_version!r}"
        )
    if config_dir is not None:
        return load_rerank_config(config_dir, selected)
    return get_rerank_config(selected)


# --- Metadata, dates and evidence -----------------------------------------
def _resolve_metadata(
    artifact: Mapping[str, Any],
    model_version: str | None,
    data_date: str | None,
) -> tuple[str, str, str | None]:
    _, meta = retrieval.resolve_artifact(artifact)
    resolved_version = model_version if model_version is not None else meta.get("model_version")
    errors = schema.check_string(resolved_version, "model_version")
    if errors:
        raise RankingError("metadatos inválidos: " + "; ".join(errors))
    resolved_date = data_date if data_date is not None else meta.get("data_date")
    errors = schema.check_date(resolved_date, "data_date")
    if errors:
        raise RankingError("metadatos inválidos: " + "; ".join(errors))
    ranking_version = meta.get("ranking_version")
    if ranking_version is not None:
        if not isinstance(ranking_version, str) or not ranking_version.strip():
            raise RankingError(
                "metadatos inválidos: ranking_version debe ser texto no vacío"
            )
    return resolved_version, resolved_date, ranking_version


def _resolve_as_of(as_of: dt.date | str | None, fallback: Any) -> dt.date:
    candidate: Any = as_of if as_of is not None else fallback
    if candidate is None:
        raise RankingError("as_of requerido: no hay fecha de referencia disponible")
    if isinstance(candidate, dt.datetime):
        return candidate.date()
    if isinstance(candidate, dt.date):
        return candidate
    if isinstance(candidate, str):
        errors = schema.check_date(candidate, "as_of")
        if errors:
            raise RankingError("as_of inválido: " + "; ".join(errors))
        return dt.date.fromisoformat(candidate)
    raise RankingError("as_of inválido: debe ser una fecha YYYY-MM-DD")


def _evidence_reference(
    skill: str, entries: Sequence[tuple[int, int, int]]
) -> str | None:
    """Deterministic CV position reference without any CV free text."""
    if not entries:
        return None
    start, end, _index = entries[0]
    reference = f"{skill} @ cv[{start}:{end}]"
    if "\n" in reference or "\r" in reference:
        return None
    if len(reference) > EVIDENCE_REFERENCE_MAX_LENGTH:
        return None
    return reference


# --- Scoring helpers -------------------------------------------------------
def _round_score(value: float, label: str = "puntuación") -> float:
    if not schema.is_number(value):
        raise RankingError(f"{label} no finita durante el ranking")
    rounded = round(float(value), SCORE_DIGITS)
    return 0.0 if rounded == 0 else rounded


def _component(value: float) -> float:
    numeric = float(value)
    if numeric < 0.0:
        numeric = 0.0
    elif numeric > 1.0:
        numeric = 1.0
    return _round_score(numeric, "componente")


def _band_label_for_years(bands: Sequence[Mapping[str, Any]], years: float) -> str | None:
    for band in bands:
        low = float(band["min_years"])
        high = band.get("max_years")
        if years >= low and (high is None or years < float(high)):
            return band["label"]
    return None


def _seniority_component(
    cfg: Mapping[str, Any],
    cv: schema.CvQuery,
    profile: schema.OfferProfile,
    neutral: float,
) -> float:
    preferences = cv.preferences or {}
    preferred = preferences.get("seniority")
    target: str | None = None
    if isinstance(preferred, str) and preferred.strip():
        target = preferred.strip()
    elif cv.years_experience is not None:
        target = _band_label_for_years(cfg["seniority_bands"], float(cv.years_experience))
    if target is None:
        return neutral
    offer_seniority = profile.seniority
    if not isinstance(offer_seniority, str) or not offer_seniority.strip():
        return 0.0
    offer_seniority = offer_seniority.strip()
    if offer_seniority == target:
        return 1.0
    labels = {
        band["label"]: index for index, band in enumerate(cfg["seniority_bands"])
    }
    if target in labels and offer_seniority in labels:
        if abs(labels[target] - labels[offer_seniority]) == 1:
            return 0.5
    return 0.0


def _location_component(
    cv: schema.CvQuery,
    profile: schema.OfferProfile,
    neutral: float,
) -> float:
    preferences = cv.preferences or {}
    active: list[tuple[Any, str]] = []
    for key in ("country", "work_mode"):
        preferred = preferences.get(key)
        if isinstance(preferred, str) and preferred.strip():
            active.append((getattr(profile, key), preferred.strip()))
    if not active:
        return neutral
    matches = 0
    for value, preferred in active:
        if isinstance(value, str) and value.strip() == preferred:
            matches += 1
    return float(matches) / float(len(active))


def _salary_component(
    cv: schema.CvQuery,
    profile: schema.OfferProfile,
    neutral: float,
) -> float:
    preferences = cv.preferences or {}
    minimum = preferences.get("min_salary_eur")
    if minimum is None or not schema.is_number(minimum):
        return neutral
    if not features._salary_usable(profile):
        return neutral
    effective = (
        profile.salary_max_eur
        if profile.salary_max_eur is not None
        else profile.salary_min_eur
    )
    if not schema.is_number(effective):
        return neutral
    if float(minimum) <= 0.0:
        return 1.0
    value = float(effective) / float(minimum)
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _freshness_component(
    profile: schema.OfferProfile,
    as_of: dt.date,
    half_life_days: float,
    neutral: float,
) -> float:
    posted = profile.posted_date
    if not isinstance(posted, str):
        return neutral
    try:
        posted_date = dt.date.fromisoformat(posted)
    except ValueError:
        return neutral
    age_days = (as_of - posted_date).days
    if age_days < 0:
        age_days = 0
    value = math.pow(2.0, -float(age_days) / float(half_life_days))
    if value > 1.0:
        return 1.0
    return value


def _role_cosines_pure(
    query_vector: Sequence[float] | None,
    role_vectors: Sequence[Sequence[float] | None],
) -> list[float]:
    results: list[float] = []
    for vector in role_vectors:
        results.append(retrieval.cosine_similarity(query_vector, vector))
    return results


def _role_cosines_numpy(
    np_mod: Any,
    query_vector: Sequence[float] | None,
    role_vectors: Sequence[Sequence[float] | None],
) -> list[float]:
    results = [0.0] * len(role_vectors)
    if query_vector is None:
        return results
    valid_indices: list[int] = []
    valid_rows: list[Sequence[float]] = []
    for index, vector in enumerate(role_vectors):
        if vector is not None:
            valid_indices.append(index)
            valid_rows.append(vector)
    if not valid_rows:
        return results
    query = np_mod.asarray(query_vector, dtype="float64")
    query_norm = float(np_mod.sqrt(np_mod.dot(query, query)))
    if query_norm <= 0.0:
        return results
    matrix = np_mod.asarray(valid_rows, dtype="float64")
    dots = matrix @ query
    row_norms = np_mod.sqrt(np_mod.sum(matrix * matrix, axis=1))
    for row_index, output_index in enumerate(valid_indices):
        row_norm = float(row_norms[row_index])
        if row_norm <= 0.0:
            continue
        value = float(dots[row_index]) / (query_norm * row_norm)
        if value > 1.0:
            value = 1.0
        elif value < -1.0:
            value = -1.0
        results[output_index] = value
    return results


# --- Ranking result --------------------------------------------------------
@dataclass(frozen=True)
class RankingResult:
    """Deterministic reranking output (recommendations + traceability metadata)."""

    model_version: str
    data_date: str
    ranking_version: str | None
    retrieval_version: str
    rerank_version: str
    salary_version: str
    top_k: int
    abstained: bool
    abstention_reason: str | None
    recommendations: tuple[dict, ...]
    cv_skill_spans: tuple[dict, ...]

    def to_dict(self) -> dict:
        return {
            "model_version": self.model_version,
            "data_date": self.data_date,
            "ranking_version": self.ranking_version,
            "retrieval_version": self.retrieval_version,
            "rerank_version": self.rerank_version,
            "salary_version": self.salary_version,
            "top_k": self.top_k,
            "abstained": self.abstained,
            "abstention_reason": self.abstention_reason,
            "recommendations": [copy.deepcopy(item) for item in self.recommendations],
            "cv_skill_spans": [dict(item) for item in self.cv_skill_spans],
        }


def rerank(
    artifact: Mapping[str, Any],
    query: Any,
    retrieval_result: retrieval.RetrievalResult,
    *,
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile] | None = None,
    config: Mapping[str, Any] | None = None,
    salary_config: Mapping[str, Any] | None = None,
    top_k: int | None = None,
    as_of: dt.date | str | None = None,
    apply_urls: Mapping[str, str] | None = None,
    backend: str = "auto",
    model_version: str | None = None,
    data_date: str | None = None,
    salary_cache: Mapping[Any, Any] | None = None,
) -> RankingResult:
    """Rerank retrieval candidates with versioned weights and traceable evidence.

    Components (all bounded to ``[0, 1]`` before weighting): ``hybrid``
    (normalized retrieval fusion score), ``skills_matched`` (matched known CV
    skills / known CV skills), ``skills_missing`` (offer skills absent from the
    CV / offer skills, weighted with a negative weight), ``role`` (cosine
    between CV skill centroid and offer role embedding, ``max(0, cos)``),
    ``seniority`` (exact preference/band match = 1, adjacent band = 0.5, else 0),
    ``location`` (average exact match over active country/work-mode
    preferences), ``salary`` (``min(1, offer_salary / min_salary_eur)`` when a
    salary preference and usable offer salary exist) and ``freshness``
    (``2 ** (-age_days / half_life_days)`` against injected ``as_of``).
    Inapplicable location/salary/seniority/freshness use ``neutral_component``.
    ``matched_skills[].cv_evidence_redacted`` is the deterministic reference
    ``"<skill> @ cv[start:end]"`` (no CV text); freshness reference precedence
    is explicit ``as_of``, then explicit ``data_date``, then artifact
    ``data_date``.
    """
    if not isinstance(retrieval_result, retrieval.RetrievalResult):
        raise RankingError("resultado de retrieval inválido: debe ser un RetrievalResult")
    cfg = resolve_rerank_config(config)
    try:
        salary_cfg = salary.resolve_salary_config(salary_config)
    except salary.SalaryError as exc:
        raise RankingError(str(exc)) from None
    if top_k is None:
        resolved_top_k = cfg["top_k"]
    else:
        if not schema.is_int(top_k) or top_k < 1:
            raise RankingError("top_k debe ser un entero >= 1")
        resolved_top_k = top_k
    try:
        resolved_backend, np_mod = retrieval.resolve_backend(backend)
        cv = retrieval.coerce_cv_query(query)
    except retrieval.RetrievalError as exc:
        raise RankingError(str(exc)) from None
    try:
        resolved_version, resolved_date, ranking_version = _resolve_metadata(
            artifact, model_version, data_date
        )
        _, meta = retrieval.resolve_artifact(artifact)
        tables = retrieval.model_tables(artifact)
    except retrieval.RetrievalError as exc:
        raise RankingError(str(exc)) from None
    fallback_date = (
        data_date if data_date is not None else (meta.get("data_date") or resolved_date)
    )
    resolved_as_of = _resolve_as_of(as_of, fallback_date)
    try:
        profiles = (
            retrieval.offers_from_artifact(artifact)
            if offers is None
            else retrieval.coerce_offers(offers)
        )
        query_vector = retrieval.build_query_vector(
            tables, retrieval_result.query_skills
        )
    except retrieval.RetrievalError as exc:
        raise RankingError(str(exc)) from None
    profile_by_job = {profile.job_id: profile for profile in profiles}

    skill_index = tables["skill_index"]
    known_skills = sorted(
        {
            skill
            for skill in retrieval_result.query_skills
            if isinstance(skill, str) and skill in skill_index
        },
        key=lambda skill: skill_index[skill],
    )
    known_set = set(known_skills)
    evidence_entries: dict[str, list[tuple[int, int, int]]] = {}
    for index, item in enumerate(cv.skills):
        skill = item["skill"]
        if skill not in known_set:
            continue
        evidence = item["evidence"]
        evidence_entries.setdefault(skill, []).append(
            (int(evidence["start"]), int(evidence["end"]), index)
        )
    for entries in evidence_entries.values():
        entries.sort(key=lambda entry: (entry[0], entry[1], entry[2]))
    spans: list[dict] = []
    seen_spans: set[tuple[str, int, int]] = set()
    for skill in known_skills:
        for start, end, _index in evidence_entries.get(skill, []):
            key = (skill, start, end)
            if key in seen_spans:
                continue
            seen_spans.add(key)
            spans.append({"skill": skill, "start": start, "end": end})

    def abstained_result(reason: str | None) -> RankingResult:
        return RankingResult(
            model_version=resolved_version,
            data_date=resolved_date,
            ranking_version=ranking_version,
            retrieval_version=retrieval_result.retrieval_version,
            rerank_version=cfg["rerank_version"],
            salary_version=salary_cfg["salary_version"],
            top_k=resolved_top_k,
            abstained=True,
            abstention_reason=reason,
            recommendations=(),
            cv_skill_spans=tuple(dict(item) for item in spans),
        )

    if retrieval_result.abstained or not retrieval_result.candidates:
        reason = retrieval_result.abstention_reason
        if reason is None:
            reason = "insufficient_signal"
        return abstained_result(reason)
    if not known_skills:
        return abstained_result("no_known_skills")

    if apply_urls is not None and not isinstance(apply_urls, Mapping):
        raise RankingError("apply_urls inválido: debe ser un mapa job_id -> texto")
    candidates = list(retrieval_result.candidates)
    candidate_profiles: list[schema.OfferProfile] = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            raise RankingError("candidato de retrieval inválido: debe ser un objeto JSON")
        job_id = candidate.get("job_id")
        if not isinstance(job_id, str) or job_id not in profile_by_job:
            raise RankingError(
                "resultado de retrieval incoherente: oferta no encontrada en el corpus"
            )
        if not schema.is_number(candidate.get("hybrid_normalized")):
            raise RankingError(
                "candidato de retrieval inválido: falta hybrid_normalized"
            )
        candidate_profiles.append(profile_by_job[job_id])

    role_vectors: list[tuple[float, ...] | None] = []
    for profile in candidate_profiles:
        position = tables["role_index"].get(profile.role_category)
        role_vectors.append(tables["role_vectors"][position] if position is not None else None)
    if resolved_backend == "numpy" and np_mod is not None:
        role_cosines = _role_cosines_numpy(np_mod, query_vector, role_vectors)
    else:
        role_cosines = _role_cosines_pure(query_vector, role_vectors)

    weights = cfg["weights"]
    neutral = _component(cfg["neutral_component"])
    half_life = float(cfg["freshness_half_life_days"])
    scored: list[dict] = []
    for index, (candidate, profile) in enumerate(zip(candidates, candidate_profiles)):
        matched_names = [
            skill for skill in known_skills if skill in set(profile.skills)
        ]
        offer_skill_set = set(profile.skills)
        missing_names = sorted(
            (skill for skill in offer_skill_set if skill not in known_set),
            key=lambda skill: (skill_index.get(skill, len(skill_index)), skill),
        )
        matched_component = (
            float(len(matched_names)) / float(len(known_skills)) if known_skills else 0.0
        )
        missing_component = (
            float(len(missing_names)) / float(len(offer_skill_set))
            if offer_skill_set
            else 0.0
        )
        raw_components = {
            "hybrid": float(candidate["hybrid_normalized"]),
            "skills_matched": matched_component,
            "skills_missing": missing_component,
            "role": max(0.0, float(role_cosines[index])),
            "seniority": _seniority_component(cfg, cv, profile, neutral),
            "location": _location_component(cv, profile, neutral),
            "salary": _salary_component(cv, profile, neutral),
            "freshness": _freshness_component(profile, resolved_as_of, half_life, neutral),
        }
        contributions: dict[str, float] = {}
        breakdown: dict[str, Any] = {"version": cfg["rerank_version"]}
        total = 0.0
        for key in _WEIGHT_KEYS:
            component = _component(raw_components[key])
            contribution = _round_score(
                float(weights[key]) * component, f"contribución {key}"
            )
            contributions[key] = contribution
            breakdown[key] = contribution
            total += contribution
        total = _round_score(total, "puntuación total")
        breakdown["total"] = total
        scored.append(
            {
                "job_id": profile.job_id,
                "profile": profile,
                "score": total,
                "score_breakdown": breakdown,
                "matched_skills": tuple(matched_names),
                "missing_skills": tuple(missing_names),
            }
        )
    scored.sort(key=lambda item: (-item["score"], item["job_id"]))

    recommendations: list[dict] = []
    for rank, entry in enumerate(scored[:resolved_top_k], start=1):
        matched_items: list[dict] = []
        for skill in entry["matched_skills"]:
            item: dict[str, Any] = {"skill": skill, "offer_field": "skills"}
            reference = _evidence_reference(skill, evidence_entries.get(skill, []))
            if reference is not None:
                item["cv_evidence_redacted"] = reference
            matched_items.append(item)
        apply_url: str | None = None
        if apply_urls is not None:
            candidate_url = apply_urls.get(entry["job_id"])
            if candidate_url is not None:
                if not isinstance(candidate_url, str) or not candidate_url.strip():
                    raise RankingError("apply_urls inválido: la URL debe ser texto no vacío")
                if "\n" in candidate_url or "\r" in candidate_url:
                    raise RankingError(
                        "apply_urls inválido: la URL no puede tener saltos de línea"
                    )
                apply_url = candidate_url.strip()
        try:
            salary_range = salary.estimate_salary_range(
                entry["profile"],
                profiles,
                config=salary_cfg,
                salary_cache=salary_cache,
            )
        except salary.SalaryError as exc:
            raise RankingError(str(exc)) from None
        recommendation = schema.Recommendation(
            rank=rank,
            job_id=entry["job_id"],
            score=entry["score"],
            score_breakdown=dict(entry["score_breakdown"]),
            matched_skills=tuple(item for item in matched_items),
            missing_skills=entry["missing_skills"],
            salary_range=salary_range,
            apply_url=apply_url,
            model_version=resolved_version,
            data_date=resolved_date,
        )
        record = recommendation.to_dict()
        errors = schema.validate_recommendation(record)
        if errors:
            raise RankingError("recomendación inválida: " + "; ".join(errors))
        recommendations.append(record)

    return RankingResult(
        model_version=resolved_version,
        data_date=resolved_date,
        ranking_version=ranking_version,
        retrieval_version=retrieval_result.retrieval_version,
        rerank_version=cfg["rerank_version"],
        salary_version=salary_cfg["salary_version"],
        top_k=resolved_top_k,
        abstained=False,
        abstention_reason=None,
        recommendations=tuple(recommendations),
        cv_skill_spans=tuple(dict(item) for item in spans),
    )
