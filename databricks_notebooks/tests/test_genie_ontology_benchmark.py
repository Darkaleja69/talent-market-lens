"""Offline acceptance tests for the spec 016 benchmark (T-09).

Standard library + pytest only; no Spark, no network, no SQL warehouse.
The versioned benchmark must keep 15-20 bilingual ES/EN questions across the
five categories, at least half combining 2+ filters or cross-table joins,
the four mandatory RF-10 examples with their required dimensions, traceable
expected values against parity/export references, existing gold tables and
metric views, and privacy-safe content.
"""
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from genie_ontology import loader, model, validate  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_CONFIG = REPO_ROOT / "databricks_notebooks" / "genie_ontology"
QUESTIONS_PATH = REAL_CONFIG / "benchmark" / "questions.json"
PARITY_PATH = REAL_CONFIG / "benchmark" / "parity.json"
GOLD_METADATA_PATH = (
    REPO_ROOT
    / "databricks_notebooks"
    / "catalog_metadata"
    / "metadata"
    / "gold.json"
)
FORBIDDEN_TOKEN = "description" + "_clean"


def _read_questions():
    return loader.load_json(QUESTIONS_PATH, "preguntas del benchmark")


def _read_parity():
    return loader.load_json(PARITY_PATH, "referencia de paridad")


def _questions():
    payload = _read_questions()
    return payload["questions"]


def _filter_dimensions(question):
    return {item["dimension"] for item in question["filters"]}


def _question_dimensions(question):
    return _filter_dimensions(question) | set(question.get("group_by", []))


def _is_complex(question):
    return (
        len(question["filters"]) >= 2
        or len(question["joins"]) >= 1
        or len(question["tables"]) >= 2
    )


def _declared_reference_sets():
    dimensions = set()
    joined_tables = set()
    views_dir = REAL_CONFIG / "metric_views"
    for path in sorted(views_dir.glob("*.json")):
        view = json.loads(path.read_text(encoding="utf-8"))
        dimensions.update(item["name"] for item in view["dimensions"])
        join_tables = {
            join["source"]["table"] for join in view.get("joins", [])
        }
        if join_tables:
            joined_tables.update(join_tables)
            joined_tables.add(view["source"]["table"])
    return dimensions, joined_tables


def _gold_tables():
    payload = json.loads(GOLD_METADATA_PATH.read_text(encoding="utf-8"))
    return set(payload["tables"])


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_scalar(value):
    return (
        isinstance(value, bool)
        or _is_number(value)
        or (isinstance(value, str) and bool(value.strip()))
    )


def _is_expected_value(value):
    return _is_number(value) or (isinstance(value, str) and bool(value.strip()))


def test_benchmark_structure_count_and_required_fields():
    payload = _read_questions()
    assert payload["schema_version"] == model.SCHEMA_VERSION
    questions = payload["questions"]
    assert isinstance(questions, list)
    assert model.BENCHMARK_MIN_QUESTIONS <= len(questions) <= model.BENCHMARK_MAX_QUESTIONS
    assert 15 <= len(questions) <= 20
    seen_ids = set()
    for question in questions:
        assert set(question) <= model.BENCHMARK_QUESTION_ALLOWED_FIELDS
        assert model.BENCHMARK_QUESTION_REQUIRED_FIELDS <= set(question)
        qid = question["id"]
        assert qid not in seen_ids
        seen_ids.add(qid)
        assert model.SLUG_PATTERN.match(qid)
        assert question["category"] in model.BENCHMARK_CATEGORIES
        wording = question["question"]
        assert set(wording) == model.BENCHMARK_QUESTION_FIELDS
        for language in ("es", "en"):
            assert isinstance(wording[language], str)
            assert wording[language].strip()
        assert wording["es"].strip() != wording["en"].strip()
        assert isinstance(question["filters"], list)
        for filter_spec in question["filters"]:
            assert set(filter_spec) == model.BENCHMARK_FILTER_REQUIRED_FIELDS
            assert model.NAME_PATTERN.match(filter_spec["dimension"])
            assert filter_spec["operator"] in model.BENCHMARK_FILTER_OPERATORS
            value = filter_spec["value"]
            assert _is_scalar(value) or (
                isinstance(value, list) and bool(value) and all(_is_scalar(item) for item in value)
            )
        assert isinstance(question["tables"], list) and question["tables"]
        assert len(set(question["tables"])) == len(question["tables"])
        assert isinstance(question["joins"], list)
        assert len(set(question["joins"])) == len(question["joins"])
        assert set(question["joins"]) <= set(question["tables"])
        if "group_by" in question:
            assert isinstance(question["group_by"], list)
            assert len(set(question["group_by"])) == len(question["group_by"])
        expected = question["expected"]
        assert set(expected) == model.BENCHMARK_EXPECTED_REQUIRED_FIELDS
        assert _is_expected_value(expected["value"])
        assert isinstance(expected["unit"], str) and expected["unit"].strip()
        assert isinstance(expected["source"], str) and expected["source"].strip()
        assert _is_number(question["tolerance"]) and question["tolerance"] >= 0
        assert isinstance(question["owner"], str) and question["owner"].strip()
        assert question["status"] in model.BENCHMARK_STATUSES
        if "mandatory_example" in question:
            assert question["mandatory_example"] in model.REQUIRED_BENCHMARK_EXAMPLES
        for optional_text in ("reference", "notes"):
            if optional_text in question:
                assert isinstance(question[optional_text], str)
                assert 1 <= len(question[optional_text].strip()) <= 1000


def test_benchmark_covers_the_five_categories():
    questions = _questions()
    categories = {}
    for question in questions:
        categories[question["category"]] = categories.get(question["category"], 0) + 1
    assert set(categories) == set(model.BENCHMARK_CATEGORIES)
    assert all(count >= 1 for count in categories.values())
    assert sum(categories.values()) == len(questions)


def test_benchmark_is_bilingual_spanish_and_english():
    questions = _questions()
    for question in questions:
        es = question["question"]["es"].strip()
        en = question["question"]["en"].strip()
        assert es.endswith("?")
        assert "¿" in es
        assert en.endswith("?")
        assert "¿" not in en
        assert re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", es)
        assert re.search(r"[A-Za-z]", en)
        assert es != en


def test_benchmark_complex_questions_are_at_least_half():
    questions = _questions()
    complex_questions = [question for question in questions if _is_complex(question)]
    assert len(complex_questions) * 2 >= len(questions)
    assert len(complex_questions) >= 8
    assert any(
        len(question["filters"]) >= 2 and question["joins"]
        for question in complex_questions
    )
    report = validate.validate_directory(REAL_CONFIG, require_complete=True)
    assert report["ok"] is True, report["errors"]
    summary = report["summary"]
    assert summary["benchmark_questions"] == len(questions)
    assert summary["benchmark_complex"] == len(complex_questions)
    assert summary["benchmark_complex_pct"] >= 50.0


def test_benchmark_mandatory_rf10_examples_and_dimensions():
    questions = _questions()
    by_example = {}
    for question in questions:
        example = question.get("mandatory_example")
        if example:
            assert example not in by_example
            by_example[example] = question
    assert set(by_example) == set(model.REQUIRED_BENCHMARK_EXAMPLES)

    parity = _read_parity()
    reference_items = parity["reference_lists"]["rf10_mandatory_examples"]["items"]
    parity_by_example = {item["mandatory_example"]: item for item in reference_items}
    assert set(parity_by_example) == set(model.REQUIRED_BENCHMARK_EXAMPLES)

    for example in model.REQUIRED_BENCHMARK_EXAMPLES:
        question = by_example[example]
        dims = _question_dimensions(question)
        assert model.MANDATORY_EXAMPLE_DIMENSIONS[example] <= dims
        reference = parity_by_example[example]
        assert question["expected"]["value"] == reference["value"]
        assert question["expected"]["unit"] == reference["unit"]
        assert question["tolerance"] == reference["tolerance"]
        assert question["filters"] == reference["filters"]
        assert question["tables"] == reference["tables"]
        assert question["joins"] == reference.get("joins", [])
        assert question.get("group_by", []) == reference.get("group_by", [])
        assert question["expected"]["source"] == reference["parity_kpi_ref"]


def test_benchmark_expected_sources_are_traceable():
    questions = _questions()
    parity = _read_parity()
    assert parity["data_date"] == "2026-12-16"
    kpis = {kpi["id"]: kpi for kpi in parity["kpis"]}
    for question in questions:
        expected = question["expected"]
        source = expected["source"]
        assert "reference" in question and question["reference"].strip()
        if source.startswith("parity.json#"):
            kpi_id = source.split("#", 1)[1]
            assert kpi_id in kpis
            kpi = kpis[kpi_id]
            assert expected["value"] == kpi["value"]
            assert expected["unit"] == kpi["unit"]
            assert question["tolerance"] == kpi["tolerance"]
        else:
            assert source.startswith("gold/pbi_export_2026-12-16#")
            assert "SELECT" in question["reference"]


def test_benchmark_references_existing_gold_tables_and_metric_views():
    questions = _questions()
    declared_dimensions, declared_joined = _declared_reference_sets()
    inventory = _gold_tables()
    for question in questions:
        assert _filter_dimensions(question) <= declared_dimensions
        assert set(question.get("group_by", [])) <= declared_dimensions
        assert set(question["tables"]) <= inventory
        assert set(question["joins"]) <= declared_joined
        assert set(question["joins"]) <= set(question["tables"])

    report = validate.validate_directory(REAL_CONFIG, require_complete=True)
    assert report["ok"] is True, report["errors"]
    assert report["errors"] == []
    assert report["warnings"] == []
    summary = report["summary"]
    assert summary["sections_missing"] == []
    assert summary["benchmark_questions"] == len(questions)
    assert set(summary["benchmark_categories"]) == set(model.BENCHMARK_CATEGORIES)
    assert set(summary["benchmark_mandatory_examples"]) == set(
        model.REQUIRED_BENCHMARK_EXAMPLES
    )


def test_benchmark_questions_are_green_after_prod_run():
    questions = _questions()
    statuses = {question["status"] for question in questions}
    assert statuses <= {"green", "approved_deviation"}
    assert "pending" not in statuses
    assert "failed" not in statuses
    report = validate.validate_directory(REAL_CONFIG, require_complete=True)
    assert report["ok"] is True, report["errors"]
    summary_statuses = report["summary"]["benchmark_statuses"]
    assert summary_statuses.get("pending", 0) == 0
    assert summary_statuses.get("failed", 0) == 0


def test_benchmark_privacy_has_no_secrets_pii_or_forbidden_column():
    payload = _read_questions()
    errors = []
    validate.check_privacy({model.BENCHMARK_QUESTIONS_FILE: payload}, errors)
    assert errors == []
    raw = QUESTIONS_PATH.read_text(encoding="utf-8")
    assert FORBIDDEN_TOKEN not in raw.lower()
    assert not re.search(
        r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", raw
    )
    assert not re.search(r"\b[0-9a-fA-F]{32,}\b", raw)
