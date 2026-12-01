"""How much of a project's runs went on its memory: the files it keeps it in, read, and golem's
lessons, in every prompt. Emet's (memory.py) before and after, read on the box from golem's
database and its run logs, changing nothing: `just memory-baseline <slug> [--before|--after
<UTC time>]`, the time golem was upgraded, to compare the runs before it with those after.

Workers read files with the shell more often than with their Read tool (`cat AGENTS.md`), so a
command naming a file counts too: as a read, with what it printed (shared out among the files it
names), unless it only wrote to the file (`cat >> docs/lessons.md`), searched it (`grep`) or
was git's (`git add`), which are counted apart. `golem memory show` and `for` are reads too.

And what a run does in all, beside it: its turns, tool calls (those about memory among them) and
tokens. Each tool call is another turn, a request that reads the whole conversation again (most of
it from the prompt cache), so reaching memories by calls costs something too: these say whether
runs as a whole got cheaper, not only their reading.
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings
from .memory import reads, shell
from .store import LOOKS, Store
from .watch import Tail

CHARS_PER_TOKEN = 4  # near enough for English and code, to say what a file costs in context


def _at(name: str) -> Callable[[str], bool]:
    return lambda path: path.endswith("/" + name)


# What's read, in the order a path is placed: the first that matches.
PLACES: tuple[tuple[str, Callable[[str], bool]], ...] = (
    ("docs/lessons.md", _at("docs/lessons.md")),
    ("docs/decisions.md", _at("docs/decisions.md")),
    ("docs/memory/", lambda path: "/docs/memory/" in path),
    ("AGENTS.md", _at("AGENTS.md")),
    ("the rest of docs/", lambda path: "/docs/" in path),
)
# A command's words for the files it names, by place (a path in it, or a glob like docs/memory/*.md).
NAMED = {
    "docs/lessons.md": re.compile(r"docs/lessons\.md"),
    "docs/decisions.md": re.compile(r"docs/decisions\.md"),
    "docs/memory/": re.compile(r"docs/memory\b|GOLEM_MEMORY_"),
    "AGENTS.md": re.compile(r"\bAGENTS\.md"),
    "the rest of docs/": re.compile(r"\bdocs/(?!lessons\.md|decisions\.md|memory\b)\S*"),
    "golem memory": re.compile(r"\bgolem\s+memory\b"),  # the command: show, for, search, flag
}
COMMAND = re.compile(r"\bgolem\s+memory\s+(\w+)")
MEMORY = ("docs/lessons.md", "docs/decisions.md", "docs/memory/", "golem memory")  # where a project's memory is, old and new
SEARCHES = re.compile(r"\b(grep|rg|ag|ack)\b")
READS = re.compile(r"\b(cat|sed|head|tail|less|more|nl|bat|awk)\b")


@dataclass
class Place:
    runs: int = 0  # runs that read it at least once
    reads: int = 0
    chars: int = 0  # what reading it put in context (a command naming several shares what it printed)
    by_shell: int = 0  # of `reads`, with a command
    wrote: int = 0  # runs that only wrote to it with a command (cat >>), for writes aren't reads
    searched: int = 0  # runs that searched it (grep), what it printed not counted
    flagged: int = 0  # runs that flagged a memory as wrong (golem memory flag)


@dataclass
class Run:
    """What one run did in all."""

    turns: int
    tools: int  # tool calls, a subagent's too
    memory: int  # of them, about the project's memory (MEMORY): reading, writing, searching or flagging it
    tokens_in: int  # every token it read: fresh, written to the prompt cache and read from it
    tokens_out: int
    cached: int | None  # of tokens_in, read from the prompt cache, where its log says
    cost: float  # at API prices


@dataclass
class Baseline:
    slug: str
    jobs: int = 0
    runs: int = 0
    first: str = ""
    last: str = ""
    places: dict[str, Place] = field(default_factory=lambda: {name: Place() for name in NAMED})
    each: list[Run] = field(default_factory=list)
    prompted: int = 0  # runs whose prompt carried golem's lessons file
    lessons_chars: int = 0  # its size today


def place(path: str) -> str | None:
    path = path if path.startswith("/") else "/" + path
    return next((name for name, matches in PLACES if matches(path)), None)


def kind(command: str, name: str) -> str:
    """What a command did with a file it names (or golem's memory): write, search, git, read or flag."""
    if name == "golem memory":
        said = COMMAND.search(command)
        return {"search": "search", "flag": "flag"}.get(said.group(1) if said else "", "read")
    if re.search(r"(>>?|\btee\b(\s+-a)?)\s*[\"']?\S*(?:" + NAMED[name].pattern + ")", command):
        return "write"
    if command.lstrip().startswith("git ") and not READS.search(command):
        return "git"
    if SEARCHES.search(command) and not READS.search(command):
        return "search"
    return "read"


def measure(store: Store, settings: Settings, slug: str, after: str = "", before: str = "") -> Baseline:
    jobs = store.project_jobs(slug)
    looks = {j.id for j in jobs if j.start in LOOKS}
    found = Baseline(slug)
    project = store.project(slug)
    lessons = settings.lessons(slug if project and project.vacuum else "")
    found.lessons_chars = len(lessons.read_text(errors="replace")) if lessons.is_file() else 0
    counted: set[int] = set()
    for job_id, runs in store.runs_of([j.id for j in jobs]).items():
        for run in runs:
            started = run["started_at"]
            if (after and started < after) or (before and started >= before):
                continue
            path = run.get("log_path")
            events = Tail(Path(path)).events() if path else []
            if not events:
                continue
            found.runs += 1
            counted.add(job_id)
            found.first = min(found.first or started, started)
            found.last = max(found.last, started)
            if job_id not in looks and not str(run.get("phase", "")).endswith("-wrapup"):
                found.prompted += 1
            read, wrote, searched, flagged, about = set(), set(), set(), set(), 0
            for r in reads(events):
                if name := place(r.path):
                    found.places[name].reads += 1
                    found.places[name].chars += r.chars
                    read.add(name)
                    about += name in MEMORY
            for s in shell(events):
                named = [name for name, pattern in NAMED.items() if pattern.search(s.command)]
                kinds = {name: kind(s.command, name) for name in named}
                reading = [name for name in named if kinds[name] == "read"]
                for name in reading:
                    found.places[name].reads += 1
                    found.places[name].by_shell += 1
                    found.places[name].chars += s.chars // len(reading)
                read |= set(reading)
                wrote |= {n for n in named if kinds[n] == "write"}
                searched |= {n for n in named if kinds[n] == "search"}
                flagged |= {n for n in named if kinds[n] == "flag"}
                about += any(n in MEMORY for n in named)
            for name in read:
                found.places[name].runs += 1
            for name in wrote - read:
                found.places[name].wrote += 1
            for name in searched - read:
                found.places[name].searched += 1
            for name in flagged:
                found.places[name].flagged += 1
            found.each.append(_run(run, events, about))
    found.jobs = len(counted)
    return found


def _run(run: dict, events: list[dict], about: int) -> Run:
    """A run in all: its turns and tokens as golem kept them, its tool calls from its log, and what
    of its input came from the prompt cache from its log's result (none for a run stopped first)."""
    tools = sum(
        1
        for e in events
        if e.get("type") == "assistant" and isinstance(e.get("message"), dict)
        for block in (e["message"].get("content") if isinstance(e["message"].get("content"), list) else [])
        if isinstance(block, dict) and block.get("type") == "tool_use"
    )  # fmt: skip
    results = [e.get("usage") or {} for e in events if e.get("type") == "result" and isinstance(e.get("usage"), dict)]
    cached = sum(int(u.get("cache_read_input_tokens") or 0) for u in results) if results else None
    return Run(int(run.get("num_turns") or 0), tools, about, int(run.get("input_tokens") or 0), int(run.get("output_tokens") or 0),
               cached, float(run.get("cost_usd") or 0))  # fmt: skip


def per_run(each: list[Run]) -> list[str]:
    """Typical and average of what a run did in all, a line each."""

    def line(label: str, values: list[float], money: bool = False, note: str = "") -> str:
        if not values:
            return ""
        fmt = (lambda v: f"${v:,.2f}") if money else (lambda v: f"{v:,.0f}" if v >= 100 else f"{v:,.1f}".removesuffix(".0"))
        return f"  {label:24}{fmt(statistics.median(values)):>12}{fmt(statistics.fmean(values)):>12}" + (f"   {note}" if note else "")

    logged = [r for r in each if r.cached is not None]
    share = sum(r.cached for r in logged) / max(1, sum(r.tokens_in for r in logged))
    rows = [
        f"  {'':24}{'typical':>12}{'average':>12}",
        line("turns", [r.turns for r in each]),
        line("tool calls", [r.tools for r in each]),
        line("  about memory", [r.memory for r in each], note="reading, writing, searching or flagging lessons, decisions, docs/memory/ or golem memory"),
        line("tokens in", [r.tokens_in for r in each], note=f"≈ {100 * share:.0f}% read from the prompt cache" if logged else ""),
        line("tokens out", [r.tokens_out for r in each]),
        line("cost at API prices", [r.cost for r in each], money=True),
    ]
    return [x for x in rows if x]


def report(b: Baseline) -> str:
    if not b.runs:
        return f"{b.slug}: no runs with a log to read."
    lines = [
        f"{b.slug}: {b.runs} runs in {b.jobs} jobs, {b.first[:16]} to {b.last[:16]} (UTC).",
        "",
        "Read (with the Read tool or a command like cat; a command naming several files shares what it printed):",
        f"  {'':22}{'runs':>12}{'reads':>8}{'by shell':>10}{'≈ tokens':>12}{'per run that read it':>24}",
    ]
    for name, p in b.places.items():
        share = f"{p.runs} ({100 * p.runs // b.runs}%)"
        per = f"≈ {p.chars // CHARS_PER_TOKEN // p.runs:,}" if p.runs else "-"
        lines.append(f"  {name:22}{share:>12}{p.reads:>8}{p.by_shell:>10}{p.chars // CHARS_PER_TOKEN:>12,}{per:>24}")
    apart = [f"{name}: written to in {p.wrote}, searched in {p.searched}" + (f", flagged a memory in {p.flagged}" if p.flagged else "")
             for name, p in b.places.items() if p.wrote or p.searched or p.flagged]  # fmt: skip
    lines += ["", "Runs that only wrote to or searched a file (or flagged a memory), not counted as reads:", *(f"  {x}" for x in apart or ["none"])]
    tokens = b.lessons_chars // CHARS_PER_TOKEN
    lines += [
        "",
        f"golem's lessons file today: ≈ {tokens:,} tokens, in the prompt of about {b.prompted} of these runs "
        f"(≈ {tokens * b.prompted:,} tokens at today's size; it was smaller before).",
        "",
        "A run in all (typical is the median):",
        *per_run(b.each),
        "Runs differ by step and job: compare windows with a like mix of work.",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m golem.memorybaseline", description=__doc__.split("\n\n")[0])
    parser.add_argument("slug", help="the project's slug")
    parser.add_argument("--after", default="", help="only runs started at or after this UTC time (2026-12-01T15:00)")
    parser.add_argument("--before", default="", help="only runs started before this UTC time")
    args = parser.parse_args(argv)
    settings = settings or Settings.from_env()
    db = settings.state_dir / "golem.db"
    if not db.is_file():
        print(f"No golem database at {db}.", file=sys.stderr)
        return 2
    store = Store.read_only(db)  # golem may be running, on another version: its schema stays as it is
    if store.project(args.slug) is None:
        print(f"No project at {args.slug}.", file=sys.stderr)
        return 2
    sys.stdout.write(report(measure(store, settings, args.slug, args.after, args.before)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
