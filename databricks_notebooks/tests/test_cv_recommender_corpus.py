"""Offline tests for T-14 corpus policy, taxonomy v2 and synthetic bank v2.

Standard library + pytest only; no network, Spark, SQL, Databricks CLI or
numpy requirement. Covers the versioned corpus policy, taxonomy/alias v2,
the deterministic synthetic CV bank v2 (manifest + JSONL, no PII, splits,
styles, derivation from real_corpus), the generator byte determinism, the
gitignore/gitattributes guards and a light evaluation run.
"""
import collections
import copy
import datetime
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    contract,
    corpus_policy,
    evaluate,
    extract,
    features,
    schema,
    taxonomy,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
REAL_CORPUS_DIR = PACKAGE_DIR / "fixtures" / "real_corpus"
BANK_V1_DIR = PACKAGE_DIR / "fixtures" / "synthetic_cvs"
BANK_V2_DIR = PACKAGE_DIR / "fixtures" / "synthetic_cvs_v2"
GENERATOR_PATH = BANK_V2_DIR / "generate_bank.py"
ARTIFACT_FIXTURE = BANK_V1_DIR / "artifact_fixture.json"
TODAY = datetime.date(2026, 12, 27)
DOCUMENTED_STYLES = {
    "prose",
    "bullets",
    "ats_compact",
    "short",
    "long",
    "noisy",
    "negations",
    "mixed",
    "career_change",
    "multirole",
}
SPECIAL_STYLES = {"career_change", "multirole"}
KNOWN_ROLES = evaluate.KNOWN_ROLES
EXPECTED_COUNTRIES = {
    "Ireland",
    "Netherlands",
    "Spain",
    "Switzerland",
    "United States",
}
EXPECTED_SENIORITIES = {"Junior", "Mid", "Senior", "Executive"}


@pytest.fixture(scope="module")
def contract_config():
    return contract.load_config(PACKAGE_DIR)


@pytest.fixture(scope="module")
def policy():
    return corpus_policy.load_corpus_policy(CONFIG_DIR)


@pytest.fixture(scope="module")
def bank_v2():
    return evaluate.load_bank(BANK_V2_DIR)


@pytest.fixture(scope="module")
def manifest_v2():
    return json.loads((BANK_V2_DIR / "manifest.json").read_text(encoding="utf-8"))


def _record(job_id, posted_date, *, role="Data Engineer", country="Spain", seniority="Senior"):
    return {
        "job_id": job_id,
        "posted_date": posted_date,
        "role_category": role,
        "country": country,
        "seniority": seniority,
    }


# --- Corpus policy ---------------------------------------------------------
def test_corpus_policy_config_is_valid_and_strict(policy, tmp_path):
    assert policy["corpus_policy_version"] == "corpus_policy_v1"
    assert policy["window_days"] == 180
    assert policy["max_offers"] == 1000
    assert policy["stratify_by"] == ["role_category", "country", "seniority"]
    assert policy["candidate_multiplier"] == 4
    assert policy["salary_plausibility"] == {
        "min_annual_eur": 10000,
        "max_annual_eur": 1_000_000,
    }
    assert policy["artifact_max_bytes"] == 2_097_152
    assert corpus_policy.validate_corpus_policy(policy) == []
    contract_limit = contract.load_config(PACKAGE_DIR)["limits"]["artifact_max_bytes"]
    assert policy["artifact_max_bytes"] == contract_limit
    assert corpus_policy.MAX_ARTIFACT_BYTES == 2_097_152

    bad_changes = [
        {"extra": 1},
        {"corpus_policy_version": "corpus_policy_v2"},
        {"window_days": 0},
        {"window_days": 3651},
        {"window_days": True},
        {"window_days": "180"},
        {"max_offers": 0},
        {"max_offers": 100001},
        {"stratify_by": []},
        {"stratify_by": ["role_category", "role_category"]},
        {"stratify_by": ["unknown"]},
        {"stratify_by": "role_category"},
        {"candidate_multiplier": 0},
        {"candidate_multiplier": 101},
        {"salary_plausibility": {"min_annual_eur": 10000}},
        {"salary_plausibility": {"min_annual_eur": 10000, "max_annual_eur": 5000}},
        {"salary_plausibility": {"min_annual_eur": -1, "max_annual_eur": 10000}},
        {"salary_plausibility": {"min_annual_eur": 0, "max_annual_eur": 2_000_000}},
        {"salary_plausibility": {"min_annual_eur": 0, "max_annual_eur": 1, "x": 1}},
        {"salary_plausibility": "bounds"},
        {"salary_plausibility": {"min_annual_eur": True, "max_annual_eur": 1000}},
        {"artifact_max_bytes": 0},
        {"artifact_max_bytes": 2_097_153},
        {"artifact_max_bytes": "2097152"},
    ]
    for change in bad_changes:
        payload = copy.deepcopy(policy)
        payload.update(change)
        assert corpus_policy.validate_corpus_policy(payload), change
    missing = copy.deepcopy(policy)
    missing.pop("window_days")
    assert corpus_policy.validate_corpus_policy(missing)
    assert corpus_policy.validate_corpus_policy("not an object")
    assert corpus_policy.validate_corpus_policy([])

    directory = tmp_path / "cfg"
    directory.mkdir()
    path = directory / "corpus_policy_v1.json"
    path.write_text(
        json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    assert corpus_policy.load_corpus_policy(directory) == policy
    duplicate = path.read_text(encoding="utf-8").replace(
        '"window_days": 180,', '"window_days": 180, "window_days": 180,', 1
    )
    path.write_text(duplicate, encoding="utf-8")
    with pytest.raises(corpus_policy.CorpusPolicyError) as excinfo:
        corpus_policy.load_corpus_policy(directory)
    assert "duplicada" in str(excinfo.value)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(corpus_policy.CorpusPolicyError):
        corpus_policy.load_corpus_policy(directory)
    path.write_text(json.dumps({"corpus_policy_version": "corpus_policy_v1"}), encoding="utf-8")
    with pytest.raises(corpus_policy.CorpusPolicyError) as excinfo:
        corpus_policy.load_corpus_policy(directory)
    assert "window_days" in str(excinfo.value)
    with pytest.raises(corpus_policy.CorpusPolicyError):
        corpus_policy.load_corpus_policy(tmp_path / "missing")


def test_corpus_policy_salary_plausibility_floor(policy):
    # Implausible low/high/ordered values become None; the offer is not dropped.
    assert corpus_policy.apply_salary_plausibility(1.5, 2.0, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility(8400, 8400, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility(9900, 12000, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility(30000, 2_000_000, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility(50000, 40000, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility(None, 60000, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility(-10, 60000, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility("x", 60000, policy) == (None, None)
    assert corpus_policy.apply_salary_plausibility(float("nan"), 60000, policy) == (
        None,
        None,
    )
    assert corpus_policy.apply_salary_plausibility(10000, 10000, policy) == (
        10000.0,
        10000.0,
    )
    assert corpus_policy.apply_salary_plausibility(45000, 60000, policy) == (
        45000.0,
        60000.0,
    )
    assert corpus_policy.apply_salary_plausibility("45000", "60000", policy) == (
        45000.0,
        60000.0,
    )
    with pytest.raises(corpus_policy.CorpusPolicyError):
        corpus_policy.apply_salary_plausibility(45000, 60000, {})
    # Real corpus fixture: the observed 1.50 EUR/year minimum becomes None and
    # every retained salary stays inside the policy bounds.
    profiles = [
        json.loads(line)
        for line in (REAL_CORPUS_DIR / "profiles.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    with_salary = [
        profile
        for profile in profiles
        if profile["salary_min_eur"] is not None and profile["salary_max_eur"] is not None
    ]
    converted = 0
    for profile in with_salary:
        low, high = corpus_policy.apply_salary_plausibility(
            profile["salary_min_eur"], profile["salary_max_eur"], policy
        )
        if low is None:
            converted += 1
            assert (
                profile["salary_min_eur"] < policy["salary_plausibility"]["min_annual_eur"]
                or profile["salary_max_eur"] > policy["salary_plausibility"]["max_annual_eur"]
            )
        else:
            assert policy["salary_plausibility"]["min_annual_eur"] <= low <= high
            assert high <= policy["salary_plausibility"]["max_annual_eur"]
    assert converted == 3
    assert any(
        profile["salary_min_eur"] == 1.0 and profile["salary_max_eur"] == 2.0
        for profile in with_salary
    )


def test_corpus_policy_select_offers_deterministic_idempotent_and_recency(policy):
    data_date = datetime.date(2026, 12, 16)
    window_start = data_date - datetime.timedelta(days=policy["window_days"])
    records = [
        _record("offer-boundary-in", window_start.isoformat()),
        _record("offer-too-old", (window_start - datetime.timedelta(days=1)).isoformat()),
        _record("offer-today", data_date.isoformat()),
        _record("offer-future", (data_date + datetime.timedelta(days=1)).isoformat()),
        _record("offer-invalid-date", "not-a-date"),
        {"job_id": "offer-no-date", "role_category": "Data Engineer"},
        _record("offer-dup", "2026-12-01"),
        _record("offer-dup", "2026-12-01"),
        {"job_id": "", "posted_date": "2026-12-01"},
        {"posted_date": "2026-12-01"},
        _record("offer-1", "2026-12-02"),
        _record("offer-2", "2026-12-03", country="Netherlands"),
        _record("offer-3", "2026-12-04", role="Data Scientist"),
    ]
    original = copy.deepcopy(records)
    first = corpus_policy.select_offers(records, policy, data_date.isoformat())
    assert records == original  # input never mutated
    selected_ids = {record["job_id"] for record in first}
    assert selected_ids == {
        "offer-boundary-in",
        "offer-today",
        "offer-dup",
        "offer-1",
        "offer-2",
        "offer-3",
    }
    assert "offer-too-old" not in selected_ids
    assert "offer-future" not in selected_ids
    assert "offer-invalid-date" not in selected_ids
    assert "offer-no-date" not in selected_ids
    assert sum(1 for record in first if record["job_id"] == "offer-dup") == 1
    second = corpus_policy.select_offers(list(reversed(records)), policy, data_date)
    assert second == first
    assert corpus_policy.select_offers(records, policy, "2026-12-16") == first
    # Idempotence: selecting from the selection is a fixed point.
    assert corpus_policy.select_offers(first, policy, data_date) == first
    # Deterministic digest order independent of input order.
    digests = [
        hashlib.sha256(("corpus_policy_v1:" + record["job_id"]).encode("utf-8")).hexdigest()
        for record in first
    ]
    assert digests == sorted(digests)
    # max_offers override and errors.
    assert len(corpus_policy.select_offers(records, policy, data_date, max_offers=2)) == 2
    assert corpus_policy.select_offers([], policy, data_date) == []
    for bad in (0, -1, True, "2"):
        with pytest.raises(corpus_policy.CorpusPolicyError):
            corpus_policy.select_offers(records, policy, data_date, max_offers=bad)
    with pytest.raises(corpus_policy.CorpusPolicyError):
        corpus_policy.select_offers(records, policy, "bad-date")
    with pytest.raises(corpus_policy.CorpusPolicyError):
        corpus_policy.select_offers(records, {"bad": 1}, data_date)
    with pytest.raises(corpus_policy.CorpusPolicyError):
        corpus_policy.select_offers("not-a-list", policy, data_date)
    with pytest.raises(corpus_policy.CorpusPolicyError):
        corpus_policy.select_offers(["not-a-mapping"], policy, data_date)


def test_corpus_policy_stratification_balances_small_max_offers(policy):
    records = []
    for index in range(6):
        records.append(
            _record(
                f"a-{index}",
                "2026-12-01",
                role="Data Engineer",
                country="Spain",
                seniority="Senior",
            )
        )
    for index in range(2):
        records.append(
            _record(
                f"b-{index}",
                "2026-12-01",
                role="Data Scientist",
                country="Netherlands",
                seniority="Junior",
            )
        )
    for index in range(3):
        records.append(
            _record(
                f"c-{index}",
                "2026-12-01",
                role="Data Engineer",
                country="Ireland",
                seniority="Senior",
            )
        )
    selected = corpus_policy.select_offers(records, policy, "2026-12-16", max_offers=6)
    counts = collections.Counter(
        (record["role_category"], record["country"], record["seniority"])
        for record in selected
    )
    # Round-robin across the three strata: two per stratum before any gets a 3rd.
    assert counts[("Data Engineer", "Spain", "Senior")] == 2
    assert counts[("Data Scientist", "Netherlands", "Junior")] == 2
    assert counts[("Data Engineer", "Ireland", "Senior")] == 2
    more = corpus_policy.select_offers(records, policy, "2026-12-16", max_offers=9)
    more_counts = collections.Counter(
        (record["role_category"], record["country"], record["seniority"])
        for record in more
    )
    # The small strata are exhausted at 2 and the large one gets the rest.
    assert more_counts[("Data Scientist", "Netherlands", "Junior")] == 2
    assert more_counts[("Data Engineer", "Ireland", "Senior")] == 3
    assert more_counts[("Data Engineer", "Spain", "Senior")] == 4
    # Deterministic and idempotent with a policy max_offers override.
    small_policy = copy.deepcopy(policy)
    small_policy["max_offers"] = 3
    first = corpus_policy.select_offers(records, small_policy, "2026-12-16")
    assert len(first) == 3
    assert corpus_policy.select_offers(first, small_policy, "2026-12-16") == first


# --- Taxonomy v2 -----------------------------------------------------------
def test_taxonomy_v2_is_versioned_and_v1_stays_unchanged():
    tax_v1 = taxonomy.load_taxonomy(taxonomy_version="v1")
    assert taxonomy.TAXONOMY_VERSION == "v2"
    assert tax_v1.taxonomy_version == "v1"
    assert len(tax_v1.skills) == 95
    assert taxonomy.get_default_taxonomy() is taxonomy.get_default_taxonomy()
    assert taxonomy.get_default_taxonomy().taxonomy_version == "v2"
    tax_v2 = taxonomy.load_taxonomy(taxonomy_version="v2")
    assert tax_v2.taxonomy_version == "v2"
    assert taxonomy.get_default_taxonomy("v2") is taxonomy.get_default_taxonomy(
        taxonomy_version="v2"
    )
    assert taxonomy.get_default_taxonomy("v2").taxonomy_version == "v2"
    assert taxonomy.load_taxonomy().taxonomy_version == "v2"
    assert taxonomy.load_taxonomy().skill_names == taxonomy.get_default_taxonomy().skill_names
    assert taxonomy.get_default_taxonomy("v1").taxonomy_version == "v1"
    # v1 catalog is preserved verbatim as the first 95 skills of v2.
    assert tax_v2.skills[: len(tax_v1.skills)] == tax_v1.skills
    assert tax_v2.categories == tax_v1.categories
    added = tax_v2.skill_names[len(tax_v1.skills) :]
    assert 30 <= len(added) <= 50
    assert len(tax_v2.skills) == len(set(tax_v2.skill_names)) == 140
    assert len(tax_v1.skills) == 95
    for skill in (
        "dbt",
        "Apache Kafka",
        "PySpark",
        "PostgreSQL",
        "MLflow",
        "Scikit-learn",
        "LangChain",
        "RAG",
        "Vector Databases",
        "Data Modeling",
        "MLOps",
        "Qlik",
        "Alteryx",
    ):
        assert skill in tax_v2.skill_names
    payload_v2 = json.loads((CONFIG_DIR / "taxonomy_v2.json").read_text(encoding="utf-8"))
    assert payload_v2["taxonomy_version"] == "v2"
    assert payload_v2["source"]["base_taxonomy"] == "taxonomy_v1"
    assert payload_v2["source"]["skill_count"] == len(tax_v2.skills)
    assert payload_v2["categories"] == list(tax_v2.categories)
    assert payload_v2["skills"][:95] == json.loads(
        (CONFIG_DIR / "taxonomy_v1.json").read_text(encoding="utf-8")
    )["skills"]
    for name in ("taxonomy_v2.json", "skill_aliases_v2.json"):
        raw = (CONFIG_DIR / name).read_text(encoding="utf-8")
        assert "\r" not in raw
        assert "/Users/" not in raw
        assert not re.search(r"[A-Za-z]:\\\\", raw)
    with pytest.raises(taxonomy.TaxonomyError):
        taxonomy.load_taxonomy(taxonomy_version="v9")
    with pytest.raises(taxonomy.TaxonomyError):
        taxonomy.get_default_taxonomy("v3")
    with pytest.raises(taxonomy.TaxonomyError):
        taxonomy.load_taxonomy(config_dir=BANK_V2_DIR, taxonomy_version="v2")


def test_taxonomy_v2_es_en_aliases_are_deterministic_and_conflict_free(tmp_path):
    tax_v2 = taxonomy.load_taxonomy(taxonomy_version="v2")
    payload = json.loads((CONFIG_DIR / "skill_aliases_v2.json").read_text(encoding="utf-8"))
    assert payload["taxonomy_version"] == "v2"
    assert set(payload["aliases"]) == set(tax_v2.skill_names)
    assert payload["case_sensitive"] == {"Go": ["Go"], "R": ["R"]}
    for canonical, aliases in payload["aliases"].items():
        assert isinstance(aliases, list)
        assert len(aliases) == len(set(aliases))
        if canonical not in payload["case_sensitive"]:
            assert taxonomy.normalize_text(canonical) in aliases
        for alias in aliases:
            assert taxonomy.normalize_text(alias) == alias
            assert tax_v2.lookup(alias) == canonical, (alias, canonical)
    assert (
        taxonomy.find_alias_conflicts(
            tax_v2.skill_names, payload["aliases"], payload["case_sensitive"]
        )
        == {}
    )
    coverage = tax_v2.coverage()
    assert coverage["skill_count"] == 140
    assert coverage["category_count"] == 9
    assert coverage["skills_resolvable_by_canonical"] == 140
    # Like v1, only GCP has no extra alias beyond its canonical name.
    assert coverage["skills_without_explicit_alias_list"] == ["GCP"]
    assert coverage["case_sensitive_skills"] == ["Go", "R"]
    expected_lookups = {
        # v1 aliases keep resolving under v2.
        "python": "Python",
        "lenguaje python": "Python",
        "aprendizaje automatico": "Machine Learning",
        "powerbi": "Power BI",
        "k8s": "Kubernetes",
        "js": "JavaScript",
        "ts": "TypeScript",
        "amazon web services": "AWS",
        "google cloud platform": "Google Cloud",
        # v2 additions (ES/EN, abbreviations, documented typos).
        "red neuronal": "Deep Learning",
        "redes neuronales": "Deep Learning",
        "procesamiento del lenguaje natural": "NLP",
        "inteligencia artificial generativa": "LLM",
        "ia generativa": "LLM",
        "genai": "LLM",
        "ml": "Machine Learning",
        "dl": "Deep Learning",
        "bi": "Power BI",
        "business intelligence": "Power BI",
        "postgres": "PostgreSQL",
        "postgresql database": "PostgreSQL",
        "bases de datos vectoriales": "Vector Databases",
        "vector database": "Vector Databases",
        "sklearn": "Scikit-learn",
        "scikit learn": "Scikit-learn",
        "kafka": "Apache Kafka",
        "apache kafka": "Apache Kafka",
        "mlflow": "MLflow",
        "langchain": "LangChain",
        "prompt engineering": "Prompt Engineering",
        "ingenieria de prompts": "Prompt Engineering",
        "rag": "RAG",
        "retrieval augmented generation": "RAG",
        "huggingface": "Hugging Face",
        "qlikview": "Qlik",
        "power query": "Power Query",
        "ssis": "SSIS",
        "microsoft sql server": "SQL Server",
        "mongodb": "MongoDB",
        "no sql": "NoSQL",
        "elastic search": "Elasticsearch",
        "phyton": "Python",
        "javascrpt": "JavaScript",
        "kubernetess": "Kubernetes",
    }
    for alias, canonical in expected_lookups.items():
        assert tax_v2.lookup(alias) == canonical, (alias, tax_v2.lookup(alias))
    # ES/EN aliases with accents/case resolve deterministically.
    assert tax_v2.lookup("Aprendizaje Automático") == "Machine Learning"
    assert tax_v2.lookup("BASES DE DATOS VECTORIALES") == "Vector Databases"
    assert tax_v2.lookup("Postgres") == "PostgreSQL"
    assert tax_v2.lookup("no existe") is None
    assert tax_v2.is_case_sensitive("go") is True
    assert tax_v2.lookup("Go") == "Go" and tax_v2.lookup("R") == "R"
    fresh = taxonomy.load_taxonomy(taxonomy_version="v2")
    assert fresh.skill_names == tax_v2.skill_names
    assert fresh.skill_aliases() == tax_v2.skill_aliases()
    assert fresh.match_aliases() == tax_v2.match_aliases()
    # A conflicting alias in a copied config is rejected by the loader.
    directory = tmp_path / "v2-cfg"
    directory.mkdir()
    for name in ("taxonomy_v2.json", "skill_aliases_v2.json"):
        (directory / name).write_text(
            (CONFIG_DIR / name).read_text(encoding="utf-8"), encoding="utf-8"
        )
    bad = copy.deepcopy(payload)
    bad["aliases"]["Python"].append("aprendizaje automatico")
    (directory / "skill_aliases_v2.json").write_text(
        json.dumps(bad, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with pytest.raises(taxonomy.AliasConflictError):
        taxonomy.load_taxonomy(directory, taxonomy_version="v2")


def test_taxonomy_v2_extracts_more_occurrences_on_bank_v2_texts(bank_v2):
    tax_v1 = taxonomy.load_taxonomy(taxonomy_version="v1")
    tax_v2 = taxonomy.load_taxonomy(taxonomy_version="v2")
    v1_occurrences = 0
    v2_occurrences = 0
    v1_mentions = 0
    v2_mentions = 0
    v2_extra_skills = set()
    for case in bank_v2.cases:
        result_v1 = extract.extract_cv(case.text, tax_v1)
        result_v2 = extract.extract_cv(case.text, tax_v2)
        v1_occurrences += len(result_v1.skills)
        v2_occurrences += len(result_v2.skills)
        v1_mentions += sum(skill.mentions for skill in result_v1.skills)
        v2_mentions += sum(skill.mentions for skill in result_v2.skills)
        v2_extra_skills |= set(result_v2.skill_names) - set(result_v1.skill_names)
    assert v2_occurrences > v1_occurrences
    assert v2_occurrences >= v1_occurrences + 300
    assert v2_mentions > v1_mentions
    for skill in ("dbt", "Apache Kafka", "PostgreSQL", "MLflow", "RAG", "Qlik"):
        assert skill in v2_extra_skills
    assert any(skill not in tax_v1.skill_names for skill in v2_extra_skills)


# --- Synthetic bank v2 -----------------------------------------------------
def _bank_v2_lines():
    lines = (BANK_V2_DIR / "cvs.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_bank_v2_fixture_is_valid_private_and_covers_distribution(
    bank_v2, manifest_v2, contract_config
):
    assert evaluate.validate_bank_manifest(manifest_v2) == []
    assert bank_v2.bank_version == "synthetic_cvs_v2"
    assert bank_v2.eval_splits == ("calibration", "validation")
    assert manifest_v2["eval_splits"] == ["calibration", "validation"]
    assert bank_v2.relevance_rule == "skills_role_bounded_v1"
    assert manifest_v2["relevance_rule"] == "skills_role_bounded_v1"
    # The manifest declares the taxonomy that labels expected_skills and that
    # the job uses (v1); v2 taxonomy stays opt-in until T-15/T-17.
    assert manifest_v2["taxonomy_version"] == "v1"
    declared_taxonomy = taxonomy.load_taxonomy(
        taxonomy_version=manifest_v2["taxonomy_version"]
    )
    assert declared_taxonomy.taxonomy_version == "v1"
    assert manifest_v2["cvs_file"] == "cvs.jsonl"
    assert manifest_v2["generator_version"] == "synthetic_cvs_v2_generator_v2"
    assert set(manifest_v2) <= set(evaluate.BANK_MANIFEST_REQUIRED) | set(
        evaluate.BANK_MANIFEST_OPTIONAL
    )
    cases = manifest_v2["cases"]
    assert 300 <= len(cases) <= 500
    assert len(cases) == len(bank_v2.cases) == 400
    assert [case["id"] for case in cases] == [case.case_id for case in bank_v2.cases]
    assert len({case["id"] for case in cases}) == len(cases)
    assert [case["id"] for case in cases] == sorted(case["id"] for case in cases)
    assert manifest_v2["split_counts"] == {
        "calibration": 200,
        "validation": 100,
        "test": 100,
    }
    allowed_case_keys = {
        "id",
        "split",
        "language",
        "style",
        "kind",
        "expected_role",
        "expected_seniority",
        "expected_country",
        "expected_skills",
        "expected_abstention",
        "years_experience",
        "preferences",
    }
    for case in cases:
        assert set(case) == allowed_case_keys
        assert case["split"] in evaluate.EVAL_SPLITS
        assert case["language"] in ("es", "en", "bilingual")
        assert case["style"] in DOCUMENTED_STYLES
        assert case["kind"] in evaluate.BANK_KINDS
        assert isinstance(case["expected_abstention"], bool)
        assert case["expected_skills"] == sorted(set(case["expected_skills"]))
        if case["expected_abstention"] is False:
            assert case["kind"] == "signal"
            assert case["expected_role"] in KNOWN_ROLES
            assert case["expected_country"] in EXPECTED_COUNTRIES
            assert case["expected_seniority"] in EXPECTED_SENIORITIES
            assert case["expected_skills"]
            assert 0 <= case["years_experience"] <= 15
            assert isinstance(case["preferences"], dict)
        else:
            assert case["kind"] in ("ood", "no_signal")
            assert case["expected_role"] is None
            assert case["expected_country"] is None
            assert case["expected_seniority"] is None
            assert case["expected_skills"] == []
            assert case["years_experience"] is None
            assert case["preferences"] is None
    assert {case["language"] for case in cases} == {"es", "en", "bilingual"}
    assert {case["style"] for case in cases} == DOCUMENTED_STYLES
    assert {case["kind"] for case in cases} == set(evaluate.BANK_KINDS)
    signal_cases = [case for case in cases if case["kind"] == "signal"]
    assert {case["expected_role"] for case in signal_cases} == set(KNOWN_ROLES)
    assert {case["expected_country"] for case in signal_cases} == EXPECTED_COUNTRIES
    assert {
        case["expected_seniority"] for case in signal_cases
    } == EXPECTED_SENIORITIES
    years = {case["years_experience"] for case in signal_cases}
    assert min(years) == 0 and max(years) == 15
    assert years == set(range(0, 16))
    preference_keys = {
        key for case in signal_cases for key in case["preferences"].keys()
    }
    assert {"country", "work_mode", "min_salary_eur"} <= preference_keys
    abstention_rate = sum(
        1 for case in cases if case["expected_abstention"]
    ) / len(cases)
    assert 0.10 <= abstention_rate <= 0.15
    assert sum(1 for case in cases if case["kind"] == "ood") > 0
    assert sum(1 for case in cases if case["kind"] == "no_signal") > 0
    # Splits are stratified: every split has every language, role, seniority,
    # style and kind; career_change/multirole styles only label signal cases.
    for split in ("calibration", "validation", "test"):
        in_split = [case for case in cases if case["split"] == split]
        assert in_split
        assert {case["language"] for case in in_split} == {"es", "en", "bilingual"}
        assert {case["style"] for case in in_split} == DOCUMENTED_STYLES
        assert {case["kind"] for case in in_split} == set(evaluate.BANK_KINDS)
        split_signal = [case for case in in_split if case["kind"] == "signal"]
        assert {case["expected_role"] for case in split_signal} == set(KNOWN_ROLES)
        assert {
            case["expected_seniority"] for case in split_signal
        } == EXPECTED_SENIORITIES
        assert {case["expected_country"] for case in split_signal} == EXPECTED_COUNTRIES
        for style in ("career_change", "multirole", "negations"):
            styled = [case for case in split_signal if case["style"] == style]
            assert len(styled) >= 5, (split, style)
    for case in cases:
        if case["style"] in SPECIAL_STYLES or case["style"] == "negations":
            assert case["kind"] == "signal", case["id"]
    # JSONL CVs match the manifest ids, are unique and stay scanner-clean.
    cv_entries = _bank_v2_lines()
    assert [entry["id"] for entry in cv_entries] == [case["id"] for case in cases]
    assert all(set(entry) == {"id", "content"} for entry in cv_entries)
    assert len({entry["content"] for entry in cv_entries}) == len(cv_entries)
    by_id = {entry["id"]: entry["content"] for entry in cv_entries}
    for case in bank_v2.cases:
        assert case.text == by_id[case.case_id]
        assert case.text.strip()
        assert extract.redact_pii(case.text) == case.text, case.case_id
        assert "@" not in case.text
        assert "http://" not in case.text and "https://" not in case.text
        assert "www." not in case.text
        assert not re.search(r"(?<!\d)\d{9}(?!\d)", case.text)
        assert not re.search(r"\d{3}[\s.\-]\d{3}[\s.\-]\d{3}", case.text)
        assert not re.search(r"(?<![A-Za-z0-9])\d{8}[A-Za-z](?![A-Za-z0-9])", case.text)
        assert "description_clean" not in case.text
        assert all(len(line) <= 120 for line in case.text.splitlines())
    assert features.scan_forbidden_content(manifest_v2, contract_config) == []
    all_lines = [line for case in bank_v2.cases for line in case.text.splitlines()]
    assert features.scan_forbidden_content({"lines": all_lines}, contract_config) == []
    assert features.scan_forbidden_content(
        {"manifest": manifest_v2, "lines": all_lines}, contract_config
    ) == []
    # Labels match the declared taxonomy v1 extraction (evaluation works).
    tax_v1 = declared_taxonomy
    for case in bank_v2.cases:
        result = extract.extract_cv(case.text, tax_v1)
        assert set(result.skill_names) == set(case.expected_skills), case.case_id
        if case.language in ("es", "en"):
            assert result.language == case.language, case.case_id
        if case.kind == "signal":
            assert result.skill_names
            assert result.unknown_count >= 0
        else:
            assert result.skill_names == ()


def _load_generator_module():
    spec = importlib.util.spec_from_file_location("generate_bank_v2", GENERATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_bank_v2_career_change_and_multirole_coverage(bank_v2):
    module = _load_generator_module()
    career_cases = [case for case in bank_v2.cases if case.style == "career_change"]
    multirole_cases = [case for case in bank_v2.cases if case.style == "multirole"]
    assert len(career_cases) >= 30
    assert len(multirole_cases) >= 30
    assert all(case.kind == "signal" for case in career_cases + multirole_cases)
    for case in career_cases:
        normalized = " ".join(case.text.split()).lower()
        if case.language in ("es", "bilingual"):
            assert "trayectoria previa" in normalized, case.case_id
            assert "transicion profesional" in normalized, case.case_id
            assert any(
                es_background in normalized
                for es_background, _en_background in module.CAREER_BACKGROUNDS
            ), case.case_id
        if case.language in ("en", "bilingual"):
            assert "previous career" in normalized, case.case_id
            assert "career transition into data" in normalized, case.case_id
            assert any(
                en_background in normalized
                for _es_background, en_background in module.CAREER_BACKGROUNDS
            ), case.case_id
        assert case.expected_role in KNOWN_ROLES
        assert case.expected_skills
    for case in multirole_cases:
        normalized = " ".join(case.text.split()).lower()
        primary_es, primary_en = module.ROLE_HEADINGS[case.expected_role]
        other_headings = [
            heading
            for role, headings in module.ROLE_HEADINGS.items()
            if role != case.expected_role
            for heading in headings
        ]
        if case.language in ("es", "bilingual"):
            assert "perfil multirrol" in normalized, case.case_id
            assert primary_es.lower() in normalized, case.case_id
            assert any(heading.lower() in normalized for heading in other_headings), (
                case.case_id
            )
        if case.language in ("en", "bilingual"):
            assert "multirole profile" in normalized, case.case_id
            assert primary_en.lower() in normalized, case.case_id
            assert any(heading.lower() in normalized for heading in other_headings), (
                case.case_id
            )
        assert case.expected_role in KNOWN_ROLES
        assert case.expected_skills
    for split in ("calibration", "validation", "test"):
        assert sum(1 for case in career_cases if case.split == split) >= 5
        assert sum(1 for case in multirole_cases if case.split == split) >= 5


def test_bank_v2_abbreviations_resolve_in_v2_and_appear_broadly(bank_v2):
    module = _load_generator_module()
    tax_v2 = taxonomy.load_taxonomy(taxonomy_version="v2")
    abbreviations = list(module.ABBREVIATIONS)
    assert len(abbreviations) >= 10
    for surface, canonical in abbreviations:
        assert tax_v2.lookup(surface) == canonical, (surface, tax_v2.lookup(surface))
    patterns = [
        (
            surface,
            canonical,
            re.compile(r"(?<![\w])" + re.escape(surface) + r"(?![\w])"),
        )
        for surface, canonical in abbreviations
    ]
    cases_with_abbrev = 0
    total_occurrences = 0
    per_split = collections.Counter()
    used_surfaces = set()
    for case in bank_v2.cases:
        result_v2 = extract.extract_cv(case.text, tax_v2)
        found = False
        for surface, canonical, pattern in patterns:
            matches = pattern.findall(case.text)
            if not matches:
                continue
            found = True
            used_surfaces.add(surface)
            total_occurrences += len(matches)
            assert canonical in result_v2.skill_names, (case.case_id, surface)
        if found:
            cases_with_abbrev += 1
            per_split[case.split] += 1
    assert cases_with_abbrev >= 150
    assert total_occurrences >= 300
    assert len(used_surfaces) >= 10
    assert all(per_split[split] >= 20 for split in ("calibration", "validation", "test"))
    for surface in used_surfaces:
        assert tax_v2.lookup(surface) is not None


def test_bank_v2_v1_negations_and_variable_skill_order(bank_v2):
    module = _load_generator_module()
    tax_v1 = taxonomy.load_taxonomy(taxonomy_version="v1")
    negated_skills = tuple(module.V1_NEGATED_SKILLS)
    assert {"Power BI", "Spark", "Docker"} <= set(negated_skills)
    negative_cases = [case for case in bank_v2.cases if case.style == "negations"]
    assert len(negative_cases) >= 25
    assert all(case.kind == "signal" for case in negative_cases)
    prefixes_es = ("no he usado ", "sin experiencia en ", "no he trabajado con ")
    prefixes_en = (
        "i have not used ",
        "no experience with ",
        "i have not worked with ",
    )
    per_split_neg = collections.Counter()
    for case in negative_cases:
        normalized = " ".join(case.text.split()).lower()
        assert any(
            prefix + skill.lower() in normalized
            for prefix in prefixes_es + prefixes_en
            for skill in negated_skills
        ), case.case_id
        assert set(case.expected_skills) & set(negated_skills), case.case_id
        per_split_neg[case.split] += 1
    assert all(per_split_neg[split] >= 5 for split in ("calibration", "validation", "test"))
    # Skill order is not always alphabetical: first-occurrence order in text.
    non_alpha_cases = 0
    non_alpha_by_split = collections.Counter()
    ats_cases = 0
    for case in bank_v2.cases:
        if case.kind != "signal":
            continue
        extraction = extract.extract_cv(case.text, tax_v1)
        order = [skill.skill for skill in extraction.skills]
        assert set(order) == set(case.expected_skills), case.case_id
        if order != sorted(order):
            non_alpha_cases += 1
            non_alpha_by_split[case.split] += 1
        if case.style == "ats_compact":
            normalized_upper = case.text.upper()
            assert "SKILLS | " in normalized_upper or "HABILIDADES | " in normalized_upper
            assert " | " in normalized_upper.split("SKILLS | ", 1)[-1]
            ats_cases += 1
    assert non_alpha_cases >= 150
    assert all(
        non_alpha_by_split[split] >= 20
        for split in ("calibration", "validation", "test")
    )
    assert ats_cases >= 20


def test_bank_v2_generator_is_byte_deterministic_and_small(tmp_path):
    module = _load_generator_module()
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first_summary = module.write_bank(output_dir=first_dir)
    second_summary = module.write_bank(output_dir=second_dir)
    assert first_summary == second_summary
    manifest_bytes = (first_dir / "manifest.json").read_bytes()
    cvs_bytes = (first_dir / "cvs.jsonl").read_bytes()
    assert manifest_bytes == (second_dir / "manifest.json").read_bytes()
    assert cvs_bytes == (second_dir / "cvs.jsonl").read_bytes()
    assert manifest_bytes == (BANK_V2_DIR / "manifest.json").read_bytes()
    assert cvs_bytes == (BANK_V2_DIR / "cvs.jsonl").read_bytes()
    assert b"\r" not in manifest_bytes and b"\r" not in cvs_bytes
    assert manifest_bytes.endswith(b"\n") and cvs_bytes.endswith(b"\n")
    text = manifest_bytes.decode("utf-8")
    assert "generated_at" not in text
    assert "profiles.jsonl" not in text  # generator never embeds source paths
    assert not re.search(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", text)
    assert not re.search(r"[A-Za-z]:\\\\", text)
    assert "/Users/" not in text
    # Bounded fixture size (~376 KiB measured) for fast offline evaluation.
    assert len(manifest_bytes) + len(cvs_bytes) < 800_000
    assert len(cvs_bytes) < 400_000
    assert len(manifest_bytes) < 400_000
    # The committed fixture matches the generator output exactly.
    assert hashlib.sha256(manifest_bytes).hexdigest() == hashlib.sha256(
        (BANK_V2_DIR / "manifest.json").read_bytes()
    ).hexdigest()
    assert hashlib.sha256(cvs_bytes).hexdigest() == hashlib.sha256(
        (BANK_V2_DIR / "cvs.jsonl").read_bytes()
    ).hexdigest()


def test_bank_v2_distribution_is_derived_from_real_corpus_fixture(manifest_v2):
    profiles = [
        json.loads(line)
        for line in (REAL_CORPUS_DIR / "profiles.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    signal_cases = [case for case in manifest_v2["cases"] if case["kind"] == "signal"]
    total = len(signal_cases)
    real_roles = collections.Counter(profile["role_category"] for profile in profiles)
    role_counts = collections.Counter(case["expected_role"] for case in signal_cases)
    for role, real_count in real_roles.items():
        expected = total * real_count / len(profiles)
        assert abs(role_counts[role] - expected) <= 2.5, role
    real_countries = collections.Counter(
        profile["country"]
        for profile in profiles
        if profile["country"] not in ("Europe", "(Not specified)")
    )
    country_counts = collections.Counter(
        case["expected_country"] for case in signal_cases
    )
    country_total = sum(real_countries.values())
    for country, real_count in real_countries.items():
        expected = total * real_count / country_total
        assert abs(country_counts[country] - expected) <= 2.5, country
    mapped = {"Senior": "Senior", "Mid-Senior": "Mid", "Junior": "Junior", "Intern": "Junior", "Executive": "Executive"}
    real_seniorities = collections.Counter(
        mapped[profile["seniority"]]
        for profile in profiles
        if profile["seniority"] in mapped
    )
    seniority_counts = collections.Counter(
        case["expected_seniority"] for case in signal_cases
    )
    seniority_total = sum(real_seniorities.values())
    for seniority, real_count in real_seniorities.items():
        expected = total * real_count / seniority_total
        assert abs(seniority_counts[seniority] - expected) <= 2.5, seniority


def test_bank_v2_fixture_is_not_git_ignored():
    relative = "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2/cvs.jsonl"
    cvs_path = BANK_V2_DIR / "cvs.jsonl"
    assert cvs_path.is_file()
    assert (BANK_V2_DIR / "manifest.json").is_file()
    assert GENERATOR_PATH.is_file()
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "*.jsonl" in gitignore
    assert f"!{relative}" in gitignore
    assert gitignore.index(f"!{relative}") > gitignore.index("*.jsonl")
    gitattributes = (REPO_ROOT / ".gitattributes").read_text(
        encoding="utf-8"
    ).splitlines()
    assert (
        "databricks_notebooks/cv_recommender/fixtures/synthetic_cvs_v2/* -text"
        in gitattributes
    )
    assert b"\r" not in cvs_path.read_bytes()
    assert b"\r" not in (BANK_V2_DIR / "manifest.json").read_bytes()
    git = shutil.which("git")
    if not (git and (REPO_ROOT / ".git").exists()):
        return
    ignored = subprocess.run(
        [git, "check-ignore", "-q", "--", relative],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ignored.returncode == 1, ignored.stdout + ignored.stderr
    untracked = subprocess.run(
        [git, "ls-files", "--others", "--exclude-standard", "--", relative],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    tracked = subprocess.run(
        [git, "ls-files", "--error-unmatch", "--", relative],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert tracked.returncode == 0 or relative in untracked.stdout.splitlines()


def test_bank_v2_validation_split_evaluates_with_fixture_artifact(bank_v2):
    artifact = contract.loads_strict(ARTIFACT_FIXTURE.read_text(encoding="utf-8"))
    tax = taxonomy.load_taxonomy(taxonomy_version=artifact["taxonomy_version"])
    started = time.perf_counter()
    outcome = evaluate.evaluate_bank(
        bank_v2, artifact, tax, None, splits=["validation"], diagnostics=True
    )
    elapsed = time.perf_counter() - started
    report = outcome.report
    details = outcome.details
    assert schema.validate_eval_report(report) == []
    assert report["metrics"]["determinism_ok"] is True
    assert report["evaluation_version"] == "eval_v2"
    assert details["splits"]["selected"] == ["validation"]
    assert details["cases_total"] == 100
    assert details["cases_signal"] == 87
    assert details["skipped_no_relevant"]["bank"] == 57
    assert details["skipped_no_relevant"]["bank"] + details["signal_queries"] == 87
    assert details["signal_queries"] == 30
    assert details["holdout_queries"] == 9
    assert details["retrieval_queries"] == 39
    assert "diagnostics" in report
    assert report["diagnostics"]["bank_queries"] == 30
    assert report["diagnostics"]["holdout_queries"] == 9
    for query in report["diagnostics"]["queries"]:
        if query["source"] == "bank":
            assert query["relevant_total"] <= evaluate.RELEVANCE_MAX
            assert query["relevant_total"] > 0
    # Light, non-fragile performance guard (measured runtime is ~1 s locally).
    assert elapsed < 60.0
