"""Cost estimation and hard-stop tests for extraction contract v1.

Prices are USD per million tokens; the EUR conversion uses ``usd_per_eur`` and
the run/month caps never allow more descriptions than the budget.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import cli, contract, cost, runner  # noqa: E402

MEASURED_INPUT = 2300
MEASURED_OUTPUT = 700
UNIT = ((MEASURED_INPUT * 0.07) + (MEASURED_OUTPUT * 0.30)) / 1_000_000 / 1.08


def test_prices_match_the_contract_plan():
    assert cost.MODEL_PRICES["gpt-oss-20b"] == {"input": 0.07, "output": 0.30}
    assert cost.MODEL_PRICES["gpt-oss-120b"] == {"input": 0.15, "output": 0.60}
    assert cost.MODEL_PRICES["llama-3.3-70b"] == {"input": 0.50, "output": 1.50}
    assert cost.MODEL_PRICES["llama-3.1-8b"] == {"input": 0.15, "output": 0.45}


def test_model_key_accepts_endpoint_names():
    assert cost.model_key("databricks-gpt-oss-20b") == "gpt-oss-20b"
    assert cost.model_key("GPT-OSS-20B") == "gpt-oss-20b"
    assert cost.model_key("llama-3.3-70b-instruct") == "llama-3.3-70b"
    assert (
        cost.model_key("databricks-meta-llama-3-3-70b-instruct") == "llama-3.3-70b"
    )
    assert (
        cost.model_key("databricks-meta-llama-3-1-8b-instruct") == "llama-3.1-8b"
    )
    assert cost.model_key("meta-llama-3-1-8b-instruct") == "llama-3.1-8b"
    assert cost.prices_for("databricks-meta-llama-3-3-70b-instruct") == cost.MODEL_PRICES[
        "llama-3.3-70b"
    ]


def test_tokens_are_estimated_with_chars_over_four():
    assert cost.estimate_tokens(0) == 0
    assert cost.estimate_tokens(1) == 1
    assert cost.estimate_tokens(4) == 1
    assert cost.estimate_tokens(5) == 2
    assert cost.estimate_tokens(4496) == 1124
    assert cost.estimate_tokens(4497) == 1125


def test_unit_cost_matches_the_measured_example():
    assert cost.unit_cost_eur(1707, 688, "gpt-oss-20b") == pytest.approx(
        ((1707 * 0.07) + (688 * 0.30)) / 1_000_000 / 1.08
    )
    assert cost.unit_cost_eur(MEASURED_INPUT, MEASURED_OUTPUT, "gpt-oss-20b") == pytest.approx(
        UNIT
    )


def test_estimate_within_the_run_cap():
    result = cost.estimate(500, MEASURED_INPUT, MEASURED_OUTPUT, "gpt-oss-20b")
    assert result["hard_stop"] is False
    assert result["reason"] == "within_cap"
    assert result["max_descriptions"] == 500
    assert result["queued"] == 0
    assert result["estimated_cost_eur"] == pytest.approx(500 * UNIT)
    assert result["remaining_month_eur"] == pytest.approx(1.0)


def test_run_cap_queues_the_rest():
    result = cost.estimate(2000, MEASURED_INPUT, MEASURED_OUTPUT, "gpt-oss-20b")
    assert result["hard_stop"] is True
    assert result["reason"] == "run_cap"
    assert result["max_descriptions"] == 727
    assert result["queued"] == 2000 - 727
    assert result["effective_cap_eur"] == pytest.approx(0.25)


def test_month_cap_limits_a_run():
    result = cost.estimate(
        1000,
        MEASURED_INPUT,
        MEASURED_OUTPUT,
        "gpt-oss-20b",
        cap_run_eur=0.25,
        cap_month_eur=1.00,
        month_to_date_eur=0.90,
    )
    assert result["hard_stop"] is True
    assert result["reason"] == "month_cap"
    assert result["remaining_month_eur"] == pytest.approx(0.10)
    assert result["max_descriptions"] == 291


def test_month_cap_exhausted_stops_everything():
    result = cost.estimate(
        1000,
        MEASURED_INPUT,
        MEASURED_OUTPUT,
        "gpt-oss-20b",
        cap_run_eur=0.25,
        cap_month_eur=1.00,
        month_to_date_eur=1.00,
    )
    assert result["hard_stop"] is True
    assert result["reason"] == "month_cap_exhausted"
    assert result["max_descriptions"] == 0
    assert result["queued"] == 1000


def test_zero_tokens_cost_nothing_and_do_not_queue():
    result = cost.estimate(100, 0, 0, "gpt-oss-20b")
    assert result["unit_cost_eur"] == 0
    assert result["reason"] == "cost_zero"
    assert result["hard_stop"] is False
    assert result["max_descriptions"] == 100


def test_month_to_date_sums_only_current_month_and_valid_costs():
    runs = [
        {"started_at": "2026-12-01T00:00:00Z", "cost_estimate_eur": 0.10},
        {"started_at": "2026-12-16T12:00:00+00:00", "cost_estimate_eur": 0.05},
        {"started_at": "2026-11-30T23:59:59Z", "cost_estimate_eur": 0.90},
        {"started_at": "2026-12-10T00:00:00Z", "cost_estimate_eur": -1.0},
        {"started_at": "2026-12-10T00:00:00Z", "cost_estimate_eur": True},
        {"started_at": "not-a-date", "cost_estimate_eur": 0.20},
        "not-a-dict",
    ]
    total = cost.month_to_date_eur(runs, now="2026-12-16T18:00:00Z")
    assert total == pytest.approx(0.15)


def test_storage_month_to_date_reads_runs_without_warehouse():
    from ai_extraction import storage

    class _Row:
        def __init__(self, data):
            self.data = data

        def asDict(self, recursive=True):
            return self.data

    class _Frame:
        def collect(self):
            return [
                _Row({"started_at": "2026-12-16T18:00:00Z", "finished_at": None, "cost_estimate_eur": 0.02}),
                _Row({"started_at": "2026-11-01T00:00:00Z", "finished_at": None, "cost_estimate_eur": 0.50}),
            ]

    class _Catalog:
        def tableExists(self, name):
            return name == "job_offers.ops.ai_extraction_runs"

    class _Spark:
        def __init__(self):
            self.sqls = []
            self.catalog = _Catalog()

        def sql(self, statement):
            self.sqls.append(statement)
            return _Frame()

    spark = _Spark()
    total = storage.month_to_date_cost(spark, catalog="job_offers", now="2026-12-16T19:00:00Z")
    assert total == pytest.approx(0.02)
    assert "job_offers.ops.ai_extraction_runs" in spark.sqls[0]
    assert "SELECT started_at, finished_at, cost_estimate_eur" in spark.sqls[0]


def test_run_budget_zero_limit_blocks_positive_estimate_and_allows_zero_cost():
    budget = runner.RunBudget(0.0, 0.003)
    assert budget.reserve() is False
    assert budget.snapshot() == {"spent_eur": 0.0, "reserved_eur": 0.0}

    zero_cost = runner.RunBudget(0.0, 0.0)
    assert zero_cost.reserve() is True
    zero_cost.settle(0.0)
    assert zero_cost.snapshot() == {"spent_eur": 0.0, "reserved_eur": 0.0}


def test_cost_zero_estimate_still_enforces_cap_when_model_returns_real_usage():
    from _ai_fixtures import DESCRIPTION, valid_extraction

    zero_payload = {
        "choices": [
            {
                "message": {"content": json.dumps(valid_extraction())},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0},
    }
    cost_payload = {
        "choices": [
            {
                "message": {"content": json.dumps(valid_extraction())},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 1000},
    }

    class _Model:
        def __init__(self, payload):
            self.payload = payload
            self.calls = 0

        def __call__(self, messages, *, schema, max_tokens, timeout_s):
            self.calls += 1
            return self.payload

    offers = [
        {
            "source_scraper": "linkedin",
            "job_id": str(index),
            "description_clean": DESCRIPTION + f" variant {index}",
        }
        for index in range(3)
    ]
    free_model = _Model(zero_payload)
    free = runner.run_extraction(
        offers,
        free_model,
        max_workers=1,
        input_tokens_estimate=0,
        output_tokens_estimate=0,
        cap_run_eur=0.0005,
        sleep_fn=lambda _: None,
    )
    assert free_model.calls == 3
    assert free["summary"]["descriptions_ok"] == 3
    assert free["summary"]["descriptions_queued"] == 0
    assert free["summary"]["cost_estimate_eur"] == 0
    assert free["summary"]["hard_stop"] is False
    assert free["summary"]["hard_stop_reason"] == "cost_zero"
    assert free["summary"]["reconciliation"]["ok"] is True

    paid_model = _Model(cost_payload)
    paid = runner.run_extraction(
        offers,
        paid_model,
        max_workers=1,
        input_tokens_estimate=0,
        output_tokens_estimate=0,
        cap_run_eur=0.0005,
        sleep_fn=lambda _: None,
    )
    summary = paid["summary"]
    assert paid_model.calls == 1
    assert summary["descriptions_ok"] == 1
    assert summary["descriptions_queued"] == 2
    assert summary["offers_queued"] == 2
    assert summary["cost_estimate_eur"] == pytest.approx(
        cost.unit_cost_eur(1000, 1000, contract.MODEL)
    )
    assert summary["cost_estimate_eur"] > 0.0005
    assert summary["hard_stop"] is True
    assert summary["hard_stop_reason"] == "run_cap"
    assert summary["reconciliation"]["ok"] is True


def test_validation_exception_settles_budget_once_after_valid_response(monkeypatch):
    from _ai_fixtures import DESCRIPTION, valid_extraction
    from ai_extraction import validate

    payload = {
        "choices": [
            {
                "message": {"content": json.dumps(valid_extraction())},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50},
    }

    class _Model:
        def __init__(self):
            self.calls = 0

        def __call__(self, messages, *, schema, max_tokens, timeout_s):
            self.calls += 1
            return payload

    def boom(*args, **kwargs):
        raise RuntimeError("validator crashed")

    monkeypatch.setattr(validate, "validate_extraction", boom)
    budget = runner.RunBudget(1.0, 0.01)
    model = _Model()
    record = runner._process_one(
        DESCRIPTION,
        DESCRIPTION,
        "hash-1",
        [{"role": "system", "content": "sys"}, {"role": "user", "content": "usr"}],
        model,
        runner.build_contract_version(),
        contract.load_schema(),
        10.0,
        0,
        1.0,
        8.0,
        lambda _: None,
        lambda: "now",
        budget=budget,
    )
    expected = cost.unit_cost_eur(100, 50, contract.MODEL)
    assert model.calls == 1
    assert record["status"] == "error"
    assert record["attempts"] == 1
    assert record["input_tokens"] == 100
    assert record["output_tokens"] == 50
    assert record["cost_estimate_eur"] == pytest.approx(expected)
    assert "RuntimeError" in record["error"]
    assert budget.snapshot()["spent_eur"] == pytest.approx(expected)
    assert budget.snapshot()["reserved_eur"] == pytest.approx(0.0)


def test_concurrent_worker_exception_does_not_double_settle_or_release_reservations(
    monkeypatch,
):
    from _ai_fixtures import DESCRIPTION, valid_extraction
    from ai_extraction import validate

    payload = {
        "choices": [
            {
                "message": {"content": json.dumps(valid_extraction())},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50},
    }

    class _Model:
        def __call__(self, messages, *, schema, max_tokens, timeout_s):
            return payload

    original_validate = validate.validate_extraction

    def flaky(extraction, *, description, schema):
        if description.endswith(" boom"):
            raise RuntimeError("validator crashed")
        return original_validate(extraction, description=description, schema=schema)

    created = []
    original_budget = runner.RunBudget

    class _CapturingBudget(original_budget):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            created.append(self)

    monkeypatch.setattr(validate, "validate_extraction", flaky)
    monkeypatch.setattr(runner, "RunBudget", _CapturingBudget)
    offers = [
        {"source_scraper": "linkedin", "job_id": "1", "description_clean": DESCRIPTION},
        {
            "source_scraper": "linkedin",
            "job_id": "2",
            "description_clean": DESCRIPTION + " boom",
        },
    ]
    result = runner.run_extraction(
        offers,
        _Model(),
        max_workers=2,
        max_retries=0,
        sleep_fn=lambda _: None,
    )
    expected = 2 * cost.unit_cost_eur(100, 50, contract.MODEL)
    assert result["summary"]["descriptions_ok"] == 1
    assert result["summary"]["descriptions_error"] == 1
    assert result["summary"]["cost_estimate_eur"] == pytest.approx(expected)
    assert len(created) == 1
    assert created[0].snapshot()["spent_eur"] == pytest.approx(expected)
    assert created[0].snapshot()["reserved_eur"] == pytest.approx(0.0)


def test_invalid_json_with_usage_records_tokens_cost_and_retries():
    from _ai_fixtures import DESCRIPTION

    truncated = {
        "choices": [
            {
                "message": {
                    "content": '{"skills": [{"name": "Python", "must": true'
                },
                "finish_reason": "length",
            }
        ],
        "usage": {"prompt_tokens": 5000, "completion_tokens": 4000},
    }

    class _Model:
        def __init__(self):
            self.calls = 0

        def __call__(self, messages, *, schema, max_tokens, timeout_s):
            self.calls += 1
            return truncated

    model = _Model()
    result = runner.run_extraction(
        [
            {
                "source_scraper": "linkedin",
                "job_id": "1",
                "description_clean": DESCRIPTION,
            }
        ],
        model,
        max_workers=1,
        max_retries=2,
        sleep_fn=lambda _: None,
    )
    record = result["descriptions"][0]
    per_call = cost.unit_cost_eur(5000, 4000, contract.MODEL)
    assert model.calls == 3
    assert record["status"] == "error"
    assert record["attempts"] == 3
    assert record["input_tokens"] == 15000
    assert record["output_tokens"] == 12000
    assert record["cost_estimate_eur"] == pytest.approx(3 * per_call)
    assert record["cost_estimate_eur"] > 0
    assert "JSON" in record["error"]
    assert result["summary"]["cost_estimate_eur"] == pytest.approx(3 * per_call)
    assert result["summary"]["model_calls"] == 3
    assert result["summary"]["status"] == "degraded"


def test_finish_reason_length_truncated_content_counts_estimated_cost():
    from _ai_fixtures import DESCRIPTION

    truncated_content = '{"seniority": {"v": "Senior", "c": "high", "e": "Senior Data'
    payload = {
        "choices": [
            {
                "message": {"content": truncated_content},
                "finish_reason": "length",
            }
        ],
        "usage": {},
    }
    result = runner.run_extraction(
        [
            {
                "source_scraper": "linkedin",
                "job_id": "1",
                "description_clean": DESCRIPTION,
            }
        ],
        lambda *args, **kwargs: payload,
        max_workers=1,
        max_retries=0,
    )
    record = result["descriptions"][0]
    assert record["status"] == "error"
    assert record["attempts"] == 1
    assert "JSON" in record["error"]
    assert record["input_tokens"] > 0
    assert record["output_tokens"] == cost.estimate_tokens(len(truncated_content))
    assert record["cost_estimate_eur"] == pytest.approx(
        cost.unit_cost_eur(
            record["input_tokens"], record["output_tokens"], contract.MODEL
        )
    )
    assert record["cost_estimate_eur"] > 0


def test_invalid_json_retry_budget_cuts_calls_and_queues_remaining():
    from _ai_fixtures import DESCRIPTION

    payload = {
        "choices": [
            {
                "message": {"content": '{"truncated": true'},
                "finish_reason": "length",
            }
        ],
        "usage": {"prompt_tokens": 100000, "completion_tokens": 100000},
    }

    class _Model:
        def __init__(self):
            self.calls = 0

        def __call__(self, messages, *, schema, max_tokens, timeout_s):
            self.calls += 1
            return payload

    model = _Model()
    offers = [
        {"source_scraper": "linkedin", "job_id": "1", "description_clean": DESCRIPTION},
        {
            "source_scraper": "linkedin",
            "job_id": "2",
            "description_clean": DESCRIPTION + " extra",
        },
    ]
    result = runner.run_extraction(
        offers,
        model,
        max_workers=1,
        max_retries=2,
        sleep_fn=lambda _: None,
        cap_run_eur=0.007,
    )
    summary = result["summary"]
    assert model.calls == 1
    assert summary["descriptions_error"] == 1
    assert summary["descriptions_queued"] == 1
    assert summary["offers_queued"] == 1
    assert summary["hard_stop"] is True
    assert summary["hard_stop_reason"] == "run_cap"
    assert summary["cost_estimate_eur"] > 0.007
    assert summary["reconciliation"]["ok"] is True
    error_record = next(
        record for record in result["descriptions"] if record["status"] == "error"
    )
    assert error_record["attempts"] == 1
    assert error_record["input_tokens"] == 100000
    assert error_record["output_tokens"] == 100000
    assert error_record["cost_estimate_eur"] == pytest.approx(
        cost.unit_cost_eur(100000, 100000, contract.MODEL)
    )
    assert "budget_exhausted" in error_record["error"]


def test_budget_cut_retry_without_queue_reports_hard_stop_for_run_and_month():
    from _ai_fixtures import DESCRIPTION

    payload = {
        "choices": [
            {
                "message": {"content": '{"truncated": true'},
                "finish_reason": "length",
            }
        ],
        "usage": {"prompt_tokens": 100000, "completion_tokens": 100000},
    }

    class _Model:
        def __call__(self, messages, *, schema, max_tokens, timeout_s):
            return payload

    offers = [
        {"source_scraper": "linkedin", "job_id": "1", "description_clean": DESCRIPTION}
    ]
    run_cap = runner.run_extraction(
        offers,
        _Model(),
        max_workers=1,
        max_retries=2,
        sleep_fn=lambda _: None,
        cap_run_eur=0.007,
    )
    run_summary = run_cap["summary"]
    assert run_summary["descriptions_error"] == 1
    assert run_summary["descriptions_queued"] == 0
    run_record = run_cap["descriptions"][0]
    assert run_record["attempts"] == 1
    assert run_record["cost_estimate_eur"] > 0.007
    assert "budget_exhausted" in run_record["error"]
    assert run_summary["hard_stop"] is True
    assert run_summary["hard_stop_reason"] == "run_cap"
    assert run_summary["reconciliation"]["ok"] is True

    month_cap = runner.run_extraction(
        offers,
        _Model(),
        max_workers=1,
        max_retries=2,
        sleep_fn=lambda _: None,
        cap_run_eur=0.25,
        cap_month_eur=1.0,
        month_to_date_eur=0.996,
    )
    month_summary = month_cap["summary"]
    assert month_summary["descriptions_error"] == 1
    assert month_summary["descriptions_queued"] == 0
    assert "budget_exhausted" in month_cap["descriptions"][0]["error"]
    assert month_summary["hard_stop"] is True
    assert month_summary["hard_stop_reason"] == "month_cap"
    assert month_summary["reconciliation"]["ok"] is True


def test_retry_budget_stops_calls_and_queues_remaining_after_cap_overrun():
    import json

    from _ai_fixtures import DESCRIPTION, valid_extraction

    class _Model:
        def __init__(self):
            self.calls = 0

        def __call__(self, messages, *, schema, max_tokens, timeout_s):
            self.calls += 1
            extraction = valid_extraction()
            extraction["skills"][0]["name"] = "COBOL"
            extraction["skills"][0]["e"] = "COBOL is required"
            # Invalid extraction (evidence not in description) with explicit
            # usage far above the reserved per-call estimate.
            return {
                "choices": [
                    {
                        "message": {"content": json.dumps(extraction)},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 100000, "completion_tokens": 100000},
            }

    model = _Model()
    offers = [
        {"source_scraper": "linkedin", "job_id": "1", "description_clean": DESCRIPTION},
        {"source_scraper": "linkedin", "job_id": "2", "description_clean": DESCRIPTION + " extra"},
    ]
    result = runner.run_extraction(
        offers,
        model,
        max_workers=1,
        max_retries=2,
        sleep_fn=lambda _: None,
        cap_run_eur=0.007,
    )
    summary = result["summary"]
    assert model.calls == 1
    assert summary["descriptions_queued"] == 1
    assert summary["offers_queued"] == 1
    assert summary["hard_stop"] is True
    assert summary["hard_stop_reason"] == "run_cap"
    assert summary["cost_estimate_eur"] > 0.007
    assert summary["reconciliation"]["ok"] is True


def test_degraded_run_keeps_offer_maps_and_gold_without_ai_values():
    from ai_extraction import gold, runner
    from _ai_fixtures import DESCRIPTION, valid_extraction

    extraction = valid_extraction()
    extraction["skills"][0]["name"] = "COBOL"
    extraction["skills"][0]["e"] = "COBOL is required"
    offers = [
        {"source_scraper": "linkedin", "job_id": "1", "description_clean": DESCRIPTION},
        {"source_scraper": "linkedin", "job_id": "2", "description_clean": DESCRIPTION},
    ]
    result = runner.run_extraction(
        offers,
        lambda *args, **kwargs: extraction,
        max_workers=1,
        max_retries=0,
    )
    assert result["summary"]["status"] == "degraded"
    assert result["summary"]["offers_mapped"] == 2
    assert result["summary"]["reconciliation"]["ok"] is True
    row = gold.offer_ai_row(
        offers[0], result["offers"], result["descriptions"], [result["version"]]
    )
    assert all(value is None for value in row.values())


def test_notebook_wires_month_to_date_budget():
    from pathlib import Path

    notebook = json.loads(
        (
            Path(__file__).resolve().parents[1] / "ai_extraction_build.ipynb"
        ).read_text(encoding="utf-8")
    )
    code = "\n".join("".join(cell["source"]) for cell in notebook["cells"])
    assert "storage.month_to_date_cost(spark, catalog=CATALOG)" in code
    assert "month_to_date_eur=month_to_date_eur" in code
    assert '"month_to_date_eur": month_to_date_eur' in code


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        cost.estimate(10, 1, 1, "unknown-model")
    with pytest.raises(ValueError):
        cost.estimate(-1, 1, 1, "gpt-oss-20b")
    with pytest.raises(ValueError):
        cost.estimate(10, 1, 1, "gpt-oss-20b", cap_run_eur=-0.1)
    with pytest.raises(ValueError):
        cost.unit_cost_eur(1, 1, "gpt-oss-20b", usd_per_eur=0)


def test_cli_cost_exit_codes(capsys):
    common = [
        "cost",
        "--input-tokens",
        str(MEASURED_INPUT),
        "--output-tokens",
        str(MEASURED_OUTPUT),
        "--model",
        "gpt-oss-20b",
        "--cap-run-eur",
        "0.25",
        "--cap-month-eur",
        "1.00",
        "--month-to-date-eur",
        "0",
    ]
    assert cli.main(common + ["--pending", "500"]) == 0
    assert cli.main(common + ["--pending", "5000"]) == 1
    assert (
        cli.main(
            [
                "cost",
                "--pending",
                "10",
                "--input-tokens",
                "10",
                "--output-tokens",
                "10",
                "--model",
                "unknown-model",
            ]
        )
        == 2
    )
    capsys.readouterr()
