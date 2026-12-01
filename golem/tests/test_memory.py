"""Emet, golem's memory (memory.py): what runs read, the entries, the index, the signals."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from conftest import Golem

from golem import memory, memorybaseline

TREE = "/workspace/.jobs/7"


def read_call(n: int, path: str, text: str, nested: bool = False) -> list[dict]:
    """A Read tool call and what came back, as Claude Code's stream-json has them."""
    parent = {"parent_tool_use_id": "agent-1"} if nested else {}
    return [
        {"type": "assistant", **parent, "message": {"content": [{"type": "tool_use", "id": f"r{n}", "name": "Read", "input": {"file_path": path}}]}},
        {"type": "user", **parent, "message": {"content": [{"type": "tool_result", "tool_use_id": f"r{n}", "content": text}]}},
    ]


def bash_call(n: int, command: str) -> list[dict]:
    return [
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"b{n}", "name": "Bash", "input": {"command": command}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"b{n}", "content": "ok"}]}},
    ]


def test_a_runs_reads_and_commands_come_from_its_log():
    events = [
        *read_call(1, f"{TREE}/docs/lessons.md", "x" * 40),
        *read_call(2, f"{TREE}/src/app.py", [{"type": "text", "text": "y" * 10}]),  # a list of blocks, as some results are
        *read_call(3, f"{TREE}/docs/memory/drafts.md", "z" * 8, nested=True),  # a subagent's read is in context too
        *bash_call(4, "sed -n 1,40p docs/decisions.md"),
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "r5", "name": "Read", "input": {"file_path": f"{TREE}/gone.md"}}]}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "r5", "content": "no such file", "is_error": True}]}},
    ]
    assert memory.reads(events) == [
        memory.Read(f"{TREE}/docs/lessons.md", 40), memory.Read(f"{TREE}/src/app.py", 10), memory.Read(f"{TREE}/docs/memory/drafts.md", 8),
    ]  # fmt: skip
    assert memory.commands(events) == ["sed -n 1,40p docs/decisions.md"]


def write_log(path: Path, events: list[dict]) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt") as out:
        for e in events:
            out.write(json.dumps(e) + "\n")
    return str(path)


def test_the_baseline_says_what_a_projects_runs_spent_reading_its_memory(golem: Golem):
    store, settings = golem.store, golem.settings
    store.add_project("trees", "Trees", "Tree flashcards.")
    settings.lessons().write_text("L" * 400)  # golem's lessons file: 100 tokens, in each step's prompt
    change = store.add_job("trees", "change", "add a quiz", "feature")
    look = store.add_job("trees", "look", "how does scoring work?", "question")
    logs = settings.job_logs(change.id)
    runs = [
        (change, "build", [*read_call(1, f"{TREE}/docs/lessons.md", "a" * 4000), *read_call(2, f"{TREE}/docs/decisions.md", "b" * 8000),
                           *read_call(3, f"{TREE}/AGENTS.md", "c" * 400), *read_call(4, f"{TREE}/docs/specs/quiz.md", "d" * 200)]),
        (change, "review", [*read_call(5, f"{TREE}/AGENTS.md", "c" * 400), *bash_call(6, "cat docs/lessons.md")]),
        (change, "docs-wrapup", [*read_call(7, f"{TREE}/docs/lessons.md", "a" * 4000)]),  # a wrapup's prompt has no lessons
        (look, "answer", [*read_call(8, f"{TREE}/docs/decisions.md", "b" * 8000)]),  # nor a question's
    ]  # fmt: skip
    for n, (job, phase, events) in enumerate(runs):
        run = store.start_run(job.id, phase, "opus", write_log(logs / f"{n:03d}-{phase}.jsonl.gz", events))
        store.finish_run(run, "verdict")
    b = memorybaseline.measure(store, settings, "trees")
    assert (b.jobs, b.runs, b.prompted, b.lessons_chars) == (2, 4, 2, 400)
    p = b.places
    assert (p["docs/lessons.md"].runs, p["docs/lessons.md"].reads, p["docs/lessons.md"].chars, p["docs/lessons.md"].by_shell) == (2, 2, 8000, 1)
    assert (p["docs/decisions.md"].runs, p["docs/decisions.md"].chars) == (2, 16000)
    assert (p["AGENTS.md"].runs, p["the rest of docs/"].runs, p["docs/memory/"].runs) == (2, 1, 0)
    text = memorybaseline.report(b)
    assert text.startswith("trees: 4 runs in 2 jobs")
    decisions = next(line for line in text.splitlines() if line.strip().startswith("docs/decisions.md"))
    assert decisions.split()[1:] == ["2", "(50%)", "2", "4,000", "≈", "2,000"]  # 16,000 characters, over the 2 runs that read it
    assert "golem's lessons file today: ≈ 100 tokens, in the prompt of about 2 of these runs (≈ 200 tokens" in text
    assert "docs/lessons.md in 1" in text  # read with a shell command only, once
