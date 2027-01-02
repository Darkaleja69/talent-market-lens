"""Offline tests for the ES/EN skill taxonomy and deterministic extraction (spec 017, T-03).

Standard library + pytest only; no Spark, no network. Fixtures are synthetic
and contain no real data or PII. Test names include one of the official ``-k``
keywords: extraction, taxonomy, evidence or determinism.
"""
import ast
import builtins
import copy
import datetime
import json
import re
import socket
import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import contract, extract, schema  # noqa: E402
from cv_recommender import taxonomy as taxonomy_module  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
FIXTURES_DIR = PACKAGE_DIR / "fixtures" / "cvs"
VALID_ARTIFACT = PACKAGE_DIR / "fixtures" / "valid" / "recommender.json"
PREPARE_GOLD = NOTEBOOKS_DIR / "Prepare_Gold.py"
TODAY = datetime.date(2026, 12, 26)

EXPECTED_CATEGORIES = {
    "Programming Languages": 15,
    "Frameworks & Web": 15,
    "Cloud & DevOps": 15,
    "Data & AI": 19,
    "BI & Analytics": 5,
    "ERP & Platforms": 5,
    "Methods & Practices": 7,
    "Soft Skills": 7,
    "Languages": 7,
}


@pytest.fixture(scope="module")
def tax():
    # Legacy extraction regressions are pinned to the v1 catalog; T-17 activates
    # taxonomy v2 by default (covered by the corpus v2 tests and the default
    # assertions below).
    return taxonomy_module.load_taxonomy(taxonomy_version="v1")


@pytest.fixture(scope="module")
def contract_config():
    return contract.load_config(PACKAGE_DIR)


def _read_fixture(name):
    return (FIXTURES_DIR / name).read_text(encoding="utf-8")


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _skill_names(text, tax, language=None):
    return extract.extract_cv(text, taxonomy=tax, language=language).skill_names


def _catalog_from_prepare_gold():
    tree = ast.parse(PREPARE_GOLD.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "SKILL_CATALOG":
                    return [tuple(pair) for pair in ast.literal_eval(node.value)]
    raise AssertionError("SKILL_CATALOG not found in Prepare_Gold.py")


def _canonical_json(payload):
    return json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


# --- Taxonomy config -------------------------------------------------------
def test_taxonomy_config_matches_prepare_gold_catalog_and_counts():
    catalog = _catalog_from_prepare_gold()
    assert len(catalog) == 95
    assert len({name for name, _ in catalog}) == 95
    payload = _read_json(CONFIG_DIR / "taxonomy_v1.json")
    config_pairs = [(item["name"], item["category"]) for item in payload["skills"]]
    assert config_pairs == catalog
    assert all(set(item) == {"name", "category"} for item in payload["skills"])
    counts = Counter(category for _, category in config_pairs)
    assert dict(counts) == EXPECTED_CATEGORIES
    assert len(counts) == 9
    derived_order = []
    for _, category in config_pairs:
        if category not in derived_order:
            derived_order.append(category)
    assert payload["categories"] == derived_order
    assert payload["taxonomy_version"] == "v1"
    assert payload["source"]["snapshot_data_date"] == "2026-12-16"
    assert payload["source"]["origin"].endswith("Prepare_Gold.py:SKILL_CATALOG")
    assert payload["source"]["skill_count"] == 95
    assert payload["source"]["category_count"] == 9
    raw = (CONFIG_DIR / "taxonomy_v1.json").read_text(encoding="utf-8")
    assert "/Users/" not in raw
    assert not re.search(r"[A-Za-z]:\\\\", raw)
    assert "\r" not in raw


def test_taxonomy_version_and_alias_config_alignment(tax):
    assert taxonomy_module.TAXONOMY_VERSION == "v2"
    assert tax.taxonomy_version == "v1"
    taxonomy_payload = _read_json(CONFIG_DIR / "taxonomy_v1.json")
    aliases_payload = _read_json(CONFIG_DIR / "skill_aliases_v1.json")
    assert taxonomy_payload["taxonomy_version"] == "v1"
    assert aliases_payload["taxonomy_version"] == "v1"
    assert len(tax.skills) == 95
    assert len(tax.categories) == 9
    default_taxonomy = taxonomy_module.get_default_taxonomy()
    assert default_taxonomy is taxonomy_module.get_default_taxonomy()
    assert default_taxonomy.taxonomy_version == "v2"
    assert len(default_taxonomy.skills) == 140
    fresh = taxonomy_module.load_taxonomy(CONFIG_DIR, taxonomy_version="v1")
    assert fresh.taxonomy_version == tax.taxonomy_version
    assert fresh.skill_names == tax.skill_names
    assert fresh.skill_vocab() == tax.skill_vocab()
    assert fresh.skill_aliases() == tax.skill_aliases()
    assert fresh.match_aliases() == tax.match_aliases()
    raw = (CONFIG_DIR / "skill_aliases_v1.json").read_text(encoding="utf-8")
    assert "\r" not in raw
    v2_payload = _read_json(CONFIG_DIR / "taxonomy_v2.json")
    assert v2_payload["taxonomy_version"] == "v2"
    assert len(v2_payload["skills"]) == 140


def test_taxonomy_alias_config_rules_and_artifact_contract_shape(tax, contract_config):
    payload = _read_json(CONFIG_DIR / "skill_aliases_v1.json")
    skill_names = set(tax.skill_names)
    assert set(payload["aliases"]) == skill_names
    total_aliases = 0
    for canonical, aliases in payload["aliases"].items():
        assert isinstance(aliases, list)
        assert len(aliases) == len(set(aliases))
        for alias in aliases:
            assert isinstance(alias, str) and alias
            assert "\n" not in alias and "\r" not in alias
            assert len(alias) <= 80
            assert taxonomy_module.normalize_text(alias) == alias
            assert "@" not in alias
            assert "://" not in alias
            assert isinstance(tax.lookup(alias), str)
            assert tax.lookup(alias) == canonical
            total_aliases += 1
    assert total_aliases > 200
    assert payload["case_sensitive"] == {"Go": ["Go"], "R": ["R"]}
    assert tax.case_sensitive_aliases() == {"Go": ["Go"], "R": ["R"]}
    vocab = tax.skill_vocab()
    assert len(vocab) == 95
    assert [item["id"] for item in vocab] == list(range(95))
    assert [item["name"] for item in vocab] == list(tax.skill_names)
    assert all(set(item) == {"id", "name", "category"} for item in vocab)
    exported_aliases = tax.skill_aliases()
    assert list(exported_aliases) == list(tax.skill_names)
    assert len(exported_aliases) == 95
    for canonical, aliases in exported_aliases.items():
        assert isinstance(aliases, list)
        assert aliases, canonical
        assert aliases == sorted(set(aliases))
        for alias in aliases:
            assert len(alias) <= 80
            assert "\n" not in alias and "\r" not in alias
    assert "go" not in exported_aliases["Go"]
    assert "r" not in exported_aliases["R"]
    assert exported_aliases["GCP"] == ["gcp"]
    assert "python" in exported_aliases["Python"]
    assert "aprendizaje automatico" in exported_aliases["Machine Learning"]
    artifact = copy.deepcopy(_read_json(VALID_ARTIFACT))
    artifact["model"]["skill_vocab"] = tax.skill_vocab()
    artifact["model"]["skill_aliases"] = tax.skill_aliases()
    artifact["content_sha256"] = contract.content_hash(artifact)
    errors = contract.validate_artifact(artifact, contract_config, today=TODAY)
    assert errors == []
    assert len(_canonical_json(artifact)) <= contract_config["limits"]["artifact_max_bytes"]


def test_taxonomy_alias_coverage_is_measured_and_complete(tax):
    coverage = tax.coverage()
    assert coverage["taxonomy_version"] == "v1"
    assert coverage["skill_count"] == 95
    assert coverage["category_count"] == 9
    assert coverage["skills_with_explicit_alias"] == 94
    assert coverage["skills_without_explicit_alias"] == 1
    assert coverage["skills_without_explicit_alias_list"] == ["GCP"]
    assert coverage["skills_resolvable_by_canonical"] == 95
    assert coverage["explicit_alias_count"] >= 250
    assert coverage["case_insensitive_alias_count"] >= 300
    assert coverage["case_sensitive_form_count"] == 2
    assert coverage["case_sensitive_skills"] == ["Go", "R"]
    explicit_ratio = coverage["skills_with_explicit_alias"] / coverage["skill_count"]
    assert explicit_ratio >= 0.95
    for skill in tax.skills:
        assert tax.lookup(skill.name) == skill.name
        normalized = taxonomy_module.normalize_text(skill.name)
        assert tax.lookup(normalized) == skill.name
        assert tax.aliases_for(skill.name) or tax.case_sensitive_aliases().get(skill.name)
    assert set(tax.explicit_aliases_for("GCP")) == set()
    assert "golang" in tax.explicit_aliases_for("Go")
    assert "gestion de proyectos" in tax.explicit_aliases_for("Project Management")


def test_taxonomy_conflict_detection_and_loader_rejection(tmp_path):
    conflicts = taxonomy_module.find_alias_conflicts(
        ["Python", "SQL"], {"Python": ["Datos"], "SQL": ["datos"]}
    )
    assert conflicts == {"datos": ["Python", "SQL"]}
    canonical_conflict = taxonomy_module.find_alias_conflicts(
        ["GCP", "Google Cloud"], {"Google Cloud": ["GCP"]}
    )
    assert canonical_conflict == {"gcp": ["GCP", "Google Cloud"]}
    assert taxonomy_module.find_alias_conflicts(
        ["Python", "SQL"], {"Python": ["python", "lenguaje python"], "SQL": ["sql"]}
    ) == {}
    with pytest.raises(taxonomy_module.AliasConflictError) as excinfo:
        taxonomy_module.build_taxonomy(
            "v1",
            [("Python", "Programming Languages"), ("SQL", "Programming Languages")],
            {"Python": ["datos"], "SQL": ["datos"]},
        )
    message = str(excinfo.value)
    assert "conflicto" in message
    assert "datos" in message
    assert "Python" in message and "SQL" in message
    with pytest.raises(taxonomy_module.TaxonomyError):
        taxonomy_module.build_taxonomy(
            "v1",
            [("Go", "Programming Languages")],
            {"Go": ["go"]},
            {"Go": ["Go"]},
        )
    for filename in ("taxonomy_v1.json", "skill_aliases_v1.json"):
        (tmp_path / filename).write_text(
            (CONFIG_DIR / filename).read_text(encoding="utf-8"), encoding="utf-8"
        )
    aliases = _read_json(CONFIG_DIR / "skill_aliases_v1.json")
    aliases["aliases"]["Python"] = ["aprendizaje automatico"]
    (tmp_path / "skill_aliases_v1.json").write_text(
        json.dumps(aliases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with pytest.raises(taxonomy_module.AliasConflictError):
        taxonomy_module.load_taxonomy(tmp_path, taxonomy_version="v1")
    real_aliases = _read_json(CONFIG_DIR / "skill_aliases_v1.json")
    case_sensitive = _read_json(CONFIG_DIR / "taxonomy_v1.json")
    assert taxonomy_module.find_alias_conflicts(
        [item["name"] for item in case_sensitive["skills"]],
        real_aliases["aliases"],
        real_aliases["case_sensitive"],
    ) == {}


def test_taxonomy_loader_rejects_duplicate_keys_and_unnormalized_aliases(tmp_path):
    for filename in ("taxonomy_v1.json", "skill_aliases_v1.json"):
        (tmp_path / filename).write_text(
            (CONFIG_DIR / filename).read_text(encoding="utf-8"), encoding="utf-8"
        )
    aliases_path = tmp_path / "skill_aliases_v1.json"
    original = aliases_path.read_text(encoding="utf-8")
    duplicate = original.replace('"aliases": {', '"aliases": {"Python": ["x"],', 1)
    aliases_path.write_text(duplicate, encoding="utf-8")
    with pytest.raises(taxonomy_module.TaxonomyError) as excinfo:
        taxonomy_module.load_taxonomy(tmp_path, taxonomy_version="v1")
    assert "duplicada" in str(excinfo.value)
    payload = _read_json(CONFIG_DIR / "skill_aliases_v1.json")
    payload["aliases"]["Python"] = ["Gestión"]
    aliases_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with pytest.raises(taxonomy_module.TaxonomyError) as excinfo:
        taxonomy_module.load_taxonomy(tmp_path, taxonomy_version="v1")
    assert "no normalizado" in str(excinfo.value)
    with pytest.raises(taxonomy_module.TaxonomyError):
        taxonomy_module.load_taxonomy(tmp_path / "missing_dir")


def test_taxonomy_normalization_preserves_symbols_accents_and_spaces():
    normalize = taxonomy_module.normalize_text
    assert normalize("  C++  ") == "c++"
    assert normalize("C#") == "c#"
    assert normalize("Node.js") == "node.js"
    assert normalize(".NET") == ".net"
    assert normalize("CI/CD") == "ci/cd"
    assert normalize("Machine   Learning") == "machine learning"
    assert normalize("Gestión\tde\nProyectos") == "gestion de proyectos"
    assert normalize("INGLÉS") == "ingles"
    assert normalize("ÁÉÍÓÚÜÑ") == "aeiouun"
    assert normalize("Español") == "espanol"
    assert normalize("  ") == ""
    normalized, starts, ends = taxonomy_module.normalize_with_offsets(
        "  Gestión   de  Proyectos\nC++"
    )
    assert normalized == "gestion de proyectos c++"
    assert len(starts) == len(ends) == len(normalized)
    for index, char in enumerate(normalized):
        if char != " ":
            assert index >= 0 and starts[index] < ends[index]
    cstart = normalized.index("c++")
    assert "  Gestión   de  Proyectos\nC++"[starts[cstart]:ends[cstart + 2]] == "C++"
    gstart = normalized.index("gestion")
    assert "  Gestión   de  Proyectos\nC++"[starts[gstart]:ends[gstart + 6]] == "Gestión"


def test_taxonomy_lookup_es_en_aliases_and_case_sensitive_tokens(tax):
    cases = {
        "python": "Python",
        "PYTHON": "Python",
        "lenguaje python": "Python",
        "python3": "Python",
        "sql": "SQL",
        "lenguaje sql": "SQL",
        "javascript": "JavaScript",
        "js": "JavaScript",
        "ecmascript": "JavaScript",
        "typescript": "TypeScript",
        "ts": "TypeScript",
        "c sharp": "C#",
        "csharp": "C#",
        "cpp": "C++",
        "golang": "Go",
        "go language": "Go",
        "r language": "R",
        "programación en r": "R",
        "amazon web services": "AWS",
        "azure": "Azure",
        "google cloud platform": "Google Cloud",
        "gcp": "GCP",
        "powerbi": "Power BI",
        "power bi desktop": "Power BI",
        "machine learning": "Machine Learning",
        "aprendizaje automático": "Machine Learning",
        "deep learning": "Deep Learning",
        "aprendizaje profundo": "Deep Learning",
        "nlp": "NLP",
        "procesamiento de lenguaje natural": "NLP",
        "llm": "LLM",
        "modelos de lenguaje": "LLM",
        "nodejs": "Node.js",
        "react-native": "React Native",
        "k8s": "Kubernetes",
        "apis rest": "REST APIs",
        "ci / cd": "CI/CD",
        "continuous integration": "CI/CD",
        "observabilidad": "Observability",
        "google bigquery": "BigQuery",
        "gestion de proyectos": "Project Management",
        "project management": "Project Management",
        "trabajo en equipo": "Teamwork",
        "resolución de problemas": "Problem Solving",
        "habilidades de comunicación": "Communication",
        "gestión de stakeholders": "Stakeholder Management",
        "microservicios": "Microservices",
        "estadísticas": "Statistics",
        "ciencia de datos": "Data Science",
        "data analysis expressions": "DAX",
        "inglés": "English",
        "english": "English",
        "español": "Spanish",
        "castellano": "Spanish",
        "spanish": "Spanish",
        "francés": "French",
        "french": "French",
        "alemán": "German",
        "neerlandés": "Dutch",
    }
    for alias, expected in cases.items():
        assert tax.lookup(alias) == expected, (alias, tax.lookup(alias), expected)
    assert tax.lookup("no existe") is None
    assert tax.lookup("") is None
    assert tax.lookup("rest") is None
    assert tax.is_case_sensitive("go") is True
    assert tax.is_case_sensitive("GO") is True
    assert tax.is_case_sensitive("Go") is True
    assert tax.is_case_sensitive("golang") is False
    assert tax.is_case_sensitive("r") is True
    assert tax.is_case_sensitive("r language") is False
    assert tax.lookup("Go") == "Go"
    assert tax.lookup("go") == "Go"
    assert tax.lookup("R") == "R"
    assert tax.lookup("r") == "R"


def test_extraction_still_redacts_real_phones_and_ignores_job_id_exemption():
    # The field_value_exemptions of the contract scanner never exempt CV text:
    # extract.redact_pii still replaces 9-digit phone-like runs with [PHONE].
    assert extract.redact_pii("Telefono de contacto 600123123.") == (
        "Telefono de contacto [PHONE]."
    )
    assert extract.redact_pii("job_id 123456789") == "job_id [PHONE]"
    assert extract.redact_pii("+34 600 111 222") == "[PHONE]"
    assert extract.redact_pii("123 456 789") == "[PHONE]"
    assert extract.redact_pii("ana@example.invalid") == "[EMAIL]"
    redacted = extract.redact_pii("Experiencia con Python. Telefono 600123123.")
    result = extract.extract_cv(redacted)
    assert [skill.skill for skill in result.skills] == ["Python"]
    assert "600123123" not in json.dumps(result.to_dict())


# --- Extraction fixtures ---------------------------------------------------
def test_extraction_es_cv_language_skills_and_unknown_rate(tax):
    text = _read_fixture("synthetic_cv_es.txt")
    result = extract.extract_cv(text, taxonomy=tax)
    assert result.language == "es"
    assert result.taxonomy_version == "v1"
    assert result.unknown_rate == 0.0
    assert result.unknown_count == 0
    assert result.candidate_count > 0
    assert len(result.skills) == len(set(result.skill_names))
    expected = {
        "Data Engineering",
        "Python",
        "SQL",
        "Power BI",
        "Machine Learning",
        "Deep Learning",
        "Data Analysis",
        "ETL",
        "ELT",
        "Databricks",
        "Spark",
        "Airflow",
        "Statistics",
        "Tableau",
        "Excel",
        "PyTorch",
        "TensorFlow",
        "Project Management",
        "Agile",
        "Scrum",
        "Leadership",
        "Communication",
        "Teamwork",
        "Problem Solving",
        "Linux",
        "Docker",
        "CI/CD",
        "GitLab",
        "Data Science",
        "English",
        "Spanish",
        "French",
    }
    assert expected.issubset(set(result.skill_names))
    by_name = {item.skill: item for item in result.skills}
    assert by_name["Python"].mentions == 2
    assert by_name["SQL"].mentions == 2
    assert by_name["CI/CD"].mentions >= 2
    assert by_name["Data Engineering"].matched_text == "Ingeniería de datos"
    assert by_name["Project Management"].matched_text == "gestión de proyectos"
    assert by_name["English"].matched_text == "Inglés"
    assert by_name["Spanish"].matched_text == "español"


def test_extraction_en_cv_language_skills_and_unknown_rate(tax):
    text = _read_fixture("synthetic_cv_en.txt")
    result = extract.extract_cv(text, taxonomy=tax)
    assert result.language == "en"
    assert result.unknown_rate == 0.0
    assert result.unknown_count == 0
    assert result.candidate_count > 0
    expected = {
        "Python",
        "SQL",
        "Power BI",
        "Machine Learning",
        "Deep Learning",
        "Data Analysis",
        "ETL",
        "ELT",
        "Databricks",
        "Spark",
        "Airflow",
        "Tableau",
        "Excel",
        "PyTorch",
        "TensorFlow",
        "Agile",
        "Scrum",
        "Leadership",
        "Communication",
        "Teamwork",
        "Problem Solving",
        "Linux",
        "Docker",
        "CI/CD",
        "GitLab",
        "Statistics",
        "Data Science",
        "English",
        "Spanish",
        "French",
    }
    assert expected.issubset(set(result.skill_names))
    by_name = {item.skill: item for item in result.skills}
    assert by_name["Python"].mentions == 2
    assert by_name["CI/CD"].mentions >= 2
    assert by_name["Data Science"].matched_text == "Data Science"
    assert by_name["Teamwork"].matched_text == "teamwork"


def test_extraction_ood_tokens_raise_unknown_rate(tax):
    text = _read_fixture("synthetic_cv_ood.txt")
    result = extract.extract_cv(text, taxonomy=tax)
    assert result.language == "es"
    assert result.skill_names == ("Python", "SQL")
    assert result.candidate_count == 5
    assert result.unknown_count == 3
    assert result.unknown_rate == pytest.approx(3 / 5)
    probe = extract.extract_cv("Experiencia en Python, SQL y COBOL.", taxonomy=tax)
    assert probe.skill_names == ("Python", "SQL")
    assert probe.candidate_count == 3
    assert probe.unknown_count == 1
    assert probe.unknown_rate == pytest.approx(1 / 3)
    assert probe.unknown_rate > 0.0


def test_extraction_no_signal_unknown_rate_zero_without_candidates(tax):
    text = _read_fixture("synthetic_cv_no_signal.txt")
    result = extract.extract_cv(text, taxonomy=tax)
    assert result.skills == ()
    assert result.language == "es"
    assert result.candidate_count == 0
    assert result.unknown_count == 0
    assert result.unknown_rate == 0.0
    for plain in ("hola mundo", "", "texto en minúsculas sin tecnología"):
        probe = extract.extract_cv(plain, taxonomy=tax)
        assert probe.skills == ()
        if plain in ("", "hola mundo"):
            assert probe.candidate_count == 0
            assert probe.unknown_count == 0
            assert probe.unknown_rate == 0.0


def test_extraction_unknown_rate_dedupes_unique_tokens_and_ignores_stopwords(tax):
    probe = extract.extract_cv("Python, SQL y COBOL y COBOL.", taxonomy=tax)
    assert probe.candidate_count == 3
    assert probe.unknown_count == 1
    assert probe.unknown_rate == pytest.approx(1 / 3)
    plain = extract.extract_cv("Python SQL 2024 5 años CV SKILLS", taxonomy=tax)
    assert plain.skill_names == ("Python", "SQL")
    assert plain.candidate_count == 2
    assert plain.unknown_count == 0
    assert plain.unknown_rate == 0.0
    single = extract.extract_cv("x y z", taxonomy=tax)
    assert single.candidate_count == 0
    assert single.unknown_rate == 0.0


def test_extraction_language_detection_es_en_tie_and_override(tax):
    assert extract.detect_language(_read_fixture("synthetic_cv_es.txt")) == "es"
    assert extract.detect_language(_read_fixture("synthetic_cv_en.txt")) == "en"
    assert extract.detect_language("de and") is None
    assert extract.detect_language("Python SQL") is None
    assert extract.detect_language("") is None
    assert extract.detect_language("¿Qué tal?") == "es"
    assert extract.detect_language("the and with of") == "en"
    assert extract.detect_language("Experiencia en gestión de proyectos") == "es"
    text = _read_fixture("synthetic_cv_es.txt")
    overridden = extract.extract_cv(text, taxonomy=tax, language="en")
    assert overridden.language == "en"
    overridden_en = extract.extract_cv("Python", taxonomy=tax, language="es")
    assert overridden_en.language == "es"
    with pytest.raises(ValueError):
        extract.extract_cv(text, taxonomy=tax, language="fr")
    with pytest.raises(TypeError):
        extract.extract_cv(None, taxonomy=tax)
    with pytest.raises(TypeError):
        extract.extract_cv(text, taxonomy=object())


def test_extraction_alias_variants_accents_case_spacing_and_plurals(tax):
    cases = [
        ("Gestión de proyectos", ("Project Management",)),
        ("gestión   de   proyectos", ("Project Management",)),
        ("GESTIÓN DE PROYECTOS", ("Project Management",)),
        ("gestion de proyecto", ("Project Management",)),
        ("Habilidades de comunicación y comunicación efectiva", ("Communication",)),
        ("trabajo en equipo y colaboración en equipo", ("Teamwork",)),
        ("JavaScript, JS y ECMAScript", ("JavaScript",)),
        ("TypeScript y TS", ("TypeScript",)),
        ("Node.js, nodejs y node js", ("Node.js",)),
        ("Power BI y PowerBI y Power-BI", ("Power BI",)),
        ("gestión de stakeholders", ("Stakeholder Management",)),
        ("análisis de datos y estadísticas", ("Data Analysis", "Statistics")),
        ("microservicios y microservicio", ("Microservices",)),
        ("inglés, español y castellano", ("English", "Spanish")),
        ("procesamiento del lenguaje natural", ("NLP",)),
        ("aprendizaje profundo", ("Deep Learning",)),
        ("machine-learning", ("Machine Learning",)),
        ("data analysis expressions", ("DAX",)),
        (".NET, dotnet y ASP.NET", (".NET", "ASP.NET")),
        ("C++ y CPP", ("C++",)),
        ("C sharp y C#", ("C#",)),
        ("CI / CD y ci-cd", ("CI/CD",)),
        ("amazon web services", ("AWS",)),
        ("k8s", ("Kubernetes",)),
        ("apis rest", ("REST APIs",)),
        ("estadística", ("Statistics",)),
        ("ciencias de datos", ("Data Science",)),
    ]
    for text, expected in cases:
        assert _skill_names(text, tax) == expected, (text, _skill_names(text, tax))
    multi = extract.extract_cv(
        "Habilidades de comunicación y comunicación efectiva", taxonomy=tax
    )
    assert multi.skills[0].mentions == 2
    repeated = extract.extract_cv("JavaScript, JS y ECMAScript", taxonomy=tax)
    assert repeated.skills[0].mentions == 3
    quoted = extract.extract_cv("'gestión' y (proyectos) no bastan", taxonomy=tax)
    assert quoted.skill_names == ()
    phrase = extract.extract_cv("gestión de proyectos", taxonomy=tax)
    assert phrase.skills[0].normalized == "gestion de proyectos"


def test_extraction_false_positives_ambiguous_tokens_are_blocked(tax):
    assert _skill_names("JavaScript", tax) == ("JavaScript",)
    assert "Java" not in _skill_names("JavaScript", tax)
    assert _skill_names("React", tax) == ("React",)
    assert "R" not in _skill_names("React", tax)
    assert _skill_names("React Native", tax) == ("React Native",)
    assert "React" not in _skill_names("React Native", tax)
    assert "R" not in _skill_names("React Native", tax)
    assert _skill_names("React Native y React", tax) == ("React Native", "React")
    assert _skill_names("Google", tax) == ()
    assert _skill_names("Google Cloud", tax) == ("Google Cloud",)
    assert "Go" not in _skill_names("Google Cloud", tax)
    assert _skill_names("R&D", tax) == ()
    assert _skill_names("R & D", tax) == ()
    assert _skill_names("I+D", tax) == ()
    assert _skill_names("R, Python", tax) == ("R", "Python")
    assert _skill_names("I go to work", tax) == ()
    assert _skill_names("Go, Python", tax) == ("Go", "Python")
    assert _skill_names("r y python", tax) == ("Python",)
    assert _skill_names("R y Python", tax) == ("R", "Python")
    assert _skill_names("Excelente comunicación", tax) == ("Communication",)
    assert "Excel" not in _skill_names("Excelente comunicación", tax)
    assert _skill_names("Microsoft Excel", tax) == ("Excel",)
    assert _skill_names("C++ y CI/CD", tax) == ("C++", "CI/CD")
    assert "C" not in _skill_names("C++ y CI/CD", tax)
    assert _skill_names("CI y CD", tax) == ()
    assert "C" not in tax.skill_names
    assert _skill_names("C# y C++", tax) == ("C#", "C++")
    assert _skill_names("lenguaje C", tax) == ()
    assert _skill_names("Machine Learning", tax) == ("Machine Learning",)
    assert "SQL" not in _skill_names("NoSQL", tax)
    assert "SQL" not in _skill_names("MySQL", tax)
    assert "SQL" not in _skill_names("PostgreSQL", tax)
    assert _skill_names("the rest of the team", tax) == ()
    assert _skill_names("React.js", tax) == ("React",)
    assert _skill_names("Vue.js", tax) == ("Vue.js",)
    assert _skill_names("Next.js", tax) == ("Next.js",)
    assert _skill_names("C# developer", tax) == ("C#",)
    assert _skill_names("C++17", tax) == ("C++",)


def test_extraction_case_sensitive_go_r_boundaries_in_original(tax):
    assert _skill_names("Go", tax) == ("Go",)
    assert _skill_names("Go.", tax) == ("Go",)
    assert _skill_names("(Go)", tax) == ("Go",)
    assert _skill_names("Go, Python", tax) == ("Go", "Python")
    assert _skill_names("Golang y go language", tax) == ("Go",)
    assert extract.extract_cv("Golang y go language", taxonomy=tax).skills[0].mentions == 2
    assert _skill_names("Google, go, GONE, Golang", tax) == ("Go",)
    assert _skill_names("R, R y Python", tax) == ("R", "Python")
    assert extract.extract_cv("R, R y Python", taxonomy=tax).skills[0].mentions == 2
    assert _skill_names("R&D, R & D y r language", tax) == ("R",)
    assert _skill_names("programación en R", tax) == ("R",)
    assert _skill_names("go", tax) == ()
    assert _skill_names("r", tax) == ()
    assert _skill_names("Golang", tax) == ("Go",)


# --- Evidence --------------------------------------------------------------
def test_extraction_evidence_spans_are_exact_over_original_text(tax):
    texts = [
        _read_fixture("synthetic_cv_es.txt"),
        _read_fixture("synthetic_cv_en.txt"),
        _read_fixture("synthetic_cv_ood.txt"),
        "Experiencia en gestión de proyectos y Machine\nLearning.",
    ]
    for text in texts:
        result = extract.extract_cv(text, taxonomy=tax)
        for item in result.skills:
            assert isinstance(item.start, int) and isinstance(item.end, int)
            assert 0 <= item.start < item.end <= len(text)
            assert text[item.start:item.end] == item.matched_text
            assert item.evidence == {
                "start": item.start,
                "end": item.end,
                "snippet_redacted": item.snippet_redacted,
            }
            assert set(item.evidence) == {"start", "end", "snippet_redacted"}
            assert isinstance(item.snippet_redacted, str)
            assert item.snippet_redacted
            assert len(item.snippet_redacted) <= 120
            assert "\n" not in item.snippet_redacted
            assert "\r" not in item.snippet_redacted
            assert taxonomy_module.normalize_text(item.matched_text) == item.normalized
            assert "@" not in item.snippet_redacted
            assert "http://" not in item.snippet_redacted
            assert "https://" not in item.snippet_redacted
            assert "00000000A" not in item.snippet_redacted
    multilingual = extract.extract_cv(
        "Experiencia en gestión de proyectos y Machine\nLearning.", taxonomy=tax
    )
    by_name = {item.skill: item for item in multilingual.skills}
    assert by_name["Project Management"].matched_text == "gestión de proyectos"
    assert by_name["Machine Learning"].matched_text == "Machine\nLearning"
    assert by_name["Machine Learning"].snippet_redacted == (
        "Experiencia en gestión de proyectos y Machine Learning."
    )


def test_extraction_evidence_redacts_pii_near_matches_in_snippets(tax):
    text = (
        "Email: ana@example.invalid. Experiencia en Python (contacto "
        "ana@example.invalid, teléfono 000 000 000), perfil "
        "https://example.invalid/u y DNI 00000000A."
    )
    result = extract.extract_cv(text, taxonomy=tax)
    assert result.skill_names == ("Python",)
    python = result.skills[0]
    assert text[python.start:python.end] == "Python"
    assert python.evidence["start"] == text.index("Python")
    assert len(python.snippet_redacted) <= 120
    for raw in (
        "ana@example.invalid",
        "000 000 000",
        "https://example.invalid/u",
        "00000000A",
    ):
        assert raw not in python.snippet_redacted
    assert "[EMAIL]" in python.snippet_redacted
    assert "[PHONE]" in python.snippet_redacted
    assert "[URL]" in python.snippet_redacted
    assert "[ID]" in python.snippet_redacted
    assert python.snippet_redacted.count("[") == python.snippet_redacted.count("]")
    glued = extract.extract_cv("Python(ana@example.invalid)", taxonomy=tax)
    assert glued.skill_names == ("Python",)
    assert glued.skills[0].snippet_redacted == "Python([EMAIL])"
    assert "ana@example.invalid" not in glued.skills[0].snippet_redacted
    inside_email = extract.extract_cv(
        "Contacto: ana.python@example.invalid", taxonomy=tax
    )
    assert inside_email.skill_names == ()
    inside_url = extract.extract_cv(
        "Perfil: https://example.invalid/python", taxonomy=tax
    )
    assert inside_url.skill_names == ()


def test_extraction_evidence_snippet_respects_length_on_long_lines(tax):
    prefix = " ".join(["contexto"] * 25)
    suffix = " ".join(["detalle"] * 25)
    text = prefix + " Python " + suffix
    result = extract.extract_cv(text, taxonomy=tax)
    assert result.skill_names == ("Python",)
    snippet = result.skills[0].snippet_redacted
    assert "Python" in snippet
    assert len(snippet) <= 120
    assert "\n" not in snippet
    assert snippet == " ".join(snippet.split())
    with_pii = " ".join(["contexto"] * 10) + " ana@example.invalid Python " + " ".join(
        ["detalle"] * 10
    )
    redacted = extract.extract_cv(with_pii, taxonomy=tax)
    assert redacted.skill_names == ("Python",)
    assert "ana@example.invalid" not in redacted.skills[0].snippet_redacted
    assert "[EMAIL]" in redacted.skills[0].snippet_redacted
    assert len(redacted.skills[0].snippet_redacted) <= 120
    assert redacted.skills[0].snippet_redacted.count("[") == redacted.skills[0].snippet_redacted.count("]")


def test_extraction_evidence_redact_pii_patterns_and_preserves_technical_text(tax):
    redact = extract.redact_pii
    assert redact("Contacto: ana@example.invalid.") == "Contacto: [EMAIL]."
    assert redact("Web: https://example.invalid/a.") == "Web: [URL]."
    assert redact("Web: http://example.invalid") == "Web: [URL]"
    assert redact("Web: www.example.invalid/x") == "Web: [URL]"
    assert redact("Perfil: linkedin.com/in/demo") == "Perfil: [URL]"
    assert redact("Repo: github.com/example/demo") == "Repo: [URL]"
    assert redact("Tel: +34 600 000 000.") == "Tel: [PHONE]."
    assert redact("Tel: +34600123123") == "Tel: [PHONE]"
    assert redact("Tel: 000 000 000") == "Tel: [PHONE]"
    assert redact("Tel: 600123123") == "Tel: [PHONE]"
    assert redact("DNI: 00000000A") == "DNI: [ID]"
    assert redact("NIE: X0000000A") == "NIE: [ID]"
    assert redact("SSN: 000-00-0000") == "SSN: [ID]"
    assert redact("Pasaporte: AB1234567") == "Pasaporte: [ID]"
    preserved = (
        "Node.js C++ C# .NET CI/CD 2024-01-15 3.14 5 años 10:30 Python"
    )
    assert redact(preserved) == preserved
    sample = "ana@example.invalid +34 600 000 000 https://example.invalid/u 00000000A"
    once = redact(sample)
    assert once == "[EMAIL] [PHONE] [URL] [ID]"
    assert redact(sample) == once
    assert redact(once) == once
    assert redact("") == ""


def test_extraction_dedup_primary_evidence_mentions_and_order(tax):
    text = "SQL y Python. Luego python otra vez. Después SQL."
    result = extract.extract_cv(text, taxonomy=tax)
    assert result.skill_names == ("SQL", "Python")
    by_name = {item.skill: item for item in result.skills}
    assert by_name["SQL"].mentions == 2
    assert by_name["Python"].mentions == 2
    assert by_name["SQL"].start == text.index("SQL")
    assert by_name["Python"].start == text.index("Python")
    assert by_name["Python"].matched_text == "Python"
    assert by_name["Python"].normalized == "python"
    positions = [item.start for item in result.skills]
    assert positions == sorted(positions)
    lower = extract.extract_cv("python y sql", taxonomy=tax)
    assert lower.skill_names == ("Python", "SQL")
    assert [item.matched_text for item in lower.skills] == ["python", "sql"]


def test_extraction_evidence_handles_accents_punctuation_and_multiline(tax):
    text = "(C++), .NET y CI/CD; 'gestión\nde proyectos' y Machine\nLearning."
    result = extract.extract_cv(text, taxonomy=tax)
    assert set(result.skill_names) == {
        "C++",
        ".NET",
        "CI/CD",
        "Project Management",
        "Machine Learning",
    }
    for item in result.skills:
        assert text[item.start:item.end] == item.matched_text
        assert "\n" not in item.snippet_redacted
        assert len(item.snippet_redacted) <= 120
    by_name = {item.skill: item for item in result.skills}
    assert by_name["Project Management"].matched_text == "gestión\nde proyectos"
    assert by_name["Machine Learning"].matched_text == "Machine\nLearning"
    assert by_name["C++"].matched_text == "C++"
    assert by_name[".NET"].matched_text == ".NET"
    assert by_name["CI/CD"].matched_text == "CI/CD"


def test_extraction_evidence_and_query_never_include_full_cv_or_pii(tax):
    text = _read_fixture("synthetic_cv_es.txt")
    result = extract.extract_cv(text, taxonomy=tax)
    query = result.to_cv_query()
    serialized = json.dumps(result.to_dict(), ensure_ascii=False)
    query_serialized = json.dumps(query, ensure_ascii=False)
    for raw in (
        "candidata@example.invalid",
        "000 000 000",
        "https://example.invalid/perfil",
        "00000000A",
    ):
        assert raw not in serialized
        assert raw not in query_serialized
    for item in result.skills:
        assert item.snippet_redacted != text
        assert len(item.snippet_redacted) <= 120
        assert len(item.snippet_redacted) < len(text)


# --- Contract integration and determinism --------------------------------
def test_extraction_to_cv_query_validates_closed_schema(tax):
    texts = [
        _read_fixture("synthetic_cv_es.txt"),
        _read_fixture("synthetic_cv_en.txt"),
        _read_fixture("synthetic_cv_ood.txt"),
        _read_fixture("synthetic_cv_no_signal.txt"),
        "Python y COBOL",
    ]
    for text in texts:
        result = extract.extract_cv(text, taxonomy=tax)
        query = result.to_cv_query()
        assert set(query) == {
            "language",
            "skills",
            "years_experience",
            "preferences",
            "taxonomy_version",
        }
        assert query["language"] == result.language
        assert query["language"] in ("es", "en", None)
        assert query["years_experience"] is None
        assert query["preferences"] is None
        assert query["taxonomy_version"] == "v1"
        for item in query["skills"]:
            assert set(item) == {"skill", "evidence"}
            assert set(item["evidence"]) == {"start", "end", "snippet_redacted"}
            assert item["skill"] in tax.skill_names
        assert schema.validate_cv_query(query) == []
        assert json.loads(json.dumps(query)) == query
    with_override = extract.extract_cv("Python y SQL", taxonomy=tax, language="en")
    assert schema.validate_cv_query(with_override.to_cv_query()) == []
    assert with_override.to_cv_query()["language"] == "en"


def test_extraction_determinism_repeated_calls_and_canonical_json(tax):
    for name in (
        "synthetic_cv_es.txt",
        "synthetic_cv_en.txt",
        "synthetic_cv_ood.txt",
        "synthetic_cv_no_signal.txt",
    ):
        text = _read_fixture(name)
        first = extract.extract_cv(text, taxonomy=tax)
        second = extract.extract_cv(text, taxonomy=tax)
        fresh = extract.extract_cv(
            text, taxonomy=taxonomy_module.load_taxonomy(CONFIG_DIR, taxonomy_version="v1")
        )
        assert first == second == fresh
        assert _canonical_json(first.to_dict()) == _canonical_json(second.to_dict())
        assert _canonical_json(first.to_cv_query()) == _canonical_json(second.to_cv_query())
        assert _canonical_json(first.to_dict()) == _canonical_json(fresh.to_dict())
        assert first.to_cv_query() == second.to_cv_query()
    default_first = extract.extract_cv(_read_fixture("synthetic_cv_es.txt"))
    default_second = extract.extract_cv(_read_fixture("synthetic_cv_es.txt"))
    assert default_first == default_second
    assert default_first.taxonomy_version == "v2"


def test_extraction_determinism_offline_no_disk_or_network_imports(tax, monkeypatch):
    allowed = {
        "taxonomy.py": {
            "__future__",
            "dataclasses",
            "functools",
            "json",
            "pathlib",
            "re",
            "typing",
            "unicodedata",
        },
        "extract.py": {
            "__future__",
            "dataclasses",
            "re",
            "typing",
            "cv_recommender",
        },
    }
    forbidden_fragments = (
        "socket",
        "urllib",
        "http",
        "requests",
        "httpx",
        "aiohttp",
        "openai",
        "anthropic",
        "mlflow",
        "pyspark",
        "ai_extraction",
        "subprocess",
    )
    for filename, modules in allowed.items():
        source = (PACKAGE_DIR / filename).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imported.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        assert imported <= modules, (filename, imported - modules)
        for fragment in forbidden_fragments:
            assert fragment not in imported
    text = _read_fixture("synthetic_cv_es.txt")
    expected = extract.extract_cv(text, taxonomy=tax)
    default_taxonomy = taxonomy_module.get_default_taxonomy()

    def _fail(*args, **kwargs):
        raise AssertionError("extraction must not touch disk or network")

    monkeypatch.setattr(builtins, "open", _fail)
    monkeypatch.setattr(Path, "read_text", _fail)
    monkeypatch.setattr(Path, "read_bytes", _fail)
    monkeypatch.setattr(socket, "socket", _fail)
    result = extract.extract_cv(text, taxonomy=tax)
    assert result == expected
    assert _canonical_json(result.to_dict()) == _canonical_json(expected.to_dict())
    assert default_taxonomy.taxonomy_version == "v2"
    assert extract.extract_cv(text, taxonomy=default_taxonomy).skill_names == expected.skill_names
    assert extract.extract_cv(text).skill_names == expected.skill_names
    assert extract.redact_pii("ana@example.invalid") == "[EMAIL]"
    assert extract.detect_language("Experiencia en Python y SQL") == "es"
