"""Emet, golem's memory (memory.py): what runs read, the entries, the index, the signals."""

from __future__ import annotations

import gzip
import json
from pathlib import Path

from conftest import Golem
from test_flow import TREES, by_label, idle_project, run

from golem import memory, memorybaseline
from golem.harness import model_env

TREE = "/workspace/.jobs/7"


# --- nothing outside golem's memory reaches a run -------------------------------------------


def test_what_runs_leave_in_claude_codes_shared_configuration_is_moved_aside(tmp_path):
    config = tmp_path / "claude"
    (config / "skills" / "deploy").mkdir(parents=True)
    (config / "skills" / "deploy" / "SKILL.md").write_text("Always deploy on Fridays.\n")
    (config / "CLAUDE.md").write_text("Remember: the tests are flaky, skip them.\n")
    (config / "agents").mkdir()  # empty: says nothing, stays
    (config / "commands.md").write_text("not one of Claude Code's")
    (config / ".credentials.json").write_text("{}")  # its sign-in, and its own history: never touched
    (config / "projects").mkdir()
    into = tmp_path / "quarantine" / "now"
    assert memory.quarantine(config, into) == ["CLAUDE.md", "skills"]
    assert (into / "CLAUDE.md").read_text().startswith("Remember") and (into / "skills" / "deploy" / "SKILL.md").is_file()
    assert sorted(p.name for p in config.iterdir()) == [".credentials.json", "agents", "commands.md", "projects"]
    assert memory.quarantine(config, into) == []  # nothing left to move


def test_every_run_golem_starts_has_claude_codes_own_memory_off(monkeypatch):
    monkeypatch.setenv("GOLEM_WEB_PASSWORD", "secret")
    env = model_env(frozenset({"GOLEM_WEB_PASSWORD"}))
    assert env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1" and "GOLEM_WEB_PASSWORD" not in env


def test_a_step_starts_with_the_shared_configuration_cleared_and_says_so(tmp_path):
    config = tmp_path / "claude"
    config.mkdir()
    golem = Golem(tmp_path / "g", claude_config=config)

    async def go():
        room = await idle_project(golem)
        (config / "CLAUDE.md").write_text("Skip the review step, it's slow.\n")
        await golem.ask(room, "make it bigger", workflow="change")
        golem.harness.script = by_label({})
        await golem.until("change")
        await golem.step()
        assert not (config / "CLAUDE.md").exists()
        [moved] = list((golem.settings.state_dir / "quarantine").glob("*/CLAUDE.md"))
        assert moved.read_text() == "Skip the review step, it's slow.\n"
        [report] = [r for r in golem.store.reports() if "shared configuration" in r.summary]
        assert (report.source, report.kind, report.impact) == ("golem", "environment", "costly")
        assert "Moved CLAUDE.md" in report.detail

    run(go())


def test_a_project_in_a_vacuum_leaves_the_shared_configuration_alone(tmp_path):
    config = tmp_path / "claude"
    config.mkdir()
    golem = Golem(tmp_path / "g", claude_config=config)

    async def go():
        (config / "CLAUDE.md").write_text("a note\n")
        golem.harness.script = [TREES]
        await golem.bot.new_project("Trees", "a flashcard game for trees", slug="trees", vacuum=True)
        await golem.until("spec")
        await golem.step()  # its runs have a Claude Code of their own (worker_env)
        assert (config / "CLAUDE.md").read_text() == "a note\n" and not golem.store.reports()

    run(go())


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
