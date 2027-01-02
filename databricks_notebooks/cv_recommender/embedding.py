"""Deterministic SVD embeddings over skill/role co-occurrence (spec 017, T-04).

Pure standard library reference path (seeded Jacobi symmetric
eigen-decomposition of the smaller Gram matrix) with an optional ``numpy``
accelerator imported lazily/optionally; ``numpy`` is never required. Both
backends apply the same singular-vector orientation convention (the component
with the largest absolute value on the skill side is positive; ties pick the
first index) and the same deterministic quantization (round half away from
zero at ``scale``), so the synthetic fixture yields identical integer vectors.
No network, Spark or disk access happens during calculation.
"""
from __future__ import annotations

import copy
import math
import random
from typing import Any, Mapping, Sequence

from cv_recommender import features, schema
from cv_recommender.taxonomy import Taxonomy, get_default_taxonomy

try:  # Optional accelerator; importing the recommender never requires numpy.
    import numpy as _np  # type: ignore
except Exception:  # pragma: no cover - exercised when numpy is absent
    _np = None

SUPPORTED_BACKENDS = ("pure", "numpy", "auto")


# --- Configuration ---------------------------------------------------------
def _resolve_config(config: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if config is None:
        return features.get_default_features_config()
    errors = features.validate_features_config(config)
    if errors:
        raise features.FeaturesError("configuración de features inválida: " + "; ".join(errors))
    return config


def _check_taxonomy_coherence(config: Mapping[str, Any], taxonomy: Taxonomy) -> None:
    if config["taxonomy_version"] != taxonomy.taxonomy_version:
        raise features.FeaturesError(
            "configuración incoherente: taxonomy_version de features "
            f"'{config['taxonomy_version']}' no coincide con la taxonomía "
            f"'{taxonomy.taxonomy_version}'"
        )


def _resolve_backend(backend: str) -> str:
    if backend not in SUPPORTED_BACKENDS:
        raise features.FeaturesError(
            "backend no soportado: usa 'pure', 'numpy' o 'auto'"
        )
    if backend == "numpy":
        if _np is None:
            raise features.FeaturesError(
                "numpy no está disponible; usa el backend puro"
            )
        return "numpy"
    if backend == "auto":
        return "numpy" if _np is not None else "pure"
    return "pure"


# --- Pure-stdlib linear algebra -------------------------------------------
def _jacobi_eigh(
    matrix: Sequence[Sequence[float]],
    max_iters: int,
    tolerance: float,
    seed: int,
) -> tuple[list[float], list[list[float]]]:
    """Deterministic cyclic Jacobi eigendecomposition of a symmetric matrix.

    Returns ``(eigenvalues, eigenvectors)`` where ``eigenvectors[i][j]`` is
    component ``i`` of eigenvector ``j``. The seeded RNG only shuffles the
    pivot rotation order deterministically, which removes ambiguity in
    degenerate subspaces.
    """
    size = len(matrix)
    a = [list(row) for row in matrix]
    vectors = [[1.0 if row == col else 0.0 for col in range(size)] for row in range(size)]
    if size < 2:
        return [a[index][index] for index in range(size)], vectors
    pairs = [(p, q) for p in range(size) for q in range(p + 1, size)]
    rng = random.Random(seed)
    threshold = tolerance / float(size * size)
    for _ in range(max_iters):
        order = list(pairs)
        rng.shuffle(order)
        off_max = 0.0
        for p, q in order:
            value = abs(a[p][q])
            if value > off_max:
                off_max = value
        if off_max <= tolerance:
            break
        for p, q in order:
            apq = a[p][q]
            if abs(apq) <= threshold:
                continue
            app = a[p][p]
            aqq = a[q][q]
            tau = (aqq - app) / (2.0 * apq)
            if tau >= 0.0:
                t = 1.0 / (tau + math.sqrt(1.0 + tau * tau))
            else:
                t = -1.0 / (-tau + math.sqrt(1.0 + tau * tau))
            c = 1.0 / math.sqrt(1.0 + t * t)
            s = t * c
            for k in range(size):
                if k == p or k == q:
                    continue
                akp = a[k][p]
                akq = a[k][q]
                new_kp = c * akp - s * akq
                new_kq = s * akp + c * akq
                a[k][p] = new_kp
                a[p][k] = new_kp
                a[k][q] = new_kq
                a[q][k] = new_kq
            a[p][p] = c * c * app - 2.0 * s * c * apq + s * s * aqq
            a[q][q] = s * s * app + 2.0 * s * c * apq + c * c * aqq
            a[p][q] = 0.0
            a[q][p] = 0.0
            for row in range(size):
                vip = vectors[row][p]
                viq = vectors[row][q]
                vectors[row][p] = c * vip - s * viq
                vectors[row][q] = s * vip + c * viq
    return [a[index][index] for index in range(size)], vectors


def _orient(u: list[float], v: list[float]) -> tuple[list[float], list[float]]:
    """Fix the singular-vector sign ambiguity deterministically.

    The component with the largest absolute value in ``u`` (first index on
    ties) is made positive; the same sign flip is applied to ``v`` so the
    singular pair stays coherent.
    """
    pivot = 0
    best = -1.0
    for index, value in enumerate(u):
        magnitude = abs(value)
        if magnitude > best:
            best = magnitude
            pivot = index
    if best <= 0.0:
        return u, v
    if u[pivot] < 0.0:
        return [-value for value in u], [-value for value in v]
    return u, v


def _svd_pure(
    matrix: list[list[float]],
    dim: int,
    seed: int,
    max_iters: int,
    tolerance: float,
) -> tuple[list[list[float]], list[list[float]], list[float]]:
    row_count = len(matrix)
    col_count = len(matrix[0]) if row_count else 0
    skill_raw = [[0.0] * dim for _ in range(row_count)]
    role_raw = [[0.0] * dim for _ in range(col_count)]
    sigmas = [0.0] * dim
    if row_count == 0 or col_count == 0:
        return skill_raw, role_raw, sigmas
    if col_count <= row_count:
        gram = [[0.0] * col_count for _ in range(col_count)]
        for row in matrix:
            for p in range(col_count):
                rp = row[p]
                if rp == 0.0:
                    continue
                for q in range(p, col_count):
                    gram[p][q] += rp * row[q]
        for p in range(col_count):
            for q in range(p):
                gram[p][q] = gram[q][p]
        values, vectors = _jacobi_eigh(gram, max_iters, tolerance, seed)
        order = sorted(range(col_count), key=lambda index: (-values[index], index))
        for component in range(dim):
            if component >= len(order):
                break
            index = order[component]
            eigenvalue = values[index]
            if eigenvalue <= tolerance:
                continue
            sigma = math.sqrt(eigenvalue)
            v = [vectors[i][index] for i in range(col_count)]
            u: list[float] = []
            for row in matrix:
                total = 0.0
                for j in range(col_count):
                    total += row[j] * v[j]
                u.append(total / sigma)
            u, v = _orient(u, v)
            sigmas[component] = sigma
            for i in range(row_count):
                skill_raw[i][component] = u[i] * sigma
            for j in range(col_count):
                role_raw[j][component] = v[j] * sigma
    else:
        gram = [[0.0] * row_count for _ in range(row_count)]
        for p in range(row_count):
            row_p = matrix[p]
            for q in range(p, row_count):
                row_q = matrix[q]
                total = 0.0
                for k in range(col_count):
                    total += row_p[k] * row_q[k]
                gram[p][q] = total
                gram[q][p] = total
        values, vectors = _jacobi_eigh(gram, max_iters, tolerance, seed)
        order = sorted(range(row_count), key=lambda index: (-values[index], index))
        for component in range(dim):
            if component >= len(order):
                break
            index = order[component]
            eigenvalue = values[index]
            if eigenvalue <= tolerance:
                continue
            sigma = math.sqrt(eigenvalue)
            u = [vectors[i][index] for i in range(row_count)]
            v: list[float] = []
            for j in range(col_count):
                total = 0.0
                for i in range(row_count):
                    total += matrix[i][j] * u[i]
                v.append(total / sigma)
            u, v = _orient(u, v)
            sigmas[component] = sigma
            for i in range(row_count):
                skill_raw[i][component] = u[i] * sigma
            for j in range(col_count):
                role_raw[j][component] = v[j] * sigma
    return skill_raw, role_raw, sigmas


def _svd_numpy(
    matrix: list[list[float]],
    dim: int,
    tolerance: float,
) -> tuple[list[list[float]], list[list[float]], list[float]]:
    np_mod = _np
    row_count = len(matrix)
    col_count = len(matrix[0]) if row_count else 0
    skill_raw = [[0.0] * dim for _ in range(row_count)]
    role_raw = [[0.0] * dim for _ in range(col_count)]
    sigmas = [0.0] * dim
    if row_count == 0 or col_count == 0:
        return skill_raw, role_raw, sigmas
    array = np_mod.asarray(matrix, dtype="float64")
    u_matrix, s_values, vh_matrix = np_mod.linalg.svd(array, full_matrices=False)
    available = len(s_values)
    for component in range(dim):
        if component >= available:
            break
        sigma = float(s_values[component])
        if sigma <= 0.0 or sigma * sigma <= tolerance:
            continue
        u = [float(value) for value in u_matrix[:, component]]
        v = [float(value) for value in vh_matrix[component, :]]
        u, v = _orient(u, v)
        sigmas[component] = sigma
        for i in range(row_count):
            skill_raw[i][component] = u[i] * sigma
        for j in range(col_count):
            role_raw[j][component] = v[j] * sigma
    return skill_raw, role_raw, sigmas


def _quantize(value: float, scale: int) -> int:
    """Deterministic round-half-away-from-zero quantization to an integer."""
    scaled = value * scale
    if scaled >= 0.0:
        rounded = math.floor(scaled + 0.5)
    else:
        rounded = math.ceil(scaled - 0.5)
    if rounded == 0:
        return 0
    return int(rounded)


# --- Public API ------------------------------------------------------------
def _validate_cooccurrence(
    cooccurrence: Any,
) -> tuple[list[str], list[str], list[list[float]]]:
    if not isinstance(cooccurrence, Mapping):
        raise features.FeaturesError("co-ocurrencia inválida: debe ser un objeto JSON")
    for key in ("skills", "roles", "matrix"):
        if key not in cooccurrence:
            raise features.FeaturesError(
                f"co-ocurrencia inválida: falta la clave obligatoria {key}"
            )
    skills = cooccurrence["skills"]
    roles = cooccurrence["roles"]
    matrix = cooccurrence["matrix"]
    if isinstance(skills, (str, bytes)) or not isinstance(skills, Sequence):
        raise features.FeaturesError("co-ocurrencia inválida: skills debe ser una lista")
    if isinstance(roles, (str, bytes)) or not isinstance(roles, Sequence):
        raise features.FeaturesError("co-ocurrencia inválida: roles debe ser una lista")
    if isinstance(matrix, (str, bytes)) or not isinstance(matrix, Sequence):
        raise features.FeaturesError("co-ocurrencia inválida: matrix debe ser una lista")
    if len(matrix) != len(skills):
        raise features.FeaturesError(
            "co-ocurrencia inválida: matrix debe tener una fila por skill"
        )
    converted: list[list[float]] = []
    for row_index, row in enumerate(matrix):
        if isinstance(row, (str, bytes)) or not isinstance(row, Sequence):
            raise features.FeaturesError(
                f"co-ocurrencia inválida: matrix[{row_index}] debe ser una lista"
            )
        if len(row) != len(roles):
            raise features.FeaturesError(
                f"co-ocurrencia inválida: matrix[{row_index}] debe tener una columna por rol"
            )
        converted_row: list[float] = []
        for column_index, value in enumerate(row):
            if not schema.is_number(value) or value < 0:
                raise features.FeaturesError(
                    "co-ocurrencia inválida: "
                    f"matrix[{row_index}][{column_index}] debe ser un número finito >= 0"
                )
            converted_row.append(float(value))
        converted.append(converted_row)
    return list(skills), list(roles), converted


def fit_svd(
    cooccurrence: Mapping[str, Any],
    config: Mapping[str, Any] | None = None,
    backend: str = "pure",
) -> dict:
    """Fit truncated SVD embeddings for skills and roles from co-occurrence.

    Returns ``{"skill", "role", "singular_values", "embedding_dim", "seed",
    "scale", "backend"}`` where ``skill`` and ``role`` are integer matrices of
    width ``embedding_dim`` aligned with the input ``skills`` and ``roles``.
    """
    cfg = _resolve_config(config)
    embedding_config = cfg["embedding"]
    dim = embedding_config["dim"]
    seed = embedding_config["seed"]
    scale = embedding_config["scale"]
    max_iters = embedding_config["max_iters"]
    tolerance = float(embedding_config["tolerance"])
    skills, roles, matrix = _validate_cooccurrence(cooccurrence)
    resolved = _resolve_backend(backend)
    if not skills or not roles:
        skill_raw = [[0.0] * dim for _ in skills]
        role_raw = [[0.0] * dim for _ in roles]
        sigmas = [0.0] * dim
    elif resolved == "pure":
        skill_raw, role_raw, sigmas = _svd_pure(matrix, dim, seed, max_iters, tolerance)
    else:
        skill_raw, role_raw, sigmas = _svd_numpy(matrix, dim, tolerance)
    return {
        "skill": [[_quantize(value, scale) for value in row] for row in skill_raw],
        "role": [[_quantize(value, scale) for value in row] for row in role_raw],
        "singular_values": [float(value) for value in sigmas],
        "embedding_dim": dim,
        "seed": seed,
        "scale": scale,
        "backend": resolved,
    }


def build_embeddings(
    profiles: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy | None = None,
    config: Mapping[str, Any] | None = None,
    backend: str = "pure",
) -> dict:
    """Build reproducible skill/role embeddings with their metadata."""
    tax = taxonomy if taxonomy is not None else get_default_taxonomy()
    cfg = _resolve_config(config)
    _check_taxonomy_coherence(cfg, tax)
    profile_list = features.build_offer_profiles(profiles, tax)
    cooccurrence = features.skill_role_cooccurrence(profile_list, tax)
    fitted = fit_svd(cooccurrence, config=cfg, backend=backend)
    return {
        "features_version": cfg["features_version"],
        "taxonomy_version": tax.taxonomy_version,
        "embedding_dim": fitted["embedding_dim"],
        "seed": fitted["seed"],
        "scale": fitted["scale"],
        "backend": fitted["backend"],
        "role_vocab": list(cooccurrence["roles"]),
        "singular_values": fitted["singular_values"],
        "embeddings": {"skill": fitted["skill"], "role": fitted["role"]},
    }


def build_model_sections(
    profiles: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy | None = None,
    config: Mapping[str, Any] | None = None,
    backend: str = "pure",
    ranking_weights: Mapping[str, Any] | None = None,
) -> dict:
    """Assemble contract-compatible ``model`` sections plus feature metadata.

    The returned mapping has the metadata keys ``features_version``,
    ``taxonomy_version``, ``embedding_dim``, ``seed`` and ``backend`` plus the
    ``model`` payload (``skill_vocab``, ``skill_aliases``, categorical vocabs,
    ``embeddings``, ``bm25``, ``offer_index`` and optional ``ranking_weights``).
    The payload is scanned for forbidden keys/values before returning.
    """
    tax = taxonomy if taxonomy is not None else get_default_taxonomy()
    cfg = _resolve_config(config)
    _check_taxonomy_coherence(cfg, tax)
    profile_list = features.build_offer_profiles(profiles, tax)
    if ranking_weights is None:
        ranking_payload = None
    else:
        if not isinstance(ranking_weights, Mapping):
            raise features.FeaturesError("ranking_weights debe ser un objeto JSON")
        ranking_payload = copy.deepcopy(dict(ranking_weights))
    tokens = features.tokenize_profiles(profile_list, tax)
    bm25 = features.bm25_stats(tokens, config=cfg, taxonomy=tax)
    embeddings = build_embeddings(profile_list, taxonomy=tax, config=cfg, backend=backend)
    offer_index = features.build_offer_index(profile_list, taxonomy=tax)
    model: dict[str, Any] = {
        "skill_vocab": tax.skill_vocab(),
        "skill_aliases": tax.skill_aliases(),
        "role_vocab": list(embeddings["role_vocab"]),
        "country_vocab": sorted(
            {profile.country for profile in profile_list if profile.country is not None}
        ),
        "work_mode_vocab": sorted(
            {profile.work_mode for profile in profile_list if profile.work_mode is not None}
        ),
        "seniority_vocab": sorted(
            {profile.seniority for profile in profile_list if profile.seniority is not None}
        ),
        "embeddings": embeddings["embeddings"],
        "bm25": bm25,
        "offer_index": offer_index,
    }
    if ranking_payload is not None:
        model["ranking_weights"] = ranking_payload
    payload = {
        "features_version": embeddings["features_version"],
        "taxonomy_version": embeddings["taxonomy_version"],
        "embedding_dim": embeddings["embedding_dim"],
        "seed": embeddings["seed"],
        "backend": embeddings["backend"],
        "model": model,
    }
    features.assert_no_internal_text(payload)
    return payload
