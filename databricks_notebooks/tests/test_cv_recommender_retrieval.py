"""Offline tests for hybrid retrieval, traceable ranking, salary and report (spec 017, T-09).

Standard library + pytest only; optional numpy is imported inside one test
with ``pytest.importorskip``. No Spark, network or SQL. Fixtures are synthetic
and contain no real data or PII. Every test name includes one of the official
lowercase ``-k`` keywords: hybrid, filter, ranking, salary, abstain, coverage.
"""
import ast
import builtins
import copy
import datetime
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import contract, extract, features, ranking, report, retrieval, salary, schema, taxonomy  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
FIXTURE_DIR = PACKAGE_DIR / "fixtures"
ARTIFACT_PATH = FIXTURE_DIR / "synthetic_cvs" / "artifact_fixture.json"
CV_AE_PATH = FIXTURE_DIR / "synthetic_cvs" / "cv-ae-en.txt"
OFFERS_RAW_PATH = FIXTURE_DIR / "offers" / "synthetic_offers.json"
CORE_MODULES = ("retrieval.py", "ranking.py", "salary.py", "report.py")
REQUIRED_RECOMMENDATION_KEYS = set(schema.RECOMMENDATION_REQUIRED)
WEIGHT_KEYS = (
    "hybrid",
    "skills_matched",
    "skills_missing",
    "role",
    "seniority",
    "location",
    "salary",
    "freshness",
)
AE_TOP5 = [
    "synth-offer-12",
    "synth-offer-06",
    "synth-offer-14",
    "synth-offer-04",
    "synth-offer-11",
]


@pytest.fixture(scope="module")
def tax():
    return taxonomy.load_taxonomy()


@pytest.fixture(scope="module")
def artifact():
    return contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def offers(artifact):
    return retrieval.offers_from_artifact(artifact)


@pytest.fixture(scope="module")
def retrieval_config():
    return retrieval.load_retrieval_config(CONFIG_DIR)


@pytest.fixture(scope="module")
def rerank_config():
    return ranking.load_rerank_config(CONFIG_DIR)


@pytest.fixture(scope="module")
def salary_config():
    return salary.load_salary_config(CONFIG_DIR)


@pytest.fixture(scope="module")
def ae_query(tax):
    text = CV_AE_PATH.read_text(encoding="utf-8")
    return extract.extract_cv(text, tax).to_cv_query()


def _cv_query(
    skills,
    *,
    preferences=None,
    years_experience=None,
    evidence=None,
    language="en",
    taxonomy_version="v1",
):
    items = []
    for index, skill in enumerate(skills):
        if evidence is not None and skill in evidence:
            item_evidence = dict(evidence[skill])
        else:
            item_evidence = {
                "start": index * 10,
                "end": index * 10 + max(1, len(skill)),
                "snippet_redacted": f"Experience with {skill} in data projects",
            }
        items.append({"skill": skill, "evidence": item_evidence})
    return {
        "skills": items,
        "taxonomy_version": taxonomy_version,
        "language": language,
        "years_experience": years_experience,
        "preferences": preferences,
    }


def _profile_by_id(offers, job_id):
    return next(profile for profile in offers if profile.job_id == job_id)


def _round6(value):
    rounded = round(float(value), 6)
    return 0.0 if rounded == 0 else rounded


def _centroid(vectors):
    if not vectors:
        return None
    dim = len(vectors[0])
    count = float(len(vectors))
    return tuple(sum(vector[i] for vector in vectors) / count for i in range(dim))


def _cosine(left, right):
    if left is None or right is None:
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = sum(a * a for a in left)
    right_norm = sum(b * b for b in right)
    if left_norm <= 0.0 or right_norm <= 0.0:
        return 0.0
    value = dot / (math.sqrt(left_norm) * math.sqrt(right_norm))
    return max(-1.0, min(1.0, value))


def _tables(artifact):
    model = artifact["model"]
    names = [item["name"] for item in model["skill_vocab"]]
    skill_index = {name: index for index, name in enumerate(names)}
    skill_vectors = [[float(value) for value in row] for row in model["embeddings"]["skill"]]
    role_vocab = list(model["role_vocab"])
    role_index = {name: index for index, name in enumerate(role_vocab)}
    role_vectors = [[float(value) for value in row] for row in model["embeddings"]["role"]]
    return names, skill_index, skill_vectors, role_vocab, role_index, role_vectors


def _query_vector(artifact, skills):
    _names, skill_index, skill_vectors, _roles, _role_index, _role_vectors = _tables(artifact)
    known = sorted(
        {skill for skill in skills if skill in skill_index},
        key=lambda skill: skill_index[skill],
    )
    return _centroid([skill_vectors[skill_index[skill]] for skill in known])


def _offer_vector(artifact, profile):
    _names, skill_index, skill_vectors, _roles, role_index, role_vectors = _tables(artifact)
    vectors = [
        skill_vectors[skill_index[skill]]
        for skill in profile.skills
        if skill in skill_index
    ]
    if profile.role_category in role_index:
        vectors.append(role_vectors[role_index[profile.role_category]])
    return _centroid(vectors)


def _manual_weighted_candidate(artifact, query_skills, profile, weights=None):
    model = artifact["model"]
    known = sorted(
        {skill for skill in query_skills if skill in _tables(artifact)[1]},
        key=lambda skill: _tables(artifact)[1][skill],
    )
    query_vector = _query_vector(artifact, known)
    offer_vector = _offer_vector(artifact, profile)
    cosine = _cosine(query_vector, offer_vector)
    raw_bm25 = features.bm25_score(
        known, features.offer_tokens(profile), model["bm25"]
    )
    bm25_component = raw_bm25 / (1.0 + raw_bm25) if raw_bm25 > 0.0 else 0.0
    vector_component = max(0.0, cosine)
    resolved_weights = weights or {"bm25": 0.6, "vector": 0.4}
    hybrid = (
        resolved_weights["bm25"] * bm25_component
        + resolved_weights["vector"] * vector_component
    )
    scale = resolved_weights["bm25"] + resolved_weights["vector"]
    return {
        "job_id": profile.job_id,
        "bm25_raw": _round6(raw_bm25),
        "bm25_component": _round6(bm25_component),
        "vector_similarity": _round6(cosine),
        "vector_component": _round6(vector_component),
        "hybrid_score": _round6(hybrid),
        "hybrid_normalized": _round6(hybrid / scale if scale > 0 else 0.0),
    }


def _ast_imports(source):
    tree = ast.parse(source)
    imported = []

    def walk(node, depth):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk(child, depth + 1)
                continue
            if isinstance(child, ast.Import):
                for alias in child.names:
                    imported.append((alias.name, depth))
            elif isinstance(child, ast.ImportFrom):
                module = child.module or ""
                imported.append((module, depth))
                for alias in child.names:
                    if alias.name and alias.name != "*":
                        imported.append((f"{module}.{alias.name}", depth))
            walk(child, depth)

    walk(tree, 0)
    return imported, tree


def _ast_clock_calls(tree):
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            attr = None
            if isinstance(func, ast.Attribute):
                attr = func.attr
            elif isinstance(func, ast.Name):
                attr = func.id
            if attr in ("now", "utcnow", "today", "time"):
                names.append(attr)
    return names


# --- Hybrid retrieval -------------------------------------------------------
def test_hybrid_weighted_sum_matches_documented_formula(artifact, offers):
    query = _cv_query(["Python", "SQL"])
    result = retrieval.retrieve(artifact, query, top_n=16, backend="pure")
    assert result.abstained is False
    assert result.abstention_reason is None
    assert result.retrieval_version == "retrieval_v2"
    assert result.fusion_method == "weighted_sum"
    assert result.query_skills == ("Python", "SQL")
    assert result.unknown_skills == ()
    assert result.filters_applied == {
        "filters": {},
        "total_offers": 16,
        "eligible_offers": 16,
        "excluded_offers": 0,
    }
    assert len(result.candidates) == 16
    expected = [
        _manual_weighted_candidate(artifact, ["Python", "SQL"], profile)
        for profile in offers
    ]
    expected.sort(key=lambda item: (-item["hybrid_score"], item["job_id"]))
    for got, want in zip(result.candidates, expected):
        for key in (
            "job_id",
            "bm25_raw",
            "bm25_component",
            "vector_similarity",
            "vector_component",
            "hybrid_score",
            "hybrid_normalized",
        ):
            assert got[key] == want[key], (got["job_id"], key)
    ordered = sorted(
        result.candidates, key=lambda item: (-item["hybrid_score"], item["job_id"])
    )
    assert [item["job_id"] for item in result.candidates] == [
        item["job_id"] for item in ordered
    ]
    assert result.best_hybrid_score == result.candidates[0]["hybrid_score"]


def test_hybrid_unknown_skills_are_ignored_and_reported(artifact):
    base = retrieval.retrieve(artifact, _cv_query(["Python"]), top_n=16)
    mixed = retrieval.retrieve(
        artifact, _cv_query(["Python", "COBOL", "Kafka", "Python"]), top_n=16
    )
    assert mixed.query_skills == ("Python",)
    assert mixed.unknown_skills == ("COBOL", "Kafka")
    assert mixed.candidates == base.candidates
    assert mixed.abstained is False


def test_hybrid_rrf_fusion_uses_config_ranks_and_k(artifact, ae_query, retrieval_config):
    cfg = copy.deepcopy(retrieval_config)
    cfg["fusion_method"] = "rrf"
    cfg["rrf_k"] = 60
    result = retrieval.retrieve(artifact, ae_query, config=cfg, top_n=16)
    assert result.fusion_method == "rrf"
    assert result.abstained is False
    assert result.candidates[0]["job_id"] == "synth-offer-12"
    assert result.candidates[0]["hybrid_score"] == _round6(1.0 / 61.0)
    assert result.candidates[0]["hybrid_normalized"] == 1.0
    for candidate in result.candidates:
        expected = 0.0
        if candidate["bm25_rank"] is not None:
            expected += 0.6 / (60 + candidate["bm25_rank"])
        if candidate["vector_rank"] is not None:
            expected += 0.4 / (60 + candidate["vector_rank"])
        assert candidate["hybrid_score"] == _round6(expected)
        assert candidate["hybrid_normalized"] == _round6(expected / (1.0 / 61.0))
    ordered = sorted(
        result.candidates, key=lambda item: (-item["hybrid_score"], item["job_id"])
    )
    assert [item["job_id"] for item in result.candidates] == [
        item["job_id"] for item in ordered
    ]
    other_cfg = copy.deepcopy(cfg)
    other_cfg["rrf_k"] = 10
    other = retrieval.retrieve(artifact, ae_query, config=other_cfg, top_n=16)
    assert other.candidates[0]["hybrid_score"] == _round6(1.0 / 11.0)
    assert other.candidates[0]["hybrid_score"] != result.candidates[0]["hybrid_score"]


def test_hybrid_config_weights_override_changes_result(
    artifact, ae_query, retrieval_config
):
    default = retrieval.retrieve(artifact, ae_query, top_n=16)
    explicit_cfg = copy.deepcopy(retrieval_config)
    explicit_cfg["weights"] = {"bm25": 0.6, "vector": 0.4}
    explicit = retrieval.retrieve(artifact, ae_query, config=explicit_cfg, top_n=16)
    assert default.to_dict() == explicit.to_dict()
    assert retrieval_config["weights"] is None
    bm25_cfg = copy.deepcopy(retrieval_config)
    bm25_cfg["weights"] = {"bm25": 1.0, "vector": 0.0}
    vector_cfg = copy.deepcopy(retrieval_config)
    vector_cfg["weights"] = {"bm25": 0.0, "vector": 1.0}
    bm25_result = retrieval.retrieve(artifact, ae_query, config=bm25_cfg, top_n=16)
    vector_result = retrieval.retrieve(artifact, ae_query, config=vector_cfg, top_n=16)
    assert bm25_result.candidates != vector_result.candidates
    assert bm25_result.candidates[1]["job_id"] != vector_result.candidates[1]["job_id"]
    assert all(
        item["hybrid_score"] == item["bm25_component"]
        for item in bm25_result.candidates
    )
    assert all(
        item["hybrid_score"] == item["vector_component"]
        for item in vector_result.candidates
    )


def test_hybrid_min_score_abstains_insufficient_signal(
    artifact, ae_query, retrieval_config
):
    cfg = copy.deepcopy(retrieval_config)
    cfg["min_hybrid_score"] = 0.99
    strict = retrieval.retrieve(artifact, ae_query, config=cfg)
    assert strict.abstained is True
    assert strict.abstention_reason == "insufficient_signal"
    assert strict.candidates == ()
    assert strict.best_hybrid_score == 0.934425
    cfg["min_hybrid_score"] = 0.0
    relaxed = retrieval.retrieve(artifact, ae_query, config=cfg)
    assert relaxed.abstained is False
    unused = retrieval.retrieve(artifact, _cv_query(["Java"]))
    assert unused.abstained is True
    assert unused.abstention_reason == "insufficient_signal"
    assert unused.best_hybrid_score == 0.0
    assert unused.candidates == ()


def test_hybrid_empty_or_unknown_skills_abstain_no_known_skills(artifact):
    empty = retrieval.retrieve(
        artifact, schema.CvQuery(skills=(), taxonomy_version="v1")
    )
    assert empty.abstained is True
    assert empty.abstention_reason == "no_known_skills"
    assert empty.query_skills == ()
    assert empty.unknown_skills == ()
    assert empty.candidates == ()
    assert empty.best_hybrid_score == 0.0
    unknown = retrieval.retrieve(
        artifact, _cv_query(["COBOL", "Kafka", "Haskell"])
    )
    assert unknown.abstained is True
    assert unknown.abstention_reason == "no_known_skills"
    assert unknown.query_skills == ()
    assert unknown.unknown_skills == ("COBOL", "Haskell", "Kafka")
    assert unknown.candidates == ()


# --- Filters ----------------------------------------------------------------
def test_filter_preferences_and_explicit_filters_are_hard_and_deterministic(
    artifact, offers, ae_query
):
    query = copy.deepcopy(ae_query)
    query["preferences"] = {"country": "Spain", "work_mode": "Hybrid"}
    result = retrieval.retrieve(artifact, query)
    assert result.abstained is False
    assert result.filters_applied == {
        "filters": {"country": ["Spain"], "work_mode": ["Hybrid"]},
        "total_offers": 16,
        "eligible_offers": 2,
        "excluded_offers": 14,
    }
    assert {item["job_id"] for item in result.candidates} <= {
        "synth-offer-01",
        "synth-offer-05",
    }
    assert len(result.candidates) == 2
    overridden = retrieval.retrieve(
        artifact, query, filters={"country": ["Netherlands", "Ireland"]}
    )
    assert overridden.filters_applied == {
        "filters": {"country": ["Ireland", "Netherlands"], "work_mode": ["Hybrid"]},
        "total_offers": 16,
        "eligible_offers": 3,
        "excluded_offers": 13,
    }
    assert {item["job_id"] for item in overridden.candidates} <= {
        "synth-offer-03",
        "synth-offer-10",
        "synth-offer-11",
    }
    senior = retrieval.retrieve(
        artifact, _cv_query(["Python"]), filters={"seniority": "Senior"}
    )
    expected_senior = {
        profile.job_id for profile in offers if profile.seniority == "Senior"
    }
    assert expected_senior == {
        "synth-offer-02",
        "synth-offer-07",
        "synth-offer-09",
        "synth-offer-12",
    }
    assert senior.filters_applied["eligible_offers"] == 4
    assert {item["job_id"] for item in senior.candidates} <= expected_senior
    assert all(profile.seniority is not None for profile in offers if profile.job_id in expected_senior)
    unfiltered = retrieval.retrieve(artifact, _cv_query(["Python"]), top_n=16)
    unfiltered_01 = next(
        item for item in unfiltered.candidates if item["job_id"] == "synth-offer-01"
    )
    filtered = retrieval.retrieve(
        artifact,
        _cv_query(["Python"], preferences={"country": "Spain"}),
        top_n=16,
    )
    filtered_01 = next(
        item for item in filtered.candidates if item["job_id"] == "synth-offer-01"
    )
    assert filtered_01["bm25_raw"] > unfiltered_01["bm25_raw"]


def test_filter_min_salary_excludes_missing_and_below_threshold(artifact, offers):
    query = _cv_query(["Python", "SQL", "Spark", "ETL"])
    result = retrieval.retrieve(artifact, query, filters={"min_salary_eur": 60000})
    expected = {
        profile.job_id
        for profile in offers
        if profile.salary_max_eur is not None and profile.salary_max_eur >= 60000
    }
    assert expected == {
        "synth-offer-01",
        "synth-offer-02",
        "synth-offer-07",
        "synth-offer-08",
        "synth-offer-09",
        "synth-offer-11",
        "synth-offer-15",
    }
    assert result.filters_applied == {
        "filters": {"min_salary_eur": 60000.0},
        "total_offers": 16,
        "eligible_offers": 7,
        "excluded_offers": 9,
    }
    assert {item["job_id"] for item in result.candidates} == expected
    assert "synth-offer-06" not in {item["job_id"] for item in result.candidates}
    assert "synth-offer-04" not in {item["job_id"] for item in result.candidates}
    pref_query = _cv_query(["Python", "SQL"], preferences={"min_salary_eur": 60000})
    pref_result = retrieval.retrieve(artifact, pref_query)
    assert {item["job_id"] for item in pref_result.candidates} == expected
    combined = retrieval.retrieve(
        artifact,
        _cv_query(["Python", "SQL"]),
        filters={"country": "Spain", "min_salary_eur": 50000},
    )
    assert combined.filters_applied == {
        "filters": {"country": ["Spain"], "min_salary_eur": 50000.0},
        "total_offers": 16,
        "eligible_offers": 1,
        "excluded_offers": 15,
    }
    assert [item["job_id"] for item in combined.candidates] == ["synth-offer-01"]


def test_filter_no_candidates_abstains_no_candidates(artifact, ae_query):
    result = retrieval.retrieve(
        artifact, ae_query, filters={"country": "Atlantis"}
    )
    assert result.abstained is True
    assert result.abstention_reason == "no_candidates"
    assert result.candidates == ()
    assert result.best_hybrid_score == 0.0
    assert result.filters_applied == {
        "filters": {"country": ["Atlantis"]},
        "total_offers": 16,
        "eligible_offers": 0,
        "excluded_offers": 16,
    }
    empty_corpus = retrieval.retrieve(artifact, ae_query, offers=[])
    assert empty_corpus.abstained is True
    assert empty_corpus.abstention_reason == "no_candidates"
    assert empty_corpus.filters_applied["eligible_offers"] == 0


def test_filter_invalid_queries_filters_and_backends_raise_errors(artifact):
    query = _cv_query(["Python"])
    with pytest.raises(retrieval.RetrievalError):
        retrieval.retrieve(artifact, query, filters={"language": "en"})
    with pytest.raises(retrieval.RetrievalError):
        retrieval.retrieve(artifact, query, filters={"min_salary_eur": -1})
    with pytest.raises(retrieval.RetrievalError):
        retrieval.retrieve(artifact, query, filters={"country": 123})
    with pytest.raises(retrieval.RetrievalError):
        retrieval.retrieve(artifact, query, top_n=0)
    with pytest.raises(retrieval.RetrievalError):
        retrieval.retrieve(artifact, query, backend="unsupported")
    invalid_query = copy.deepcopy(query)
    invalid_query["preferences"] = {"unknown": "x"}
    with pytest.raises(retrieval.RetrievalError):
        retrieval.retrieve(artifact, invalid_query)
    duplicate_offers = [
        {"job_id": "dup", "role_category": "Data Engineer", "skills": []},
        {"job_id": "dup", "role_category": "Data Engineer", "skills": []},
    ]
    with pytest.raises(retrieval.RetrievalError):
        retrieval.retrieve(artifact, query, offers=duplicate_offers)


# --- Ranking ----------------------------------------------------------------
def test_ranking_expected_topk_breakdown_and_order_deterministic(
    artifact, ae_query, rerank_config
):
    retrieved = retrieval.retrieve(artifact, ae_query)
    result = ranking.rerank(artifact, ae_query, retrieved)
    assert result.abstained is False
    assert result.abstention_reason is None
    assert result.top_k == rerank_config["top_k"] == 5
    assert result.rerank_version == "rerank_v2"
    assert result.retrieval_version == "retrieval_v2"
    assert result.salary_version == "salary_v1"
    assert [item["job_id"] for item in result.recommendations] == AE_TOP5
    for index, record in enumerate(result.recommendations, start=1):
        assert set(record) == REQUIRED_RECOMMENDATION_KEYS
        assert record["rank"] == index
        assert schema.validate_recommendation(record) == []
        breakdown = record["score_breakdown"]
        assert breakdown["version"] == "rerank_v2"
        assert set(breakdown) == {"version", "total", *WEIGHT_KEYS}
        assert record["score"] == breakdown["total"]
        accumulated = 0.0
        for key in WEIGHT_KEYS:
            accumulated += breakdown[key]
        assert _round6(accumulated) == breakdown["total"]
        assert breakdown["seniority"] == 0.03
        assert breakdown["location"] == 0.02
        assert breakdown["salary"] == 0.015
        assert schema.validate_salary_range(record["salary_range"]) == []
    again = ranking.rerank(artifact, ae_query, retrieved)
    assert contract.canonical_json_bytes(result.to_dict()) == contract.canonical_json_bytes(
        again.to_dict()
    )
    assert len(result.cv_skill_spans) == 9
    assert all(set(span) == {"skill", "start", "end"} for span in result.cv_skill_spans)
    custom_cfg = copy.deepcopy(rerank_config)
    custom_cfg["top_k"] = 2
    shortened = ranking.rerank(artifact, ae_query, retrieved, config=custom_cfg)
    assert [item["job_id"] for item in shortened.recommendations] == AE_TOP5[:2]
    assert shortened.top_k == 2


def test_ranking_config_weights_change_scores_and_order(
    artifact, ae_query, rerank_config
):
    retrieved = retrieval.retrieve(artifact, ae_query)
    default = ranking.rerank(artifact, ae_query, retrieved)
    cfg = copy.deepcopy(rerank_config)
    cfg["weights"] = {
        "hybrid": 1.0,
        "skills_matched": 0.0,
        "skills_missing": 0.0,
        "role": 0.0,
        "seniority": 0.0,
        "location": 0.0,
        "salary": 0.0,
        "freshness": 0.0,
    }
    hybrid_only = ranking.rerank(artifact, ae_query, retrieved, config=cfg)
    default_ids = [item["job_id"] for item in default.recommendations]
    hybrid_ids = [item["job_id"] for item in hybrid_only.recommendations]
    assert hybrid_ids != default_ids
    assert [item["job_id"] for item in hybrid_only.recommendations] == [
        item["job_id"] for item in retrieved.candidates[:5]
    ]
    assert default.recommendations[0]["score"] != hybrid_only.recommendations[0]["score"]
    for record in hybrid_only.recommendations:
        assert schema.validate_recommendation(record) == []
        assert record["score"] == record["score_breakdown"]["hybrid"]
    matched_cfg = copy.deepcopy(rerank_config)
    matched_cfg["weights"] = {
        "hybrid": 0.0,
        "skills_matched": 1.0,
        "skills_missing": 0.0,
        "role": 0.0,
        "seniority": 0.0,
        "location": 0.0,
        "salary": 0.0,
        "freshness": 0.0,
    }
    matched_only = ranking.rerank(artifact, ae_query, retrieved, config=matched_cfg)
    assert matched_only.to_dict() != hybrid_only.to_dict()
    assert schema.validate_recommendation(matched_only.recommendations[0]) == []


def test_ranking_matched_skills_evidence_spans_and_missing_deterministic(
    artifact, offers
):
    evidence = {
        "Python": {"start": 109, "end": 115, "snippet_redacted": "Built Python pipelines"},
        "SQL": {"start": 40, "end": 43, "snippet_redacted": "Queries with SQL"},
        "Spark": {"start": 75, "end": 80, "snippet_redacted": "Spark jobs"},
    }
    query = _cv_query(["Python", "SQL", "Spark"], evidence=evidence)
    query["skills"].append(
        {
            "skill": "Python",
            "evidence": {
                "start": 200,
                "end": 210,
                "snippet_redacted": "Later Python mention",
            },
        }
    )
    retrieved = retrieval.retrieve(artifact, query, top_n=16)
    result = ranking.rerank(
        artifact, query, retrieved, top_k=16, as_of="2026-12-16"
    )
    assert result.abstained is False
    by_id = {item["job_id"]: item for item in result.recommendations}
    record = by_id["synth-offer-01"]
    assert schema.validate_recommendation(record) == []
    matched = record["matched_skills"]
    assert [item["skill"] for item in matched] == ["Python", "SQL", "Spark"]
    assert all(item["offer_field"] == "skills" for item in matched)
    assert all(set(item) <= {"skill", "offer_field", "cv_evidence_redacted"} for item in matched)
    by_skill = {item["skill"]: item for item in matched}
    assert by_skill["Python"]["cv_evidence_redacted"] == "Python @ cv[109:115]"
    assert by_skill["SQL"]["cv_evidence_redacted"] == "SQL @ cv[40:43]"
    assert by_skill["Spark"]["cv_evidence_redacted"] == "Spark @ cv[75:80]"
    assert all("Built Python pipelines" not in item.get("cv_evidence_redacted", "") for item in matched)
    assert all("Queries with SQL" not in item.get("cv_evidence_redacted", "") for item in matched)
    assert record["missing_skills"] == [
        "Azure",
        "Docker",
        "Databricks",
        "Airflow",
        "ETL",
    ]
    assert result.cv_skill_spans == (
        {"skill": "Python", "start": 109, "end": 115},
        {"skill": "Python", "start": 200, "end": 210},
        {"skill": "SQL", "start": 40, "end": 43},
        {"skill": "Spark", "start": 75, "end": 80},
    )
    again = ranking.rerank(
        artifact, query, retrieved, top_k=16, as_of="2026-12-16"
    )
    assert contract.canonical_json_bytes(result.to_dict()) == contract.canonical_json_bytes(
        again.to_dict()
    )
    assert all(schema.validate_recommendation(item) == [] for item in again.recommendations)
    assert _profile_by_id(offers, "synth-offer-01").skills == (
        "Python",
        "SQL",
        "Azure",
        "Docker",
        "Spark",
        "Databricks",
        "Airflow",
        "ETL",
    )


def test_ranking_role_seniority_location_salary_freshness_components(
    artifact, offers
):
    query = _cv_query(
        ["Python", "SQL", "Spark"],
        preferences={
            "country": "Spain",
            "work_mode": "Hybrid",
            "seniority": "Mid-Senior",
            "min_salary_eur": 50000,
        },
    )
    retrieved = retrieval.retrieve(artifact, query, top_n=16)
    assert [item["job_id"] for item in retrieved.candidates] == ["synth-offer-01"]
    result = ranking.rerank(artifact, query, retrieved, as_of="2026-12-16", top_k=1)
    record = result.recommendations[0]
    assert record["job_id"] == "synth-offer-01"
    assert schema.validate_recommendation(record) == []
    breakdown = record["score_breakdown"]
    profile = _profile_by_id(offers, "synth-offer-01")
    hybrid_component = retrieved.candidates[0]["hybrid_normalized"]
    _names, _skill_index, _skill_vectors, _roles, role_index, role_vectors = _tables(
        artifact
    )
    role_cosine = _cosine(
        _query_vector(artifact, ["Python", "SQL", "Spark"]),
        role_vectors[role_index[profile.role_category]],
    )
    role_component = _round6(max(0.0, role_cosine))
    age_days = (
        datetime.date(2026, 12, 16) - datetime.date(2026, 11, 10)
    ).days
    freshness_component = _round6(math.pow(2.0, -age_days / 180.0))
    expected = {
        "hybrid": _round6(0.55 * hybrid_component),
        "skills_matched": _round6(0.18 * 1.0),
        "skills_missing": _round6(-0.1 * (5.0 / 8.0)),
        "role": _round6(0.10 * role_component),
        "seniority": _round6(0.06 * 1.0),
        "location": _round6(0.04 * 1.0),
        "salary": _round6(0.03 * 1.0),
        "freshness": _round6(0.04 * freshness_component),
    }
    for key, value in expected.items():
        assert breakdown[key] == value, key
    total = 0.0
    for key in WEIGHT_KEYS:
        total += expected[key]
    assert record["score"] == _round6(total)
    assert breakdown["total"] == record["score"]
    assert breakdown["freshness"] == _round6(0.04 * freshness_component)


def test_ranking_seniority_bands_years_and_as_of_freshness_injectable(
    artifact, rerank_config
):
    query = _cv_query(["Python", "SQL"], years_experience=6)
    retrieved = retrieval.retrieve(artifact, query, top_n=16)
    first = ranking.rerank(
        artifact, query, retrieved, top_k=16, as_of="2026-12-16"
    )
    by_id = {item["job_id"]: item for item in first.recommendations}
    assert by_id["synth-offer-02"]["score_breakdown"]["seniority"] == 0.06
    assert by_id["synth-offer-01"]["score_breakdown"]["seniority"] == 0.03
    assert by_id["synth-offer-04"]["score_breakdown"]["seniority"] == 0.0
    assert by_id["synth-offer-14"]["score_breakdown"]["freshness"] == 0.02
    later = ranking.rerank(
        artifact, query, retrieved, top_k=16, as_of="2027-12-16"
    )
    later_by_id = {item["job_id"]: item for item in later.recommendations}
    assert (
        later_by_id["synth-offer-01"]["score_breakdown"]["freshness"]
        < by_id["synth-offer-01"]["score_breakdown"]["freshness"]
    )
    assert later_by_id["synth-offer-01"]["score"] < by_id["synth-offer-01"]["score"]
    assert later_by_id["synth-offer-14"]["score_breakdown"]["freshness"] == 0.02
    assert all(schema.validate_recommendation(item) == [] for item in later.recommendations)
    with pytest.raises(ranking.RankingError):
        ranking.rerank(artifact, query, retrieved, as_of="not-a-date")
    assert rerank_config["freshness_half_life_days"] == 180


def test_ranking_matched_skill_evidence_redacted_and_bounded(artifact):
    evidence = {
        "Python": {
            "start": 0,
            "end": 6,
            "snippet_redacted": "Python contact alex@example.invalid +34 600 000 000",
        }
    }
    query = _cv_query(["Python"], evidence=evidence)
    retrieved = retrieval.retrieve(artifact, query)
    result = ranking.rerank(artifact, query, retrieved, top_k=1)
    record = result.recommendations[0]
    assert schema.validate_recommendation(record) == []
    python_item = next(
        item for item in record["matched_skills"] if item["skill"] == "Python"
    )
    reference = python_item["cv_evidence_redacted"]
    assert reference == "Python @ cv[0:6]"
    assert len(reference) <= 120
    assert "\n" not in reference and "\r" not in reference
    assert "example.invalid" not in reference
    assert "600 000 000" not in reference
    assert "Python contact" not in reference
    assert "[EMAIL]" not in reference and "[PHONE]" not in reference
    invalid = _cv_query(["Python"])
    invalid["skills"][0]["evidence"]["snippet_redacted"] = "x" * 121
    with pytest.raises(ranking.RankingError):
        ranking.rerank(artifact, invalid, retrieved)


def test_ranking_abstain_propagates_reason_and_topk_truncates(artifact, ae_query):
    no_skills = retrieval.retrieve(artifact, _cv_query([]))
    result = ranking.rerank(artifact, _cv_query([]), no_skills)
    assert result.abstained is True
    assert result.abstention_reason == "no_known_skills"
    assert result.recommendations == ()
    assert result.top_k == 5
    no_candidates = retrieval.retrieve(
        artifact, ae_query, filters={"country": "Atlantis"}
    )
    excluded = ranking.rerank(artifact, ae_query, no_candidates)
    assert excluded.abstained is True
    assert excluded.abstention_reason == "no_candidates"
    assert excluded.recommendations == ()
    unused_query = _cv_query(["Java"])
    unused = retrieval.retrieve(artifact, unused_query)
    insufficient = ranking.rerank(artifact, unused_query, unused)
    assert insufficient.abstained is True
    assert insufficient.abstention_reason == "insufficient_signal"
    assert insufficient.recommendations == ()
    retrieved = retrieval.retrieve(artifact, ae_query)
    two = ranking.rerank(artifact, ae_query, retrieved, top_k=2)
    assert [item["job_id"] for item in two.recommendations] == AE_TOP5[:2]
    assert [item["rank"] for item in two.recommendations] == [1, 2]
    with pytest.raises(ranking.RankingError):
        ranking.rerank(artifact, ae_query, retrieved, top_k=0)
    with pytest.raises(ranking.RankingError):
        ranking.rerank(artifact, ae_query, {"not": "a result"})
    assert validated_abstention_ok(result, excluded, insufficient)


def validated_abstention_ok(*results):
    return all(item.abstained and item.recommendations == () for item in results)


def test_ranking_apply_url_never_invented_and_supplied_used(artifact, ae_query):
    retrieved = retrieval.retrieve(artifact, ae_query)
    default = ranking.rerank(artifact, ae_query, retrieved)
    assert all(record["apply_url"] is None for record in default.recommendations)
    supplied = ranking.rerank(
        artifact,
        ae_query,
        retrieved,
        apply_urls={
            "synth-offer-12": "https://example.invalid/apply/12",
            "synth-offer-99": "https://example.invalid/apply/99",
        },
    )
    by_id = {record["job_id"]: record for record in supplied.recommendations}
    assert by_id["synth-offer-12"]["apply_url"] == "https://example.invalid/apply/12"
    assert all(
        record["apply_url"] is None
        for job_id, record in by_id.items()
        if job_id != "synth-offer-12"
    )
    assert all(schema.validate_recommendation(item) == [] for item in supplied.recommendations)
    with pytest.raises(ranking.RankingError):
        ranking.rerank(
            artifact,
            ae_query,
            retrieved,
            apply_urls={"synth-offer-12": "bad\nline"},
        )


def test_ranking_invalid_salary_config_raises_ranking_error(artifact, ae_query):
    retrieved = retrieval.retrieve(artifact, ae_query)
    with pytest.raises(ranking.RankingError):
        ranking.rerank(
            artifact,
            ae_query,
            retrieved,
            salary_config={"salary_version": "bad"},
        )
    bad_config = salary.get_default_salary_config()
    bad_config["min_offers"] = 0
    with pytest.raises(ranking.RankingError):
        ranking.rerank(
            artifact, ae_query, retrieved, salary_config=bad_config
        )
    with pytest.raises(report.ReportError):
        report.build_report(
            artifact, ae_query, salary_config={"salary_version": "bad"}
        )
    with pytest.raises(ranking.RankingError):
        ranking.resolve_rerank_config({"rerank_version": "bad"})


def test_ranking_data_date_and_as_of_precedence_for_freshness(artifact, ae_query):
    retrieved = retrieval.retrieve(artifact, ae_query, top_n=16)
    baseline = ranking.rerank(
        artifact, ae_query, retrieved, top_k=16, as_of="2026-12-16"
    )
    explicit_date = ranking.rerank(
        artifact, ae_query, retrieved, top_k=16, data_date="2027-01-01"
    )
    explicit_as_of = ranking.rerank(
        artifact, ae_query, retrieved, top_k=16, as_of="2027-01-01"
    )
    assert baseline.data_date == "2026-12-16"
    assert explicit_date.data_date == "2027-01-01"
    baseline_by_id = {item["job_id"]: item for item in baseline.recommendations}
    date_by_id = {item["job_id"]: item for item in explicit_date.recommendations}
    as_of_by_id = {item["job_id"]: item for item in explicit_as_of.recommendations}
    assert (
        date_by_id["synth-offer-01"]["score_breakdown"]["freshness"]
        == as_of_by_id["synth-offer-01"]["score_breakdown"]["freshness"]
    )
    assert (
        date_by_id["synth-offer-01"]["score_breakdown"]["freshness"]
        < baseline_by_id["synth-offer-01"]["score_breakdown"]["freshness"]
    )
    assert date_by_id["synth-offer-01"]["score"] == as_of_by_id["synth-offer-01"]["score"]
    assert all(schema.validate_recommendation(item) == [] for item in explicit_date.recommendations)
    override = ranking.rerank(
        artifact,
        ae_query,
        retrieved,
        top_k=16,
        data_date="2027-01-01",
        as_of="2026-12-16",
    )
    assert override.data_date == "2027-01-01"
    override_by_id = {item["job_id"]: item for item in override.recommendations}
    assert (
        override_by_id["synth-offer-01"]["score_breakdown"]["freshness"]
        == baseline_by_id["synth-offer-01"]["score_breakdown"]["freshness"]
    )
    assert all(schema.validate_recommendation(item) == [] for item in override.recommendations)


# --- Salary -----------------------------------------------------------------
def test_salary_ok_n_coverage_median_and_validation(
    artifact, offers, salary_config
):
    seniority_cfg = copy.deepcopy(salary_config)
    seniority_cfg["segment_fields"] = ["seniority"]
    target = _profile_by_id(offers, "synth-offer-01")
    result = salary.estimate_salary_range(target, offers, config=seniority_cfg)
    assert result == {
        "status": "ok",
        "n": 5,
        "coverage": 1.0,
        "min_eur": 32000.0,
        "median_eur": 52500.0,
        "max_eur": 110000.0,
    }
    assert schema.validate_salary_range(result) == []
    assert result["min_eur"] <= result["median_eur"] <= result["max_eur"]
    role_cfg = copy.deepcopy(salary_config)
    role_cfg["segment_fields"] = ["role_category"]
    role_cfg["min_offers"] = 2
    de_result = salary.estimate_salary_range(target, offers, config=role_cfg)
    assert de_result == {
        "status": "ok",
        "n": 2,
        "coverage": 0.666667,
        "min_eur": 45000.0,
        "median_eur": 63750.0,
        "max_eur": 85000.0,
    }
    assert schema.validate_salary_range(de_result) == []
    da_target = _profile_by_id(offers, "synth-offer-04")
    da_result = salary.estimate_salary_range(da_target, offers, config=role_cfg)
    assert da_result == {
        "status": "ok",
        "n": 2,
        "coverage": 0.666667,
        "min_eur": 28000.0,
        "median_eur": 36500.0,
        "max_eur": 48000.0,
    }
    assert schema.validate_salary_range(da_result) == []


def test_salary_abstain_insufficient_and_no_data_without_figures(artifact, offers):
    del artifact
    no_salary = salary.estimate_salary_range(
        _profile_by_id(offers, "synth-offer-03"), offers
    )
    assert no_salary == {
        "status": "abstained",
        "n": 0,
        "coverage": 0.0,
        "reason": "no_salary_data",
    }
    assert schema.validate_salary_range(no_salary) == []
    assert not ({"min_eur", "median_eur", "max_eur"} & set(no_salary))
    insufficient = salary.estimate_salary_range(
        _profile_by_id(offers, "synth-offer-02"), offers
    )
    assert insufficient == {
        "status": "abstained",
        "n": 1,
        "coverage": 1.0,
        "reason": "insufficient_sample",
    }
    assert schema.validate_salary_range(insufficient) == []
    assert not ({"min_eur", "median_eur", "max_eur"} & set(insufficient))
    unspecified = salary.estimate_salary_range(
        _profile_by_id(offers, "synth-offer-06"), offers
    )
    assert unspecified == {
        "status": "abstained",
        "n": 0,
        "coverage": 0.0,
        "reason": "no_salary_data",
    }
    empty = salary.estimate_salary_range(_profile_by_id(offers, "synth-offer-01"), [])
    assert empty == {
        "status": "abstained",
        "n": 0,
        "coverage": 0.0,
        "reason": "no_salary_data",
    }
    assert schema.validate_salary_range(empty) == []


def test_salary_coverage_unspecified_segment_and_single_endpoint(salary_config):
    profiles = [
        schema.OfferProfile(
            job_id="offer-01",
            role_category="Data Engineer",
            skills=("Python",),
            seniority=None,
            country=None,
            salary_min_eur=40000,
        ),
        schema.OfferProfile(
            job_id="offer-02",
            role_category="Data Engineer",
            skills=("Python",),
            seniority=None,
            country=None,
            salary_max_eur=50000,
        ),
        schema.OfferProfile(
            job_id="offer-03",
            role_category="Data Engineer",
            skills=("Python",),
            seniority=None,
            country=None,
            salary_min_eur=30000,
            salary_max_eur=50000,
        ),
        schema.OfferProfile(
            job_id="offer-04",
            role_category="Data Engineer",
            skills=("Python",),
            seniority=None,
            country=None,
            salary_min_eur=0,
            salary_max_eur=0,
        ),
        schema.OfferProfile(
            job_id="offer-05",
            role_category="Data Engineer",
            skills=("Python",),
            seniority=None,
            country="Spain",
            salary_min_eur=100000,
            salary_max_eur=120000,
        ),
    ]
    cfg = copy.deepcopy(salary_config)
    cfg["segment_fields"] = ["seniority", "country"]
    target = profiles[0]
    assert salary.segment_key(target, cfg) == ("unspecified", "unspecified")
    assert salary.segment_key(profiles[4], cfg) == ("unspecified", "Spain")
    result = salary.estimate_salary_range(target, profiles, config=cfg)
    assert result == {
        "status": "ok",
        "n": 3,
        "coverage": 0.75,
        "min_eur": 30000.0,
        "median_eur": 40000.0,
        "max_eur": 50000.0,
    }
    assert schema.validate_salary_range(result) == []
    assert result["min_eur"] <= result["median_eur"] <= result["max_eur"]
    mapping_target = {
        "job_id": "offer-01",
        "role_category": "Data Engineer",
        "skills": ["Python"],
        "seniority": None,
        "country": None,
        "salary_min_eur": 40000,
        "decoy_field": "must not be copied",
    }
    mapping_result = salary.estimate_salary_range(mapping_target, profiles, config=cfg)
    assert mapping_result == result
    with pytest.raises(salary.SalaryError):
        salary.estimate_salary_range(target, "not-a-list")


def test_salary_config_validation_and_load_rejects_invalid(tmp_path):
    cfg = salary.load_salary_config(CONFIG_DIR)
    assert salary.validate_salary_config(cfg) == []
    assert cfg["salary_version"] == "salary_v1"
    assert cfg["min_offers"] == 3
    assert cfg["segment_fields"] == ["role_category", "seniority", "country"]
    copy_cfg = salary.get_default_salary_config()
    copy_cfg["min_offers"] = 99
    assert salary.get_default_salary_config()["min_offers"] == 3
    invalid_variants = [
        {"salary_version": "salary_v2"},
        {"min_offers": 0},
        {"min_offers": True},
        {"segment_fields": []},
        {"segment_fields": ["unknown"]},
        {"segment_fields": ["country", "country"]},
        {"round_digits": -1},
        {"round_digits": 7},
        {"extra": 1},
    ]
    for change in invalid_variants:
        broken = copy.deepcopy(cfg)
        broken.update(change)
        assert salary.validate_salary_config(broken), change
    assert salary.validate_salary_config([])
    missing_dir = tmp_path / "missing"
    missing_dir.mkdir()
    with pytest.raises(salary.SalaryError):
        salary.load_salary_config(missing_dir)
    bad_json_dir = tmp_path / "bad-json"
    bad_json_dir.mkdir()
    (bad_json_dir / "salary_v1.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(salary.SalaryError):
        salary.load_salary_config(bad_json_dir)
    duplicate_dir = tmp_path / "duplicate"
    duplicate_dir.mkdir()
    (duplicate_dir / "salary_v1.json").write_text(
        '{"salary_version":"salary_v1","salary_version":"salary_v1"}',
        encoding="utf-8",
    )
    with pytest.raises(salary.SalaryError):
        salary.load_salary_config(duplicate_dir)


# --- Configs ----------------------------------------------------------------
def test_hybrid_filter_config_validation_rejects_invalid_retrieval_config(
    tmp_path, retrieval_config
):
    cfg = retrieval.load_retrieval_config(CONFIG_DIR)
    assert retrieval.validate_retrieval_config(cfg) == []
    assert cfg["retrieval_version"] == "retrieval_v2"
    assert retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v1")["retrieval_version"] == "retrieval_v1"
    assert cfg["fusion_method"] == "weighted_sum"
    assert cfg["weights"] is None
    assert cfg["rrf_k"] == 60
    assert cfg["min_hybrid_score"] == 0.005
    assert cfg["default_top_n"] == 10
    assert cfg["skill_weighting"] == "uniform"
    copy_cfg = copy.deepcopy(cfg)
    copy_cfg["weights"] = {"bm25": 1.0, "vector": 0.0}
    assert retrieval.validate_retrieval_config(copy_cfg) == []
    assert retrieval_config["weights"] is None
    copied = retrieval.get_default_retrieval_config()
    copied["default_top_n"] = 99
    assert retrieval.get_default_retrieval_config()["default_top_n"] == 10
    invalid_variants = [
        # v2 is a supported version since T-15; v3 is not.
        {"retrieval_version": "retrieval_v3"},
        {"fusion_method": "max"},
        {"weights": {"bm25": 0, "vector": 0}},
        {"weights": {"bm25": -1, "vector": 1}},
        {"weights": {"bm25": 1}},
        {"weights": {"bm25": 1, "vector": 1, "extra": 0}},
        {"rrf_k": 0},
        {"min_hybrid_score": -0.1},
        {"default_top_n": 0},
        {"skill_weighting": "weighted"},
        {"extra": True},
    ]
    for change in invalid_variants:
        broken = copy.deepcopy(cfg)
        broken.update(change)
        assert retrieval.validate_retrieval_config(broken), change
    assert retrieval.validate_retrieval_config([])
    missing_dir = tmp_path / "missing"
    missing_dir.mkdir()
    with pytest.raises(retrieval.RetrievalError):
        retrieval.load_retrieval_config(missing_dir)
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "retrieval_v1.json").write_text("not json", encoding="utf-8")
    with pytest.raises(retrieval.RetrievalError):
        retrieval.load_retrieval_config(bad_dir)


def test_ranking_config_validation_rejects_invalid_rerank_config(
    tmp_path, rerank_config
):
    cfg = ranking.load_rerank_config(CONFIG_DIR)
    assert ranking.validate_rerank_config(cfg) == []
    assert cfg["rerank_version"] == "rerank_v2"
    assert ranking.load_rerank_config(CONFIG_DIR, "rerank_v1")["rerank_version"] == "rerank_v1"
    assert cfg["top_k"] == 5
    assert cfg["weights"]["skills_missing"] == -0.1
    assert cfg["neutral_component"] == 0.5
    assert cfg["freshness_half_life_days"] == 180
    assert [band["label"] for band in cfg["seniority_bands"]] == [
        "Junior",
        "Mid-Senior",
        "Senior",
        "Executive",
    ]
    copied = ranking.get_default_rerank_config()
    copied["top_k"] = 99
    assert ranking.get_default_rerank_config()["top_k"] == 5
    assert rerank_config["top_k"] == 5
    invalid_variants = [
        # v2 is a supported version since T-15; v3 is not.
        {"rerank_version": "rerank_v3"},
        {"top_k": 0},
        {"neutral_component": 1.5},
        {"freshness_half_life_days": 0},
        {"weights": {**cfg["weights"], "skills_missing": 0.1}},
        {"weights": {**cfg["weights"], "role": -0.1}},
        {"weights": {key: 0 for key in WEIGHT_KEYS}},
        {"weights": {"hybrid": 1.0}},
        {"seniority_bands": []},
        {
            "seniority_bands": [
                {"label": "Junior", "min_years": 1, "max_years": None}
            ]
        },
        {
            "seniority_bands": [
                {"label": "Junior", "min_years": 0, "max_years": 2},
                {"label": "Senior", "min_years": 3, "max_years": None},
            ]
        },
        {
            "seniority_bands": [
                {"label": "Junior", "min_years": 0, "max_years": 2},
                {"label": "Senior", "min_years": 2, "max_years": 4},
            ]
        },
        {
            "seniority_bands": [
                {"label": "A", "min_years": 0, "max_years": 2},
                {"label": "A", "min_years": 2, "max_years": None},
            ]
        },
        {"extra": 1},
    ]
    for change in invalid_variants:
        broken = copy.deepcopy(cfg)
        for key, value in change.items():
            broken[key] = value
        assert ranking.validate_rerank_config(broken), change
    assert ranking.validate_rerank_config([])
    missing_dir = tmp_path / "missing"
    missing_dir.mkdir()
    with pytest.raises(ranking.RankingError):
        ranking.load_rerank_config(missing_dir)
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    (bad_dir / "rerank_v1.json").write_text("{broken", encoding="utf-8")
    with pytest.raises(ranking.RankingError):
        ranking.load_rerank_config(bad_dir)


# --- Report -----------------------------------------------------------------
def test_report_ranking_json_versions_validation_and_deterministic_bytes(
    artifact, ae_query
):
    report_payload = report.build_report(artifact, ae_query)
    assert set(report_payload) == {
        "report_version",
        "model_version",
        "data_date",
        "ranking_version",
        "retrieval_version",
        "rerank_version",
        "salary_version",
        "top_k",
        "abstained",
        "reason",
        "recommendations",
        "skill_spans",
    }
    assert report_payload["report_version"] == "report_v1"
    assert report_payload["model_version"] == artifact["model_version"]
    assert report_payload["data_date"] == artifact["data_date"]
    assert report_payload["ranking_version"] == "ranking_v2"
    assert report_payload["retrieval_version"] == "retrieval_v2"
    assert report_payload["rerank_version"] == "rerank_v2"
    assert report_payload["salary_version"] == "salary_v1"
    assert report_payload["top_k"] == 5
    assert report_payload["abstained"] is False
    assert report_payload["reason"] is None
    assert [item["job_id"] for item in report_payload["recommendations"]] == AE_TOP5
    for record in report_payload["recommendations"]:
        assert schema.validate_recommendation(record) == []
        assert schema.validate_salary_range(record["salary_range"]) == []
    assert len(report_payload["skill_spans"]) == 9
    assert all(set(span) == {"skill", "start", "end"} for span in report_payload["skill_spans"])
    first_bytes = report.report_to_bytes(report_payload)
    again = report.build_report(artifact, ae_query)
    assert report.report_to_bytes(again) == first_bytes
    assert report.report_to_json(report_payload).encode("utf-8") == first_bytes
    assert contract.canonical_json_bytes(report_payload) == first_bytes
    assert json.loads(report.report_to_json(report_payload)) == report_payload
    assert "description_clean" not in report.report_to_json(report_payload)
    assert "SYNTHETIC INTERNAL TEXT" not in report.report_to_json(report_payload)
    top_three = report.build_report(artifact, ae_query, top_k=3)
    assert len(top_three["recommendations"]) == 3
    assert top_three["top_k"] == 3
    assert [item["rank"] for item in top_three["recommendations"]] == [1, 2, 3]
    assert top_three["recommendations"] == report_payload["recommendations"][:3]


def test_report_ranking_no_pii_or_offer_text_from_cv_and_raw_offers(
    artifact, tax
):
    cv_text = (
        "SYNTHETIC CV\n"
        "Nombre: Alex Sample\n"
        "Contacto: alex.sample@example.invalid\n"
        "Telefono: +34 600 000 000\n"
        "Perfil: https://example.invalid/profile\n"
        "Experience with SQL, Python and Spark pipelines.\n"
        "Built dashboards with Tableau and Python for data teams.\n"
    )
    extraction = extract.extract_cv(cv_text, tax)
    query = extraction.to_cv_query()
    report_payload = report.build_report(artifact, query)
    blob = report.report_to_json(report_payload)
    assert "Alex Sample" not in blob
    assert "alex.sample@example.invalid" not in blob
    assert "example.invalid" not in blob
    assert "600 000 000" not in blob
    assert not re.search(
        r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", blob
    )
    assert not re.search(r"(?<![\d.])\d{9}(?!\d)", blob)
    assert "https://" not in blob and "http://" not in blob
    assert "description_clean" not in blob
    assert "SYNTHETIC INTERNAL TEXT" not in blob
    assert "SYNTHETIC TITLE" not in blob
    assert "company_name" not in blob
    assert "source_scraper" not in blob
    manual_query = _cv_query(
        ["Python"],
        evidence={
            "Python": {
                "start": 0,
                "end": 6,
                "snippet_redacted": "Python alex@example.invalid +34 600 000 000 https://example.invalid/x",
            }
        },
    )
    manual_report = report.build_report(artifact, manual_query, top_k=1)
    manual_blob = report.report_to_json(manual_report)
    assert "alex@example.invalid" not in manual_blob
    assert "example.invalid" not in manual_blob
    assert "600 000 000" not in manual_blob
    assert "Python @ cv[0:6]" in manual_blob
    assert "[EMAIL]" not in manual_blob and "[PHONE]" not in manual_blob
    assert schema.validate_recommendation(manual_report["recommendations"][0]) == []
    raw_offers = json.loads(OFFERS_RAW_PATH.read_text(encoding="utf-8"))
    raw_report = report.build_report(artifact, query, offers=raw_offers)
    raw_blob = report.report_to_json(raw_report)
    assert "SYNTHETIC INTERNAL TEXT" not in raw_blob
    assert "SYNTHETIC TITLE" not in raw_blob
    assert "description_clean" not in raw_blob
    assert "job_url" not in raw_blob
    assert all(
        schema.validate_recommendation(item) == []
        for item in raw_report["recommendations"]
    )


def test_report_abstain_and_salary_ok_or_abstained_end_to_end(
    artifact, ae_query, salary_config
):
    no_skills = report.build_report(artifact, _cv_query([]))
    assert no_skills["abstained"] is True
    assert no_skills["reason"] == "no_known_skills"
    assert no_skills["recommendations"] == []
    unknown_only = report.build_report(artifact, _cv_query(["COBOL"]))
    assert unknown_only["abstained"] is True
    assert unknown_only["reason"] == "no_known_skills"
    excluded = report.build_report(
        artifact, ae_query, filters={"country": "Atlantis"}
    )
    assert excluded["abstained"] is True
    assert excluded["reason"] == "no_candidates"
    assert excluded["recommendations"] == []
    unused = report.build_report(artifact, _cv_query(["Java"]))
    assert unused["abstained"] is True
    assert unused["reason"] == "insufficient_signal"
    assert unused["recommendations"] == []
    custom_cfg = copy.deepcopy(salary_config)
    custom_cfg["segment_fields"] = ["seniority"]
    with_salary = report.build_report(
        artifact, ae_query, salary_config=custom_cfg
    )
    statuses = [item["salary_range"]["status"] for item in with_salary["recommendations"]]
    assert "ok" in statuses
    assert "abstained" in statuses
    for record in with_salary["recommendations"]:
        assert schema.validate_recommendation(record) == []
        salary_range = record["salary_range"]
        assert schema.validate_salary_range(salary_range) == []
        if salary_range["status"] == "abstained":
            assert not ({"min_eur", "median_eur", "max_eur"} & set(salary_range))
            assert salary_range["reason"]
        else:
            assert salary_range["min_eur"] <= salary_range["median_eur"] <= salary_range["max_eur"]
            assert salary_range["n"] >= 3
            assert 0.0 <= salary_range["coverage"] <= 1.0
    assert report.build_report(artifact, ae_query)["abstained"] is False


def test_report_ranking_determinism_across_hashseeds_and_offer_order(
    artifact, ae_query, offers
):
    baseline = report.report_to_json(report.build_report(artifact, ae_query))
    reversed_report = report.build_report(
        artifact, ae_query, offers=list(reversed(offers))
    )
    assert report.report_to_json(reversed_report) == baseline
    script = (
        "import sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from cv_recommender import contract, extract, report, taxonomy\n"
        "artifact = contract.loads_strict(Path(sys.argv[2]).read_text(encoding='utf-8'))\n"
        "text = Path(sys.argv[3]).read_text(encoding='utf-8')\n"
        "query = extract.extract_cv(text, taxonomy.load_taxonomy()).to_cv_query()\n"
        "print(report.report_to_json(report.build_report(artifact, query)))\n"
    )
    outputs = []
    for seed in ("1", "987654321"):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = seed
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        completed = subprocess.run(
            [
                sys.executable,
                "-c",
                script,
                str(NOTEBOOKS_DIR),
                str(ARTIFACT_PATH),
                str(CV_AE_PATH),
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        assert completed.returncode == 0, completed.stderr
        outputs.append(completed.stdout.strip())
    assert outputs[0] == outputs[1] == baseline


def test_report_ranking_pii_inside_skill_snippet_never_leaks(artifact, tax):
    cv_text = (
        "Nombre: Alex Sample Python and SQL contact alex.sample@example.invalid "
        "+34 600 000 000\n"
        "Built Python and SQL pipelines with Spark.\n"
    )
    extraction = extract.extract_cv(cv_text, tax)
    query = extraction.to_cv_query()
    assert {"Python", "SQL"} <= set(extraction.skill_names)
    report_payload = report.build_report(artifact, query, top_k=5)
    blob = report.report_to_json(report_payload)
    for forbidden in (
        "Alex Sample",
        "alex.sample@example.invalid",
        "example.invalid",
        "600 000 000",
    ):
        assert forbidden not in blob
    references = [
        item["cv_evidence_redacted"]
        for record in report_payload["recommendations"]
        for item in record["matched_skills"]
        if "cv_evidence_redacted" in item
    ]
    assert references
    assert all(re.match(r"^.+ @ cv\[\d+:\d+\]$", ref) for ref in references)
    assert all("Alex" not in ref and "example.invalid" not in ref for ref in references)
    assert any(ref.startswith("Python @ cv[") for ref in references)
    assert all(
        schema.validate_recommendation(record) == []
        for record in report_payload["recommendations"]
    )
    manual_query = _cv_query(
        ["Python"],
        evidence={
            "Python": {
                "start": 12,
                "end": 18,
                "snippet_redacted": "Alex Sample Python alex@example.invalid +34 600 000 000",
            }
        },
    )
    manual_report = report.build_report(artifact, manual_query, top_k=1)
    manual_blob = report.report_to_json(manual_report)
    assert "Alex Sample" not in manual_blob
    assert "alex@example.invalid" not in manual_blob
    assert "600 000 000" not in manual_blob
    assert "Python @ cv[12:18]" in manual_blob
    assert schema.validate_recommendation(manual_report["recommendations"][0]) == []


def test_report_ranking_top_k_honours_and_validates_retrieval_top_n(
    artifact, ae_query
):
    default_report = report.build_report(artifact, ae_query)
    assert default_report["top_k"] == 5
    assert len(default_report["recommendations"]) == 5
    assert len(default_report["recommendations"]) <= default_report["top_k"]
    sixteen = report.build_report(artifact, ae_query, top_k=16)
    assert sixteen["top_k"] == 16
    assert len(sixteen["recommendations"]) == 16
    assert [item["rank"] for item in sixteen["recommendations"]] == list(range(1, 17))
    assert sixteen["recommendations"][:5] == default_report["recommendations"]
    filtered = report.build_report(
        artifact, ae_query, top_k=16, filters={"country": "Spain"}
    )
    assert filtered["top_k"] == 16
    assert len(filtered["recommendations"]) == 5
    assert len(filtered["recommendations"]) <= filtered["top_k"]
    assert all(
        schema.validate_recommendation(item) == []
        for item in sixteen["recommendations"] + filtered["recommendations"]
    )
    with pytest.raises(report.ReportError):
        report.build_report(artifact, ae_query, top_k=16, retrieval_top_n=10)
    with pytest.raises(report.ReportError):
        report.build_report(artifact, ae_query, top_k=0)
    with pytest.raises(report.ReportError):
        report.build_report(artifact, ae_query, retrieval_top_n=0)


# --- Backends, offline checks and compatibility -----------------------------
def test_hybrid_numpy_backend_matches_pure(artifact, ae_query):
    pytest.importorskip("numpy")
    pure_retrieval = retrieval.retrieve(artifact, ae_query, backend="pure")
    numpy_retrieval = retrieval.retrieve(artifact, ae_query, backend="numpy")
    auto_retrieval = retrieval.retrieve(artifact, ae_query, backend="auto")
    pure_bytes = contract.canonical_json_bytes(pure_retrieval.to_dict())
    assert contract.canonical_json_bytes(numpy_retrieval.to_dict()) == pure_bytes
    assert contract.canonical_json_bytes(auto_retrieval.to_dict()) == pure_bytes
    pure_ranking = ranking.rerank(
        artifact, ae_query, pure_retrieval, backend="pure"
    )
    numpy_ranking = ranking.rerank(
        artifact, ae_query, numpy_retrieval, backend="numpy"
    )
    auto_ranking = ranking.rerank(
        artifact, ae_query, auto_retrieval, backend="auto"
    )
    pure_ranking_bytes = contract.canonical_json_bytes(pure_ranking.to_dict())
    assert contract.canonical_json_bytes(numpy_ranking.to_dict()) == pure_ranking_bytes
    assert contract.canonical_json_bytes(auto_ranking.to_dict()) == pure_ranking_bytes
    pure_report = report.build_report(artifact, ae_query, backend="pure")
    numpy_report = report.build_report(artifact, ae_query, backend="numpy")
    auto_report = report.build_report(artifact, ae_query, backend="auto")
    assert report.report_to_bytes(numpy_report) == report.report_to_bytes(pure_report)
    assert report.report_to_bytes(auto_report) == report.report_to_bytes(pure_report)


def test_hybrid_pure_backend_fallback_when_numpy_import_blocked(
    artifact, ae_query, monkeypatch
):
    expected_retrieval = retrieval.retrieve(artifact, ae_query, backend="pure")
    expected_ranking = ranking.rerank(
        artifact, ae_query, expected_retrieval, backend="pure"
    )
    expected_report = report.report_to_bytes(
        report.build_report(artifact, ae_query, backend="pure")
    )
    real_import = builtins.__import__

    def blocked_import(name, *args, **kwargs):
        if name == "numpy" or name.startswith("numpy."):
            raise ImportError("numpy blocked for the pure backend test")
        return real_import(name, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "__import__", blocked_import)
        auto_retrieval = retrieval.retrieve(artifact, ae_query, backend="auto")
        assert contract.canonical_json_bytes(
            auto_retrieval.to_dict()
        ) == contract.canonical_json_bytes(expected_retrieval.to_dict())
        auto_ranking = ranking.rerank(
            artifact, ae_query, auto_retrieval, backend="auto"
        )
        assert contract.canonical_json_bytes(
            auto_ranking.to_dict()
        ) == contract.canonical_json_bytes(expected_ranking.to_dict())
        auto_report = report.report_to_bytes(
            report.build_report(artifact, ae_query, backend="auto")
        )
        assert auto_report == expected_report
        with pytest.raises(retrieval.RetrievalError):
            retrieval.retrieve(artifact, ae_query, backend="numpy")
        with pytest.raises(ranking.RankingError):
            ranking.rerank(artifact, ae_query, auto_retrieval, backend="numpy")


def test_hybrid_ranking_core_modules_offline_ast_no_network_spark_sql():
    forbidden = {
        "requests",
        "urllib",
        "http",
        "socket",
        "pyspark",
        "spark",
        "databricks",
        "sqlalchemy",
        "pyodbc",
        "mlflow",
        "subprocess",
        "azure",
        "boto3",
        "Prepare_Gold",
        "ai_extraction",
    }
    for filename in CORE_MODULES:
        source = (PACKAGE_DIR / filename).read_text(encoding="utf-8")
        imported, tree = _ast_imports(source)
        for module, depth in imported:
            root = module.split(".")[0]
            if root == "numpy":
                assert depth > 0, f"{filename}: numpy must be imported inside functions"
                continue
            assert root not in forbidden, (filename, module)
        assert _ast_clock_calls(tree) == [], filename
        assert "datetime.now" not in source
        assert "utcnow" not in source
    retrieval_imports, _tree = _ast_imports(
        (PACKAGE_DIR / "retrieval.py").read_text(encoding="utf-8")
    )
    assert any(
        module.split(".")[0] == "numpy" and depth > 0
        for module, depth in retrieval_imports
    )
    ranking_imports, _tree = _ast_imports(
        (PACKAGE_DIR / "ranking.py").read_text(encoding="utf-8")
    )
    assert not any(module.split(".")[0] == "numpy" for module, _ in ranking_imports)
    salary_imports, _tree = _ast_imports(
        (PACKAGE_DIR / "salary.py").read_text(encoding="utf-8")
    )
    report_imports, _tree = _ast_imports(
        (PACKAGE_DIR / "report.py").read_text(encoding="utf-8")
    )
    assert not any(module.split(".")[0] == "numpy" for module, _ in salary_imports)
    assert not any(module.split(".")[0] == "numpy" for module, _ in report_imports)


def test_ranking_artifact_fixture_and_bare_model_are_compatible(
    artifact, ae_query
):
    full_retrieval = retrieval.retrieve(artifact, ae_query)
    bare_retrieval = retrieval.retrieve(artifact["model"], ae_query)
    assert contract.canonical_json_bytes(
        full_retrieval.to_dict()
    ) == contract.canonical_json_bytes(bare_retrieval.to_dict())
    full_ranking = ranking.rerank(artifact, ae_query, full_retrieval, top_k=3)
    bare_ranking = ranking.rerank(
        artifact["model"],
        ae_query,
        bare_retrieval,
        top_k=3,
        model_version=artifact["model_version"],
        data_date=artifact["data_date"],
    )
    assert bare_ranking.ranking_version is None
    assert full_ranking.ranking_version == "ranking_v2"
    assert bare_ranking.recommendations == full_ranking.recommendations
    assert bare_ranking.cv_skill_spans == full_ranking.cv_skill_spans
    assert all(
        schema.validate_recommendation(item) == []
        for item in bare_ranking.recommendations
    )
    bare_report = report.build_report(
        artifact["model"],
        ae_query,
        top_k=2,
        model_version=artifact["model_version"],
        data_date=artifact["data_date"],
    )
    assert bare_report["model_version"] == artifact["model_version"]
    assert bare_report["data_date"] == artifact["data_date"]
    assert bare_report["ranking_version"] is None
    assert len(bare_report["recommendations"]) == 2
    assert all(
        schema.validate_recommendation(item) == []
        for item in bare_report["recommendations"]
    )


# --- Versioned v2 retrieval/rerank and IDF skill weighting (T-15) ----------
def test_hybrid_ranking_idf_skill_weighting_formula_and_parity(
    artifact, ae_query, retrieval_config
):
    cfg = copy.deepcopy(retrieval_config)
    cfg["skill_weighting"] = "idf"
    assert retrieval.validate_retrieval_config(cfg) == []
    assert retrieval.validate_retrieval_config(
        {**retrieval_config, "retrieval_version": "retrieval_v2", "skill_weighting": "idf"}
    ) == []
    tables = retrieval.model_tables(artifact)
    known = sorted(
        {
            item["skill"]
            for item in ae_query["skills"]
            if item["skill"] in tables["skill_index"]
        },
        key=lambda name: tables["skill_index"][name],
    )
    assert known
    weights = retrieval.idf_skill_weights(tables, known)
    assert set(weights) == set(known)
    for skill in known:
        assert weights[skill] == tables["bm25"]["idf"].get(skill, 1.0)
    trimmed = {
        "skill_index": {"Python": 0, "SQL": 1},
        "bm25": {"idf": {"Python": 2.5}},
        "skill_vectors": [(1.0, 0.0), (0.0, 1.0)],
    }
    assert retrieval.idf_skill_weights(trimmed, ["SQL", "Python", "Unknown"]) == {
        "Python": 2.5,
        "SQL": 1.0,
    }
    assert retrieval.build_query_vector(tables, known, weights) != retrieval.build_query_vector(
        tables, known
    )
    weighted = retrieval.retrieve(artifact, ae_query, config=cfg, top_n=16, backend="pure")
    uniform = retrieval.retrieve(artifact, ae_query, top_n=16, backend="pure")
    assert weighted.retrieval_version == "retrieval_v2"
    assert weighted.fusion_method == "weighted_sum"
    assert weighted.abstained is False
    w_bm25 = tables["ranking_weights"]["bm25"]
    w_vector = tables["ranking_weights"]["vector"]
    query_vector = retrieval.build_query_vector(tables, known, weights)
    profiles = {profile.job_id: profile for profile in retrieval.offers_from_artifact(artifact)}
    for candidate in weighted.candidates[:5]:
        profile = profiles[candidate["job_id"]]
        raw_bm25 = features.bm25_score(
            known,
            features.offer_tokens(profile),
            tables["bm25"],
            query_weights=weights,
        )
        bm25_component = raw_bm25 / (1.0 + raw_bm25) if raw_bm25 > 0.0 else 0.0
        cosine = retrieval.cosine_similarity(
            query_vector, retrieval._offer_vector(tables, profile)
        )
        vector_component = max(0.0, cosine)
        hybrid = w_bm25 * bm25_component + w_vector * vector_component
        assert candidate["bm25_raw"] == _round6(raw_bm25)
        assert candidate["bm25_component"] == _round6(bm25_component)
        assert candidate["vector_similarity"] == _round6(cosine)
        assert candidate["hybrid_score"] == _round6(hybrid)
    scores = [item["hybrid_score"] for item in weighted.candidates]
    assert scores == sorted(scores, reverse=True)
    assert contract.canonical_json_bytes(weighted.to_dict()) != contract.canonical_json_bytes(
        uniform.to_dict()
    )
    repeat = retrieval.retrieve(artifact, ae_query, config=cfg, top_n=16, backend="pure")
    assert contract.canonical_json_bytes(repeat.to_dict()) == contract.canonical_json_bytes(
        weighted.to_dict()
    )
    pytest.importorskip("numpy")
    numpy_result = retrieval.retrieve(
        artifact, ae_query, config=cfg, top_n=16, backend="numpy"
    )
    assert contract.canonical_json_bytes(
        numpy_result.to_dict()
    ) == contract.canonical_json_bytes(weighted.to_dict())
    assert retrieval.get_default_retrieval_config()["skill_weighting"] == "uniform"
    with pytest.raises(retrieval.RetrievalError):
        retrieval.build_query_vector(tables, known, {"Python": -1.0})


def test_ranking_v2_configs_validate_and_rerank_deterministically(
    artifact, ae_query, retrieval_config, rerank_config
):
    retrieval_v1 = retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v1")
    rerank_v1 = ranking.load_rerank_config(CONFIG_DIR, "rerank_v1")
    retrieval_v2 = retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v2")
    rerank_v2 = ranking.load_rerank_config(CONFIG_DIR, "rerank_v2")
    assert retrieval.validate_retrieval_config(retrieval_v2) == []
    assert ranking.validate_rerank_config(rerank_v2) == []
    assert retrieval_v2["retrieval_version"] == "retrieval_v2"
    assert rerank_v2["rerank_version"] == "rerank_v2"
    # T-17 activates v2 as the default; v1 stays selectable for rollback.
    assert retrieval.get_default_retrieval_config() == retrieval_v2 == retrieval_config
    assert ranking.get_default_rerank_config() == rerank_v2 == rerank_config
    assert retrieval.get_retrieval_config("retrieval_v1") == retrieval_v1
    assert ranking.get_rerank_config("rerank_v1") == rerank_v1
    assert retrieval.get_retrieval_config("retrieval_v2") == retrieval_v2
    assert ranking.get_rerank_config("rerank_v2") == rerank_v2
    # The v2 bundle keeps the v1 retrieval baseline and selects calibrated
    # rerank weights; the rest of the rerank parameters stay untouched.
    for key in retrieval_v1:
        if key != "retrieval_version":
            assert retrieval_v2[key] == retrieval_v1[key]
    assert rerank_v2["weights"] != rerank_v1["weights"]
    for key in ("top_k", "neutral_component", "freshness_half_life_days", "seniority_bands"):
        assert rerank_v2[key] == rerank_v1[key]
    positive_total = sum(
        value for key, value in rerank_v2["weights"].items() if key != "skills_missing"
    )
    assert positive_total == pytest.approx(1.0, abs=1e-9)
    assert rerank_v2["weights"]["skills_missing"] <= 0
    result = retrieval.retrieve(artifact, ae_query, config=retrieval_v2, top_n=16, backend="pure")
    ranked = ranking.rerank(artifact, ae_query, result, config=rerank_v2, backend="pure")
    assert ranked.abstained is False
    assert ranked.rerank_version == "rerank_v2"
    assert ranked.retrieval_version == "retrieval_v2"
    assert ranked.top_k == rerank_v2["top_k"]
    assert ranked.recommendations
    for record in ranked.recommendations:
        assert schema.validate_recommendation(record) == []
        assert record["score_breakdown"]["version"] == "rerank_v2"
    repeat_retrieval = retrieval.retrieve(
        artifact, ae_query, config=retrieval_v2, top_n=16, backend="pure"
    )
    repeat_ranked = ranking.rerank(
        artifact, ae_query, repeat_retrieval, config=rerank_v2, backend="pure"
    )
    assert contract.canonical_json_bytes(ranked.to_dict()) == contract.canonical_json_bytes(
        repeat_ranked.to_dict()
    )
    pytest.importorskip("numpy")
    numpy_retrieval = retrieval.retrieve(
        artifact, ae_query, config=retrieval_v2, top_n=16, backend="numpy"
    )
    numpy_ranked = ranking.rerank(
        artifact, ae_query, numpy_retrieval, config=rerank_v2, backend="numpy"
    )
    assert contract.canonical_json_bytes(
        numpy_retrieval.to_dict()
    ) == contract.canonical_json_bytes(result.to_dict())
    assert contract.canonical_json_bytes(numpy_ranked.to_dict()) == contract.canonical_json_bytes(
        ranked.to_dict()
    )


def test_hybrid_filter_versioned_config_loader_rejects_mismatches(
    tmp_path, retrieval_config, rerank_config
):
    with pytest.raises(retrieval.RetrievalError):
        retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v3")
    with pytest.raises(retrieval.RetrievalError):
        retrieval.get_retrieval_config("retrieval_v3")
    with pytest.raises(ranking.RankingError):
        ranking.load_rerank_config(CONFIG_DIR, "rerank_v3")
    with pytest.raises(ranking.RankingError):
        ranking.get_rerank_config("rerank_v3")
    v2_retrieval = copy.deepcopy(retrieval_config)
    v2_retrieval["retrieval_version"] = "retrieval_v2"
    mismatch = tmp_path / "retrieval"
    mismatch.mkdir()
    (mismatch / "retrieval_v1.json").write_text(
        json.dumps(v2_retrieval, ensure_ascii=False), encoding="utf-8"
    )
    with pytest.raises(retrieval.RetrievalError):
        retrieval.load_retrieval_config(mismatch)
    with pytest.raises(retrieval.RetrievalError):
        retrieval.load_retrieval_config(mismatch, "retrieval_v2")
    v2_rerank = copy.deepcopy(rerank_config)
    v2_rerank["rerank_version"] = "rerank_v2"
    mismatch_rerank = tmp_path / "rerank"
    mismatch_rerank.mkdir()
    (mismatch_rerank / "rerank_v1.json").write_text(
        json.dumps(v2_rerank, ensure_ascii=False), encoding="utf-8"
    )
    with pytest.raises(ranking.RankingError):
        ranking.load_rerank_config(mismatch_rerank)
    with pytest.raises(ranking.RankingError):
        ranking.load_rerank_config(mismatch_rerank, "rerank_v2")
