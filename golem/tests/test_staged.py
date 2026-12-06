"""Staged changes (staged.py): a change built as a preview on the live site's address, for the
Architect only, until they promote it; and YOLO, straight to live."""

from __future__ import annotations

import asyncio
import json
import re

import pytest
from conftest import REPO, Golem
from starlette.testclient import TestClient
from test_flow import run
from test_trials import keeps_previews

from golem import engine, plan, staged, workflows
from golem.control import ControlError
from golem.store import Card, Store
from golem.web import create_app

SHIP = ["lint", "push", "PR", "CI", "merge", "deploy"]


def live(golem: Golem, slug: str = "trees", parallel: int = 1) -> None:
    """A project that's live, whose CI keeps a labelled PR's image: its changes can be staged."""
    golem.store.add_project(slug, slug.capitalize(), "Tree flashcards.")
    golem.store.update_project(slug, parallel_jobs=parallel)
    golem.store.put_card(Card(slug, "Learn trees", "", "app"))
    keeps_previews(golem, slug)


def kinds(golem: Golem, job_id: int) -> list[tuple[str, str]]:
    return [(plan.label(s), s.state) for s in golem.store.steps(job_id)]


def test_a_change_is_staged_until_promoted_then_ships_what_was_seen_and_its_preview_goes(golem):
    async def go():
        live(golem)
        job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        await golem.finish()
        job = golem.store.job(job.id)
        assert (job.state, job.staged) == ("waiting", "staged")
        assert [label for label, _ in kinds(golem, job.id)] == [
            "set up",
            "catch up with main",
            "change",
            "review",
            "docs",
            "catch up with main",
            *SHIP,
            "promote",
        ]
        merge, deploy, promote = golem.store.steps(job.id)[-3:]
        assert merge.summary == "Not merged: a staged change waits on its PR until you promote it."
        assert deploy.links["preview"] == f"https://golem.unlaunched.dev/staged/{job.id}/view"
        assert (promote.state, promote.summary) == ("waiting", staged.WAITING)
        assert golem.deployer.deploys == [] and golem.deployer.running_variants == {
            ("trees", f"s{job.id}"): golem.workspace.pushed[("trees", f"golem/job-{job.id}")]
        }
        assert "open PR #1: Quiz Mode: change + review + docs [preview]" in golem.workspace.actions
        assert "as a staged change" in golem.workspace.bodies[0]
        said = golem.chat.texts("trees")[-1]
        assert said.startswith("Staged: Quiz Mode. Only you see it") and said.endswith(f"/staged/{job.id}/view")
        assert staged.item(job, golem.store.steps(job.id)).ready

        assert await golem.control.promote(job.id) == "Promoted Quiz Mode: shipping it to the live site."
        with pytest.raises(ControlError, match="isn't staged and ready to promote"):
            await golem.control.promote(job.id)
        await golem.finish()
        job = golem.store.job(job.id)
        assert (job.state, job.staged) == ("done", "promote")
        after = kinds(golem, job.id)[[label for label, _ in kinds(golem, job.id)].index("promote") :]
        assert after == [("promote", "done"), ("catch up with main", "skipped"), ("lint", "done"), ("push", "done"), ("PR", "done"),
                         ("CI", "done"), ("merge", "done"), ("deploy", "done"), ("promote", "done"), ("done", "done")]  # fmt: skip
        assert [s.summary for s in golem.store.steps(job.id) if s.kind == "promote"] == [
            "You promoted it: shipping it to the live site.",
            "Promoted: it's live.",
        ]
        assert len(golem.deployer.deploys) == 1 and golem.deployer.running_variants == {}  # live, and its preview gone

    run(go())


def test_promoting_one_rebuilds_the_others_on_top_so_each_is_seen_with_what_went_live(golem):
    async def go():
        live(golem)  # one change at a time: a staged change waiting on the Architect doesn't hold the project
        a = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        b = golem.store.add_job("trees", "change", "add dark mode", "feature", title="Dark Mode")
        await golem.finish()
        assert [golem.store.job(j.id).staged for j in (a, b)] == ["staged", "staged"]
        assert set(golem.deployer.running_variants) == {("trees", f"s{a.id}"), ("trees", f"s{b.id}")}

        await golem.control.promote(a.id)
        await golem.finish()
        assert golem.store.job(a.id).state == "done" and len(golem.deployer.deploys) == 1
        b = golem.store.job(b.id)
        assert (b.state, b.staged) == ("waiting", "staged")
        promotes = [s for s in golem.store.steps(b.id) if s.kind == "promote"]
        assert [(s.port, s.summary) for s in promotes] == [
            ("refresh", "Something went live since its preview was built: building it again on top, on a fresh copy of the live data."),
            ("", staged.WAITING),
        ]  # fmt: skip
        resync = next(s for s in golem.store.steps(b.id) if s.kind == "sync" and s.position > promotes[0].position)
        assert resync.summary == "Caught up with main: merged in 1 new commit(s)."
        assert ("trees", f"s{b.id}") in golem.deployer.variants_stopped and ("trees", f"s{b.id}") in golem.deployer.running_variants  # a fresh copy
        item = staged.item(b, golem.store.steps(b.id))
        assert item.ready and item.rebuilt and item.unseen
        assert golem.chat.texts("trees")[-1].startswith("Dark Mode is built again on top of what just went live: look at it again")

        await golem.control.promote(b.id)
        await golem.finish()
        assert golem.store.job(b.id).state == "done" and len(golem.deployer.deploys) == 2 and golem.deployer.running_variants == {}

    run(go())


def test_changing_a_staged_change_builds_it_again_with_what_was_said_and_brings_its_preview_back(golem):
    async def go():
        live(golem)
        job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        await golem.finish()
        builds = len([c for c in golem.harness.calls if c.label == "change"])
        with pytest.raises(ControlError, match="Say what to change first"):
            await golem.control.change(job.id, "  ")

        said = await golem.control.change(job.id, "make the start button blue")
        assert said == "Changing Quiz Mode: you'll see it again once its preview's built."
        job = golem.store.job(job.id)  # taken on at once, though no worker's got to it: it's building again
        promote = next(s for s in golem.store.steps(job.id) if s.kind == "promote")
        assert (job.state, job.staged) == ("queued", "building")
        assert (promote.state, promote.port, promote.summary) == ("done", "change", "You asked for a change: “make the start button blue”")
        assert staged.item(job, golem.store.steps(job.id)).where == "changing"
        assert golem.deployer.running_variants.get(("trees", f"s{job.id}"))  # the preview it had stays up meanwhile, on its copy of the data
        with pytest.raises(ControlError, match="isn't staged and waiting on you"):
            await golem.control.change(job.id, "and bigger")
        with pytest.raises(ControlError, match="isn't staged and ready to promote"):
            await golem.control.promote(job.id)

        await golem.finish()
        job = golem.store.job(job.id)
        assert (job.state, job.staged) == ("waiting", "staged")
        labels = [label for label, _ in kinds(golem, job.id)]
        after = labels[labels.index("promote") :]
        assert after == ["promote", "catch up with main", "change", "review", "docs", "catch up with main", *SHIP, "promote"]
        build = [c for c in golem.harness.calls if c.label == "change"][builds:]
        assert len(build) == 1 and "make the start button blue" in build[0].prompt
        assert "asked for a change to it" in build[0].prompt  # what it's about: their change, on top of the branch's work
        review = next(c for c in golem.harness.calls[::-1] if c.label == "review")
        assert "make the start button blue" not in review.prompt  # the note went to the build alone
        assert golem.chat.texts("trees")[-1].startswith("Quiz Mode is changed as you asked: look at it again before you promote it.")
        assert ("trees", f"s{job.id}") not in golem.deployer.variants_stopped  # its copy of the data stays: no fresh one
        assert len([v for v in golem.deployer.variant_deploys if v[1] == f"s{job.id}"]) == 2 and golem.deployer.deploys == []
        assert staged.item(job, golem.store.steps(job.id)).ready

        await golem.control.promote(job.id)
        await golem.finish()
        assert golem.store.job(job.id).state == "done" and len(golem.deployer.deploys) == 1 and golem.deployer.running_variants == {}

    run(go())


def test_a_note_to_a_staged_change_waiting_on_you_is_a_change_to_it(golem):
    async def go():
        live(golem)
        job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        await golem.finish()
        snap = plan.snapshot(golem.store.job(job.id))
        del snap["edges"]["promote"]["change"]  # staged before the promote block had a way back
        golem.store.update_job(job.id, graph=json.dumps(snap))
        assert await golem.control.note(job.id, "the questions should be harder") == "Changing Quiz Mode: you'll see it again once its preview's built."
        assert plan.snapshot(golem.store.job(job.id))["edges"]["promote"]["change"] == "change"
        await golem.finish()
        assert (golem.store.job(job.id).state, golem.store.job(job.id).staged) == ("waiting", "staged")
        assert "the questions should be harder" in [c for c in golem.harness.calls if c.label == "change"][-1].prompt

    run(go())


def test_main_moving_after_a_promotion_sends_it_back_to_its_preview(golem):
    async def go():
        live(golem)
        job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        await golem.finish()
        await golem.control.promote(job.id)
        golem.workspace.main["trees"] = "f" * 40  # something else went live between the click and its turn to ship
        await golem.finish()
        job = golem.store.job(job.id)
        assert (job.state, job.staged) == ("waiting", "staged") and golem.deployer.deploys == []  # nothing it wasn't seen with ships
        assert any(t.startswith("Something went live after you promoted Quiz Mode") for t in golem.chat.texts("trees"))
        assert [s.summary for s in golem.store.steps(job.id) if s.kind == "merge"] == ["Not merged: a staged change waits on its PR until you promote it."] * 2

    run(go())


def test_a_memory_commit_of_golems_upkeep_isnt_main_moving_for_a_staged_change(golem):
    async def go():
        live(golem)
        job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        await golem.finish()
        tree = golem.workspace.tree_path(999)  # upkeep's own tree: it changes nothing a preview shows
        await golem.workspace.ensure_tree("trees", 999)
        (tree / "docs" / "memory").mkdir(parents=True)
        (tree / "docs" / "memory" / "quiz-order.md").write_text("a memory\n")
        assert await golem.workspace.push_memory("trees", "Memory upkeep: one rewritten", job=999)
        await golem.control.promote(job.id)
        await golem.finish()
        job = golem.store.job(job.id)
        assert (job.state, job.staged) == ("done", "promote") and len(golem.deployer.deploys) == 1  # it shipped what was seen
        assert not any("Something went live" in t for t in golem.chat.texts("trees"))

    run(go())


def test_a_staged_change_never_ships_with_others_and_nothing_waits_for_it(golem):
    async def go():
        live(golem, parallel=2)  # changes ship together here: but not a staged one
        a = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        b = golem.store.add_job("trees", "change", "fix the score", "feature", title="Fix Score", release="live")
        await golem.finish()
        a, b = golem.store.job(a.id), golem.store.job(b.id)
        assert (a.state, a.staged, b.state) == ("waiting", "staged", "done")
        assert golem.store.shipments_of(b.id) == [] and len(golem.deployer.deploys) == 1
        assert [x for x in golem.workspace.actions if x.startswith(("open PR", "merge PR"))] == [
            "open PR #1: Quiz Mode: change + review + docs [preview]", "open PR #2: Fix Score: change + review + docs", "merge PR #2",
        ]  # fmt: skip
        assert [s.port for s in golem.store.steps(a.id) if s.kind == "promote"] == ["refresh", ""]  # rebuilt on top of Fix Score

    run(go())


def test_dropping_a_staged_change_closes_its_pr_and_issue_and_its_preview_goes(golem):
    async def go():
        live(golem)
        job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        await golem.finish()
        assert await golem.control.drop(job.id) == "Dropped Quiz Mode: its PR closes, and its preview goes."
        await golem.finish()
        job = golem.store.job(job.id)
        assert (job.state, job.staged) == ("done", "drop") and golem.store.steps(job.id)[-1].summary == "Dropped: its PR is closed."
        assert "close PR #1: Closed: dropped from staging." in golem.workspace.actions
        assert golem.workspace.closed == [("trees", job.issue, "Dropped from staging: not shipped.")]
        assert golem.deployer.running_variants == {} and golem.deployer.deploys == []
        with pytest.raises(ControlError, match="has finished"):
            await golem.control.promote(job.id)

    run(go())


def test_yolo_goes_straight_to_live_and_a_request_can_say_either_way(golem):
    async def go():
        live(golem)
        golem.store.update_project("trees", yolo=1)
        straight = golem.store.add_job("trees", "change", "fix the score", "feature")
        await golem.finish()
        assert golem.store.job(straight.id).staged == "" and "promote" not in [s.kind for s in golem.store.steps(straight.id)]
        asked = golem.store.add_job("trees", "change", "a new look", "feature", release="staged")  # staged though the project's YOLO
        await golem.finish()
        assert golem.store.job(asked.id).staged == "staged"
        golem.store.update_project("trees", yolo=0)
        quick = golem.store.add_job("trees", "change", "fix a typo", "feature", release="live")  # YOLO though the project stages
        await golem.finish()
        assert golem.store.job(quick.id).staged == "" and golem.store.job(quick.id).state == "done"
        assert len(golem.deployer.deploys) == 2

    run(go())


def test_a_change_that_cant_be_staged_says_why_as_it_starts_and_goes_live(golem):
    async def go():
        golem.store.add_project("trees", "Trees", "Tree flashcards.")
        golem.store.put_card(Card("trees", "Learn trees", "", "app"))  # live, but its CI keeps no PR images
        job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
        await golem.finish()
        assert golem.store.job(job.id).staged == "" and golem.store.job(job.id).state == "done"
        why = "Straight to the live site, not staged: its CI doesn't keep a PR's image yet, so it can't have a preview"
        assert golem.chat.texts("trees")[0].startswith(f"Working on it: Quiz Mode. {why}")
        assert golem.store.steps(job.id)[0].summary.startswith(f"Repo, checkout and issue ready. {why}")

        keeps_previews(golem)  # its CI fixed on main: the next change's tree, from the latest main, has it
        staged_job = golem.store.add_job("trees", "change", "add dark mode", "feature", title="Dark Mode")
        await golem.finish()
        assert golem.store.job(staged_job.id).staged == "staged"
        assert "Working on it: Dark Mode. It'll be staged: a preview for you to promote." in golem.chat.texts("trees")

    run(go())


def test_an_arms_copy_waits_at_a_promote_that_ships_from_the_lint_or_builds_its_preview_again(tmp_path):
    library = workflows.Library(Store(tmp_path / "golem.db"), REPO / "workflows", "secret")
    snap = staged.with_promote(library.pin(library.get("change"), "change"))
    assert snap["edges"]["ship/deploy"]["pass"] == "promote"
    assert snap["edges"]["promote"] == {"end": "end", "ship": "ship/lint", "refresh": "ship/lint", "change": "change"}
    assert engine.happy_path(snap)[-3:] == ["ship/deploy", "promote", "end"]
    with pytest.raises(ValueError, match="unknown block"):  # only golem puts one in
        workflows._block("promote", {})
    # A change asked for at its preview goes to the block that built it, not a review or docs after it.
    pinned = {key: staged.with_promote(library.pin(library.get(key), "change")) for key in ("options", "design")}
    assert {key: snap["edges"]["promote"]["change"] for key, snap in pinned.items()} == {"options": "change", "design": "apply"}
    del snap["edges"]["promote"]["change"]  # a copy taken before the promote block had a way back gets one
    assert staged.changeable(snap)["edges"]["promote"]["change"] == "change"


# --- the Architect's side: the widget, the job's page, the settings -----------------------------


@pytest.fixture
def app(golem):
    return TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")


def test_the_widget_shows_each_staged_change_to_view_promote_or_drop(golem, app):
    live(golem)
    app.post("/login", data={"password": "pw", "back": "/"})
    assert "Nothing staged on Trees. Its changes show here as previews to promote." in app.get("/widget/trees.unlaunched.dev").text
    job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
    asyncio.run(golem.finish())

    html = app.get("/widget/trees.unlaunched.dev").text
    assert "data-tab=staged aria-selected=true>Staged <span class=count>1</span>" in html
    assert f"<button class='view' data-view='s{job.id}'>Quiz Mode</button>" in html  # its preview's up: the site can show it
    assert "ready to look at · new: you haven&#x27;t looked yet" in html and "name=action value='staged-promote'" in html
    r = app.get(f"/staged/{job.id}/view", follow_redirects=False)  # as the job's page link does
    assert r.headers["location"] == "https://trees.unlaunched.dev/" and f"golem-trees=s{job.id};" in r.headers["set-cookie"]
    app.cookies.set("golem-trees", f"s{job.id}", domain="golem.unlaunched.dev")
    html = app.get("/widget/trees.unlaunched.dev").text
    assert f"<button class='view on' data-view='s{job.id}'>" in html and "haven&#x27;t looked" not in html  # seen, this build of it
    assert golem.store.job(job.id).seen.startswith("https://github.com/unlaunched/trees/commit/")

    r = app.post("/act", data={"action": "staged-promote", "job": job.id, "back": "/widget/trees.unlaunched.dev"}, follow_redirects=False)
    assert "Promoted%20Quiz%20Mode" in r.headers["location"]
    asyncio.run(golem.finish())
    html = app.get(r.headers["location"]).text
    assert '"stale": true' in html and "Nothing staged on Trees." in html  # live now: the site shows the live site again


def test_promoting_is_done_with_at_once_though_no_worker_has_got_to_it_yet(golem, app):
    live(golem)
    app.post("/login", data={"password": "pw", "back": "/"})
    job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
    asyncio.run(golem.finish())
    assert "<li class='rc waiting'" in app.get(f"/p/trees/jobs/{job.id}").text  # its promote chip: your turn

    app.post("/act", data={"action": "staged-promote", "job": job.id, "back": f"/p/trees/jobs/{job.id}"})
    job = golem.store.job(job.id)  # no worker has picked it up: it's queued to ship
    promote = next(s for s in golem.store.steps(job.id) if s.kind == "promote")
    assert (job.state, promote.state, promote.port, promote.summary) == ("queued", "done", "ship", "You promoted it: shipping it to the live site.")
    page = app.get(f"/p/trees/jobs/{job.id}").text
    assert "rc waiting" not in page and "Promote to live" not in page and "title='promote: done'" in page
    assert "You promoted it: ready to ship." in page
    assert "You promoted it: ready to ship." in app.get("/p/trees/jobs").text  # its row in the list says so too


def test_its_page_asks_to_promote_it_and_the_settings_and_request_box_say_how_changes_ship(golem, app):
    live(golem)
    app.post("/login", data={"password": "pw", "back": "/"})
    assert "<option value=staged selected>Staged</option>" in app.get("/p/trees").text
    tab = app.get("/p/trees/staged").text  # the Staged tab: its staged changes, and the setting
    assert "<h2>How changes ship</h2>" in tab and "<option value=off selected>Staged</option>" in tab and "Nothing staged." in tab
    assert "How changes ship" not in app.get("/p/trees/settings").text  # the feature's setting is on its tab
    r = app.post("/act", data={"action": "setting", "slug": "trees", "name": "yolo", "value": "on", "back": "/p/trees/staged"})
    assert "Trees: YOLO, its changes go straight to the live site" in r.text and golem.store.project("trees").yolo
    assert "<option value=live selected>YOLO: straight to live</option>" in app.get("/p/trees").text
    assert "<option value=on selected>YOLO: straight to live</option>" in r.text and "YOLO is on" in r.text
    golem.store.update_project("trees", yolo=0)

    job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
    asyncio.run(golem.finish())
    page = app.get(f"/p/trees/jobs/{job.id}").text
    assert "Staged: only you see it, at the live site's address." in page and "<button>Promote to live</button>" in page
    assert f"href='/staged/{job.id}/view'" in page
    assert "Staged <b class=tab-count aria-label='1 waiting'>1</b>" in page  # ready to look at, on its tab
    tab = app.get("/p/trees/staged").text
    assert "<b>Quiz Mode</b><span class='badge waiting'>Ready to look at</span>" in tab and f"<a href='/p/trees/jobs/{job.id}'>job #{job.id}</a>" in tab
    assert f"<a class=button href='/staged/{job.id}/view' target=_blank rel=noopener>See it ↗</a>" in tab
    assert "<button class=primary>Promote to live</button>" in tab and "<button>Drop it</button>" in tab
    r = app.post("/act", data={"action": "staged-drop", "job": job.id, "back": f"/p/trees/jobs/{job.id}"})
    assert "Dropped Quiz Mode" in r.text
    asyncio.run(golem.finish())
    assert golem.store.job(job.id).state == "done"
    page = app.get(f"/p/trees/jobs/{job.id}").text  # dropped at its promotion: over, and never live
    assert "<span class='badge aside'>Dropped</span>" in page and ">Live</span>" not in page and re.search(r"Dropped \S+ ago\.", page)
    assert "<span class='badge aside'>Dropped</span>" in app.get("/p/trees/jobs").text
    shipped = golem.store.add_job("trees", "change", "bigger cards", "feature", title="Bigger Cards", release="live")
    asyncio.run(golem.finish())
    assert "<span class='badge finished'>Live</span>" in app.get(f"/p/trees/jobs/{shipped.id}").text


def test_its_page_its_tab_and_the_widget_each_take_a_change_to_it(golem, app):
    live(golem)
    app.post("/login", data={"password": "pw", "back": "/"})
    job = golem.store.add_job("trees", "change", "add a quiz mode", "feature", title="Quiz Mode")
    asyncio.run(golem.finish())
    page = app.get(f"/p/trees/jobs/{job.id}").text  # the Ask card: promote, drop, or say what to change
    assert "Or say what to change: it&#x27;s built again on its branch" in page and "name=action value='staged-change'" in page
    tab = app.get("/p/trees/staged").text
    assert "name=action value='staged-change'" in tab and "placeholder='What to change…'" in tab
    r = app.post("/act", data={"action": "staged-change", "job": job.id, "value": "bigger cards", "back": "/p/trees/staged"})
    assert "Changing Quiz Mode" in r.text and "<span class='badge running'>Changing</span>" in r.text
    assert "name=action value='staged-change'" not in r.text  # nothing to change till its preview's back
    asyncio.run(golem.finish())

    site = "trees.unlaunched.dev"
    html = app.get(f"/widget/{site}").text  # the live site: a request is a new change
    assert "Change this one" not in html and "<button class=primary>Ask golem</button>" in html
    app.cookies.set("golem-trees", f"s{job.id}", domain="golem.unlaunched.dev")
    html = app.get(f"/widget/{site}").text  # its preview: a request can change it
    assert f"<button class=primary name=change value={job.id}>Change this one</button><button>New change</button>" in html
    pointed = {"page": {"url": f"https://{site}/quiz", "title": "Quiz", "width": 390, "height": 844},
               "elements": [{"selector": "main > button.start", "tag": "button", "text": "Start", "html": "<button class=start>Start</button>"}]}
    r = app.post(f"/widget/{site}/ask", data={"text": "this should be blue", "change": job.id, "pointed": json.dumps(pointed)}, follow_redirects=False)
    assert r.headers["location"] == f"/widget/{site}?msg=Changing%20Quiz%20Mode%3A%20you%27ll%20see%20it%20again%20once%20its%20preview%27s%20built.&asked={job.id}"
    note = golem.store.pending_notes(job.id, node_id="change")[-1][1]
    assert note.startswith("this should be blue\n\nThey asked it from golem's widget") and "main > button.start" in note
    assert "not on your branch" not in note  # what it showed is this change's own branch
    assert next(s for s in golem.store.steps(job.id)[::-1] if s.kind == "promote").summary == "You asked for a change: “this should be blue”"
    assert golem.store.messages("trees")[-1].text == "this should be blue\n\n(Asked on the page /quiz of the site, pointing at the button “Start”.)"
    asyncio.run(golem.finish())
    app.cookies.set("golem-trees", "s999", domain="golem.unlaunched.dev")  # showing something else by now
    r = app.post(f"/widget/{site}/ask", data={"text": "and red", "change": job.id}, follow_redirects=False)
    assert "isn%27t%20what%20this%20site%20shows%20you" in r.headers["location"]
