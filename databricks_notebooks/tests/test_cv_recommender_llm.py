"""Offline tests for the optional governed LLM explanation layer (spec 017, T-12).

Standard library + pytest only. No network, Spark, SQL or real model calls:
transports are local callables and the cost ledger lives in ``tmp_path``.
Fixtures are synthetic and contain no real data or PII. Every test name
includes one of the official lowercase ``-k`` keywords: llm, redaction,
citation, groundedness, cap or opt_in.
"""
import ast
import builtins
import copy
import datetime
import hashlib
import json
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import cost as ai_cost  # noqa: E402
from cv_recommender import (  # noqa: E402
    cli,
    contract,
    extract,
    features,
    llm_explain,
    report,
    taxonomy,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
BANK_DIR = PACKAGE_DIR / "fixtures" / "synthetic_cvs"
ARTIFACT_PATH = BANK_DIR / "artifact_fixture.json"
CV_AE_TXT = BANK_DIR / "cv-ae-en.txt"
CV_NO_SIGNAL_TXT = BANK_DIR / "cv-no-signal-en.txt"
FIXED_NOW = datetime.datetime(2026, 12, 30, 10, 15, 0, tzinfo=datetime.timezone.utc)

PII_CV_TEXT = (
    "Nombre: Alex Sample\n"
    "Email: alex.sample@example.invalid\n"
    "Teléfono: +34 600 000 000\n"
    "Web: https://example.invalid/profile\n"
    "DNI: 12345678Z\n"
    "\n"
    "Perfil profesional\n"
    "Experiencia en Python, SQL, Spark y Azure con Docker y ETL.\n"
    "UNIQUE-CV-SENTENCE-MARKER\n"
)
PII_MARKERS = (
    "Alex Sample",
    "alex.sample@example.invalid",
    "+34 600 000 000",
    "https://example.invalid/profile",
    "12345678Z",
)


@pytest.fixture(autouse=True)
def _isolate_llm_environment(monkeypatch):
    for name in (
        "CV_RECOMMENDER_LLM_ENDPOINT",
        "CV_RECOMMENDER_LLM_API_KEY",
        "CV_RECOMMENDER_LLM_LEDGER",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(scope="module")
def artifact():
    return contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tax():
    # The frozen LLM fixture artifact declares taxonomy v1.
    return taxonomy.load_taxonomy(taxonomy_version="v1")


def _query_for(cv_text, tax):
    redacted = extract.redact_pii(cv_text)
    return extract.extract_cv(redacted, tax).to_cv_query()


@pytest.fixture(scope="module")
def base_query(tax):
    return _query_for(CV_AE_TXT.read_text(encoding="utf-8"), tax)


@pytest.fixture(scope="module")
def base_report(artifact, base_query):
    return report.build_report(artifact, base_query, backend="pure")


def _run(argv, capsys):
    code = cli.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _fake_transport(response):
    calls = []

    def transport(messages, *, schema, max_tokens, timeout_s):
        calls.append(
            {
                "messages": messages,
                "schema": schema,
                "max_tokens": max_tokens,
                "timeout_s": timeout_s,
            }
        )
        if isinstance(response, Exception):
            raise response
        return response

    return transport, calls


def _fixed_now():
    return FIXED_NOW


def _valid_claim(report_payload, index=0):
    record = report_payload["recommendations"][index]
    skill = record["matched_skills"][0]["skill"]
    return {"job_id": record["job_id"], "field": "matched_skills", "quote": skill}


def _valid_output(report_payload, claim=None):
    return {
        "status": "ok",
        "reason": None,
        "claims": [claim or _valid_claim(report_payload)],
    }


def _ledger_entry(source="cv_recommender", started_at="2026-12-05T00:00:00Z", cost=0.0):
    return {
        "source": source,
        "started_at": started_at,
        "cost_estimate_eur": cost,
    }


def _write_ledger(path, entries):
    path.write_text(
        json.dumps(
            {"ledger_version": 1, "entries": entries},
            ensure_ascii=False,
            sort_keys=True,
        ),
        encoding="utf-8",
    )
    return path


def _copy_llm_config(tmp_path, mutate=None):
    target = tmp_path / "llm_config"
    target.mkdir(parents=True, exist_ok=True)
    for name in (
        llm_explain.CONTRACT_FILENAME,
        llm_explain.PROMPT_FILENAME,
        llm_explain.SCHEMA_FILENAME,
    ):
        shutil.copyfile(CONFIG_DIR / name, target / name)
    if mutate is not None:
        contract_path = target / llm_explain.CONTRACT_FILENAME
        payload = json.loads(contract_path.read_text(encoding="utf-8"))
        mutate(payload)
        contract_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return target


def _canonical_text(payload):
    return contract.canonical_json_bytes(payload).decode("utf-8")


def _top_level_imports(tree):
    imports = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])
    return imports


def _nested_imports(tree):
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if isinstance(child, ast.Import):
                    imports.update(alias.name.split(".")[0] for alias in child.names)
                elif isinstance(child, ast.ImportFrom) and child.module:
                    imports.add(child.module.split(".")[0])
    return imports


# --- Opt-in and CLI ---------------------------------------------------------
def test_llm_opt_in_default_off_cli_output_identical_and_lazy_import(
    artifact, base_query, capsys, monkeypatch
):
    args = cli.build_parser().parse_args(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH)]
    )
    assert args.explain_llm is False

    real_import = builtins.__import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "cv_recommender.llm_explain" or (
            name == "cv_recommender" and fromlist and "llm_explain" in fromlist
        ):
            raise AssertionError("llm_explain no debe importarse sin --explain-llm")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    expected = report.build_report(artifact, base_query, backend="pure")
    code, out_json, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--json",
        ],
        capsys,
    )
    assert code == 0 and err == ""
    payload = json.loads(out_json)
    assert "explanation" not in payload
    assert "explanation_version" not in payload
    assert out_json.strip() == report.report_to_json(expected)

    code, out_text, err = _run(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 0 and err == ""
    assert "Informe cv-match" in out_text
    assert "Explicación LLM" not in out_text
    code, out_text_again, err = _run(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 0 and err == ""
    assert out_text == out_text_again


def test_llm_opt_in_flag_without_transport_config_fails_rc2_no_network(
    monkeypatch, capsys, tmp_path
):
    blocked = []

    def blocked_socket(*args, **kwargs):
        blocked.append(True)
        raise AssertionError("no debe haber red")

    monkeypatch.setattr(socket, "socket", blocked_socket)
    monkeypatch.setattr(socket, "create_connection", blocked_socket)
    monkeypatch.setattr(socket, "getaddrinfo", blocked_socket)
    ledger = tmp_path / "should_not_exist.json"
    monkeypatch.setenv("CV_RECOMMENDER_LLM_LEDGER", str(ledger))
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--explain-llm",
            "--json",
        ],
        capsys,
    )
    assert code == 2
    assert out == ""
    assert "explicación LLM" in err
    assert "CV_RECOMMENDER_LLM_ENDPOINT" in err
    assert "CV_RECOMMENDER_LLM_API_KEY" in err
    assert blocked == []
    assert not ledger.exists()

    monkeypatch.setenv("CV_RECOMMENDER_LLM_ENDPOINT", "https://secret.invalid/endpoint")
    with pytest.raises(llm_explain.LlmConfigError) as excinfo:
        llm_explain.resolve_transport()
    assert "CV_RECOMMENDER_LLM_API_KEY" in str(excinfo.value)
    assert "secret.invalid" not in str(excinfo.value)

    monkeypatch.setenv("CV_RECOMMENDER_LLM_API_KEY", "invented-marker-for-repr-check")
    transport = llm_explain.resolve_transport()
    assert "invented-marker-for-repr-check" not in repr(transport)
    assert "secret.invalid" not in repr(transport)
    assert blocked == []


def test_llm_opt_in_cli_end_to_end_fake_transport_ok_rejected_abstained(
    artifact, base_query, base_report, capsys, monkeypatch, tmp_path
):
    ledger = tmp_path / "cli_ledger.json"
    monkeypatch.setenv("CV_RECOMMENDER_LLM_LEDGER", str(ledger))
    transport, calls = _fake_transport(json.dumps(_valid_output(base_report)))
    monkeypatch.setattr(llm_explain, "resolve_transport", lambda *a, **k: transport)

    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--explain-llm",
            "--json",
        ],
        capsys,
    )
    assert code == 0, err
    payload = json.loads(out)
    assert payload["model_version"] == "v20261216-1a2b3c4d"
    assert payload["recommendations"]
    explanation = payload["explanation"]
    assert payload["explanation_version"] == llm_explain.EXPLANATION_VERSION
    assert explanation["explanation_version"] == llm_explain.EXPLANATION_VERSION
    assert explanation["ledger_status"] == "recorded"
    assert explanation["status"] == "ok"
    assert explanation["called"] is True
    assert explanation["citations"] == [_valid_claim(base_report)]
    assert 0 < explanation["cost_estimate_eur"] <= 0.05
    assert explanation["version_id"] == llm_explain.compute_version_id(
        explanation["prompt_version"],
        explanation["schema_version"],
        explanation["model"],
        explanation["prompt_hash"],
        explanation["schema_hash"],
    )
    assert len(calls) == 1
    ledger_doc = json.loads(ledger.read_text(encoding="utf-8"))
    assert len(ledger_doc["entries"]) == 1
    assert ledger_doc["entries"][0]["source"] == "cv_recommender"
    assert ledger_doc["entries"][0]["status"] == "ok"
    assert ledger_doc["entries"][0]["version_id"] == explanation["version_id"]

    code, out, err = _run(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH), "--explain-llm"],
        capsys,
    )
    assert code == 0 and err == ""
    assert "Informe cv-match" in out
    assert "Explicación LLM (opcional):" in out
    assert "estado=válida" in out
    assert f'{_valid_claim(base_report)["job_id"]} · matched_skills:' in out

    rejected_transport, _ = _fake_transport(
        json.dumps(
            _valid_output(
                base_report,
                {"job_id": "synth-offer-12", "field": "matched_skills", "quote": "INJECTED-XYZ"},
            )
        )
    )
    monkeypatch.setattr(
        llm_explain, "resolve_transport", lambda *a, **k: rejected_transport
    )
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--explain-llm",
            "--json",
        ],
        capsys,
    )
    assert code == 0, err
    payload = json.loads(out)
    assert payload["explanation"]["status"] == "rejected"
    assert payload["explanation"]["reason"] == "citation_not_grounded"
    assert payload["explanation"]["citations"] == []
    assert "INJECTED-XYZ" not in out
    assert payload["recommendations"]

    abstained_transport, calls = _fake_transport(
        json.dumps({"status": "abstained", "reason": "no evidence", "claims": []})
    )
    monkeypatch.setattr(
        llm_explain, "resolve_transport", lambda *a, **k: abstained_transport
    )
    code, out, err = _run(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH), "--explain-llm"],
        capsys,
    )
    assert code == 0 and err == ""
    assert "Explicación LLM (opcional):" in out
    assert "estado=abstención" in out
    assert "motivo=model_abstained: no evidence" in out
    assert len(calls) == 1

    no_signal_ledger = tmp_path / "no_call_ledger.json"
    monkeypatch.setenv("CV_RECOMMENDER_LLM_LEDGER", str(no_signal_ledger))
    spy, spy_calls = _fake_transport(
        json.dumps({"status": "abstained", "reason": "unused", "claims": []})
    )
    monkeypatch.setattr(llm_explain, "resolve_transport", lambda *a, **k: spy)
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_NO_SIGNAL_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--explain-llm",
            "--json",
        ],
        capsys,
    )
    assert code == 0, err
    payload = json.loads(out)
    assert payload["abstained"] is True
    assert payload["explanation"]["status"] == "abstained"
    assert payload["explanation"]["reason"] == "retrieval_abstained"
    assert payload["explanation"]["called"] is False
    assert payload["explanation"]["cost_estimate_eur"] == 0.0
    assert spy_calls == []
    assert not no_signal_ledger.exists()


def test_llm_opt_in_corrupt_ledger_fails_closed_rc2(
    artifact, base_query, base_report, capsys, monkeypatch, tmp_path
):
    ledger = tmp_path / "broken_ledger.json"
    ledger.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("CV_RECOMMENDER_LLM_LEDGER", str(ledger))
    spy, calls = _fake_transport(json.dumps(_valid_output(base_report)))
    monkeypatch.setattr(llm_explain, "resolve_transport", lambda *a, **k: spy)
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--explain-llm",
            "--json",
        ],
        capsys,
    )
    assert code == 2
    assert out == ""
    assert "explicación LLM" in err
    assert "registro de coste" in err
    assert calls == []

    ledger.write_text(
        json.dumps({"ledger_version": 1, "entries": "not-a-list"}), encoding="utf-8"
    )
    with pytest.raises(llm_explain.LlmLedgerError):
        llm_explain.load_ledger(ledger)


# --- Redaction --------------------------------------------------------------
def test_llm_redaction_prompt_has_no_cv_pii_free_text_or_internal_fields(
    artifact, tax, tmp_path
):
    cv_path = tmp_path / "cv.txt"
    cv_path.write_text(PII_CV_TEXT, encoding="utf-8")
    query = _query_for(PII_CV_TEXT, tax)
    report_payload = report.build_report(artifact, query, backend="pure")
    transport, calls = _fake_transport(
        json.dumps(_valid_output(report_payload))
    )
    ledger = tmp_path / "ledger.json"
    result = llm_explain.explain_report(
        report_payload,
        query,
        artifact,
        transport=transport,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert result["status"] == "ok"
    assert len(calls) == 1
    messages = calls[0]["messages"]
    assert [message["role"] for message in messages] == ["system", "user"]
    prompt_text = "\n".join(message["content"] for message in messages)
    for marker in PII_MARKERS:
        assert marker not in prompt_text
    assert "UNIQUE-CV-SENTENCE-MARKER" not in prompt_text
    assert "description_clean" not in prompt_text
    assert "description" not in prompt_text
    assert "http://" not in prompt_text and "https://" not in prompt_text
    assert "snippet_redacted" not in prompt_text
    assert extract.redact_pii(prompt_text) == prompt_text
    assert "<cv_query>" in prompt_text and "<offers>" in prompt_text
    user_content = messages[1]["content"]
    query_block = user_content.split("<cv_query>", 1)[1].split("</cv_query>", 1)[0]
    query_payload = json.loads(query_block)
    assert set(query_payload) == {
        "language",
        "skills",
        "years_experience",
        "preferences",
        "taxonomy_version",
    }
    assert query_payload["skills"]
    for skill in query_payload["skills"]:
        assert isinstance(skill, str) and "cv[" not in skill

    poisoned_query = copy.deepcopy(query)
    poisoned_query["skills"] = [
        {"skill": "Python alex.sample@example.invalid", "evidence": {}}
    ] + list(poisoned_query["skills"])[1:]
    transport2, calls2 = _fake_transport(
        json.dumps(_valid_output(report_payload))
    )
    result2 = llm_explain.explain_report(
        report_payload,
        poisoned_query,
        artifact,
        transport=transport2,
        ledger_path=tmp_path / "ledger2.json",
        now_fn=_fixed_now,
    )
    assert result2["status"] == "ok"
    prompt_text2 = "\n".join(
        message["content"] for message in calls2[0]["messages"]
    )
    assert "alex.sample@example.invalid" not in prompt_text2
    assert "[EMAIL]" in prompt_text2


# --- Groundedness / citations ----------------------------------------------
def test_llm_groundedness_valid_citations_record_and_ledger(
    artifact, base_query, base_report, tmp_path
):
    rec0 = base_report["recommendations"][0]
    claims = [
        {"job_id": rec0["job_id"], "field": "matched_skills", "quote": rec0["matched_skills"][0]["skill"]},
        {"job_id": rec0["job_id"], "field": "salary_range", "quote": "no_salary_data"},
    ]
    output = {"status": "ok", "reason": None, "claims": claims}
    response = {
        "content": json.dumps(output),
        "usage": {"input_tokens": 1000, "output_tokens": 50},
    }
    transport, calls = _fake_transport(response)
    ledger = tmp_path / "ledger.json"
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=transport,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "ok"
    assert record["reason"] is None
    assert record["called"] is True
    assert record["citations"] == claims
    assert record["input_tokens"] == 1000
    assert record["output_tokens"] == 50
    expected_cost = ai_cost.unit_cost_eur(
        1000, 50, llm_explain.MODEL, 1.08
    )
    assert record["cost_estimate_eur"] == pytest.approx(round(expected_cost, 8))
    assert record["cost_estimate_eur"] <= 0.05
    assert record["generated_at"] == "2026-12-30T10:15:00Z"
    assert record["model"] == llm_explain.MODEL
    assert record["prompt_version"] == llm_explain.PROMPT_VERSION
    assert record["schema_version"] == llm_explain.SCHEMA_VERSION
    assert record["version_id"] == llm_explain.compute_version_id(
        record["prompt_version"],
        record["schema_version"],
        record["model"],
        record["prompt_hash"],
        record["schema_hash"],
    )
    assert len(calls) == 1
    assert calls[0]["max_tokens"] == 400
    assert calls[0]["schema"]["additionalProperties"] is False
    assert features.scan_forbidden_content(record) == []
    record_json = _canonical_text(record)
    assert extract.redact_pii(record_json) == record_json
    assert str(tmp_path) not in record_json
    ledger_doc = json.loads(ledger.read_text(encoding="utf-8"))
    assert len(ledger_doc["entries"]) == 1
    entry = ledger_doc["entries"][0]
    assert entry["source"] == "cv_recommender"
    assert entry["started_at"] == "2026-12-30T10:15:00Z"
    assert entry["cost_estimate_eur"] == record["cost_estimate_eur"]
    assert entry["version_id"] == record["version_id"]
    assert entry["status"] == "ok"
    assert str(tmp_path) not in ledger.read_text(encoding="utf-8")
    assert extract.redact_pii(ledger.read_text(encoding="utf-8")) == ledger.read_text(
        encoding="utf-8"
    )
    text = llm_explain.format_explanation_text(record)
    assert "estado=válida" in text
    assert "no_salary_data" in text
    assert "llamada=sí" in text
    for marker in PII_MARKERS:
        assert marker not in text and marker not in record_json


def test_llm_citation_rejection_ungrounded_unretrieved_field_and_shape(
    artifact, base_query, base_report, tmp_path
):
    base_claim = _valid_claim(base_report)
    cases = [
        (
            {
                "status": "ok",
                "reason": None,
                "claims": [
                    {"job_id": base_claim["job_id"], "field": "matched_skills", "quote": "Haskell"}
                ],
            },
            "citation_not_grounded",
        ),
        (
            {
                "status": "ok",
                "reason": None,
                "claims": [
                    {"job_id": "synth-offer-01", "field": "matched_skills", "quote": "Python"}
                ],
            },
            "offer_not_retrieved",
        ),
        (
            {
                "status": "ok",
                "reason": None,
                "claims": [
                    {"job_id": "synth-offer-14", "field": "seniority", "quote": "Mid-Senior"}
                ],
            },
            "field_not_allowed",
        ),
        (
            {
                "status": "ok",
                "reason": None,
                "claims": [
                    {"job_id": "synth-offer-06", "field": "matched_skills", "quote": "Python"}
                ],
            },
            "citation_not_grounded",
        ),
        ({"status": "ok", "reason": None, "claims": []}, "invalid_output"),
        (
            {"status": "ok", "reason": "unsupported", "claims": [base_claim]},
            "invalid_output",
        ),
        (
            {"status": "abstained", "reason": "no evidence", "claims": [base_claim]},
            "invalid_output",
        ),
    ]
    for index, (output, expected_reason) in enumerate(cases):
        ledger = tmp_path / f"ledger_{index}.json"
        transport, calls = _fake_transport(json.dumps(output))
        record = llm_explain.explain_report(
            base_report,
            base_query,
            artifact,
            transport=transport,
            ledger_path=ledger,
            now_fn=_fixed_now,
        )
        assert record["status"] == "rejected", expected_reason
        assert record["reason"] == expected_reason
        assert record["citations"] == []
        assert record["called"] is True
        assert record["cost_estimate_eur"] > 0
        assert len(calls) == 1
        assert "Haskell" not in _canonical_text(record)
        ledger_doc = json.loads(ledger.read_text(encoding="utf-8"))
        assert ledger_doc["entries"][0]["status"] == "rejected"
        assert ledger_doc["entries"][0]["reason"] == expected_reason
        text = llm_explain.format_explanation_text(record)
        assert "estado=rechazo" in text
        assert expected_reason in text


def test_llm_groundedness_rejects_forbidden_content_and_invalid_json(
    artifact, base_query, base_report, tmp_path
):
    base_claim = _valid_claim(base_report)
    cases = [
        ("not json at all", "invalid_output"),
        (
            json.dumps(
                {
                    "status": "ok",
                    "reason": None,
                    "claims": [base_claim],
                    "description_clean": "internal",
                }
            ),
            "forbidden_content",
        ),
        (
            json.dumps(
                {
                    "status": "ok",
                    "reason": None,
                    "claims": [
                        {
                            "job_id": base_claim["job_id"],
                            "field": "matched_skills",
                            "quote": "alex.sample@example.invalid",
                        }
                    ],
                }
            ),
            "forbidden_content",
        ),
        (
            json.dumps(
                {
                    "status": "ok",
                    "reason": None,
                    "claims": [
                        {
                            "job_id": base_claim["job_id"],
                            "field": "matched_skills",
                            "quote": "https://example.invalid/x",
                        }
                    ],
                }
            ),
            "forbidden_content",
        ),
        (
            json.dumps(
                {
                    "status": "abstained",
                    "reason": "ver https://example.invalid/x",
                    "claims": [],
                }
            ),
            "forbidden_content",
        ),
        (
            json.dumps(
                {
                    "status": "ok",
                    "reason": None,
                    "claims": [base_claim],
                    "extra": "not allowed",
                }
            ),
            "invalid_output",
        ),
        (
            json.dumps(
                {
                    "status": "ok",
                    "reason": None,
                    "claims": [copy.deepcopy(base_claim), copy.deepcopy(base_claim),
                               copy.deepcopy(base_claim), copy.deepcopy(base_claim)],
                }
            ),
            "invalid_output",
        ),
    ]
    for index, (response, expected_reason) in enumerate(cases):
        ledger = tmp_path / f"ledger_{index}.json"
        transport, _calls = _fake_transport(response)
        record = llm_explain.explain_report(
            base_report,
            base_query,
            artifact,
            transport=transport,
            ledger_path=ledger,
            now_fn=_fixed_now,
        )
        assert record["status"] == "rejected"
        assert record["reason"] == expected_reason
        assert record["called"] is True
        assert record["citations"] == []
        assert json.loads(ledger.read_text(encoding="utf-8"))["entries"][0][
            "reason"
        ] == expected_reason
        assert "alex.sample@example.invalid" not in _canonical_text(record)
        assert "example.invalid" not in _canonical_text(record)


def test_llm_groundedness_accepts_exact_and_normalized_fragments(
    artifact, base_query, base_report, tmp_path
):
    rec0 = base_report["recommendations"][0]
    fragments = [
        {"job_id": rec0["job_id"], "field": "matched_skills", "quote": "google cloud"},
        {"job_id": rec0["job_id"], "field": "matched_skills", "quote": "Python, SQL"},
        {"job_id": rec0["job_id"], "field": "score", "quote": str(rec0["score"])},
        {"job_id": rec0["job_id"], "field": "salary_range", "quote": "no_salary_data"},
    ]
    for index, claim in enumerate(fragments):
        transport, _calls = _fake_transport(
            json.dumps({"status": "ok", "reason": None, "claims": [claim]})
        )
        record = llm_explain.explain_report(
            base_report,
            base_query,
            artifact,
            transport=transport,
            ledger_path=tmp_path / f"ledger_{index}.json",
            now_fn=_fixed_now,
        )
        assert record["status"] == "ok", claim
        assert record["citations"] == [claim]


def test_llm_contract_rejects_incomplete_output_subschemas_and_malformed_output(
    artifact, base_query, base_report, monkeypatch, tmp_path
):
    def build_tampered(tag, mutate):
        target = _copy_llm_config(tmp_path / tag)
        schema_path = target / llm_explain.SCHEMA_FILENAME
        schema_payload = json.loads(schema_path.read_text(encoding="utf-8"))
        mutate(schema_payload["output_schema"])
        schema_text = json.dumps(schema_payload, ensure_ascii=False, indent=2)
        schema_path.write_text(schema_text, encoding="utf-8")
        normalized = schema_text.replace("\r\n", "\n").replace("\r", "\n")
        contract_path = target / llm_explain.CONTRACT_FILENAME
        contract_payload = json.loads(contract_path.read_text(encoding="utf-8"))
        contract_payload["schema_hash"] = hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()
        contract_path.write_text(
            json.dumps(contract_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return target

    mutations = [
        (
            "job_id_empty",
            lambda schema: schema["properties"]["claims"]["items"]["properties"].__setitem__(
                "job_id", {}
            ),
            "job_id",
        ),
        (
            "job_id_no_pattern",
            lambda schema: schema["properties"]["claims"]["items"]["properties"].__setitem__(
                "job_id", {"type": "string", "minLength": 1, "maxLength": 80}
            ),
            "job_id",
        ),
        (
            "quote_no_pattern",
            lambda schema: schema["properties"]["claims"]["items"]["properties"].__setitem__(
                "quote", {"type": "string", "minLength": 1, "maxLength": 120}
            ),
            "quote",
        ),
        (
            "status_no_type",
            lambda schema: schema["properties"].__setitem__(
                "status", {"enum": ["ok", "abstained"]}
            ),
            "status",
        ),
        (
            "claims_no_minitems",
            lambda schema: schema["properties"]["claims"].pop("minItems"),
            "minItems",
        ),
    ]
    for tag, mutate, expected in mutations:
        target = build_tampered(tag, mutate)
        findings = llm_explain.validate_llm_contract(target)
        assert any(expected in finding for finding in findings), (tag, findings)
        with pytest.raises(llm_explain.LlmContractError):
            llm_explain.load_llm_contract(target)

    malformed_outputs = [
        {
            "status": "ok",
            "reason": None,
            "claims": [
                {
                    "job_id": ["synth-offer-12"],
                    "field": "matched_skills",
                    "quote": "Python",
                }
            ],
        },
        {
            "status": "ok",
            "reason": None,
            "claims": [
                {
                    "job_id": base_report["recommendations"][0]["job_id"],
                    "field": ["matched_skills"],
                    "quote": "Python",
                }
            ],
        },
        {"status": "ok", "reason": None, "claims": ["not-an-object"]},
        {"status": "ok", "reason": None, "claims": {"job_id": "x"}},
        {"status": "unexpected", "reason": None, "claims": []},
        {
            "status": "ok",
            "reason": None,
            "claims": [
                {
                    "job_id": base_report["recommendations"][0]["job_id"],
                    "field": "matched_skills",
                    "quote": ["Python"],
                }
            ],
        },
    ]
    monkeypatch.setattr(
        llm_explain, "_validate_instance", lambda instance, node, path: []
    )
    for index, malformed in enumerate(malformed_outputs):
        transport, calls = _fake_transport(json.dumps(malformed))
        record = llm_explain.explain_report(
            base_report,
            base_query,
            artifact,
            transport=transport,
            ledger_path=tmp_path / f"malformed_{index}.json",
            now_fn=_fixed_now,
        )
        assert record["status"] == "rejected"
        assert record["reason"] == "invalid_output"
        assert record["citations"] == []
        assert len(calls) == 1


def test_llm_contract_rejects_non_hashable_required_and_enum_without_traceback(
    artifact, base_query, base_report, capsys, tmp_path
):
    def build_package(tag, mutate):
        package = tmp_path / tag
        shutil.copytree(CONFIG_DIR, package / "config")
        schema_path = package / "config" / llm_explain.SCHEMA_FILENAME
        schema_payload = json.loads(schema_path.read_text(encoding="utf-8"))
        mutate(schema_payload["output_schema"])
        schema_text = json.dumps(schema_payload, ensure_ascii=False, indent=2)
        schema_path.write_text(schema_text, encoding="utf-8")
        normalized = schema_text.replace("\r\n", "\n").replace("\r", "\n")
        contract_path = package / "config" / llm_explain.CONTRACT_FILENAME
        contract_payload = json.loads(contract_path.read_text(encoding="utf-8"))
        contract_payload["schema_hash"] = hashlib.sha256(
            normalized.encode("utf-8")
        ).hexdigest()
        contract_path.write_text(
            json.dumps(contract_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return package

    mutations = [
        (
            "root_required_list",
            lambda schema: schema.__setitem__(
                "required", ["status", ["reason"], "claims"]
            ),
            "required",
        ),
        (
            "status_enum_list",
            lambda schema: schema["properties"]["status"].__setitem__(
                "enum", ["ok", ["abstained"]]
            ),
            "status",
        ),
        (
            "claim_required_list",
            lambda schema: schema["properties"]["claims"]["items"].__setitem__(
                "required", ["job_id", ["field"], "quote"]
            ),
            "obligatorios",
        ),
        (
            "field_enum_list",
            lambda schema: schema["properties"]["claims"]["items"]["properties"][
                "field"
            ].__setitem__("enum", [["matched_skills"], "missing_skills"]),
            "field",
        ),
    ]
    for tag, mutate, expected in mutations:
        package = build_package(tag, mutate)
        findings = llm_explain.validate_llm_contract(package / "config")
        assert any(expected in finding for finding in findings), (tag, findings)
        with pytest.raises(llm_explain.LlmContractError):
            llm_explain.load_llm_contract(package / "config")
        with pytest.raises(llm_explain.LlmContractError):
            llm_explain.explain_report(
                base_report,
                base_query,
                artifact,
                transport=_fake_transport(json.dumps(_valid_output(base_report)))[0],
                ledger_path=tmp_path / f"ledger_{tag}.json",
                now_fn=_fixed_now,
                config_dir=package / "config",
            )
        code, out, err = _run(
            [
                "validate",
                "--config-dir",
                str(package),
                "--artifact",
                str(ARTIFACT_PATH),
            ],
            capsys,
        )
        assert code == 1, (tag, out, err)
        assert "Contrato inválido" in out
        assert expected in out
        assert "Traceback" not in err and "Traceback" not in out


def test_llm_non_utf8_ledger_and_contract_files_fail_controlled(
    artifact, base_query, base_report, capsys, monkeypatch, tmp_path
):
    ledger = tmp_path / "bad_utf8_ledger.json"
    ledger.write_bytes(b"\xff\xfe\x00not-utf8")
    with pytest.raises(llm_explain.LlmLedgerError):
        llm_explain.load_ledger(ledger)
    spy, calls = _fake_transport(json.dumps(_valid_output(base_report)))
    with pytest.raises(llm_explain.LlmLedgerError):
        llm_explain.explain_report(
            base_report,
            base_query,
            artifact,
            transport=spy,
            ledger_path=ledger,
            now_fn=_fixed_now,
        )
    assert calls == []
    monkeypatch.setenv("CV_RECOMMENDER_LLM_LEDGER", str(ledger))
    monkeypatch.setattr(llm_explain, "resolve_transport", lambda *a, **k: spy)
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--explain-llm",
            "--json",
        ],
        capsys,
    )
    assert code == 2
    assert out == ""
    assert "explicación LLM" in err
    assert "UTF-8" in err
    assert "Traceback" not in err
    assert str(tmp_path) not in out + err
    assert calls == []

    for name in (
        llm_explain.CONTRACT_FILENAME,
        llm_explain.PROMPT_FILENAME,
        llm_explain.SCHEMA_FILENAME,
    ):
        tag = name.split(".")[0]
        package = tmp_path / f"non_utf8_{tag}"
        shutil.copytree(CONFIG_DIR, package / "config")
        (package / "config" / name).write_bytes(b"\xff\xfe\x00not-utf8")
        with pytest.raises(llm_explain.LlmContractError) as excinfo:
            llm_explain.load_llm_contract(package / "config")
        assert name in str(excinfo.value)
        assert "UTF-8" in str(excinfo.value)
        with pytest.raises(llm_explain.LlmContractError):
            llm_explain.validate_llm_contract(package / "config")
        code, out, err = _run(
            [
                "validate",
                "--config-dir",
                str(package),
                "--artifact",
                str(ARTIFACT_PATH),
            ],
            capsys,
        )
        assert code == 2, (name, out, err)
        assert "Validación imposible" in err
        assert "Traceback" not in err and "Traceback" not in out
        assert str(tmp_path) not in out + err


def test_llm_ledger_write_failure_keeps_explanation_and_cost_warning(
    artifact, base_query, base_report, capsys, monkeypatch, tmp_path
):
    blocker = tmp_path / "blocked_parent"
    blocker.write_text("not a directory", encoding="utf-8")
    ledger = blocker / "ledger.json"
    assert llm_explain.load_ledger(ledger) == {"ledger_version": 1, "entries": []}

    transport, calls = _fake_transport(json.dumps(_valid_output(base_report)))
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=transport,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "ok"
    assert record["called"] is True
    assert record["citations"] == [_valid_claim(base_report)]
    assert record["cost_estimate_eur"] > 0
    assert record["ledger_status"] == "write_failed"
    assert len(calls) == 1
    assert blocker.is_file()
    warning = llm_explain.ledger_warning_text(record)
    assert warning is not None
    assert "Aviso" in warning and "coste estimado" in warning
    assert "registro_ledger=fallido" in llm_explain.format_explanation_text(record)

    monkeypatch.setenv("CV_RECOMMENDER_LLM_LEDGER", str(ledger))
    transport2, _calls2 = _fake_transport(json.dumps(_valid_output(base_report)))
    monkeypatch.setattr(llm_explain, "resolve_transport", lambda *a, **k: transport2)
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--explain-llm",
            "--json",
        ],
        capsys,
    )
    assert code == 0
    payload = json.loads(out)
    assert payload["explanation"]["status"] == "ok"
    assert payload["explanation"]["ledger_status"] == "write_failed"
    assert payload["explanation"]["cost_estimate_eur"] > 0
    assert payload["explanation_version"] == llm_explain.EXPLANATION_VERSION
    assert "Aviso: no se pudo escribir el registro de coste LLM" in err
    assert "coste estimado de la llamada" in err
    assert str(tmp_path) not in out and str(tmp_path) not in err


# --- Abstention -------------------------------------------------------------
def test_llm_abstention_no_evidence_retrieval_abstained_and_empty_responses(
    artifact, base_query, base_report, tax, tmp_path
):
    no_signal_query = _query_for(
        CV_NO_SIGNAL_TXT.read_text(encoding="utf-8"), tax
    )
    no_signal_report = report.build_report(artifact, no_signal_query, backend="pure")
    assert no_signal_report["abstained"] is True
    ledger = tmp_path / "ledger_none.json"
    spy, calls = _fake_transport(
        json.dumps({"status": "abstained", "reason": "unused", "claims": []})
    )
    record = llm_explain.explain_report(
        no_signal_report,
        no_signal_query,
        artifact,
        transport=spy,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "retrieval_abstained"
    assert record["called"] is False
    assert record["citations"] == []
    assert record["cost_estimate_eur"] == 0.0
    assert calls == []
    assert not ledger.exists()

    empty_report = {"abstained": False, "recommendations": []}
    record = llm_explain.explain_report(
        empty_report,
        base_query,
        artifact,
        transport=spy,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "no_recommendations"
    assert record["called"] is False
    assert not ledger.exists()

    empty_skills_query = copy.deepcopy(base_query)
    empty_skills_query["skills"] = []
    record = llm_explain.explain_report(
        base_report,
        empty_skills_query,
        artifact,
        transport=spy,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "no_cv_skills"
    assert record["called"] is False

    no_fields_report = {"abstained": False, "recommendations": [{"rank": 1, "job_id": "synth-x"}]}
    record = llm_explain.explain_report(
        no_fields_report,
        base_query,
        artifact=None,
        transport=spy,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "insufficient_evidence"
    assert record["called"] is False
    assert calls == []

    poisoned_report = copy.deepcopy(base_report)
    poisoned_report["recommendations"][0]["matched_skills"] = [
        {"skill": "SharedAccessSignature", "offer_field": "skills"}
    ]
    record = llm_explain.explain_report(
        poisoned_report,
        base_query,
        artifact,
        transport=spy,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "prompt_not_safe"
    assert record["called"] is False
    assert calls == []
    assert not ledger.exists()

    for index, response in enumerate(("", {"content": "   "})):
        call_ledger = tmp_path / f"ledger_empty_{index}.json"
        transport, _calls = _fake_transport(response)
        record = llm_explain.explain_report(
            base_report,
            base_query,
            artifact,
            transport=transport,
            ledger_path=call_ledger,
            now_fn=_fixed_now,
        )
        assert record["status"] == "abstained"
        assert record["reason"] == "empty_response"
        assert record["called"] is True
        assert record["cost_estimate_eur"] > 0
        assert call_ledger.exists()

    error_ledger = tmp_path / "ledger_transport_error.json"
    error_transport, _calls = _fake_transport(
        RuntimeError("secret transport details")
    )
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=error_transport,
        ledger_path=error_ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "transport_error"
    assert record["called"] is True
    assert "secret transport details" not in _canonical_text(record)
    assert json.loads(error_ledger.read_text(encoding="utf-8"))["entries"][0][
        "reason"
    ] == "transport_error"

    model_abstained_ledger = tmp_path / "ledger_model_abstained.json"
    transport, _calls = _fake_transport(
        json.dumps({"status": "abstained", "reason": "no evidence", "claims": []})
    )
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=transport,
        ledger_path=model_abstained_ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "model_abstained: no evidence"
    assert record["called"] is True
    assert "no evidence" in _canonical_text(record)
    assert record["citations"] == []
    ledger_doc = json.loads(model_abstained_ledger.read_text(encoding="utf-8"))
    assert ledger_doc["entries"][0]["reason"] == "model_abstained: no evidence"


# --- Cost caps and shared ledger -------------------------------------------
def test_llm_cap_per_call_denies_before_transport_and_validates_limits(
    artifact, base_query, base_report, tmp_path
):
    contract_cfg = llm_explain.load_llm_contract()
    assert 0 < contract_cfg["cap_call_eur"] <= 0.05
    assert 0 < contract_cfg["cap_month_eur"] <= 1.0

    tiny_cap_dir = _copy_llm_config(
        tmp_path, mutate=lambda payload: payload.update({"cap_call_eur": 0.000001})
    )
    assert llm_explain.validate_llm_contract(tiny_cap_dir) == []
    ledger = tmp_path / "cap_ledger.json"
    spy, calls = _fake_transport(json.dumps(_valid_output(base_report)))
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=spy,
        ledger_path=ledger,
        now_fn=_fixed_now,
        config_dir=tiny_cap_dir,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "cap_call_exceeded"
    assert record["called"] is False
    assert record["cost_estimate_eur"] == 0.0
    assert calls == []
    assert not ledger.exists()

    for key, value in (("cap_call_eur", 0.2), ("cap_month_eur", 2.0)):
        bad_dir = _copy_llm_config(
            tmp_path / f"bad_{key}", mutate=lambda payload, k=key, v=value: payload.update({k: v})
        )
        findings = llm_explain.validate_llm_contract(bad_dir)
        assert any(key in finding for finding in findings)
        with pytest.raises(llm_explain.LlmContractError):
            llm_explain.load_llm_contract(bad_dir)


def test_llm_cap_month_shared_with_ai_extraction_and_ledger_semantics(
    artifact, base_query, base_report, tmp_path
):
    entries = [
        _ledger_entry(
            source="ai_extraction",
            started_at="2026-12-05T00:00:00Z",
            cost=0.9999,
        ),
        _ledger_entry(
            source="cv_recommender",
            started_at="2026-11-15T00:00:00Z",
            cost=5.0,
        ),
    ]
    assert llm_explain.month_to_date_eur(entries, now=FIXED_NOW) == pytest.approx(
        0.9999
    )
    ledger = _write_ledger(tmp_path / "shared_ledger.json", entries)
    assert llm_explain.month_to_date_eur(ledger, now=FIXED_NOW) == pytest.approx(
        0.9999
    )
    before = ledger.read_text(encoding="utf-8")
    spy, calls = _fake_transport(json.dumps(_valid_output(base_report)))
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=spy,
        ledger_path=ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "cap_month_exhausted"
    assert record["called"] is False
    assert record["cost_estimate_eur"] == 0.0
    assert calls == []
    assert ledger.read_text(encoding="utf-8") == before

    exhausted = _write_ledger(
        tmp_path / "exhausted_ledger.json",
        [
            _ledger_entry(
                source="ai_extraction",
                started_at="2026-12-10T12:00:00Z",
                cost=1.0,
            )
        ],
    )
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=spy,
        ledger_path=exhausted,
        now_fn=_fixed_now,
    )
    assert record["status"] == "abstained"
    assert record["reason"] == "cap_month_exhausted"
    assert calls == []

    previous_month_ledger = _write_ledger(
        tmp_path / "previous_month_ledger.json",
        [
            _ledger_entry(
                source="ai_extraction",
                started_at="2026-11-30T23:59:59Z",
                cost=1.0,
            )
        ],
    )
    ok_transport, ok_calls = _fake_transport(json.dumps(_valid_output(base_report)))
    record = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=ok_transport,
        ledger_path=previous_month_ledger,
        now_fn=_fixed_now,
    )
    assert record["status"] == "ok"
    assert len(ok_calls) == 1
    document = json.loads(previous_month_ledger.read_text(encoding="utf-8"))
    assert len(document["entries"]) == 2
    assert document["entries"][-1]["source"] == "cv_recommender"
    assert document["entries"][-1]["status"] == "ok"
    assert llm_explain.month_to_date_eur(
        previous_month_ledger, now=FIXED_NOW
    ) == pytest.approx(record["cost_estimate_eur"])


# --- Contract, versioning and validation -----------------------------------
def test_llm_contract_version_deterministic_and_cli_validate(
    artifact, base_query, base_report, capsys, tmp_path
):
    cfg = llm_explain.load_llm_contract()
    prompt_text = (CONFIG_DIR / llm_explain.PROMPT_FILENAME).read_text(
        encoding="utf-8-sig"
    ).replace("\r\n", "\n").replace("\r", "\n")
    schema_text = (CONFIG_DIR / llm_explain.SCHEMA_FILENAME).read_text(
        encoding="utf-8-sig"
    ).replace("\r\n", "\n").replace("\r", "\n")
    prompt_hash = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()
    schema_hash = hashlib.sha256(schema_text.encode("utf-8")).hexdigest()
    assert cfg["prompt_hash"] == prompt_hash
    assert cfg["schema_hash"] == schema_hash
    expected_version = hashlib.sha256(
        "|".join(
            [
                cfg["prompt_version"],
                cfg["schema_version"],
                cfg["model"],
                prompt_hash,
                schema_hash,
            ]
        ).encode("utf-8")
    ).hexdigest()[:16]
    assert (
        llm_explain.compute_version_id(
            cfg["prompt_version"],
            cfg["schema_version"],
            cfg["model"],
            prompt_hash,
            schema_hash,
        )
        == expected_version
    )
    assert llm_explain.validate_llm_contract() == []
    assert len(expected_version) == 16

    first_transport, first_calls = _fake_transport(
        json.dumps(_valid_output(base_report))
    )
    first = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=first_transport,
        ledger_path=tmp_path / "ledger_a.json",
        now_fn=_fixed_now,
    )
    second_transport, second_calls = _fake_transport(
        json.dumps(_valid_output(base_report))
    )
    second = llm_explain.explain_report(
        base_report,
        base_query,
        artifact,
        transport=second_transport,
        ledger_path=tmp_path / "ledger_b.json",
        now_fn=_fixed_now,
    )
    assert first_calls[0]["messages"] == second_calls[0]["messages"]
    assert first == second
    assert first["version_id"] == expected_version
    assert first["prompt_hash"] == prompt_hash
    assert first["schema_hash"] == schema_hash

    default_ledger = llm_explain.resolve_ledger_path()
    assert default_ledger.name == "llm_ledger.json"
    assert REPO_ROOT not in default_ledger.parents

    package = tmp_path / "pkg"
    shutil.copytree(CONFIG_DIR, package / "config")
    argv = [
        "validate",
        "--config-dir",
        str(package),
        "--artifact",
        str(ARTIFACT_PATH),
    ]
    code, out, err = _run(argv, capsys)
    assert code == 0, err
    assert "Contrato válido" in out

    contract_file = package / "config" / llm_explain.CONTRACT_FILENAME
    original = contract_file.read_text(encoding="utf-8")
    tampered = json.loads(original)
    tampered["cap_call_eur"] = 0.2
    contract_file.write_text(
        json.dumps(tampered, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "cap_call_eur" in out
    assert "Contrato inválido" in out

    contract_file.write_text("{not json", encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 2
    assert "Validación imposible" in err

    contract_file.write_text(original, encoding="utf-8")
    (package / "config" / llm_explain.PROMPT_FILENAME).unlink()
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "llm_prompt_v1.md: fichero obligatorio ausente" in out

    tampered_prompt_dir = _copy_llm_config(
        tmp_path / "tampered_prompt",
        mutate=lambda payload: payload.update({"prompt_hash": "0" * 64}),
    )
    findings = llm_explain.validate_llm_contract(tampered_prompt_dir)
    assert any("prompt_hash" in finding for finding in findings)


def test_llm_no_network_imports_are_lazy_and_offline():
    source = (PACKAGE_DIR / "llm_explain.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    allowed_top = {
        "__future__",
        "datetime",
        "hashlib",
        "json",
        "os",
        "re",
        "unicodedata",
        "pathlib",
        "typing",
        "ai_extraction",
        "cv_recommender",
    }
    forbidden = {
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
        "subprocess",
    }
    top = _top_level_imports(tree)
    nested = _nested_imports(tree)
    assert top <= allowed_top, top - allowed_top
    assert top.isdisjoint(forbidden), top & forbidden
    assert nested & forbidden == {"urllib"}
    assert "urllib" in nested

    cli_tree = ast.parse((PACKAGE_DIR / "cli.py").read_text(encoding="utf-8"))
    top_cli_llm_names = set()
    for node in cli_tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "cv_recommender":
            top_cli_llm_names.update(alias.name for alias in node.names)
    assert "llm_explain" not in top_cli_llm_names

    nested_llm_names = set()
    for node in ast.walk(cli_tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for child in ast.walk(node):
                if (
                    isinstance(child, ast.ImportFrom)
                    and child.module == "cv_recommender"
                ):
                    nested_llm_names.update(alias.name for alias in child.names)
    assert "llm_explain" in nested_llm_names

    code = (
        "import sys; "
        f"sys.path.insert(0, {str(NOTEBOOKS_DIR)!r}); "
        "import cv_recommender.llm_explain; "
        "print(int('socket' in sys.modules), int('urllib.request' in sys.modules))"
    )
    completed = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "0 0"
