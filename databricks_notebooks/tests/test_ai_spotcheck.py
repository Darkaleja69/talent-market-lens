"""Tests for the T-02b spot-check selector and HTML viewer.

Pure tests: synthetic descriptions and labels, no network and no Spark. The
generated HTML is checked for escaping, card/block structure and review JSON.
"""
import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import spotcheck  # noqa: E402
from _ai_fixtures import valid_extraction  # noqa: E402

_EN_SHORT = "Data engineer with Python and SQL."
_ES_SHORT = "Ingeniero de datos con Python y SQL."
_EN_LONG = (
    "We are looking for a Senior Data Engineer with experience in data pipelines, "
    "machine learning and cloud platforms. The team builds data products and works "
    "with Python, SQL and Spark. "
) * 4
_ES_LONG = (
    "Buscamos un ingeniero de datos con experiencia en pipelines de datos, machine "
    "learning y plataformas cloud. El equipo construye productos de datos y trabaja "
    "con Python, SQL y Spark. "
) * 4


def _expected(salary=True, ai=True, evidence=None):
    expected = copy.deepcopy(valid_extraction())
    if not salary:
        expected["salary_mentioned"] = {
            "mentioned": False,
            "raw": None,
            "min": None,
            "max": None,
            "currency": None,
            "period": "unknown",
            "c": "high",
            "e": None,
            "r": "no amount",
        }
    if not ai:
        expected["ai_usage"] = {
            "uses": False,
            "type": "none",
            "c": "high",
            "e": "no AI tools",
            "r": None,
        }
    if evidence is not None:
        expected["skills"][0]["e"] = evidence
    return expected


def _row(
    sample_id,
    description,
    split="dev",
    salary=True,
    ai=True,
    evidence=None,
    source="LinkedIn",
    seniority="Senior",
):
    expected = _expected(salary=salary, ai=ai, evidence=evidence)
    expected["seniority"]["v"] = seniority
    return {
        "sample_id": sample_id,
        "split": split,
        "description_clean": description,
        "title": f"Title {sample_id}",
        "company_name": f"Company {sample_id}",
        "source": source,
        "labeler": "model:deepseek-v4-pro",
        "expected": expected,
    }


def _population(include_test=False):
    rows = []
    for language, description in (("en", _EN_SHORT), ("es", _ES_SHORT)):
        for length, text in (("short", description), ("long", _EN_LONG if language == "en" else _ES_LONG)):
            for salary in (True, False):
                for ai in (True, False):
                    index = len(rows)
                    source = "LinkedIn" if index < 8 else "Multi-site"
                    seniority = "Senior" if index % 2 == 0 else "Junior"
                    sample_id = f"{language}-{length}-{int(salary)}-{int(ai)}"
                    rows.append(
                        _row(
                            sample_id,
                            text,
                            salary=salary,
                            ai=ai,
                            source=source,
                            seniority=seniority,
                        )
                    )
    if include_test:
        rows.append(_row("test-1", _EN_LONG, split="test"))
        rows.append(_row("test-2", _ES_SHORT, split="test", salary=False, ai=False))
    return rows


def test_selection_is_deterministic_with_same_seed():
    rows = _population()
    first = spotcheck.select_spotcheck(rows, sample_size=12, seed=1234)
    second = spotcheck.select_spotcheck(rows, sample_size=12, seed=1234)
    assert [r["sample_id"] for r in first["selected"]] == [
        r["sample_id"] for r in second["selected"]
    ]
    assert first["features"] == second["features"]


def test_selection_covers_all_available_levels():
    result = spotcheck.select_spotcheck(_population(), sample_size=12, seed=20261213)
    assert len(result["selected"]) == 12
    features = list(result["features"].values())
    assert {feature["language"] for feature in features} == {"en", "es"}
    assert {feature["length"] for feature in features} == {"short", "long"}
    assert {feature["salary"] for feature in features} == {"salary", "no_salary"}
    assert {feature["ai"] for feature in features} == {"ai", "no_ai"}
    assert {feature["source"] for feature in features} == {"LinkedIn", "Multi-site"}
    assert len({feature["seniority"] for feature in features}) >= 2
    assert all(level.startswith("seniority=") for level in result["missing_levels"])
    assert result["uncovered_levels"] == []


def test_selection_covers_multi_site_and_distinct_seniority():
    result = spotcheck.select_spotcheck(_population(), sample_size=12, seed=99)
    features = list(result["features"].values())
    sources = {feature["source"] for feature in features}
    seniorities = {feature["seniority"] for feature in features}
    assert "Multi-site" in sources
    assert len(seniorities) >= 2
    assert all(
        row["split"] == "dev" for row in result["selected"]
    )


def test_selection_never_uses_test_split():
    result = spotcheck.select_spotcheck(
        _population(include_test=True), sample_size=12, seed=7
    )
    assert {row["split"] for row in result["selected"]} == {"dev"}
    assert all(not str(row["sample_id"]).startswith("test-") for row in result["selected"])


def test_fewer_rows_than_sample_returns_available_and_warns():
    rows = _population()[:3]
    result = spotcheck.select_spotcheck(rows, sample_size=12, seed=7)
    assert len(result["selected"]) == 3
    assert any("Solo hay 3" in note for note in result["notes"])


def test_missing_levels_are_documented():
    rows = [_row("only", _EN_SHORT, salary=False, ai=False)]
    result = spotcheck.select_spotcheck(rows, sample_size=12, seed=7)
    assert len(result["selected"]) == 1
    assert any("Niveles ausentes" in note for note in result["notes"])
    missing = set(result["missing_levels"])
    assert {"language=es", "length=long", "salary=salary", "ai=ai"} <= missing


def test_html_escapes_user_text_and_contains_blocks_and_evidence():
    description = (
        "We need <script>alert(1)</script> & data. Python is required."
    )
    row = _row(
        "x<&>",
        description,
        evidence="<script>",
    )
    html = spotcheck.render_html([row], notes=["nota <b>"], seed=1, sample_size=1)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "alert(1)" in html
    assert "&lt;/script&gt;" in html
    assert "x&lt;&amp;&gt;" in html
    assert "&amp;" in html
    assert "<mark>" in html
    assert "Python" in html
    assert "Title x&lt;&amp;&gt;" in html
    assert "nota &lt;b&gt;" in html
    assert "http" not in html.lower()
    for field, _ in spotcheck.BLOCKS:
        assert f'data-field="{field}"' in html
    assert 'id="copy"' in html
    assert 'id="download"' in html


def test_highlight_spans_matches_case_accents_and_overlaps():
    description = "Buscamos experiencia con PYTHON y python avanzado."
    spans = spotcheck.highlight_spans(description, ["Python", "python avanzado"])
    assert spans
    marked = "".join(description[start:end] for start, end in spans)
    assert "PYTHON" in marked
    assert "python avanzado" in marked


def test_salary_block_shows_confidence():
    row = _row("salary", _EN_SHORT, salary=True)
    row["expected"]["salary_mentioned"]["c"] = "low"
    html = spotcheck.render_html([row], notes=(), seed=1, sample_size=1)
    salary_html = html.split('data-field="salary_mentioned"', 1)[1].split(
        "</article>", 1
    )[0]
    assert "confianza low" in salary_html


def test_review_json_is_well_formed():
    text = spotcheck.review_json(
        [
            {"sample_id": "a", "field": "skills", "status": "OK", "note": "  fine  "},
            {"sample_id": "a", "field": "salary_mentioned", "status": "Revisar", "note": ""},
        ]
    )
    payload = json.loads(text)
    assert payload == [
        {"sample_id": "a", "field": "skills", "status": "OK", "note": "fine"},
        {"sample_id": "a", "field": "salary_mentioned", "status": "Revisar", "note": ""},
    ]
    with pytest.raises(ValueError):
        spotcheck.review_json(
            [{"sample_id": "a", "field": "unknown", "status": "OK", "note": ""}]
        )
    with pytest.raises(ValueError):
        spotcheck.review_json(
            [{"sample_id": "a", "field": "skills", "status": "Done", "note": ""}]
        )
