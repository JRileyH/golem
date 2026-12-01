"""How much of a project's past runs went on its memory: the files it keeps it in, read, and
golem's lessons, in every prompt. The before number for Emet (memory.py), read on the box from
golem's database and its run logs, changing nothing: `just memory-baseline <slug>`.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings
from .memory import commands, reads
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


@dataclass
class Place:
    runs: int = 0  # runs that read it at least once
    reads: int = 0
    chars: int = 0
    by_shell: int = 0  # runs that read it with a command (cat, sed…): no size known


@dataclass
class Baseline:
    slug: str
    jobs: int = 0
    runs: int = 0
    first: str = ""
    last: str = ""
    places: dict[str, Place] = field(default_factory=lambda: {name: Place() for name, _ in PLACES})
    prompted: int = 0  # runs whose prompt carried golem's lessons file
    lessons_chars: int = 0  # its size today


def place(path: str) -> str | None:
    path = path if path.startswith("/") else "/" + path
    return next((name for name, matches in PLACES if matches(path)), None)


def measure(store: Store, settings: Settings, slug: str) -> Baseline:
    jobs = store.project_jobs(slug)
    looks = {j.id for j in jobs if j.start in LOOKS}
    found = Baseline(slug, jobs=len(jobs))
    project = store.project(slug)
    lessons = settings.lessons(slug if project and project.vacuum else "")
    found.lessons_chars = len(lessons.read_text(errors="replace")) if lessons.is_file() else 0
    for job_id, runs in store.runs_of([j.id for j in jobs]).items():
        for run in runs:
            path = run.get("log_path")
            events = Tail(Path(path)).events() if path else []
            if not events:
                continue
            found.runs += 1
            found.first = min(found.first or run["started_at"], run["started_at"])
            found.last = max(found.last, run["started_at"])
            if job_id not in looks and not str(run.get("phase", "")).endswith("-wrapup"):
                found.prompted += 1
            seen: set[str] = set()
            for r in reads(events):
                name = place(r.path)
                if name:
                    found.places[name].reads += 1
                    found.places[name].chars += r.chars
                    seen.add(name)
            for name in seen:
                found.places[name].runs += 1
            shelled = {name for command in commands(events) for name, _ in PLACES if name.rstrip("/") in command}
            for name in shelled - seen:
                found.places[name].by_shell += 1
    return found


def report(b: Baseline) -> str:
    if not b.runs:
        return f"{b.slug}: no runs with a log to read."
    lines = [
        f"{b.slug}: {b.runs} runs in {b.jobs} jobs, {b.first[:10]} to {b.last[:10]}.",
        "",
        "Read with the Read tool:",
        f"  {'':22}{'runs':>12}{'reads':>8}{'≈ tokens':>12}{'per run that read it':>24}",
    ]
    for name, p in b.places.items():
        share = f"{p.runs} ({100 * p.runs // b.runs}%)"
        per = f"≈ {p.chars // CHARS_PER_TOKEN // p.runs:,}" if p.runs else "-"
        lines.append(f"  {name:22}{share:>12}{p.reads:>8}{p.chars // CHARS_PER_TOKEN:>12,}{per:>24}")
    shell = [f"{name} in {p.by_shell}" for name, p in b.places.items() if p.by_shell]
    lines += ["", f"Read with a shell command only (no size known): {', '.join(shell) if shell else 'none'} runs."]
    tokens = b.lessons_chars // CHARS_PER_TOKEN
    lines += [
        "",
        f"golem's lessons file today: ≈ {tokens:,} tokens, in the prompt of about {b.prompted} of these runs "
        f"(≈ {tokens * b.prompted:,} tokens at today's size; it was smaller before).",
    ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m golem.memorybaseline", description=__doc__.split("\n\n")[0])
    parser.add_argument("slug", help="the project's slug")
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
    sys.stdout.write(report(measure(store, settings, args.slug)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
