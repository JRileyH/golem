"""What a run cost at API prices, from its log: for runs Claude Code never said, because they ended
without a result (killed for memory, stopped, gone quiet, or golem ended them after their verdict).

Claude Code's `result` line says what a run cost (`total_cost_usd`), and golem keeps that. A run with
no result line kept no cost, so spend left out exactly the runs that went wrong. Every model turn in
the log carries its model and usage, though, so the cost is worked out here from Anthropic's prices
(PRICES) and kept marked as estimated (runs.cost_estimated). Subagents' turns count, as in Claude
Code's own total. A model not in PRICES (another harness's, or one newer than this table) prices at
nothing known: its tokens are kept, its cost stays empty.

PRICES is https://platform.claude.com/docs/en/about-claude/pricing as of 2026-12-16 (first-party API,
global routing), in dollars per million tokens: base input, 5-minute cache write, 1-hour cache
write, cache read, output. Update it when Anthropic's prices change or a model is added.

Pure, but for reading the log.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .watch import Tail, message

# input, 5m cache write, 1h cache write, cache read, output: $ per million tokens
PRICES: dict[str, tuple[float, float, float, float, float]] = {
    "fable-5-2": (8, 10, 16, 0.20, 40),
    "mythos-5-2": (8, 10, 16, 0.20, 40),
    "fable-5-1": (10, 12.50, 20, 0.25, 50),
    "mythos-5-1": (10, 12.50, 20, 0.25, 50),
    "fable-5": (10, 12.50, 20, 1, 50),
    "mythos-5": (10, 12.50, 20, 1, 50),
    "opus-5-5": (4, 5, 8, 0.20, 20),
    "opus-5": (5, 6.25, 10, 0.50, 25),
    "opus-4-8": (5, 6.25, 10, 0.50, 25),
    "opus-4-7": (5, 6.25, 10, 0.50, 25),
    "opus-4-6": (5, 6.25, 10, 0.50, 25),
    "opus-4-5": (5, 6.25, 10, 0.50, 25),
    "opus-4-1": (15, 18.75, 30, 1.50, 75),
    "opus-4": (15, 18.75, 30, 1.50, 75),
    "sonnet-5-5": (2, 2.50, 4, 0.10, 10),
    "sonnet-5": (2, 2.50, 4, 0.20, 10),
    "sonnet-4-6": (3, 3.75, 6, 0.30, 15),
    "sonnet-4-5": (3, 3.75, 6, 0.30, 15),
    "sonnet-4": (3, 3.75, 6, 0.30, 15),
    "haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
    "haiku-4-5": (1, 1.25, 2, 0.10, 5),
}
# Haiku 5.5 costs more for a prompt (its input, cache reads and cache writes) over 100,000 tokens.
LONG_PROMPT = 100_000
LONG_PRICES = {"haiku-5-5": (0.50, 0.625, 1, 0.05, 2.50)}
FAST = {"fable-5-2", "mythos-5-2", "opus-5-5", "opus-5"}  # fast mode: twice the price
US_ONLY = 1.1  # inference_geo "us", on Claude 4.6 and later
BEFORE_GEO = {"opus-4-5", "opus-4-1", "opus-4", "sonnet-4-5", "sonnet-4", "haiku-4-5"}
WEB_SEARCH = 0.01  # $ per search
FILLED = "costs-filled"  # kv: earlier runs with no cost got theirs from their logs (Scheduler.missing_costs)


def model_key(model: str) -> str | None:
    """A model id's row in PRICES: `claude-opus-4-5-20251101`, `us.anthropic.claude-haiku-4-5` and
    `claude-opus-5-5[1m]` all find theirs, by the longest name it starts with."""
    name = model.split("claude-", 1)[-1].split("[", 1)[0] if "claude-" in model else ""
    found = [k for k in PRICES if name == k or name.startswith(k + "-")]
    return max(found, key=len) if found else None


def turn_cost(model: str, usage: dict) -> float | None:
    """One model turn's cost, in dollars; None for a model with no price here."""
    key = model_key(model)
    if key is None:
        return None
    n = {k: int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}
    split = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else {}
    hour = int(split.get("ephemeral_1h_input_tokens") or 0)
    five = n["cache_creation_input_tokens"] - hour if split else n["cache_creation_input_tokens"]  # unsplit: as 5-minute writes
    prompt = n["input_tokens"] + n["cache_creation_input_tokens"] + n["cache_read_input_tokens"]
    price = LONG_PRICES[key] if key in LONG_PRICES and prompt > LONG_PROMPT else PRICES[key]
    base, write5, write1h, read, out = price
    cost = (n["input_tokens"] * base + five * write5 + hour * write1h + n["cache_read_input_tokens"] * read + n["output_tokens"] * out) / 1e6
    if usage.get("speed") == "fast" and key in FAST:
        cost *= 2
    if usage.get("inference_geo") == "us" and key not in BEFORE_GEO:
        cost *= US_ONLY
    searches = (usage.get("server_tool_use") or {}).get("web_search_requests") if isinstance(usage.get("server_tool_use"), dict) else 0
    return cost + int(searches or 0) * WEB_SEARCH


@dataclass
class Estimate:
    """What a run's log says it used: by model turn, the last usage each turn reported."""

    turns: dict[str, tuple[str, dict, bool]] = field(default_factory=dict)  # message id: (model, usage, a subagent's)

    def read(self, event: dict) -> None:
        if event.get("type") != "assistant":
            return
        m = message(event)
        if m.get("id") and isinstance(m.get("usage"), dict):
            self.turns[m["id"]] = (str(m.get("model") or ""), m["usage"], bool(event.get("parent_tool_use_id")))

    def usage(self) -> dict:
        """The runs table's usage fields (Store.finish_run): turns (the run's own), tokens (in counts
        cache reads and writes, as Claude Code's result does), and cost, which is None if any turn's
        model has no price here (a part priced would understate it)."""
        costs = [turn_cost(model, u) for model, u, _ in self.turns.values()]
        tokens = {k: sum(int(u.get(k) or 0) for _, u, _ in self.turns.values())
                  for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}  # fmt: skip
        return {
            "num_turns": sum(1 for *_, sub in self.turns.values() if not sub),
            "input_tokens": tokens["input_tokens"] + tokens["cache_creation_input_tokens"] + tokens["cache_read_input_tokens"],
            "output_tokens": tokens["output_tokens"],
            "cost_usd": round(sum(costs), 6) if costs and None not in costs else None,
        }


def from_log(log_path: str | Path | None) -> dict:
    """The usage a run's log shows ({} with no log, or nothing in it)."""
    if not log_path or not Path(log_path).exists():
        return {}
    e = Estimate()
    for event in Tail(Path(log_path)).events():
        e.read(event)
    return e.usage() if e.turns else {}


def fill(usage: dict, log_path: str | Path | None) -> dict:
    """A run's usage for the runs table: Claude Code's own where it said its cost, else what its log
    shows, the cost marked as estimated. Claude Code's own counts win where it gave them."""
    if usage.get("cost_usd") is not None:
        return usage
    found = from_log(log_path)
    if not found:
        return usage
    filled = {k: v for k, v in found.items() if v is not None} | {k: v for k, v in usage.items() if v is not None}
    if found.get("cost_usd") is not None:
        filled["cost_usd"], filled["cost_estimated"] = found["cost_usd"], 1
    return filled
