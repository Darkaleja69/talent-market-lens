"""Offline tests for the local cv-match CLI, privacy, determinism and PDF (spec 017, T-10).

Standard library + pytest only (``pypdf`` is the approved lazy dependency used
by the PDF path). No Spark, network or SQL. Fixtures are synthetic and contain
no real data or PII. Every test name includes one of the official lowercase
``-k`` keywords: privacy, no_network, determinism, report, cli or pdf.
"""
import ast
import builtins
import copy
import importlib.util
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    cli,
    contract,
    evaluate,
    extract,
    features,
    pdf_extract,
    ranking,
    report,
    retrieval,
    salary,
    schema,
    taxonomy,
    training,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS_DIR = REPO_ROOT / "databricks_notebooks"
PACKAGE_DIR = NOTEBOOKS_DIR / "cv_recommender"
CONFIG_DIR = PACKAGE_DIR / "config"
FIXTURE_DIR = PACKAGE_DIR / "fixtures"
BANK_DIR = FIXTURE_DIR / "synthetic_cvs"
ARTIFACT_PATH = BANK_DIR / "artifact_fixture.json"
APPLY_URLS_PATH = BANK_DIR / "apply_urls_fixture.json"
PDF_DIR = BANK_DIR / "pdf"
CV_AE_TXT = BANK_DIR / "cv-ae-en.txt"
CV_NO_SIGNAL_TXT = BANK_DIR / "cv-no-signal-en.txt"
VALID_DIR = FIXTURE_DIR / "valid"
VALID_ARTIFACT = VALID_DIR / "recommender.json"
VALID_META = VALID_DIR / "meta.json"
EVIDENCE_REFERENCE_RE = re.compile(r"^.+ @ cv\[\d+:\d+\]$")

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
PDF_PARITY = [
    ("cv-ae-en-single-column.pdf", "cv-ae-en.txt"),
    ("cv-ml-es-two-columns.pdf", "cv-ml-es.txt"),
    ("cv-de-en-sidebar-timeline.pdf", "cv-de-en.txt"),
    ("cv-ds-ch-table.pdf", "cv-ds-ch.txt"),
    ("cv-da-es-multipage-header-footer.pdf", "cv-da-es.txt"),
    ("cv-de-es-hyphenation.pdf", "cv-de-es.txt"),
    ("cv-no-signal-en-single-column.pdf", "cv-no-signal-en.txt"),
]


@pytest.fixture(scope="module")
def artifact():
    return contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def tax():
    # The frozen CLI fixture artifact/bank keep taxonomy v1; T-17 activates v2
    # by default (covered by the CLI v2 artifact tests).
    return taxonomy.load_taxonomy(taxonomy_version="v1")


@pytest.fixture(scope="module")
def apply_urls():
    return contract.loads_strict(APPLY_URLS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def manifest_by_file():
    manifest = contract.loads_strict(
        (BANK_DIR / "manifest.json").read_text(encoding="utf-8")
    )
    return {case["file"]: case for case in manifest["cases"]}


def _run(argv, capsys):
    code = cli.main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _expected_report(artifact, cv_text, *, apply_urls=None, top_k=None):
    redacted = extract.redact_pii(cv_text)
    query = extract.extract_cv(
        redacted, taxonomy.load_taxonomy(taxonomy_version="v1")
    ).to_cv_query()
    return report.build_report(
        artifact,
        query,
        apply_urls=apply_urls,
        top_k=top_k,
        backend="pure",
    )


def _pdf_generator():
    path = PDF_DIR / "generate_pdf_fixtures.py"
    spec = importlib.util.spec_from_file_location("cv_pdf_generator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _normalize_recommendation(record):
    normalized = copy.deepcopy(record)
    for item in normalized["matched_skills"]:
        item.pop("cv_evidence_redacted", None)
    return normalized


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


# --- CLI match and report ---------------------------------------------------
def test_cli_match_json_report_matches_core_and_apply_urls(
    artifact, apply_urls, capsys
):
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--apply-urls",
            str(APPLY_URLS_PATH),
            "--json",
        ],
        capsys,
    )
    assert code == 0
    assert err == ""
    payload = json.loads(out)
    expected = _expected_report(
        artifact, CV_AE_TXT.read_text(encoding="utf-8"), apply_urls=apply_urls
    )
    assert payload == expected
    assert out == report.report_to_json(expected) + "\n"
    assert payload["report_version"] == report.REPORT_VERSION
    assert payload["model_version"] == artifact["model_version"]
    assert payload["data_date"] == artifact["data_date"]
    assert payload["top_k"] == 5
    assert len(payload["recommendations"]) == 5
    assert payload["abstained"] is False
    for index, item in enumerate(payload["recommendations"], start=1):
        assert item["rank"] == index
        assert schema.validate_recommendation(item) == []
        assert item["apply_url"] == apply_urls[item["job_id"]]
        assert item["apply_url"].startswith("https://example.invalid/offers/")
        for matched in item["matched_skills"]:
            assert EVIDENCE_REFERENCE_RE.match(matched["cv_evidence_redacted"])
        assert schema.validate_salary_range(item["salary_range"]) == []
    assert payload["skill_spans"]
    assert all(set(span) == {"skill", "start", "end"} for span in payload["skill_spans"])


def test_cli_match_human_report_contains_required_sections(capsys):
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--apply-urls",
            str(APPLY_URLS_PATH),
        ],
        capsys,
    )
    assert code == 0
    assert err == ""
    assert "Informe cv-match" in out
    assert f"model_version={contract.loads_strict(ARTIFACT_PATH.read_text(encoding='utf-8'))['model_version']}" in out
    assert "data_date=2026-12-16" in out
    assert "top_k=5" in out
    assert "skills coincidentes:" in out
    assert "skills ausentes:" in out
    assert "desglose:" in out
    assert "salario:" in out
    assert "enlace: https://example.invalid/offers/synth-offer-12" in out
    assert "score=" in out
    assert "Analytics engineer with experience" not in out
    assert "built Data Engineering pipelines" not in out


def test_cli_match_abstains_without_signal_and_top_k_override(capsys):
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_NO_SIGNAL_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--json",
        ],
        capsys,
    )
    assert code == 0
    assert err == ""
    payload = json.loads(out)
    assert payload["abstained"] is True
    assert payload["reason"]
    assert payload["recommendations"] == []
    assert payload["skill_spans"] == []

    code, out, err = _run(
        ["match", "--cv", str(CV_NO_SIGNAL_TXT), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 0
    assert "Abstención:" in out
    assert "recomendaciones=0" in out

    code, out, err = _run(
        [
            "match",
            "--cv",
            str(CV_AE_TXT),
            "--artifact",
            str(ARTIFACT_PATH),
            "--top-k",
            "3",
            "--json",
        ],
        capsys,
    )
    assert code == 0
    payload = json.loads(out)
    assert payload["top_k"] == 3
    assert len(payload["recommendations"]) == 3


def test_cli_match_accepts_positional_cv_and_rejects_bad_top_k(capsys):
    code, out, err = _run(
        ["match", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH), "--json"],
        capsys,
    )
    assert code == 0
    assert json.loads(out)["recommendations"]

    for bad in ("0", "51"):
        code, out, err = _run(
            [
                "match",
                "--cv",
                str(CV_AE_TXT),
                "--artifact",
                str(ARTIFACT_PATH),
                "--top-k",
                bad,
            ],
            capsys,
        )
        assert code == 2
        assert out == ""
        assert "Recomendación imposible" in err
        assert "--top-k" in err


def test_cli_match_exit_codes_for_input_and_validation_errors(
    artifact, capsys, tmp_path
):
    empty = tmp_path / "empty.txt"
    empty.write_text("", encoding="utf-8")
    non_utf8 = tmp_path / "bad.txt"
    non_utf8.write_bytes(b"\xff\xfe\x00\x80")
    artifact_with_forbidden = copy.deepcopy(artifact)
    artifact_with_forbidden["description" + "_clean"] = "synthetic"
    forbidden_path = tmp_path / "forbidden.json"
    forbidden_path.write_text(
        json.dumps(artifact_with_forbidden, ensure_ascii=False), encoding="utf-8"
    )
    bad_urls = tmp_path / "bad_urls.json"
    bad_urls.write_text('{"synth-offer-01": 123}', encoding="utf-8")
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not json", encoding="utf-8")

    cases = [
        (
            ["match", "--cv", str(tmp_path / "missing.txt"), "--artifact", str(ARTIFACT_PATH)],
            2,
            "no se pudo leer el CV",
        ),
        (
            ["match", "--cv", str(empty), "--artifact", str(ARTIFACT_PATH)],
            2,
            "vacío",
        ),
        (
            ["match", "--cv", str(non_utf8), "--artifact", str(ARTIFACT_PATH)],
            2,
            "UTF-8",
        ),
        (
            ["match", "--cv", str(CV_AE_TXT), "--artifact", str(tmp_path / "missing.json")],
            2,
            "no se pudo leer el artefacto",
        ),
        (
            ["match", "--cv", str(CV_AE_TXT), "--artifact", str(malformed)],
            2,
            "no se pudo leer el artefacto",
        ),
        (
            ["match", "--cv", str(CV_AE_TXT), "--artifact", str(forbidden_path)],
            1,
            "Artefacto inválido",
        ),
        (
            [
                "match",
                "--cv",
                str(CV_AE_TXT),
                "--artifact",
                str(ARTIFACT_PATH),
                "--apply-urls",
                str(bad_urls),
            ],
            2,
            "mapa de enlaces inválido",
        ),
        (
            [
                "match",
                "--cv",
                str(CV_AE_TXT),
                "--artifact",
                str(ARTIFACT_PATH),
                "--apply-urls",
                str(tmp_path / "missing_urls.json"),
            ],
            2,
            "mapa de enlaces inválido",
        ),
        (
            ["match", "--artifact", str(ARTIFACT_PATH)],
            2,
            "falta la ruta del CV",
        ),
    ]
    for argv, expected_code, expected_message in cases:
        code, out, err = _run(argv, capsys)
        assert code == expected_code, argv
        assert out == "", argv
        assert expected_message in err, (argv, err)

    # argparse rejects missing required --artifact with exit code 2.
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["match", "--cv", str(CV_AE_TXT)])
    assert excinfo.value.code == 2


def test_cli_model_info_reports_artifact_summary(capsys, tmp_path):
    code, out, err = _run(
        ["model", "info", "--artifact", str(ARTIFACT_PATH), "--json"], capsys
    )
    assert code == 0
    assert err == ""
    info = json.loads(out)
    assert info["model_version"] == "v20261216-1a2b3c4d"
    assert info["data_date"] == "2026-12-16"
    assert info["gate_status"] == "challenger"
    assert info["ranking_version"] == "ranking_v2"
    assert info["taxonomy_version"] == "v1"
    assert info["offers_indexed"] == 16
    assert info["skill_vocab_size"] == 95
    assert info["role_vocab_size"] == 7
    assert info["meta_validated"] is False
    assert str(ARTIFACT_PATH) not in out

    code, out, err = _run(
        [
            "model",
            "info",
            "--artifact",
            str(VALID_ARTIFACT),
            "--meta",
            str(VALID_META),
            "--json",
        ],
        capsys,
    )
    assert code == 0
    assert json.loads(out)["meta_validated"] is True

    code, out, err = _run(
        ["model", "info", "--artifact", str(ARTIFACT_PATH)], capsys
    )
    assert code == 0
    assert "Información del modelo:" in out
    assert "model_version=" in out

    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    code, out, err = _run(["model", "info", "--artifact", str(bad)], capsys)
    assert code == 2
    assert "Información de modelo imposible" in err
    code, out, err = _run(
        ["model", "info", "--artifact", str(tmp_path / "missing.json")], capsys
    )
    assert code == 2


def test_cli_validate_checks_new_recommender_configs(capsys, tmp_path):
    package = tmp_path / "pkg"
    (package / "config").mkdir(parents=True)
    for name in (
        "contract_v1.json",
        "retrieval_v1.json",
        "rerank_v1.json",
        "salary_v1.json",
    ):
        shutil.copyfile(CONFIG_DIR / name, package / "config" / name)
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

    (package / "config" / "rerank_v1.json").write_text(
        '{"rerank_version": "rerank_v1"}', encoding="utf-8"
    )
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "rerank_v1.json" in out

    (package / "config" / "rerank_v1.json").write_text("{not json", encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 2
    assert "Validación imposible" in err

    shutil.copyfile(CONFIG_DIR / "rerank_v1.json", package / "config" / "rerank_v1.json")
    (package / "config" / "salary_v1.json").unlink()
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "salary_v1.json: fichero obligatorio ausente" in out

    partial = tmp_path / "partial"
    (partial / "config").mkdir(parents=True)
    shutil.copyfile(CONFIG_DIR / "contract_v1.json", partial / "config" / "contract_v1.json")
    code, out, err = _run(
        [
            "validate",
            "--config-dir",
            str(partial),
            "--artifact",
            str(ARTIFACT_PATH),
        ],
        capsys,
    )
    assert code == 0


def test_cli_validate_checks_v2_configs_and_corpus_policy(capsys, tmp_path):
    package = tmp_path / "pkg"
    (package / "config").mkdir(parents=True)
    valid_files = (
        "contract_v1.json",
        "retrieval_v1.json",
        "rerank_v1.json",
        "salary_v1.json",
        "taxonomy_v1.json",
        "skill_aliases_v1.json",
        "taxonomy_v2.json",
        "skill_aliases_v2.json",
        "corpus_policy_v1.json",
    )
    for name in valid_files:
        shutil.copyfile(CONFIG_DIR / name, package / "config" / name)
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

    # v2 taxonomy present but aliases missing -> invalid (not a crash).
    (package / "config" / "skill_aliases_v2.json").unlink()
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "skill_aliases_v2.json" in out
    shutil.copyfile(
        CONFIG_DIR / "skill_aliases_v2.json",
        package / "config" / "skill_aliases_v2.json",
    )

    # Conflicting v2 alias -> finding with conflict details.
    aliases_path = package / "config" / "skill_aliases_v2.json"
    aliases_payload = json.loads(aliases_path.read_text(encoding="utf-8"))
    aliases_payload["aliases"]["Python"].append("aprendizaje automatico")
    aliases_path.write_text(
        json.dumps(aliases_payload, ensure_ascii=False), encoding="utf-8"
    )
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "conflicto" in out and "aprendizaje automatico" in out
    assert "Machine Learning" in out and "Python" in out
    shutil.copyfile(
        CONFIG_DIR / "skill_aliases_v2.json",
        package / "config" / "skill_aliases_v2.json",
    )

    # Invalid corpus policy values -> finding; invalid JSON -> fatal rc 2.
    policy_path = package / "config" / "corpus_policy_v1.json"
    policy_payload = json.loads(policy_path.read_text(encoding="utf-8"))
    policy_payload["window_days"] = 0
    policy_path.write_text(
        json.dumps(policy_payload, ensure_ascii=False), encoding="utf-8"
    )
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "corpus_policy_v1.json.window_days" in out
    policy_path.write_text("{not json", encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 2
    assert "Validación imposible" in err

    # Without the optional v2/policy files the v1-only package still validates.
    clean = tmp_path / "v1-only"
    (clean / "config").mkdir(parents=True)
    for name in (
        "contract_v1.json",
        "retrieval_v1.json",
        "rerank_v1.json",
        "salary_v1.json",
        "taxonomy_v1.json",
        "skill_aliases_v1.json",
    ):
        shutil.copyfile(CONFIG_DIR / name, clean / "config" / name)
    code, out, err = _run(
        [
            "validate",
            "--config-dir",
            str(clean),
            "--artifact",
            str(ARTIFACT_PATH),
        ],
        capsys,
    )
    assert code == 0, err
    assert "Contrato válido" in out


def test_cli_eval_default_splits_help_and_v2_bank(capsys, tmp_path):
    report_path = tmp_path / "default_report.json"
    code = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--report",
            str(report_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.err
    report = json.loads(report_path.read_text(encoding="utf-8"))
    expected = evaluate.evaluate_bank(
        evaluate.load_bank(BANK_DIR),
        contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8")),
        taxonomy.load_taxonomy(taxonomy_version="v1"),
        evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1"),
    ).report
    assert report == expected
    # Default selection is calibration + validation (never test implicitly).
    assert report["metrics"]["recall_at_10"] == pytest.approx(0.95, abs=1e-6)
    assert report["metrics"]["skill_coverage"] == pytest.approx(0.783505, abs=1e-6)
    assert report["passed"] is False
    assert report["failures"] == ["skill_coverage=0.783505 < mínimo 0.8"]

    test_report_path = tmp_path / "test_report.json"
    code = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--split",
            "test",
            "--report",
            str(test_report_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.err
    test_report = json.loads(test_report_path.read_text(encoding="utf-8"))
    expected_test = evaluate.evaluate_bank(
        evaluate.load_bank(BANK_DIR),
        contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8")),
        taxonomy.load_taxonomy(taxonomy_version="v1"),
        evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1"),
        splits=["test"],
    ).report
    assert test_report == expected_test
    assert test_report["metrics"]["recall_at_10"] == pytest.approx(1.0, abs=1e-6)
    assert test_report["metrics"]["precision_at_5"] == pytest.approx(
        0.36, abs=1e-6
    )

    # The synthetic bank v2 evaluates through the CLI with explicit validation.
    code = cli.main(
        [
            "eval",
            "--bank",
            str(FIXTURE_DIR / "synthetic_cvs_v2"),
            "--artifact",
            str(ARTIFACT_PATH),
            "--split",
            "validation",
            "--diagnostics",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert "bank_version=synthetic_cvs_v2" in captured.out
    assert "Selección: splits=validation" in captured.out

    with pytest.raises(SystemExit) as excinfo:
        cli.main(["eval", "--help"])
    assert excinfo.value.code == 0
    help_text = capsys.readouterr().out
    assert "eval_splits" in help_text
    assert "calibration + validation" in help_text
    assert "eval without --split uses the bank eval_splits" in (cli.__doc__ or "")


def test_cli_eval_regression_with_fixture_artifact(capsys):
    code, out, err = _run(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--split",
            "calibration",
            "--split",
            "validation",
            "--split",
            "test",
            "--require-thresholds",
        ],
        capsys,
    )
    assert code == 0, err
    assert "Evaluación válida" in out
    assert "umbrales cumplidos" in out


# --- Report format details --------------------------------------------------
def test_report_text_formats_ok_salary_with_range_and_coverage(artifact, tax):
    cv_text = CV_AE_TXT.read_text(encoding="utf-8")
    query = extract.extract_cv(extract.redact_pii(cv_text), tax).to_cv_query()
    salary_config = salary.get_default_salary_config()
    salary_config["segment_fields"] = ["seniority"]
    payload = report.build_report(
        artifact, query, salary_config=salary_config, backend="pure"
    )
    statuses = [item["salary_range"]["status"] for item in payload["recommendations"]]
    assert "ok" in statuses
    text = cli._format_match_report(payload)
    assert "salario: " in text
    assert " EUR " in text
    assert "mediana=" in text
    assert "cobertura=" in text
    assert "abstención" in text
    assert "enlace: no disponible" in text


# --- Privacy ----------------------------------------------------------------
def test_privacy_redaction_happens_before_extraction_and_output(
    monkeypatch, capsys, tmp_path
):
    cv_path = tmp_path / "cv.txt"
    cv_path.write_text(PII_CV_TEXT, encoding="utf-8")
    calls = []
    original_redact = extract.redact_pii
    original_extract = extract.extract_cv

    def wrapped_redact(text):
        result = original_redact(text)
        calls.append(("redact", result))
        return result

    def wrapped_extract(text, *args, **kwargs):
        calls.append(("extract", text))
        return original_extract(text, *args, **kwargs)

    monkeypatch.setattr(extract, "redact_pii", wrapped_redact)
    monkeypatch.setattr(extract, "extract_cv", wrapped_extract)
    argv = [
        "match",
        "--cv",
        str(cv_path),
        "--artifact",
        str(ARTIFACT_PATH),
        "--apply-urls",
        str(APPLY_URLS_PATH),
        "--json",
    ]
    code, out, err = _run(argv, capsys)
    assert code == 0, err
    assert calls[0][0] == "redact"
    assert calls[1][0] == "extract"
    passed_text = calls[1][1]
    for marker in (
        "alex.sample@example.invalid",
        "+34 600 000 000",
        "https://example.invalid/profile",
        "12345678Z",
    ):
        assert marker not in passed_text
    for marker in ("[EMAIL]", "[PHONE]", "[URL]", "[ID]"):
        assert marker in passed_text
    combined = out + err
    for marker in PII_MARKERS:
        assert marker not in combined
    assert "UNIQUE-CV-SENTENCE-MARKER" not in combined
    payload = json.loads(out)
    assert payload["recommendations"]
    assert all(
        item["apply_url"].startswith("https://example.invalid/offers/")
        for item in payload["recommendations"]
    )

    code, out, err = _run(
        [
            "match",
            "--cv",
            str(cv_path),
            "--artifact",
            str(ARTIFACT_PATH),
            "--apply-urls",
            str(APPLY_URLS_PATH),
        ],
        capsys,
    )
    assert code == 0
    combined = out + err
    for marker in PII_MARKERS:
        assert marker not in combined
    assert "UNIQUE-CV-SENTENCE-MARKER" not in combined
    assert "enlace: https://example.invalid/offers/" in out


def test_privacy_no_cv_persistence_or_temp_files(monkeypatch, capsys, tmp_path):
    cv_path = tmp_path / "cv.txt"
    cv_path.write_text(CV_AE_TXT.read_text(encoding="utf-8"), encoding="utf-8")
    before_tmp = sorted(path.name for path in tmp_path.iterdir())
    before_package = sorted(path.name for path in PACKAGE_DIR.iterdir())

    def blocked(*args, **kwargs):
        raise AssertionError("escritura inesperada durante match")

    monkeypatch.setattr(Path, "write_text", blocked)
    monkeypatch.setattr(Path, "write_bytes", blocked)
    monkeypatch.setattr(tempfile, "mkstemp", blocked)
    monkeypatch.setattr(tempfile, "NamedTemporaryFile", blocked)
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(cv_path),
            "--artifact",
            str(ARTIFACT_PATH),
            "--json",
        ],
        capsys,
    )
    assert code == 0, err
    assert json.loads(out)["recommendations"]
    assert sorted(path.name for path in tmp_path.iterdir()) == before_tmp
    assert sorted(path.name for path in PACKAGE_DIR.iterdir()) == before_package


def test_privacy_errors_do_not_leak_cv_path_or_content(capsys, tmp_path):
    pii_path = tmp_path / "alex.sample@example.invalid.pdf"
    pii_path.write_text(PII_CV_TEXT, encoding="utf-8")
    code, out, err = _run(
        ["match", "--cv", str(pii_path), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 2
    assert out == ""
    assert "no es un PDF válido" in err
    for marker in PII_MARKERS:
        assert marker not in out + err
    missing = tmp_path / "missing-alex.sample@example.invalid.txt"
    code, out, err = _run(
        ["match", "--cv", str(missing), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 2
    assert "no se pudo leer el CV" in err
    assert "alex.sample@example.invalid" not in err


def test_privacy_pdf_pii_redacted_and_not_echoed(capsys, tmp_path):
    generator = _pdf_generator()
    page = generator._Page()
    page.text(50, 780, "Nombre: Alex Sample")
    page.text(50, 760, "Email: alex.sample@example.invalid")
    page.text(50, 740, "Teléfono: +34 600 000 000")
    page.text(50, 720, "Web: https://example.invalid/profile")
    page.text(50, 700, "Perfil: experiencia en Python, SQL y Spark.")
    pdf_path = tmp_path / "cv.pdf"
    pdf_path.write_bytes(generator.build_pdf([page]))
    code, out, err = _run(
        [
            "match",
            "--cv",
            str(pdf_path),
            "--artifact",
            str(ARTIFACT_PATH),
            "--json",
        ],
        capsys,
    )
    assert code == 0, err
    payload = json.loads(out)
    assert payload["recommendations"]
    for marker in PII_MARKERS:
        assert marker not in out + err
    extracted_skills = {span["skill"] for span in payload["skill_spans"]}
    assert {"Python", "SQL", "Spark"} <= extracted_skills


# --- Determinism ------------------------------------------------------------
def test_determinism_same_input_same_bytes_for_text_json_and_pdf(capsys):
    commands = [
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH), "--json"],
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH)],
        [
            "match",
            "--cv",
            str(PDF_DIR / "cv-ae-en-single-column.pdf"),
            "--artifact",
            str(ARTIFACT_PATH),
            "--json",
        ],
    ]
    for argv in commands:
        code, out_first, err_first = _run(argv, capsys)
        assert code == 0, err_first
        code, out_second, err_second = _run(argv, capsys)
        assert code == 0, err_second
        assert out_first == out_second
        assert err_first == err_second == ""


def test_determinism_across_hash_seeds_subprocess(artifact, apply_urls):
    outputs = {}

    def run(extra_args, seed):
        env = dict(__import__("os").environ)
        env["PYTHONHASHSEED"] = seed
        env["PYTHONUTF8"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        completed = subprocess.run(
            [
                sys.executable,
                str(PACKAGE_DIR / "cli.py"),
                "match",
                "--cv",
                str(CV_AE_TXT),
                "--artifact",
                str(ARTIFACT_PATH),
                *extra_args,
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert completed.returncode == 0, completed.stderr
        return completed.stdout

    for extra_args in ([], ["--json"]):
        key = tuple(extra_args)
        first = run(extra_args, "1")
        second = run(extra_args, "987654321")
        assert first == second
        outputs[key] = first
    json_payload = json.loads(outputs[("--json",)].decode("utf-8"))
    expected = _expected_report(
        artifact, CV_AE_TXT.read_text(encoding="utf-8")
    )
    assert json_payload == expected
    assert outputs[("--json",)].decode("utf-8").strip() == report.report_to_json(
        expected
    )
    assert "Informe cv-match" in outputs[()].decode("utf-8")


def test_cli_utf8_output_redirected_without_forced_env_subprocess(tmp_path):
    urls_path = tmp_path / "apply_urls_utf8.json"
    urls_path.write_text(
        json.dumps(
            {
                "synth-offer-12": "https://example.invalid/offers/synth-offer-12/α",
                "synth-offer-06": "https://example.invalid/offers/synth-offer-06",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    env = dict(__import__("os").environ)
    for name in ("PYTHONUTF8", "PYTHONIOENCODING", "PYTHONLEGACYWINDOWSSTDIO"):
        env.pop(name, None)

    def run(extra_args):
        completed = subprocess.run(
            [
                sys.executable,
                str(PACKAGE_DIR / "cli.py"),
                "match",
                "--cv",
                str(CV_AE_TXT),
                "--artifact",
                str(ARTIFACT_PATH),
                "--apply-urls",
                str(urls_path),
                *extra_args,
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            timeout=60,
        )
        assert completed.returncode == 0, completed.stderr
        assert completed.stderr == b""
        return completed.stdout

    first = run([])
    second = run([])
    assert first == second
    text = first.decode("utf-8")
    assert "Informe cv-match" in text
    assert "abstención" in text
    assert "—" in text
    assert "https://example.invalid/offers/synth-offer-12/α" in text

    payload = json.loads(run(["--json"]).decode("utf-8"))
    assert payload["recommendations"][0]["apply_url"].endswith("/α")


# --- No network -------------------------------------------------------------
def test_no_network_cli_match_with_socket_blocked(monkeypatch, capsys):
    def blocked(*args, **kwargs):
        raise AssertionError("no debe haber red en modo determinista")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    for cv_path in (
        CV_AE_TXT,
        PDF_DIR / "cv-ae-en-single-column.pdf",
    ):
        code, out, err = _run(
            [
                "match",
                "--cv",
                str(cv_path),
                "--artifact",
                str(ARTIFACT_PATH),
                "--json",
            ],
            capsys,
        )
        assert code == 0, err
        assert json.loads(out)["model_version"] == "v20261216-1a2b3c4d"
    code, out, err = _run(
        ["model", "info", "--artifact", str(ARTIFACT_PATH), "--json"], capsys
    )
    assert code == 0


def test_no_network_cli_match_does_not_import_numpy(monkeypatch, capsys):
    real_import = builtins.__import__

    def blocked_import(name, *args, **kwargs):
        root = name.split(".")[0]
        if root in {"numpy", "socket", "urllib", "requests", "httpx", "aiohttp", "mlflow"}:
            raise AssertionError(f"import prohibido: {name}")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked_import)
    code, out, err = _run(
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
    assert code == 0, err
    assert json.loads(out)["recommendations"]


def test_no_network_cli_imports_are_offline_and_pypdf_lazy():
    allowed_top = {
        "cli.py": {"__future__", "argparse", "json", "sys", "pathlib", "cv_recommender"},
        "pdf_extract.py": {"__future__", "io", "re", "collections"},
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
    for filename, allowed in allowed_top.items():
        source = (PACKAGE_DIR / filename).read_text(encoding="utf-8")
        tree = ast.parse(source)
        top = _top_level_imports(tree)
        nested = _nested_imports(tree)
        assert top <= allowed, (filename, top - allowed)
        assert top.isdisjoint(forbidden), (filename, top & forbidden)
        assert nested.isdisjoint(forbidden), (filename, nested & forbidden)
    pdf_tree = ast.parse((PACKAGE_DIR / "pdf_extract.py").read_text(encoding="utf-8"))
    assert "pypdf" not in _top_level_imports(pdf_tree)
    assert "pypdf" in _nested_imports(pdf_tree)


# --- PDF --------------------------------------------------------------------
def test_pdf_fixture_matrix_parity_skills_labels_and_report(
    tax, artifact, manifest_by_file
):
    for pdf_name, txt_name in PDF_PARITY:
        pdf_text = pdf_extract.extract_pdf_text((PDF_DIR / pdf_name).read_bytes())
        txt_text = (BANK_DIR / txt_name).read_text(encoding="utf-8")
        pdf_result = extract.extract_cv(extract.redact_pii(pdf_text), tax)
        txt_result = extract.extract_cv(extract.redact_pii(txt_text), tax)
        assert set(pdf_result.skill_names) == set(txt_result.skill_names), pdf_name
        assert sorted(pdf_result.skill_names) == sorted(txt_result.skill_names), pdf_name
        assert pdf_result.language == txt_result.language, pdf_name
        assert pdf_result.unknown_rate == txt_result.unknown_rate, pdf_name
        case = manifest_by_file[txt_name]
        assert set(pdf_result.skill_names) == set(case["expected_skills"]), pdf_name
        assert pdf_result.language == case["language"], pdf_name
        pdf_report = report.build_report(
            artifact, pdf_result.to_cv_query(), backend="pure"
        )
        txt_report = report.build_report(
            artifact, txt_result.to_cv_query(), backend="pure"
        )
        assert pdf_report["abstained"] == txt_report["abstained"] is case["expect_abstention"]
        assert [item["job_id"] for item in pdf_report["recommendations"]] == [
            item["job_id"] for item in txt_report["recommendations"]
        ], pdf_name
        assert [item["score"] for item in pdf_report["recommendations"]] == [
            item["score"] for item in txt_report["recommendations"]
        ], pdf_name


def test_pdf_cli_matrix_matches_txt_recommendations(capsys):
    for pdf_name, txt_name in PDF_PARITY:
        code, pdf_out, pdf_err = _run(
            [
                "match",
                "--cv",
                str(PDF_DIR / pdf_name),
                "--artifact",
                str(ARTIFACT_PATH),
                "--apply-urls",
                str(APPLY_URLS_PATH),
                "--json",
            ],
            capsys,
        )
        assert code == 0, pdf_err
        code, txt_out, txt_err = _run(
            [
                "match",
                "--cv",
                str(BANK_DIR / txt_name),
                "--artifact",
                str(ARTIFACT_PATH),
                "--apply-urls",
                str(APPLY_URLS_PATH),
                "--json",
            ],
            capsys,
        )
        assert code == 0, txt_err
        pdf_payload = json.loads(pdf_out)
        txt_payload = json.loads(txt_out)
        assert pdf_payload["abstained"] == txt_payload["abstained"], pdf_name
        assert pdf_payload["reason"] == txt_payload["reason"], pdf_name
        assert [
            _normalize_recommendation(item)
            for item in pdf_payload["recommendations"]
        ] == [
            _normalize_recommendation(item)
            for item in txt_payload["recommendations"]
        ], pdf_name
        assert {span["skill"] for span in pdf_payload["skill_spans"]} == {
            span["skill"] for span in txt_payload["skill_spans"]
        }, pdf_name


def test_pdf_extraction_strips_repeated_furniture_and_joins_hyphenation():
    multipage_pdf = PDF_DIR / "cv-da-es-multipage-header-footer.pdf"
    text = pdf_extract.extract_pdf_text(multipage_pdf.read_bytes())
    for marker in (
        "Currículum sintético de prueba",
        "Documento sintético sin datos personales",
        "Página 1 de 2",
        "Página 2 de 2",
    ):
        assert marker not in text
    assert "comunicación y gestión de stakeholders" in text
    assert "Español nativo, inglés avanzado." in text

    hyphen_pdf = PDF_DIR / "cv-de-es-hyphenation.pdf"
    raw_text = "\n".join(
        page.extract_text() or ""
        for page in __import__("pypdf").PdfReader(
            __import__("io").BytesIO(hyphen_pdf.read_bytes())
        ).pages
    )
    assert re.search(r"[^\W\d_]-\s*\n\s*[^\W\d_]", raw_text)
    cleaned = pdf_extract.extract_pdf_text(hyphen_pdf.read_bytes())
    assert "Databricks" in cleaned
    assert "experiencia" in cleaned
    assert not re.search(r"[^\W\d_]-\s*\n\s*[^\W\d_]", cleaned)


def test_pdf_single_page_keeps_isolated_numbers_and_multipage_strips_them():
    generator = _pdf_generator()
    single = generator._Page()
    single.text(50, 810, "2024")
    single.text(50, 780, "Python SQL Spark")
    single_text = pdf_extract.extract_pdf_text(generator.build_pdf([single]))
    assert "2024" in single_text
    assert "Python SQL Spark" in single_text

    first = generator._Page()
    first.text(50, 810, "1")
    first.text(50, 780, "Python SQL Spark")
    second = generator._Page()
    second.text(50, 810, "2")
    second.text(50, 780, "Excel Tableau Power BI")
    multi_lines = pdf_extract.extract_pdf_text(
        generator.build_pdf([first, second])
    ).splitlines()
    assert "1" not in multi_lines
    assert "2" not in multi_lines
    assert "Python SQL Spark" in multi_lines
    assert "Excel Tableau Power BI" in multi_lines


def test_cli_text_file_mentioning_pdf_header_is_processed_as_text(
    capsys, tmp_path
):
    mention = tmp_path / "mention.txt"
    mention.write_text(
        "note: this mentions %PDF- in text and Python SQL Spark\n",
        encoding="utf-8",
    )
    assert pdf_extract.looks_like_pdf(mention.read_bytes()) is False
    assert pdf_extract.looks_like_pdf(b"\xef\xbb\xbf \n%PDF-1.4\n") is True
    prefixed = tmp_path / "prefixed.txt"
    prefixed.write_text(
        "%PDF-1.4 note with Python SQL Spark\n", encoding="utf-8"
    )
    for path in (mention, prefixed):
        code, out, err = _run(
            [
                "match",
                "--cv",
                str(path),
                "--artifact",
                str(ARTIFACT_PATH),
                "--json",
            ],
            capsys,
        )
        assert code == 0, err
        payload = json.loads(out)
        assert {"Python", "SQL", "Spark"} <= {
            span["skill"] for span in payload["skill_spans"]
        }


def test_pdf_fixtures_are_pii_free_and_match_generator_bytes():
    generator = _pdf_generator()
    for filename in generator.FIXTURES:
        pdf_bytes = (PDF_DIR / filename).read_bytes()
        assert pdf_bytes.startswith(b"%PDF-")
        assert pdf_bytes == generator.build_pdf(generator.FIXTURES[filename]())
        text = pdf_extract.extract_pdf_text(pdf_bytes)
        assert extract.redact_pii(text) == text, filename
        assert "@" not in text
        assert "http://" not in text and "https://" not in text
        assert not re.search(r"(?<!\d)\d{9}(?!\d)", text)


def test_pdf_errors_are_clear_and_missing_pypdf_is_reported(
    capsys, tmp_path, monkeypatch
):
    generator = _pdf_generator()
    blank_pdf = generator.build_pdf([generator._Page()])
    with pytest.raises(pdf_extract.PdfExtractError) as excinfo:
        pdf_extract.extract_pdf_text(blank_pdf)
    assert "texto extraíble" in str(excinfo.value)
    assert "OCR" in str(excinfo.value)

    blank_path = tmp_path / "blank.pdf"
    blank_path.write_bytes(blank_pdf)
    code, out, err = _run(
        ["match", "--cv", str(blank_path), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 2
    assert out == ""
    assert "texto extraíble" in err

    fake_path = tmp_path / "fake.pdf"
    fake_path.write_bytes(b"not a pdf")
    code, out, err = _run(
        ["match", "--cv", str(fake_path), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 2
    assert "no es un PDF válido" in err

    empty_path = tmp_path / "empty.pdf"
    empty_path.write_bytes(b"")
    code, out, err = _run(
        ["match", "--cv", str(empty_path), "--artifact", str(ARTIFACT_PATH)],
        capsys,
    )
    assert code == 2
    assert "vacío" in err

    broken_path = tmp_path / "broken.pdf"
    broken_path.write_bytes(b"%PDF-1.4\nbroken")
    with pytest.raises(pdf_extract.PdfExtractError):
        pdf_extract.extract_pdf_text(broken_path.read_bytes())

    oversized = b"%PDF-" + b"0" * pdf_extract.PDF_MAX_BYTES
    with pytest.raises(pdf_extract.PdfExtractError) as excinfo:
        pdf_extract.extract_pdf_text(oversized)
    assert "límite" in str(excinfo.value)

    real_import = builtins.__import__

    def blocked_import(name, *args, **kwargs):
        if name == "pypdf" or name.startswith("pypdf."):
            raise ImportError("pypdf unavailable")
        return real_import(name, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "__import__", blocked_import)
        with pytest.raises(pdf_extract.PdfExtractError) as excinfo:
            pdf_extract.extract_pdf_text(blank_pdf)
    assert "pypdf" in str(excinfo.value)


# --- Calibration CLI and v2 configs (T-15) ---------------------------------
def _cli_calibration_fixture(tmp_path):
    offers = json.loads(
        (FIXTURE_DIR / "offers" / "synthetic_offers.json").read_text(encoding="utf-8")
    )
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    fields = (
        "job_id",
        "role_category",
        "skills",
        "seniority",
        "country",
        "work_mode",
        "salary_min_eur",
        "salary_max_eur",
    )
    lines = [
        json.dumps(
            {key: offer[key] for key in fields if key in offer},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        for offer in offers
    ]
    payload = "\n".join(lines) + "\n"
    (corpus / "profiles.jsonl").write_text(payload, encoding="utf-8", newline="\n")
    (corpus / "manifest.json").write_text(
        json.dumps({"profiles": len(offers), "data_date": "2026-12-16"}),
        encoding="utf-8",
        newline="\n",
    )
    loaded_taxonomy = taxonomy.load_taxonomy(taxonomy_version="v1")

    def case(identifier, cv_text, split, mismatch=False):
        extracted = sorted(extract.extract_cv(cv_text, loaded_taxonomy).skill_names)
        return {
            "id": identifier,
            "text": cv_text,
            "entry": {
                "id": identifier,
                "split": split,
                "language": "en",
                "style": "prose",
                "kind": "signal",
                "expected_role": "Data Engineer",
                "expected_seniority": "Mid-Senior",
                "expected_country": "Spain",
                "expected_skills": ["Excel"] if mismatch else extracted,
                "expected_abstention": False,
                "years_experience": 4,
            },
        }

    cases = [
        case("cal-1", "Python SQL Spark", "calibration"),
        case("val-1", "Python SQL Spark", "validation"),
        case("test-1", "Python SQL", "test", mismatch=True),
    ]
    bank = tmp_path / "bank"
    bank.mkdir()
    (bank / "cvs.jsonl").write_text(
        "\n".join(
            json.dumps(
                {"content": item["text"], "id": item["id"]},
                sort_keys=True,
                separators=(",", ":"),
            )
            for item in cases
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    (bank / "manifest.json").write_text(
        json.dumps(
            {
                "bank_version": "tmp_cli_calibration_bank",
                "holdout_seed": 20261227,
                "cases": [item["entry"] for item in cases],
                "eval_splits": ["calibration", "validation"],
                "relevance_rule": "skills_role_bounded_v1",
                "cvs_file": "cvs.jsonl",
                "taxonomy_version": "v1",
            },
            indent=2,
        ),
        encoding="utf-8",
        newline="\n",
    )
    grid = evaluate.load_calibration_grid(
        CONFIG_DIR, grid_version="calibration_grid_v2"
    )
    grid["candidates"] = [grid["candidates"][0], grid["candidates"][1]]
    grid["budget"] = {
        "max_candidates": 2,
        "max_feature_variants": 1,
        "max_validation_candidates": 1,
    }
    grid["selection"]["max_validation_candidates"] = 1
    grid["selection"]["min_segment_n"] = 1
    grid_path = tmp_path / "grid.json"
    grid_path.write_text(json.dumps(grid), encoding="utf-8")
    return corpus, bank, grid_path


def test_cli_calibrate_report_is_canonical_and_never_measures_test(tmp_path, capsys):
    # The harness defaults to the grid backing the persisted selection.
    assert evaluate.CALIBRATION_DEFAULT_GRID_VERSION == "calibration_grid_v2b"
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["calibrate", "--help"])
    assert excinfo.value.code == 0
    help_output = capsys.readouterr().out
    assert "calibration_grid_v2b.json" in help_output
    assert "calibration_grid_v2.json" in help_output
    corpus, bank, grid_path = _cli_calibration_fixture(tmp_path)
    first_path = tmp_path / "calibration_report_1.json"
    base_argv = [
        "calibrate",
        "--config-dir",
        str(PACKAGE_DIR),
        "--corpus",
        str(corpus),
        "--bank",
        str(bank),
        "--grid",
        str(grid_path),
    ]
    code = cli.main(base_argv + ["--output", str(first_path)])
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert "Calibración válida" in captured.out
    assert "test_medido=false" in captured.out
    payload = first_path.read_bytes()
    second_path = tmp_path / "calibration_report_2.json"
    code = cli.main(base_argv + ["--output", str(second_path)])
    capsys.readouterr()
    assert code == 0
    assert second_path.read_bytes() == payload
    report = json.loads(payload.decode("utf-8"))
    assert report["test_split_measured"] is False
    assert report["splits_used"] == ["calibration", "validation"]
    assert report["bank_cases_excluded"] == {"test": 1}
    assert report["bank_cases_used"] == {"calibration": 1, "validation": 1}
    assert "test-1" not in payload.decode("utf-8")
    assert payload == contract.canonical_json_bytes(report)
    code = cli.main(base_argv)
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip().encode("utf-8") == payload
    assert "Calibración válida" in captured.err
    code, out, err = _run(
        [
            "calibrate",
            "--config-dir",
            str(PACKAGE_DIR),
            "--corpus",
            str(corpus),
            "--bank",
            str(tmp_path / "missing-bank"),
            "--grid",
            str(grid_path),
        ],
        capsys,
    )
    assert code == 2
    assert "Calibración imposible" in err
    bad_grid = tmp_path / "bad_grid.json"
    bad_grid.write_text('{"grid_version": "calibration_grid_v2"}', encoding="utf-8")
    code, out, err = _run(
        base_argv[:-1] + [str(bad_grid)],
        capsys,
    )
    assert code == 2
    assert "rejilla de calibración inválida" in err


def test_cli_validate_checks_thresholds_and_publish_v2(capsys, tmp_path):
    package = tmp_path / "pkg"
    config_dir = package / "config"
    shutil.copytree(CONFIG_DIR, config_dir)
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

    thresholds_path = config_dir / "thresholds_v2.json"
    original = thresholds_path.read_text(encoding="utf-8")
    payload = json.loads(original)
    payload["baseline"]["splits"] = ["calibration", "test"]
    thresholds_path.write_text(json.dumps(payload), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "thresholds_v2.json" in out and "test" in out
    thresholds_path.write_text(original, encoding="utf-8")

    publish_path = config_dir / "publish_v2.json"
    original_publish = publish_path.read_text(encoding="utf-8")
    publish_payload = json.loads(original_publish)
    publish_payload["champion_comparison"]["recall_at_10"]["tolerance"] = -0.1
    publish_path.write_text(json.dumps(publish_payload), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "publish_v2.json" in out
    publish_path.write_text(original_publish, encoding="utf-8")

    unknown = json.loads(original)
    unknown["thresholds_version"] = "thresholds_v3"
    thresholds_path.write_text(json.dumps(unknown), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "thresholds_v2.json" in out
    thresholds_path.write_text(original, encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 0, err


def test_cli_match_and_eval_follow_artifact_ranking_version(tmp_path, capsys):
    compat = copy.deepcopy(
        contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8"))
    )
    compat["ranking_version"] = "ranking_v1"
    compat["model"]["ranking_weights"]["version"] = "ranking_v1"
    compat["content_sha256"] = contract.content_hash(compat)
    compat_path = tmp_path / "compat_recommender.json"
    compat_path.write_bytes(contract.canonical_json_bytes(compat))

    code, out, err = _run(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(ARTIFACT_PATH), "--json"],
        capsys,
    )
    assert code == 0, err
    v2_payload = json.loads(out)
    assert v2_payload["ranking_version"] == "ranking_v2"
    assert v2_payload["retrieval_version"] == "retrieval_v2"
    assert v2_payload["rerank_version"] == "rerank_v2"
    code, out, err = _run(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(compat_path), "--json"],
        capsys,
    )
    assert code == 0, err
    v1_payload = json.loads(out)
    assert v1_payload["ranking_version"] == "ranking_v1"
    assert v1_payload["retrieval_version"] == "retrieval_v1"
    assert v1_payload["rerank_version"] == "rerank_v1"

    report_path = tmp_path / "compat_eval.json"
    code, out, err = _run(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(compat_path),
            "--split",
            "validation",
            "--report",
            str(report_path),
        ],
        capsys,
    )
    assert code == 0, err
    expected = evaluate.evaluate_bank(
        evaluate.load_bank(BANK_DIR),
        compat,
        taxonomy.load_taxonomy(taxonomy_version="v1"),
        evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1"),
        splits=["validation"],
        retrieval_config=retrieval.load_retrieval_config(CONFIG_DIR, "retrieval_v1"),
        rerank_config=ranking.load_rerank_config(CONFIG_DIR, "rerank_v1"),
    ).report
    assert json.loads(report_path.read_text(encoding="utf-8")) == expected


def test_cli_match_and_eval_active_v2_artifact_defaults(tmp_path, capsys):
    offers = json.loads(
        (FIXTURE_DIR / "offers" / "synthetic_offers.json").read_text(encoding="utf-8")
    )
    tax_v2 = taxonomy.load_taxonomy(taxonomy_version="v2")
    thresholds_v2 = evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v2")
    artifact, raw = training.build_calibration_artifact(
        offers,
        tax_v2,
        features_config=features.load_features_config(CONFIG_DIR, "v2"),
        ranking_config=training.load_ranking_config(CONFIG_DIR, "ranking_v2"),
        thresholds_config=thresholds_v2,
        contract_config=contract.load_config(PACKAGE_DIR),
        bank_version="synthetic_cvs_v2",
        data_date="2026-12-16",
        backend="pure",
    )
    artifact_path = tmp_path / "v2_recommender.json"
    artifact_path.write_bytes(raw)
    code, out, err = _run(
        ["match", "--cv", str(CV_AE_TXT), "--artifact", str(artifact_path), "--json"],
        capsys,
    )
    assert code == 0, err
    payload = json.loads(out)
    assert payload["ranking_version"] == "ranking_v2"
    assert payload["retrieval_version"] == "retrieval_v2"
    assert payload["rerank_version"] == "rerank_v2"
    query = extract.extract_cv(
        extract.redact_pii(CV_AE_TXT.read_text(encoding="utf-8")), tax_v2
    ).to_cv_query()
    assert payload == report.build_report(artifact, query, backend="pure")
    report_path = tmp_path / "v2_eval.json"
    code = cli.main(
        [
            "eval",
            "--bank",
            str(FIXTURE_DIR / "synthetic_cvs_v2"),
            "--artifact",
            str(artifact_path),
            "--split",
            "validation",
            "--report",
            str(report_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert "thresholds_version=thresholds_v2" in captured.out
    eval_report = json.loads(report_path.read_text(encoding="utf-8"))
    assert eval_report["thresholds_version"] == "thresholds_v2"
    assert eval_report["bank_version"] == "synthetic_cvs_v2"


def test_cli_eval_accepts_versioned_v2_configs_and_rejects_invalid(tmp_path, capsys):
    report_path = tmp_path / "v2_eval_report.json"
    code = cli.main(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--split",
            "validation",
            "--retrieval-config",
            str(CONFIG_DIR / "retrieval_v2.json"),
            "--rerank-config",
            str(CONFIG_DIR / "rerank_v2.json"),
            "--report",
            str(report_path),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0, captured.err
    assert "Evaluación válida" in captured.out
    report = json.loads(report_path.read_text(encoding="utf-8"))
    expected = evaluate.evaluate_bank(
        evaluate.load_bank(BANK_DIR),
        contract.loads_strict(ARTIFACT_PATH.read_text(encoding="utf-8")),
        taxonomy.load_taxonomy(taxonomy_version="v1"),
        evaluate.load_thresholds_config(CONFIG_DIR, "thresholds_v1"),
        splits=["validation"],
        retrieval_config=json.loads(
            (CONFIG_DIR / "retrieval_v2.json").read_text(encoding="utf-8")
        ),
        rerank_config=json.loads(
            (CONFIG_DIR / "rerank_v2.json").read_text(encoding="utf-8")
        ),
    ).report
    assert report["metrics"] == expected["metrics"]
    bad_retrieval = tmp_path / "bad_retrieval.json"
    bad_retrieval.write_text('{"retrieval_version": "retrieval_v1"}', encoding="utf-8")
    code, out, err = _run(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--split",
            "validation",
            "--retrieval-config",
            str(bad_retrieval),
        ],
        capsys,
    )
    assert code == 2
    assert "config de retrieval inválida" in err
    bad_rerank = tmp_path / "bad_rerank.json"
    bad_rerank.write_text('{"rerank_version": "rerank_v2"}', encoding="utf-8")
    code, out, err = _run(
        [
            "eval",
            "--bank",
            str(BANK_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--split",
            "validation",
            "--rerank-config",
            str(bad_rerank),
        ],
        capsys,
    )
    assert code == 2
    assert "config de rerank inválida" in err


def test_cli_validate_checks_v2_configs_grid_and_selection_record(capsys, tmp_path):
    package = tmp_path / "pkg"
    config_dir = package / "config"
    config_dir.mkdir(parents=True)
    for name in (
        "contract_v1.json",
        "features_v1.json",
        "ranking_v1.json",
        "retrieval_v1.json",
        "rerank_v1.json",
        "salary_v1.json",
        "taxonomy_v1.json",
        "skill_aliases_v1.json",
        "features_v2.json",
        "ranking_v2.json",
        "retrieval_v2.json",
        "rerank_v2.json",
        "calibration_grid_v2.json",
        "calibration_grid_v2b.json",
        "calibration_selection_v2.json",
    ):
        shutil.copyfile(CONFIG_DIR / name, config_dir / name)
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
    (config_dir / "rerank_v2.json").write_text(
        '{"rerank_version": "rerank_v2"}', encoding="utf-8"
    )
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "rerank_v2.json" in out
    shutil.copyfile(CONFIG_DIR / "rerank_v2.json", config_dir / "rerank_v2.json")
    (config_dir / "ranking_v2.json").write_text("{not json", encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 2
    assert "Validación imposible" in err
    shutil.copyfile(CONFIG_DIR / "ranking_v2.json", config_dir / "ranking_v2.json")
    (config_dir / "features_v2.json").write_text(
        '{"features_version": "v2"}', encoding="utf-8"
    )
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "features_v2.json" in out
    shutil.copyfile(CONFIG_DIR / "features_v2.json", config_dir / "features_v2.json")
    grid_path = config_dir / "calibration_grid_v2.json"
    grid_payload = json.loads(grid_path.read_text(encoding="utf-8"))
    grid_payload["allowed_splits"] = ["calibration", "test"]
    grid_path.write_text(json.dumps(grid_payload), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "allowed_splits" in out
    shutil.copyfile(CONFIG_DIR / "calibration_grid_v2.json", grid_path)
    # Unknown base config version in a grid -> finding.
    grid_payload = json.loads(grid_path.read_text(encoding="utf-8"))
    for candidate in grid_payload["candidates"]:
        if candidate["id"] == "features_dim8":
            candidate["features"] = "features_v9"
    grid_path.write_text(json.dumps(grid_payload), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "calibration_grid_v2.json.candidates[" in out
    assert "config base no soportada" in out
    shutil.copyfile(CONFIG_DIR / "calibration_grid_v2.json", grid_path)
    selection_path = config_dir / "calibration_selection_v2.json"
    selection_payload = json.loads(selection_path.read_text(encoding="utf-8"))
    selection_payload["report_sha256"] = "not-a-hash"
    selection_path.write_text(json.dumps(selection_payload), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "calibration_selection_v2.json" in out
    # Forged grid hash and unknown selected candidate -> findings (cross-check
    # against the referenced grid and the persisted v2 configs).
    original_selection = (
        CONFIG_DIR / "calibration_selection_v2.json"
    ).read_text(encoding="utf-8")
    forged = json.loads(original_selection)
    forged["grid_sha256"] = "0" * 64
    selection_path.write_text(json.dumps(forged), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "grid_sha256" in out
    forged = json.loads(original_selection)
    forged["selected_candidate"] = "no_existe"
    selection_path.write_text(json.dumps(forged), encoding="utf-8")
    code, out, err = _run(argv, capsys)
    assert code == 1
    assert "selected_candidate" in out
    shutil.copyfile(
        CONFIG_DIR / "calibration_selection_v2.json", selection_path
    )
    code, out, err = _run(argv, capsys)
    assert code == 0, err
