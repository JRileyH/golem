"""golem's upkeep of a project's memories (upkeep.py): its code's check, when it runs, its hidden
job, and what it lands on main."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from conftest import Golem

from golem import lint, memory, upkeep

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


def note(name: str, scope: str = "local", paths: str = "[src/app.py]", since: str = "2026-12-01 job 3", body: str = "Why it is so.",
         extra: str = "") -> str:  # fmt: skip
    return f"---\nname: {name}\nkind: rule\nscope: {scope}\npaths: {paths}\n{extra}summary: The gist of {name}.\nsince: {since}\n---\n{body}\n"


def tree(root: Path, files: dict[str, str]) -> tuple[list[memory.Entry], lint.Checkout]:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return memory.load(root / memory.FOLDER, "project"), lint.Checkout(root, lint.files(root), "", frozenset({"theme-before-paint"}))


def test_a_quiet_night_finds_nothing_to_judge(tmp_path):
    entries, c = tree(tmp_path, {"docs/memory/drafts.md": note("drafts"), "src/app.py": "# memory: drafts (before x)\n"})
    found = upkeep.checkup(entries, c, {}, [], {}, NOW)
    assert (found.findings, found.notes, found.restores) == ([], [], [])


def test_the_code_finds_what_to_weigh_in_a_projects_memories(tmp_path):
    old = "2026-10-01 job 1"
    entries, c = tree(tmp_path, {
        "docs/memory/flagged.md": note("flagged"),
        "docs/memory/misread.md": "---\nname: misread\nkind: whim\nscope: local\npaths: [src/app.py]\nsummary: x\n---\nBody.\n",
        "docs/memory/gone.md": note("gone", paths="[src/app.py, src/old.py]", extra="enforced_by: [tests/test_old.py::test_x]\n"),
        "docs/memory/cold.md": note("cold", since=old),
        "docs/memory/warm.md": note("warm", since=old),  # opened lately: not cold
        "docs/memory/shot.md": note("shot", body="Run `golem-screenshot --dark` to see it dark."),
        "docs/memory/a-always.md": note("a-always", scope="always"), "docs/memory/b-always.md": note("b-always", scope="always"),
        "src/app.py": "# memory: flagged\n# memory: misread\n# memory: gone\n# memory: cold\n# memory: warm\n# memory: shot\n"
                      "# memory: theme-before-paint\n# memory: no-such-thing\n",
        "src/other.py": "x = 1\n",
    })  # fmt: skip
    entries += [memory.parse(note("unpointed"), "unpointed", "project")]  # and nothing points at this one
    signals = {"warm": {"last_opened": "2026-11-30T10:00:00+00:00"}, "b-always": {"opened": 3}}
    flags = [{"id": 7, "name": "flagged", "why": "it says the opposite of the code", "job_id": 12}, {"id": 8, "name": "nobody", "why": "x"}]
    tombstones = {"old-port": {"summary": "8080", "why": "GOLEM_PORT now", "restore": 1}, "other": {"summary": "y", "why": "z", "restore": 0}}
    found = upkeep.checkup(entries, c, signals, flags, tombstones, NOW, golem_changed=True, budget=1)
    assert [(f.name, f.kind) for f in found.findings] == [
        ("cold", "cold"), ("flagged", "flagged"), ("gone", "gone"), ("misread", "misread"), ("shot", "golem"), ("a-always", "over"),
    ]  # fmt: skip
    by = {f.kind: f for f in found.findings}
    assert by["flagged"].detail == "“it says the opposite of the code” (job 12)" and found.flags() == [7]
    assert by["gone"].detail == "names what isn't in the repo: src/old.py, tests/test_old.py::test_x"
    assert by["misread"].detail == "kind 'whim' isn't one of rule, gotcha, decision, preference, fact"
    assert by["over"].detail == "one of 2 always memories, past the 1 every prompt lists: the weakest"  # b-always was opened
    assert found.notes == [
        "src/app.py points at `no-such-thing`, which isn't a memory (golem's lint asks the next change to fix it)",
        "unpointed is local, but no `memory:` comment in the code points at it",
    ]
    assert found.restores == ["old-port"]
    assert [f.kind for f in upkeep.checkup(entries, c, signals, [], {}, NOW).findings] == ["cold", "gone", "misread"]  # golem unchanged
    text = upkeep.dossier(found, entries, signals, tombstones)
    assert text.startswith("### cold (rule, local), docs/memory/cold.md\n\n- cold: not opened in 30 days")
    assert "### Retired before\n\n- other: y (retired: z)" in text and "old-port" not in text


def test_nightly_comes_after_the_hour_once_a_day(golem: Golem):
    store = golem.store
    assert upkeep.threshold(NOW) == datetime(2026, 12, 2, 8, 0, tzinfo=UTC)
    assert upkeep.threshold(NOW.replace(hour=7)) == datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
    assert upkeep.threshold(NOW, "23:30") == datetime(2026, 12, 1, 23, 30, tzinfo=UTC)
    store.add_project("trees", "Trees", "Tree flashcards.")
    store.add_project("quiz", "Quiz", "A quiz.")
    store.update_project("quiz", upkeep="manual")
    assert upkeep.due(store, NOW, spare=True) == ("trees", None)
    store.db.execute("INSERT INTO memory_upkeeps (slug, why, state, created_at) VALUES ('trees', 'nightly', 'quiet', ?)", ("2026-12-02T08:01:00+00:00",))
    assert upkeep.due(store, NOW, spare=True) is None  # ran since 08:00; quiz only when asked
    asked = store.ask_upkeep("quiz")
    assert upkeep.due(store, NOW, spare=True) == ("quiz", asked)
    store.update_project("quiz", upkeep="off")
    assert upkeep.due(store, NOW, spare=True) is None  # off is off, Run now or not


def test_upkeep_waits_for_a_project_with_work_under_way(golem: Golem):
    store = golem.store
    store.add_project("trees", "Trees", "Tree flashcards.")
    job = store.add_job("trees", "change", "add a quiz", "feature")
    store.update_job(job.id, state="running")
    assert not upkeep.idle(store, "trees") and upkeep.due(store, NOW, spare=True) is None
    store.update_job(job.id, state="waiting", staged="staged")  # a staged change waiting on the Architect doesn't move
    assert upkeep.idle(store, "trees") and upkeep.due(store, NOW, spare=True) == ("trees", None)
    store.update_job(job.id, staged="promote", state="queued")  # promoted: it's shipping
    assert not upkeep.idle(store, "trees")
    store.update_job(job.id, state="done")
    question = store.add_job("trees", "look", "how does scoring work?", "question", start="look")
    store.update_job(question.id, state="running")
    assert upkeep.idle(store, "trees")  # a question never pushes
    assert upkeep.due(store, NOW, spare=False) is None  # but golem isn't idle: it waits for a spare worker
