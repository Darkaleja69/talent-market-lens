"""Sanitized audit of the real offer corpus and pseudonymized fixture sampling (spec 017, T-13).

Pure standard library and offline. The wrapper notebook reads *structured*
columns of ``gold.fact_offers``/``gold.fact_offer_skills`` with Spark and hands
plain records to this module, which produces:

* a **sanitized audit report**: aggregate distributions (role, country,
  seniority, work mode), skill and salary coverage, unknown-skill rate, the
  discarded-offer counters of the training sample, the prior runs summary and
  the fixture summary. Only aggregates and counts leave this module: never
  offer text, titles, companies, URLs, e-mails or internal descriptions;
* a **pseudonymized, deterministic fixture** of structured offer profiles
  (``real-0001``... synthetic ids, no title/company/URL/description) sampled
  stratified by role/country/seniority with a bounded size, ready to calibrate
  the evaluator offline.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Mapping, Sequence

AUDIT_VERSION = "corpus_audit_v1"
FIXTURE_VERSION = "real_corpus_v1"
FIXTURE_PROFILE_FIELDS = (
    "job_id",
    "role_category",
    "skills",
    "seniority",
    "country",
    "work_mode",
    "salary_min_eur",
    "salary_max_eur",
)
FIXTURE_STRATUM_FIELDS = ("role_category", "country", "seniority")
FIXTURE_MAX_PROFILES = 600
FIXTURE_MAX_BYTES = 500_000
FIXTURE_MAX_SKILLS = 12
UNSPECIFIED_LABEL = "(Not specified)"
UNSPECIFIED_ROLE = "Other"
AUDIT_DISTRIBUTION_TOP = 15
# Labels carrying phone-like digit runs (9+ digits) or URL/e-mail shapes are
# replaced so the aggregates never echo PII-shaped free text from the tables.
_UNSAFE_LABEL_RE = re.compile(r"(@|://|\\\\|[A-Za-z]:/|\+?\d(?:[\s.\-]?\d){8,})")
RUN_PARAM_KEYS = ("model_version", "data_date", "bank_version", "backend")
RUN_METRIC_KEYS = (
    "recall_at_10",
    "precision_at_5",
    "mrr",
    "ndcg_at_10",
    "skill_coverage",
    "unknown_skill_rate",
    "abstention_accuracy",
    "determinism_ok",
)
OPS_SCALAR_FIELDS = (
    "run_id",
    "run_status",
    "model_version",
    "data_date",
    "gate_status",
    "alert_level",
    "duration_seconds",
    "estimated_cost_eur",
    "size_bytes",
)
OPS_COUNT_FIELDS = (
    "offers_total",
    "offers_corpus",
    "offers_indexed",
    "offers_skipped",
    "skills_taxonomy",
)


def _rate(numerator: int, denominator: int) -> float:
    if not denominator:
        return 0.0
    return round(float(numerator) / float(denominator), 6)


def safe_label(value: Any, fallback: str = UNSPECIFIED_LABEL) -> str:
    """Return a bounded single-line label or ``fallback`` if it looks unsafe."""
    text = " ".join(str(value or "").split())
    if not text or len(text) > 60 or _UNSAFE_LABEL_RE.search(text):
        return fallback
    return text


def _safe_identifier(value: Any, fallback: str = "") -> str:
    """Operational identifiers (run/model ids) may be long digit strings."""
    text = " ".join(str(value or "").split())
    if not text or len(text) > 64:
        return fallback
    if not re.fullmatch(r"[A-Za-z0-9_\-:.]+", text):
        return fallback
    return text


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _iso_date(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "isoformat"):
        text = value.isoformat()[:10]
        return text or None
    text = str(value).strip()
    return text[:10] if text else None


def usable_salary(record: Mapping[str, Any]) -> tuple[float, float] | None:
    """Same usability rule as the wrapper adapter (min/max/mid in EUR)."""
    minimum = _number(record.get("salary_min_eur"))
    maximum = _number(record.get("salary_max_eur"))
    middle = _number(record.get("salary_mid_eur"))
    if minimum is None or maximum is None or middle is None:
        return None
    if middle <= 0 or middle > 1_000_000:
        return None
    if minimum < 0 or maximum > 1_000_000 or minimum > maximum:
        return None
    return minimum, maximum


def _distribution(values: Sequence[str], *, top: int = AUDIT_DISTRIBUTION_TOP) -> dict:
    counts: dict[str, int] = {}
    for value in values:
        label = safe_label(value)
        counts[label] = counts.get(label, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    total = sum(counts.values())
    selected = ordered[:top]
    return {
        "total": total,
        "distinct": len(counts),
        "top": [
            {"value": label, "count": count, "share": _rate(count, total)}
            for label, count in selected
        ],
        "other_count": total - sum(count for _label, count in selected),
    }


def _median(values: Sequence[float]) -> float:
    ordered = sorted(float(value) for value in values)
    count = len(ordered)
    if not count:
        return 0.0
    middle = count // 2
    if count % 2 == 1:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def _canonical_skill_order(taxonomy_skills: Sequence[str]) -> dict[str, int]:
    return {name: index for index, name in enumerate(taxonomy_skills)}


def build_audit_report(
    *,
    records: Sequence[Mapping[str, Any]],
    skill_pairs: Sequence[Mapping[str, Any]],
    taxonomy_skills: Sequence[str],
    sample: Mapping[str, Any],
    data_date: str,
    generated_at: str,
    catalog: str = "",
    prior_runs: Sequence[Mapping[str, Any]] = (),
    ops_runs: Sequence[Mapping[str, Any]] = (),
    fixture_summary: Mapping[str, Any] | None = None,
) -> dict:
    """Build the sanitized corpus audit report (aggregates only, no free text).

    ``records`` are structured ``fact_offers`` rows (keys ``job_id``,
    ``role_category``, ``seniority``, ``country``, ``work_mode``,
    ``posted_date`` and ``salary_min_eur``/``salary_max_eur``/``salary_mid_eur``;
    never offer text). ``skill_pairs`` are ``{"job_id": ..., "skill": ...}``
    pairs from the deterministic ``fact_offer_skills`` table.
    """
    taxonomy = set(taxonomy_skills)
    total = len(records)
    roles = [safe_label(record.get("role_category"), UNSPECIFIED_ROLE) for record in records]
    countries = [safe_label(record.get("country")) for record in records]
    seniorities = [safe_label(record.get("seniority")) for record in records]
    work_modes = [safe_label(record.get("work_mode")) for record in records]
    posted_dates = [_iso_date(record.get("posted_date")) for record in records]
    within_date = sum(
        1
        for posted in posted_dates
        if posted is not None and data_date and posted <= data_date
    )
    with_salary = 0
    salary_middles: list[float] = []
    salary_by_role: dict[str, dict[str, int]] = {}
    for record, role in zip(records, roles):
        usable = usable_salary(record)
        bucket = salary_by_role.setdefault(role, {"offers": 0, "usable": 0})
        bucket["offers"] += 1
        if usable is None:
            continue
        with_salary += 1
        bucket["usable"] += 1
        middle = _number(record.get("salary_mid_eur"))
        if middle is not None:
            salary_middles.append(middle)
    salary_roles = {
        role: {
            "offers": bucket["offers"],
            "usable": bucket["usable"],
            "coverage": _rate(bucket["usable"], bucket["offers"]),
        }
        for role, bucket in sorted(
            salary_by_role.items(), key=lambda item: (-item[1]["offers"], item[0])
        )
    }

    skills_by_job: dict[str, set[str]] = {}
    pairs_total = 0
    pairs_catalogued = 0
    offers_with_unknown = set()
    observed_skills: set[str] = set()
    for pair in skill_pairs:
        job_id = pair.get("job_id")
        skill = pair.get("skill")
        if job_id is None or not isinstance(skill, str) or not skill.strip():
            continue
        pairs_total += 1
        job_key = str(job_id)
        skills_by_job.setdefault(job_key, set())
        if skill in taxonomy:
            pairs_catalogued += 1
            skills_by_job[job_key].add(skill)
            observed_skills.add(skill)
        else:
            offers_with_unknown.add(job_key)
    offer_ids = {str(record.get("job_id")) for record in records if record.get("job_id") is not None}
    offers_with_skills = sum(
        1 for job_id in offer_ids if skills_by_job.get(job_id)
    )
    offers_with_unknown_catalogued = sum(
        1 for job_id in offer_ids if job_id in offers_with_unknown
    )
    unknown_skill_rate = (
        round(1.0 - float(pairs_catalogued) / float(pairs_total), 6)
        if pairs_total
        else 0.0
    )

    report = {
        "audit_version": AUDIT_VERSION,
        "generated_at": generated_at,
        "data_date": data_date,
        "catalog": safe_label(catalog, ""),
        "sanitized": True,
        "privacy": (
            "aggregates only: no offer text, title, company, URL, e-mail or "
            "internal description is read or exposed"
        ),
        "offers_total": total,
        "offers_with_posted_date": sum(1 for value in posted_dates if value is not None),
        "offers_posted_until_data_date": within_date,
        "distributions": {
            "role_category": _distribution(roles),
            "country": _distribution(countries),
            "seniority": _distribution(seniorities),
            "work_mode": _distribution(work_modes),
        },
        "skills": {
            "pairs_total": pairs_total,
            "pairs_catalogued": pairs_catalogued,
            "unknown_skill_rate": unknown_skill_rate,
            "offers_with_catalogued_skills": offers_with_skills,
            "offers_coverage": _rate(offers_with_skills, total),
            "offers_with_unknown_skills": offers_with_unknown_catalogued,
            "taxonomy_skills": len(taxonomy),
            "taxonomy_skills_observed": len(observed_skills),
        },
        "salary": {
            "offers_with_usable_salary": with_salary,
            "coverage": _rate(with_salary, total),
            "median_mid_eur": round(_median(salary_middles), 2) if salary_middles else None,
            "min_mid_eur": round(min(salary_middles), 2) if salary_middles else None,
            "max_mid_eur": round(max(salary_middles), 2) if salary_middles else None,
            "by_role": salary_roles,
        },
        "sample": {
            "fetched": int(sample.get("fetched") or 0),
            "scanned": int(sample.get("scanned") or 0),
            "indexed": int(sample.get("indexed") or 0),
            "skipped_unsafe": int(sample.get("skipped_unsafe") or 0),
            "skip_reasons": dict(sample.get("skip_reasons") or {}),
            "skipped_rate_scanned": _rate(
                int(sample.get("skipped_unsafe") or 0), int(sample.get("scanned") or 0)
            ),
            "skipped_rate_fetched": _rate(
                int(sample.get("skipped_unsafe") or 0), int(sample.get("fetched") or 0)
            ),
        },
        "prior_runs": [
            _sanitize_run(run) for run in prior_runs if isinstance(run, Mapping)
        ],
        "ops_runs": [
            _sanitize_ops_row(row) for row in ops_runs if isinstance(row, Mapping)
        ],
    }
    if fixture_summary is not None:
        report["fixture"] = dict(fixture_summary)
    return report


def _sanitize_run(run: Mapping[str, Any]) -> dict:
    params = run.get("params") if isinstance(run.get("params"), Mapping) else {}
    metrics = run.get("metrics") if isinstance(run.get("metrics"), Mapping) else {}
    sanitized_params = {}
    for key in RUN_PARAM_KEYS:
        value = params.get(key)
        if isinstance(value, str) and value:
            sanitized_params[key] = safe_label(value, "")
    sanitized_metrics = {}
    for key in RUN_METRIC_KEYS:
        value = _number(metrics.get(key))
        if value is not None:
            sanitized_metrics[key] = value
    return {
        "run_id": _safe_identifier(run.get("run_id")),
        "status": safe_label(run.get("status"), ""),
        "params": sanitized_params,
        "metrics": sanitized_metrics,
    }


def _sanitize_ops_row(row: Mapping[str, Any]) -> dict:
    sanitized: dict[str, Any] = {}
    for key in OPS_SCALAR_FIELDS:
        value = row.get(key)
        if value is None:
            continue
        if isinstance(value, bool):
            sanitized[key] = value
        elif isinstance(value, (int, float)):
            number = _number(value)
            if number is not None:
                sanitized[key] = number
        else:
            sanitized[key] = safe_label(value, "")
    if "run_id" in row:
        sanitized["run_id"] = _safe_identifier(row.get("run_id"))
    metrics = {}
    for key in RUN_METRIC_KEYS:
        value = row.get(key)
        if isinstance(value, bool):
            metrics[key] = value
        else:
            number = _number(value)
            if number is not None:
                metrics[key] = number
    if metrics:
        sanitized["metrics"] = metrics
    counts = {}
    for key in OPS_COUNT_FIELDS:
        number = _number(row.get(key))
        if number is not None:
            counts[key] = int(number)
    if counts:
        sanitized["counts"] = counts
    alerts = row.get("alerts")
    if isinstance(alerts, (list, tuple)):
        sanitized["alerts"] = [safe_label(item, "") for item in alerts if item]
    return sanitized


# --- Pseudonymized real-corpus fixture -------------------------------------
def _profile_from_record(
    record: Mapping[str, Any],
    skills_by_job: Mapping[str, Sequence[str]],
    taxonomy_order: Mapping[str, int],
    *,
    max_skills: int = FIXTURE_MAX_SKILLS,
) -> dict | None:
    job_id = record.get("job_id")
    if job_id is None or not str(job_id).strip():
        return None
    raw_skills = list(skills_by_job.get(str(job_id), ()))
    catalogued = sorted(
        {skill for skill in raw_skills if skill in taxonomy_order},
        key=lambda skill: taxonomy_order[skill],
    )
    if not catalogued:
        return None
    usable = usable_salary(record)
    profile: dict[str, Any] = {
        "job_id": "",
        "role_category": safe_label(record.get("role_category"), UNSPECIFIED_ROLE),
        "skills": catalogued[:max_skills],
        "seniority": safe_label(record.get("seniority")),
        "country": safe_label(record.get("country")),
        "work_mode": safe_label(record.get("work_mode")),
        "salary_min_eur": round(usable[0], 2) if usable else None,
        "salary_max_eur": round(usable[1], 2) if usable else None,
    }
    return profile


def _stable_key(value: str) -> tuple[str, str]:
    return (hashlib.sha256(("real_corpus_v1:" + value).encode("utf-8")).hexdigest(), value)


def sample_real_profiles(
    records: Sequence[Mapping[str, Any]],
    *,
    skills_by_job: Mapping[str, Sequence[str]],
    taxonomy_skills: Sequence[str],
    max_profiles: int = FIXTURE_MAX_PROFILES,
    strata_fields: Sequence[str] = FIXTURE_STRATUM_FIELDS,
) -> dict:
    """Deterministic stratified sample of pseudonymized structured profiles.

    Candidates need at least one catalogued skill. They are ordered by a stable
    SHA-256 digest of the original ``job_id`` (never by recency or id order),
    grouped by strata and picked round-robin across strata until
    ``max_profiles`` is reached. Synthetic ids ``real-0001``... are assigned
    after re-sorting the selected profiles by the same digest; the original
    ``job_id`` never leaves this function.
    """
    if not isinstance(max_profiles, int) or max_profiles < 1:
        raise ValueError("max_profiles debe ser un entero >= 1")
    taxonomy_order = _canonical_skill_order(taxonomy_skills)
    if not taxonomy_order:
        raise ValueError("taxonomy_skills no puede estar vacío")
    fields = tuple(strata_fields)
    candidates: list[tuple[tuple[str, str], dict]] = []
    skipped_no_skills = 0
    skipped_duplicates = 0
    seen_ids: set[str] = set()
    for record in records:
        raw_id = record.get("job_id")
        if raw_id is None or not str(raw_id).strip():
            continue
        job_id = str(raw_id)
        if job_id in seen_ids:
            skipped_duplicates += 1
            continue
        seen_ids.add(job_id)
        profile = _profile_from_record(record, skills_by_job, taxonomy_order)
        if profile is None:
            skipped_no_skills += 1
            continue
        profile["job_id"] = job_id  # temporary key for ordering/strata only
        candidates.append((_stable_key(job_id), profile))
    candidates.sort(key=lambda item: item[0])
    strata: dict[tuple[str, ...], list[dict]] = {}
    for _key, profile in candidates:
        stratum = tuple(profile.get(field) for field in fields)
        strata.setdefault(stratum, []).append(profile)
    strata_keys = sorted(strata)
    selected: list[tuple[tuple[str, str], dict]] = []
    position = 0
    while len(selected) < max_profiles:
        progressed = False
        for stratum in strata_keys:
            bucket = strata[stratum]
            if position >= len(bucket):
                continue
            profile = bucket[position]
            selected.append((_stable_key(profile["job_id"]), profile))
            progressed = True
            if len(selected) >= max_profiles:
                break
        if not progressed:
            break
        position += 1
    selected.sort(key=lambda item: item[0])
    profiles: list[dict] = []
    for index, (_key, profile) in enumerate(selected, start=1):
        entry = dict(profile)
        entry["job_id"] = "real-%04d" % index
        profiles.append({field: entry[field] for field in FIXTURE_PROFILE_FIELDS})
    return {
        "profiles": profiles,
        "candidates": len(candidates),
        "skipped_no_catalogued_skills": skipped_no_skills,
        "skipped_duplicate_ids": skipped_duplicates,
        "strata_fields": list(fields),
        "strata": len(strata),
    }


def profiles_to_jsonl(profiles: Sequence[Mapping[str, Any]]) -> bytes:
    """Canonical JSONL bytes (sorted keys, compact, UTF-8, LF)."""
    lines = []
    for profile in profiles:
        ordered = {field: profile[field] for field in FIXTURE_PROFILE_FIELDS}
        lines.append(
            json.dumps(ordered, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        )
    return ("\n".join(lines) + "\n").encode("utf-8")


def build_fixture(
    records: Sequence[Mapping[str, Any]],
    *,
    skills_by_job: Mapping[str, Sequence[str]],
    taxonomy_skills: Sequence[str],
    data_date: str,
    generated_at: str,
    max_profiles: int = FIXTURE_MAX_PROFILES,
    max_bytes: int = FIXTURE_MAX_BYTES,
) -> dict:
    """Build the fixture profiles (bounded by profiles and bytes) plus manifest."""
    sample = sample_real_profiles(
        records,
        skills_by_job=skills_by_job,
        taxonomy_skills=taxonomy_skills,
        max_profiles=max_profiles,
    )
    profiles = sample["profiles"]
    trimmed = 0
    payload = profiles_to_jsonl(profiles)
    while len(payload) > max_bytes and profiles:
        drop = max(1, len(profiles) // 10)
        profiles = profiles[:-drop]
        trimmed += drop
        payload = profiles_to_jsonl(profiles)
    profiles = [
        {field: profile[field] for field in FIXTURE_PROFILE_FIELDS}
        for profile in profiles
    ]
    distributions = {
        "role_category": _distribution([p["role_category"] for p in profiles]),
        "country": _distribution([p["country"] for p in profiles]),
        "seniority": _distribution([p["seniority"] for p in profiles]),
        "work_mode": _distribution([p["work_mode"] for p in profiles]),
    }
    with_salary = sum(
        1
        for profile in profiles
        if profile["salary_min_eur"] is not None and profile["salary_max_eur"] is not None
    )
    manifest = {
        "corpus_version": FIXTURE_VERSION,
        "generated_at": generated_at,
        "data_date": data_date,
        "provenance": "sampled from structured gold fact_offers/fact_offer_skills of this environment",
        "privacy": (
            "pseudonymized: synthetic job_id, structured fields only; no title, "
            "company, URL, description or free text"
        ),
        "license": "internal fixture from public job-posting metadata",
        "profiles": len(profiles),
        "profiles_file": "profiles.jsonl",
        "profiles_bytes": len(payload),
        "profiles_sha256": hashlib.sha256(payload).hexdigest(),
        "max_profiles": max_profiles,
        "max_bytes": max_bytes,
        "trimmed_by_size": trimmed,
        "fields": list(FIXTURE_PROFILE_FIELDS),
        "strata_fields": sample["strata_fields"],
        "strata": sample["strata"],
        "candidates": sample["candidates"],
        "skipped_no_catalogued_skills": sample["skipped_no_catalogued_skills"],
        "skipped_duplicate_ids": sample["skipped_duplicate_ids"],
        "salary": {
            "profiles_with_salary": with_salary,
            "coverage": _rate(with_salary, len(profiles)),
        },
        "distribution": distributions,
    }
    return {"manifest": manifest, "profiles": profiles, "profiles_bytes": payload}
