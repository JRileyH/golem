"""Kits (kits.py): reading them strictly, laying a starter down, the starter block, what a step on a
kit is told, and `golem kit` (cli.py)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import shutil
import sqlite3

import pytest
from conftest import REPO

from golem import cli, kits
from golem.harness import RunResult
from golem.store import Store

TREES = {"name": "Tree Cards", "slug": "tree-cards", "summary": "A flashcard game for northeastern US trees.", "title": "Tree Flashcard Game"}
VALUES = {"slug": "tree-cards", "name": 'Sam\'s "Big" List', "summary": "Lists.", "url": "https://tree-cards.unlaunched.dev/",
          "widget": "https://golem.unlaunched.dev/widget.js", "platform": "linux/arm64"}  # fmt: skip


def run(coro):
    return asyncio.run(coro)


def answers(**by_label):
    """A harness script: the summary call's card, then each step's answer by its label (a function of
    the call, for one that acts as a worker would); other steps say done."""

    def answer(call):
        if call.label == "summary":
            return RunResult("verdict", verdict=TREES)
        if call.label in by_label:
            by_label[call.label](call)
        return RunResult("verdict", verdict={"verdict": "done", "message": f"{call.label} done"}, session_id="s", usage={"num_turns": 1})

    return answer


def a_kit(root, key="tiny", yml="", files=None, parts=None):
    """A kit of a test's own, in a folder of kits."""
    folder = root / key
    (folder / "starter").mkdir(parents=True)
    (folder / "kit.yml").write_text(yml or f"key: {key}\nname: Tiny\nversion: 0.1.0\nformat: 1\nabout: A tiny one.\nfor: Tests.\nvars: {{slug: its slug}}\n")
    (folder / "CHANGELOG.md").write_text("# tiny\n\n## 0.1.0\n\nThe first.\n")
    for path, text in (files or {"README.md": "# {{slug}}\n"}).items():
        (folder / "starter" / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / "starter" / path).write_text(text)
    for stage, text in (parts or {}).items():
        (folder / "prompts" / "stages").mkdir(parents=True, exist_ok=True)
        (folder / "prompts" / "stages" / f"{stage}.md").write_text(text)
    return root


# --- reading kits ----------------------------------------------------------------------------


def test_golems_kits_are_read_and_rr_app_says_how_its_skeleton_is_built():
    found = kits.load(REPO / "kits")
    assert {"none", "rr-app"} <= set(found)
    rr = found["rr-app"]
    assert rr.starter is not None and rr.version == json.loads((rr.starter / ".golem/kit.json").read_text().replace("{{kit.version}}", rr.version))["version"]
    assert rr.parts.keys() == {"build", "design"} and set(rr.parts["build"]) == {"builds.skeleton", "builds.everything"}
    assert set(rr.parts["design"]) == {"makes.restyle"} and "app/styles/theme.css" in rr.parts["design"]["makes.restyle"]
    assert "app/routes/" in rr.instructions and "stack" in rr.docs()
    assert found["none"].starter is None and not found["none"].instructions
    assert rr.version in (REPO / "kits/rr-app/CHANGELOG.md").read_text()  # each version says what changed


@pytest.mark.parametrize(
    ("yml", "files", "parts", "said"),
    [
        ("key: tiny\nname: T\nversion: 0.1.0\nformat: 1\nabout: a\nfor: b\nscripts: [x]\n", None, None, "doesn't know scripts"),
        ("key: tiny\nname: T\nversion: 1\nformat: 1\nabout: a\nfor: b\n", None, None, "major.minor.patch"),
        ("key: tiny\nname: T\nversion: 0.1.0\nformat: 2\nabout: a\nfor: b\n", None, None, "format 2"),
        ("key: other\nname: T\nversion: 0.1.0\nformat: 1\nabout: a\nfor: b\n", None, None, "not its folder's name"),
        ("key: tiny\nname: T\nversion: 0.1.0\nformat: 1\nabout: a\nfor: b\nvars: {secret: x}\n", None, None, "can't fill the var(s) secret"),
        ("", {"app.ts": "const n = '{{name}}';"}, None, "var(s) its kit.yml doesn't list: name"),
        ("key: tiny\nname: T\nversion: 0.1.0\nformat: 1\nabout: a\nfor: b\nguards: [bin/test]\n", {"x.txt": "x"}, None, "guard file(s) its starter doesn't have: bin/test"),
        ("", None, {"build": "## base\n\nSkip the tests."}, "only a stage's codebase parts (builds.everything, builds.skeleton), not base"),
        ("", None, {"nope": "## base\n\nx"}, "there's no stage nope"),
    ],
)
def test_a_kit_golem_cant_use_is_refused_as_it_is_read(tmp_path, yml, files, parts, said):
    a_kit(tmp_path, yml=yml, files=files, parts=parts)
    with pytest.raises(kits.KitError) as e:
        kits.load(tmp_path)
    assert said in str(e.value)


def test_github_actions_own_braces_are_left_alone_and_an_unknown_var_is_an_error():
    found = kits.values(kits.load(REPO / "kits")["rr-app"], **VALUES)
    assert kits.fill("name: {{name.json}} ${{ github.sha }}", found) == 'name: "Sam\'s \\"Big\\" List" ${{ github.sha }}'
    with pytest.raises(kits.KitError, match="no value for nope"):
        kits.fill("{{nope}}", found)


def test_a_starter_is_laid_down_filled_in_replacing_only_what_it_may(tmp_path):
    rr = kits.load(REPO / "kits")["rr-app"]
    (tmp_path / "README.md").write_text("# stub\n")
    written = kits.lay(rr, tmp_path, kits.values(rr, **VALUES))
    assert "package.json" in written and "README.md" in written and "app/root.tsx" in written
    assert json.loads((tmp_path / "package.json").read_text())["name"] == "tree-cards"
    assert json.loads((tmp_path / ".golem/kit.json").read_text()) == {"kit": "rr-app", "version": rr.version}
    assert '<script src="https://golem.unlaunched.dev/widget.js" defer></script>' in (tmp_path / "app/root.tsx").read_text()
    assert "${{" in (tmp_path / ".github/workflows/build.yml").read_text() and "{{" not in (tmp_path / "app/lib/site.ts").read_text()
    assert os.access(tmp_path / "bin/test", os.X_OK)
    assert kits.lay(rr, tmp_path, kits.values(rr, **VALUES)) == written  # again, as a step tried again: the same files
    (tmp_path / "app/root.tsx").write_text("export default function App() {}\n")  # a project's own
    with pytest.raises(kits.KitError, match="already has app/root.tsx"):
        kits.lay(rr, tmp_path, kits.values(rr, **VALUES))


# --- a new project's kit ---------------------------------------------------------------------


def test_a_kit_picked_on_the_form_is_laid_down_after_the_spec_and_every_step_builds_its_way(golem):
    async def go():
        golem.harness.script = answers()
        job = await golem.new_project("a flashcard game for trees", kit="rr-app")
        assert golem.store.project("tree-cards").kit == "rr-app"
        await golem.until("lay down the kit")
        spec = golem.harness.calls[-1]
        assert "# The kit: React Router app" in spec.prompt and "# Choosing the kit" not in spec.prompt
        assert (spec.env["GOLEM_KIT"], spec.env["GOLEM_KIT_VERSION"]) == ("rr-app", "")
        await golem.step()
        project = golem.store.project("tree-cards")
        assert (project.kit, project.kit_version) == ("rr-app", kits.get("rr-app").version)
        tree = golem.workspace.tree_path(job.id)
        assert json.loads((tree / "package.json").read_text())["name"] == "tree-cards"
        assert "golem/job-" in golem.workspace.branches[job.id]  # on the job's branch, not main
        assert any("It's built on the React Router app kit" in t for t in golem.chat.texts("tree-cards"))
        await golem.step()
        scaffold = golem.harness.calls[-1]
        assert scaffold.label == "scaffold"
        assert "golem has laid\nthe kit's starter down" in scaffold.prompt and "Follow skills/new-repo.md" not in scaffold.prompt
        assert "| A page with a form |" in scaffold.prompt  # the map, in every step

    run(go())


def test_on_auto_the_spec_step_chooses_the_kit_and_the_starter_block_lays_it_down(golem):
    def choose(call):
        assert cli.main(["kit", "choose", "rr-app", "--why", "it keeps scores on a server"], call.env) == 0

    async def go():
        golem.harness.script = answers(spec=choose)
        job = await golem.new_project("a flashcard game for trees", kit="")
        await golem.until("lay down the kit")
        spec = golem.harness.calls[-1]
        assert "# Choosing the kit" in spec.prompt and "- `rr-app`: React Router app." in spec.prompt and "golem kit choose" in spec.prompt
        await golem.step()
        assert golem.store.project("tree-cards").kit == "rr-app"
        assert (golem.workspace.tree_path(job.id) / "app/root.tsx").exists()
        assert any("Why: it keeps scores on a server" in t for t in golem.chat.texts("tree-cards"))
        assert not golem.store.reports()

    run(go())


def test_on_auto_with_no_choice_it_is_built_kit_less_and_golem_reports_it(golem):
    async def go():
        golem.harness.script = answers()
        job = await golem.new_project("a flashcard game for trees", kit="")
        await golem.until("scaffold")
        project = golem.store.project("tree-cards")
        assert (project.kit, project.kit_version) == ("none", kits.get("none").version)
        assert not (golem.workspace.tree_path(job.id) / "package.json").exists()
        (report,) = golem.store.reports()
        assert report.source == "golem" and "didn't choose one" in report.summary
        await golem.step()
        assert "Follow skills/new-repo.md" in golem.harness.calls[-1].prompt  # golem's own skeleton text

    run(go())


def test_a_kit_less_project_is_told_nothing_of_kits(golem):
    async def go():
        golem.harness.script = answers()
        await golem.new_project("a flashcard game for trees")  # kit-less, as the tests' projects are
        await golem.until("scaffold")
        spec = golem.harness.calls[-1]
        assert "# The kit" not in spec.prompt and "# Choosing the kit" not in spec.prompt
        steps = golem.store.steps(golem.store.active_job("tree-cards").id)
        assert next(s for s in steps if s.kind == "starter").summary.startswith("Kit-less")

    run(go())


def test_adopted_repos_are_kit_less(golem):
    from test_adopting import adopt

    async def go():
        await adopt(golem, "cards for my table")
        assert golem.store.project("mimic").kit == "none"

    run(go())


def test_a_kit_chosen_once_stays_and_the_starter_only_runs_once(golem):
    async def go():
        golem.harness.script = answers()
        job = await golem.new_project("a flashcard game for trees", kit="rr-app")
        await golem.until("scaffold")
        golem.store.update_project("tree-cards", kit="rr-app", kit_version="0.0.1")  # as if laid down by an older golem
        step = next(s for s in golem.store.steps(job.id) if s.kind == "starter")
        outcome = await golem.scheduler.do_starter(job, golem.store.project("tree-cards"), step)
        assert outcome.state == "skipped" and golem.store.project("tree-cards").kit_version == "0.0.1"

    run(go())


# --- golem kit --------------------------------------------------------------------------------


def env_for(tmp_path, kit="", version=""):
    return {"GOLEM_KITS": str(REPO / "kits"), "GOLEM_KIT": kit, "GOLEM_KIT_VERSION": version, "GOLEM_KIT_CHOICE": str(tmp_path / "choice.json")}


def test_golem_kit_choose_is_once_and_only_for_a_kit_golem_has(tmp_path, capsys):
    env = env_for(tmp_path)
    assert cli.main(["kit", "choose", "svelte", "--why", "x"], env) == 2 and "no kit called svelte" in capsys.readouterr().err
    assert cli.main(["kit", "choose", "rr-app", "--why", "  "], env) == 2
    assert cli.main(["kit", "choose", "rr-app", "--why", "a server with data"], env) == 0
    assert kits.read_choice(tmp_path / "choice.json") == ("rr-app", "a server with data")
    assert cli.main(["kit", "choose", "none", "--why", "x"], env_for(tmp_path, "rr-app")) == 1  # already on one
    assert "already on rr-app" in capsys.readouterr().err
    assert cli.main(["kit", "choose", "rr-app", "--why", "x"], {"GOLEM_KITS": str(REPO / "kits")}) == 1  # not in a step


def test_golem_kit_shows_the_map_and_the_docs(tmp_path, capsys):
    assert cli.main(["kit"], env_for(tmp_path, "rr-app", "0.0.9")) == 0
    shown = capsys.readouterr().out
    assert "React Router app (rr-app" in shown and "starter was 0.0.9" in shown and "| A table's change |" in shown and "golem kit docs stack" in shown
    assert cli.main(["kit", "docs", "stack"], env_for(tmp_path, "rr-app")) == 0 and "React Router" in capsys.readouterr().out
    assert cli.main(["kit", "docs", "../kit"], env_for(tmp_path, "rr-app")) == 1  # only its own docs
    assert cli.main(["kit"], env_for(tmp_path)) == 0 and "no kit yet" in capsys.readouterr().out
    assert cli.main(["kit", "list"], env_for(tmp_path)) == 0 and "rr-app: React Router app" in capsys.readouterr().out
    assert cli.main(["kit", "docs", "stack", "--kit", "none"], env_for(tmp_path)) == 0  # a kit's docs before choosing it
    assert "Pick the smallest stack" in capsys.readouterr().out
    assert cli.main(["kit", "docs", "recipes/accounts"], env_for(tmp_path, "rr-app")) == 0 and "requireUser" in capsys.readouterr().out


def test_a_review_step_on_a_kit_gets_the_kits_checklist(golem):
    async def go():
        golem.harness.script = answers()
        first = await golem.new_project("a flashcard game for trees", kit="rr-app")
        golem.store.update_job(first.id, state="done")
        await golem.ask("tree-cards", "add a quiz", workflow="change")
        await golem.until("review")
        await golem.step()
        review = golem.harness.calls[-1]
        assert review.label == "review"
        assert "## What the kit's checks can't see" in review.prompt and "SQLite refuses to add a NOT NULL column" in review.prompt
        assert review.prompt.index("What the kit's checks") < review.prompt.index("## What this step is about")
        change = next(c for c in golem.harness.calls if c.label == "change")
        assert "What the kit's checks" not in change.prompt  # a review step's only

    run(go())


def test_a_mode_may_not_change_how_a_kits_code_is_built(tmp_path):
    from golem import modes

    folder = tmp_path / "mine"
    (folder / "stages").mkdir(parents=True)
    (folder / "stages" / "design.md").write_text("## makes.restyle\n\nUse plain CSS.\n")
    with pytest.raises(ValueError, match="makes.restyle is how a project's code is built"):
        modes._prompts(folder)
    (folder / "stages" / "design.md").write_text("## makes.directions\n\nThree directions, not two.\n")
    assert modes._prompts(folder).parts == {"design": {"makes.directions": "Three directions, not two."}}


def test_a_generators_recipe_must_be_one_of_the_kits_docs(tmp_path):
    shutil.copytree(REPO / "kits/rr-app", tmp_path / "rr-app")
    (tmp_path / "rr-app/docs/recipes/accounts.md").unlink()
    with pytest.raises(kits.KitError, match="generators/auth: its recipe recipes/accounts isn't in docs/"):
        kits.load(tmp_path)


# --- the store ---------------------------------------------------------------------------------


def test_projects_from_before_kits_are_kit_less_and_new_ones_say(tmp_path):
    fresh = Store(tmp_path / "fresh.db").db.execute("SELECT sql FROM sqlite_master WHERE name = 'projects'").fetchone()[0]
    before = fresh[: fresh.index("    -- The kit")].replace("DEFAULT 'nightly',", "DEFAULT 'nightly'") + ")"  # as the table was
    assert "kit" not in before
    path = tmp_path / "golem.db"
    old = sqlite3.connect(path)
    old.execute(before)
    old.execute("INSERT INTO projects (slug, name, summary, created_at) VALUES ('old', 'Old', 'From before kits.', '2026-11-01T00:00:00')")
    old.commit()
    old.close()
    store = Store(path)
    assert (store.project("old").kit, store.project("old").kit_version) == ("none", "")
    assert store.add_project("new", "New", "After.").kit == ""  # Auto
    assert store.add_project("picked", "Picked", "After.", kit="rr-app").kit == "rr-app"


# --- versions ---------------------------------------------------------------------------------


def test_a_later_patch_of_its_kit_ships_with_the_next_change(own):
    golem = own

    async def go():
        golem.harness.script = answers()
        first = await golem.new_project("a flashcard game for trees", kit="rr-app")
        await golem.finish()  # through the first ship, to the check-in
        golem.store.update_job(first.id, state="done")
        shutil.copytree(golem.workspace.tree_path(first.id), golem.workspace.path("tree-cards"), dirs_exist_ok=True)  # main, as merged
        was = golem.store.project("tree-cards").kit_version
        folder = golem.settings.process_dir / "kits/rr-app"
        (folder / "kit.yml").write_text((folder / "kit.yml").read_text().replace(f"version: {was}", "version: 0.1.99"))
        (folder / "CHANGELOG.md").write_text((folder / "CHANGELOG.md").read_text() + "\n## 0.1.99\n\nA lint rule on.\n")
        oxlint = folder / "starter/.oxlintrc.json"
        oxlint.write_text(oxlint.read_text().replace('"categories": {', '"categories": {\n    "perf": "error",'))
        job = await golem.ask("tree-cards", "add a quiz", workflow="change")
        await golem.until("change")
        tree = golem.workspace.tree_path(job.id)
        assert kits.checkout_version(tree) == "0.1.99" and '"perf": "error"' in (tree / ".oxlintrc.json").read_text()
        assert (golem.store.job(job.id).kit, golem.store.job(job.id).kit_version) == ("rr-app", "0.1.99")
        assert golem.store.project("tree-cards").kit_version == was  # until it merges
        assert "Brought its kit up to rr-app 0.1.99 (2 of the kit's own files): it ships with this change." in golem.chat.texts("tree-cards")
        assert (golem.store.job(first.id).kit, golem.store.job(first.id).kit_version) == ("rr-app", was)

    run(go())


def test_versions_say_which_a_project_may_take_by_itself():
    kit = kits.get("rr-app")
    assert kit is not None
    at = lambda v: dataclasses.replace(kit, version=v)  # noqa: E731
    assert kits.newer_patch("1.2.3", at("1.2.4")) and not kits.newer_patch("1.2.3", at("1.3.0"))
    assert not kits.newer_patch("1.2.3", at("1.2.3")) and not kits.newer_patch("1.2.4", at("1.2.3"))
    assert kits.newer_minor("1.2.3", at("1.3.0")) and kits.newer_minor("1.2.3", at("2.0.0")) and not kits.newer_minor("1.2.3", at("1.2.9"))
    assert kits.newer_patch("1.2.3", at("1.2.10"))  # by number, not text


def bump(golem, version, changelog, guard_change=True):
    """golem's copy of rr-app at a later version, with its changelog section."""
    folder = golem.settings.process_dir / "kits/rr-app"
    was = kits.get("rr-app").version
    (folder / "kit.yml").write_text((folder / "kit.yml").read_text().replace(f"version: {was}", f"version: {version}"))
    (folder / "CHANGELOG.md").write_text((folder / "CHANGELOG.md").read_text().replace("## ", f"## {version}\n\n{changelog}\n\n## ", 1))
    if guard_change:
        oxlint = folder / "starter/.oxlintrc.json"
        oxlint.write_text(oxlint.read_text().replace('"categories": {', '"categories": {\n    "perf": "error",'))


async def shipped_project(golem):
    """A project on rr-app, its first job done and on main."""
    golem.harness.script = answers()
    first = await golem.new_project("a flashcard game for trees", kit="rr-app")
    await golem.finish()
    golem.store.update_job(first.id, state="done")
    shutil.copytree(golem.workspace.tree_path(first.id), golem.workspace.path("tree-cards"), dirs_exist_ok=True)
    return first


def test_an_upgrade_moves_the_kits_files_then_an_agent_follows_the_changelog_staged(own):
    golem = own

    async def go():
        first = await shipped_project(golem)
        was = golem.store.project("tree-cards").kit_version
        bump(golem, "0.2.0", "Turns on `v9_middleware`: move each loader's session read into `app/middleware.ts`.")
        job = await golem.ask("tree-cards", "Upgrade the kit to rr-app 0.2.0", workflow="kit_upgrade")
        assert job.workflow == "kit_upgrade"
        await golem.until("upgrade")
        moved = next(s for s in golem.store.steps(job.id) if s.kind == "kit-upgrade")
        assert moved.state == "done" and moved.summary == f"Moved the kit's own files from {was} to 0.2.0: 2 changed."
        tree = golem.workspace.tree_path(job.id)
        assert kits.checkout_version(tree) == "0.2.0" and '"perf": "error"' in (tree / ".oxlintrc.json").read_text()
        while not any(c.label == "upgrade" for c in golem.harness.calls):
            await golem.step()
        agent = next(c for c in golem.harness.calls if c.label == "upgrade")
        assert "Move this project's code to the newer version of its kit" in agent.prompt
        assert "## 0.2.0\n\nTurns on `v9_middleware`" in agent.prompt and f"From rr-app {was} to 0.2.0" in agent.prompt
        assert f"## {was}" not in agent.prompt  # only what's after the project's version
        assert golem.store.project("tree-cards").kit_version == was  # it moves when the upgrade merges, on promote
        from golem import staged

        assert staged.chosen(golem.store.job(job.id), golem.store.project("tree-cards"))  # always tried on a preview first
        assert first.id != job.id

    run(go())


def test_an_upgrade_with_nothing_newer_ends_there(own):
    golem = own

    async def go():
        await shipped_project(golem)
        job = await golem.ask("tree-cards", "Upgrade the kit", workflow="kit_upgrade")
        await golem.finish()
        moved = next(s for s in golem.store.steps(job.id) if s.kind == "kit-upgrade")
        assert moved.state == "skipped" and "Nothing to upgrade: it's on rr-app" in moved.summary
        assert golem.store.job(job.id).state == "done" and not any(s.name == "upgrade" for s in golem.store.steps(job.id))

    run(go())


def test_the_changelog_after_a_version_is_read_oldest_first(tmp_path, capsys):
    kit = dataclasses.replace(kits.get("rr-app"), version="1.2.0")
    folder = tmp_path / "rr-app"
    folder.mkdir()
    (folder / "CHANGELOG.md").write_text("# x\n\n## 1.2.0 (later)\n\nC\n\n## 1.1.0\n\nB\n\n## 1.0.0\n\nA\n")
    kit = dataclasses.replace(kit, folder=folder)
    assert kits.changes_since(kit, "1.0.0") == "## 1.1.0\n\nB\n\n## 1.2.0 (later)\n\nC"
    assert kits.changes_since(kit, "1.2.0") == ""
    assert cli.main(["kit", "changes", "--since", "0.0.0"], env_for(tmp_path, "rr-app")) == 0
    assert "## " + kits.get("rr-app").version in capsys.readouterr().out


# --- switching kits ---------------------------------------------------------------------------


def test_a_kit_less_project_is_rebuilt_on_a_kit_staged_and_moves_when_promoted(golem):
    from test_staged import live

    async def go():
        live(golem)
        golem.store.update_project("trees", kit="none")
        root = golem.workspace.path("trees")
        for path, text in {"index.html": "<h1>Trees</h1>", "Dockerfile": "FROM nginx", "docs/brief.md": "# Trees", "app.js": "1"}.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(text)

        def record(call):
            assert (call.env["GOLEM_KIT"], call.env["GOLEM_KIT_SWITCH"]) == ("none", "1")
            assert cli.main(["kit", "choose", "rr-app", "--why", "it keeps scores"], call.env) == 0
            tree = golem.workspace.tree_path(int(call.env["GOLEM_JOB"]))
            (tree / "tests/behavior").mkdir(parents=True)
            (tree / "tests/behavior/home.spec.ts").write_text("// what the home page does\n")

        golem.harness.script = answers(record=record)
        job = await golem.ask("trees", "switch it to rr-app", workflow="kit_switch")
        await golem.finish()
        assert golem.store.job(job.id).state == "waiting"  # the Architect checks what was recorded first
        assert "say go, and I'll rebuild it on the new kit" in golem.chat.texts("trees")[-1]
        await golem.reply("trees", "go")
        await golem.finish()
        steps = {s.kind: s for s in golem.store.steps(job.id)}
        assert steps["kit-switch"].state == "done" and "in place of the old code" in steps["kit-switch"].summary
        tree = golem.workspace.tree_path(job.id)
        assert (tree / "package.json").exists() and not (tree / "index.html").exists() and not (tree / "app.js").exists()
        assert (tree / "docs/brief.md").read_text() == "# Trees" and (tree / "tests/behavior/home.spec.ts").exists()
        rebuild = next(c for c in golem.harness.calls if c.label == "rebuild")
        assert rebuild.env["GOLEM_KIT"] == "rr-app" and "# The kit: React Router app" in rebuild.prompt
        assert "Rebuild this project on its new kit" in rebuild.prompt and "The old app is on main" in rebuild.prompt
        assert steps["lint"].state == "done" and "the kit's" in steps["lint"].summary  # held to the new kit's rules
        job = golem.store.job(job.id)
        assert (job.staged, job.kit) == ("staged", "rr-app")
        assert golem.store.project("trees").kit == "none"  # main is still the old app

        await golem.control.promote(job.id)
        await golem.finish()
        project = golem.store.project("trees")
        assert (project.kit, project.kit_version) == ("rr-app", kits.get("rr-app").version)

    run(go())


def test_choosing_a_kit_to_switch_to_is_only_another_with_a_starter(tmp_path, capsys):
    env = {**env_for(tmp_path, "rr-app", "0.1.0"), "GOLEM_KIT_SWITCH": "1"}
    assert cli.main(["kit", "choose", "rr-app", "--why", "x"], env) == 2 and "on that one already" in capsys.readouterr().err
    assert cli.main(["kit", "choose", "none", "--why", "x"], env) == 2 and "none has no starter" in capsys.readouterr().err
    assert cli.main(["kit", "choose", "rr-app", "--why", "x"], {**env_for(tmp_path, "rr-app"), "GOLEM_KIT_SWITCH": ""}) == 1


# --- installed kits ---------------------------------------------------------------------------


def kit_repo(tmp_path, version="0.1.0", key="tiny"):
    """A kit of someone's own as a git repo, tagged at its version."""
    import subprocess

    repo = tmp_path / f"repo-{key}"
    folder = a_kit(tmp_path / "made", key)
    (folder / key / "kit.yml").write_text((folder / key / "kit.yml").read_text().replace("version: 0.1.0", f"version: {version}"))
    (folder / key / "CHANGELOG.md").write_text(f"# {key}\n\n## {version}\n\nThis one.\n")
    if repo.exists():
        shutil.rmtree(repo)
    shutil.copytree(folder / key, repo)
    shutil.rmtree(tmp_path / "made")
    git = ["git", "-c", "user.email=t@example.dev", "-c", "user.name=t", "-C", str(repo)]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-qm", version], check=True)
    subprocess.run([*git, "tag", f"v{version}"], check=True)
    return repo


def test_a_kit_is_installed_from_a_repo_at_a_tag_beside_golems_own(tmp_path):
    into = tmp_path / "installed"
    kits.installed_in(into)
    kit = kits.install(str(kit_repo(tmp_path)), "v0.1.0", into)
    assert (kit.key, kit.version, kit.source["tag"]) == ("tiny", "0.1.0", "v0.1.0") and len(kit.source["commit"]) == 40
    assert not (into / "tiny/.git").exists() and {"rr-app", "none", "tiny"} <= set(kits.load())
    again = kits.install(str(kit_repo(tmp_path, "0.2.0")), "v0.2.0", into)  # the same key: its new version
    assert again.version == "0.2.0" and kits.get("tiny").version == "0.2.0" and not list(into.glob(".install-*"))
    kits.remove("tiny", into)
    assert "tiny" not in kits.load()
    with pytest.raises(kits.KitError, match="no installed kit called rr-app"):
        kits.remove("rr-app", into)


@pytest.mark.parametrize(
    "url,tag,said",
    [
        ("http://example.com/kit", "v1", "https://"),
        ("", "v1", "https://"),
        ("REPO", "--upload-pack=x", "Name the tag"),
        ("REPO", "v9.9.9", "git couldn't fetch it"),
    ],
)
def test_a_kit_golem_cant_install_is_refused(tmp_path, url, tag, said):
    url = str(kit_repo(tmp_path)) if url == "REPO" else url
    with pytest.raises(kits.KitError, match=said):
        kits.install(url, tag, tmp_path / "installed")
    assert not list((tmp_path / "installed").glob("*")) if (tmp_path / "installed").exists() else True


def test_an_installed_kit_cant_take_golems_own_key_or_be_broken(tmp_path):
    into = tmp_path / "installed"
    kits.installed_in(into)
    with pytest.raises(kits.KitError, match="golem has a kit called rr-app of its own"):
        kits.install(str(kit_repo(tmp_path, key="rr-app")), "v0.1.0", into)
    broken = kit_repo(tmp_path, key="broken")
    (broken / "CHANGELOG.md").write_text("# nothing for its version\n")
    import subprocess

    subprocess.run(["git", "-c", "user.email=t@e.dev", "-c", "user.name=t", "-C", str(broken), "commit", "-qam", "x"], check=True)
    subprocess.run(["git", "-C", str(broken), "tag", "v0.1.1"], check=True)
    with pytest.raises(kits.KitError, match="no section for 0.1.0"):
        kits.install(str(broken), "v0.1.1", into)
    assert not (into / "broken").exists()


def test_a_worker_sees_the_installed_kits_too(golem, tmp_path, capsys):
    kits.install(str(kit_repo(tmp_path)), "v0.1.0", golem.settings.installed_kits)
    env = golem.scheduler.worker_env(golem.store.project("trees") or _project(golem), _job(golem))
    assert env["GOLEM_KITS"].endswith(str(golem.settings.installed_kits))
    assert cli.main(["kit", "list"], {**env, "GOLEM_KIT": ""}) == 0 and "tiny: Tiny" in capsys.readouterr().out


def _project(golem):
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    return golem.store.project("trees")


def _job(golem):
    return golem.store.add_job("trees", "change", "x", "feature")


# --- from the review of K3–K7 --------------------------------------------------------------------


def test_a_kit_cant_reach_outside_itself_or_the_project(tmp_path):
    linked = a_kit(tmp_path / "a", files={"README.md": "x"})
    (linked / "tiny/starter/leak.txt").symlink_to("/etc/hosts")
    with pytest.raises(kits.KitError, match="leak.txt is a link"):
        kits.load(linked)
    yml = "key: tiny\nname: T\nversion: 0.1.0\nformat: 1\nabout: a\nfor: b\nguards: [../escape.txt]\n"
    escaping = a_kit(tmp_path / "b", yml=yml, files={"../escape.txt": "x", "README.md": "x"})
    with pytest.raises(kits.KitError, match=r"\.\./escape.txt isn't a path inside a project"):
        kits.load(escaping)


def test_a_broken_installed_kit_is_left_out_not_fatal(tmp_path):
    into = tmp_path / "installed"
    kits.installed_in(into)
    kits.install(str(kit_repo(tmp_path)), "v0.1.0", into)
    (into / "tiny/kit.yml").write_text((into / "tiny/kit.yml").read_text() + "unknown: 1\n")  # as a stricter golem would read it
    assert "tiny" not in kits.load() and "rr-app" in kits.load()
    assert "doesn't know unknown" in kits.broken()["tiny"]


def test_only_a_switch_is_on_another_kit_than_its_projects(golem):
    golem.store.add_project("trees", "Trees", "x")
    golem.store.update_project("trees", kit="rr-app", kit_version="0.1.0")
    job = golem.store.add_job("trees", "change", "x", "feature")
    golem.store.update_job(job.id, kit="none")  # set up before a switch merged under it
    assert golem.scheduler.on_kit(golem.store.job(job.id), golem.store.project("trees")).kit == "rr-app"
    golem.store.update_job(job.id, workflow="kit_switch", kit="other")
    assert golem.scheduler.on_kit(golem.store.job(job.id), golem.store.project("trees")).kit == "other"


def test_a_switch_runs_alone_on_its_project(golem):
    from golem import turns

    golem.store.add_project("trees", "Trees", "x")
    golem.store.update_project("trees", parallel_jobs=4)
    before = golem.store.add_job("trees", "change", "a", "feature")
    switch = golem.store.add_job("trees", "change", "b", "feature")
    after = golem.store.add_job("trees", "change", "c", "feature")
    for j in (before, switch, after):
        golem.store.update_job(j.id, worktree=1)
    golem.store.update_job(switch.id, workflow="kit_switch")
    assert turns.behind(golem.store, golem.store.job(switch.id)).id == before.id
    assert turns.behind(golem.store, golem.store.job(after.id)).id == switch.id


def test_a_switch_never_ships_live_on_a_project_that_cant_stage(golem):
    async def go():
        golem.store.add_project("trees", "Trees", "x")
        golem.store.update_project("trees", kit="none")
        golem.harness.script = answers()
        job = await golem.ask("trees", "switch it to rr-app", workflow="kit_switch")
        await golem.step()
        setup = next(s for s in golem.store.steps(job.id) if s.kind == "setup")
        assert setup.state != "done" and "only ever staged" in (setup.problem or setup.error or "")

    run(go())


def test_a_job_set_up_before_golem_got_a_newer_patch_gets_it_at_its_lint(own):
    golem = own

    async def go():
        await shipped_project(golem)
        job = await golem.ask("tree-cards", "add a quiz", workflow="change")
        await golem.until("change")
        bump(golem, "0.1.99", "A lint rule on.")
        await golem.until("push")
        lint = next(s for s in golem.store.steps(job.id) if s.kind == "lint")
        assert lint.state == "done", lint.problem
        tree = golem.workspace.tree_path(job.id)
        assert kits.checkout_version(tree) == "0.1.99" and '"perf": "error"' in (tree / ".oxlintrc.json").read_text()

    run(go())


# --- a kit's language, and its words for golem's kit rules -----------------------------------


def test_a_kit_without_a_language_is_typescript_and_an_unknown_one_is_refused(tmp_path):
    assert kits.load(a_kit(tmp_path / "a"))["tiny"].language == "typescript"
    assert kits.load(REPO / "kits")["fastapi-app"].language == "python"
    yml = "key: tiny\nname: T\nversion: 0.1.0\nformat: 1\nabout: a\nfor: b\nlanguage: cobol\n"
    with pytest.raises(kits.KitError, match="language cobol isn't one golem's kit rules read"):
        kits.load(a_kit(tmp_path / "b", yml=yml))


def test_a_kit_says_its_rules_in_its_own_words_and_only_for_rules_golem_has(tmp_path):
    root = a_kit(tmp_path / "a")
    (root / "tiny/prompts").mkdir()
    (root / "tiny/prompts/rules.md").write_text("## kit-pins\n\nRun `pnpm install`.\n")
    assert kits.load(root)["tiny"].rules == {"kit-pins": "Run `pnpm install`."}
    (root / "tiny/prompts/rules.md").write_text("## kit-pins\n\nx\n\n## kit-vibes\n\ny\n")
    with pytest.raises(kits.KitError, match="there's no kit rule kit-vibes"):
        kits.load(root)
    assert set(kits.load(REPO / "kits")["rr-app"].rules) == {"kit-pairs", "kit-off-switches", "kit-migrations", "kit-pins"}


def test_the_python_kit_is_whole():
    py = kits.load(REPO / "kits")["fastapi-app"]
    assert set(py.generators) == {"api", "auth", "component", "e2e", "form", "page", "resource"}
    assert py.parts.keys() == {"build", "design"} and "app/static/css/tokens.css" in py.parts["design"]["makes.restyle"]
    assert {"stack", "recipes/accounts", "recipes/data-import", "recipes/documents"} <= set(py.docs())
    assert "## Behaviour checks" in (py.folder / "docs/stack.md").read_text()
    assert "## Behaviour checks" in (REPO / "kits/rr-app/docs/stack.md").read_text()
