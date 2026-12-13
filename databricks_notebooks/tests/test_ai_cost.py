"""Cost estimation and hard-stop tests for extraction contract v1.

Prices are USD per million tokens; the EUR conversion uses ``usd_per_eur`` and
the run/month caps never allow more descriptions than the budget.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import cli, cost  # noqa: E402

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
