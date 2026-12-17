"""Tests for the T-02 bake-off pure helpers (body, parser, metrics table)."""
import copy
import importlib.util
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import bakeoff, contract  # noqa: E402
from _ai_fixtures import (  # noqa: E402
    DESCRIPTION,
    gold_record,
    prediction_record,
    valid_extraction,
)

_SCRIPT = (
    Path(__file__).resolve().parents[2]
    / "specs"
    / "013-Governed-AI-Extraction"
    / "evidence"
    / "run_bakeoff.py"
)
_SPEC = importlib.util.spec_from_file_location("run_bakeoff_tools", _SCRIPT)
run_bakeoff = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(run_bakeoff)


def _usage(model="gpt-oss-20b", latency_ms=100):
    return {
        "input_tokens": 1000,
        "output_tokens": 500,
        "model": model,
        "latency_ms": latency_ms,
    }


def test_request_body_has_strict_schema_without_secrets():
    body = bakeoff.request_body(
        [{"role": "system", "content": "system"}, {"role": "user", "content": "user"}],
        contract.load_schema(),
    )
    assert body["temperature"] == 0
    assert body["max_tokens"] == 1200
    assert body["reasoning_effort"] == "low"
    response_format = body["response_format"]
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert response_format["json_schema"]["schema"]["schema_version"] == "v1"
    text = json.dumps(body).lower()
    for secret in ("authorization", "bearer", "access_token", "secret"):
        assert secret not in text
    without = bakeoff.request_body(
        [{"role": "user", "content": "x"}],
        contract.load_schema(),
        include_response_format=False,
        include_reasoning_effort=False,
    )
    assert "response_format" not in without
    assert "reasoning_effort" not in without
    larger = bakeoff.request_body(
        [{"role": "user", "content": "x"}],
        contract.load_schema(),
        max_tokens=2400,
    )
    assert larger["max_tokens"] == 2400
    assert larger["temperature"] == 0


def test_parse_response_and_content_valid_and_invalid():
    expected = valid_extraction()
    payload = {
        "choices": [
            {
                "message": {"content": json.dumps(expected)},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 34},
    }
    parsed = bakeoff.parse_response(payload)
    assert parsed["content"]
    assert parsed["usage"]["prompt_tokens"] == 12
    assert bakeoff.parse_content(parsed["content"]) == expected
    assert bakeoff.parse_content(f"```json\n{json.dumps(expected)}\n```") == expected
    with pytest.raises(ValueError):
        bakeoff.parse_content("[1, 2]")
    with pytest.raises(ValueError):
        bakeoff.parse_content("not json")
    with pytest.raises(ValueError):
        bakeoff.parse_response({"choices": []})
    with pytest.raises(ValueError):
        bakeoff.parse_response({"choices": [{"message": {}}]})


def test_prediction_from_response_and_fake_completion_are_deterministic():
    expected = valid_extraction()
    content = json.dumps(expected)
    payload = {
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 20},
    }
    prediction = bakeoff.prediction_from_response(
        "sample", payload, "prompt text", "gpt-oss-20b", 123
    )
    assert prediction["sample_id"] == "sample"
    assert prediction["usage"]["input_tokens"] == 10
    assert prediction["usage"]["output_tokens"] == 20
    assert prediction["usage"]["model"] == "gpt-oss-20b"
    assert prediction["usage"]["latency_ms"] == 123
    assert bakeoff.parse_content(prediction["extraction"]) == expected

    first = bakeoff.fake_completion(expected, "prompt text", "gpt-oss-20b")
    second = bakeoff.fake_completion(expected, "prompt text", "gpt-oss-20b")
    assert first == second
    assert bakeoff.parse_content(
        bakeoff.parse_response(first)["content"]
    ) == expected


def test_evaluate_combinations_perfect_and_partial():
    gold = [
        gold_record("a", valid_extraction(), split="dev", description=DESCRIPTION),
        gold_record("b", valid_extraction(), split="dev", description=DESCRIPTION),
    ]
    perfect = [
        prediction_record("a", valid_extraction(), usage=_usage()),
        prediction_record("b", valid_extraction(), usage=_usage()),
    ]
    partial_extraction = copy.deepcopy(valid_extraction())
    partial_extraction["skills"][0] = {
        "name": "COBOL",
        "must": True,
        "c": "high",
        "e": "COBOL is required",
    }
    partial = [
        prediction_record("a", valid_extraction(), usage=_usage()),
        prediction_record("b", partial_extraction, usage=_usage()),
    ]
    results = bakeoff.evaluate_combinations(
        gold,
        {("v1", "20b"): perfect, ("v4", "20b"): partial},
        thresholds=contract.load_thresholds(),
    )
    by_combo = {result["combo"]: result for result in results}
    assert by_combo["v1/20b"]["metrics"]["schema_valid_rate"] == 1.0
    assert by_combo["v1/20b"]["metrics"]["evidence_valid_rate"] == 1.0
    assert by_combo["v1/20b"]["metrics"]["hallucination_rate"] == 0.0
    assert by_combo["v1/20b"]["passed"] is True
    assert by_combo["v4/20b"]["metrics"]["schema_valid_rate"] == 1.0
    assert by_combo["v4/20b"]["metrics"]["evidence_valid_rate"] < 1.0
    assert by_combo["v4/20b"]["passed"] is False
    recommendation = bakeoff.recommendation(results, min_samples=1)
    assert "v1/20b" in recommendation
    assert "insuficiente" in bakeoff.recommendation(results, min_samples=10).lower()
    failures = bakeoff.summarize_failures(results)
    assert "v4/20b" in failures
    assert "DESCRIPTION" not in failures
    assert "@" not in failures


def test_evaluate_combinations_defaults_to_dev_and_accepts_split():
    gold = [
        gold_record("dev-1", valid_extraction(), split="dev", description=DESCRIPTION),
        gold_record("test-1", valid_extraction(), split="test", description=DESCRIPTION),
    ]
    predictions = {
        ("v1", "20b"): [
            prediction_record("dev-1", valid_extraction(), usage=_usage()),
            prediction_record("test-1", valid_extraction(), usage=_usage()),
        ]
    }
    default_results = bakeoff.evaluate_combinations(
        gold, predictions, thresholds=contract.load_thresholds()
    )
    assert default_results[0]["split"] == "dev"
    assert default_results[0]["samples"] == 1
    assert default_results[0]["predictions_matched"] == 1

    test_results = bakeoff.evaluate_combinations(
        gold, predictions, thresholds=contract.load_thresholds(), split="test"
    )
    assert test_results[0]["split"] == "test"
    assert test_results[0]["samples"] == 1
    assert test_results[0]["predictions_matched"] == 1


def test_metrics_table_is_markdown_without_text_or_pii():
    gold = [
        gold_record("a", valid_extraction(), split="dev", description=DESCRIPTION),
    ]
    predictions = [prediction_record("a", valid_extraction(), usage=_usage())]
    results = bakeoff.evaluate_combinations(
        gold, {("v1", "20b"): predictions}, thresholds=contract.load_thresholds()
    )
    table = bakeoff.metrics_table(results)
    assert table.startswith("| combo | n |")
    assert "v1/20b" in table
    assert "schema" in table
    assert "Sí" in table or "No" in table
    assert "@" not in table
    assert "DESCRIPTION" not in table
    assert "http" not in table.lower()
    assert len(table.splitlines()) == 3


def test_sanitize_text_redacts_secrets_and_pii():
    raw = (
        '{"access_token": "abc123", "authorization": "Bearer xyz", '
        '"password": "supersecret", "email": "a@b.com", '
        '"phone": "+34 600 123 456", "note": "id 123456789"}'
    )
    clean = bakeoff.sanitize_text(raw)
    for secret in ("abc123", "xyz", "supersecret", "a@b.com", "600 123 456", "123456789"):
        assert secret not in clean
    assert "[redacted" in clean
    long_token = "A" * 50
    assert long_token not in bakeoff.sanitize_text(f"Authorization: {long_token}")
    assert "token=plainvalue" not in bakeoff.sanitize_text("token=plainvalue")


def test_capability_fallback_and_retry_helpers():
    assert bakeoff.fallback_flags("70b", 400, True, False) == {
        "include_response_format": False,
        "include_reasoning_effort": False,
    }
    assert bakeoff.fallback_flags("20b", 400, True, True) == {
        "include_response_format": True,
        "include_reasoning_effort": False,
    }
    assert bakeoff.fallback_flags("20b", 400, True, False) is None
    assert bakeoff.fallback_flags("70b", 500, True, False) is None
    assert bakeoff.should_retry_status(429) is True
    assert bakeoff.should_retry_status(503) is True
    assert bakeoff.should_retry_status(400) is False
    assert bakeoff.retry_delay(1) == 1.0
    assert bakeoff.retry_delay(2) == 2.0
    assert bakeoff.retry_delay(10) == 8.0


def test_is_literal_token_and_sanitize():
    assert bakeoff.is_literal_token("dapi1234567890") is True
    assert bakeoff.is_literal_token("env:DATABRICKS_TOKEN") is False
    assert bakeoff.is_literal_token("profile:other") is False
    assert bakeoff.is_literal_token("") is False


def test_script_sanitize_and_dev_filter(tmp_path):
    assert "abc123" not in run_bakeoff._sanitize(
        '{"access_token": "abc123", "password": "supersecret"}'
    )
    assert "a@b.com" not in run_bakeoff._sanitize("contact a@b.com")
    labels = tmp_path / "labels.jsonl"
    labels.write_text(
        "\n".join(
            [
                json.dumps({"sample_id": "dev", "split": "dev"}),
                json.dumps({"sample_id": "test", "split": "test"}),
            ]
        ),
        encoding="utf-8",
    )
    rows = run_bakeoff._read_labels(labels)
    assert [row["sample_id"] for row in rows] == ["dev"]


def test_script_read_labels_filters_requested_split(tmp_path):
    labels = tmp_path / "labels.jsonl"
    labels.write_text(
        "\n".join(
            [
                json.dumps({"sample_id": "dev-1", "split": "dev"}),
                json.dumps({"sample_id": "test-1", "split": "test"}),
            ]
        ),
        encoding="utf-8",
    )
    assert [
        row["sample_id"] for row in run_bakeoff._read_labels(labels)
    ] == ["dev-1"]
    assert [
        row["sample_id"] for row in run_bakeoff._read_labels(labels, split="dev")
    ] == ["dev-1"]
    assert [
        row["sample_id"] for row in run_bakeoff._read_labels(labels, split="test")
    ] == ["test-1"]

    dev_only = tmp_path / "dev-only.jsonl"
    dev_only.write_text(
        json.dumps({"sample_id": "dev-1", "split": "dev"}) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="split=test"):
        run_bakeoff._read_labels(dev_only, split="test")


def test_script_call_json_falls_back_by_capability(monkeypatch):
    bodies = []

    def fake_invoke(host, token, endpoint, body, timeout=120):
        bodies.append(body)
        if len(bodies) == 1:
            raise run_bakeoff.HttpCallError(400, "generic capability error")
        return {"choices": [{"message": {"content": "{}"}}]}

    monkeypatch.setattr(run_bakeoff, "_invoke", fake_invoke)
    result = run_bakeoff._call_json(
        "https://host",
        "synthetic-token",
        "endpoint",
        [{"role": "user", "content": "x"}],
        contract.load_schema(),
        "70b",
    )
    assert "response_format" in bodies[0]
    assert "response_format" not in bodies[1]
    assert result["fallback"] == "sin response_format"


def test_script_report_marks_dry_run_and_metrics(tmp_path):
    gold = [gold_record("a", valid_extraction(), split="dev", description=DESCRIPTION)]
    predictions = [prediction_record("a", valid_extraction(), usage=_usage())]
    results = bakeoff.evaluate_combinations(
        gold, {("v1", "20b"): predictions}, thresholds=contract.load_thresholds()
    )
    meta = {
        "generated_at": "2026-12-13T00:00:00+00:00",
        "labels": "local.jsonl",
        "samples": 1,
        "prompts": ["v1"],
        "models": ["20b"],
        "profile": "vs_code",
        "max_tokens": 2400,
        "dry_run": True,
    }
    report_path = tmp_path / "report.md"
    metrics_path = tmp_path / "metrics.json"
    incidents = ['{"access_token": "abc123"}']
    errors = [
        {
            "prompt": "v1",
            "model": "20b",
            "sample_id": "a",
            "error": "contact a@b.com",
        }
    ]
    fallbacks = [
        {
            "prompt": "v1",
            "model": "70b",
            "sample_id": "a",
            "fallback": "password=supersecret",
        }
    ]
    run_bakeoff._write_report(report_path, results, "insuficiente", incidents, meta)
    run_bakeoff._write_metrics(metrics_path, results, meta, errors, fallbacks)
    report = report_path.read_text(encoding="utf-8")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert "**dry-run**" in report
    assert "Sin descripciones ni PII" in report
    assert "abc123" not in report
    assert metrics["dry_run"] is True
    assert metrics["samples"] == 1
    assert metrics["max_tokens"] == 2400
    assert "max_tokens: 2400" in report
    assert "a@b.com" not in json.dumps(metrics)
    assert "supersecret" not in json.dumps(metrics)


def test_script_report_and_metrics_include_split(tmp_path):
    gold = [
        gold_record("test-1", valid_extraction(), split="test", description=DESCRIPTION)
    ]
    predictions = [prediction_record("test-1", valid_extraction(), usage=_usage())]
    results = bakeoff.evaluate_combinations(
        gold,
        {("v1", "20b"): predictions},
        thresholds=contract.load_thresholds(),
        split="test",
    )
    meta = {
        "generated_at": "2026-12-15T00:00:00+00:00",
        "labels": "local.jsonl",
        "samples": 1,
        "prompts": ["v1"],
        "models": ["20b"],
        "profile": "vs_code",
        "split": "test",
        "max_tokens": 4000,
        "dry_run": True,
    }
    report_path = tmp_path / "report.md"
    metrics_path = tmp_path / "metrics.json"
    run_bakeoff._write_report(report_path, results, "insuficiente", [], meta)
    run_bakeoff._write_metrics(metrics_path, results, meta, [], [])
    report = report_path.read_text(encoding="utf-8")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    assert metrics["split"] == "test"
    assert "**1** ofertas `test`" in report
    assert "ofertas `dev`" not in report

    legacy_meta = {key: value for key, value in meta.items() if key != "split"}
    legacy_report = tmp_path / "legacy-report.md"
    legacy_metrics = tmp_path / "legacy-metrics.json"
    run_bakeoff._write_report(legacy_report, results, "insuficiente", [], legacy_meta)
    run_bakeoff._write_metrics(legacy_metrics, results, legacy_meta, [], [])
    assert json.loads(legacy_metrics.read_text(encoding="utf-8"))["split"] == "dev"
    assert "ofertas `dev`" in legacy_report.read_text(encoding="utf-8")


def test_script_invoke_retries_429(monkeypatch):
    calls = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"choices":[{"message":{"content":"{}"}}]}'

    def fake_urlopen(request, timeout=120):
        calls.append(request.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                request.full_url,
                429,
                "rate",
                {},
                io.BytesIO(b'{"message":"rate limited"}'),
            )
        return Response()

    monkeypatch.setattr(run_bakeoff.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(run_bakeoff.time, "sleep", lambda seconds: None)
    payload = run_bakeoff._invoke("https://host", "synthetic", "endpoint", {})
    assert payload["choices"][0]["message"]["content"] == "{}"
    assert len(calls) == 2


def test_auth_token_prefers_command_and_falls_back(monkeypatch):
    monkeypatch.setattr(
        run_bakeoff.subprocess,
        "run",
        lambda *args, **kwargs: type(
            "Completed", (), {"returncode": 0, "stdout": '{"access_token": "synthetic"}'}
        )(),
    )
    monkeypatch.setattr(
        run_bakeoff, "_databricks_config_token", lambda profile: "configpat"
    )
    assert run_bakeoff._auth_token("vs_code") == "synthetic"
    monkeypatch.setattr(
        run_bakeoff.subprocess,
        "run",
        lambda *args, **kwargs: type(
            "Completed", (), {"returncode": 1, "stdout": ""}
        )(),
    )
    assert run_bakeoff._auth_token("vs_code") == "configpat"
    monkeypatch.setattr(
        run_bakeoff, "_databricks_config_host", lambda profile: "https://host"
    )
    assert run_bakeoff._auth_host("vs_code") == "https://host"


def test_sanitize_text_redacts_pat_and_api_keys_but_preserves_pii_in_raw():
    pat = "dapi" + "a" * 34  # 38 chars, the real PAT shape
    raw = (
        f"X-Api-Key: {pat} api-key=anotherkey "
        '{"apiKey": "thirdkey"} normal text'
    )
    clean = bakeoff.sanitize_text(raw)
    assert pat not in clean
    assert "anotherkey" not in clean
    assert "thirdkey" not in clean
    preserved = bakeoff.redact_secrets(
        "normal text a@b.com +34 600 123 456"
    )
    assert "normal text" in preserved
    assert "a@b.com" in preserved
    assert "+34 600 123 456" in preserved


def test_save_raw_redacts_secrets_but_keeps_scoring_text(tmp_path):
    pat = "dapi" + "b" * 34
    content = (
        f"normal text {pat} api-key: secretvalue keep a@b.com "
        "+34 600 123 456"
    )
    result = {
        "status": "ok",
        "fallback": "",
        "latency_ms": 1,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "error": None,
        "payload": {
            "choices": [{"message": {"content": content}}],
            "access_token": "topsecret",
            "X-Api-Key": "apisecret",
        },
    }
    path = run_bakeoff._save_raw(
        tmp_path, ("v1", "20b"), {"sample_id": "sample"}, result
    )
    saved = json.loads(path.read_text(encoding="utf-8"))
    saved_content = saved["response"]["choices"][0]["message"]["content"]
    assert pat not in saved_content
    assert "secretvalue" not in saved_content
    assert "normal text" in saved_content
    assert "a@b.com" in saved_content
    assert "+34 600 123 456" in saved_content
    assert saved["response"]["access_token"] == "[redacted]"
    assert saved["response"]["X-Api-Key"] == "[redacted]"


def test_script_call_json_passes_max_tokens(monkeypatch):
    bodies = []

    def fake_invoke(host, token, endpoint, body, timeout=120):
        bodies.append(body)
        return {"choices": [{"message": {"content": "{}"}}]}

    monkeypatch.setattr(run_bakeoff, "_invoke", fake_invoke)
    run_bakeoff._call_json(
        "https://host",
        "synthetic-token",
        "endpoint",
        [{"role": "user", "content": "x"}],
        contract.load_schema(),
        "20b",
        max_tokens=2400,
    )
    assert bodies[0]["max_tokens"] == 2400


def test_script_parser_accepts_max_tokens():
    parser = run_bakeoff.build_parser()
    assert parser.parse_args([]).max_tokens == 1200
    assert parser.parse_args(["--max-tokens", "2400"]).max_tokens == 2400
    assert "v5" in parser.parse_args(["--prompt", "v5"]).prompt
    assert "v6" in parser.parse_args(["--prompt", "v6"]).prompt


def test_script_parser_accepts_split():
    parser = run_bakeoff.build_parser()
    assert parser.parse_args([]).split == "dev"
    assert parser.parse_args(["--split", "dev"]).split == "dev"
    assert parser.parse_args(["--split", "test"]).split == "test"
    with pytest.raises(SystemExit):
        parser.parse_args(["--split", "other"])


@pytest.mark.parametrize("value", ["0", "-5"])
def test_script_main_rejects_non_positive_max_tokens(value):
    assert run_bakeoff.main(["--max-tokens", value]) == 2


def test_script_main_dry_run_records_max_tokens(tmp_path):
    labels = tmp_path / "labels.jsonl"
    row = {
        "sample_id": "sample-1",
        "split": "dev",
        "description_clean": DESCRIPTION,
        "title": "Synthetic role",
        "source": "LinkedIn",
        "expected": valid_extraction(),
    }
    labels.write_text(json.dumps(row) + "\n", encoding="utf-8")
    output_dir = tmp_path / "runs"
    report = tmp_path / "report.md"
    metrics = tmp_path / "metrics.json"
    code = run_bakeoff.main(
        [
            "--labels",
            str(labels),
            "--output-dir",
            str(output_dir),
            "--report",
            str(report),
            "--metrics",
            str(metrics),
            "--prompt",
            "v1",
            "--model",
            "20b",
            "--limit",
            "1",
            "--concurrency",
            "1",
            "--dry-run",
            "--max-tokens",
            "2400",
        ]
    )
    assert code == 0
    payload = json.loads(metrics.read_text(encoding="utf-8"))
    assert payload["max_tokens"] == 2400
    assert "max_tokens: 2400" in report.read_text(encoding="utf-8")


def test_script_main_dry_run_with_split_test(tmp_path):
    labels = tmp_path / "labels.jsonl"
    dev_row = {
        "sample_id": "dev-sample",
        "split": "dev",
        "description_clean": DESCRIPTION,
        "title": "Synthetic dev role",
        "source": "LinkedIn",
        "expected": valid_extraction(),
    }
    test_row = {
        "sample_id": "test-sample",
        "split": "test",
        "description_clean": DESCRIPTION,
        "title": "Synthetic test role",
        "source": "LinkedIn",
        "expected": valid_extraction(),
    }
    labels.write_text(
        json.dumps(dev_row) + "\n" + json.dumps(test_row) + "\n",
        encoding="utf-8",
    )
    output_dir = tmp_path / "runs"
    report = tmp_path / "report.md"
    metrics = tmp_path / "metrics.json"
    code = run_bakeoff.main(
        [
            "--labels",
            str(labels),
            "--split",
            "test",
            "--output-dir",
            str(output_dir),
            "--report",
            str(report),
            "--metrics",
            str(metrics),
            "--prompt",
            "v1",
            "--model",
            "20b",
            "--limit",
            "1",
            "--concurrency",
            "1",
            "--dry-run",
        ]
    )
    assert code == 0
    payload = json.loads(metrics.read_text(encoding="utf-8"))
    assert payload["split"] == "test"
    assert payload["samples"] == 1
    assert payload["results"][0]["split"] == "test"
    assert payload["results"][0]["samples"] == 1
    report_text = report.read_text(encoding="utf-8")
    assert "**1** ofertas `test`" in report_text
    assert "ofertas `dev`" not in report_text
    assert sorted(path.name for path in output_dir.iterdir()) == [
        "v1__20b__test-sample.json"
    ]


def test_resolve_choices():
    assert bakeoff.resolve_prompts("both") == ["v1", "v4"]
    assert bakeoff.resolve_prompts("v1") == ["v1"]
    assert bakeoff.resolve_prompts("v4") == ["v4"]
    assert bakeoff.resolve_prompts("v5") == ["v5"]
    assert bakeoff.resolve_prompts("v6") == ["v6"]
    assert "v5" in bakeoff.PROMPT_CHOICES
    assert "v6" in bakeoff.PROMPT_CHOICES
    assert bakeoff.resolve_models("both") == ["20b", "70b"]
    with pytest.raises(ValueError):
        bakeoff.resolve_prompts("v2")
    with pytest.raises(ValueError):
        bakeoff.resolve_models("8b")


def test_load_prompt_v6_and_v5_are_available():
    v6 = bakeoff.load_prompt("v6")
    v5 = bakeoff.load_prompt("v5")
    assert v6["prompt_version"] == "v6"
    assert v5["prompt_version"] == "v5"
    assert v6["schema_version"] == contract.SCHEMA_VERSION
    assert v6["system"] != v5["system"]
    assert v6["prompt_version"] == contract.PROMPT_VERSION
    assert v6 == contract.load_prompt()
