"""Deterministic offer profiles and lexical features for the CV recommender (spec 017, T-04).

Pure standard library and offline. Offer profiles are built only from the
structured public fields of the export (canonical skills, role, seniority,
country, work mode, salary and posted date); internal offer text
(``description_clean``), presentation fields (``title``, ``company_name``,
``job_url``) and offer provenance (``source_scraper``) are ignored even when
present in the input record. BM25/IDF
statistics, skill-role co-occurrence, the contract-shaped offer index, offline
coverage metrics and the forbidden-content scanner are deterministic and
side-effect free. The scanner reuses the versioned contract denylist read-only.
"""
from __future__ import annotations

import copy
import functools
import json
import math
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from cv_recommender import contract, schema
from cv_recommender.taxonomy import (
    TAXONOMY_VERSION,
    SUPPORTED_TAXONOMY_VERSIONS,
    Taxonomy,
    get_default_taxonomy,
)

# Since T-17 the default features config is v2 (activated with taxonomy v2).
FEATURES_VERSION = "v2"
# Versioned features configs supported by the loaders; v1 stays selectable for
# rollback and legacy fixtures.
FEATURES_VERSIONS = ("v1", "v2")
FEATURES_CONFIG_FILENAMES = {"v1": "features_v1.json", "v2": "features_v2.json"}
FEATURES_CONFIG_FILENAME = FEATURES_CONFIG_FILENAMES[FEATURES_VERSION]
# Each features version is bound to one taxonomy version (coherence check).
FEATURES_TAXONOMY_VERSIONS = {"v1": "v1", "v2": "v2"}
CONFIG_DIR = Path(__file__).resolve().parent / "config"
MAX_VOCAB_LABEL_LENGTH = 80

ROLE_TOKEN_PREFIX = "role:"
SENIORITY_TOKEN_PREFIX = "seniority:"
COUNTRY_TOKEN_PREFIX = "country:"
WORK_MODE_TOKEN_PREFIX = "work_mode:"

SEGMENT_FIELDS = ("role_category", "seniority", "country")
UNSPECIFIED_SEGMENT = "unspecified"

_PLACEHOLDER_LABELS = frozenset({"unknown", "(not specified)", "none", "null"})
_REQUIRED_RECORD_KEYS = ("job_id", "role_category", "skills")
_OFFER_INDEX_TEXT_FIELDS = (
    "role_category",
    "seniority",
    "country",
    "work_mode",
    "employment_type",
)
_OFFER_INDEX_SALARY_FIELDS = ("salary_min_eur", "salary_max_eur")
_HEX_VALUE_FIELDS = frozenset({"content_sha256", "artifact_sha256", "git_commit"})
_HEX_VALUE_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")
VOCABULARY_MAP_PATHS = frozenset(
    {
        "model.skill_aliases",
        "model.bm25.idf",
        "model.bm25.doc_freq",
        "skill_aliases",
        "bm25.idf",
        "bm25.doc_freq",
    }
)


class FeaturesError(ValueError):
    """Readable features/configuration error (user-facing message in Spanish)."""


# --- Features configuration ------------------------------------------------
def _reject_duplicate_keys(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise ValueError("clave JSON duplicada")
        seen.add(key)
    return dict(pairs)


def _reject_constant(value):
    raise ValueError(f"valor numérico no finito no permitido: {value}")


def _validate_bm25_config(value: Any, prefix: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    allowed = {"k1", "b"}
    for key in ("k1", "b"):
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in allowed:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if "k1" in value:
        k1 = value["k1"]
        if not schema.is_number(k1) or k1 <= 0:
            errors.append(f"{prefix}.k1: debe ser un número finito > 0")
    if "b" in value:
        b = value["b"]
        if not schema.is_number(b) or b < 0 or b > 1:
            errors.append(f"{prefix}.b: debe ser un número finito entre 0 y 1")
    return errors


def _validate_embedding_config(value: Any, prefix: str) -> list[str]:
    errors: list[str] = []
    if not isinstance(value, dict):
        return [f"{prefix}: debe ser un objeto JSON"]
    required = ("dim", "seed", "scale", "max_iters", "tolerance")
    for key in required:
        if key not in value:
            errors.append(f"{prefix}.{key}: campo obligatorio ausente")
    for key in value:
        if key not in required:
            errors.append(f"{prefix}.{key}: campo no permitido")
    if "dim" in value:
        dim = value["dim"]
        if not schema.is_int(dim) or dim <= 0:
            errors.append(f"{prefix}.dim: debe ser un entero > 0")
    if "seed" in value:
        seed = value["seed"]
        if not schema.is_int(seed):
            errors.append(f"{prefix}.seed: debe ser un entero")
    if "scale" in value:
        scale = value["scale"]
        if not schema.is_int(scale) or scale <= 0:
            errors.append(f"{prefix}.scale: debe ser un entero > 0")
    if "max_iters" in value:
        max_iters = value["max_iters"]
        if not schema.is_int(max_iters) or max_iters <= 0:
            errors.append(f"{prefix}.max_iters: debe ser un entero > 0")
    if "tolerance" in value:
        tolerance = value["tolerance"]
        if not schema.is_number(tolerance) or tolerance <= 0:
            errors.append(f"{prefix}.tolerance: debe ser un número finito > 0")
    return errors


def validate_features_config(payload: Any, source: str = FEATURES_CONFIG_FILENAME) -> list[str]:
    """Validate the versioned features configuration and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    allowed = {"features_version", "taxonomy_version", "bm25", "embedding"}
    for key in ("features_version", "taxonomy_version", "bm25", "embedding"):
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in allowed:
            errors.append(f"{source}.{key}: campo no permitido")
    features_version = payload.get("features_version")
    if "features_version" in payload and features_version not in FEATURES_VERSIONS:
        errors.append(
            f"{source}.features_version: debe ser uno de {', '.join(FEATURES_VERSIONS)}"
        )
    taxonomy_version = payload.get("taxonomy_version")
    if "taxonomy_version" in payload:
        if taxonomy_version not in SUPPORTED_TAXONOMY_VERSIONS:
            errors.append(
                f"{source}.taxonomy_version: debe ser uno de "
                f"{', '.join(SUPPORTED_TAXONOMY_VERSIONS)}"
            )
        elif features_version in FEATURES_VERSIONS:
            expected_taxonomy = FEATURES_TAXONOMY_VERSIONS[features_version]
            if taxonomy_version != expected_taxonomy:
                errors.append(
                    f"{source}.taxonomy_version: debe ser '{expected_taxonomy}' "
                    f"para features_version '{features_version}'"
                )
    if "bm25" in payload:
        errors.extend(_validate_bm25_config(payload["bm25"], f"{source}.bm25"))
    if "embedding" in payload:
        errors.extend(_validate_embedding_config(payload["embedding"], f"{source}.embedding"))
    return errors


def load_features_config(
    config_dir: Path | str | None = None, features_version: str = FEATURES_VERSION
) -> dict:
    """Load and validate ``features_v1.json``/``features_v2.json`` strictly.

    The default version is ``v2``; ``v1`` remains selectable explicitly. The
    chosen file must declare its own version and the coherent taxonomy version.
    """
    if features_version not in FEATURES_VERSIONS:
        raise FeaturesError(
            "features_version no soportada: usa " + " o ".join(FEATURES_VERSIONS)
        )
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / FEATURES_CONFIG_FILENAMES[features_version]
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise FeaturesError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as exc:
        raise FeaturesError(f"{path.name}: JSON no válido ({exc.msg})") from None
    except ValueError as exc:
        raise FeaturesError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_features_config(payload, path.name)
    if errors:
        raise FeaturesError("; ".join(errors))
    if payload["features_version"] != features_version:
        raise FeaturesError(
            f"{path.name}.features_version: el fichero declara "
            f"'{payload['features_version']}' y se esperaba '{features_version}'"
        )
    return payload


@functools.lru_cache(maxsize=len(FEATURES_VERSIONS))
def _bundled_features_config(features_version: str = FEATURES_VERSION) -> dict:
    return load_features_config(CONFIG_DIR, features_version)


def get_default_features_config() -> dict:
    """Return an independent copy of the bundled default (v2) features config."""
    return copy.deepcopy(_bundled_features_config(FEATURES_VERSION))


def get_features_config(features_version: str = FEATURES_VERSION) -> dict:
    """Return an independent copy of the bundled configuration for a version."""
    if features_version not in FEATURES_VERSIONS:
        raise FeaturesError(
            "features_version no soportada: usa " + " o ".join(FEATURES_VERSIONS)
        )
    return copy.deepcopy(_bundled_features_config(features_version))


def _resolve_config(config: dict | None) -> dict:
    if config is None:
        return get_default_features_config()
    errors = validate_features_config(config)
    if errors:
        raise FeaturesError("; ".join(errors))
    return config


# --- Offer profiles --------------------------------------------------------
def _optional_label(value: Any) -> Any:
    if value is None or not isinstance(value, str):
        return value
    label = value.strip()
    if not label or label.lower() in _PLACEHOLDER_LABELS:
        return None
    return label


def build_offer_profile(record: Mapping[str, Any], taxonomy: Taxonomy | None = None) -> schema.OfferProfile:
    """Build a validated ``OfferProfile`` from a gold/fixture-like record.

    Only the structured public fields are read. Decoy fields such as
    ``description_clean``, ``title``, ``company_name``, ``job_url`` or
    ``source_scraper`` are ignored. Raw skills are resolved to canonical
    taxonomy names: an exact canonical match is accepted as-is (so
    case-sensitive names such as ``Go``/``R`` require their exact casing);
    otherwise the value is matched case-insensitively with ``str.casefold()``
    against the canonical names that are not case-sensitive in the taxonomy
    (e.g. ``python`` -> ``Python``). Non-catalog skills are dropped, and the
    resolved canonical skills are deduplicated in taxonomy order.
    """
    if not isinstance(record, Mapping):
        raise FeaturesError("registro de oferta inválido: debe ser un objeto JSON")
    missing = [key for key in _REQUIRED_RECORD_KEYS if key not in record]
    if missing:
        raise FeaturesError(
            "registro de oferta inválido: faltan campos obligatorios: " + ", ".join(missing)
        )
    raw_skills = record["skills"]
    if isinstance(raw_skills, (str, bytes)) or not isinstance(raw_skills, Sequence):
        raise FeaturesError("registro de oferta inválido: skills debe ser una lista")
    for index, skill in enumerate(raw_skills):
        if not isinstance(skill, str):
            raise FeaturesError(
                f"registro de oferta inválido: skills[{index}] debe ser una cadena"
            )
    tax = taxonomy if taxonomy is not None else get_default_taxonomy()
    canonical_names = tax.skill_names
    canonical = set(canonical_names)
    # Case-insensitive index of canonical names that are not case-sensitive.
    # Collisions would be resolved deterministically by keeping the first
    # canonical name in taxonomy order (taxonomy v1 has no collisions).
    folded_names: dict[str, str] = {}
    for name in canonical_names:
        if tax.is_case_sensitive(name):
            continue
        folded_names.setdefault(name.casefold(), name)
    wanted: set[str] = set()
    for skill in raw_skills:
        if skill in canonical:
            wanted.add(skill)
            continue
        resolved = folded_names.get(skill.casefold())
        if resolved is not None:
            wanted.add(resolved)
    skills = [name for name in canonical_names if name in wanted]

    raw_profile = {
        "job_id": record.get("job_id"),
        "role_category": record.get("role_category"),
        "skills": skills,
        "seniority": _optional_label(record.get("seniority")),
        "country": _optional_label(record.get("country")),
        "work_mode": _optional_label(record.get("work_mode")),
        "salary_min_eur": record.get("salary_min_eur"),
        "salary_max_eur": record.get("salary_max_eur"),
        "posted_date": record.get("posted_date"),
        "employment_type": _optional_label(record.get("employment_type")),
    }
    errors = schema.validate_offer_profile(raw_profile)
    if errors:
        raise FeaturesError("perfil de oferta inválido: " + "; ".join(errors))
    return schema.OfferProfile(
        job_id=raw_profile["job_id"],
        role_category=raw_profile["role_category"],
        skills=tuple(raw_profile["skills"]),
        seniority=raw_profile["seniority"],
        country=raw_profile["country"],
        work_mode=raw_profile["work_mode"],
        salary_min_eur=raw_profile["salary_min_eur"],
        salary_max_eur=raw_profile["salary_max_eur"],
        posted_date=raw_profile["posted_date"],
        employment_type=raw_profile["employment_type"],
    )


def build_offer_profiles(
    records: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy | None = None,
) -> list[schema.OfferProfile]:
    """Build profiles from raw records, passing existing ``OfferProfile`` items through."""
    tax = taxonomy if taxonomy is not None else get_default_taxonomy()
    profiles: list[schema.OfferProfile] = []
    for item in records:
        if isinstance(item, schema.OfferProfile):
            profiles.append(item)
        elif isinstance(item, Mapping):
            profiles.append(build_offer_profile(item, tax))
        else:
            raise FeaturesError("cada oferta debe ser una OfferProfile o un objeto JSON")
    return profiles


# --- Tokens ----------------------------------------------------------------
def _validate_token(token: str, origin: str) -> str:
    if not isinstance(token, str) or not token.strip():
        raise FeaturesError(f"{origin}: el token no puede ser vacío ni no textual")
    if "\n" in token or "\r" in token:
        raise FeaturesError(f"{origin}: el token no puede contener saltos de línea")
    if len(token) > MAX_VOCAB_LABEL_LENGTH:
        raise FeaturesError(f"{origin}: el token supera {MAX_VOCAB_LABEL_LENGTH} caracteres")
    return token


def _categorical_token(prefix: str, value: Any) -> str:
    if not isinstance(value, str):
        raise FeaturesError("token categórico: el valor debe ser una cadena")
    label = value.strip()
    if not label:
        raise FeaturesError("token categórico: el valor no puede estar vacío")
    return _validate_token(prefix + label, "token categórico")


def offer_tokens(profile: schema.OfferProfile) -> list[str]:
    """Return the deterministic BM25 document tokens of an offer profile.

    The closed public vocabulary contains canonical skills plus prefixed
    categorical tokens for ``role_category`` (always present) and for
    non-null ``seniority``, ``country`` and ``work_mode``. Free text and
    presentation fields are never tokenized.
    """
    if not isinstance(profile, schema.OfferProfile):
        raise TypeError("el perfil debe ser una OfferProfile")
    tokens: list[str] = []
    seen: set[str] = set()
    for skill in profile.skills:
        token = _validate_token(skill, "skill")
        if token not in seen:
            seen.add(token)
            tokens.append(token)
    categorical = (
        (ROLE_TOKEN_PREFIX, profile.role_category, True),
        (SENIORITY_TOKEN_PREFIX, profile.seniority, False),
        (COUNTRY_TOKEN_PREFIX, profile.country, False),
        (WORK_MODE_TOKEN_PREFIX, profile.work_mode, False),
    )
    for prefix, value, required in categorical:
        if value is None:
            if required:
                raise FeaturesError("role_category: no puede ser nulo")
            continue
        token = _categorical_token(prefix, value)
        if token not in seen:
            seen.add(token)
            tokens.append(token)
    return tokens


def tokenize_profiles(
    profiles: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy | None = None,
) -> list[list[str]]:
    """Tokenize profiles (or raw records) into deterministic token documents."""
    profile_list = build_offer_profiles(profiles, taxonomy)
    return [offer_tokens(profile) for profile in profile_list]


# --- BM25/IDF --------------------------------------------------------------
def _token_documents(
    items: Sequence[Any], taxonomy: Taxonomy | None = None
) -> list[list[str]]:
    item_list = list(items)
    if all(isinstance(item, (list, tuple)) for item in item_list):
        documents: list[list[str]] = []
        for doc_index, doc in enumerate(item_list):
            tokens: list[str] = []
            for token_index, token in enumerate(doc):
                if not isinstance(token, str) or not token:
                    raise FeaturesError(
                        f"documento {doc_index}, token {token_index}: debe ser una cadena no vacía"
                    )
                tokens.append(token)
            documents.append(tokens)
        return documents
    return tokenize_profiles(item_list, taxonomy)


def _bm25_params(config: dict | None) -> tuple[float, float]:
    cfg = _resolve_config(config)
    bm25 = cfg["bm25"]
    return float(bm25["k1"]), float(bm25["b"])


def bm25_stats(
    items: Sequence[Any],
    config: dict | None = None,
    taxonomy: Taxonomy | None = None,
) -> dict:
    """Compute deterministic BM25 statistics over profiles or token documents.

    ``idf`` uses the positive Okapi BM25 form
    ``ln(1 + (N - df + 0.5) / (df + 0.5))``; only tokens with ``df >= 1`` are
    included and ``doc_freq``/``idf`` keys are sorted. An empty corpus returns
    empty maps and ``avg_len`` 0.0.
    """
    k1, b = _bm25_params(config)
    documents = _token_documents(items, taxonomy)
    doc_count = len(documents)
    avg_len = (sum(len(doc) for doc in documents) / doc_count) if doc_count else 0.0
    counts: dict[str, int] = {}
    for doc in documents:
        for token in sorted(set(doc)):
            counts[token] = counts.get(token, 0) + 1
    idf: dict[str, float] = {}
    doc_freq: dict[str, int] = {}
    for token in sorted(counts):
        df = counts[token]
        doc_freq[token] = int(df)
        idf[token] = math.log(1.0 + (doc_count - df + 0.5) / (df + 0.5))
    return {
        "idf": idf,
        "doc_freq": doc_freq,
        "avg_len": float(avg_len),
        "k1": k1,
        "b": b,
    }


def bm25_score(
    query_tokens: Sequence[str],
    document_tokens: Sequence[str],
    stats: Mapping[str, Any],
    query_weights: Mapping[str, float] | None = None,
) -> float:
    """Score a tokenized document against query tokens with BM25.

    ``query_weights`` optionally multiplies each query token contribution by a
    finite non-negative weight (absent or ``None`` means uniform weight 1.0),
    used by the ``idf`` skill weighting of ``retrieval.py``.
    """
    if not isinstance(stats, Mapping):
        raise TypeError("stats debe ser un objeto de estadísticas BM25")
    try:
        idf = stats["idf"]
        avg_len = float(stats["avg_len"])
        k1 = float(stats["k1"])
        b = float(stats["b"])
    except (KeyError, TypeError, ValueError):
        raise FeaturesError("stats BM25 inválido: faltan idf, avg_len, k1 o b") from None
    if not isinstance(idf, Mapping):
        raise FeaturesError("stats BM25 inválido: idf debe ser un mapa")
    if query_weights is not None and not isinstance(query_weights, Mapping):
        raise FeaturesError("query_weights debe ser un mapa token -> peso")
    query = list(query_tokens)
    document = list(document_tokens)
    if not query or not document or avg_len <= 0:
        return 0.0
    frequencies: dict[str, int] = {}
    for token in document:
        frequencies[token] = frequencies.get(token, 0) + 1
    doc_len = len(document)
    score = 0.0
    for token in query:
        idf_value = idf.get(token)
        if idf_value is None:
            continue
        tf = frequencies.get(token, 0)
        if not tf:
            continue
        denominator = tf + k1 * (1.0 - b + b * doc_len / avg_len)
        if denominator <= 0:
            continue
        weight = 1.0
        if query_weights is not None and token in query_weights:
            weight = query_weights[token]
            if not schema.is_number(weight) or weight < 0:
                raise FeaturesError("query_weights inválido: los pesos deben ser finitos >= 0")
            weight = float(weight)
        score += weight * float(idf_value) * (tf * (k1 + 1.0)) / denominator
    return float(score)


# --- Skill/role co-occurrence ---------------------------------------------
def skill_role_cooccurrence(
    profiles: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy | None = None,
    role_vocab: Sequence[str] | None = None,
) -> dict:
    """Count canonical skill/role co-occurrences per offer (skills in taxonomy order)."""
    tax = taxonomy if taxonomy is not None else get_default_taxonomy()
    profile_list = build_offer_profiles(profiles, tax)
    skill_names = list(tax.skill_names)
    skill_index = {name: index for index, name in enumerate(skill_names)}
    if role_vocab is None:
        roles = sorted({profile.role_category for profile in profile_list})
    else:
        if isinstance(role_vocab, (str, bytes)) or not isinstance(role_vocab, Sequence):
            raise FeaturesError("role_vocab debe ser una lista de roles")
        roles = list(role_vocab)
        for index, role in enumerate(roles):
            if not isinstance(role, str) or not role:
                raise FeaturesError(f"role_vocab[{index}]: debe ser una cadena no vacía")
        if len(set(roles)) != len(roles):
            raise FeaturesError("role_vocab no puede contener roles duplicados")
    role_index = {role: index for index, role in enumerate(roles)}
    matrix = [[0 for _ in roles] for _ in skill_names]
    for profile in profile_list:
        column = role_index.get(profile.role_category)
        if column is None:
            continue
        profile_skills = sorted(
            {skill for skill in profile.skills if skill in skill_index},
            key=skill_index.__getitem__,
        )
        for skill in profile_skills:
            matrix[skill_index[skill]][column] += 1
    return {"skills": skill_names, "roles": roles, "matrix": matrix}


# --- Contract-shaped offer index ------------------------------------------
def build_offer_index(
    profiles: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy | None = None,
) -> list[dict]:
    """Build the contract-shaped, job_id-sorted ``model.offer_index`` list.

    Null optional fields are omitted; ``skill_ids`` references the ids of
    ``taxonomy.skill_vocab()`` and is always present (possibly empty).
    Presentation and internal text fields are never copied.
    """
    tax = taxonomy if taxonomy is not None else get_default_taxonomy()
    profile_list = build_offer_profiles(profiles, tax)
    id_by_name = {entry["name"]: entry["id"] for entry in tax.skill_vocab()}
    seen_ids: set[str] = set()
    ordered = sorted(profile_list, key=lambda profile: profile.job_id)
    index: list[dict] = []
    for profile in ordered:
        if profile.job_id in seen_ids:
            raise FeaturesError(f"job_id duplicado en el corpus: {profile.job_id}")
        seen_ids.add(profile.job_id)
        entry: dict[str, Any] = {"job_id": profile.job_id}
        for field in _OFFER_INDEX_TEXT_FIELDS:
            value = getattr(profile, field)
            if value is not None:
                entry[field] = value
        for field in _OFFER_INDEX_SALARY_FIELDS:
            value = getattr(profile, field)
            if value is not None:
                entry[field] = value
        if profile.posted_date is not None:
            entry["posted_date"] = profile.posted_date
        skill_ids = sorted(
            {id_by_name[skill] for skill in profile.skills if skill in id_by_name}
        )
        entry["skill_ids"] = skill_ids
        index.append(entry)
    return index


# --- Offline coverage metrics ---------------------------------------------
def _rate(numerator: int, denominator: int) -> float:
    return float(numerator) / float(denominator) if denominator else 0.0


def _salary_usable(profile: schema.OfferProfile) -> bool:
    low = profile.salary_min_eur
    high = profile.salary_max_eur
    if low is None and high is None:
        return False
    endpoints: list[float] = []
    for value in (low, high):
        if value is None:
            continue
        if not schema.is_number(value) or value < 0 or value > schema.MAX_SALARY_EUR:
            return False
        endpoints.append(float(value))
    if low is not None and high is not None and low > high:
        return False
    if len(endpoints) == 2:
        midpoint = (endpoints[0] + endpoints[1]) / 2.0
    else:
        midpoint = endpoints[0]
    return midpoint > 0


def measure_coverage(
    items: Sequence[Mapping[str, Any] | schema.OfferProfile],
    taxonomy: Taxonomy | None = None,
) -> dict:
    """Measure deterministic offline coverage metrics over offers.

    Returns offer totals, offers with at least one catalogued skill, catalogued
    skill entry coverage, offers with usable salary (midpoint in
    ``(0, 1_000_000]`` and ``min <= max``) and the same breakdown per
    ``role_category``, ``seniority`` and ``country`` (null labels map to
    ``"unspecified"``). The result is JSON-serializable and carries no PII.
    """
    tax = taxonomy if taxonomy is not None else get_default_taxonomy()
    canonical_names = set(tax.skill_names)
    segment_data: dict[str, dict[str, dict[str, int]]] = {
        field: {} for field in SEGMENT_FIELDS
    }
    total_offers = 0
    offers_with_catalog = 0
    offers_with_salary = 0
    total_skill_entries = 0
    catalog_skill_entries = 0
    for item in items:
        if isinstance(item, schema.OfferProfile):
            raw_skills = [skill for skill in item.skills if isinstance(skill, str)]
            profile = item
        elif isinstance(item, Mapping):
            raw_value = item.get("skills", [])
            if isinstance(raw_value, (str, bytes)) or not isinstance(raw_value, Sequence):
                raw_skills = []
            else:
                raw_skills = [skill for skill in raw_value if isinstance(skill, str)]
            profile = build_offer_profile(item, tax)
        else:
            raise FeaturesError("cada oferta debe ser una OfferProfile o un objeto JSON")
        total_offers += 1
        unique_raw = set(raw_skills)
        catalogued = unique_raw & canonical_names
        total_skill_entries += len(unique_raw)
        catalog_skill_entries += len(catalogued)
        has_catalog = bool(catalogued)
        has_salary = _salary_usable(profile)
        if has_catalog:
            offers_with_catalog += 1
        if has_salary:
            offers_with_salary += 1
        for field in SEGMENT_FIELDS:
            value = getattr(profile, field)
            label = UNSPECIFIED_SEGMENT if value is None else str(value)
            bucket = segment_data[field].setdefault(
                label,
                {
                    "offers": 0,
                    "offers_with_catalog_skill": 0,
                    "offers_with_usable_salary": 0,
                },
            )
            bucket["offers"] += 1
            if has_catalog:
                bucket["offers_with_catalog_skill"] += 1
            if has_salary:
                bucket["offers_with_usable_salary"] += 1
    segments: dict[str, dict[str, dict[str, float | int]]] = {}
    for field in SEGMENT_FIELDS:
        field_segments: dict[str, dict[str, float | int]] = {}
        for label in sorted(segment_data[field]):
            bucket = segment_data[field][label]
            field_segments[label] = {
                "offers": bucket["offers"],
                "offers_with_catalog_skill": bucket["offers_with_catalog_skill"],
                "offers_with_catalog_skill_rate": _rate(
                    bucket["offers_with_catalog_skill"], bucket["offers"]
                ),
                "offers_with_usable_salary": bucket["offers_with_usable_salary"],
                "salary_coverage_rate": _rate(
                    bucket["offers_with_usable_salary"], bucket["offers"]
                ),
            }
        segments[field] = field_segments
    return {
        "total_offers": total_offers,
        "offers_with_catalog_skill": offers_with_catalog,
        "offers_with_catalog_skill_rate": _rate(offers_with_catalog, total_offers),
        "skill_entries": total_skill_entries,
        "catalog_skill_entries": catalog_skill_entries,
        "skill_coverage_rate": _rate(catalog_skill_entries, total_skill_entries),
        "offers_with_usable_salary": offers_with_salary,
        "salary_coverage_rate": _rate(offers_with_salary, total_offers),
        "segments": segments,
    }


# --- Forbidden content scanner --------------------------------------------
@functools.lru_cache(maxsize=1)
def _default_contract_config() -> dict:
    return contract.load_config(contract.PACKAGE_DIR)


def _compiled_value_patterns(config: Mapping[str, Any]) -> list[tuple[str, re.Pattern, bool]]:
    compiled: list[tuple[str, re.Pattern, bool]] = []
    for item in config.get("value_patterns", []) if isinstance(config, Mapping) else []:
        if not isinstance(item, Mapping):
            continue
        name = item.get("name")
        regex = item.get("regex")
        if not isinstance(name, str) or not isinstance(regex, str):
            continue
        try:
            compiled.append((name, re.compile(regex), bool(item.get("numeric_only"))))
        except re.error:
            continue
    return compiled


def _declared_skill_names(payload: Any) -> frozenset[str]:
    names: set[str] = set()
    if not isinstance(payload, Mapping):
        return frozenset()
    vocabularies: list[Any] = [payload.get("skill_vocab")]
    model = payload.get("model")
    if isinstance(model, Mapping):
        vocabularies.append(model.get("skill_vocab"))
    for vocab in vocabularies:
        if not isinstance(vocab, (list, tuple)):
            continue
        for item in vocab:
            if isinstance(item, Mapping):
                name = item.get("name")
                if isinstance(name, str) and name:
                    names.add(name)
    return frozenset(names)


def scan_forbidden_content(payload: Any, config: Mapping[str, Any] | None = None) -> list[str]:
    """Return findings for forbidden keys/values in a feature payload.

    Mirrors the versioned contract denylist (forbidden keys/prefixes, single
    line and length limits, PII/secret/internal-marker value patterns) and
    accepts canonical skill names in ``vocabulary_key_exemptions`` (``SAS``)
    only as keys of vocabulary maps.
    """
    cfg = config if config is not None else _default_contract_config()
    forbidden = {
        key.lower() for key in cfg.get("forbidden_keys", []) if isinstance(key, str)
    }
    prefixes = tuple(
        item.lower()
        for item in cfg.get("forbidden_key_prefixes", [])
        if isinstance(item, str)
    )
    exemptions = {
        item.lower()
        for item in cfg.get("vocabulary_key_exemptions", [])
        if isinstance(item, str)
    }
    field_exemptions = contract.field_value_exemptions(cfg)
    limits = cfg.get("limits") if isinstance(cfg.get("limits"), Mapping) else {}
    max_length = limits.get("max_text_length", 120)
    if not schema.is_int(max_length) or max_length <= 0:
        max_length = 120
    compiled = _compiled_value_patterns(cfg)
    vocab_names = _declared_skill_names(payload)
    errors: list[str] = []

    def visit_key(key: str, path: str, in_vocab_map: bool) -> None:
        lower = key.lower()
        is_forbidden = lower in forbidden or any(
            lower.startswith(item) for item in prefixes
        )
        if is_forbidden and not (
            in_vocab_map and key in vocab_names and lower in exemptions
        ):
            errors.append(f"{path}: clave prohibida por la denylist")
        if "\n" in key or "\r" in key:
            errors.append(f"{path}: la clave contiene saltos de línea")
        if len(key) > max_length:
            errors.append(f"{path}: la clave supera {max_length} caracteres")
        for name, pattern, _numeric_only in compiled:
            if pattern.search(key):
                errors.append(f"{path}: la clave contiene un patrón prohibido ({name})")
                break

    def visit_value(value: str, path: str, key_name: Any) -> None:
        if "\n" in value or "\r" in value:
            errors.append(f"{path}: el valor contiene saltos de línea")
        if len(value) > max_length:
            errors.append(f"{path}: el valor supera {max_length} caracteres")
        declared_hex = key_name in _HEX_VALUE_FIELDS and bool(_HEX_VALUE_RE.match(value))
        for name, pattern, numeric_only in compiled:
            if numeric_only and declared_hex:
                continue
            if contract.value_pattern_exempt(field_exemptions, key_name, name, value):
                continue
            if pattern.search(value):
                errors.append(f"{path}: el valor contiene un patrón prohibido ({name})")
                break

    def visit(node: Any, path: str, key_name: Any = None) -> None:
        if isinstance(node, Mapping):
            in_vocab_map = path in VOCABULARY_MAP_PATHS
            for key, value in node.items():
                if not isinstance(key, str):
                    marker = f"{path}.<clave>" if path else "<clave>"
                    errors.append(f"{marker}: clave no textual no permitida")
                    visit(value, marker)
                    continue
                key_path = f"{path}.{key}" if path else key
                visit_key(key, key_path, in_vocab_map)
                visit(value, key_path, key)
        elif isinstance(node, (list, tuple)):
            for index, item in enumerate(node):
                visit(item, f"{path}[{index}]")
        elif isinstance(node, str):
            visit_value(node, path or "valor", key_name)

    visit(payload, "")
    return errors


def assert_no_internal_text(payload: Any, config: Mapping[str, Any] | None = None) -> None:
    """Raise ``FeaturesError`` if forbidden keys/values are found in ``payload``."""
    errors = scan_forbidden_content(payload, config)
    if errors:
        raise FeaturesError("contenido interno o prohibido detectado: " + "; ".join(errors))
