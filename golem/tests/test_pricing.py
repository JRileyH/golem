"""What a run cut short cost, worked out from its log (pricing.py)."""

import asyncio
import gzip
import json

import pytest

from golem import pricing


def turn(mid, model="claude-opus-5-5", parent=None, **usage):
    event = {"type": "assistant", "message": {"id": mid, "model": model, "usage": usage}}
    if parent:
        event["parent_tool_use_id"] = parent
    return event


def write(path, events):
    with gzip.open(path, "wt") as out:
        for e in events:
            out.write(json.dumps(e) + "\n")
    return path


def test_a_model_id_finds_its_prices_by_its_longest_name():
    assert pricing.model_key("claude-opus-5-5") == "opus-5-5"
    assert pricing.model_key("claude-opus-5") == "opus-5"
    assert pricing.model_key("claude-opus-4-5-20251101") == "opus-4-5"
    assert pricing.model_key("claude-opus-4-20250514") == "opus-4"
    assert pricing.model_key("us.anthropic.claude-haiku-4-5") == "haiku-4-5"
    assert pricing.model_key("claude-sonnet-5-5[1m]") == "sonnet-5-5"
    assert pricing.model_key("gpt-5") is None
    assert pricing.model_key("<synthetic>") is None


def test_a_turn_costs_its_tokens_at_their_prices():
    # Opus 5.5: $4 in, $5 5m write, $8 1h write, $0.20 read, $20 out, per million
    usage = {"input_tokens": 1_000_000, "cache_creation_input_tokens": 2_000_000, "cache_read_input_tokens": 1_000_000,
             "output_tokens": 100_000, "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000, "ephemeral_5m_input_tokens": 1_000_000}}  # fmt: skip
    assert pricing.turn_cost("claude-opus-5-5", usage) == pytest.approx(4 + 5 + 8 + 0.20 + 2)


def test_cache_writes_with_no_split_count_as_five_minute_writes():
    assert pricing.turn_cost("claude-opus-5-5", {"cache_creation_input_tokens": 1_000_000}) == pytest.approx(5)


def test_fast_mode_us_only_inference_and_searches_cost_more():
    base = {"output_tokens": 1_000_000}
    assert pricing.turn_cost("claude-opus-5-5", base | {"speed": "fast"}) == pytest.approx(40)
    assert pricing.turn_cost("claude-opus-5-5", base | {"inference_geo": "us"}) == pytest.approx(22)
    assert pricing.turn_cost("claude-haiku-4-5", base | {"inference_geo": "us"}) == pytest.approx(5)  # before 4.6: no such option
    assert pricing.turn_cost("claude-opus-5-5", {"server_tool_use": {"web_search_requests": 3}}) == pytest.approx(0.03)


def test_haiku_5_5_prices_a_long_prompt_higher():
    short = {"input_tokens": 100_000}
    assert pricing.turn_cost("claude-haiku-5-5", short) == pytest.approx(0.01)
    assert pricing.turn_cost("claude-haiku-5-5", {"input_tokens": 50_000, "cache_read_input_tokens": 60_000}) == pytest.approx(0.025 + 0.003)


def test_a_log_counts_each_turn_once_by_its_last_usage_and_subagents_too(tmp_path):
    log = write(tmp_path / "run.jsonl.gz", [
        {"type": "system", "subtype": "init"},
        turn("m1", input_tokens=10, output_tokens=5),
        turn("m1", input_tokens=10, output_tokens=500_000),  # the same turn again, further on
        turn("m2", model="claude-haiku-5-5", parent="toolu_1", output_tokens=1_000_000),  # a subagent's
        {"type": "user", "message": {"content": []}},
    ])  # fmt: skip
    found = pricing.from_log(log)
    assert found["cost_usd"] == pytest.approx(10 * 4e-6 + 500_000 * 20e-6 + 0.50)
    assert found["num_turns"] == 1  # the run's own
    assert found["input_tokens"] == 10 and found["output_tokens"] == 1_500_000


def test_a_model_with_no_price_leaves_the_cost_empty_not_short(tmp_path):
    log = write(tmp_path / "run.jsonl.gz", [turn("m1", output_tokens=1000), turn("m2", model="glm-4.6", output_tokens=1000)])
    found = pricing.from_log(log)
    assert found["cost_usd"] is None and found["output_tokens"] == 2000


def test_fill_keeps_a_cost_the_harness_gave(tmp_path):
    log = write(tmp_path / "run.jsonl.gz", [turn("m1", output_tokens=1_000_000)])
    said = {"num_turns": 3, "cost_usd": 1.5, "input_tokens": 9, "output_tokens": 9}
    assert pricing.fill(said, log) == said


def test_fill_works_out_a_cost_the_harness_never_gave_and_marks_it(tmp_path):
    log = write(tmp_path / "run.jsonl.gz", [turn("m1", output_tokens=1_000_000)])
    assert pricing.fill({}, log) == {"num_turns": 1, "input_tokens": 0, "output_tokens": 1_000_000, "cost_usd": 20.0, "cost_estimated": 1}
    # a result without a cost keeps its own counts
    assert pricing.fill({"num_turns": 7, "cost_usd": None}, log)["num_turns"] == 7


def test_fill_with_no_log_or_nothing_in_it_changes_nothing(tmp_path):
    assert pricing.fill({}, None) == {}
    assert pricing.fill({}, tmp_path / "gone.jsonl.gz") == {}
    assert pricing.fill({"cost_usd": None}, write(tmp_path / "run.jsonl.gz", [{"type": "system"}])) == {"cost_usd": None}


def test_runs_that_ended_without_a_cost_get_one_from_their_log_once(golem, tmp_path):
    project = asyncio.run(golem.new_project("cards"))
    priced = golem.store.start_run(project.id, "build", "claude-opus-5-5", str(write(tmp_path / "a.jsonl.gz", [turn("m1", output_tokens=1_000_000)])))
    golem.store.finish_run(priced, "killed")
    said = golem.store.start_run(project.id, "build", "claude-opus-5-5", str(tmp_path / "b.jsonl.gz"))
    golem.store.finish_run(said, "verdict", cost_usd=0.5)
    gone = golem.store.start_run(project.id, "build", "claude-opus-5-5", str(tmp_path / "gone.jsonl.gz"))
    golem.store.finish_run(gone, "killed")

    asyncio.run(golem.scheduler.missing_costs())
    assert golem.store.run(priced)["cost_usd"] == pytest.approx(20) and golem.store.run(priced)["cost_estimated"] == 1
    assert golem.store.run(said)["cost_usd"] == 0.5 and golem.store.run(said)["cost_estimated"] == 0
    assert golem.store.run(gone)["cost_usd"] is None

    golem.store.set_usage(priced, cost_usd=None)
    asyncio.run(golem.scheduler.missing_costs())  # done once: kv costs-filled
    assert golem.store.run(priced)["cost_usd"] is None
