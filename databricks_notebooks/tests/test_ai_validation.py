"""Validation and normalization tests for extraction contract v1.

Covers schema errors, evidence (valid, missing, ambiguous, too long), Spanish
and English aliases, years and salary normalization, abstention reasons and the
``ai_confidence`` minimum. No network and no Spark.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _ai_fixtures import DESCRIPTION, abstained_extraction, valid_extraction  # noqa: E402
from ai_extraction import cli, normalize as n, validate as v  # noqa: E402


def test_valid_extraction_is_ok():
    result = v.validate_extraction(valid_extraction(), DESCRIPTION)
    assert result["status"] == "ok"
    assert result["errors"] == []
    assert result["value_count"] == 13
    assert result["invalid_value_count"] == 0
    assert result["evidence_check"] == "substring"


def test_years_and_salary_normalization():
    years = n.normalize_extraction(
        {"years": {"min": "3", "max": 5, "c": "high", "e": "3-5 years", "r": None}}
    )["years"]
    assert years["min"] == 3
    assert years["max"] == 5

    salary = n.normalize_salary(
        {"mentioned": True, "raw": "40k-55k", "currency": "€", "period": "año"}
    )
    assert salary["min"] == 40000
    assert salary["max"] == 55000
    assert salary["currency"] == "EUR"
    assert salary["period"] == "YEAR"

    monthly = n.normalize_salary({"mentioned": True, "raw": "3.000 €/mes"})
    assert monthly["min"] == monthly["max"] == 3000
    assert monthly["currency"] == "EUR"
    assert monthly["period"] == "MONTH"

    inverted = n.normalize_salary({"mentioned": True, "raw": None, "min": 50000, "max": 40000})
    assert inverted["min"] == 40000
    assert inverted["max"] == 50000


def test_skill_catalogue_known_and_unknown():
    assert n.normalize_skill("python") == {"name": "Python", "canonical": True}
    assert n.normalize_skill("PowerBI")["name"] == "Power BI"
    assert n.normalize_skill("Power BI")["canonical"] is True
    assert n.normalize_skill("Kubernetes")["name"] == "Kubernetes"
    assert n.is_known_skill("SQL")
    unknown = n.normalize_skill("Quantum Basket Weaving")
    assert unknown == {"name": "Quantum Basket Weaving", "canonical": False}
    assert not n.is_known_skill("Quantum Basket Weaving")


def test_unknown_skill_is_kept_without_canonical_flag():
    data = n.normalize_extraction(
        {"skills": [{"name": "Quantum Basket Weaving", "must": None, "c": "low", "e": "x"}]}
    )
    assert data["skills"] == [
        {
            "name": "Quantum Basket Weaving",
            "canonical": False,
            "must": None,
            "c": "low",
            "e": "x",
        }
    ]


def test_evidence_matches_case_accents_and_spaces():
    extraction = valid_extraction()
    extraction["education"]["e"] = "grado  en   informatica"
    description = DESCRIPTION + " Grado en Informática."
    result = v.validate_extraction(extraction, description)
    # The canonical English value is not required to appear in the evidence.
    assert result["status"] == "ok"
    assert result["errors"] == []


def test_evidence_not_in_description_is_rejected():
    extraction = valid_extraction()
    extraction["skills"].append(
        {
            "name": "Quantum Basket Weaving",
            "must": False,
            "c": "low",
            "e": "We use Quantum Basket Weaving",
        }
    )
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert result["invalid_value_count"] == 1
    assert any(
        error["path"] == "skills[3]" and "evidence_not_in_description" in error["error"]
        for error in result["errors"]
    )


def test_ambiguous_evidence_passes_the_structural_check():
    extraction = valid_extraction()
    extraction["years"]["e"] = "experience"
    result = v.validate_extraction(extraction, DESCRIPTION)
    # Ambiguity is resolved in the gold set, not by the substring validator.
    assert result["status"] == "ok"
    assert result["errors"] == []


def test_evidence_too_long_is_rejected():
    extraction = valid_extraction()
    extraction["skills"].append(
        {
            "name": "Quantum Basket Weaving",
            "must": False,
            "c": "low",
            "e": "a" * (v.EVIDENCE_MAX_CHARS + 1),
        }
    )
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(
        "evidence_too_long" in error["error"] or "longer than" in error["error"]
        for error in result["errors"]
    )


def test_abstained_extraction_is_abstained():
    result = v.validate_extraction(abstained_extraction(), DESCRIPTION)
    assert result["status"] == "abstained"
    assert result["value_count"] == 0
    assert result["errors"] == []
    assert len(result["abstained_fields"]) == 10


def test_abstention_requires_a_reason():
    for field in (
        "seniority",
        "years",
        "education",
        "contract",
        "ai_usage",
        "salary_mentioned",
    ):
        extraction = abstained_extraction()
        extraction[field]["r"] = None
        result = v.validate_extraction(extraction, DESCRIPTION)
        assert result["status"] == "invalid", field
        assert any(
            error["path"] == field and error["error"] == "missing_reason"
            for error in result["errors"]
        ), field


def test_partial_abstention_requires_a_reason():
    cases = (
        ("ai_usage", {"uses": None}),
        ("salary_mentioned", {"period": "unknown"}),
    )
    for field, changes in cases:
        extraction = valid_extraction()
        extraction[field].update(changes)
        extraction[field]["r"] = None
        result = v.validate_extraction(extraction, DESCRIPTION)
        assert result["status"] == "invalid", field
        assert any(
            error["path"] == field and error["error"] == "missing_reason"
            for error in result["errors"]
        ), field

        extraction[field]["r"] = "unknown subfield"
        result = v.validate_extraction(extraction, DESCRIPTION)
        assert result["status"] == "ok", (field, result["errors"])

    # A partial unknown type also needs its reason even when the schedule is known.
    extraction = valid_extraction()
    extraction["contract"]["type"] = "unknown"
    extraction["contract"]["r"] = None
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(
        error["path"] == "contract" and error["error"] == "missing_reason"
        for error in result["errors"]
    )
    extraction["contract"]["r"] = "type not stated"
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "ok", result["errors"]


def test_contract_schedule_unknown_with_declared_type_does_not_require_reason():
    extraction = valid_extraction()
    extraction["contract"]["schedule"] = "unknown"
    extraction["contract"]["r"] = None
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "ok"
    assert result["errors"] == []
    assert result["normalized"]["contract"]["schedule"] == "full_time"
    assert result["normalized"]["contract"]["type"] == "permanent"


def test_contract_schedule_defaults_to_full_time_in_normalization():
    assert n.DEFAULT_CONTRACT_SCHEDULE == "full_time"
    block = {"type": "unknown", "schedule": "unknown", "c": "low", "e": None, "r": "not stated"}
    assert n.normalize_extraction({"contract": block})["contract"]["schedule"] == "full_time"
    block = {"type": "permanent", "schedule": None, "c": "high", "e": "x", "r": None}
    assert n.normalize_extraction({"contract": block})["contract"]["schedule"] == "full_time"
    for schedule in ("full_time", "part_time", "reduced"):
        block = {
            "type": "unknown",
            "schedule": schedule,
            "c": "low",
            "e": None,
            "r": "not stated",
        }
        normalized = n.normalize_extraction({"contract": block})["contract"]
        assert normalized["schedule"] == schedule


def test_contract_default_schedule_with_unknown_type_is_abstained_without_evidence():
    extraction = abstained_extraction()
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "abstained"
    assert result["errors"] == []
    assert result["value_count"] == 0
    assert result["accepted_value_count"] == 0
    assert "contract" in result["abstained_fields"]
    assert result["normalized"]["contract"]["type"] == "unknown"
    assert result["normalized"]["contract"]["schedule"] == "full_time"
    assert not any(error["error"] == "missing_evidence" for error in result["errors"])

    extraction["contract"]["r"] = None
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(
        error["path"] == "contract" and error["error"] == "missing_reason"
        for error in result["errors"]
    )


def test_contract_declared_type_with_default_schedule_requires_type_evidence():
    extraction = abstained_extraction()
    extraction["contract"] = {
        "type": "permanent",
        "schedule": "unknown",
        "c": "high",
        "e": "Permanent full-time contract",
        "r": None,
    }
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "ok"
    assert result["errors"] == []
    assert result["value_count"] == 1
    assert result["accepted_value_count"] == 1
    assert result["normalized"]["contract"] == {
        "type": "permanent",
        "schedule": "full_time",
        "c": "high",
        "e": "Permanent full-time contract",
        "r": None,
    }
    assert "contract" not in result["abstained_fields"]

    extraction["contract"]["e"] = None
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(
        error["path"] == "contract" and error["error"] == "missing_evidence"
        for error in result["errors"]
    )


def test_contract_explicit_part_time_and_reduced_keep_their_value_and_evidence():
    description = "Permanent part-time contract."
    extraction = abstained_extraction()
    extraction["contract"] = {
        "type": "permanent",
        "schedule": "part_time",
        "c": "high",
        "e": "part-time contract",
        "r": None,
    }
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "ok"
    assert result["errors"] == []
    assert result["value_count"] == 1
    assert result["accepted_value_count"] == 1
    assert result["normalized"]["contract"]["schedule"] == "part_time"

    extraction["contract"]["e"] = None
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "invalid"
    assert any(
        error["path"] == "contract" and error["error"] == "missing_evidence"
        for error in result["errors"]
    )

    reduced_description = "Jornada reducida para este puesto."
    extraction = abstained_extraction()
    extraction["contract"] = {
        "type": "unknown",
        "schedule": "reduced",
        "c": "high",
        "e": "Jornada reducida",
        "r": "type not stated",
    }
    result = v.validate_extraction(extraction, reduced_description)
    assert result["status"] == "ok"
    assert result["errors"] == []
    assert result["accepted_value_count"] == 1
    assert result["normalized"]["contract"]["schedule"] == "reduced"


def test_contract_explicit_schedule_without_evidence_is_invalid():
    for contract_type, reason in (("permanent", None), ("unknown", "type not stated")):
        extraction = abstained_extraction()
        extraction["contract"] = {
            "type": contract_type,
            "schedule": "full_time",
            "c": "high",
            "e": None,
            "r": reason,
        }
        result = v.validate_extraction(extraction, DESCRIPTION)
        assert result["status"] == "invalid", contract_type
        assert any(
            error["path"] == "contract" and error["error"] == "missing_evidence"
            for error in result["errors"]
        ), contract_type

    for schedule in ("part_time", "reduced"):
        extraction = abstained_extraction()
        extraction["contract"] = {
            "type": "unknown",
            "schedule": schedule,
            "c": "high",
            "e": None,
            "r": "type not stated",
        }
        result = v.validate_extraction(extraction, DESCRIPTION)
        assert result["status"] == "invalid", schedule
        assert any(
            error["path"] == "contract" and error["error"] == "missing_evidence"
            for error in result["errors"]
        ), schedule


def test_ai_usage_abstention_normalization_is_canonical():
    unknown = n.normalize_extraction(
        {"ai_usage": {"uses": False, "type": "unknown", "c": "low", "e": None, "r": "not mentioned"}}
    )["ai_usage"]
    assert unknown["uses"] is None
    assert unknown["type"] == "unknown"
    assert unknown["r"] == "not mentioned"

    none = n.normalize_extraction(
        {"ai_usage": {"uses": False, "type": "none", "c": "high", "e": "no AI", "r": None}}
    )["ai_usage"]
    assert none["uses"] is False
    assert none["type"] == "none"

    for usage_type in ("build", "use", "govern"):
        active = n.normalize_extraction(
            {
                "ai_usage": {
                    "uses": True,
                    "type": usage_type,
                    "c": "high",
                    "e": "AI work",
                    "r": None,
                }
            }
        )["ai_usage"]
        assert active["uses"] is True, usage_type
        assert active["type"] == usage_type


def test_ai_usage_uses_false_with_unknown_type_is_abstained():
    extraction = abstained_extraction()
    extraction["ai_usage"] = {
        "uses": False,
        "type": "unknown",
        "c": "low",
        "e": None,
        "r": "not mentioned",
    }
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "abstained"
    assert result["errors"] == []
    assert not any(error["error"] == "missing_evidence" for error in result["errors"])
    assert result["normalized"]["ai_usage"]["uses"] is None
    assert result["normalized"]["ai_usage"]["type"] == "unknown"
    assert "ai_usage" in result["abstained_fields"]

    extraction["ai_usage"]["r"] = None
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(
        error["path"] == "ai_usage" and error["error"] == "missing_reason"
        for error in result["errors"]
    )


def test_ai_usage_none_still_requires_evidence_and_keeps_uses_false():
    description = "No AI tools are used in this role."
    extraction = abstained_extraction()
    extraction["ai_usage"] = {
        "uses": False,
        "type": "none",
        "c": "high",
        "e": None,
        "r": None,
    }
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "invalid"
    assert any(
        error["path"] == "ai_usage" and error["error"] == "missing_evidence"
        for error in result["errors"]
    )

    extraction["ai_usage"]["e"] = "No AI tools are used"
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "ok"
    assert result["errors"] == []
    assert result["normalized"]["ai_usage"]["uses"] is False
    assert result["normalized"]["ai_usage"]["type"] == "none"


def test_invalid_json_is_rejected():
    result = v.validate_extraction("{not valid json", DESCRIPTION)
    assert result["status"] == "invalid"
    assert result["errors"][0]["error"].startswith("invalid_json")


def test_extra_fields_are_rejected():
    extraction = valid_extraction()
    extraction["contact"] = "recruiter"
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any("field not allowed" in error["error"] for error in result["errors"])

    nested = valid_extraction()
    nested["skills"][0]["source"] = "regex"
    result = v.validate_extraction(nested, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any("field not allowed" in error["error"] for error in result["errors"])


def test_years_out_of_range_and_inverted():
    out_of_range = valid_extraction()
    out_of_range["years"]["min"] = 41
    result = v.validate_extraction(out_of_range, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any("above maximum" in error["error"] for error in result["errors"])

    inverted = valid_extraction()
    inverted["years"]["min"] = 6
    inverted["years"]["max"] = 5
    result = v.validate_extraction(inverted, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(error["error"] == "years_range_inverted" for error in result["errors"])


def test_must_accepts_boolean_or_null():
    nullable = valid_extraction()
    nullable["skills"][0]["must"] = None
    assert v.validate_extraction(nullable, DESCRIPTION)["status"] == "ok"

    invalid = valid_extraction()
    invalid["skills"][0]["must"] = "yes"
    result = v.validate_extraction(invalid, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any("expected" in error["error"] and "boolean" in error["error"] for error in result["errors"])


def test_spanish_and_english_aliases():
    assert n.normalize_education_level("Grado") == "bachelor"
    assert n.normalize_education_level("Licenciatura") == "bachelor"
    assert n.normalize_education_level("Máster") == "master"
    assert n.normalize_education_level("Doctorado") == "phd"
    assert n.normalize_education_level("Grado superior") == "vocational"
    assert n.normalize_contract_type("Indefinido") == "permanent"
    assert n.normalize_contract_type("contrato fijo") == "permanent"
    assert n.normalize_contract_type("temporal") == "temporary"
    assert n.normalize_contract_type("contrato de duración determinada") == "temporary"
    assert n.normalize_contract_type("autónomo") == "freelance"
    assert n.normalize_contract_schedule("Jornada completa") == "full_time"
    assert n.normalize_contract_schedule("40 hours") == "full_time"
    assert n.normalize_contract_schedule("media jornada") == "part_time"
    assert n.normalize_contract_schedule("20 hours") == "part_time"
    assert n.normalize_ai_usage_type("construir") == "build"
    assert n.normalize_ai_usage_type("utilizar") == "use"
    assert n.normalize_ai_usage_type("gobernar") == "govern"
    assert n.normalize_seniority("becario") == "Intern"
    assert n.normalize_seniority("C-level") == "Executive"
    assert n.normalize_language_name("inglés") == "English"
    assert n.normalize_language_name("español") == "Spanish"
    assert n.normalize_benefit("Seguro médico") == "health_insurance"
    assert n.normalize_benefit("sanitas") == "health_insurance"
    assert n.normalize_benefit("adelanto") == "health_insurance"
    assert n.normalize_benefit("Plan de pensiones") == "pension"
    assert n.normalize_benefit("certificaciones pagadas") == "training_budget"
    assert n.normalize_benefit("Ticket restaurante") == "meal_vouchers"
    assert n.normalize_benefit("ayuda de teletrabajo") == "remote_allowance"
    assert n.normalize_benefit("compensación remota") == "remote_allowance"
    assert n.normalize_benefit("ayuda de mudanza") == "relocation"
    assert n.normalize_benefit("días libres") == "paid_leave"
    assert n.normalize_benefit("gympass") == "gym"
    assert n.normalize_benefit("wellhub") == "gym"


def test_language_and_benefit_normalization_dedupes():
    data = n.normalize_extraction(
        {
            "languages": [
                {"name": "inglés", "level": "c1"},
                {"name": "English", "level": "C1"},
            ],
            "benefits": [{"name": "Seguro médico"}, {"name": "health_insurance"}],
            "skills": [{"name": "python", "must": False}, {"name": "Python", "must": True}],
        }
    )
    assert data["languages"] == [{"name": "English", "level": "C1", "c": None, "e": None}]
    assert [item["name"] for item in data["benefits"]] == ["health_insurance"]
    assert data["skills"] == [
        {"name": "Python", "canonical": True, "must": True, "c": None, "e": None}
    ]


def test_ai_confidence_is_the_minimum():
    extraction = valid_extraction()
    extraction["seniority"]["c"] = "high"
    extraction["years"]["c"] = "low"
    extraction["skills"][0]["c"] = "medium"
    assert n.extraction_confidence(extraction) == "low"
    assert n.extraction_confidence(valid_extraction()) == "medium"
    assert n.extraction_confidence(abstained_extraction()) is None
    assert n.aggregate_confidence([]) is None
    assert n.aggregate_confidence(["high", None, "medium"]) == "medium"


def test_validate_cli_writes_a_report(tmp_path, capsys):
    input_path = tmp_path / "input.jsonl"
    report_path = tmp_path / "report.json"
    records = [
        {"sample_id": "good", "description": DESCRIPTION, "extraction": valid_extraction()},
        {"sample_id": "no-description", "extraction": valid_extraction()},
        {"sample_id": "bad-json", "description": DESCRIPTION, "extraction": "{broken"},
    ]
    input_path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records) + "\n",
        encoding="utf-8",
    )
    code = cli.main(["validate", "--input", str(input_path), "--report", str(report_path)])
    capsys.readouterr()
    assert code == 1
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["total"] == 3
    assert payload["counts"] == {"ok": 1, "abstained": 0, "invalid": 2}
    errors = {sample["sample_id"]: sample["errors"] for sample in payload["samples"]}
    assert errors["no-description"][0]["error"] == "missing_description"
    assert errors["bad-json"][0]["error"].startswith("invalid_json")


def test_validate_cli_exits_zero_without_invalid_rows(tmp_path, capsys):
    input_path = tmp_path / "input.jsonl"
    report_path = tmp_path / "report.json"
    input_path.write_text(
        json.dumps(
            {"sample_id": "good", "description": DESCRIPTION, "extraction": valid_extraction()}
        )
        + "\n",
        encoding="utf-8",
    )
    code = cli.main(["validate", "--input", str(input_path), "--report", str(report_path)])
    capsys.readouterr()
    assert code == 0
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["counts"]["ok"] == 1


def test_validate_cli_reads_description_clean(tmp_path, capsys):
    input_path = tmp_path / "input.jsonl"
    report_path = tmp_path / "report.json"
    input_path.write_text(
        json.dumps(
            {
                "sample_id": "good",
                "description_clean": DESCRIPTION,
                "extraction": valid_extraction(),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    code = cli.main(["validate", "--input", str(input_path), "--report", str(report_path)])
    capsys.readouterr()
    assert code == 0
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["counts"] == {"ok": 1, "abstained": 0, "invalid": 0}


def test_duplicate_json_keys_are_rejected():
    duplicated = (
        '{"seniority": {"v": "Senior", "c": "high", "e": "x", "r": null}, '
        '"seniority": {"v": "Junior", "c": "high", "e": "x", "r": null}}'
    )
    result = v.validate_extraction(duplicated, DESCRIPTION)
    assert result["status"] == "invalid"
    assert result["errors"][0]["error"].startswith("invalid_json")
    assert "duplicate" in result["errors"][0]["error"]


def test_non_finite_numbers_are_rejected():
    literal = v.validate_extraction('{"seniority": NaN}', DESCRIPTION)
    assert literal["status"] == "invalid"
    assert literal["errors"][0]["error"].startswith("invalid_json")

    extraction = valid_extraction()
    extraction["salary_mentioned"]["min"] = float("nan")
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any("finite" in error["error"] for error in result["errors"])

    extraction["salary_mentioned"]["min"] = 40000
    extraction["salary_mentioned"]["max"] = float("inf")
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any("finite" in error["error"] for error in result["errors"])


def test_salary_mentioned_requires_a_concrete_amount():
    extraction = valid_extraction()
    extraction["salary_mentioned"].update(
        {"raw": "Competitive salary", "min": None, "max": None, "period": "unknown"}
    )
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(error["error"] == "salary_without_amount" for error in result["errors"])


def test_competitive_salary_is_not_a_mention_and_needs_a_reason():
    extraction = abstained_extraction()
    extraction["salary_mentioned"].update(
        {"raw": "Competitive salary", "period": "unknown", "r": "no concrete amount"}
    )
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "abstained"

    extraction["salary_mentioned"]["r"] = None
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(
        error["path"] == "salary_mentioned" and error["error"] == "missing_reason"
        for error in result["errors"]
    )


def test_salary_amount_without_mention_is_rejected():
    extraction = valid_extraction()
    extraction["salary_mentioned"]["mentioned"] = False
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any(
        error["error"] == "salary_amount_without_mention" for error in result["errors"]
    )


def test_unknown_benefit_is_preserved_and_not_rewritten_as_other():
    assert n.normalize_benefit("foo") == "foo"
    assert n.normalize_benefit(None) is None
    extraction = valid_extraction()
    extraction["benefits"][0]["name"] = "unicorn tears"
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["status"] == "invalid"
    assert any("enum" in error["error"] for error in result["errors"])


def test_fallback_catalogue_is_complete(monkeypatch):
    try:
        import Enrich_Job_Offers_Dataframes as enrich
    except Exception:  # pragma: no cover - pure environment without pyspark
        enrich = None
    if enrich is not None:
        expected_skills = set(enrich.DATA_SKILLS_KEYWORDS) | set(enrich._EXTRA_SKILLS)
        assert expected_skills <= set(n._FALLBACK_SKILLS)
        assert enrich.SKILLS_CANONIC.items() <= n._FALLBACK_CANONIC.items()

    monkeypatch.setitem(sys.modules, "Enrich_Job_Offers_Dataframes", None)
    skills, canonic = n._load_skill_catalogue()
    for skill in ("Qlik", "Airbyte", "Microsoft Fabric", "Lakehouse", "Forecasting"):
        assert skill in skills
    assert canonic["fabric"] == "Microsoft Fabric"
    assert canonic["powerbi"] == "Power BI"


LONG_FILLER = (
    "This sentence exists only to make the evidence longer than the limit and "
    "it contains no supported value at all. " * 2
)


def _skill_extraction(name, evidence):
    extraction = abstained_extraction()
    extraction["skills"] = [
        {"name": name, "must": True, "c": "high", "e": evidence}
    ]
    return extraction


def _assert_truncated(result, description, expected_text):
    repaired = result["normalized"]["skills"][0]["e"]
    assert result["status"] == "ok"
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert expected_text in v.normalize_text(repaired)
    assert repaired in description
    assert repaired != description


def test_long_evidence_with_value_at_the_beginning_is_trimmed():
    description = "Python is required. " + LONG_FILLER
    result = v.validate_extraction(
        _skill_extraction("Python", description), description
    )
    _assert_truncated(result, description, "python")


def test_long_evidence_with_value_in_the_middle_is_trimmed():
    description = LONG_FILLER + " Python is required. " + LONG_FILLER
    assert "python" not in v.normalize_text(description[: v.EVIDENCE_MAX_CHARS])
    result = v.validate_extraction(
        _skill_extraction("Python", description), description
    )
    _assert_truncated(result, description, "python")


def test_long_evidence_with_value_at_the_end_is_trimmed():
    description = LONG_FILLER + " Python is required."
    assert "python" not in v.normalize_text(description[: v.EVIDENCE_MAX_CHARS])
    result = v.validate_extraction(
        _skill_extraction("Python", description), description
    )
    _assert_truncated(result, description, "python")


def test_long_temporary_contract_evidence_quotes_the_duration():
    description = "This is a 6-month contract. " + LONG_FILLER
    extraction = abstained_extraction()
    extraction["contract"] = {
        "type": "temporary",
        "schedule": "unknown",
        "c": "high",
        "e": description,
        "r": "schedule not stated",
    }
    result = v.validate_extraction(extraction, description)
    repaired = result["normalized"]["contract"]["e"]
    assert result["status"] == "ok"
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert "6-month contract" in v.normalize_text(repaired)
    assert repaired in description


def test_long_evidence_uses_a_skill_alias():
    description = "PowerBI is used daily. " + LONG_FILLER
    result = v.validate_extraction(
        _skill_extraction("Power BI", description), description
    )
    _assert_truncated(result, description, "powerbi")


def test_long_enum_evidence_uses_an_alias_and_preserves_the_reason():
    description = "Contrato indefinido. " + LONG_FILLER
    extraction = abstained_extraction()
    extraction["contract"] = {
        "type": "permanent",
        "schedule": "unknown",
        "c": "high",
        "e": description,
        "r": "schedule not stated",
    }
    result = v.validate_extraction(extraction, description)
    repaired = result["normalized"]["contract"]["e"]
    assert result["status"] == "ok"
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert "indefinido" in v.normalize_text(repaired)
    assert repaired in description
    assert result["normalized"]["contract"]["r"] == "schedule not stated"


def test_explicit_contract_schedule_alias_evidence_is_repaired():
    description = LONG_FILLER + "We offer jornada completa. " + LONG_FILLER
    extraction = abstained_extraction()
    extraction["contract"] = {
        "type": "permanent",
        "schedule": "full_time",
        "c": "high",
        "e": "Full-time role",
        "r": None,
    }
    result = v.validate_extraction(extraction, description)
    repaired = result["normalized"]["contract"]["e"]
    assert result["status"] == "ok", result["errors"]
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert "jornada completa" in v.normalize_text(repaired)
    assert repaired in description
    assert result["normalized"]["contract"]["schedule"] == "full_time"


def test_long_evidence_that_is_not_a_substring_is_left_for_the_schema():
    description = "A short description without the value."
    evidence = "Python is required. " + LONG_FILLER
    result = v.validate_extraction(
        _skill_extraction("Python", evidence), description
    )
    assert result["status"] == "invalid"
    assert any(
        "longer than" in error["error"] for error in result["errors"]
    )


def test_long_free_text_evidence_falls_back_to_a_prefix():
    description = LONG_FILLER
    extraction = abstained_extraction()
    extraction["education"] = {
        "level": "unknown",
        "field": "Computer Science",
        "c": "low",
        "e": description,
        "r": "level not stated",
    }
    result = v.validate_extraction(extraction, description)
    repaired = result["normalized"]["education"]["e"]
    assert result["status"] == "ok"
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert repaired in description
    assert repaired.startswith("This sentence")


def test_short_evidence_is_not_modified():
    extraction = valid_extraction()
    original = extraction["skills"][0]["e"]
    result = v.validate_extraction(extraction, DESCRIPTION)
    assert result["normalized"]["skills"][0]["e"] == original


def test_paraphrased_evidence_is_replaced_with_an_exact_description_window():
    description = "The team has experience with Docker in production."
    evidence = "Nice to have experience with Docker"
    extraction = _skill_extraction("Docker", evidence)
    result = v.validate_extraction(extraction, description)
    repaired = result["normalized"]["skills"][0]["e"]
    assert result["status"] == "ok"
    assert repaired != evidence
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert "docker" in v.normalize_text(repaired)
    assert repaired in description


def test_paraphrased_alias_evidence_is_repaired():
    description = "Our stack includes PowerBI dashboards."
    evidence = "Experience with PowerBI is a plus"
    extraction = _skill_extraction("Power BI", evidence)
    result = v.validate_extraction(extraction, description)
    repaired = result["normalized"]["skills"][0]["e"]
    assert result["status"] == "ok"
    assert "powerbi" in v.normalize_text(repaired)
    assert repaired in description


def test_title_only_evidence_is_not_repaired():
    description = "We are hiring a data engineer to build pipelines with Python."
    extraction = abstained_extraction()
    extraction["seniority"] = {
        "v": "Senior",
        "c": "high",
        "e": "Senior Data Engineer",
        "r": None,
    }
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "invalid"
    assert result["normalized"]["seniority"]["e"] == "Senior Data Engineer"
    assert any(
        error["path"] == "seniority"
        and error["error"] == "evidence_not_in_description"
        for error in result["errors"]
    )


def test_evidence_with_a_value_missing_from_the_description_is_not_repaired():
    description = "We are hiring a data engineer with Python."
    evidence = "Nice to have experience with Docker"
    result = v.validate_extraction(
        _skill_extraction("Docker", evidence), description
    )
    assert result["status"] == "invalid"
    assert result["normalized"]["skills"][0]["e"] == evidence
    assert any(
        error["error"] == "evidence_not_in_description" for error in result["errors"]
    )


def test_free_text_without_value_and_not_a_substring_stays_invalid():
    description = "We are hiring a data engineer with Python."
    evidence = "Degree in Computer Science"
    extraction = abstained_extraction()
    extraction["education"] = {
        "level": "unknown",
        "field": "Computer Science",
        "c": "low",
        "e": evidence,
        "r": "level not stated",
    }
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "invalid"
    assert result["normalized"]["education"]["e"] == evidence
    assert any(
        error["path"] == "education"
        and error["error"] == "evidence_not_in_description"
        for error in result["errors"]
    )


NEUTRAL_FILLER = "Filler text without any relevant alias. " * 4


def _array_item_extraction(field, item):
    extraction = abstained_extraction()
    extraction[field] = [item]
    return extraction


def test_overlong_exact_substring_items_without_alias_are_trimmed():
    description = NEUTRAL_FILLER + "Join our team today."
    assert len(description) > v.EVIDENCE_MAX_CHARS
    items = (
        ("benefits", {"name": "health_insurance", "c": "high", "e": description}),
        ("languages", {"name": "English", "level": "unknown", "c": "low", "e": description}),
        ("skills", {"name": "Python", "must": True, "c": "high", "e": description}),
        ("certifications", {"name": "AWS Certified Data Engineer", "c": "high", "e": description}),
    )
    for field, item in items:
        result = v.validate_extraction(
            _array_item_extraction(field, dict(item)), description
        )
        repaired = result["normalized"][field][0]["e"]
        assert result["status"] == "ok", (field, result["errors"])
        assert result["schema_valid"] is True, field
        assert len(repaired) <= v.EVIDENCE_MAX_CHARS, field
        assert repaired in description, field
        assert v.evidence_in_description(repaired, description), field


def test_overlong_exact_substring_items_around_the_supported_value_are_trimmed():
    description = "We offer health insurance and English training. " + NEUTRAL_FILLER
    cases = (
        ("benefits", {"name": "health_insurance", "c": "high", "e": description}, "health insurance"),
        ("languages", {"name": "English", "level": "unknown", "c": "high", "e": description}, "english"),
    )
    for field, item, needle in cases:
        result = v.validate_extraction(
            _array_item_extraction(field, item), description
        )
        repaired = result["normalized"][field][0]["e"]
        assert result["status"] == "ok", (field, result["errors"])
        assert len(repaired) <= v.EVIDENCE_MAX_CHARS, field
        assert repaired in description, field
        assert needle in v.normalize_text(repaired), field


def test_overlong_exact_substring_ai_usage_and_contract_without_alias_are_trimmed():
    description = NEUTRAL_FILLER + "We have AI work here."
    assert len(description) > v.EVIDENCE_MAX_CHARS
    ai_usage = abstained_extraction()
    ai_usage["ai_usage"] = {
        "uses": True,
        "type": "build",
        "c": "high",
        "e": description,
        "r": None,
    }
    result = v.validate_extraction(ai_usage, description)
    repaired = result["normalized"]["ai_usage"]["e"]
    assert result["status"] == "ok", result["errors"]
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert repaired in description

    contract = abstained_extraction()
    contract["contract"] = {
        "type": "permanent",
        "schedule": "full_time",
        "c": "high",
        "e": description,
        "r": None,
    }
    result = v.validate_extraction(contract, description)
    repaired = result["normalized"]["contract"]["e"]
    assert result["status"] == "ok", result["errors"]
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert repaired in description


def test_overlong_exact_substring_ai_usage_around_the_value_is_trimmed():
    description = "We build machine learning systems daily. " + NEUTRAL_FILLER
    extraction = abstained_extraction()
    extraction["ai_usage"] = {
        "uses": True,
        "type": "build",
        "c": "high",
        "e": description,
        "r": None,
    }
    result = v.validate_extraction(extraction, description)
    repaired = result["normalized"]["ai_usage"]["e"]
    assert result["status"] == "ok", result["errors"]
    assert len(repaired) <= v.EVIDENCE_MAX_CHARS
    assert "build" in v.normalize_text(repaired)
    assert repaired in description


def test_overlong_non_substring_item_evidence_is_not_repaired_and_is_rejected():
    description = "A short description about gardening and cooking."
    evidence = "Python is required and AWS Certified Data Engineer is a plus. " + LONG_FILLER
    extraction = _array_item_extraction(
        "skills",
        {"name": "Python", "must": True, "c": "high", "e": evidence},
    )
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "invalid"
    assert any("longer than" in error["error"] for error in result["errors"])
    assert result["normalized"] == {}


def test_overlong_exact_substring_evidence_with_pii_is_rejected():
    description = "Contact jobs@example.com. " + NEUTRAL_FILLER
    extraction = _array_item_extraction(
        "benefits",
        {"name": "health_insurance", "c": "high", "e": description},
    )
    result = v.validate_extraction(extraction, description)
    assert result["status"] == "invalid"
    assert result["normalized"] == {}
    assert any("pii_email" in error["error"] for error in result["errors"])
    assert "jobs@example.com" not in json.dumps(result)
