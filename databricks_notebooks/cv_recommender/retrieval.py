"""Deterministic hybrid retrieval for the CV recommender (spec 017, T-09).

Pure standard library and offline. Candidate offers are represented only by
their structured ``OfferProfile`` fields (never free text, titles, URLs or
internal descriptions). Lexical scoring reuses ``features.bm25_score`` with the
artifact BM25 statistics and canonical skill plus prefixed categorical tokens;
vector scoring compares the CV skill centroid with the offer skill+role
centroid using the same convention as the bounded evaluator in ``evaluate.py``.
Fusion is configurable (weighted sum or RRF) from versioned configuration and
``model.ranking_weights`` supplies the default weights. ``numpy`` is an
optional lazy accelerator imported only inside functions; the pure path is the
reference and fixed rounding keeps both backends byte-identical.
"""
from __future__ import annotations

import copy
import functools
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from cv_recommender import contract, evaluate, features, schema

# Since T-17 the default retrieval config is v2 (activated with ranking_v2).
RETRIEVAL_VERSION = "retrieval_v2"
# Versioned retrieval configs supported by the loaders; v1 stays selectable.
RETRIEVAL_VERSIONS = ("retrieval_v1", "retrieval_v2")
RETRIEVAL_CONFIG_FILENAME = RETRIEVAL_VERSION + ".json"
# Operational parity with the public page (docs/recommender/engine_config.js):
# an artifact ranking_version selects its retrieval config deterministically.
RANKING_VERSION_RETRIEVAL = {
    "ranking_v1": "retrieval_v1",
    "ranking_v2": "retrieval_v2",
}
CONFIG_DIR = Path(__file__).resolve().parent / "config"
SUPPORTED_BACKENDS = ("pure", "numpy", "auto")
SUPPORTED_FUSION_METHODS = ("weighted_sum", "rrf")
SUPPORTED_SKILL_WEIGHTINGS = ("uniform", "idf")
SCORE_DIGITS = 6
_FILTER_KEYS = ("country", "work_mode", "seniority", "min_salary_eur")
_CATEGORICAL_FILTERS = ("country", "work_mode", "seniority")
_PROFILE_KEYS = (
    "job_id",
    "role_category",
    "skills",
    "seniority",
    "country",
    "work_mode",
    "salary_min_eur",
    "salary_max_eur",
    "posted_date",
    "employment_type",
)


class RetrievalError(ValueError):
    """Readable retrieval/configuration error (user-facing message in Spanish)."""


# --- Retrieval configuration ----------------------------------------------
def _validate_fusion_weights(value: Any, prefix: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser null o un objeto JSON"]
    errors: list[str] = []
    allowed = ("bm25", "vector")
    for key in allowed:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in allowed:
            errors.append(f"{prefix}.{key}: campo no permitido")
    numeric: list[float] = []
    for key in allowed:
        if key not in value:
            continue
        item = value[key]
        if not schema.is_number(item) or item < 0:
            errors.append(f"{prefix}.{key}: debe ser un número finito >= 0")
        else:
            numeric.append(float(item))
    if len(numeric) == len(allowed) and all(item == 0 for item in numeric):
        errors.append(f"{prefix}: al menos un peso debe ser > 0")
    return errors


def validate_retrieval_config(
    payload: Any, source: str = RETRIEVAL_CONFIG_FILENAME
) -> list[str]:
    """Validate the versioned retrieval configuration and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    required = (
        "retrieval_version",
        "fusion_method",
        "weights",
        "rrf_k",
        "min_hybrid_score",
        "default_top_n",
        "skill_weighting",
    )
    for key in required:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in required:
            errors.append(f"{source}.{key}: campo no permitido")
    if "retrieval_version" in payload and payload["retrieval_version"] not in RETRIEVAL_VERSIONS:
        errors.append(
            f"{source}.retrieval_version: debe ser uno de {', '.join(RETRIEVAL_VERSIONS)}"
        )
    if "fusion_method" in payload and payload["fusion_method"] not in SUPPORTED_FUSION_METHODS:
        errors.append(
            f"{source}.fusion_method: debe ser uno de {', '.join(SUPPORTED_FUSION_METHODS)}"
        )
    if "weights" in payload:
        errors.extend(_validate_fusion_weights(payload["weights"], f"{source}.weights"))
    if "rrf_k" in payload:
        rrf_k = payload["rrf_k"]
        if not schema.is_int(rrf_k) or rrf_k < 1:
            errors.append(f"{source}.rrf_k: debe ser un entero >= 1")
    if "min_hybrid_score" in payload:
        minimum = payload["min_hybrid_score"]
        if not schema.is_number(minimum) or minimum < 0:
            errors.append(f"{source}.min_hybrid_score: debe ser un número finito >= 0")
    if "default_top_n" in payload:
        top_n = payload["default_top_n"]
        if not schema.is_int(top_n) or top_n < 1:
            errors.append(f"{source}.default_top_n: debe ser un entero >= 1")
    if "skill_weighting" in payload:
        if payload["skill_weighting"] not in SUPPORTED_SKILL_WEIGHTINGS:
            errors.append(
                f"{source}.skill_weighting: debe ser uno de "
                + ", ".join(SUPPORTED_SKILL_WEIGHTINGS)
            )
    return errors


def load_retrieval_config(
    config_dir: Path | str | None = None, retrieval_version: str = RETRIEVAL_VERSION
) -> dict:
    """Load and validate a versioned retrieval config using strict JSON parsing.

    The default is ``retrieval_v2.json``; ``retrieval_v1.json`` stays selectable
    for rollback and legacy fixtures. The file must declare its own version.
    """
    if retrieval_version not in RETRIEVAL_VERSIONS:
        raise RetrievalError(
            "retrieval_version no soportada: usa " + " o ".join(RETRIEVAL_VERSIONS)
        )
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / f"{retrieval_version}.json"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise RetrievalError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise RetrievalError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_retrieval_config(payload, path.name)
    if errors:
        raise RetrievalError("; ".join(errors))
    if payload["retrieval_version"] != retrieval_version:
        raise RetrievalError(
            f"{path.name}.retrieval_version: el fichero declara "
            f"'{payload['retrieval_version']}' y se esperaba '{retrieval_version}'"
        )
    return payload


@functools.lru_cache(maxsize=len(RETRIEVAL_VERSIONS))
def _bundled_retrieval_config(retrieval_version: str = RETRIEVAL_VERSION) -> dict:
    return load_retrieval_config(CONFIG_DIR, retrieval_version)


def get_default_retrieval_config() -> dict:
    """Return an independent copy of the bundled default (v2) retrieval config."""
    return copy.deepcopy(_bundled_retrieval_config(RETRIEVAL_VERSION))


def get_retrieval_config(retrieval_version: str = RETRIEVAL_VERSION) -> dict:
    """Return an independent copy of the bundled retrieval config for a version."""
    if retrieval_version not in RETRIEVAL_VERSIONS:
        raise RetrievalError(
            "retrieval_version no soportada: usa " + " o ".join(RETRIEVAL_VERSIONS)
        )
    return copy.deepcopy(_bundled_retrieval_config(retrieval_version))


def resolve_retrieval_config(config: Mapping[str, Any] | None = None) -> dict:
    """Validate an explicit retrieval config or return the bundled default copy."""
    if config is None:
        return get_default_retrieval_config()
    if not isinstance(config, Mapping):
        raise RetrievalError("configuración de retrieval inválida: debe ser un objeto JSON")
    payload = dict(config)
    errors = validate_retrieval_config(payload)
    if errors:
        raise RetrievalError("; ".join(errors))
    return payload


def retrieval_config_for_ranking_version(
    ranking_version: Any, config_dir: Path | str | None = None
) -> dict:
    """Return the retrieval config paired with an artifact ``ranking_version``.

    Mirrors the public page selection table (``ranking_v1`` ->
    ``retrieval_v1``, ``ranking_v2`` -> ``retrieval_v2``). A missing metadata
    value falls back to the bundled default; an unknown version is rejected.
    """
    if ranking_version is None:
        if config_dir is not None:
            return load_retrieval_config(config_dir)
        return get_default_retrieval_config()
    if not isinstance(ranking_version, str) or not ranking_version.strip():
        raise RetrievalError("ranking_version inválida: debe ser texto no vacío")
    selected = RANKING_VERSION_RETRIEVAL.get(ranking_version.strip())
    if selected is None:
        raise RetrievalError(
            f"ranking_version no soportada por el motor: {ranking_version!r}"
        )
    if config_dir is not None:
        return load_retrieval_config(config_dir, selected)
    return get_retrieval_config(selected)


# --- Artifact and model tables --------------------------------------------
def resolve_artifact(
    artifact: Mapping[str, Any],
) -> tuple[Mapping[str, Any], dict]:
    """Split a full artifact or a bare ``model`` mapping into model and metadata.

    Both the full contract artifact (``{"model": {...}, "model_version": ...}``)
    and the bare ``model`` mapping are accepted. Metadata keeps only the
    informational public keys ``model_version``, ``data_date`` and
    ``ranking_version`` when the full artifact is passed.
    """
    if not isinstance(artifact, Mapping):
        raise RetrievalError("artefacto inválido: debe ser un objeto JSON")
    if "model" in artifact:
        model = artifact.get("model")
        if not isinstance(model, Mapping):
            raise RetrievalError("artefacto inválido: model debe ser un objeto JSON")
        meta = {
            key: artifact[key]
            for key in ("model_version", "data_date", "ranking_version")
            if key in artifact
        }
        return model, meta
    if "skill_vocab" in artifact and "embeddings" in artifact:
        return artifact, {}
    raise RetrievalError("artefacto inválido: falta model")


def _validate_label(value: Any, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RetrievalError(f"artefacto inválido: {path} debe ser texto no vacío")
    if "\n" in value or "\r" in value:
        raise RetrievalError(f"artefacto inválido: {path} no puede tener saltos de línea")
    if len(value) > features.MAX_VOCAB_LABEL_LENGTH:
        raise RetrievalError(
            f"artefacto inválido: {path} supera {features.MAX_VOCAB_LABEL_LENGTH} caracteres"
        )
    return value


def _vector_rows(
    rows: Any, expected_count: int, dim: int | None, label: str
) -> tuple[tuple[tuple[float, ...], ...], int]:
    if not isinstance(rows, list):
        raise RetrievalError(f"artefacto inválido: {label} debe ser una lista de vectores")
    if len(rows) != expected_count:
        raise RetrievalError(
            f"artefacto inválido: {label} debe tener {expected_count} vectores"
        )
    result: list[tuple[float, ...]] = []
    resolved_dim = dim
    for row_index, row in enumerate(rows):
        if not isinstance(row, (list, tuple)):
            raise RetrievalError(
                f"artefacto inválido: {label}[{row_index}] debe ser una lista"
            )
        if resolved_dim is None:
            resolved_dim = len(row)
            if resolved_dim <= 0:
                raise RetrievalError(
                    f"artefacto inválido: {label}[{row_index}] no puede estar vacío"
                )
        if len(row) != resolved_dim:
            raise RetrievalError(
                f"artefacto inválido: {label}[{row_index}] debe tener dimensión {resolved_dim}"
            )
        values: list[float] = []
        for component_index, value in enumerate(row):
            if not schema.is_number(value):
                raise RetrievalError(
                    f"artefacto inválido: {label}[{row_index}][{component_index}] "
                    "debe ser un número finito"
                )
            values.append(float(value))
        result.append(tuple(values))
    if resolved_dim is None:
        raise RetrievalError(f"artefacto inválido: {label} no puede estar vacío")
    return tuple(result), resolved_dim


def model_tables(artifact: Mapping[str, Any]) -> dict:
    """Validate and return the deterministic lookup tables used for scoring."""
    model, _ = resolve_artifact(artifact)
    skill_vocab = model.get("skill_vocab")
    if not isinstance(skill_vocab, list) or not skill_vocab:
        raise RetrievalError(
            "artefacto inválido: model.skill_vocab debe ser una lista no vacía"
        )
    skill_names: list[str] = []
    skill_id_to_index: dict[Any, int] = {}
    for index, item in enumerate(skill_vocab):
        if not isinstance(item, Mapping):
            raise RetrievalError(f"artefacto inválido: model.skill_vocab[{index}]")
        name = _validate_label(item.get("name"), f"model.skill_vocab[{index}].name")
        item_id = item.get("id")
        valid_id = (schema.is_int(item_id) and item_id >= 0) or (
            isinstance(item_id, str) and bool(item_id.strip())
        )
        if not valid_id:
            raise RetrievalError(f"artefacto inválido: model.skill_vocab[{index}].id")
        if item_id in skill_id_to_index:
            raise RetrievalError("artefacto inválido: id de skill duplicado en skill_vocab")
        if name in skill_names:
            raise RetrievalError("artefacto inválido: nombre de skill duplicado en skill_vocab")
        skill_id_to_index[item_id] = index
        skill_names.append(name)
    skill_index = {name: index for index, name in enumerate(skill_names)}

    embeddings = model.get("embeddings")
    if not isinstance(embeddings, Mapping):
        raise RetrievalError("artefacto inválido: model.embeddings debe ser un objeto")
    skill_vectors, dim = _vector_rows(
        embeddings.get("skill"), len(skill_names), None, "model.embeddings.skill"
    )

    role_vocab = model.get("role_vocab")
    if not isinstance(role_vocab, list) or not role_vocab:
        raise RetrievalError("artefacto inválido: model.role_vocab debe ser una lista no vacía")
    role_names: list[str] = []
    for index, role in enumerate(role_vocab):
        role_names.append(_validate_label(role, f"model.role_vocab[{index}]"))
    if len(set(role_names)) != len(role_names):
        raise RetrievalError("artefacto inválido: model.role_vocab contiene duplicados")
    role_vectors, _ = _vector_rows(
        embeddings.get("role"), len(role_names), dim, "model.embeddings.role"
    )

    bm25 = model.get("bm25")
    if not isinstance(bm25, Mapping):
        raise RetrievalError("artefacto inválido: model.bm25 debe ser un objeto")
    for key in ("idf", "avg_len", "k1", "b"):
        if key not in bm25:
            raise RetrievalError(f"artefacto inválido: model.bm25.{key} es obligatorio")
    idf = bm25.get("idf")
    if not isinstance(idf, Mapping):
        raise RetrievalError("artefacto inválido: model.bm25.idf debe ser un objeto")
    normalized_idf: dict[str, float] = {}
    for token, value in idf.items():
        if not isinstance(token, str) or not token:
            raise RetrievalError("artefacto inválido: model.bm25.idf contiene un token inválido")
        if not schema.is_number(value):
            raise RetrievalError(
                f"artefacto inválido: model.bm25.idf.{token} debe ser un número finito"
            )
        normalized_idf[token] = float(value)
    avg_len = bm25.get("avg_len")
    k1 = bm25.get("k1")
    b_value = bm25.get("b")
    if not schema.is_number(avg_len) or avg_len < 0:
        raise RetrievalError("artefacto inválido: model.bm25.avg_len debe ser >= 0")
    if not schema.is_number(k1) or k1 <= 0:
        raise RetrievalError("artefacto inválido: model.bm25.k1 debe ser > 0")
    if not schema.is_number(b_value) or b_value < 0 or b_value > 1:
        raise RetrievalError("artefacto inválido: model.bm25.b debe estar entre 0 y 1")
    bm25_stats = {
        "idf": normalized_idf,
        "avg_len": float(avg_len),
        "k1": float(k1),
        "b": float(b_value),
    }

    weights = model.get("ranking_weights")
    if not isinstance(weights, Mapping):
        raise RetrievalError("artefacto inválido: model.ranking_weights debe ser un objeto")
    normalized_weights: dict[str, float] = {}
    for key in ("bm25", "vector"):
        if key not in weights:
            raise RetrievalError(
                f"artefacto inválido: model.ranking_weights.{key} es obligatorio"
            )
        value = weights[key]
        if not schema.is_number(value) or value < 0:
            raise RetrievalError(
                f"artefacto inválido: model.ranking_weights.{key} debe ser un número >= 0"
            )
        normalized_weights[key] = float(value)
    if normalized_weights["bm25"] + normalized_weights["vector"] <= 0:
        raise RetrievalError(
            "artefacto inválido: los pesos bm25 y vector no pueden ser ambos 0"
        )
    version = weights.get("version")
    if version is not None and (not isinstance(version, str) or not version.strip()):
        raise RetrievalError(
            "artefacto inválido: model.ranking_weights.version debe ser texto no vacío"
        )
    return {
        "skill_names": tuple(skill_names),
        "skill_index": skill_index,
        "skill_id_to_index": skill_id_to_index,
        "skill_vectors": skill_vectors,
        "role_names": tuple(role_names),
        "role_index": {name: index for index, name in enumerate(role_names)},
        "role_vectors": role_vectors,
        "embedding_dim": dim,
        "bm25": bm25_stats,
        "ranking_weights": normalized_weights,
    }


def offers_from_artifact(artifact: Mapping[str, Any]) -> list[schema.OfferProfile]:
    """Reconstruct job_id-sorted offer profiles from ``model.offer_index``."""
    model, _ = resolve_artifact(artifact)
    try:
        return evaluate.offer_profiles_from_artifact({"model": model})
    except evaluate.EvaluationError as exc:
        raise RetrievalError(str(exc)) from None


def coerce_offers(
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile],
) -> list[schema.OfferProfile]:
    """Validate offers as profiles (or profile-like mappings) sorted by job_id."""
    if isinstance(offers, (str, bytes)) or not isinstance(offers, Sequence):
        raise RetrievalError("ofertas inválidas: debe ser una lista de perfiles")
    profiles: list[schema.OfferProfile] = []
    for item in offers:
        if isinstance(item, schema.OfferProfile):
            profiles.append(item)
            continue
        if not isinstance(item, Mapping):
            raise RetrievalError("cada oferta debe ser una OfferProfile o un objeto JSON")
        record = {key: item[key] for key in _PROFILE_KEYS if key in item}
        errors = schema.validate_offer_profile(record)
        if errors:
            raise RetrievalError("perfil de oferta inválido: " + "; ".join(errors))
        profiles.append(
            schema.OfferProfile(
                job_id=record["job_id"],
                role_category=record["role_category"],
                skills=tuple(record.get("skills", ())),
                seniority=record.get("seniority"),
                country=record.get("country"),
                work_mode=record.get("work_mode"),
                salary_min_eur=record.get("salary_min_eur"),
                salary_max_eur=record.get("salary_max_eur"),
                posted_date=record.get("posted_date"),
                employment_type=record.get("employment_type"),
            )
        )
    seen: set[str] = set()
    for profile in profiles:
        if profile.job_id in seen:
            raise RetrievalError(f"job_id duplicado en las ofertas: {profile.job_id}")
        seen.add(profile.job_id)
    profiles.sort(key=lambda profile: profile.job_id)
    return profiles


def coerce_cv_query(query: Any) -> schema.CvQuery:
    """Validate a CvQuery (or its closed dict) and return a CvQuery instance."""
    if isinstance(query, schema.CvQuery):
        payload = query.to_dict()
    elif isinstance(query, Mapping):
        payload = dict(query)
    else:
        raise RetrievalError("consulta inválida: debe ser una CvQuery o un objeto JSON")
    errors = schema.validate_cv_query(payload)
    if errors:
        raise RetrievalError("consulta de CV inválida: " + "; ".join(errors))
    preferences = payload.get("preferences")
    return schema.CvQuery(
        skills=tuple(dict(item) for item in payload["skills"]),
        taxonomy_version=payload["taxonomy_version"],
        language=payload.get("language"),
        years_experience=payload.get("years_experience"),
        preferences=dict(preferences) if preferences is not None else None,
    )


# --- Query vectors and vector similarity ----------------------------------
def build_query_vector(
    tables: Mapping[str, Any],
    skills: Sequence[str],
    skill_weights: Mapping[str, float] | None = None,
) -> tuple[float, ...] | None:
    """Mean of the skill embedding rows of known query skills.

    The default is the uniform mean; ``skill_weights`` (finite weights >= 0)
    gives the weighted mean used by ``skill_weighting="idf"``. Known skills are
    processed in ``skill_vocab`` order so the floating-point sum is independent
    of input order. Unknown skills are ignored; ``None`` is returned when no
    weighted known skill remains.
    """
    skill_index = tables["skill_index"]
    vectors = tables["skill_vectors"]
    selected = sorted(
        {skill for skill in skills if isinstance(skill, str) and skill in skill_index},
        key=lambda skill: skill_index[skill],
    )
    if not selected:
        return None
    dim = len(vectors[0])
    sums = [0.0] * dim
    total_weight = 0.0
    for skill in selected:
        weight = 1.0
        if skill_weights is not None and skill in skill_weights:
            weight = skill_weights[skill]
            if not schema.is_number(weight) or weight < 0:
                raise RetrievalError(
                    "pesos de skill inválidos: deben ser números finitos >= 0"
                )
            weight = float(weight)
        if weight <= 0.0:
            continue
        vector = vectors[skill_index[skill]]
        for index, value in enumerate(vector):
            sums[index] += weight * value
        total_weight += weight
    if total_weight <= 0.0:
        return None
    return tuple(total / total_weight for total in sums)


def idf_skill_weights(
    tables: Mapping[str, Any], skills: Sequence[str]
) -> dict[str, float]:
    """Deterministic IDF weights for known query skills (fallback 1.0).

    A skill without an entry in the artifact ``model.bm25.idf`` map (no offer
    carries it) keeps the neutral weight ``1.0``; skills are processed in
    ``skill_vocab`` order and unknown skills are ignored.
    """
    skill_index = tables["skill_index"]
    idf = tables["bm25"]["idf"]
    ordered = sorted(
        {skill for skill in skills if isinstance(skill, str) and skill in skill_index},
        key=lambda skill: skill_index[skill],
    )
    return {skill: float(idf.get(skill, 1.0)) for skill in ordered}


def _offer_vector(
    tables: Mapping[str, Any], profile: schema.OfferProfile
) -> tuple[float, ...] | None:
    skill_index = tables["skill_index"]
    skill_vectors = tables["skill_vectors"]
    role_index = tables["role_index"]
    role_vectors = tables["role_vectors"]
    vectors: list[tuple[float, ...]] = []
    for skill in profile.skills:
        position = skill_index.get(skill)
        if position is not None:
            vectors.append(skill_vectors[position])
    role_position = role_index.get(profile.role_category)
    if role_position is not None:
        vectors.append(role_vectors[role_position])
    if not vectors:
        return None
    dim = len(vectors[0])
    sums = [0.0] * dim
    for vector in vectors:
        for index, value in enumerate(vector):
            sums[index] += value
    count = float(len(vectors))
    return tuple(total / count for total in sums)


def cosine_similarity(
    left: Sequence[float] | None, right: Sequence[float] | None
) -> float:
    """Deterministic cosine similarity clipped to ``[-1, 1]`` (0 if null/zero)."""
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


def _cosines_pure(
    query_vector: Sequence[float] | None,
    offer_vectors: Sequence[Sequence[float] | None],
) -> list[float]:
    return [cosine_similarity(query_vector, vector) for vector in offer_vectors]


def _import_numpy():
    try:
        import numpy as np  # type: ignore
    except ImportError:
        return None
    return np


def resolve_backend(backend: str) -> tuple[str, Any]:
    """Resolve ``auto``/``pure``/``numpy`` lazily and return (name, numpy or None)."""
    if backend not in SUPPORTED_BACKENDS:
        raise RetrievalError("backend no soportado: usa 'pure', 'numpy' o 'auto'")
    if backend == "pure":
        return "pure", None
    np_mod = _import_numpy()
    if backend == "numpy":
        if np_mod is None:
            raise RetrievalError("numpy no está disponible; usa el backend puro")
        return "numpy", np_mod
    return ("numpy", np_mod) if np_mod is not None else ("pure", None)


def _cosines_numpy(
    np_mod: Any,
    query_vector: Sequence[float] | None,
    offer_vectors: Sequence[Sequence[float] | None],
) -> list[float]:
    result = [0.0] * len(offer_vectors)
    if query_vector is None:
        return result
    valid_indices: list[int] = []
    valid_rows: list[Sequence[float]] = []
    for index, vector in enumerate(offer_vectors):
        if vector is not None:
            valid_indices.append(index)
            valid_rows.append(vector)
    if not valid_rows:
        return result
    query = np_mod.asarray(query_vector, dtype="float64")
    query_norm = float(np_mod.sqrt(np_mod.dot(query, query)))
    if query_norm <= 0.0:
        return result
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
        result[output_index] = value
    return result


# --- Filters and tokenization ---------------------------------------------
def _normalize_filter_value(key: str, value: Any) -> Any:
    if value is None:
        return None
    if key == "min_salary_eur":
        if not schema.is_number(value) or value < 0 or value > schema.MAX_SALARY_EUR:
            raise RetrievalError(
                "filtro min_salary_eur inválido: debe ser un número entre 0 y "
                f"{schema.MAX_SALARY_EUR}"
            )
        return float(value)
    if isinstance(value, str):
        label = value.strip()
        if not label:
            return None
        if "\n" in label or "\r" in label:
            raise RetrievalError(f"filtro {key} inválido: no puede tener saltos de línea")
        return (label,)
    if isinstance(value, (list, tuple)):
        labels: list[str] = []
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise RetrievalError(
                    f"filtro {key} inválido: debe ser texto o una lista de textos no vacíos"
                )
            label = item.strip()
            if "\n" in label or "\r" in label:
                raise RetrievalError(
                    f"filtro {key} inválido: no puede tener saltos de línea"
                )
            labels.append(label)
        if not labels:
            return None
        return tuple(sorted(set(labels)))
    raise RetrievalError(
        f"filtro {key} inválido: debe ser texto o una lista de textos"
    )


def _merge_filters(
    preferences: Mapping[str, Any] | None, filters: Mapping[str, Any] | None
) -> dict:
    if preferences is not None and not isinstance(preferences, Mapping):
        raise RetrievalError("preferencias inválidas: debe ser un objeto JSON")
    if filters is not None and not isinstance(filters, Mapping):
        raise RetrievalError("filtros inválidos: debe ser un objeto JSON")
    active: dict[str, Any] = {}
    if preferences is not None:
        for key in _FILTER_KEYS:
            if key in preferences:
                normalized = _normalize_filter_value(key, preferences[key])
                if normalized is not None:
                    active[key] = normalized
    if filters is not None:
        for key, value in filters.items():
            if key not in _FILTER_KEYS:
                raise RetrievalError(
                    f"filtro no permitido: {key} (usa country, work_mode, seniority o min_salary_eur)"
                )
            normalized = _normalize_filter_value(key, value)
            if normalized is not None:
                active[key] = normalized
    return active


def _filter_offers(
    profiles: Sequence[schema.OfferProfile], active_filters: Mapping[str, Any]
) -> tuple[list[schema.OfferProfile], dict]:
    eligible: list[schema.OfferProfile] = []
    for profile in profiles:
        keep = True
        for key in _CATEGORICAL_FILTERS:
            allowed = active_filters.get(key)
            if allowed is None:
                continue
            value = getattr(profile, key)
            if value is None or value not in allowed:
                keep = False
                break
        if keep and "min_salary_eur" in active_filters:
            maximum = profile.salary_max_eur
            if not schema.is_number(maximum) or float(maximum) < active_filters["min_salary_eur"]:
                keep = False
        if keep:
            eligible.append(profile)
    applied_filters: dict[str, Any] = {}
    for key in _FILTER_KEYS:
        if key not in active_filters:
            continue
        value = active_filters[key]
        applied_filters[key] = list(value) if key != "min_salary_eur" else value
    filters_applied = {
        "filters": applied_filters,
        "total_offers": len(profiles),
        "eligible_offers": len(eligible),
        "excluded_offers": len(profiles) - len(eligible),
    }
    return eligible, filters_applied


def eligible_offers(
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile],
    *,
    preferences: Mapping[str, Any] | None = None,
    filters: Mapping[str, Any] | None = None,
) -> tuple[list[schema.OfferProfile], dict]:
    """Return offers passing the hard metadata filters plus a filter summary.

    Uses exactly the same normalization and hard filters as ``retrieve`` so
    callers (for example the offline evaluator) can compute relevance over the
    eligible corpus without duplicating filter rules.
    """
    profiles = coerce_offers(offers)
    active_filters = _merge_filters(preferences, filters)
    return _filter_offers(profiles, active_filters)


def _query_tokens(
    known_skills: Sequence[str],
    preferences: Mapping[str, Any] | None,
) -> list[str]:
    tokens: list[str] = []
    seen: set[str] = set()
    for skill in known_skills:
        if skill not in seen:
            seen.add(skill)
            tokens.append(skill)
    if preferences is not None:
        categorical = (
            (features.SENIORITY_TOKEN_PREFIX, "seniority"),
            (features.COUNTRY_TOKEN_PREFIX, "country"),
            (features.WORK_MODE_TOKEN_PREFIX, "work_mode"),
        )
        for prefix, key in categorical:
            value = preferences.get(key)
            if not isinstance(value, str):
                continue
            label = value.strip()
            if not label:
                continue
            if "\n" in label or "\r" in label:
                raise RetrievalError(
                    f"preferencia {key} inválida: no puede tener saltos de línea"
                )
            token = prefix + label
            if len(token) > features.MAX_VOCAB_LABEL_LENGTH:
                raise RetrievalError(
                    f"preferencia {key} inválida: el token supera "
                    f"{features.MAX_VOCAB_LABEL_LENGTH} caracteres"
                )
            if token not in seen:
                seen.add(token)
                tokens.append(token)
    return tokens


def _signal_ranks(values: Sequence[float], job_ids: Sequence[str]) -> list[int | None]:
    positive = [index for index, value in enumerate(values) if value > 0.0]
    positive.sort(key=lambda index: (-values[index], job_ids[index]))
    ranks: list[int | None] = [None] * len(values)
    for position, index in enumerate(positive, start=1):
        ranks[index] = position
    return ranks


def _round_score(value: float) -> float:
    if not schema.is_number(value):
        raise RetrievalError("puntuación no finita durante el retrieval")
    rounded = round(float(value), SCORE_DIGITS)
    return 0.0 if rounded == 0 else rounded


# --- Result container and retrieval entry point ----------------------------
@dataclass(frozen=True)
class RetrievalResult:
    """Deterministic hybrid retrieval output (JSON-serializable via to_dict)."""

    retrieval_version: str
    fusion_method: str
    query_skills: tuple[str, ...]
    unknown_skills: tuple[str, ...]
    candidates: tuple[dict, ...]
    abstained: bool
    abstention_reason: str | None
    best_hybrid_score: float
    filters_applied: dict

    def to_dict(self) -> dict:
        return {
            "retrieval_version": self.retrieval_version,
            "fusion_method": self.fusion_method,
            "query_skills": list(self.query_skills),
            "unknown_skills": list(self.unknown_skills),
            "candidates": [copy.deepcopy(item) for item in self.candidates],
            "abstained": self.abstained,
            "abstention_reason": self.abstention_reason,
            "best_hybrid_score": self.best_hybrid_score,
            "filters_applied": copy.deepcopy(self.filters_applied),
        }


def retrieve(
    artifact: Mapping[str, Any],
    query: Any,
    *,
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile] | None = None,
    filters: Mapping[str, Any] | None = None,
    config: Mapping[str, Any] | None = None,
    top_n: int | None = None,
    backend: str = "auto",
) -> RetrievalResult:
    """Retrieve and hybrid-score offers for a CV query with hard metadata filters.

    ``artifact`` may be the full contract artifact or its bare ``model`` mapping.
    When ``offers`` is omitted profiles are reconstructed from
    ``model.offer_index``. Filters come from ``query.preferences`` and/or the
    explicit ``filters`` mapping (explicit keys override preferences). Returns an
    abstained result (without raising) with reason ``no_known_skills``,
    ``no_candidates`` or ``insufficient_signal`` when there is no usable signal.

    Scoring (all public numbers rounded to 6 decimals): the query vector is the
    uniform mean of the skill vectors of known CV skills in ``skill_vocab``
    order; the offer vector is the mean of its skill vectors plus its role
    vector; cosine similarity is clipped to ``[-1, 1]``; the BM25 component is
    ``bm25 / (1 + bm25)`` when positive (else 0) and the vector component is
    ``max(0, cosine)``. Default weights are ``model.ranking_weights`` (flat
    ``{"bm25","vector","version"}``; override via config ``weights``). ``weighted_sum`` is
    ``w_bm25 * bm25_component + w_vector * vector_component``.
    ``rrf`` ranks positive BM25 and cosine signals separately (descending score,
    ``job_id`` tie-break) and scores
    ``w_bm25 / (rrf_k + bm25_rank) + w_vector / (rrf_k + vector_rank)``.
    ``hybrid_normalized`` is ``hybrid_score`` divided by the method's maximum
    scale (``w_bm25 + w_vector`` or ``(w_bm25 + w_vector) / (rrf_k + 1)``),
    clamped to ``[0, 1]``. Candidates sort by ``(-hybrid_score, job_id)`` and
    abstain when the best score is below ``min_hybrid_score``.

    ``skill_weighting="idf"`` (v2) weights each known query skill by its
    artifact BM25 ``idf`` value (missing entry -> ``1.0``) in the query vector
    (weighted mean) and in the BM25 query token contribution; categorical
    preference tokens keep weight ``1.0``. ``skill_weighting="uniform"`` (v1
    default) keeps the unweighted behaviour. ``ranking.rerank`` always uses the
    uniform CV skill centroid for its ``role`` component.
    """
    cfg = resolve_retrieval_config(config)
    if top_n is None:
        resolved_top_n = cfg["default_top_n"]
    else:
        if not schema.is_int(top_n) or top_n < 1:
            raise RetrievalError("top_n debe ser un entero >= 1")
        resolved_top_n = top_n
    resolved_backend, np_mod = resolve_backend(backend)

    tables = model_tables(artifact)
    cv = coerce_cv_query(query)
    profiles = offers_from_artifact(artifact) if offers is None else coerce_offers(offers)
    active_filters = _merge_filters(cv.preferences, filters)
    eligible, filters_applied = _filter_offers(profiles, active_filters)

    raw_names: list[str] = []
    seen_names: set[str] = set()
    for item in cv.skills:
        name = item["skill"]
        if name not in seen_names:
            seen_names.add(name)
            raw_names.append(name)
    skill_index = tables["skill_index"]
    known_skills = sorted(
        (name for name in raw_names if name in skill_index),
        key=lambda name: skill_index[name],
    )
    unknown_skills = tuple(sorted(name for name in raw_names if name not in skill_index))

    def abstained(reason: str, best: float = 0.0) -> RetrievalResult:
        return RetrievalResult(
            retrieval_version=cfg["retrieval_version"],
            fusion_method=cfg["fusion_method"],
            query_skills=tuple(known_skills),
            unknown_skills=unknown_skills,
            candidates=(),
            abstained=True,
            abstention_reason=reason,
            best_hybrid_score=best,
            filters_applied=copy.deepcopy(filters_applied),
        )

    if not known_skills:
        return abstained("no_known_skills")
    if not eligible:
        return abstained("no_candidates")

    if cfg["weights"] is None:
        weights = tables["ranking_weights"]
    else:
        weights = {
            "bm25": float(cfg["weights"]["bm25"]),
            "vector": float(cfg["weights"]["vector"]),
        }
    weight_bm25 = float(weights["bm25"])
    weight_vector = float(weights["vector"])

    skill_weighting = cfg["skill_weighting"]
    if skill_weighting == "idf":
        skill_weights: dict[str, float] | None = idf_skill_weights(tables, known_skills)
    else:
        skill_weights = None
    query_vector = build_query_vector(tables, known_skills, skill_weights)
    offer_vectors = [_offer_vector(tables, profile) for profile in eligible]
    if resolved_backend == "numpy" and np_mod is not None:
        cosines = _cosines_numpy(np_mod, query_vector, offer_vectors)
    else:
        cosines = _cosines_pure(query_vector, offer_vectors)

    query_tokens = _query_tokens(known_skills, cv.preferences)
    bm25_values: list[float] = []
    bm25_components: list[float] = []
    vector_components: list[float] = []
    for profile in eligible:
        try:
            document_tokens = features.offer_tokens(profile)
            raw_bm25 = features.bm25_score(
                query_tokens,
                document_tokens,
                tables["bm25"],
                query_weights=skill_weights,
            )
        except features.FeaturesError as exc:
            raise RetrievalError(str(exc)) from None
        if not schema.is_number(raw_bm25):
            raise RetrievalError(f"puntuación BM25 no finita para la oferta {profile.job_id}")
        component = (raw_bm25 / (1.0 + raw_bm25)) if raw_bm25 > 0.0 else 0.0
        bm25_values.append(float(raw_bm25))
        bm25_components.append(float(component))
        vector_components.append(max(0.0, float(cosines[len(bm25_values) - 1])))
    job_ids = [profile.job_id for profile in eligible]
    bm25_ranks = _signal_ranks(bm25_values, job_ids)
    vector_ranks = _signal_ranks(cosines, job_ids)

    method = cfg["fusion_method"]
    rrf_k = int(cfg["rrf_k"])
    if method == "rrf":
        score_scale = (weight_bm25 + weight_vector) / float(rrf_k + 1)
    else:
        score_scale = weight_bm25 + weight_vector

    candidates: list[dict] = []
    for index, profile in enumerate(eligible):
        raw_bm25 = bm25_values[index]
        cosine = float(cosines[index])
        if method == "rrf":
            hybrid_raw = 0.0
            rank_bm25 = bm25_ranks[index]
            rank_vector = vector_ranks[index]
            if rank_bm25 is not None:
                hybrid_raw += weight_bm25 / float(rrf_k + rank_bm25)
            if rank_vector is not None:
                hybrid_raw += weight_vector / float(rrf_k + rank_vector)
        else:
            hybrid_raw = (
                weight_bm25 * bm25_components[index]
                + weight_vector * vector_components[index]
            )
        if not schema.is_number(hybrid_raw):
            raise RetrievalError(
                f"puntuación híbrida no finita para la oferta {profile.job_id}"
            )
        normalized_raw = hybrid_raw / score_scale if score_scale > 0 else 0.0
        if normalized_raw < 0.0:
            normalized_raw = 0.0
        elif normalized_raw > 1.0:
            normalized_raw = 1.0
        candidates.append(
            {
                "job_id": profile.job_id,
                "bm25_raw": _round_score(raw_bm25),
                "bm25_component": _round_score(bm25_components[index]),
                "bm25_rank": bm25_ranks[index],
                "vector_similarity": _round_score(cosine),
                "vector_component": _round_score(vector_components[index]),
                "vector_rank": vector_ranks[index],
                "hybrid_score": _round_score(hybrid_raw),
                "hybrid_normalized": _round_score(normalized_raw),
            }
        )
    candidates.sort(key=lambda item: (-item["hybrid_score"], item["job_id"]))
    best_score = candidates[0]["hybrid_score"] if candidates else 0.0
    minimum = float(cfg["min_hybrid_score"])
    if best_score < minimum:
        return abstained("insufficient_signal", best_score)
    return RetrievalResult(
        retrieval_version=cfg["retrieval_version"],
        fusion_method=method,
        query_skills=tuple(known_skills),
        unknown_skills=unknown_skills,
        candidates=tuple(candidates[:resolved_top_n]),
        abstained=False,
        abstention_reason=None,
        best_hybrid_score=best_score,
        filters_applied=copy.deepcopy(filters_applied),
    )
