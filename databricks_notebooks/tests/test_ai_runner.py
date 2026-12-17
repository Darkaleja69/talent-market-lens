"""T-04 tests: batch runner, fail-soft states, retries, timeout and hard stop."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import contract, cost, runner  # noqa: E402
from _ai_fixtures import DESCRIPTION, abstained_extraction, valid_extraction  # noqa: E402


class FakeModel:
    def __init__(self, responses=None, default=None):
        self.responses = list(responses or [])
        self.default = default
        self.calls = []

    def __call__(self, messages, *, schema, max_tokens, timeout_s):
        self.calls.append(
            {
                "messages": messages,
                "schema": schema,
                "max_tokens": max_tokens,
                "timeout_s": timeout_s,
            }
        )
        if self.responses:
            value = self.responses.pop(0)
        else:
            value = self.default
        if callable(value):
            value = value(messages)
        if isinstance(value, BaseException):
            raise value
        return valid_extraction() if value is None else value


def _offer(job_id="1", source="linkedin", description=DESCRIPTION, **extra):
    row = {
        "source_scraper": source,
        "job_id": job_id,
        "description_clean": description,
    }
    row.update(extra)
    return row


def _run(offers, model, **kwargs):
    kwargs.setdefault("max_workers", 1)
    kwargs.setdefault("sleep_fn", lambda _: None)
    return runner.run_extraction(offers, model, **kwargs)


def test_spark_ai_query_model_builds_sql_and_returns_json_text():
    class _Frame:
        def __init__(self, rows):
            self.rows = rows
            self.expressions = []

        def selectExpr(self, expression):
            self.expressions.append(expression)
            return self

        def collect(self):
            return self.rows

    class _Spark:
        def __init__(self, result):
            self.result = result
            self.created = None
            self.frame = None

        def createDataFrame(self, rows, schema):
            self.created = (rows, schema)
            self.frame = _Frame([[self.result]])
            return self.frame

    output = json.dumps(valid_extraction())
    spark = _Spark(output)
    client = runner.SparkAiQueryModel(spark)
    result = client(
        [{"role": "system", "content": "sys"}, {"role": "user", "content": "usr"}],
        schema={"type": "object"},
        max_tokens=contract.MAX_TOKENS,
    )
    assert result == output
    assert spark.created == ([("sys\n\nusr",)], ["__prompt"])
    expression = spark.frame.expressions[0]
    assert "ai_query('databricks-meta-llama-3-3-70b-instruct'" in expression
    assert "responseFormat => '" in expression
    assert "failOnError => false" in expression
    assert "'max_tokens', 5000" in expression


def test_spark_ai_query_model_reads_response_from_struct_and_strips_metadata():
    class _Row:
        def asDict(self):
            return {"response": json.dumps(valid_extraction()), "errorMessage": None}

    class _Frame:
        def selectExpr(self, expression):
            self.expression = expression
            return self

        def collect(self):
            return [[_Row()]]

    class _Spark:
        def __init__(self):
            self.frame = None

        def createDataFrame(self, rows, schema):
            self.frame = _Frame()
            return self.frame

    spark = _Spark()
    client = runner.SparkAiQueryModel(spark)
    result = client(
        [{"role": "user", "content": "hello"}],
        schema={"schema_version": "v1", "type": "object"},
        max_tokens=100,
    )
    assert json.loads(result)["seniority"]["v"] == "Senior"
    assert "schema_version" not in spark.frame.expression


def test_spark_ai_query_model_raises_model_error_from_failed_struct():
    class _Row:
        def asDict(self, recursive=True):
            return {"response": None, "errorMessage": "HTTP 429 rate limited"}

    class _Frame:
        def selectExpr(self, expression):
            return self

        def collect(self):
            return [[_Row()]]

    class _Spark:
        def createDataFrame(self, rows, schema):
            return _Frame()

    client = runner.SparkAiQueryModel(_Spark())
    with pytest.raises(runner.ModelCallError) as err:
        client([{"role": "user", "content": "hello"}], schema={}, max_tokens=10)
    assert err.value.retryable is True
    assert "429" in err.value.message


def test_spark_ai_query_model_handles_lowercase_error_and_result_fields():
    class _Row:
        def asDict(self, recursive=True):
            return {"response": None, "errormessage": "Endpoint not found"}

    class _Frame:
        def selectExpr(self, expression):
            return self

        def collect(self):
            return [[_Row()]]

    class _Spark:
        def createDataFrame(self, rows, schema):
            return _Frame()

    with pytest.raises(runner.ModelCallError) as err:
        runner.SparkAiQueryModel(_Spark())(
            [{"role": "user", "content": "hello"}], schema={}, max_tokens=10
        )
    assert "Endpoint not found" in err.value.message

    class _OkFrame:
        def selectExpr(self, expression):
            return self

        def collect(self):
            return [[{"result": '{"ok": true}'}]]

    class _OkSpark:
        def createDataFrame(self, rows, schema):
            return _OkFrame()

    assert runner.SparkAiQueryModel(_OkSpark())(
        [{"role": "user", "content": "hello"}], schema={}, max_tokens=10
    ) == '{"ok": true}'


def test_job_definition_wires_ai_task_and_gold_tolerates_its_failure():
    from pathlib import Path

    text = (
        Path(__file__).resolve().parents[2] / "resources" / "elt.job.yml"
    ).read_text(encoding="utf-8")
    assert "name: ai_max_workers" in text
    assert "name: ai_cap_run_eur" in text
    ai_start = text.index("- task_key: AI_Description_Extraction")
    ai_block = text[ai_start:]
    for silver in (
        "Silver_Multi_site",
        "Silver_Indeed",
        "Silver_Infojobs",
        "Silver_Linkedin",
    ):
        assert f"- task_key: {silver}" in ai_block[: ai_block.index("notebook_task:")]
    assert "timeout_seconds: 600" in ai_block[: ai_block.index("webhook_notifications")]
    assert "notebook_path: ${workspace.file_path}/databricks_notebooks/ai_extraction_build.ipynb" in ai_block
    assert 'max_workers: "{{job.parameters.ai_max_workers}}"' in ai_block
    assert 'cap_run_eur: "{{job.parameters.ai_cap_run_eur}}"' in ai_block
    gold_start = text.index("- task_key: Gold_Complete_Catalog")
    gold_block = text[gold_start : text.index("- task_key: Build_for_Web-Dashboard")]
    assert "- task_key: AI_Description_Extraction" in gold_block
    assert "run_if: ALL_DONE" in gold_block


def test_version_is_deterministic_from_prompt_and_schema_bytes():
    version = runner.build_contract_version()
    prompt_bytes = contract.PROMPT_PATH.read_bytes()
    schema_bytes = contract.SCHEMA_PATH.read_bytes()
    assert version["prompt_hash"] == hashlib.sha256(prompt_bytes).hexdigest()
    assert version["schema_hash"] == hashlib.sha256(schema_bytes).hexdigest()
    assert version["model"] == contract.ENDPOINT
    assert version["prompt_version"] == contract.PROMPT_VERSION
    assert version["schema_version"] == contract.SCHEMA_VERSION
    expected = hashlib.sha256(
        "|".join(
            [
                contract.PROMPT_VERSION,
                contract.SCHEMA_VERSION,
                contract.ENDPOINT,
                version["prompt_hash"],
                version["schema_hash"],
            ]
        ).encode("utf-8")
    ).hexdigest()[:16]
    assert version["version_id"] == expected
    again = runner.build_contract_version()
    assert again["version_id"] == version["version_id"]
    changed = runner.build_contract_version(prompt_bytes=prompt_bytes + b"\n")
    assert changed["version_id"] != version["version_id"]
    assert changed["prompt_hash"] != version["prompt_hash"]


def test_runner_computes_version_once_per_run(monkeypatch):
    calls = {"count": 0}
    original = runner.build_contract_version

    def counted(*args, **kwargs):
        calls["count"] += 1
        return original(*args, **kwargs)

    monkeypatch.setattr(runner, "build_contract_version", counted)
    offers = [_offer(str(i), description=DESCRIPTION + f" variant {i}") for i in range(3)]
    result = _run(offers, FakeModel(default=valid_extraction()))
    assert calls["count"] == 1
    assert result["summary"]["version_id"] == result["version"]["version_id"]


def test_successful_run_reports_status_counts_tokens_and_cost():
    model = FakeModel(
        responses=[
            {
                "choices": [
                    {
                        "message": {"content": json.dumps(valid_extraction())},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            }
        ]
    )
    result = _run([_offer()], model)
    summary = result["summary"]
    assert summary["status"] == "ok"
    assert summary["descriptions_pending"] == 1
    assert summary["descriptions_ok"] == 1
    assert summary["descriptions_error"] == 0
    assert summary["offers_pending"] == 1
    assert summary["offers_mapped"] == 1
    assert summary["model_calls"] == 1
    assert summary["input_tokens"] == 100
    assert summary["output_tokens"] == 50
    assert summary["cost_estimate_eur"] == pytest.approx(
        cost.unit_cost_eur(100, 50, contract.MODEL)
    )
    assert summary["reconciliation"]["ok"] is True
    record = result["descriptions"][0]
    assert record["status"] == "ok"
    assert record["validation_status"] == "ok"
    assert record["version_id"] == result["version"]["version_id"]
    assert json.loads(record["extraction_json"])["seniority"]["v"] == "Senior"
    assert json.loads(record["normalized_json"])["contract"]["schedule"] == "full_time"
    assert model.calls[0]["max_tokens"] == contract.MAX_TOKENS
    assert model.calls[0]["timeout_s"] == runner.DEFAULT_TIMEOUT_S
    messages = model.calls[0]["messages"]
    assert [message["role"] for message in messages] == ["system", "user"]
    assert contract.DELIMITER_OPEN in messages[1]["content"]


def test_abstained_extraction_is_a_valid_ok_row():
    result = _run([_offer()], FakeModel(default=abstained_extraction()))
    assert result["descriptions"][0]["status"] == "ok"
    assert result["descriptions"][0]["validation_status"] == "abstained"
    assert result["summary"]["status"] == "ok"


def test_empty_batch_makes_no_calls_and_reconciles():
    model = FakeModel(default=valid_extraction())
    result = _run([], model)
    summary = result["summary"]
    assert model.calls == []
    assert summary["status"] == "ok"
    assert summary["descriptions_pending"] == 0
    assert summary["offers_pending"] == 0
    assert summary["model_calls"] == 0
    assert summary["cost_estimate_eur"] == 0
    assert summary["reconciliation"]["ok"] is True
    assert result["descriptions"] == []
    assert result["offers"] == []


def test_same_description_in_two_offers_uses_one_call_and_two_maps():
    model = FakeModel(default=valid_extraction())
    offers = [
        _offer("a", description=DESCRIPTION),
        _offer("b", description="  " + DESCRIPTION.replace(" ", "   ") + "\n"),
    ]
    result = _run(offers, model)
    assert len(model.calls) == 1
    assert len(result["descriptions"]) == 1
    assert len(result["offers"]) == 2
    assert {offer["job_id"] for offer in result["offers"]} == {"a", "b"}
    assert {offer["description_hash"] for offer in result["offers"]} == {
        result["descriptions"][0]["description_hash"]
    }
    assert result["summary"]["model_calls"] == 1
    assert result["summary"]["offers_mapped"] == 2


def test_empty_description_is_skipped_without_a_call():
    model = FakeModel(default=valid_extraction())
    result = _run([_offer("a", description="   ")], model)
    summary = result["summary"]
    assert model.calls == []
    assert result["descriptions"][0]["status"] == "skipped"
    assert result["descriptions"][0]["error"] == "empty_description"
    assert summary["descriptions_skipped"] == 1
    assert summary["offers_mapped"] == 1
    assert summary["reconciliation"]["ok"] is True


def test_one_row_failure_is_isolated_and_run_continues():
    bad = "FAIL_THIS_ROW"

    def respond(messages):
        if bad in messages[1]["content"]:
            raise runner.ModelCallError("HTTP 400: bad row", status=400)
        return valid_extraction()

    model = FakeModel(default=respond)
    offers = [
        _offer("a", description=DESCRIPTION),
        _offer("b", description=DESCRIPTION + " " + bad),
    ]
    result = _run(offers, model)
    summary = result["summary"]
    assert summary["status"] == "degraded"
    assert summary["descriptions_ok"] == 1
    assert summary["descriptions_error"] == 1
    assert len(model.calls) == 2
    errors = [record for record in result["descriptions"] if record["status"] == "error"]
    assert len(errors) == 1
    assert errors[0]["attempts"] == 1
    assert "HTTP 400" in errors[0]["error"]
    assert summary["reconciliation"]["ok"] is True


def test_timeout_is_retried_with_backoff_until_success():
    sleeps = []
    model = FakeModel(responses=[TimeoutError("slow"), TimeoutError("slow"), valid_extraction()])
    result = _run(
        [_offer()],
        model,
        max_retries=2,
        sleep_fn=sleeps.append,
    )
    record = result["descriptions"][0]
    assert record["status"] == "ok"
    assert record["attempts"] == 3
    assert len(model.calls) == 3
    assert sleeps == [1.0, 2.0]
    assert result["summary"]["model_calls"] == 3


def test_rate_limit_is_retried_and_bounded():
    model = FakeModel(
        responses=[
            runner.ModelCallError("HTTP 429", status=429),
            valid_extraction(),
        ]
    )
    result = _run([_offer()], model, max_retries=2)
    record = result["descriptions"][0]
    assert record["status"] == "ok"
    assert record["attempts"] == 2
    assert result["summary"]["status"] == "ok"


def test_repeated_rate_limit_becomes_error_after_max_retries():
    model = FakeModel(default=runner.ModelCallError("HTTP 429", status=429))
    result = _run([_offer()], model, max_retries=2, sleep_fn=lambda _: None)
    record = result["descriptions"][0]
    assert record["status"] == "error"
    assert record["attempts"] == 3
    assert len(model.calls) == 3
    assert "HTTP 429" in record["error"]


def test_invalid_json_is_retried_and_recorded_as_error():
    model = FakeModel(responses=["not json", "still not json", "{broken"])
    result = _run([_offer()], model, max_retries=2)
    record = result["descriptions"][0]
    assert record["status"] == "error"
    assert record["validation_status"] == "invalid"
    assert "JSON" in record["error"]
    assert record["attempts"] == 3
    assert result["summary"]["status"] == "degraded"


def test_invalid_extraction_evidence_is_an_error_row():
    extraction = valid_extraction()
    extraction["skills"][0]["name"] = "COBOL"
    extraction["skills"][0]["e"] = "COBOL is required"
    model = FakeModel(default=extraction)
    result = _run([_offer()], model, max_retries=0)
    record = result["descriptions"][0]
    assert record["status"] == "error"
    assert "invalid_extraction" in record["error"]
    assert record["extraction_json"] is None


def test_endpoint_down_degrades_without_raising():
    model = FakeModel(default=runner.ModelCallError("connection error", status=0))
    offers = [_offer("a"), _offer("b", description=DESCRIPTION + " second")]
    result = _run(offers, model, max_retries=1)
    summary = result["summary"]
    assert summary["status"] == "degraded"
    assert summary["descriptions_error"] == 2
    assert summary["descriptions_ok"] == 0
    assert summary["model_calls"] == 4
    assert summary["error_summary"]
    assert summary["reconciliation"]["ok"] is True


def test_hard_stop_queues_remaining_descriptions_and_offers():
    model = FakeModel(default=valid_extraction())
    offers = [
        _offer("a", description=DESCRIPTION),
        _offer("b", description=DESCRIPTION + " second"),
        _offer("c", description=DESCRIPTION + " third"),
    ]
    # Unit cost with measured defaults is ~0.003385 EUR; 0.007 fits 2 calls.
    result = _run(offers, model, cap_run_eur=0.007, max_workers=1)
    summary = result["summary"]
    assert summary["hard_stop"] is True
    assert summary["hard_stop_reason"] == "run_cap"
    assert summary["descriptions_ok"] == 2
    assert summary["descriptions_queued"] == 1
    assert summary["descriptions_error"] == 0
    assert summary["offers_mapped"] == 2
    assert summary["offers_queued"] == 1
    assert len(model.calls) == 2
    assert summary["reconciliation"]["ok"] is True
    queued = [record for record in result["descriptions"] if record["status"] == "queued"]
    assert len(queued) == 1
    assert queued[0]["error"] is None


def test_month_cap_exhausted_queues_everything():
    model = FakeModel(default=valid_extraction())
    result = _run(
        [_offer("a", description=DESCRIPTION)],
        model,
        month_to_date_eur=1.0,
        cap_month_eur=1.0,
    )
    summary = result["summary"]
    assert model.calls == []
    assert summary["descriptions_queued"] == 1
    assert summary["offers_queued"] == 1
    assert summary["hard_stop_reason"] == "month_cap_exhausted"
    assert summary["reconciliation"]["ok"] is True


def test_batches_preserve_all_descriptions_and_order():
    model = FakeModel(default=valid_extraction())
    offers = [
        _offer(str(i), description=DESCRIPTION + f" unique {i}") for i in range(5)
    ]
    result = _run(offers, model, batch_size=2, max_workers=2)
    assert len(model.calls) == 5
    assert [offer["job_id"] for offer in result["offers"]] == ["0", "1", "2", "3", "4"]
    assert result["summary"]["descriptions_ok"] == 5
    assert result["summary"]["reconciliation"]["ok"] is True


def test_invalid_offer_key_raises_configuration_error():
    with pytest.raises(ValueError):
        _run([{"job_id": "1", "description_clean": DESCRIPTION}], FakeModel())
    with pytest.raises(ValueError):
        _run([], FakeModel(), batch_size=0)


def test_storage_version_merge_is_idempotent_and_keeps_created_at():
    from ai_extraction import storage

    version = runner.build_contract_version()
    rows = storage.apply_version_merge([], [version, version])
    assert len(rows) == 1
    created_at = rows[0]["created_at"]
    second = dict(version, created_at="2099-01-01T00:00:00+00:00")
    rows = storage.apply_version_merge(rows, [second])
    assert len(rows) == 1
    assert rows[0]["created_at"] == created_at
    changed = dict(version, prompt_hash="0" * 64)
    changed.pop("version_id")
    changed["version_id"] = runner.compute_version_id(
        changed["prompt_version"],
        changed["schema_version"],
        changed["model"],
        changed["prompt_hash"],
        changed["schema_hash"],
    )
    rows = storage.apply_version_merge(rows, [changed])
    assert len(rows) == 2
    sql = storage.version_merge_sql("job_offers.ops.ai_extraction_versions")
    assert "MERGE INTO job_offers.ops.ai_extraction_versions" in sql
    assert "WHEN NOT MATCHED THEN INSERT" in sql
    for column in ("version_id", "prompt_version", "schema_version", "model", "prompt_hash", "schema_hash"):
        assert f"t.{column} = s.{column}" in sql
    assert "WHEN MATCHED" not in sql
