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


# --- its hidden job, end to end -------------------------------------------------------------


def memories(golem: Golem) -> list[str]:
    return sorted(p.name for p in (golem.workspace.path("trees") / memory.FOLDER).glob("*.md"))


def project(golem: Golem) -> Path:
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    root = golem.workspace.path("trees")
    tree(root, {
        "docs/memory/quiz-order.md": note("quiz-order"), "docs/memory/old-port.md": note("old-port"),
        "docs/memory/moved.md": note("moved", paths="[src/old.py]"),
        "src/app.py": "# memory: quiz-order\n# memory: old-port\n# memory: moved\n",
    })  # fmt: skip
    return root


def test_a_night_of_upkeep_weighs_what_the_code_found_and_lands_memories_alone_on_main(golem: Golem):
    from test_flow import by_label, run, verdict

    async def go():
        root = project(golem)
        store = golem.store
        store.flag_memory("trees", "project", "old-port", "the app listens on GOLEM_PORT now")
        main = await golem.workspace.main_sha("trees")

        def judge(call):
            found = call.prompt.split("# Your step")[0]
            assert "### moved (rule, local), docs/memory/moved.md\n\n- gone: names what isn't in the repo: src/old.py" in found
            assert "- flagged: “the app listens on GOLEM_PORT now”" in found and "quiz-order" not in found
            assert call.cwd == golem.workspace.tree_path(int(call.env["GOLEM_JOB"]))  # a tree of the project at main
            (call.cwd / "docs/memory/old-port.md").unlink()
            (call.cwd / "docs/memory/moved.md").write_text(note("moved", paths="[src/app.py]"))
            (call.cwd / "src/app.py").write_text("an agent's stray edit\n")  # never lands: not a memory
            return {**verdict("done", "Retired one, fixed one."), "actions": [
                {"name": "old-port", "action": "retire", "why": "The app reads GOLEM_PORT."},
                {"name": "moved", "action": "rewrite", "why": "Its code moved to src/app.py."}, {"name": "x", "action": "dance", "why": "?"},
            ]}  # fmt: skip

        golem.harness.script = by_label({"upkeep": [judge]})
        job = golem.scheduler.keep_memories()
        assert job and golem.scheduler.keep_memories() is None  # one at a time
        await golem.finish()
        assert golem.store.job(job.id).state == "done" and golem.labels(job.id) == ["upkeep-check", "upkeep", "upkeep-apply"]
        [night] = store.upkeeps("trees")
        assert (night["why"], night["state"]) == ("nightly", "done") and night["sha"] == golem.workspace.main["trees"] != main
        assert [(f["name"], f["kind"]) for f in night["findings"]] == [("moved", "gone"), ("old-port", "flagged")]
        assert [(a["name"], a["action"]) for a in night["actions"]] == [("old-port", "retire"), ("moved", "rewrite")]  # not the dance
        assert memories(golem) == ["moved.md", "quiz-order.md"] and "src/app.py" in (root / "docs/memory/moved.md").read_text()
        assert (root / "src/app.py").read_text().startswith("# memory: quiz-order")  # the stray edit stayed out
        assert night["notes"] == "Left out, as not memories: src/app.py"  # and its comment naming old-port stays: show says why it went
        tomb = store.memory_tombstones("trees", "project")["old-port"]
        assert (tomb["summary"], tomb["why"], tomb["job_id"]) == ("The gist of old-port.", "The app reads GOLEM_PORT.", job.id)
        assert not store.memory_flags("trees")  # weighed
        assert "push memory to main: Memory upkeep: 1 retired, 1 rewritten" in golem.workspace.actions and golem.deployer.deploys == []
        assert not store.project_jobs("trees")  # never one of the project's jobs
        assert any("Kept the memories of Trees true: 1 retired, 1 rewritten" in t for t in golem.chat.texts("status"))
        assert golem.scheduler.keep_memories() is None  # once a night

        store.ask_restore("trees", "project", "old-port")  # Put back, and Run now
        store.ask_upkeep("trees")
        job = golem.scheduler.keep_memories()
        await golem.finish()
        assert golem.labels(job.id) == ["upkeep-check", "upkeep-apply"]  # nothing to judge: no agent
        assert memories(golem) == ["moved.md", "old-port.md", "quiz-order.md"] and not store.memory_tombstones("trees", "project")
        assert store.upkeeps("trees")[0]["actions"] == [{"name": "old-port", "action": "put back", "why": "You asked for it back.", "into": "", "test": ""}]
        assert [c.label for c in golem.harness.calls].count("upkeep") == 1

    run(go())


def test_a_quiet_night_lands_nothing_and_a_busy_project_waits(golem: Golem):
    from test_flow import run

    async def go():
        project(golem)
        (golem.workspace.path("trees") / "docs/memory/moved.md").unlink()
        busy = golem.store.add_job("trees", "change", "add a quiz", "feature")
        golem.store.update_job(busy.id, state="running")
        assert golem.scheduler.keep_memories() is None  # work under way on it
        golem.store.update_job(busy.id, state="done")
        job = golem.scheduler.keep_memories()
        await golem.finish()
        assert golem.labels(job.id) == ["upkeep-check"] and not golem.harness.calls
        [night] = golem.store.upkeeps("trees")
        assert night["state"] == "quiet" and night["sha"] == "" and not any(a.startswith("push memory") for a in golem.workspace.actions)
        step = next(s for s in golem.store.steps(job.id) if s.kind == "upkeep-check")
        assert step.summary == "Nothing to weigh: all 2 memories check out."

    run(go())


# --- the Memory tab -------------------------------------------------------------------------


def test_the_memory_tab_shows_memories_flags_what_upkeep_did_and_its_settings(golem: Golem):
    from urllib.parse import unquote

    from starlette.testclient import TestClient
    from test_flow import by_label, run, verdict
    from test_web import act

    from golem.web import create_app

    async def night():
        project(golem)
        golem.store.flag_memory("trees", "project", "old-port", "the app listens on GOLEM_PORT now")

        def judge(call):
            (call.cwd / "docs/memory/old-port.md").unlink()
            (call.cwd / "docs/memory/moved.md").write_text(note("moved", paths="[src/app.py]"))
            return {**verdict("done"), "actions": [{"name": "old-port", "action": "retire", "why": "The app reads GOLEM_PORT."},
                                                  {"name": "moved", "action": "rewrite", "why": "Its code moved."}]}  # fmt: skip

        golem.harness.script = by_label({"upkeep": [judge]})
        golem.scheduler.keep_memories()
        await golem.finish()

    run(night())
    golem.store.flag_memory("trees", "project", "quiz-order", "a later flag, not weighed yet")
    app = TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")
    assert "Sign in" in app.get("/p/trees/memory").text and "quiz-order" not in app.get("/p/trees/memory").text
    app.post("/login", data={"password": "pw", "back": "/"})
    html = app.get("/p/trees/memory").text
    assert "<a href='/p/trees/memory' class=on aria-current=page>Memory <b class=tab-count aria-label='1 waiting'>1</b>" in html  # one flag waits
    assert "<h2>Memories <span class=muted>2 · 0 in every prompt, 2 reached at the code they&#x27;re about</span></h2>" in html
    assert "<b>quiz-order</b>" in html and "<dt>About</dt><dd>src/app.py</dd>" in html and "blob/main/docs/memory/moved.md" in html
    assert "<h2>Flagged as wrong <span class=muted>1</span></h2>" in html and "“a later flag, not weighed yet”" in html
    assert "<b>1 retired, 1 rewritten</b>" in html and "<b>old-port</b>: retired. The app reads GOLEM_PORT." in html
    assert "Its check found: moved (gone), old-port (flagged)" in html
    assert "<h2>Retired <span class=muted>1</span></h2>" in html and "Retired: The app reads GOLEM_PORT." in html
    assert "<option value='nightly' selected>Nightly at 08:00 UTC</option>" in html and "<option selected>08:00</option>" in html

    page = "/p/trees/memory"
    assert "upkeep runs as soon as nothing" in unquote(act(app, action="upkeep-now", slug="trees", back=page))
    assert "asked for already" in unquote(act(app, action="upkeep-now", slug="trees", back=page))
    assert "As soon as nothing is under way on it" in app.get(page).text
    assert "goes back at upkeep" in unquote(act(app, action="memory-restore", slug="trees", value="old-port", back=page))
    assert "Goes back at upkeep's next run." in app.get(page).text
    assert "isn't one of Trees" in unquote(act(app, action="memory-restore", slug="trees", value="never", back=page))
    assert "nightly at 03:00 UTC" in unquote(act(app, action="upkeep-at", value="03:00", back=page)) and golem.store.get("upkeep_at") == "03:00"
    assert "Pick an hour" in unquote(act(app, action="upkeep-at", value="3pm", back=page))
    assert "when you press Run now" in unquote(act(app, action="setting", slug="trees", name="upkeep", value="manual", back=page))
    assert golem.store.project("trees").upkeep == "manual"
    assert "no upkeep" in unquote(act(app, action="setting", slug="trees", name="upkeep", value="", back=page))
    assert golem.store.project("trees").upkeep == "off" and "upkeep is off" in unquote(act(app, action="upkeep-now", slug="trees", back=page))
    assert "can't be weekly" in unquote(act(app, action="setting", slug="trees", name="upkeep", value="weekly", back=page))


def test_a_project_without_memories_has_a_quiet_night_without_a_job(golem: Golem):
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    assert golem.scheduler.keep_memories() is None and not golem.store.jobs_from("upkeep")
    [night] = golem.store.upkeeps("trees")
    assert (night["state"], night["notes"]) == ("quiet", "No memories yet.") and upkeep.due(golem.store, datetime.now(UTC), spare=True) is None


def test_a_run_left_under_way_by_a_job_that_ended_doesnt_block_run_now(golem: Golem):
    store = golem.store
    store.add_project("trees", "Trees", "Tree flashcards.")
    stuck = store.add_upkeep("trees", "nightly")
    store.internal_project()
    job = store.add_job("golem", "change", "x", "upkeep", start="upkeep")
    store.update_upkeep(stuck, job_id=job.id)
    assert store.pending_upkeep("trees")["id"] == stuck and store.ask_upkeep("trees") is None  # its job's still queued
    store.update_job(job.id, state="failed")
    assert store.pending_upkeep("trees") is None and store.ask_upkeep("trees")
