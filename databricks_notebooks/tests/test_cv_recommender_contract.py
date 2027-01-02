"""Offline tests for the CV recommender contract, validators and base CLI (spec 017, T-02).

Standard library + pytest only; no Spark, no network. Fixtures are synthetic and
contain no real data, PII or credentials. Test names follow the ``-k`` filters
documented in specs/017-CV-Recommender/spec.md and convergence.md: contract,
artifact, meta, profile, query, recommendation, eval, convergence and cli.
"""
import copy
import datetime
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv_recommender import (  # noqa: E402
    cli,
    contract,
    convergence,
    evaluate,
    features,
    ranking,
    retrieval,
    schema,
    training,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = REPO_ROOT / "databricks_notebooks" / "cv_recommender"
CONFIG_PATH = PACKAGE_DIR / "config" / "contract_v1.json"
VALID_DIR = PACKAGE_DIR / "fixtures" / "valid"
ARTIFACT_PATH = VALID_DIR / "recommender.json"
META_PATH = VALID_DIR / "meta.json"
SPEC_CONVERGENCE = REPO_ROOT / "specs" / "017-CV-Recommender" / "convergence.md"
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "cv_recommender"
PENDING_CONVERGENCE = FIXTURES / "convergence_pending.md"
GREEN_CONVERGENCE = FIXTURES / "convergence_green.md"
TODAY = datetime.date(2026, 12, 26)
FORBIDDEN_KEY = "description" + "_clean"
VALID_SHA = "a" * 64


@pytest.fixture(scope="module")
def config():
    return contract.load_config(PACKAGE_DIR)


def _load_valid():
    artifact = json.loads(ARTIFACT_PATH.read_text(encoding="utf-8"))
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    raw = ARTIFACT_PATH.read_bytes()
    return artifact, meta, raw


def _resign(artifact):
    artifact["content_sha256"] = contract.content_hash(artifact)
    return artifact


def _artifact_errors(config, mutator=None, resign=True, raw_bytes="valid", today=TODAY):
    artifact, _, raw = _load_valid()
    if mutator is not None:
        mutator(artifact)
    if resign:
        _resign(artifact)
    if raw_bytes == "valid":
        raw_bytes = raw
    return contract.validate_artifact(artifact, config, raw_bytes=raw_bytes, today=today)


def _pair_errors(config, meta_mutator=None, artifact_mutator=None, today=TODAY):
    artifact, meta, raw = _load_valid()
    if artifact_mutator is not None:
        artifact_mutator(artifact)
        _resign(artifact)
    if meta_mutator is not None:
        meta_mutator(meta)
    return contract.validate_pair(artifact, meta, raw, config, today=today)


def _has_error(errors, *fragments):
    for error in errors:
        if all(fragment.lower() in error.lower() for fragment in fragments):
            return True
    return False


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _matrix(states=None, evidences=None, commands=None, missing=(), duplicate=None, notes=False):
    states = states or {}
    evidences = evidences or {}
    commands = commands or {}
    lines = [
        "# Convergencia (fixture temporal)",
        "",
        "| RF | Criterio resumido | Comando / prueba | Evidencia | Estado |",
        "|---|---|---|---|---|",
    ]
    for number in range(1, 18):
        rf = f"RF-{number}"
        if rf in missing:
            continue
        state = states.get(rf, "Pendiente")
        command = commands.get(rf, "pytest -q")
        evidence = evidences.get(rf, "evidence/fixture.md")
        note = " `[NO VERIFICADO]` runtime" if notes and rf == "RF-8" else ""
        lines.append(f"| {rf} criterio | criterio | {command} | {evidence} | {state}{note} |")
        if duplicate == rf:
            lines.append(f"| {rf} criterio | criterio | {command} | {evidence} | {state}{note} |")
    return "\n".join(lines) + "\n"


def _write_matrix(tmp_path, name="convergence.md", **kwargs):
    path = tmp_path / name
    path.write_text(_matrix(**kwargs), encoding="utf-8")
    return path


# --- config and valid fixtures --------------------------------------------
def test_loads_strict_rejects_duplicate_keys_and_non_finite_values():
    with pytest.raises(ValueError):
        contract.loads_strict('{"a": 1, "a": 2}')
    with pytest.raises(ValueError):
        contract.loads_strict('{"a": NaN}')
    with pytest.raises(ValueError):
        contract.loads_strict('{"a": Infinity}')
    assert contract.loads_strict('{"a": 1}') == {"a": 1}


def test_config_declares_fixed_t02_decisions(config):
    assert contract.validate_config(config) == []
    assert contract.config_path(PACKAGE_DIR) == CONFIG_PATH
    assert config["schema_version"] == 1
    assert config["ops_table"] == "ops.recommender_runs"
    assert config["versioned_artifact_path"] == (
        "gold/recommender_model/<version>/recommender.json"
    )
    assert config["versioned_meta_path"] == "gold/recommender_model/<version>/meta.json"
    assert config["public_artifact_path"] == "${var.export_prefix}/recommender.json"
    assert config["limits"]["artifact_max_bytes"] == 2_097_152
    assert config["limits"]["meta_max_bytes"] == 65_536
    assert config["model_version_pattern"] == r"^v\d{8}-[0-9a-f]{8}$"
    assert config["gate_statuses"] == ["promoted", "challenger", "rejected"]
    assert config["required_rfs"] == [f"RF-{number}" for number in range(1, 18)]
    assert "offer_index" not in config["model_required"]
    assert "offer_index" in config["model_allowlist"]
    assert FORBIDDEN_KEY in config["forbidden_keys"]
    assert "description" in config["forbidden_key_prefixes"]
    assert config["vocabulary_key_exemptions"] == ["sas"]
    phone_digits = next(
        item for item in config["value_patterns"] if item["name"] == "phone_digits"
    )
    assert phone_digits["numeric_only"] is True
    assert phone_digits["regex"] == r"(?<![\d.])\d{9}(?![\d.])"


def test_valid_fixture_passes_artifact_meta_and_pair(config):
    artifact, meta, raw = _load_valid()
    assert contract.validate_artifact(artifact, config, raw_bytes=raw, today=TODAY) == []
    assert contract.validate_meta(meta, config, today=TODAY) == []
    assert contract.validate_pair(artifact, meta, raw, config, today=TODAY) == []
    assert meta["artifact_sha256"] == hashlib.sha256(raw).hexdigest()
    assert meta["size_bytes"] == len(raw)
    assert meta["content_sha256"] == artifact["content_sha256"]
    assert contract.content_hash(artifact) == artifact["content_sha256"]


# --- artifact allowlist and denylist --------------------------------------
def test_artifact_unknown_top_level_key_is_rejected(config):
    errors = _artifact_errors(config, lambda artifact: artifact.update({"extra": 1}))
    assert _has_error(errors, "extra", "no permitida")


def test_artifact_missing_required_key_is_rejected(config):
    errors = _artifact_errors(config, lambda artifact: artifact.pop("seed"))
    assert _has_error(errors, "seed", "obligatoria")


def test_artifact_rejects_forbidden_keys_at_any_level(config):
    forbidden = [
        FORBIDDEN_KEY,
        "description_text",
        "raw_description",
        "title",
        "company_name",
        "job_url",
        "email",
        "must_have_evidence",
        "ai_evidence",
        "raw_text",
        "token",
        "api_key",
        "sas",
        "local_path",
        "created_by",
    ]
    for key in forbidden:
        def mutator(artifact, key=key):
            artifact["model"]["offer_index"][0][key] = "dato"
        errors = _artifact_errors(config, mutator)
        assert _has_error(errors, key, "prohibida"), (key, errors)


def test_artifact_unknown_model_subkey_is_rejected(config):
    errors = _artifact_errors(
        config, lambda artifact: artifact["model"].update({"free_text": "x"})
    )
    assert _has_error(errors, "free_text", "subclave no permitida")


def test_artifact_offer_index_rejects_source_scraper(config):
    assert "source_scraper" not in contract.OFFER_INDEX_ALLOWED
    errors = _artifact_errors(
        config,
        lambda artifact: artifact["model"]["offer_index"][0].update(
            {"source_scraper": "fixture"}
        ),
    )
    assert _has_error(errors, "source_scraper", "no permitido"), errors
    artifact, _, _ = _load_valid()
    for entry in artifact["model"]["offer_index"]:
        assert "source_scraper" not in entry


def test_artifact_forbidden_value_shapes_are_rejected(config):
    cases = [
        ("newline", "linea uno\nlinea dos", "saltos de línea"),
        ("long", "x" * 121, "supera 120"),
        ("url", "https://example.invalid/modelo", "url_scheme"),
        ("email", "analyst@example.invalid", "email"),
        ("phone", "000000000", "phone"),
        ("sas_sig", "sig" + "=" + "0" * 16, "sas_signature_parameter"),
        ("sas_sv", "sv" + "=" + "2026-12-16", "sas_sv_parameter"),
        ("sas_sp", "sp" + "=r", "sas_sp_parameter"),
        ("sas_token", "Shared" + "Access" + "Signature", "sas_token"),
        ("account_key", "Account" + "Key=" + "0" * 16, "account_key"),
        ("blob_endpoint", "Blob" + "Endpoint=" + "example.invalid", "blob_endpoint"),
        ("bearer", "Bearer " + "0" * 12, "bearer_token"),
        ("databricks_token", "dap" + "i" + "123", "databricks_token_prefix"),
        (
            "windows_path",
            "C:" + "\\" + "Users" + "\\" + "demo",
            "windows_path",
        ),
        ("user_path", "/Users/" + "demo", "user_path"),
        ("private_key", "-----" + "BEGIN" + " PRIVATE KEY-----", "private_key"),
        ("internal_marker", FORBIDDEN_KEY, "internal_marker"),
    ]
    for name, value, pattern_name in cases:
        errors = _artifact_errors(
            config, lambda artifact, value=value: artifact.update({"taxonomy_version": value})
        )
        assert _has_error(errors, pattern_name), (name, errors)


def test_meta_rejects_forbidden_keys_and_values(config):
    errors = _pair_errors(config, lambda meta: meta.update({"notes": "x"}))
    assert _has_error(errors, "notes", "no permitida")
    errors = _pair_errors(config, lambda meta: meta.update({"email": "a@example.invalid"}))
    assert _has_error(errors, "email", "prohibida")
    errors = _pair_errors(
        config, lambda meta: meta.update({"taxonomy_version": "linea\nlinea"})
    )
    assert _has_error(errors, "saltos de línea")
    errors = _pair_errors(config, lambda meta: meta.pop("artifact_sha256"))
    assert _has_error(errors, "artifact_sha256", "obligatoria")
    errors = _pair_errors(config, lambda meta: meta.update({"previous_version": "v1"}))
    assert _has_error(errors, "previous_version")


def test_legitimate_skill_names_do_not_trigger_false_positives(config):
    def mutator(artifact):
        artifact["model"]["skill_vocab"] = [
            {"id": 1, "name": "Python", "category": "Programming Languages"},
            {"id": 2, "name": "C++", "category": "Programming Languages"},
            {"id": 3, "name": "C#", "category": "Programming Languages"},
            {"id": 4, "name": "Node.js", "category": "Frameworks & Web"},
            {"id": 5, "name": "Power BI", "category": "BI & Analytics"},
            {"id": 6, "name": "SAS", "category": "BI & Analytics"},
        ]
        artifact["model"]["skill_aliases"] = {
            "Python": ["python", "py"],
            "C++": ["cpp"],
            "C#": ["csharp"],
            "Node.js": ["node", "nodejs"],
            "Power BI": ["power bi", "powerbi"],
        }

    errors = _artifact_errors(config, mutator)
    assert errors == []


# --- artifact fields, hashes and size -------------------------------------
def test_artifact_content_sha256_must_match_recalculated_hash(config):
    def mutator(artifact):
        artifact["gate_metrics"]["recall_at_10"] = 0.1

    errors = _artifact_errors(config, mutator, resign=False)
    assert _has_error(errors, "content_sha256", "no coincide")
    errors = _artifact_errors(
        config,
        lambda artifact: artifact.update({"content_sha256": "abc"}),
        resign=False,
    )
    assert _has_error(errors, "content_sha256")


def test_artifact_schema_version_and_model_version_are_checked(config):
    cases = [
        ("schema_version", 2, "schema_version"),
        ("schema_version", "1", "schema_version"),
        ("model_version", "20261216-1a2b3c4d", "model_version"),
        ("model_version", "v20261216-XYZ", "model_version"),
        ("model_version", 123, "model_version"),
    ]
    for key, value, expected in cases:
        errors = _artifact_errors(
            config, lambda artifact, key=key, value=value: artifact.update({key: value})
        )
        assert _has_error(errors, expected), (key, value, errors)


def test_artifact_data_date_format_and_future_are_checked(config):
    errors = _artifact_errors(config, lambda artifact: artifact.update({"data_date": "16-12-2026"}))
    assert _has_error(errors, "data_date", "YYYY-MM-DD")
    errors = _artifact_errors(config, lambda artifact: artifact.update({"data_date": "2099-01-01"}))
    assert _has_error(errors, "data_date", "posterior")
    errors = _artifact_errors(
        config,
        lambda artifact: artifact.update({"data_date": "2026-12-27"}),
        today=datetime.date(2026, 12, 26),
    )
    assert _has_error(errors, "data_date", "posterior")
    errors = _artifact_errors(
        config,
        lambda artifact: artifact.update({"data_date": "2026-12-26"}),
        today=datetime.date(2026, 12, 26),
    )
    assert errors == []


def test_artifact_timestamp_and_git_commit_are_checked(config):
    errors = _artifact_errors(
        config, lambda artifact: artifact.update({"trained_at": "2026-12-16 02:30:00"})
    )
    assert _has_error(errors, "trained_at", "UTC")
    errors = _artifact_errors(
        config, lambda artifact: artifact.update({"trained_at": "2026-12-16T02:30:00+02:00"})
    )
    assert _has_error(errors, "trained_at", "UTC")
    errors = _artifact_errors(config, lambda artifact: artifact.update({"git_commit": "xyz"}))
    assert _has_error(errors, "git_commit")


def test_artifact_gate_status_and_numeric_metrics_are_checked(config):
    errors = _artifact_errors(config, lambda artifact: artifact.update({"gate_status": "passed"}))
    assert _has_error(errors, "gate_status")
    errors = _artifact_errors(
        config, lambda artifact: artifact.update({"gate_metrics": {"recall_at_10": "alta"}})
    )
    assert _has_error(errors, "gate_metrics", "recall_at_10", "número")
    errors = _artifact_errors(
        config, lambda artifact: artifact.update({"embedding_dim": 0})
    )
    assert _has_error(errors, "embedding_dim")


def test_artifact_and_meta_size_budgets_are_enforced(config):
    _, meta, _ = _load_valid()
    artifact, _, _ = _load_valid()
    too_big = b"{" + b" " * 2_097_152
    errors = contract.validate_artifact(artifact, config, raw_bytes=too_big, today=TODAY)
    assert _has_error(errors, "presupuesto", "2097152")
    errors = contract.validate_meta(meta, config, raw_bytes=b" " * 65_537, today=TODAY)
    assert _has_error(errors, "presupuesto", "65536")


def test_meta_incoherent_pair_is_rejected(config):
    cases = [
        ("artifact_sha256", "0" * 64, "artifact_sha256"),
        ("size_bytes", 1, "size_bytes"),
        ("model_version", "v20261217-deadbeef", "model_version"),
        ("content_sha256", "0" * 64, "content_sha256"),
        ("schema_version", 2, "schema_version"),
        ("data_date", "2026-12-17", "data_date"),
    ]
    for key, value, expected in cases:
        errors = _pair_errors(
            config, lambda meta, key=key, value=value: meta.update({key: value})
        )
        assert _has_error(errors, expected, "coherencia") or _has_error(errors, key), (
            key,
            errors,
        )
    errors = _pair_errors(config, lambda meta: meta.update({"model_version": "v20261217-deadbeef"}))
    assert _has_error(errors, "model_version", "coherencia")
    errors = _pair_errors(config, lambda meta: meta.update({"artifact_sha256": "0" * 64}))
    assert _has_error(errors, "artifact_sha256", "coherencia")
    errors = _pair_errors(config, lambda meta: meta.update({"size_bytes": meta["size_bytes"] + 1}))
    assert _has_error(errors, "size_bytes", "coherencia")


def test_validate_artifact_with_meta_checks_coherence(config):
    artifact, meta, raw = _load_valid()
    meta["content_sha256"] = "0" * 64
    errors = contract.validate_artifact(artifact, config, raw_bytes=raw, today=TODAY, meta=meta)
    assert _has_error(errors, "content_sha256", "coherencia")


def test_hex_hashes_with_nine_digit_runs_are_accepted(config):
    artifact, meta, _ = _load_valid()
    found = None
    for seed in range(500):
        candidate = copy.deepcopy(artifact)
        candidate["seed"] = seed
        _resign(candidate)
        if re.search(r"\d{9}", candidate["content_sha256"]):
            found = candidate
            break
    assert found is not None
    artifact = found
    assert re.search(r"\d{9}", artifact["content_sha256"])
    raw = (
        json.dumps(artifact, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    meta = copy.deepcopy(meta)
    meta["seed"] = artifact["seed"]
    meta["content_sha256"] = artifact["content_sha256"]
    meta["artifact_sha256"] = hashlib.sha256(raw).hexdigest()
    meta["size_bytes"] = len(raw)
    assert contract.validate_artifact(artifact, config, raw_bytes=raw, today=TODAY) == []
    assert contract.validate_meta(meta, config, today=TODAY) == []
    assert contract.validate_pair(artifact, meta, raw, config, today=TODAY) == []
    hex_meta = copy.deepcopy(meta)
    hex_meta["artifact_sha256"] = "0" * 64
    assert contract.validate_meta(hex_meta, config, today=TODAY) == []
    commit_artifact = copy.deepcopy(artifact)
    commit_artifact["git_commit"] = "123456789"
    _resign(commit_artifact)
    assert contract.validate_artifact(commit_artifact, config, today=TODAY) == []


def test_phone_in_text_field_is_still_rejected(config):
    for value in ("000000000", "600 123 123", "+34 600 000 000", "cita600123123", "id600123123"):
        errors = _artifact_errors(
            config,
            lambda artifact, value=value: artifact["model"]["skill_aliases"].update(
                {"Python": [value]}
            ),
        )
        assert _has_error(errors, "skill_aliases.Python", "phone"), (value, errors)


def test_field_value_exemptions_allow_only_numeric_job_id_and_stay_bounded(config):
    assert config["field_value_exemptions"] == {"job_id": ["phone_digits"]}
    # A numeric 9-digit structured job_id is clean in the artifact offer_index...
    artifact, meta, raw = _load_valid()
    artifact["model"]["offer_index"][0]["job_id"] = "123456789"
    _resign(artifact)
    raw = contract.canonical_json_bytes(artifact)
    assert contract.validate_artifact(artifact, config, raw_bytes=raw, today=TODAY) == []
    # ...and nested at any depth; other fields/patterns are not exempted.
    assert contract.value_pattern_exempt(
        contract.field_value_exemptions(config), "job_id", "phone_digits", "123456789"
    ) is True
    assert contract.value_pattern_exempt(
        contract.field_value_exemptions(config), "job_id", "phone_digits", "12345"
    ) is False
    assert contract.value_pattern_exempt(
        contract.field_value_exemptions(config), "phone", "phone_digits", "123456789"
    ) is False
    assert contract.value_pattern_exempt(
        contract.field_value_exemptions(config), "job_id", "email", "123456789"
    ) is False
    # The rest of the patterns still apply to job_id.
    for value, fragment in (
        ("+34 600 111 222", "phone_intl"),
        ("123 456 789", "phone_grouped"),
        ("ana@example.invalid", "email"),
        ("https://example.invalid/x", "url_scheme"),
        ("123456789x", "phone_digits"),
    ):
        errors = _artifact_errors(
            config,
            lambda artifact, value=value: artifact["model"]["offer_index"][0].update(
                {"job_id": value}
            ),
        )
        assert _has_error(errors, "offer_index[0].job_id", fragment), (value, errors)
    # Another field with 9 digits is still rejected.
    errors = _artifact_errors(
        config,
        lambda artifact: artifact["model"]["offer_index"][0].update(
            {"country": "123456789"}
        ),
    )
    assert _has_error(errors, "offer_index[0].country", "phone_digits"), errors
    # Config validation is strict about keys and pattern names.
    bad_configs = [
        {"field_value_exemptions": []},
        {"field_value_exemptions": {"job_id": "phone_digits"}},
        {"field_value_exemptions": {"job_id": []}},
        {"field_value_exemptions": {"": ["phone_digits"]}},
        {"field_value_exemptions": {"job_id": ["unknown_pattern"]}},
        {"field_value_exemptions": {"job_id": ["email"]}},
        {"field_value_exemptions": {"job_id": [123]}},
        {"field_value_exemptions": {"job\nid": ["phone_digits"]}},
        {"field_value_exemptions": {"phone": ["phone_digits"]}},
        {"field_value_exemptions": {"other_id": ["phone_digits"]}},
        {"field_value_exemptions": {"Job_ID": ["phone_digits"]}},
    ]
    for change in bad_configs:
        payload = copy.deepcopy(config)
        payload.update(change)
        assert contract.validate_config(payload), change
    without = copy.deepcopy(config)
    without.pop("field_value_exemptions")
    assert contract.validate_config(without) == []


def test_vocabulary_map_keys_allow_catalog_skill_names(config):
    def allow_sas(artifact):
        artifact["model"]["skill_vocab"].append(
            {"id": 4, "name": "SAS", "category": "BI & Analytics"}
        )
        artifact["model"]["skill_aliases"]["SAS"] = ["sas"]
        artifact["model"]["bm25"]["idf"]["SAS"] = 1.4
        artifact["model"]["bm25"]["doc_freq"]["SAS"] = 1

    assert _artifact_errors(config, allow_sas) == []
    errors = _artifact_errors(
        config,
        lambda artifact: artifact["model"]["skill_aliases"].update({"SAS": ["sas"]}),
    )
    assert _has_error(errors, "SAS", "prohibida")
    for key in (FORBIDDEN_KEY, "email", "token"):
        errors = _artifact_errors(
            config,
            lambda artifact, key=key: artifact["model"]["skill_aliases"].update({key: ["x"]}),
        )
        assert _has_error(errors, key, "prohibida"), (key, errors)
    errors = _artifact_errors(config, lambda artifact: artifact.update({"SAS": "x"}))
    assert any("SAS" in error for error in errors)
    assert _has_error(errors, "prohibida") or _has_error(errors, "no permitida")


def test_scanner_rejects_unsafe_keys_and_values_everywhere(config):
    def check_artifact(mutator, *fragments):
        errors = _artifact_errors(config, mutator)
        assert _has_error(errors, *fragments), (fragments, errors)

    def check_meta(mutator, *fragments):
        errors = _pair_errors(config, mutator)
        assert _has_error(errors, *fragments), (fragments, errors)

    check_artifact(
        lambda a: a["gate_metrics"].update({"ana@example.invalid": 0.5}),
        "gate_metrics",
        "email",
    )
    check_artifact(
        lambda a: a["gate_metrics"].update({"https://example.invalid/x": 0.5}),
        "gate_metrics",
        "url_scheme",
    )
    check_artifact(
        lambda a: a["gate_metrics"].update({"x" * 200: 1}),
        "gate_metrics",
        "supera 120",
    )
    check_artifact(
        lambda a: a["gate_metrics"].update({"linea\nlinea": 1}),
        "gate_metrics",
        "saltos de línea",
    )
    check_artifact(
        lambda a: a["gate_metrics"].update({"x_" + FORBIDDEN_KEY: 1}),
        "internal_marker",
    )
    check_artifact(
        lambda a: a["model"]["skill_aliases"].update({"ana@example.invalid": ["x"]}),
        "skill_aliases",
        "email",
    )
    check_artifact(
        lambda a: a["model"]["bm25"]["idf"].update({"ana@example.invalid": 1.0}),
        "idf",
        "email",
    )
    check_artifact(
        lambda a: a["model"]["skill_aliases"].update({"Python": ["ana@example.invalid"]}),
        "skill_aliases.Python",
        "email",
    )
    check_artifact(
        lambda a: a["model"]["skill_aliases"].update({"Python": ["x" * 200]}),
        "skill_aliases.Python",
        "supera",
    )
    check_artifact(
        lambda a: a["model"]["skill_aliases"].update({"Python": ["linea\nlinea"]}),
        "skill_aliases.Python",
        "saltos de línea",
    )
    check_meta(
        lambda m: m["metrics"].update({"ana@example.invalid": 0.5}),
        "metrics",
        "email",
    )
    check_meta(
        lambda m: m["metrics"].update({"https://example.invalid/x": 0.5}),
        "metrics",
        "url_scheme",
    )
    check_meta(
        lambda m: m["metrics"].update({"x" * 200: 1}),
        "metrics",
        "supera 120",
    )
    check_meta(
        lambda m: m["metrics"].update({"linea\nlinea": 1}),
        "metrics",
        "saltos de línea",
    )
    check_meta(
        lambda m: m.update({"taxonomy_version": "ana@example.invalid"}),
        "taxonomy_version",
        "email",
    )


def test_numeric_maps_and_embeddings_reject_non_numeric_values(config):
    errors = _artifact_errors(
        config, lambda a: a["gate_metrics"].update({"recall_at_10": "0.8"})
    )
    assert _has_error(errors, "gate_metrics.recall_at_10", "número")
    errors = _artifact_errors(
        config, lambda a: a["gate_metrics"].update({"determinism_ok": True})
    )
    assert _has_error(errors, "gate_metrics.determinism_ok", "número")
    errors = _pair_errors(
        config, lambda m: m["metrics"].update({"recall_at_10": "0.8"})
    )
    assert _has_error(errors, "metrics.recall_at_10", "número")
    errors = _pair_errors(
        config, lambda m: m["metrics"].update({"determinism_ok": True})
    )
    assert _has_error(errors, "metrics.determinism_ok", "número")
    errors = _artifact_errors(
        config,
        lambda a: a["model"]["embeddings"].update({"skill": [["1", 0, 0, 0]]}),
    )
    assert _has_error(errors, "embeddings.skill[0][0]", "entero")
    errors = _artifact_errors(
        config,
        lambda a: a["model"]["embeddings"].update({"role": "not-a-list"}),
    )
    assert _has_error(errors, "embeddings.role", "lista")
    errors = _artifact_errors(
        config,
        lambda a: a["model"]["embeddings"].update({"quality": [[1, 0, 0, 0]]}),
    )
    assert _has_error(errors, "quality", "no permitida")


def test_crlf_checkout_bytes_are_accepted_and_tampering_is_rejected(
    config, tmp_path, capsys
):
    artifact, meta, raw = _load_valid()
    raw_crlf = raw.replace(b"\n", b"\r\n")
    assert raw_crlf != raw
    assert contract.validate_pair(artifact, meta, raw_crlf, config, today=TODAY) == []
    assert contract.validate_artifact(artifact, config, raw_bytes=raw_crlf, today=TODAY) == []
    tampered = raw.replace(b"job-0001", b"job-0009", 1)
    assert tampered != raw
    errors = contract.validate_pair(artifact, meta, tampered, config, today=TODAY)
    assert _has_error(errors, "artifact_sha256", "coherencia")
    tampered_size = raw + b" "
    errors = contract.validate_pair(artifact, meta, tampered_size, config, today=TODAY)
    assert _has_error(errors, "artifact_sha256", "coherencia")
    assert _has_error(errors, "size_bytes", "coherencia")
    config_dir = tmp_path / "pkg"
    (config_dir / "config").mkdir(parents=True)
    shutil.copyfile(CONFIG_PATH, config_dir / "config" / "contract_v1.json")
    (config_dir / "fixtures" / "valid").mkdir(parents=True)
    (config_dir / "fixtures" / "valid" / "recommender.json").write_bytes(raw_crlf)
    shutil.copyfile(META_PATH, config_dir / "fixtures" / "valid" / "meta.json")
    code = cli.main(["validate", "--config-dir", str(config_dir)])
    assert code == 0
    assert "Contrato válido" in capsys.readouterr().out


def test_persisted_invalid_fixtures_are_rejected(config, capsys):
    invalid_dir = PACKAGE_DIR / "fixtures" / "invalid"

    def _load_fixture(name):
        return contract.loads_strict((invalid_dir / name).read_text(encoding="utf-8-sig"))

    forbidden_doc = _load_fixture("artifact_forbidden_key.json")
    errors = contract.validate_artifact(forbidden_doc, config, today=TODAY)
    assert _has_error(errors, FORBIDDEN_KEY, "prohibida")
    unknown_doc = _load_fixture("artifact_unknown_key.json")
    errors = contract.validate_artifact(unknown_doc, config, today=TODAY)
    assert _has_error(errors, "unknown_field", "no permitida")
    artifact, _, raw = _load_valid()
    incoherent = _load_fixture("meta_incoherent.json")
    assert contract.validate_meta(incoherent, config, today=TODAY) == []
    errors = contract.validate_pair(artifact, incoherent, raw, config, today=TODAY)
    assert _has_error(errors, "artifact_sha256", "coherencia")
    code = cli.main(
        [
            "validate",
            "--config-dir",
            str(PACKAGE_DIR),
            "--artifact",
            str(invalid_dir / "artifact_unknown_key.json"),
        ]
    )
    assert code == 1
    assert "unknown_field" in capsys.readouterr().out


# --- pure schemas ----------------------------------------------------------
def test_offer_profile_schema_allows_nulls_and_rejects_internal_text():
    profile = {
        "job_id": "job-0001",
        "role_category": "Data Engineer",
        "seniority": None,
        "country": None,
        "work_mode": None,
        "salary_min_eur": None,
        "salary_max_eur": None,
        "posted_date": None,
        "skills": ["Python", "SQL"],
        "employment_type": None,
    }
    assert schema.validate_offer_profile(profile) == []
    assert "source_scraper" not in schema.OFFER_PROFILE_OPTIONAL
    bad = dict(profile)
    bad["source_scraper"] = "fixture"
    errors = schema.validate_offer_profile(bad)
    assert any("source_scraper" in error and "no permitido" in error for error in errors)
    bad = dict(profile)
    bad[FORBIDDEN_KEY] = "texto interno"
    errors = schema.validate_offer_profile(bad)
    assert any(FORBIDDEN_KEY in error for error in errors)
    bad = dict(profile)
    bad["title"] = "Titulo"
    assert any("title" in error for error in schema.validate_offer_profile(bad))
    bad = dict(profile)
    bad["salary_min_eur"] = 50
    bad["salary_max_eur"] = 40
    assert any("salary_min_eur" in error for error in schema.validate_offer_profile(bad))
    bad = dict(profile)
    bad["posted_date"] = "16/12/2026"
    assert any("posted_date" in error for error in schema.validate_offer_profile(bad))
    bad = dict(profile)
    bad["skills"] = "Python"
    assert any("skills" in error for error in schema.validate_offer_profile(bad))

    model = schema.OfferProfile(
        job_id="job-0002",
        role_category="Data Scientist",
        skills=("Python", "Machine Learning"),
        posted_date="2026-12-16",
    )
    serialized = json.dumps(model.to_dict(), ensure_ascii=False)
    assert schema.validate_offer_profile(model.to_dict()) == []
    assert FORBIDDEN_KEY not in serialized
    assert "title" not in model.to_dict()
    assert "company_name" not in model.to_dict()


def test_cv_query_schema_validates_evidence_and_preferences():
    query = {
        "language": "es",
        "skills": [
            {
                "skill": "Python",
                "evidence": {"start": 0, "end": 6, "snippet_redacted": "Python"},
            }
        ],
        "years_experience": 3,
        "preferences": {
            "country": "Spain",
            "work_mode": "Remote",
            "seniority": "Mid-Senior",
            "min_salary_eur": 30000,
        },
        "taxonomy_version": "taxonomy_v1",
    }
    assert schema.validate_cv_query(query) == []
    bad = copy.deepcopy(query)
    del bad["taxonomy_version"]
    assert any("taxonomy_version" in error for error in schema.validate_cv_query(bad))
    bad = copy.deepcopy(query)
    bad["language"] = "fr"
    assert any("language" in error for error in schema.validate_cv_query(bad))
    bad = copy.deepcopy(query)
    bad["skills"][0]["evidence"]["end"] = -1
    assert any("end" in error for error in schema.validate_cv_query(bad))
    bad = copy.deepcopy(query)
    bad["skills"][0]["evidence"]["snippet_redacted"] = "linea\nlinea"
    assert any("saltos de línea" in error for error in schema.validate_cv_query(bad))
    bad = copy.deepcopy(query)
    bad["preferences"]["unknown"] = "x"
    assert any("unknown" in error for error in schema.validate_cv_query(bad))


def _recommendation(salary_range=None):
    return {
        "rank": 1,
        "job_id": "job-0001",
        "score": 0.87,
        "score_breakdown": {"bm25": 0.5, "vector": 0.7, "fusion": 0.6, "version": "ranking_v1"},
        "matched_skills": [
            {"skill": "Python", "offer_field": "skills", "cv_evidence_redacted": "Python"}
        ],
        "missing_skills": ["Power BI"],
        "salary_range": salary_range
        or {
            "status": "ok",
            "n": 12,
            "coverage": 0.4,
            "min_eur": 36000,
            "max_eur": 48000,
            "median_eur": 42000,
        },
        "apply_url": "https://example.invalid/jobs/1",
        "model_version": "v20261216-1a2b3c4d",
        "data_date": "2026-12-16",
    }


def test_recommendation_schema_supports_salary_abstention():
    assert schema.validate_recommendation(_recommendation()) == []
    abstained = {
        "status": "abstained",
        "n": 2,
        "coverage": 0.05,
        "reason": "muestra insuficiente para el segmento",
    }
    assert schema.validate_recommendation(_recommendation(abstained)) == []
    invented = dict(abstained)
    invented["min_eur"] = 30000
    errors = schema.validate_recommendation(_recommendation(invented))
    assert any("min_eur" in error for error in errors)
    no_reason = {"status": "abstained", "n": 0, "coverage": 0.0}
    errors = schema.validate_recommendation(_recommendation(no_reason))
    assert any("reason" in error for error in errors)
    bad_status = dict(abstained)
    bad_status["status"] = "unknown"
    assert any("status" in error for error in schema.validate_recommendation(_recommendation(bad_status)))
    bad_rank = _recommendation()
    bad_rank["rank"] = 0
    assert any("rank" in error for error in schema.validate_recommendation(bad_rank))
    bad_breakdown = _recommendation()
    bad_breakdown["score_breakdown"]["bm25"] = "alto"
    assert any("bm25" in error for error in schema.validate_recommendation(bad_breakdown))


def test_eval_report_schema_validates_metrics_and_thresholds_shape():
    report = {
        "schema_version": 1,
        "model_version": "v20261216-1a2b3c4d",
        "data_date": "2026-12-16",
        "bank_version": "synthetic_bank_v1",
        "thresholds_version": "thresholds_v1",
        "metrics": {
            "recall_at_10": 0.8,
            "precision_at_5": 0.7,
            "mrr": 0.72,
            "ndcg_at_10": 0.75,
            "skill_coverage": 0.9,
            "unknown_skill_rate": 0.1,
            "abstention_accuracy": 0.85,
            "determinism_ok": True,
        },
        "passed": True,
        "failures": [],
    }
    assert schema.validate_eval_report(report) == []
    alt = copy.deepcopy(report)
    alt["metrics"].pop("abstention_accuracy")
    alt["metrics"]["abstention_rate"] = 0.2
    assert schema.validate_eval_report(alt) == []
    bad = copy.deepcopy(report)
    del bad["metrics"]["determinism_ok"]
    assert any("determinism_ok" in error for error in schema.validate_eval_report(bad))
    bad = copy.deepcopy(report)
    bad["passed"] = "yes"
    assert any("passed" in error for error in schema.validate_eval_report(bad))
    bad = copy.deepcopy(report)
    bad["failures"] = "recall"
    assert any("failures" in error for error in schema.validate_eval_report(bad))
    bad = copy.deepcopy(report)
    bad["metrics"]["extra_metric"] = 1
    assert any("extra_metric" in error for error in schema.validate_eval_report(bad))


def test_meta_schema_matches_contract_fields(config):
    _, meta, _ = _load_valid()
    assert schema.validate_model_artifact_meta(meta) == []
    assert schema.validate_model_artifact_meta({k: v for k, v in meta.items() if k != "previous_version"}) == []
    bad = dict(meta)
    bad["model_version"] = "v1"
    assert any("model_version" in error for error in schema.validate_model_artifact_meta(bad))
    bad = dict(meta)
    bad["artifact_sha256"] = "abc"
    assert any("artifact_sha256" in error for error in schema.validate_model_artifact_meta(bad))
    bad = dict(meta)
    bad[FORBIDDEN_KEY] = "x"
    assert any(FORBIDDEN_KEY in error for error in schema.validate_model_artifact_meta(bad))
    bad = dict(meta)
    bad["metrics"] = {"recall_at_10": True}
    assert any("metrics" in error for error in schema.validate_model_artifact_meta(bad))
    bad = dict(meta)
    bad["metrics"] = {"recall_at_10": "0.8"}
    assert any("metrics" in error for error in schema.validate_model_artifact_meta(bad))


# --- convergence checker ---------------------------------------------------
def test_convergence_real_spec_matrix_is_valid_without_require_green():
    result = convergence.check_convergence(SPEC_CONVERGENCE)
    assert result["ok"] is True
    assert result["rows"] == 17
    assert result["missing"] == []
    assert result["invalid"] == []
    assert sum(result["by_status"].values()) == 17
    assert set(result["by_status"]) <= {
        "Pendiente",
        "En curso",
        "Verde",
        "Desviación aprobada",
        "Bloqueado",
    }
    non_green = sum(
        count
        for state, count in result["by_status"].items()
        if state not in ("Verde", "Desviación aprobada")
    )
    green = convergence.check_convergence(SPEC_CONVERGENCE, require_green=True)
    if non_green == 0:
        assert green["ok"] is True
        assert green["invalid"] == []
    else:
        assert green["ok"] is False
        assert len(green["invalid"]) == non_green
        assert all("no es verde" in problem for problem in green["invalid"])


def test_convergence_pending_and_green_fixtures():
    pending = convergence.check_convergence(PENDING_CONVERGENCE)
    assert pending["ok"] is True
    assert pending["rows"] == 17
    assert pending["by_status"] == {"Pendiente": 17}
    not_green = convergence.check_convergence(PENDING_CONVERGENCE, require_green=True)
    assert not_green["ok"] is False
    green = convergence.check_convergence(GREEN_CONVERGENCE, require_green=True)
    assert green["ok"] is True
    assert green["rows"] == 17
    assert green["by_status"] == {"Verde": 15, "Desviación aprobada": 2}


def test_convergence_detects_duplicate_missing_invalid_and_placeholders(tmp_path):
    duplicate = _write_matrix(tmp_path, "duplicate.md", duplicate="RF-3")
    result = convergence.check_convergence(duplicate)
    assert result["ok"] is False
    assert any(problem.startswith("RF-3:") and "duplicada" in problem for problem in result["invalid"])

    missing = _write_matrix(tmp_path, "missing.md", missing=("RF-16",))
    result = convergence.check_convergence(missing)
    assert result["ok"] is False
    assert result["missing"] == ["RF-16"]

    missing_rf17 = _write_matrix(tmp_path, "missing_rf17.md", missing=("RF-17",))
    result = convergence.check_convergence(missing_rf17)
    assert result["ok"] is False
    assert result["missing"] == ["RF-17"]
    assert convergence.check_convergence(
        missing_rf17, required_rfs=[f"RF-{n}" for n in range(1, 17)]
    )["ok"] is True

    invalid_state = _write_matrix(tmp_path, "invalid_state.md", states={"RF-3": "Done"})
    result = convergence.check_convergence(invalid_state)
    assert result["ok"] is False
    assert any(problem.startswith("RF-3:") and "estado no válido" in problem for problem in result["invalid"])

    missing_command = _write_matrix(tmp_path, "missing_command.md", commands={"RF-2": "—"})
    result = convergence.check_convergence(missing_command)
    assert result["ok"] is False
    assert any(problem.startswith("RF-2:") and "sin comando" in problem for problem in result["invalid"])

    missing_evidence = _write_matrix(
        tmp_path,
        "missing_evidence.md",
        states={"RF-4": "En curso", "RF-5": "Verde", "RF-6": "Pendiente"},
        evidences={"RF-4": "—", "RF-5": "", "RF-6": "—"},
    )
    result = convergence.check_convergence(missing_evidence)
    assert result["ok"] is False
    assert any(problem.startswith("RF-4:") and "sin evidencia" in problem for problem in result["invalid"])
    assert any(problem.startswith("RF-5:") and "sin evidencia" in problem for problem in result["invalid"])
    assert not any(problem.startswith("RF-6:") and "sin evidencia" in problem for problem in result["invalid"])


def test_convergence_requires_rf17_and_detects_missing_rf17(tmp_path):
    assert convergence.DEFAULT_REQUIRED_RFS == tuple(
        f"RF-{number}" for number in range(1, 18)
    )
    assert convergence.DEFAULT_REQUIRED_RFS[-1] == "RF-17"
    matrix = _write_matrix(tmp_path, "all17.md")
    result = convergence.check_convergence(matrix)
    assert result["ok"] is True
    assert result["rows"] == 17
    assert "RF-17" not in result["missing"]
    without_rf17 = _write_matrix(tmp_path, "without17.md", missing=("RF-17",))
    result = convergence.check_convergence(without_rf17)
    assert result["ok"] is False
    assert result["missing"] == ["RF-17"]
    assert result["rows"] == 16
    without_rf17_green = convergence.check_convergence(
        without_rf17, require_green=True
    )
    assert "RF-17" in without_rf17_green["missing"]


def test_convergence_accepts_state_with_note_and_custom_required_rfs(tmp_path):
    path = _write_matrix(
        tmp_path,
        states={"RF-8": "En curso"},
        notes=True,
    )
    result = convergence.check_convergence(path)
    assert result["ok"] is True
    assert result["by_status"]["En curso"] == 1
    assert result["by_status"]["Pendiente"] == 16
    custom = convergence.check_convergence(path, required_rfs=[f"RF-{n}" for n in range(1, 15)])
    assert custom["rows"] == 14
    missing = convergence.check_convergence(path, required_rfs=[f"RF-{n}" for n in range(1, 19)])
    assert missing["missing"] == ["RF-18"]


# --- CLI -------------------------------------------------------------------
def test_cli_validate_config_dir_returns_zero(capsys):
    code = cli.main(["validate", "--config-dir", str(PACKAGE_DIR)])
    assert code == 0
    output = capsys.readouterr().out
    assert "Contrato válido" in output
    assert "fixture" in output


def test_cli_validate_script_invocation_returns_zero():
    completed = subprocess.run(
        [
            sys.executable,
            "databricks_notebooks/cv_recommender/cli.py",
            "validate",
            "--config-dir",
            "databricks_notebooks/cv_recommender",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        timeout=60,
    )
    stdout = completed.stdout.decode("utf-8", errors="replace")
    assert completed.returncode == 0, completed.stderr.decode("utf-8", errors="replace")
    assert "Contrato v" in stdout


def test_cli_validate_explicit_artifact_and_meta(capsys):
    code = cli.main(
        [
            "validate",
            "--config-dir",
            str(PACKAGE_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--meta",
            str(META_PATH),
        ]
    )
    assert code == 0
    assert "Contrato válido" in capsys.readouterr().out


def test_cli_validate_reports_invalid_artifact_and_io_errors(tmp_path, capsys):
    artifact, meta, _ = _load_valid()
    artifact["model_version"] = "malformado"
    artifact["content_sha256"] = contract.content_hash(artifact)
    bad_path = _write_json(tmp_path / "bad_recommender.json", artifact)
    code = cli.main(
        ["validate", "--config-dir", str(PACKAGE_DIR), "--artifact", str(bad_path)]
    )
    assert code == 1
    output = capsys.readouterr().out
    assert "hallazgo" in output.lower()
    assert "model_version" in output

    meta["size_bytes"] = meta["size_bytes"] + 1
    bad_meta = _write_json(tmp_path / "bad_meta.json", meta)
    code = cli.main(
        [
            "validate",
            "--config-dir",
            str(PACKAGE_DIR),
            "--artifact",
            str(ARTIFACT_PATH),
            "--meta",
            str(bad_meta),
        ]
    )
    assert code == 1
    assert "size_bytes" in capsys.readouterr().out

    code = cli.main(
        [
            "validate",
            "--config-dir",
            str(PACKAGE_DIR),
            "--artifact",
            str(tmp_path / "missing.json"),
        ]
    )
    assert code == 2
    code = cli.main(
        [
            "validate",
            "--config-dir",
            str(PACKAGE_DIR),
            "--meta",
            str(META_PATH),
        ]
    )
    assert code == 2
    code = cli.main(["validate", "--config-dir", str(tmp_path / "no_config")])
    assert code == 2


def test_cli_convergence_exit_codes(tmp_path, capsys):
    assert cli.main(["convergence", "--check", str(PENDING_CONVERGENCE)]) == 0
    assert (
        cli.main(["convergence", "--check", str(PENDING_CONVERGENCE), "--require-green"])
        == 1
    )
    assert (
        cli.main(["convergence", "--check", str(GREEN_CONVERGENCE), "--require-green"])
        == 0
    )
    real = convergence.check_convergence(SPEC_CONVERGENCE)
    non_green = sum(
        count
        for state, count in real["by_status"].items()
        if state not in ("Verde", "Desviación aprobada")
    )
    assert cli.main(["convergence", "--check", str(SPEC_CONVERGENCE)]) == 0
    assert (
        cli.main(["convergence", "--check", str(SPEC_CONVERGENCE), "--require-green"])
        == (0 if non_green == 0 else 1)
    )
    assert (
        cli.main(
            [
                "convergence",
                "--check",
                str(SPEC_CONVERGENCE),
                "--config-dir",
                str(PACKAGE_DIR),
            ]
        )
        == 0
    )
    duplicate = _write_matrix(tmp_path, "duplicate.md", duplicate="RF-1")
    assert cli.main(["convergence", "--check", str(duplicate)]) == 1
    assert cli.main(["convergence", "--check", str(tmp_path / "missing.md")]) == 2
    output = capsys.readouterr().out
    assert "Matriz de convergencia" in output


def test_cli_convergence_rejects_unreadable_or_invalid_config(tmp_path, capsys):
    bundle = tmp_path / "bad_config"
    (bundle / "config").mkdir(parents=True)
    (bundle / "config" / "contract_v1.json").write_text(
        '{"required_rfs": 123}', encoding="utf-8"
    )
    code = cli.main(
        ["convergence", "--check", str(PENDING_CONVERGENCE), "--config-dir", str(bundle)]
    )
    assert code == 2
    assert "configuración inválida" in capsys.readouterr().err
    (bundle / "config" / "contract_v1.json").write_text("{not json", encoding="utf-8")
    code = cli.main(
        ["convergence", "--check", str(PENDING_CONVERGENCE), "--config-dir", str(bundle)]
    )
    assert code == 2
    assert "no se pudo leer" in capsys.readouterr().err
    code = cli.main(
        [
            "convergence",
            "--check",
            str(PENDING_CONVERGENCE),
            "--config-dir",
            str(tmp_path / "missing"),
        ]
    )
    assert code == 2


# --- Versioned v2 configs and selection record (T-15) ----------------------
def test_contract_accepts_v2_versioned_configs_and_calibration_selection(config):
    artifact, _, raw = _load_valid()
    assert contract.validate_artifact(artifact, config, raw_bytes=raw, today=TODAY) == []
    assert artifact["ranking_version"] == "ranking_v2"
    # The artifact contract does not pin version strings: a legacy artifact
    # that declares ranking_v1 still validates when its hash matches (rollback).
    legacy_artifact = copy.deepcopy(artifact)
    legacy_artifact["ranking_version"] = "ranking_v1"
    legacy_artifact["model"]["ranking_weights"]["version"] = "ranking_v1"
    _resign(legacy_artifact)
    legacy_raw = contract.canonical_json_bytes(legacy_artifact)
    assert contract.validate_artifact(legacy_artifact, config, raw_bytes=legacy_raw, today=TODAY) == []
    assert legacy_artifact["ranking_version"] != artifact["ranking_version"]
    # INFO-1: ranking_weights.version must be coherent with ranking_version.
    incoherent = copy.deepcopy(artifact)
    incoherent["model"]["ranking_weights"]["version"] = "ranking_v1"
    _resign(incoherent)
    incoherent_raw = contract.canonical_json_bytes(incoherent)
    errors = contract.validate_artifact(
        incoherent, config, raw_bytes=incoherent_raw, today=TODAY
    )
    assert any("model.ranking_weights.version" in error for error in errors)
    config_dir = PACKAGE_DIR / "config"
    persisted = {
        "features": features.load_features_config(config_dir, "v2"),
        "ranking": training.load_ranking_config(config_dir, "ranking_v2"),
        "retrieval": retrieval.load_retrieval_config(config_dir, "retrieval_v2"),
        "rerank": ranking.load_rerank_config(config_dir, "rerank_v2"),
    }
    assert features.validate_features_config(persisted["features"]) == []
    assert training.validate_ranking_config(persisted["ranking"]) == []
    assert retrieval.validate_retrieval_config(persisted["retrieval"]) == []
    assert ranking.validate_rerank_config(persisted["rerank"]) == []
    selection = evaluate.load_calibration_selection(config_dir)
    grid = evaluate.load_calibration_grid(
        config_dir, grid_version=selection["grid_version"]
    )
    assert selection["selected_candidate"] in {
        candidate["id"] for candidate in grid["candidates"]
    }
    assert selection["grid_sha256"] == hashlib.sha256(
        contract.canonical_json_bytes(grid)
    ).hexdigest()
