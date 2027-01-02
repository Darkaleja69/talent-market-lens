"""Deterministic salary ranges with coverage and explicit abstention (spec 017, T-09).

Pure standard library and offline. A target offer is matched against the
reference offer corpus by the configured segment fields (null/empty labels map
to ``features.UNSPECIFIED_SEGMENT``). Only offers with a usable salary (same
rule as ``features._salary_usable``) count towards ``n``; the coverage is
``n / total_offers_in_segment``. When ``n`` reaches ``min_offers`` the result
reports ``min_eur``, ``median_eur`` and ``max_eur``; otherwise it abstains
explicitly without any salary figures. Output is validated with
``schema.validate_salary_range`` before returning.
"""
from __future__ import annotations

import copy
import functools
from pathlib import Path
from typing import Any, Mapping, Sequence

from cv_recommender import contract, features, schema

SALARY_VERSION = "salary_v1"
SALARY_CONFIG_FILENAME = "salary_v1.json"
CONFIG_DIR = Path(__file__).resolve().parent / "config"
ALLOWED_SEGMENT_FIELDS = (
    "role_category",
    "seniority",
    "country",
    "work_mode",
    "employment_type",
)
COVERAGE_DIGITS = 6


class SalaryError(ValueError):
    """Readable salary/configuration error (user-facing message in Spanish)."""


# --- Salary configuration --------------------------------------------------
def validate_salary_config(
    payload: Any, source: str = SALARY_CONFIG_FILENAME
) -> list[str]:
    """Validate the versioned salary configuration and return findings."""
    if not isinstance(payload, dict):
        return [f"{source}: debe ser un objeto JSON"]
    errors: list[str] = []
    required = ("salary_version", "min_offers", "segment_fields", "round_digits")
    for key in required:
        if key not in payload:
            errors.append(f"{source}.{key}: campo obligatorio ausente")
    for key in payload:
        if key not in required:
            errors.append(f"{source}.{key}: campo no permitido")
    if "salary_version" in payload and payload["salary_version"] != SALARY_VERSION:
        errors.append(f"{source}.salary_version: debe ser '{SALARY_VERSION}'")
    if "min_offers" in payload:
        value = payload["min_offers"]
        if not schema.is_int(value) or value < 1:
            errors.append(f"{source}.min_offers: debe ser un entero >= 1")
    if "segment_fields" in payload:
        fields = payload["segment_fields"]
        if not isinstance(fields, list) or not fields:
            errors.append(f"{source}.segment_fields: debe ser una lista no vacía")
        else:
            seen: set[str] = set()
            for index, field in enumerate(fields):
                if not isinstance(field, str) or field not in ALLOWED_SEGMENT_FIELDS:
                    errors.append(
                        f"{source}.segment_fields[{index}]: campo de segmento no permitido"
                    )
                elif field in seen:
                    errors.append(
                        f"{source}.segment_fields[{index}]: campo de segmento duplicado"
                    )
                else:
                    seen.add(field)
    if "round_digits" in payload:
        digits = payload["round_digits"]
        if not schema.is_int(digits) or digits < 0 or digits > 6:
            errors.append(f"{source}.round_digits: debe ser un entero entre 0 y 6")
    return errors


def load_salary_config(config_dir: Path | str | None = None) -> dict:
    """Load and validate ``salary_v1.json`` using strict JSON parsing."""
    base = Path(config_dir) if config_dir is not None else CONFIG_DIR
    path = base / SALARY_CONFIG_FILENAME
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        reason = exc.strerror or "error de lectura"
        raise SalaryError(f"no se pudo leer {path.name}: {reason}") from None
    try:
        payload = contract.loads_strict(text)
    except ValueError as exc:
        raise SalaryError(f"{path.name}: JSON no válido ({exc})") from None
    errors = validate_salary_config(payload, path.name)
    if errors:
        raise SalaryError("; ".join(errors))
    return payload


@functools.lru_cache(maxsize=1)
def _bundled_salary_config() -> dict:
    return load_salary_config(CONFIG_DIR)


def get_default_salary_config() -> dict:
    """Return an independent copy of the bundled salary configuration."""
    return copy.deepcopy(_bundled_salary_config())


def resolve_salary_config(config: Mapping[str, Any] | None = None) -> dict:
    """Validate an explicit salary config or return the bundled default copy."""
    if config is None:
        return get_default_salary_config()
    if not isinstance(config, Mapping):
        raise SalaryError("configuración de salario inválida: debe ser un objeto JSON")
    payload = dict(config)
    errors = validate_salary_config(payload)
    if errors:
        raise SalaryError("; ".join(errors))
    return payload


# --- Profiles and segments -------------------------------------------------
def _coerce_profile(item: Any) -> schema.OfferProfile:
    if isinstance(item, schema.OfferProfile):
        return item
    if not isinstance(item, Mapping):
        raise SalaryError("oferta inválida: debe ser una OfferProfile o un objeto JSON")
    allowed = schema.OFFER_PROFILE_REQUIRED + schema.OFFER_PROFILE_OPTIONAL
    record = {key: item[key] for key in allowed if key in item}
    errors = schema.validate_offer_profile(record)
    if errors:
        raise SalaryError("perfil de oferta inválido: " + "; ".join(errors))
    return schema.OfferProfile(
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


def _segment_value(profile: schema.OfferProfile, field: str) -> str:
    value = getattr(profile, field)
    if value is None:
        return features.UNSPECIFIED_SEGMENT
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else features.UNSPECIFIED_SEGMENT
    return str(value)


def segment_key(
    offer_or_profile: Mapping[str, Any] | schema.OfferProfile,
    config: Mapping[str, Any] | None = None,
) -> tuple[str, ...]:
    """Return the deterministic segment key of an offer under ``config``."""
    cfg = resolve_salary_config(config)
    profile = _coerce_profile(offer_or_profile)
    return tuple(_segment_value(profile, field) for field in cfg["segment_fields"])


# --- Salary range ----------------------------------------------------------
def _round_coverage(value: float) -> float:
    rounded = round(float(value), COVERAGE_DIGITS)
    return 0.0 if rounded == 0 else rounded


def _round_eur(value: float, digits: int) -> float:
    rounded = round(float(value), digits)
    return 0.0 if rounded == 0 else rounded


def _median(values: Sequence[float]) -> float:
    ordered = sorted(float(value) for value in values)
    count = len(ordered)
    middle = count // 2
    if count % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _validate_output(result: dict) -> dict:
    errors = schema.validate_salary_range(result)
    if errors:
        raise SalaryError("rango salarial inválido: " + "; ".join(errors))
    return result


def _usable_endpoints(profile: schema.OfferProfile) -> tuple[float, float] | None:
    if not features._salary_usable(profile):
        return None
    low_raw = (
        profile.salary_min_eur
        if profile.salary_min_eur is not None
        else profile.salary_max_eur
    )
    high_raw = (
        profile.salary_max_eur
        if profile.salary_max_eur is not None
        else profile.salary_min_eur
    )
    return float(low_raw), float(high_raw)


def build_salary_cache(
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile],
    config: Mapping[str, Any] | None = None,
) -> dict[tuple[str, ...], tuple[int, tuple[tuple[float, float], ...]]]:
    """Precompute per-segment totals/usable salaries for repeated lookups.

    The returned mapping depends only on ``offers`` and ``config``; passing it
    to :func:`estimate_salary_range` produces byte-identical results to
    recomputing the segment scan each time (available for evaluation context
    caching without changing metrics or salary outputs).
    """
    cfg = resolve_salary_config(config)
    if isinstance(offers, (str, bytes)) or not isinstance(offers, Sequence):
        raise SalaryError("ofertas inválidas: debe ser una lista de perfiles")
    profiles = [_coerce_profile(item) for item in offers]
    fields = cfg["segment_fields"]
    grouped: dict[tuple[str, ...], list[tuple[float, float] | None]] = {}
    for profile in profiles:
        key = tuple(_segment_value(profile, field) for field in fields)
        grouped.setdefault(key, []).append(_usable_endpoints(profile))
    cache: dict[tuple[str, ...], tuple[int, tuple[tuple[float, float], ...]]] = {}
    for key, entries in grouped.items():
        usable = tuple(entry for entry in entries if entry is not None)
        cache[key] = (len(entries), usable)
    return cache


def _range_result(
    total: int,
    usable: Sequence[tuple[float, float]],
    cfg: Mapping[str, Any],
) -> dict:
    n = len(usable)
    coverage = _round_coverage((float(n) / float(total)) if total > 0 else 0.0)
    if n >= cfg["min_offers"] and n > 0:
        lows = [low for low, _high in usable]
        highs = [high for _low, high in usable]
        midpoints = [(low + high) / 2.0 for low, high in usable]
        digits = cfg["round_digits"]
        result = {
            "status": "ok",
            "n": n,
            "coverage": coverage,
            "min_eur": _round_eur(min(lows), digits),
            "median_eur": _round_eur(_median(midpoints), digits),
            "max_eur": _round_eur(max(highs), digits),
        }
        return _validate_output(result)
    reason = "no_salary_data" if n == 0 else "insufficient_sample"
    result = {
        "status": "abstained",
        "n": n,
        "coverage": coverage,
        "reason": reason,
    }
    return _validate_output(result)


def estimate_salary_range(
    offer_or_profile: Mapping[str, Any] | schema.OfferProfile,
    offers: Sequence[Mapping[str, Any] | schema.OfferProfile],
    config: Mapping[str, Any] | None = None,
    *,
    salary_cache: Mapping[Any, Any] | None = None,
) -> dict:
    """Estimate the salary range for an offer segment or abstain explicitly.

    Segment: offers whose configured segment fields equal the target offer's
    fields (``None``/blank labels become ``features.UNSPECIFIED_SEGMENT``).
    Usable salary: same rule as ``features._salary_usable``; per offer
    ``low``/``high`` use the present endpoints (a missing endpoint mirrors the
    present one) and the offer midpoint is ``(low + high) / 2``. With
    ``n >= min_offers``: ``min_eur = min(low)``, ``max_eur = max(high)`` and
    ``median_eur = median(midpoints)`` (hence ``min_eur <= median_eur <= max_eur``).
    Otherwise the result is ``status="abstained"`` with no figures and reason
    ``no_salary_data`` (``n == 0``) or ``insufficient_sample`` (``0 < n < min``).
    ``salary_cache`` (built by :func:`build_salary_cache` for the same ``offers``
    and ``config``) avoids rescanning the corpus and returns identical results.
    """
    cfg = resolve_salary_config(config)
    target = _coerce_profile(offer_or_profile)
    target_key = tuple(_segment_value(target, field) for field in cfg["segment_fields"])
    if salary_cache is not None:
        if not isinstance(salary_cache, Mapping):
            raise SalaryError("caché de salario inválida: debe ser un objeto JSON")
        cached = salary_cache.get(target_key)
        if cached is None:
            total = 0
            usable: tuple[tuple[float, float], ...] | list[tuple[float, float]] = ()
        else:
            total, usable = cached
        return _range_result(total, usable, cfg)
    if isinstance(offers, (str, bytes)) or not isinstance(offers, Sequence):
        raise SalaryError("ofertas inválidas: debe ser una lista de perfiles")
    profiles = [_coerce_profile(item) for item in offers]
    segment = [
        profile
        for profile in profiles
        if tuple(_segment_value(profile, field) for field in cfg["segment_fields"])
        == target_key
    ]
    total = len(segment)
    usable_list: list[tuple[float, float]] = []
    for profile in segment:
        endpoints = _usable_endpoints(profile)
        if endpoints is not None:
            usable_list.append(endpoints)
    return _range_result(total, usable_list, cfg)
