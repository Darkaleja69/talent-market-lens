"""T-04 idempotency tests: deterministic version, dedup and cache hits."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_extraction import contract, runner  # noqa: E402
from _ai_fixtures import DESCRIPTION, valid_extraction  # noqa: E402
from test_ai_runner import FakeModel, _offer, _run  # noqa: E402


def test_same_contract_tuple_twice_yields_same_version_and_one_row():
    first = runner.build_contract_version()
    second = runner.build_contract_version()
    assert first["version_id"] == second["version_id"]
    assert runner.version_record(
        first["prompt_version"],
        first["schema_version"],
        first["model"],
        first["prompt_hash"],
        first["schema_hash"],
    )["version_id"] == first["version_id"]
    from ai_extraction import storage

    rows = storage.apply_version_merge([], [first])
    rows = storage.apply_version_merge(rows, [second])
    assert len(rows) == 1
    assert rows[0]["version_id"] == first["version_id"]


def test_changing_prompt_hash_changes_version_and_forces_extraction():
    old = runner.build_contract_version()
    new = runner.build_contract_version(prompt_bytes=contract.PROMPT_PATH.read_bytes() + b"\n# change")
    assert new["version_id"] != old["version_id"]
    assert new["prompt_hash"] != old["prompt_hash"]
    assert new["schema_hash"] == old["schema_hash"]
    assert new["model"] == old["model"]

    model = FakeModel(default=valid_extraction())
    offers = [_offer()]
    first = _run(offers, model, version=old)
    cached = runner.cache_from_descriptions(first["descriptions"], old["version_id"])
    assert len(model.calls) == 1
    # Same version: cache hit, no model call.
    model_same = FakeModel(default=valid_extraction())
    same = _run(offers, model_same, version=old, cached=cached)
    assert model_same.calls == []
    assert same["summary"]["cache_hits"] == 1
    assert same["summary"]["descriptions_ok"] == 1
    # New prompt hash: new version, old cache is not reused and the row is extracted.
    model_new = FakeModel(default=valid_extraction())
    fresh = _run(offers, model_new, version=new, cached=cached)
    assert len(model_new.calls) == 1
    assert fresh["summary"]["cache_hits"] == 0
    assert fresh["descriptions"][0]["version_id"] == new["version_id"]
    assert fresh["descriptions"][0]["version_id"] != old["version_id"]


def test_double_execution_with_cache_makes_no_new_calls():
    model = FakeModel(default=valid_extraction())
    offers = [
        _offer("a", description=DESCRIPTION),
        _offer("b", description=DESCRIPTION),
    ]
    first = _run(offers, model)
    assert len(model.calls) == 1
    cached = runner.cache_from_descriptions(
        first["descriptions"], first["version"]["version_id"]
    )
    second_model = FakeModel(default=valid_extraction())
    second = _run(offers, second_model, cached=cached)
    assert second_model.calls == []
    summary = second["summary"]
    assert summary["cache_hits"] == 1
    assert summary["model_calls"] == 0
    assert summary["cost_estimate_eur"] == 0
    assert summary["input_tokens"] == 0
    assert summary["output_tokens"] == 0
    assert summary["offers_mapped"] == 2
    assert summary["reconciliation"]["ok"] is True
    assert second["descriptions"][0]["cache_hit"] is True
    assert second["descriptions"][0]["extraction_json"] == first["descriptions"][0]["extraction_json"]


def test_cached_error_is_not_reused_and_is_retried():
    failing = FakeModel(default=runner.ModelCallError("HTTP 503", status=503))
    offers = [_offer()]
    first = _run(offers, failing, max_retries=0)
    assert first["descriptions"][0]["status"] == "error"
    cached = runner.cache_from_descriptions(
        first["descriptions"], first["version"]["version_id"]
    )
    assert cached == {}
    second = _run(offers, FakeModel(default=valid_extraction()), cached=cached)
    assert second["descriptions"][0]["status"] == "ok"
    assert second["summary"]["cache_hits"] == 0


def test_same_description_in_two_offers_one_call_two_maps_and_cache():
    model = FakeModel(default=valid_extraction())
    offers = [_offer("a"), _offer("b", source="multi_site")]
    result = _run(offers, model)
    assert len(model.calls) == 1
    assert result["summary"]["descriptions_ok"] == 1
    assert result["summary"]["offers_mapped"] == 2
    maps = {(offer["source_scraper"], offer["job_id"]): offer for offer in result["offers"]}
    assert set(maps) == {("linkedin", "a"), ("multi_site", "b")}
    assert maps[("linkedin", "a")]["description_hash"] == maps[("multi_site", "b")]["description_hash"]
    assert maps[("linkedin", "a")]["version_id"] == maps[("multi_site", "b")]["version_id"]


def test_changed_description_produces_a_new_hash_and_row():
    model = FakeModel(default=valid_extraction())
    first_offer = _offer("a", description=DESCRIPTION)
    second_offer = _offer("a", description=DESCRIPTION + " Updated requirement: Go.")
    first = _run([first_offer], model)
    second = _run([second_offer], model)
    assert first["descriptions"][0]["description_hash"] != second["descriptions"][0]["description_hash"]
    assert first["descriptions"][0]["version_id"] == second["descriptions"][0]["version_id"]
    assert len(model.calls) == 2


def test_cache_is_scoped_by_version_id():
    model = FakeModel(default=valid_extraction())
    first = _run([_offer()], model)
    cached = runner.cache_from_descriptions(
        first["descriptions"], first["version"]["version_id"]
    )
    other_version = runner.build_contract_version(schema_bytes=contract.SCHEMA_PATH.read_bytes() + b" ")
    assert other_version["version_id"] != first["version"]["version_id"]
    second_model = FakeModel(default=valid_extraction())
    result = _run([_offer()], second_model, version=other_version, cached=cached)
    assert len(second_model.calls) == 1
    assert result["summary"]["cache_hits"] == 0
    assert result["descriptions"][0]["version_id"] == other_version["version_id"]


def test_summary_counts_reconcile_with_queue_and_skipped():
    offers = [
        _offer("ok", description=DESCRIPTION),
        _offer("empty", description=""),
        _offer("queued", description=DESCRIPTION + " third"),
    ]
    result = _run(
        offers,
        FakeModel(default=valid_extraction()),
        cap_run_eur=0.004,  # fits one call with the measured estimate
        max_workers=1,
    )
    summary = result["summary"]
    assert summary["descriptions_ok"] == 1
    assert summary["descriptions_skipped"] == 1
    assert summary["descriptions_queued"] == 1
    assert summary["descriptions_pending"] == (
        summary["descriptions_ok"]
        + summary["descriptions_error"]
        + summary["descriptions_skipped"]
        + summary["descriptions_queued"]
    )
    assert summary["offers_pending"] == summary["offers_mapped"] + summary["offers_queued"]
    assert summary["reconciliation"]["ok"] is True
