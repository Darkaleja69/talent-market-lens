"""Offline tests for offer profiles, BM25/IDF features and deterministic embeddings (spec 017, T-04).

Standard library + pytest only; optional numpy is imported inside one test
with ``pytest.importorskip``. No Spark, no network. Fixtures are synthetic and
contain no real data or PII. Every test name includes one of the official
``-k`` keywords: profile, bm25, embedding or reproducible.
"""
import ast
import builtins
import copy
import datetime
import json
import math
import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import contract, embedding, features, schema  # noqa: E402
from cv_recommender import taxonomy as taxonomy_module  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
OFFERS_FIXTURE = PACKAGE_DIR / "fixtures" / "offers" / "synthetic_offers.json"
VALID_ARTIFACT = PACKAGE_DIR / "fixtures" / "valid" / "recommender.json"
TODAY = datetime.date(2026, 12, 26)
DECOY_KEYS = ("description_clean", "title", "company_name", "job_url")
DECOY_TEXT = "SYNTHETIC INTERNAL TEXT - MUST NOT BE INDEXED"
EXPECTED_ROLES = (
    "Analytics Engineer",
    "Data (Other)",
    "Data Analyst & BI",
    "Data Engineer",
    "Data Scientist",
    "Machine Learning & AI",
    "Other",
)


@pytest.fixture(scope="module")
def tax():
    return taxonomy_module.load_taxonomy()


@pytest.fixture(scope="module")
def features_config():
    return features.load_features_config(CONFIG_DIR)


@pytest.fixture(scope="module")
def contract_config():
    return contract.load_config(PACKAGE_DIR)


@pytest.fixture(scope="module")
def offers():
    return json.loads(OFFERS_FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def profiles(offers, tax):
    return features.build_offer_profiles(offers, tax)


def _canonical_json(payload):
    return json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _collect_keys(node, keys=None):
    if keys is None:
        keys = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(key, str):
                keys.add(key)
            _collect_keys(value, keys)
    elif isinstance(node, (list, tuple)):
        for item in node:
            _collect_keys(item, keys)
    return keys


def _write_features_config(directory, text):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "features_v1.json").write_text(text, encoding="utf-8")
    return directory


def _build_artifact(template, sections):
    artifact = copy.deepcopy(template)
    artifact["taxonomy_version"] = sections["taxonomy_version"]
    artifact["embedding_dim"] = sections["embedding_dim"]
    artifact["seed"] = sections["seed"]
    artifact["model"] = copy.deepcopy(sections["model"])
    artifact["model_version"] = "v20261216-1a2b3c4d"
    artifact["data_date"] = "2026-12-16"
    artifact["trained_at"] = "2026-12-16T02:30:00Z"
    artifact["git_commit"] = "1a2b3c4"
    artifact["ranking_version"] = sections["model"]["ranking_weights"]["version"]
    artifact["thresholds_version"] = "thresholds_v1"
    artifact["gate_status"] = "challenger"
    artifact["gate_metrics"] = {
        "ndcg_at_10": 0.72,
        "precision_at_5": 0.6,
        "recall_at_10": 0.75,
    }
    artifact["content_sha256"] = contract.content_hash(artifact)
    return artifact


# --- Features config -------------------------------------------------------
def test_embedding_config_loads_versions_and_matches_taxonomy(tax):
    raw = (CONFIG_DIR / "features_v1.json").read_text(encoding="utf-8")
    assert "\r" not in raw
    assert "/Users/" not in raw
    config = features.load_features_config(CONFIG_DIR)
    assert config == features.get_default_features_config()
    assert set(config) == {"features_version", "taxonomy_version", "bm25", "embedding"}
    assert features.FEATURES_VERSION == "v2"
    assert config["features_version"] == "v2"
    assert config["taxonomy_version"] == taxonomy_module.TAXONOMY_VERSION == "v2"
    assert tax.taxonomy_version == config["taxonomy_version"]
    # v1 stays loadable explicitly for rollback and legacy fixtures.
    v1 = features.load_features_config(CONFIG_DIR, "v1")
    assert v1["features_version"] == "v1"
    assert v1["taxonomy_version"] == "v1"
    assert config["bm25"] == {"k1": 1.5, "b": 0.75}
    embedding_config = config["embedding"]
    assert set(embedding_config) == {"dim", "seed", "scale", "max_iters", "tolerance"}
    assert embedding_config == {
        "dim": 4,
        "seed": 42,
        "scale": 1000,
        "max_iters": 100,
        "tolerance": 1e-10,
    }
    assert features.validate_features_config(config) == []
    config["bm25"]["k1"] = 99.0
    assert features.load_features_config(CONFIG_DIR)["bm25"]["k1"] == 1.5


def test_embedding_config_rejects_unknown_keys_and_invalid_types(tmp_path):
    valid = features.load_features_config(CONFIG_DIR)
    cases = []

    def mutate(mutator):
        payload = copy.deepcopy(valid)
        mutator(payload)
        return payload

    cases.append(mutate(lambda c: c.update({"extra": 1})))
    cases.append(mutate(lambda c: c.pop("bm25")))
    cases.append(mutate(lambda c: c.update({"features_version": "v3"})))
    # features_version v2 is bound to taxonomy_version v2 (v1 is incoherent).
    cases.append(mutate(lambda c: c.update({"taxonomy_version": "v1"})))
    cases.append(mutate(lambda c: c.update({"taxonomy_version": "v3"})))
    cases.append(mutate(lambda c: c.update({"taxonomy_version": "taxonomy_v1"})))
    cases.append(mutate(lambda c: c["bm25"].update({"extra": 1})))
    cases.append(mutate(lambda c: c["bm25"].pop("b")))
    cases.append(mutate(lambda c: c["bm25"].update({"k1": 0})))
    cases.append(mutate(lambda c: c["bm25"].update({"k1": True})))
    cases.append(mutate(lambda c: c["bm25"].update({"b": -0.1})))
    cases.append(mutate(lambda c: c["bm25"].update({"b": 1.1})))
    cases.append(mutate(lambda c: c["bm25"].update({"b": "0.75"})))
    cases.append(mutate(lambda c: c["embedding"].update({"extra": 1})))
    cases.append(mutate(lambda c: c["embedding"].pop("seed")))
    cases.append(mutate(lambda c: c["embedding"].update({"dim": 0})))
    cases.append(mutate(lambda c: c["embedding"].update({"dim": True})))
    cases.append(mutate(lambda c: c["embedding"].update({"dim": 4.0})))
    cases.append(mutate(lambda c: c["embedding"].update({"seed": True})))
    cases.append(mutate(lambda c: c["embedding"].update({"seed": 1.5})))
    cases.append(mutate(lambda c: c["embedding"].update({"scale": 0})))
    cases.append(mutate(lambda c: c["embedding"].update({"scale": -1})))
    cases.append(mutate(lambda c: c["embedding"].update({"max_iters": 0})))
    cases.append(mutate(lambda c: c["embedding"].update({"tolerance": 0})))
    cases.append(mutate(lambda c: c["embedding"].update({"tolerance": -0.1})))
    cases.append(mutate(lambda c: c["embedding"].update({"tolerance": "1e-10"})))
    for index, payload in enumerate(cases):
        directory = _write_features_config(
            tmp_path / f"case_{index}",
            json.dumps(payload, ensure_ascii=False),
        )
        with pytest.raises(ValueError):
            features.load_features_config(directory)
    invalid_texts = [
        "{",
        '{"features_version": "v1", "features_version": "v1"}',
        '{"features_version": "v1", "taxonomy_version": "v1", "bm25": {"k1": 1.5, "b": 0.75}, "embedding": {"dim": 4, "seed": 42, "scale": 1000, "max_iters": 100, "tolerance": NaN}}',
    ]
    for index, text in enumerate(invalid_texts):
        directory = _write_features_config(tmp_path / f"text_{index}", text)
        with pytest.raises(ValueError):
            features.load_features_config(directory)
    with pytest.raises(ValueError):
        features.load_features_config(tmp_path / "missing")
    assert features.validate_features_config(["not", "an", "object"])


# --- Offer profiles --------------------------------------------------------
def test_offer_profile_fixture_builds_valid_schema_profiles(offers, profiles, tax):
    assert len(offers) == 16 == len(profiles)
    assert {p.job_id for p in profiles} == {raw["job_id"] for raw in offers}
    canonical = set(tax.skill_names)
    role_values = set()
    for raw, profile in zip(offers, profiles):
        record = profile.to_dict()
        assert schema.validate_offer_profile(record) == []
        assert set(record) == set(schema.OFFER_PROFILE_REQUIRED) | set(
            schema.OFFER_PROFILE_OPTIONAL
        )
        assert "source_scraper" not in record
        assert profile.job_id == raw["job_id"]
        assert profile.skills == tuple(record["skills"])
        assert len(set(profile.skills)) == len(profile.skills)
        assert all(skill in canonical for skill in profile.skills)
        order = [tax.skill_names.index(skill) for skill in profile.skills]
        assert order == sorted(order)
        role_values.add(profile.role_category)
        if profile.posted_date is not None:
            assert datetime.date.fromisoformat(profile.posted_date) <= TODAY
        if profile.salary_min_eur is not None and profile.salary_max_eur is not None:
            assert 0 <= profile.salary_min_eur <= profile.salary_max_eur <= schema.MAX_SALARY_EUR
    assert role_values == set(EXPECTED_ROLES)
    all_skills = {skill for profile in profiles for skill in profile.skills}
    assert {"Go", "R", "Power BI", "Python", "SQL"} <= all_skills
    assert any(profile.skills == () for profile in profiles)
    assert any(p.seniority is None for p in profiles)
    assert any(p.seniority is not None for p in profiles)
    assert any(p.country is None for p in profiles)
    assert any(p.country is not None for p in profiles)
    assert any(p.work_mode is None for p in profiles)
    assert any(p.work_mode is not None for p in profiles)
    assert any(p.salary_min_eur is None for p in profiles)
    assert any(p.salary_min_eur is not None for p in profiles)
    assert any(p.posted_date is None for p in profiles)
    assert any(p.posted_date is not None for p in profiles)
    by_id = {profile.job_id: profile for profile in profiles}
    assert by_id["synth-offer-14"].country is None
    assert by_id["synth-offer-16"].seniority is None
    assert by_id["synth-offer-16"].country is None
    assert by_id["synth-offer-16"].skills == ()


def test_offer_profile_ignores_decoy_internal_fields(
    offers, profiles, tax, features_config, contract_config
):
    assert all(key in raw for raw in offers for key in DECOY_KEYS)
    assert all(DECOY_TEXT in raw["description_clean"] for raw in offers)
    profile_payload = [profile.to_dict() for profile in profiles]
    tokens = features.tokenize_profiles(profiles, tax)
    offer_index = features.build_offer_index(profiles, tax)
    sections = embedding.build_model_sections(
        profiles,
        taxonomy=tax,
        config=features_config,
        backend="pure",
        ranking_weights={"bm25": 0.6, "skill_match": 0.2, "vector": 0.4},
    )
    for payload in (profile_payload, tokens, offer_index, sections):
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False)
        assert DECOY_TEXT not in serialized
        assert "MUST NOT BE INDEXED" not in serialized
        keys = _collect_keys(payload)
        for key in DECOY_KEYS:
            assert key not in keys
        assert features.scan_forbidden_content(payload, contract_config) == []


def test_offer_profile_resolves_skill_case_and_preserves_case_sensitive(tax):
    record = {
        "job_id": "synth-filter-01",
        "role_category": "Data Engineer",
        "skills": [
            "python",
            "Python",
            "SQL",
            "sql",
            "power bi",
            "Power BI",
            "Go",
            "go",
            "R",
            "r",
            "SAS",
            "COBOL",
            "React",
        ],
        "description_clean": DECOY_TEXT,
        "title": "SYNTHETIC TITLE - MUST NOT BE INDEXED",
    }
    profile = features.build_offer_profile(record, tax)
    accepted = {"Python", "SQL", "Power BI", "Go", "R", "React"}
    expected = [name for name in tax.skill_names if name in accepted]
    assert profile.skills == tuple(expected)
    assert profile.to_dict()["skills"] == expected
    assert len(set(profile.skills)) == len(profile.skills) == len(accepted)
    for name in accepted:
        assert profile.skills.count(name) == 1
    assert {"Go", "R"} <= set(profile.skills)
    for discarded in ("python", "sql", "power bi", "go", "r", "SAS", "COBOL"):
        assert discarded not in profile.skills


def test_offer_profile_resolved_skills_propagate_to_tokens_index_and_sections(
    tax, features_config
):
    record = {
        "job_id": "synth-case-01",
        "role_category": "Data Engineer",
        "skills": ["python", "sql", "power bi", "powerbi", "go", "Go"],
        "description_clean": DECOY_TEXT,
    }
    profile = features.build_offer_profile(record, tax)
    expected_names = ("Python", "SQL", "Power BI", "Go")
    assert profile.skills == tuple(
        name for name in tax.skill_names if name in set(expected_names)
    )
    tokens = features.offer_tokens(profile)
    assert {"Python", "SQL", "Power BI", "Go"} <= set(tokens)
    assert {"python", "sql", "power bi", "powerbi", "go"} & set(tokens) == set()
    id_by_name = {entry["name"]: entry["id"] for entry in tax.skill_vocab()}
    expected_ids = sorted(id_by_name[name] for name in expected_names)
    index = features.build_offer_index([record], tax)
    assert index[0]["skill_ids"] == expected_ids
    sections = embedding.build_model_sections(
        [record], taxonomy=tax, config=features_config, backend="pure"
    )
    assert sections["model"]["offer_index"][0]["skill_ids"] == expected_ids
    idf = sections["model"]["bm25"]["idf"]
    assert {"Python", "SQL", "Power BI", "Go"} <= set(idf)
    assert {"python", "sql", "power bi", "powerbi", "go"} & set(idf) == set()


def test_offer_profile_normalizes_nulls_and_rejects_invalid_records(
    tax, features_config
):
    base = {"job_id": "synth-norm-01", "role_category": "Other", "skills": []}
    profile = features.build_offer_profile(
        {
            **base,
            "seniority": "Unknown",
            "country": "(Not specified)",
            "work_mode": "  ",
            "employment_type": "Unknown",
            "source_scraper": "source-decoy-marker",
        },
        tax,
    )
    assert profile.seniority is None
    assert profile.country is None
    assert profile.work_mode is None
    assert profile.employment_type is None
    assert not hasattr(profile, "source_scraper")
    assert "source_scraper" not in profile.to_dict()
    assert "source_scraper" not in schema.OFFER_PROFILE_OPTIONAL
    assert profile.salary_min_eur is None
    assert profile.salary_max_eur is None
    assert profile.posted_date is None
    decoy_record = {**base, "source_scraper": "source-decoy-marker"}
    decoy_profile = features.build_offer_profile(decoy_record, tax)
    decoy_payloads = (
        decoy_profile.to_dict(),
        features.offer_tokens(decoy_profile),
        features.build_offer_index([decoy_record], tax),
        embedding.build_model_sections(
            [decoy_record], taxonomy=tax, config=features_config, backend="pure"
        ),
    )
    for payload in decoy_payloads:
        serialized = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        assert "source_scraper" not in serialized
        assert "source-decoy-marker" not in serialized
        assert "source_scraper" not in _collect_keys(payload)
    assert features.offer_tokens(decoy_profile) == ["role:Other"]
    ok = features.build_offer_profile(
        {
            **base,
            "job_id": "synth-norm-02",
            "salary_min_eur": 0.0,
            "salary_max_eur": 1000,
            "posted_date": "2026-12-01",
            "country": " Spain ",
        },
        tax,
    )
    assert ok.country == "Spain"
    assert ok.salary_min_eur == 0.0
    assert ok.salary_max_eur == 1000
    assert schema.validate_offer_profile(ok.to_dict()) == []
    invalid_payloads = [
        {"role_category": "Other", "skills": []},
        {"job_id": "synth-bad-1", "skills": []},
        {"job_id": "synth-bad-2", "role_category": "Other"},
        {**base, "skills": "Python"},
        {**base, "skills": [123]},
        {**base, "salary_min_eur": -1},
        {**base, "salary_max_eur": 1_000_001},
        {**base, "salary_min_eur": 50000, "salary_max_eur": 40000},
        {**base, "salary_min_eur": float("nan")},
        {**base, "posted_date": "2026-13-01"},
        {**base, "posted_date": "10/12/2026"},
        {**base, "seniority": 5},
        {**base, "role_category": "   "},
        {**base, "job_id": ""},
    ]
    for payload in invalid_payloads:
        with pytest.raises(ValueError):
            features.build_offer_profile(payload, tax)
    with pytest.raises(ValueError):
        features.build_offer_profile(["not", "a", "record"], tax)


def test_offer_profile_tokens_are_reproducible_and_free_of_internal_text(
    profiles, tax, contract_config
):
    first = features.tokenize_profiles(profiles, tax)
    second = features.tokenize_profiles(profiles, tax)
    assert first == second
    assert _canonical_json(first) == _canonical_json(second)
    assert features.tokenize_profiles(list(reversed(profiles)), tax) == list(reversed(first))
    by_id = {profile.job_id: tokens for profile, tokens in zip(profiles, first)}
    assert by_id["synth-offer-16"] == ["role:Other"]
    for profile, tokens in zip(profiles, first):
        assert tokens == features.offer_tokens(profile)
        assert tokens == list(dict.fromkeys(tokens))
        assert set(profile.skills) <= set(tokens)
        expected_categorical = {"role:" + profile.role_category}
        if profile.seniority is not None:
            expected_categorical.add("seniority:" + profile.seniority)
        if profile.country is not None:
            expected_categorical.add("country:" + profile.country)
        if profile.work_mode is not None:
            expected_categorical.add("work_mode:" + profile.work_mode)
        for token in tokens:
            assert isinstance(token, str) and token.strip()
            assert "\n" not in token and "\r" not in token
            assert len(token) <= 80
            assert "SYNTHETIC" not in token
            if token not in profile.skills:
                assert token in expected_categorical
        assert expected_categorical <= set(tokens)
    flat_tokens = [token for document in first for token in document]
    assert features.scan_forbidden_content(flat_tokens, contract_config) == []
    tricky = schema.OfferProfile(
        "synth-tricky", "Remote", (), country="Spain", work_mode="Remote"
    )
    tricky_tokens = features.offer_tokens(tricky)
    assert tricky_tokens == ["role:Remote", "country:Spain", "work_mode:Remote"]
    assert len(set(tricky_tokens)) == 3


def test_profile_scanner_detects_forbidden_keys_and_values(contract_config):
    clean = {"ok": "Python", "nested": [{"role:Data Engineer": "x"}]}
    assert features.scan_forbidden_content(clean, contract_config) == []
    assert features.assert_no_internal_text(clean, contract_config) is None
    forbidden_key_payload = {"nested": {"description_clean": "synthetic"}}
    errors = features.scan_forbidden_content(forbidden_key_payload, contract_config)
    assert any("description_clean" in error and "prohibida" in error for error in errors)
    with pytest.raises(ValueError):
        features.assert_no_internal_text(forbidden_key_payload, contract_config)
    prefix_payload = {"description_blob": "synthetic"}
    assert any(
        "description_blob" in error
        for error in features.scan_forbidden_content(prefix_payload, contract_config)
    )
    for key in ("email", "token", "job_url", "title", "company_name"):
        payload = {"nested": {key: "synthetic"}}
        errors = features.scan_forbidden_content(payload, contract_config)
        assert any(key in error for error in errors), (key, errors)
    value_cases = [
        ("synthetic description_clean mention", "internal_marker"),
        ("synthetic must_have_evidence mention", "internal_marker"),
        ("synthetic ai_evidence mention", "internal_marker"),
        ("owner@example.invalid", "email"),
        ("https://example.invalid/x", "url_scheme"),
        (r"C:\temp\file", "windows_path"),
        ("/Users/example/file", "user_path"),
        ("Bearer synthetic", "bearer_token"),
        ("line\nbreak", "saltos"),
        ("x" * 121, "supera"),
    ]
    for value, fragment in value_cases:
        payload = {"note": value}
        errors = features.scan_forbidden_content(payload, contract_config)
        assert errors, value
        assert any(fragment.lower() in error.lower() for error in errors), (value, errors)
    non_text_key = {1: "synthetic"}
    assert any(
        "no textual" in error
        for error in features.scan_forbidden_content(non_text_key, contract_config)
    )
    clean_vocab_payload = {
        "skill_vocab": [{"id": 0, "name": "SAS", "category": "BI & Analytics"}],
        "bm25": {
            "idf": {"SAS": 1.2, "Python": 1.5},
            "doc_freq": {"SAS": 1, "Python": 2},
        },
    }
    assert features.scan_forbidden_content(clean_vocab_payload, contract_config) == []
    outside = {
        "skill_vocab": [{"id": 0, "name": "SAS", "category": "BI & Analytics"}],
        "other": {"SAS": 1},
    }
    assert any(
        "SAS" in error and "prohibida" in error
        for error in features.scan_forbidden_content(outside, contract_config)
    )


def test_profile_scanner_exempts_only_nine_digit_job_id(contract_config):
    assert features.scan_forbidden_content(
        {"job_id": "123456789"}, contract_config
    ) == []
    assert features.scan_forbidden_content(
        {"nested": [{"job_id": "123456789"}]}, contract_config
    ) == []
    assert features.scan_forbidden_content(
        {"job_id": "123456789", "note": "123456789"}, contract_config
    )
    assert features.scan_forbidden_content(
        {"phone": "123456789"}, contract_config
    )
    assert features.scan_forbidden_content(
        {"job_id": "123456789", "note": "ana@example.invalid"}, contract_config
    )
    for bad_value, fragment in (
        ("ana@example.invalid", "email"),
        ("+34 600 111 222", "phone_intl"),
        ("123 456 789", "phone_grouped"),
        ("123456789x", "phone_digits"),
        ("id123456789", "phone_digits"),
    ):
        errors = features.scan_forbidden_content(
            {"job_id": bad_value}, contract_config
        )
        assert any(fragment in error for error in errors), (bad_value, errors)
    # Without the declared exemption nothing is exempted.
    no_exemption = copy.deepcopy(contract_config)
    no_exemption.pop("field_value_exemptions")
    assert features.scan_forbidden_content(
        {"job_id": "123456789"}, no_exemption
    )
    # Only job_id is allowed in the exemption allowlist; an unvalidated config
    # declaring another field is rejected by the contract and never exempts.
    other_field = copy.deepcopy(contract_config)
    other_field["field_value_exemptions"] = {"other_id": ["phone_digits"]}
    assert contract.validate_config(other_field)
    assert features.scan_forbidden_content({"job_id": "123456789"}, other_field)
    assert features.scan_forbidden_content(
        {"other_id": "123456789"}, other_field
    )
    assert features.scan_forbidden_content(
        {"other_id": "123456789"}, contract_config
    )


# --- BM25/IDF --------------------------------------------------------------
def test_bm25_stats_shape_formula_and_determinism(features_config):
    documents = [["Python", "role:x"], ["SQL", "role:x"], ["Python", "SQL", "role:x"]]
    first = features.bm25_stats(documents, features_config)
    second = features.bm25_stats(copy.deepcopy(documents), features_config)
    assert set(first) == {"idf", "doc_freq", "avg_len", "k1", "b"}
    assert first == second
    assert _canonical_json(first) == _canonical_json(second)
    assert first["k1"] == 1.5
    assert first["b"] == 0.75
    assert first["avg_len"] == pytest.approx((2 + 2 + 3) / 3)
    assert first["doc_freq"] == {"Python": 2, "SQL": 2, "role:x": 3}
    assert list(first["doc_freq"]) == sorted(first["doc_freq"])
    assert list(first["idf"]) == sorted(first["idf"])
    assert first["doc_freq"].keys() == first["idf"].keys()
    for token, df in first["doc_freq"].items():
        assert isinstance(df, int) and not isinstance(df, bool) and df >= 1
        expected = math.log(1.0 + (3 - df + 0.5) / (df + 0.5))
        assert first["idf"][token] == pytest.approx(expected)
        assert first["idf"][token] > 0


def test_bm25_stats_over_profiles_match_token_documents(profiles, features_config, tax):
    tokens = features.tokenize_profiles(profiles, tax)
    from_tokens = features.bm25_stats(tokens, features_config)
    from_profiles = features.bm25_stats(profiles, features_config, taxonomy=tax)
    assert from_profiles == from_tokens
    assert set(from_tokens) == {"idf", "doc_freq", "avg_len", "k1", "b"}
    assert from_tokens["doc_freq"]["Python"] == 10
    assert from_tokens["doc_freq"]["SQL"] == 11
    assert from_tokens["doc_freq"]["role:Other"] == 2
    assert from_tokens["doc_freq"]["work_mode:Hybrid"] == 6
    assert from_tokens["avg_len"] == pytest.approx(
        sum(len(document) for document in tokens) / len(tokens)
    )
    assert all(
        isinstance(value, int) and not isinstance(value, bool) and value >= 1
        for value in from_tokens["doc_freq"].values()
    )
    assert all(value > 0 for value in from_tokens["idf"].values())


def test_bm25_score_is_sane_and_repeatable(features_config):
    documents = [
        ["Python", "SQL", "role:x"],
        ["Excel", "role:x"],
        ["role:x"],
        ["SQL", "Power BI", "role:x"],
    ]
    stats = features.bm25_stats(documents, features_config)
    query = ["Python", "SQL"]
    score_both = features.bm25_score(query, ["Python", "SQL", "role:x"], stats)
    score_one = features.bm25_score(query, ["SQL", "role:x"], stats)
    score_unrelated = features.bm25_score(query, ["Excel", "role:x"], stats)
    score_empty = features.bm25_score(query, [], stats)
    assert score_both > score_one > score_unrelated == 0.0
    assert score_empty == 0.0
    assert score_both > 0
    assert features.bm25_score(query, ["Python", "SQL", "role:x"], stats) == score_both
    assert features.bm25_score(["UnknownSkill"], ["Python", "SQL"], stats) == 0.0
    assert features.bm25_score([], ["Python"], stats) == 0.0


def test_bm25_empty_and_zero_length_documents_are_safe(features_config):
    empty = features.bm25_stats([], features_config)
    assert empty == {"idf": {}, "doc_freq": {}, "avg_len": 0.0, "k1": 1.5, "b": 0.75}
    zero_docs = features.bm25_stats([[], []], features_config)
    assert zero_docs["idf"] == {}
    assert zero_docs["doc_freq"] == {}
    assert zero_docs["avg_len"] == 0.0
    assert features.bm25_score(["Python"], [], empty) == 0.0
    assert features.bm25_score(["Python"], ["Python"], zero_docs) == 0.0


# --- Co-occurrence and offer index ----------------------------------------
def test_profile_skill_role_cooccurrence_matrix_counts_and_order(tax):
    small_profiles = [
        schema.OfferProfile("synth-c-01", "Data Engineer", ("Python", "SQL")),
        schema.OfferProfile("synth-c-02", "Data Engineer", ("SQL", "Spark")),
        schema.OfferProfile("synth-c-03", "Data Analyst & BI", ("SQL", "Power BI")),
    ]
    first = features.skill_role_cooccurrence(small_profiles, tax)
    second = features.skill_role_cooccurrence(list(reversed(small_profiles)), tax)
    assert first == second
    assert first["skills"] == list(tax.skill_names)
    assert first["roles"] == ["Data Analyst & BI", "Data Engineer"]
    assert len(first["matrix"]) == len(tax.skill_names) == 140
    assert all(len(row) == 2 for row in first["matrix"])
    index = {name: position for position, name in enumerate(first["skills"])}

    def cell(skill, role_position):
        return first["matrix"][index[skill]][role_position]

    assert cell("Python", 1) == 1
    assert cell("SQL", 1) == 2
    assert cell("Spark", 1) == 1
    assert cell("SQL", 0) == 1
    assert cell("Power BI", 0) == 1
    assert sum(sum(row) for row in first["matrix"]) == 6
    explicit = features.skill_role_cooccurrence(
        small_profiles, tax, role_vocab=["Data Engineer"]
    )
    assert explicit["roles"] == ["Data Engineer"]
    assert all(len(row) == 1 for row in explicit["matrix"])
    assert explicit["matrix"][index["SQL"]][0] == 2
    with pytest.raises(ValueError):
        features.skill_role_cooccurrence(
            small_profiles, tax, role_vocab=["Data Engineer", "Data Engineer"]
        )


def test_profile_offer_index_is_sorted_contract_shaped_and_reproducible(
    profiles, tax, contract_config
):
    first = features.build_offer_index(profiles, tax)
    second = features.build_offer_index(list(reversed(profiles)), tax)
    assert first == second
    assert _canonical_json(first) == _canonical_json(second)
    assert [entry["job_id"] for entry in first] == sorted(
        profile.job_id for profile in profiles
    )
    allowed = set(contract.OFFER_INDEX_ALLOWED)
    id_by_name = {entry["name"]: entry["id"] for entry in tax.skill_vocab()}
    profiles_by_id = {profile.job_id: profile for profile in profiles}
    for entry in first:
        assert set(entry) <= allowed
        assert "job_id" in entry
        assert "role_category" in entry
        assert "skill_ids" in entry
        profile = profiles_by_id[entry["job_id"]]
        assert entry["role_category"] == profile.role_category
        assert entry["skill_ids"] == sorted(id_by_name[skill] for skill in profile.skills)
        for field in (
            "seniority",
            "country",
            "work_mode",
            "employment_type",
            "salary_min_eur",
            "salary_max_eur",
            "posted_date",
        ):
            if getattr(profile, field) is None:
                assert field not in entry
            else:
                assert entry[field] == getattr(profile, field)
        assert "source_scraper" not in entry
    last = first[-1]
    assert last["job_id"] == "synth-offer-16"
    assert last["skill_ids"] == []
    assert features.scan_forbidden_content(first, contract_config) == []


# --- Embeddings ------------------------------------------------------------
def test_embedding_output_shape_matches_vocab_and_dimension(
    profiles, tax, features_config
):
    result = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="pure"
    )
    assert result["features_version"] == "v2"
    assert result["taxonomy_version"] == "v2"
    assert result["embedding_dim"] == features_config["embedding"]["dim"] == 4
    assert result["seed"] == features_config["embedding"]["seed"] == 42
    assert result["scale"] == features_config["embedding"]["scale"] == 1000
    assert result["backend"] == "pure"
    assert result["role_vocab"] == list(EXPECTED_ROLES)
    assert set(result["embeddings"]) == {"skill", "role"}
    skill_vectors = result["embeddings"]["skill"]
    role_vectors = result["embeddings"]["role"]
    assert len(skill_vectors) == len(tax.skill_vocab()) == 140
    assert len(role_vectors) == len(result["role_vocab"]) == 7
    for vector in skill_vectors + role_vectors:
        assert isinstance(vector, list)
        assert len(vector) == 4
        assert all(schema.is_int(component) for component in vector)
    assert any(any(component != 0 for component in vector) for vector in skill_vectors)
    assert any(any(component != 0 for component in vector) for vector in role_vectors)
    singular_values = result["singular_values"]
    assert len(singular_values) == 4
    assert singular_values == sorted(singular_values, reverse=True)
    assert singular_values[0] > 0
    assert all(schema.is_number(value) and value >= 0 for value in singular_values)


def test_embedding_reproducible_twice_and_order_invariant(
    profiles, tax, features_config
):
    first = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="pure"
    )
    second = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="pure"
    )
    reversed_profiles = embedding.build_embeddings(
        list(reversed(profiles)), taxonomy=tax, config=features_config, backend="pure"
    )
    assert first == second == reversed_profiles
    assert (
        _canonical_json(first) == _canonical_json(second) == _canonical_json(reversed_profiles)
    )
    fresh_taxonomy = taxonomy_module.load_taxonomy()
    fresh = embedding.build_embeddings(
        profiles, taxonomy=fresh_taxonomy, config=features_config, backend="pure"
    )
    assert _canonical_json(fresh) == _canonical_json(first)


def test_embedding_sign_convention_is_stable(profiles, tax, features_config):
    result = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="pure"
    )
    vectors = result["embeddings"]["skill"]
    checked = 0
    for column in range(result["embedding_dim"]):
        values = [row[column] for row in vectors]
        max_abs = max(abs(value) for value in values)
        if max_abs == 0:
            continue
        first_index = next(
            index for index, value in enumerate(values) if abs(value) == max_abs
        )
        assert values[first_index] > 0
        checked += 1
    assert checked == 4


def test_embedding_pure_fallback_works_without_numpy(
    monkeypatch, profiles, tax, features_config
):
    expected = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="pure"
    )
    monkeypatch.setattr(embedding, "_np", None)
    pure = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="pure"
    )
    auto = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="auto"
    )
    assert pure == expected
    assert auto == expected
    assert pure["backend"] == "pure"
    assert auto["backend"] == "pure"
    cooccurrence = features.skill_role_cooccurrence(profiles, tax)
    with pytest.raises(ValueError):
        embedding.fit_svd(cooccurrence, config=features_config, backend="numpy")
    with pytest.raises(ValueError):
        embedding.build_embeddings(
            profiles, taxonomy=tax, config=features_config, backend="unsupported"
        )


def test_embedding_numpy_backend_matches_pure_vectors(profiles, tax, features_config):
    pytest.importorskip("numpy")
    pure = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="pure"
    )
    numpy_result = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="numpy"
    )
    auto_result = embedding.build_embeddings(
        profiles, taxonomy=tax, config=features_config, backend="auto"
    )
    assert numpy_result["backend"] == "numpy"
    assert auto_result["backend"] == "numpy"
    assert numpy_result["embeddings"] == pure["embeddings"]
    assert auto_result["embeddings"] == pure["embeddings"]
    assert numpy_result["embedding_dim"] == pure["embedding_dim"] == 4
    assert numpy_result["seed"] == pure["seed"] == 42


def test_embedding_zero_matrix_and_rank_deficiency_pad_with_zeros(features_config):
    zero_cooccurrence = {
        "skills": ["Python", "SQL"],
        "roles": ["Data Engineer"],
        "matrix": [[0], [0]],
    }
    zero = embedding.fit_svd(zero_cooccurrence, config=features_config, backend="pure")
    assert zero["embedding_dim"] == 4
    assert zero["skill"] == [[0, 0, 0, 0], [0, 0, 0, 0]]
    assert zero["role"] == [[0, 0, 0, 0]]
    assert zero["singular_values"] == [0.0, 0.0, 0.0, 0.0]
    rank_one = {
        "skills": ["Python", "SQL"],
        "roles": ["Data Engineer", "Data Analyst & BI"],
        "matrix": [[2, 2], [2, 2]],
    }
    fitted = embedding.fit_svd(rank_one, config=features_config, backend="pure")
    assert fitted["singular_values"][0] > 0
    assert fitted["singular_values"][1:] == [0.0, 0.0, 0.0]
    for vector in fitted["skill"] + fitted["role"]:
        assert len(vector) == 4
        assert vector[1:] == [0, 0, 0]
    assert fitted["skill"][0] == fitted["skill"][1]
    assert fitted["role"][0] == fitted["role"][1]
    top = max(abs(row[0]) for row in fitted["skill"])
    assert top > 0
    first = next(row[0] for row in fitted["skill"] if abs(row[0]) == top)
    assert first > 0
    empty = {"skills": [], "roles": [], "matrix": []}
    empty_fit = embedding.fit_svd(empty, config=features_config, backend="pure")
    assert empty_fit["skill"] == []
    assert empty_fit["role"] == []
    assert empty_fit["singular_values"] == [0.0, 0.0, 0.0, 0.0]
    negative = {"skills": ["Python"], "roles": ["Data Engineer"], "matrix": [[-1]]}
    with pytest.raises(ValueError):
        embedding.fit_svd(negative, config=features_config, backend="pure")


def test_profile_and_embedding_modules_are_offline_without_spark(
    monkeypatch, tax, features_config, profiles
):
    forbidden_modules = {
        "pyspark",
        "socket",
        "requests",
        "urllib",
        "http",
        "subprocess",
        "mlflow",
        "ai_extraction",
        "Prepare_Gold",
    }
    for name in ("features.py", "embedding.py"):
        source = (PACKAGE_DIR / name).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    imported.add(node.module.split(".")[0])
        assert imported.isdisjoint(forbidden_modules), (name, imported)

    def blocked_io(*args, **kwargs):
        raise AssertionError("disk or network access attempted during calculation")

    monkeypatch.setattr(socket, "socket", blocked_io)
    monkeypatch.setattr(builtins, "open", blocked_io)
    monkeypatch.setattr(Path, "read_text", blocked_io)
    monkeypatch.setattr(Path, "write_text", blocked_io)
    built = features.build_offer_profiles(profiles, tax)
    tokens = features.tokenize_profiles(built, tax)
    stats = features.bm25_stats(tokens, features_config)
    assert features.bm25_score(["Python"], tokens[0], stats) > 0
    cooccurrence = features.skill_role_cooccurrence(built, tax)
    embedding.fit_svd(cooccurrence, config=features_config, backend="pure")
    embedding.build_embeddings(
        built,
        taxonomy=tax,
        config=features_config,
        backend="pure",
    )


# --- Contract compatibility ------------------------------------------------
def test_embedding_model_sections_are_reproducible_and_pass_contract(
    profiles, tax, features_config, contract_config
):
    template = json.loads(VALID_ARTIFACT.read_text(encoding="utf-8"))
    sections = embedding.build_model_sections(
        profiles,
        taxonomy=tax,
        config=features_config,
        backend="pure",
        ranking_weights=template["model"]["ranking_weights"],
    )
    second = embedding.build_model_sections(
        profiles,
        taxonomy=tax,
        config=features_config,
        backend="pure",
        ranking_weights=template["model"]["ranking_weights"],
    )
    assert set(sections) == {
        "features_version",
        "taxonomy_version",
        "embedding_dim",
        "seed",
        "backend",
        "model",
    }
    assert sections["features_version"] == "v2"
    assert sections["taxonomy_version"] == "v2"
    assert sections["embedding_dim"] == 4
    assert sections["seed"] == 42
    assert sections["backend"] == "pure"
    assert _canonical_json(sections) == _canonical_json(second)
    model = sections["model"]
    assert set(model) == {
        "skill_vocab",
        "skill_aliases",
        "role_vocab",
        "country_vocab",
        "work_mode_vocab",
        "seniority_vocab",
        "embeddings",
        "bm25",
        "offer_index",
        "ranking_weights",
    }
    assert len(model["skill_vocab"]) == 140
    assert model["role_vocab"] == list(EXPECTED_ROLES)
    assert model["country_vocab"] == [
        "Ireland",
        "Netherlands",
        "Spain",
        "Switzerland",
        "United States",
    ]
    assert model["work_mode_vocab"] == ["Hybrid", "On-site", "Remote"]
    assert model["seniority_vocab"] == ["Executive", "Junior", "Mid-Senior", "Senior"]
    assert "Python" in model["bm25"]["idf"]
    assert "role:Data Engineer" in model["bm25"]["idf"]
    assert len(model["offer_index"]) == 16
    artifact = _build_artifact(template, sections)
    second_artifact = _build_artifact(template, second)
    assert contract.validate_artifact(artifact, contract_config, today=TODAY) == []
    assert contract.content_hash(artifact) == contract.content_hash(second_artifact)
    canonical = contract.canonical_json_bytes(artifact)
    assert len(canonical) < 2_097_152
    assert len(canonical) < 100_000
    assert len(canonical) == len(contract.canonical_json_bytes(second_artifact))
    assert features.scan_forbidden_content(sections, contract_config) == []

    with_sas = copy.deepcopy(artifact)
    with_sas["model"]["skill_vocab"].append(
        {"id": 140, "name": "SAS", "category": "BI & Analytics"}
    )
    with_sas["model"]["skill_aliases"]["SAS"] = ["sas"]
    with_sas["model"]["bm25"]["idf"]["SAS"] = 1.25
    with_sas["model"]["bm25"]["doc_freq"]["SAS"] = 1
    with_sas["content_sha256"] = contract.content_hash(with_sas)
    assert contract.validate_artifact(with_sas, contract_config, today=TODAY) == []


# --- Offline coverage ------------------------------------------------------
def test_profile_coverage_metrics_on_fixture_are_deterministic(
    offers, profiles, tax, contract_config
):
    first = features.measure_coverage(offers, tax)
    second = features.measure_coverage(offers, tax)
    from_profiles = features.measure_coverage(profiles, tax)
    assert first == second == from_profiles
    assert _canonical_json(first) == _canonical_json(second)
    assert first["total_offers"] == 16
    assert first["offers_with_catalog_skill"] == 15
    assert first["offers_with_catalog_skill_rate"] == pytest.approx(15 / 16)
    assert first["skill_entries"] == 93
    assert first["catalog_skill_entries"] == 93
    assert first["skill_coverage_rate"] == pytest.approx(1.0)
    assert first["offers_with_usable_salary"] == 10
    assert first["salary_coverage_rate"] == pytest.approx(10 / 16)
    assert set(first["segments"]) == {"role_category", "seniority", "country"}
    role_segments = first["segments"]["role_category"]
    assert set(role_segments) == set(EXPECTED_ROLES)
    assert sum(segment["offers"] for segment in role_segments.values()) == 16
    assert role_segments["Data Engineer"]["offers"] == 3
    assert role_segments["Data Engineer"]["offers_with_catalog_skill"] == 3
    assert role_segments["Data Engineer"]["offers_with_usable_salary"] == 2
    assert role_segments["Data Engineer"]["salary_coverage_rate"] == pytest.approx(2 / 3)
    assert role_segments["Other"]["offers"] == 2
    assert role_segments["Other"]["offers_with_catalog_skill"] == 1
    assert role_segments["Other"]["offers_with_catalog_skill_rate"] == pytest.approx(0.5)
    assert role_segments["Data Scientist"]["salary_coverage_rate"] == pytest.approx(1.0)
    seniority_segments = first["segments"]["seniority"]
    assert seniority_segments["unspecified"]["offers"] == 3
    assert seniority_segments["unspecified"]["salary_coverage_rate"] == 0.0
    assert seniority_segments["Mid-Senior"]["offers"] == 5
    assert seniority_segments["Mid-Senior"]["salary_coverage_rate"] == 1.0
    country_segments = first["segments"]["country"]
    assert country_segments["Spain"]["offers"] == 5
    assert country_segments["Spain"]["offers_with_usable_salary"] == 4
    assert country_segments["Spain"]["salary_coverage_rate"] == pytest.approx(4 / 5)
    assert country_segments["unspecified"]["offers"] == 3
    serialized = json.dumps(first, sort_keys=True, ensure_ascii=False, allow_nan=False)
    assert DECOY_TEXT not in serialized
    assert "MUST NOT BE INDEXED" not in serialized
    assert features.scan_forbidden_content(first, contract_config) == []


def test_profile_coverage_handles_unknown_skills_and_empty_corpus(tax):
    records = [
        {
            "job_id": "synth-cov-01",
            "role_category": "Data Engineer",
            "skills": ["Python", "COBOL", "SQL", "Python"],
        },
        {
            "job_id": "synth-cov-02",
            "role_category": "Other",
            "skills": ["COBOL"],
        },
        {
            "job_id": "synth-cov-03",
            "role_category": "Other",
            "skills": [],
            "salary_min_eur": 0,
            "salary_max_eur": 0,
        },
    ]
    coverage = features.measure_coverage(records, tax)
    assert coverage["total_offers"] == 3
    assert coverage["offers_with_catalog_skill"] == 1
    assert coverage["offers_with_catalog_skill_rate"] == pytest.approx(1 / 3)
    assert coverage["skill_entries"] == 4
    assert coverage["catalog_skill_entries"] == 2
    assert coverage["skill_coverage_rate"] == pytest.approx(0.5)
    assert coverage["offers_with_usable_salary"] == 0
    assert coverage["salary_coverage_rate"] == 0.0
    role_segments = coverage["segments"]["role_category"]
    assert role_segments["Data Engineer"]["offers"] == 1
    assert role_segments["Data Engineer"]["offers_with_catalog_skill_rate"] == 1.0
    assert role_segments["Other"]["offers"] == 2
    assert role_segments["Other"]["offers_with_catalog_skill_rate"] == 0.0
    empty = features.measure_coverage([], tax)
    assert empty["total_offers"] == 0
    assert empty["offers_with_catalog_skill"] == 0
    assert empty["offers_with_catalog_skill_rate"] == 0.0
    assert empty["skill_entries"] == 0
    assert empty["catalog_skill_entries"] == 0
    assert empty["skill_coverage_rate"] == 0.0
    assert empty["offers_with_usable_salary"] == 0
    assert empty["salary_coverage_rate"] == 0.0
    assert empty["segments"] == {"role_category": {}, "seniority": {}, "country": {}}


# --- Versioned v2 features config and weighted BM25 (T-15) ------------------
def test_bm25_query_weights_are_linear_and_validated():
    stats = features.bm25_stats(
        [["Python", "SQL", "Spark"], ["Python", "Excel"], ["SQL", "Airflow"]]
    )
    document = ["Python", "SQL", "Excel"]
    plain = features.bm25_score(["Python", "SQL"], document, stats)
    weighted = features.bm25_score(
        ["Python", "SQL"], document, stats, query_weights={"Python": 2.0}
    )
    doubled = features.bm25_score(["Python", "Python", "SQL"], document, stats)
    assert plain > 0.0
    assert weighted == pytest.approx(doubled, abs=1e-12)
    assert weighted > plain
    zero = features.bm25_score(
        ["Python", "SQL"], document, stats, query_weights={"Python": 0.0}
    )
    only_sql = features.bm25_score(["SQL"], document, stats)
    assert zero == pytest.approx(only_sql, abs=1e-12)
    # Uniform weights and absent entries keep the v1 result byte-identical.
    assert (
        features.bm25_score(
            ["Python", "SQL"], document, stats, query_weights={"SQL": 1.0}
        )
        == plain
    )
    assert features.bm25_score(["Python", "SQL"], document, stats, query_weights={}) == plain
    assert features.bm25_score(["Python", "SQL"], document, stats) == features.bm25_score(
        ["Python", "SQL"], document, stats, query_weights=None
    )
    for bad in (
        {"Python": -1.0},
        {"Python": "2"},
        {"Python": float("nan")},
        {"Python": float("inf")},
        {"Python": True},
        ["Python"],
    ):
        with pytest.raises(features.FeaturesError):
            features.bm25_score(["Python", "SQL"], document, stats, query_weights=bad)


def test_embedding_features_v2_config_is_versioned_and_reproducible(
    offers, tax, features_config
):
    v1 = features.load_features_config(CONFIG_DIR, "v1")
    v2 = features.load_features_config(CONFIG_DIR, "v2")
    raw = (CONFIG_DIR / "features_v2.json").read_text(encoding="utf-8")
    assert "\r" not in raw and "/Users/" not in raw
    assert features.validate_features_config(v2) == []
    assert v1["features_version"] == "v1"
    assert v2["features_version"] == "v2"
    assert v1["taxonomy_version"] == "v1"
    assert v2["taxonomy_version"] == "v2"
    assert set(v2) == {"features_version", "taxonomy_version", "bm25", "embedding"}
    # v2 keeps the v1 feature parameters (features_dim8 was not selected) and
    # activates taxonomy v2; it is the default since T-17 while v1 stays loadable.
    assert v2["bm25"] == v1["bm25"]
    assert v2["embedding"] == v1["embedding"]
    assert features.get_default_features_config() == v2 == features_config
    assert features.get_features_config("v1") == v1
    assert features.get_features_config("v2") == v2
    copied = features.get_features_config("v2")
    copied["bm25"]["k1"] = 99.0
    assert features.get_features_config("v2")["bm25"]["k1"] == v2["bm25"]["k1"]
    sections = embedding.build_model_sections(
        offers, taxonomy=tax, config=v2, backend="pure"
    )
    assert sections["features_version"] == "v2"
    assert sections["taxonomy_version"] == "v2"
    assert sections["embedding_dim"] == v2["embedding"]["dim"]
    assert sections["model"]["bm25"]["k1"] == v2["bm25"]["k1"]
    repeat = embedding.build_model_sections(
        offers, taxonomy=tax, config=v2, backend="pure"
    )
    assert _canonical_json(sections) == _canonical_json(repeat)
    # Cross-taxonomy build is rejected instead of silently mixing configs.
    with pytest.raises(features.FeaturesError):
        embedding.build_model_sections(
            offers,
            taxonomy=taxonomy_module.load_taxonomy(taxonomy_version="v1"),
            config=v2,
            backend="pure",
        )
    v1_sections = embedding.build_model_sections(
        offers,
        taxonomy=taxonomy_module.load_taxonomy(taxonomy_version="v1"),
        config=v1,
        backend="pure",
    )
    assert v1_sections["model"]["bm25"] == sections["model"]["bm25"]
    assert v1_sections["model"]["offer_index"] == sections["model"]["offer_index"]


def test_embedding_features_versioned_loader_rejects_mismatches(tmp_path):
    v1 = features.load_features_config(CONFIG_DIR, "v1")
    mismatch = tmp_path / "mismatch"
    mismatch.mkdir()
    (mismatch / "features_v2.json").write_text(
        json.dumps(v1, ensure_ascii=False), encoding="utf-8"
    )
    with pytest.raises(features.FeaturesError):
        features.load_features_config(mismatch)
    with pytest.raises(features.FeaturesError):
        features.load_features_config(mismatch, "v2")
    with pytest.raises(features.FeaturesError):
        features.load_features_config(CONFIG_DIR, "v3")
    with pytest.raises(features.FeaturesError):
        features.get_features_config("v3")


def test_embedding_dim8_variant_is_reproducible_and_numpy_parity(offers, tax):
    pytest.importorskip("numpy")
    variant = copy.deepcopy(features.load_features_config(CONFIG_DIR))
    variant["embedding"]["dim"] = 8
    assert features.validate_features_config(variant) == []
    pure = embedding.build_embeddings(
        offers, taxonomy=tax, config=variant, backend="pure"
    )
    repeat = embedding.build_embeddings(
        offers, taxonomy=tax, config=variant, backend="pure"
    )
    numpy_result = embedding.build_embeddings(
        offers, taxonomy=tax, config=variant, backend="numpy"
    )
    assert pure["embedding_dim"] == 8
    assert _canonical_json(pure) == _canonical_json(repeat)
    assert numpy_result["embeddings"] == pure["embeddings"]
    assert all(len(row) == 8 for row in pure["embeddings"]["skill"])
    assert all(len(row) == 8 for row in pure["embeddings"]["role"])
