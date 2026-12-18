"""The web app: what anyone sees, signing in, and the changes the Architect can make there."""

from __future__ import annotations

import asyncio
import gzip
import json
import re
import zlib
from dataclasses import replace
from markupsafe import escape
from pathlib import Path
from urllib.parse import quote, unquote

import pytest
from starlette.testclient import TestClient

from golem import pages, plan, pwa, web
from golem.control import Control
from golem.events import Events
from golem.live import LiveRuns, view
from golem.scheduler import Outcome
from golem.web import COOKIE, Auth, create_app

SECRET = "ghp_supersecrettokenvalue"
# GitHub tokens by shape: an installation's, classic and newer (with `_`, `-` and dot-joined parts), and a user's.
TOKEN_SHAPES = [
    "ghs_" + "a1B2" * 9,
    "ghs_123456_" + "eyJhbGciOiJSUzI1NiJ9" + "." + "eyJpc3MiOiIxMjM0NTYifQ" + "." + "sig-Na_ture0123456789",
    "ghu_" + "Z9" * 20,
    "ghp_" + "A" * 36,
]


@pytest.fixture
def page(golem, monkeypatch):
    monkeypatch.setenv("GH_TOKEN", SECRET)
    golem.store.add_project("trees", "Trees <b>", "Flashcards")
    job = golem.store.add_job("trees", "new", "a flashcard game", "standard")
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler), base_url="https://golem.unlaunched.dev")
    client.job = job
    return client


def sign_in(client) -> None:
    r = client.post("/login", data={"password": "pw", "back": "/"}, follow_redirects=False)
    assert r.status_code == 303 and COOKIE in r.cookies


def act(client, **form):
    r = client.post("/act", data={"back": "/", **form}, follow_redirects=False)
    assert r.status_code == 303
    return r.headers["location"]


def start(golem, job, at: str):
    """Start the job and walk it, each step done as it comes, as far as the step labelled `at`."""
    golem.scheduler.ensure_steps(job)
    for _ in range(200):
        s = plan.current(golem.store.steps(job.id))
        if s is None or plan.label(s) == at:
            break
        closed = {"state": "done", "summary": f"{s.name} done", "started_at": "2026-10-23T10:00:00+00:00", "ended_at": "2026-10-23T10:05:00+00:00"}
        golem.scheduler.walk_on(golem.store.job(job.id), s, Outcome("done", f"{s.name} done"), closed)
    return golem.store.steps(job.id)


def by_name(golem, job, name):
    """A step of the job by name: written already, or still to come (plan.planned, id 0)."""
    return next(s for s in plan.planned(golem.settings, golem.store, golem.store.job(job.id)) if s.name == name)


def at(s) -> dict:
    """The form fields that say which step: its id, or its position if it's still to come."""
    return {"step": s.id} if s.id else {"position": s.position}


def sheet_of(job, s) -> str:
    return f"/steps/{s.id}?part=sheet" if s.id else f"/jobs/{job.id}/planned/{s.position}?part=sheet"


def test_anyone_sees_what_is_under_way(golem, page):
    assert page.get("/healthz").json() == {"ok": True, "harness": "claude"}
    html = page.get("/").text  # Now: every job, by where it is, drawn by its route
    assert "Up next" in html and "Trees &lt;b&gt;" in html and "a flashcard game" in html and "Web app" in html
    assert "class='route small'" in html and "class='rc todo'" in html and " more</a>" in html  # the next few blocks, then how many more
    assert "Sign in" in html and "/act" not in html  # no controls signed out
    assert page.get("/?part=lanes").text.startswith("<section class='card signin-card'>")  # what the page refreshes with

    html = page.get("/p/trees").text  # its jobs, and the one it opens on
    assert "https://trees.unlaunched.dev/" in html and ">Queued</span>" in html and "Next up: plan it, starting <time" in html
    assert "data-focus='list'" in html and "<h2>Trees &lt;b&gt;</h2>" not in html  # a phone shows the list; the name's escaped
    # Its steps as the blocks of its workflow, in order: each container (Ship) one row.
    names = ["set up", "spec", "lay down the kit", "scaffold", "Ship", "mvp", "your check-in", "design", "guide", "apply", "buildout", "review", "docs"]
    rows = html[html.index("class=route-list") :]
    assert rows.count("<li class='rl todo") == 17 and [rows.index(f"<b>{n}</b>") for n in names] == sorted(rows.index(f"<b>{n}</b>") for n in names)
    assert "href='/jobs/1/planned/2'" in html  # each opens its sheet, by position until the job starts
    assert "Sign in (Settings) to see what golem and you said about this job." in html and "/act" not in html
    assert "class='card ask-form'" not in html  # signed out: no asking


def test_the_running_step_shows_its_live_tail_without_secrets(golem, page):
    job = page.job
    steps = start(golem, job, "spec")
    spec = plan.current(steps)
    golem.store.update_step(spec.id, state="running", started_at="2026-10-23T10:00:00+00:00")
    golem.store.update_job(job.id, state="running")
    log = golem.settings.job_logs(job.id) / "001-spec.jsonl.gz"
    log.parent.mkdir(parents=True)
    events = [
        {"type": "assistant", "timestamp": "2026-10-23T10:01:00Z", "message": {"content": [{"type": "text", "text": "Reading the brief."}]}},
        {"type": "assistant", "timestamp": "2026-10-23T10:02:00Z", "message": {"content": [
            {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": f"curl -H 'token {SECRET}' x", "description": "Check the API"}}]}},
        {"type": "user", "timestamp": "2026-10-23T10:03:00Z", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": f"echo {SECRET}"}]}},
        {"type": "assistant", "timestamp": "2026-10-23T10:04:00Z", "message": {"content": [
            {"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "npx playwright test", "description": "Run the e2e tests"}}]}},
    ]  # fmt: skip
    with gzip.open(log, "wt") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)
    golem.store.start_run(job.id, "spec", "opus/high", str(log), spec.id)
    golem.store.db.execute("UPDATE runs SET started_at = '2026-10-23T10:00:00+00:00'")
    (golem.settings.job_logs(job.id) / "progress.txt").write_text("The brief makes sense.\n")

    html = page.get("/").text  # Now: what's running, and where
    assert "Running" in html and "Plan it: " in html and " so far" in html and "class='rc now'" in html
    html = page.get("/p/trees").text
    assert "<ul class=notes><li>The brief makes sense.</li></ul>" in html
    assert "1:00</time><span>💬 Reading the brief." in html
    assert "→ Bash Check the API" in html  # what it's doing, but not the command or its output
    assert "curl" not in html and SECRET not in html and "echo" not in html
    assert "<p class=glance>now: Bash Run the e2e tests for " in html and "npx" not in html  # at a glance, on its row (glance.py)
    assert "<p class=glance>tests " in html

    sign_in(page)
    html = page.get("/p/trees").text
    assert "→ Bash curl -H &#39;token •••&#39; x" in html and "← echo •••" in html  # in full, secrets masked
    assert SECRET not in html
    assert "<p class=glance>now: npx playwright test for " in html
    assert "<p class=glance>now: npx playwright test for " in page.get(sheet_of(job, spec)).text  # and on its sheet


def test_a_job_goes_by_its_title_and_its_page_keeps_the_request(golem, page):
    golem.store.update_job(page.job.id, state="done")
    words = "I'd like you to redo the library page\nso it's a grid of covers"
    job = golem.store.add_job("trees", "change", words, "feature", title="Library View Redesign")

    home = page.get("/").text
    assert "Library View Redesign" in home and "I&#39;d like you to" not in home
    html = page.get(f"/jobs/{job.id}").text  # its project's page, open on it
    assert "<h2>Library View Redesign</h2>" in html and "data-focus='job'" in html
    assert f"<h2>The request</h2><p class=asked>{escape(words)}</p>" in html  # in full, where it came from

    untitled = golem.store.add_job("trees", "change", "make the cards flip faster please\nand bigger", "feature")
    assert plan.title(untitled) == "make the cards flip faster please"  # no model: the request's first line


def test_signing_in(golem, page):
    r = page.post("/login", data={"password": "nope"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/?msg=Wrong%20password." and COOKIE not in r.cookies
    sign_in(page)
    html = page.get("/settings").text
    assert "Sign out" in html and "Pause all" in html and "Move to back of queue" in page.get(f"/p/trees/jobs/{page.job.id}").text
    cookie = page.cookies[COOKIE]
    page.post("/logout", follow_redirects=False)
    assert "signin-card" in page.get("/").text and "signin-card" in page.get("/settings").text
    assert "Sign%20in" in page.get("/p/trees/settings", follow_redirects=False).headers["location"]
    # A changed password signs everyone out.
    page.cookies.set(COOKIE, cookie, domain="golem.unlaunched.dev")
    assert "Sign out" in page.get("/settings").text
    assert not Auth(replace(golem.settings, web_password="new"), golem.store).valid(cookie)


def test_tokens_expire_and_guessing_is_slowed():
    class Store(dict):
        get = dict.get

        def put(self, k, v):
            self[k] = v

    now = [1000.0]

    class S:
        web_password = "pw"

    auth = Auth(S(), Store(), clock=lambda: now[0])
    token = auth.token()
    assert auth.valid(token) and not auth.valid(token + "0") and not auth.valid("123.abc") and not auth.valid(None)
    now[0] += 24 * 3600 + 1
    assert not auth.valid(token)
    for _ in range(web.MAX_FAILURES):
        assert auth.check_password("guess") is False
    assert auth.check_password("pw") is None  # even the right one, for a while
    now[0] += web.FAILURE_WINDOW + 1
    assert auth.check_password("pw") is True


def test_changes_need_signing_in_and_this_site(golem, page):
    start(golem, page.job, "spec")
    review = by_name(golem, page.job, "review")
    assert "Sign%20in%20first" in act(page, action="skip", job=page.job.id, **at(review))
    sign_in(page)
    r = page.post("/act", data={"action": "skip", "job": page.job.id, **at(review)}, headers={"origin": "https://evil.example"}, follow_redirects=False)
    assert "Sign%20in%20first" in r.headers["location"]
    assert by_name(golem, page.job, "review").state == "pending"
    assert act(page, action="skip", job=page.job.id, **at(review), back="https://evil.example/").startswith("/?msg=")


def test_skipping_only_optional_steps_that_have_not_started(golem, page):
    sign_in(page)
    job = page.job
    start(golem, job, "buildout")
    review, buildout = by_name(golem, job, "review"), by_name(golem, job, "buildout")
    assert page.get(f"/jobs/{job.id}").text.count(">Skip</button>") == 2  # review and docs; not buildout or shipping
    assert ">Skip</button>" in page.get(sheet_of(job, review)).text
    assert ">Skip</button>" not in page.get(sheet_of(job, buildout)).text
    assert "Skipped%20review." in act(page, action="skip", job=job.id, **at(review))
    assert by_name(golem, job, "review").state == "skipped"
    assert golem.chat.texts(job.slug)[-1] == "Skipped review."  # the Activity says where; no "from the status page" (U33)
    assert "can%27t%20be%20skipped" in act(page, action="skip", job=job.id, **at(buildout))
    deploy = [s for s in plan.planned(golem.settings, golem.store, golem.store.job(job.id)) if s.kind == "deploy"][-1]
    assert "can%27t%20be%20skipped" in act(page, action="skip", job=job.id, **at(deploy))
    assert "Undo skip" in page.get(sheet_of(job, review)).text
    assert "Put%20review%20back." in act(page, action="restore", job=job.id, **at(review))
    assert by_name(golem, job, "review").state == "pending"


def test_skipped_steps_are_passed_over(golem):
    async def go():
        from test_flow import new_project, verdict

        room = await new_project(golem, [verdict("done")] * 6)
        await golem.until("your check-in")
        job = golem.store.jobs()[0]
        control = Control(golem.store, golem.scheduler)
        review = by_name(golem, job, "review")
        await control.skip(job.id, review.id, review.position)
        assert golem.chat.texts(room)[-1] == "Skipped review."
        checkin = by_name(golem, job, "checkin")
        await control.skip(job.id, checkin.id, checkin.position)
        design = by_name(golem, job, "design")
        await control.skip(job.id, design.id, design.position)  # and with it the guide and restyle
        golem.workspace.has_work = False  # as in git: nothing new on the branch after the skipped pass
        await golem.until("buildout")
        deploys = [s for s in golem.store.steps(job.id) if s.kind == "deploy"]
        assert [s.state for s in deploys[:3]] == ["done", "done", "skipped"] and deploys[2].summary.endswith("is live already.")
        assert len(golem.deployer.deploys) == 2  # not the same commit again
        golem.workspace.has_work = True
        await golem.finish()
        assert [c.label for c in golem.harness.calls[1:]] == ["spec", "scaffold", "mvp", "buildout", "docs"]
        assert golem.store.job(job.id).state == "done"
        assert [plan.label(s) for s in golem.store.steps(job.id)][-2:] == ["deploy", "done"]

    asyncio.run(go())


def test_approving_the_checkin_carries_on_and_it_isnt_a_skip(golem):
    from golem.control import ControlError

    async def go():
        from test_flow import new_project, verdict

        room = await new_project(golem, [verdict("done")] * 3)
        await golem.finish()
        job = golem.store.jobs()[0]
        assert job.state == "waiting"
        checkin = plan.current(golem.store.steps(job.id))
        control = Control(golem.store, golem.scheduler)
        with pytest.raises(ControlError):  # waiting on the Architect, it's answered, not skipped
            await control.skip(job.id, checkin.id)
        assert await control.approve(job.id, checkin.id) == "Approved."
        assert golem.store.job(job.id).state == "queued"
        assert (golem.store.step(checkin.id).state, golem.store.step(checkin.id).summary) == ("done", "Approved.")
        assert golem.chat.texts(room)[-1] == "Approved: it looks good."
        with pytest.raises(ControlError):
            await control.approve(job.id, checkin.id)  # answered already
        await golem.step()
        assert golem.harness.calls[-1].label == "design"  # the design pass comes next, then the buildout

    asyncio.run(go())


def options_up(golem) -> str:
    """A change that asked for options, shown and waiting for the Architect's pick. Returns its room."""
    from test_flow import by_label, idle_project, three_styles

    async def go():
        room = await idle_project(golem)
        golem.harness.script = by_label({"options": [three_styles]})
        await golem.ask(room, "a chibi hero", workflow="options")
        await golem.until("your pick")
        await golem.step()
        return room

    return asyncio.run(go())


def test_options_show_side_by_side_and_can_be_picked(golem):
    room = options_up(golem)
    job = golem.store.active_job("tree-cards")
    made, choose = by_name(golem, job, "options"), plan.current(golem.store.steps(job.id))
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler), base_url="https://golem.unlaunched.dev")
    html = client.get("/").text
    assert "Needs you" in html
    assert f"<img src='/jobs/{job.id}/options/{made.id}-b-1.png'" in html and "Pastel" in html  # on Home, to pick from
    assert "Pick B" not in html  # signed out
    assert "Waiting for your pick." in client.get("/p/tree-cards").text
    image = client.get(f"/jobs/{job.id}/options/{made.id}-b-1.png")
    assert image.content.startswith(b"\x89PNG")
    assert (image.headers["content-type"], image.headers["x-content-type-options"]) == ("image/png", "nosniff")
    for bad in (f"{made.id}-b-9.png", "golem.db", "..%2F..%2Fgolem.db"):
        assert client.get(f"/jobs/{job.id}/options/{bad}").status_code == 404
    sheet = client.get(f"/steps/{choose.id}?part=sheet").text
    assert "The options" in sheet and "Ink outline" in sheet and f"docs/options/job-{job.id}/c/" in sheet
    assert "Its options" in client.get(f"/steps/{made.id}?part=sheet").text

    sign_in(client)
    assert "Pick B" in client.get("/").text and "Pick C" in client.get(f"/steps/{choose.id}?part=sheet").text
    assert "Pick A" in client.get("/p/tree-cards").text and "Let it pick" in client.get("/").text
    assert "Picking the job back up" in unquote(act(client, action="note", job=job.id, value="B"))
    assert golem.store.job(job.id).state == "queued"
    said = golem.store.messages(room)[-1]
    assert (said.who, said.text) == ("architect", "B")


def test_a_design_doc_is_served_in_a_sandbox(golem, page):
    from golem import options

    folder = options.folder(golem.settings, page.job.id)
    folder.mkdir(parents=True)
    (folder / "12-doc.html").write_text("<!doctype html><title>Directions</title><section class=page>A · Field guide</section>")
    (folder / "12-p-1.png").write_bytes(b"\x89PNG rest")
    doc = page.get(f"/jobs/{page.job.id}/options/12-doc.html")
    assert doc.status_code == 200 and "A · Field guide" in doc.text
    assert doc.headers["content-security-policy"] == web.DOC_POLICY and web.DOC_POLICY.startswith("sandbox; default-src 'none';")
    assert doc.headers["content-type"] == "text/html; charset=utf-8"
    assert (doc.headers["x-content-type-options"], doc.headers["referrer-policy"], doc.headers["cache-control"]) == (
        "nosniff", "no-referrer", "no-cache"
    )
    assert page.get(f"/jobs/{page.job.id}/options/12-p-1.png").headers["content-type"] == "image/png"  # a shared page
    for bad in ("13-doc.html", "12-doc.htm", "doc.html", "..%2F12-doc.html", "12-doc.html%00.png"):
        assert page.get(f"/jobs/{page.job.id}/options/{bad}").status_code == 404
    assert page.get(f"/jobs/{page.job.id + 1}/options/12-doc.html").status_code == 404  # another job's folder


def test_leaving_the_pick_to_golem_leaves_it_to_the_next_step(golem):
    room = options_up(golem)
    job = golem.store.active_job("tree-cards")
    choose = plan.current(golem.store.steps(job.id))

    async def go():
        await Control(golem.store, golem.scheduler).approve(job.id, choose.id)
        assert golem.store.job(job.id).state == "queued" and golem.store.step(choose.id).state == "done"
        assert golem.chat.texts(room)[-1] == "You left the pick to golem: the next step picks the strongest option."
        await golem.step()
        call = golem.harness.calls[-1]
        assert call.label == "change" and "If they didn't pick one" in call.prompt

    asyncio.run(go())


def test_a_design_round_shows_its_doc_pick_and_questions_and_can_go_with_the_pick(golem):
    from test_flow import design_up

    room, job = asyncio.run(design_up(golem, []))
    made, choose = by_name(golem, job, "design"), plan.current(golem.store.steps(job.id))
    client = TestClient(create_app(golem.settings, golem.store, golem.scheduler), base_url="https://golem.unlaunched.dev")
    html = client.get("/").text
    assert "Three looks for Tree Cards." in html and "Field guide" in html
    assert f"<a class=button href='/jobs/{job.id}/options/{made.id}-doc.html' target=_blank rel=noopener>Open the doc ↗</a>" in html
    assert f"<img src='/jobs/{job.id}/options/{made.id}-p-1.png'" in html
    assert "<b>My pick:</b> A, with the Fraunces wordmark and the Leaf icon." in html
    assert "<ol class=questions><li>Wordmark: Fraunces or Oxanium?</li><li>Icon: Leaf or Acorn?</li></ol>" in html
    sheet = client.get(f"/steps/{choose.id}?part=sheet").text
    assert "The directions" in sheet and "Open the doc ↗" in sheet and "Its directions" in client.get(f"/steps/{made.id}?part=sheet").text

    sign_in(client)
    html = client.get("/").text
    assert "Go with your pick" in html and "Pick C" in html and "ask for another round" in html

    async def go():
        await Control(golem.store, golem.scheduler).approve(job.id, choose.id)
        assert golem.chat.texts(room)[-1] == "You went with golem's pick: A, with the Fraunces wordmark and the Leaf icon."
        await golem.step()
        call = golem.harness.calls[-1]
        assert call.label == "guide" and "go with the round's" in " ".join(call.prompt.split())

    asyncio.run(go())


def test_queue_order_settings_notes_pause_and_stop(golem, page):
    sign_in(page)
    golem.store.add_project("birds", "Birds", "s")
    birds = golem.store.add_job("birds", "new", "birds", "standard")
    trees = page.job
    html = page.get("/").text
    assert html.index("href='/p/trees'") < html.index("href='/p/birds'")  # up next, in the queue's order
    # its place in the queue across projects is changed on the job, and only there (docs/ux decisions U12, U38)
    assert ">Move to front of queue</button>" not in page.get(f"/p/trees/jobs/{trees.id}").text  # next already
    assert ">Move to front of queue</button>" in page.get(f"/p/birds/jobs/{birds.id}").text
    assert "queue" not in page.get("/p/birds/settings").text.split("<main")[1] and "next</button>" not in page.get(f"/jobs/{birds.id}/planned/2?part=sheet").text
    act(page, action="move", job=birds.id, value="first")
    assert golem.store.next_job(at="9999").id == birds.id
    html = page.get("/").text
    assert html.index("href='/p/birds'") < html.index("href='/p/trees'")
    act(page, action="move", job=birds.id, value="last")
    assert golem.store.next_job(at="9999").id == trees.id

    act(page, action="setting", slug="trees", name="mode", value="opencode-free")
    assert golem.store.project("trees").mode == "opencode-free"
    assert "no%20setting%20model" in act(page, action="setting", slug="trees", name="model", value="sonnet")  # its mode says
    act(page, action="setting", slug="trees", name="mode", value="")
    assert golem.store.project("trees").mode == ""  # back to golem's default

    golem.store.update_job(trees.id, state="waiting")
    assert "Picking%20the%20job%20back%20up" in act(page, action="note", job=trees.id, value="use oak first")
    assert golem.store.job(trees.id).state == "queued" and golem.store.pending_notes(trees.id)[-1][1] == "use oak first"

    act(page, action="pause", slug="trees")
    assert golem.store.project("trees").paused and "Resume project" in page.get("/p/trees/settings").text
    assert "Paused: nothing starts" in page.get("/p/trees").text
    act(page, action="resume", slug="trees")
    act(page, action="pause-all")
    assert golem.scheduler.paused and "Work is paused" in page.get("/").text
    act(page, action="resume-all")
    act(page, action="kill", job=birds.id)
    assert golem.store.job(birds.id).state == "killed"
    assert "That%20job%20has%20finished." in act(page, action="kill", job=birds.id)


def test_job_page(golem, page):
    start(golem, page.job, "mvp")
    r = page.get(f"/jobs/{page.job.id}", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == f"/p/trees/jobs/{page.job.id}"  # where a job's page is now
    html = page.get(f"/p/trees/jobs/{page.job.id}").text
    assert html.count("<li class='rl done") == 5 and "<li class='rl next'>" in html and "The request" in html  # set up, spec, kit, scaffold, Ship; mvp
    assert page.get("/jobs/99").status_code == 404 and page.get("/p/trees/jobs/99").status_code == 404
    golem.store.add_project("birds", "Birds", "")
    assert page.get(f"/p/birds/jobs/{page.job.id}").status_code == 404  # another project's job
    assert page.get("/steps/999").status_code == 404 and page.get("/jobs/1/planned/99").status_code == 404


def test_a_stopped_job_and_the_step_it_was_on_are_red_not_under_way(golem, page):
    sign_in(page)
    job = page.job
    start(golem, job, "mvp")
    golem.scheduler.prepare(golem.store.job(job.id))  # mvp under way
    assert "<li class='rl now' data-live>" in page.get(f"/p/trees/jobs/{job.id}").text
    act(page, action="kill", job=job.id)
    mvp = by_name(golem, job, "mvp")
    assert mvp.state == "stopped" and mvp.ended_at  # its time stops counting
    html = page.get(f"/p/trees/jobs/{job.id}").text
    assert "<span class='badge trouble'>Stopped</span>" in html and "<li class='rl stopped'>" in html
    assert "<li class='rl now'" not in html and "<li class='rl next'>" not in html
    assert "<li class='rc stopped'>" in page.get("/p/trees").text  # in the list of jobs too
    assert "<span class='badge trouble'>Stopped</span>" in page.get("/p/trees/jobs").text  # and on All jobs
    sheet = page.get(sheet_of(job, mvp)).text
    assert "<span class='badge trouble'>■ stopped</span>" in sheet and "So far" not in sheet


def test_the_architect_asks_for_a_report_from_a_stopped_steps_sheet(golem, page):
    from golem import stepreport

    job = page.job
    start(golem, job, "mvp")
    golem.scheduler.prepare(golem.store.job(job.id))
    golem.scheduler.kill(job.id)
    mvp, spec = by_name(golem, job, "mvp"), by_name(golem, job, "spec")
    assert "Create a report" not in page.get(sheet_of(job, mvp)).text  # signed out: nothing to ask
    sign_in(page)
    assert "Create a report" in page.get(sheet_of(job, mvp)).text and "Create a report" not in page.get(sheet_of(job, spec)).text  # spec was done
    said = unquote(act(page, action="report-step", job=job.id, step=mvp.id, value="It hung for an hour."))
    assert "An agent's reading the step's logs" in said
    assert stepreport.said_of(golem.store.jobs_from("report")[-1]) == "It hung for an hour."
    sheet = page.get(sheet_of(job, mvp)).text
    assert "An agent's writing a report on this step" in sheet and "Create a report" not in sheet
    assert "being%20written%20already" in act(page, action="report-step", job=job.id, step=mvp.id)
    assert page.get("/").status_code == 200 and page.get("/reports").status_code == 200  # with it queued

    golem.store.update_job(golem.store.jobs_from("report")[-1].id, state="done")
    filed = golem.store.add_report("environment", "blocked", "pkill hung", source="architect", job_id=job.id, step_id=mvp.id, slug="trees")
    assert f"report #{filed.id}</a>" in page.get(sheet_of(job, mvp)).text


def test_a_step_before_it_starts_can_get_its_own_model_effort_and_context(golem, page):
    sign_in(page)
    job = page.job
    assert golem.store.steps(job.id) == []  # not started: its steps are planned, not stored
    html = page.get(f"/jobs/{job.id}/planned/2?part=sheet").text  # spec
    assert "Runs on</dt><dd>opus/xhigh" in html and "default: opus" in html  # Claude power's spec
    act(page, action="step-setting", job=job.id, position=2, name="model", value="haiku")
    spec = by_name(golem, job, "spec")  # still to come: its block keeps the setting
    assert spec.model == "haiku" and golem.store.steps(job.id) == []
    act(page, action="step-setting", job=job.id, **at(spec), name="effort", value="low")
    html = page.get(sheet_of(job, spec)).text
    assert "haiku/low" in html and "(from this step)" in html
    assert "spec%20gets%20that" in act(page, action="note", job=job.id, **at(spec), value="keep it to one page")
    assert "keep it to one page" in page.get(sheet_of(job, spec)).text
    assert golem.store.pending_notes(job.id) == []  # not for whichever step is next
    act(page, action="step-setting", job=job.id, **at(spec), name="model", value="")
    assert by_name(golem, job, "spec").model is None

    start(golem, job, "spec")  # written once the job gets there, with what was set for it
    spec = by_name(golem, job, "spec")
    assert (spec.id, spec.effort) != (0, None) and spec.effort == "low"
    golem.store.update_step(spec.id, started_at="2026-10-23T10:00:00+00:00")
    assert "haven%27t%20started" in act(page, action="step-setting", job=job.id, step=spec.id, name="model", value="opus")
    assert "has%20started" in act(page, action="note", job=job.id, step=spec.id, value="too late")


def test_step_context_and_settings_reach_only_that_step(golem):
    async def go():
        from test_flow import new_project, verdict

        await new_project(golem, [verdict("done")] * 4)
        job = golem.store.jobs()[0]
        control = Control(golem.store, golem.scheduler)
        golem.scheduler.ensure_steps(job)
        scaffold = by_name(golem, job, "scaffold")
        await control.note(job.id, "use plain CSS", scaffold.id, scaffold.position)
        await control.step_setting(job.id, scaffold.id, scaffold.position, "model", "sonnet")
        spec = by_name(golem, job, "spec")
        await control.step_setting(job.id, spec.id, spec.position, "effort", "low")
        await golem.until("PR")
        spec_call, scaffold_call = golem.harness.calls[-2:]
        assert (spec_call.model, spec_call.effort) == ("opus", "low") and "use plain CSS" not in spec_call.prompt
        assert (scaffold_call.model, scaffold_call.effort) == ("sonnet", "medium") and "use plain CSS" in scaffold_call.prompt
        assert [r["model"] for r in golem.store.runs(job.id)] == ["opus/low", "sonnet/medium"]

    asyncio.run(go())


def test_insights_and_modes_in_settings(golem, page):
    from test_insights import usual

    job = page.job
    start(golem, job, "mvp")  # under way: not counted
    for i in range(3):  # three changes whose reviews changed nothing
        usual(golem.store, t=100 * i, review=(6, 0))
    html = page.get("/insights?days=all").text
    assert "Time to live" in html and "<b>3 of 3 reviews changed nothing</b>" in html and "<b>$4.80</b> on these changes" in html
    assert "<h2>Tests in agent steps</h2>" in html and "CI failed, then a fix: 0 of 3 changes" in html
    assert "report-insight" not in html  # signed out: the numbers, but no reporting
    assert "golem hasn't finished a change in this window yet." in page.get("/insights?days=7").text  # those were a while ago

    html = page.get("/settings/modes").text  # golem's modes, on Settings' Modes tab, each a row to its page
    assert "<h2>Modes</h2>" in html and "<a href='/settings/modes/claude-power'><b>Claude power</b></a> <span class=badge>default</span>" in html
    assert "<span class=sub>OpenCode · OpenCode on whichever" in html and "default-mode" not in html  # signed out
    assert "<a href='/settings/modes' class=on aria-current=page>Modes</a>" in html  # the Settings tabs
    html = page.get("/settings/modes/opencode-free").text  # a mode's page: what it's made of
    assert "<h2>Models: OpenCode free</h2>" in html and "<span class=label>Every other step</span>" in html and "<code>free</code>" in html
    assert "<h2>Prompts: golem&#39;s own</h2><div class=rows><p class=sub>golem's own texts, nothing changed.</p>" in html
    assert "<span class=label>Runs on</span><span class=control>OpenCode</span>" in html and "Make default" not in html  # signed out
    assert page.get("/settings/modes/nope").status_code == 404

    sign_in(page)
    docs = by_name(golem, job, "docs")
    assert "sonnet/medium" in page.get(sheet_of(job, docs)).text  # Claude power's docs
    assert "OpenCode%20free%20mode" in act(page, action="default-mode", value="opencode-free")
    assert golem.store.get("default_mode") == "opencode-free"
    html = page.get("/settings/modes").text
    assert "<option value='opencode-free' selected>OpenCode free</option>" in html and "<b>OpenCode free</b></a> <span class=badge>default</span>" in html
    assert "Make default" in page.get("/settings/modes/claude-power").text and "Make default" not in page.get("/settings/modes/opencode-free").text
    assert "no%20mode%20called%20nope" in act(page, action="default-mode", value="nope")
    assert "Claude%20power%20mode" in act(page, action="default-mode", value="")

    # Signed in, each suggestion can go to golem's triage as a report.
    assert "<input type=hidden name=value value='all:reviews'>" in page.get("/insights?days=all").text
    went = act(page, action="report-insight", value="all:reviews", back="/insights?days=all#fix-next")
    assert went.startswith("/insights?days=all&msg=Reported%20for%20golem") and went.endswith("#fix-next")
    filed = golem.store.reports()[0]
    assert (filed.source, filed.kind, filed.impact, filed.fingerprint) == ("architect", "friction", "costly", "insights:reviews")
    assert filed.summary == "Insights: 3 of 3 reviews changed nothing, up to ~6m a change"
    assert filed.detail.startswith("From Insights' Fix next, over all time: 3 changes, a typical one taking 24m")
    assert "Lever: Workflow (its stages, care and turn caps (workflows/ in golem's repo))." in filed.detail
    assert "Jobs that show it most: #2 (trees: A change), #3 (trees: A change), #4 (trees: A change)." in filed.detail
    assert f"Reported for triage (#{filed.id})" in page.get("/insights?days=all").text
    assert "You%20reported%20that%20already" in act(page, action="report-insight", value="all:reviews")
    assert "isn%27t%20on%20Insights" in act(page, action="report-insight", value="7:reviews")  # not in that window


def test_proposals_how_often_and_thumbs_up_or_down(golem, page):
    golem.store.update_job(page.job.id, state="done")
    looked = golem.store.add_job("trees", "change", "Look at its features for things to propose", "proposals")
    golem.store.update_job(looked.id, state="done")
    card = {"gain": "Works on hikes.", "changes": ["Opens offline", "Says when it's <stale>"], "saw": "No service worker.",
            "tradeoff": "", "size": "medium", "plan": "Cache it.\nTest it."}
    offline, bigger = golem.store.add_proposals("trees", looked.id, "features", [
        ("Offline <mode>", "Works on hikes.", card),
        ("Bigger cards", "Fill the screen.\n\nWhy: small."),  # from before cards: only its body
    ])  # fmt: skip
    assert "golem proposes" not in page.get("/p/trees").text  # signed out: not shown
    sign_in(page)
    html = page.get("/p/trees").text  # the Jobs tab: a line to the Proposals tab, which counts them
    assert "<a href='/p/trees/proposals'><b>golem proposes 2 ›</b></a> <span class=muted>Offline &lt;mode&gt;, Bigger cards</span>" in html
    assert "Proposals <b class=tab-count aria-label='2 waiting'>2</b></a>" in html and "Fill the screen." not in html
    html = page.get("/p/trees/proposals").text
    assert "golem proposes" in html and "Offline &lt;mode&gt;" in html and "Fill the screen.<br><br>Why: small." in html
    assert "<p class=chips><span class=chip>features</span><span class=chip>medium</span></p><p class=gain>Works on hikes.</p>" in html
    assert "<ul class=changes><li>Opens offline</li><li>Says when it&#39;s &lt;stale&gt;</li></ul>" in html
    assert "<p class=fact><b>Seen</b> No service worker.</p>" in html and "Trade-off" not in html  # none worth saying
    assert "<summary>How it'd be built</summary><p>Cache it.<br>Test it.</p></details>" in html
    assert html.index("Offline &lt;mode&gt;") < html.index("Bigger cards")  # oldest first
    assert html.count("name=value value=accept") == 2 and "name=proposal value='1'" in html
    assert html.count("name=value value=dismiss class='quiet dismiss'") == 2 and "title='Hide it without feedback'" in html

    assert "Thumbs%20up%20or%20down" in act(page, action="proposal", proposal=offline.id, value="maybe")
    assert "golem%20takes%20that%20into%20account" in act(page, action="proposal", proposal=offline.id, value="reject", reason="always online")
    assert golem.store.proposal(offline.id).state == "rejected"
    assert "decided%20already" in act(page, action="proposal", proposal=offline.id, value="accept")
    location = act(page, action="proposal", proposal=bigger.id, value="accept")
    built = golem.store.active_job("trees")
    assert f"job%20{built.id}%20builds%20it" in location and built.request.startswith("Bigger cards\n\nFill the screen.")
    assert "golem proposes" not in page.get("/p/trees").text  # nothing left to decide

    html = page.get("/p/trees/proposals").text
    assert "<h2>Settings</h2>" in html and "<option value='' selected>off</option>" in html
    assert "Nothing waiting on you. Proposals are off." in html and "class=tab-count" not in html
    assert "<h2>Settings</h2>" not in page.get("/p/trees/settings").text  # the feature's settings are on its tab

    again = golem.store.add_job("trees", "change", "Look at its polish for things to propose", "proposals")
    golem.store.update_job(again.id, state="done")
    [unused] = golem.store.add_proposals("trees", again.id, "polish", [("Sounds", "Clicks.")])
    location = act(page, action="proposal", proposal=unused.id, value="dismiss", reason="ignored")
    assert "Dismissed%20%E2%80%9CSounds%E2%80%9D" in location and golem.store.proposal(unused.id).reason == ""
    assert "Sounds" not in page.get("/p/trees/proposals").text  # not among what the Architect decided: they said nothing
    assert "👎 Offline &lt;mode&gt;<span class=sub>“always online”</span>" in html
    assert f"👍 Bigger cards <a href='/p/trees/jobs/{built.id}'>job #{built.id}</a>" in html  # the job's own address
    location = act(page, action="setting", slug="trees", name="proposals", value="hourly", back="/p/trees/proposals")
    assert location.startswith("/p/trees/proposals?msg=")
    assert golem.store.project("trees").proposals == "hourly" and "<option selected>hourly</option>" in page.get("/p/trees/proposals").text
    assert "golem looks hourly." in page.get("/p/trees/proposals").text
    assert golem.store.messages("trees")[-1].text != "Proposals hourly, when there's nothing else to do, from the status page."  # the flash says it
    assert "can%27t%20be%20yearly" in act(page, action="setting", slug="trees", name="proposals", value="yearly")
    assert "<option selected>5</option>" in page.get("/p/trees/proposals").text  # waiting on the Architect at most: 5 unless they say
    act(page, action="setting", slug="trees", name="proposals_max", value="10")
    assert golem.store.project("trees").proposals_max == 10 and "<option selected>10</option>" in page.get("/p/trees/proposals").text
    assert "Pick%20how%20many" in act(page, action="setting", slug="trees", name="proposals_max", value="7")
    assert "Pick%20how%20many" in act(page, action="setting", slug="trees", name="proposals_max", value="")
    act(page, action="setting", slug="trees", name="proposals", value="")
    assert golem.store.project("trees").proposals == "off"


def test_kinds_of_proposal_are_all_on_until_the_architect_unticks_one(golem, page):
    from golem.proposals import LENSES

    sign_in(page)
    html = page.get("/p/trees/proposals").text
    assert html.count("name=value value=on checked") == len(LENSES)  # every kind, each ticked
    for x in LENSES:  # what each kind asks the worker to look at, word for word
        assert f"<b>{x.name.capitalize()}</b></label><span class=sub>{escape(x.focus)}</span>" in html

    assert "%3A%20no%20proposals%20about%20its%20features%20now." in act(page, action="proposal-kind", slug="trees", name="features")
    assert golem.store.project("trees").proposals_off == "features"
    act(page, action="proposal-kind", slug="trees", name="security")
    assert golem.store.project("trees").proposals_off == "features,security"  # in LENSES order
    html = page.get("/p/trees/proposals").text
    assert html.count("name=value value=on checked") == len(LENSES) - 2
    assert not [m for m in golem.store.messages("trees") if "proposals about" in m.text]  # the flash says it, and the settings show it
    act(page, action="proposal-kind", slug="trees", name="features", value="on")
    assert golem.store.project("trees").proposals_off == "security"

    assert "no%20kind%20of%20proposal%20called%20gameplay" in act(page, action="proposal-kind", slug="trees", name="gameplay")
    for x in LENSES[:-1]:
        act(page, action="proposal-kind", slug="trees", name=x.name)
    assert "Leave%20one%20kind%20on" in act(page, action="proposal-kind", slug="trees", name=LENSES[-1].name)
    assert golem.store.project("trees").proposals_off == ",".join(x.name for x in LENSES[:-1])


def test_how_many_changes_at_once_is_a_project_setting(golem, page):
    sign_in(page)
    html = page.get("/p/trees/settings").text
    assert "<h2>Work</h2>" in html and "<span class=label>Changes at once</span>" in html  # a row in its group (docs/ux U23)
    assert "<option selected>1</option>" in html and "<option>4</option>" in html
    assert [h for h in re.findall(r"<h2>([^<]+)</h2>", html.split("<main")[1].split("</main>")[0])] == [
        "Work", "Kit", "Widget", "Tag", "Name and address", "Delete"]  # and nothing else
    assert "up%20to%202%20changes%20at%20once" in act(page, action="setting", slug="trees", name="parallel_jobs", value="2")
    assert golem.store.project("trees").parallel_jobs == 2 and "<option selected>2</option>" in page.get("/p/trees/settings").text
    for bad in ("0", "5", "x", ""):
        assert "Pick%201%20to%204%20changes%20at%20once." in act(page, action="setting", slug="trees", name="parallel_jobs", value=bad)
    assert "one%20change%20at%20a%20time" in act(page, action="setting", slug="trees", name="parallel_jobs", value="1")


def test_a_project_with_two_changes_shows_each_and_who_waits_for_whom(golem, page):
    sign_in(page)
    golem.store.update_job(page.job.id, state="done")
    golem.store.update_project("trees", parallel_jobs=2)
    a = golem.store.add_job("trees", "change", "bigger cards", "feature", title="Bigger Cards")
    b = golem.store.add_job("trees", "change", "a round timer", "feature", title="Round Timer")
    for job in (a, b):
        start(golem, job, "change")
    building = next(s for s in golem.store.steps(a.id) if s.name == "change")
    golem.store.update_step(building.id, state="running", started_at="2026-10-23T10:10:00+00:00")
    golem.store.update_job(a.id, state="parked")  # between tries: it keeps its turn

    home = page.get("/").text
    assert "Bigger Cards" in home and "Round Timer" in home  # a lane each
    assert f"Waiting for job {a.id} to finish building, then make the change." in home
    talk = page.get("/p/trees").text  # each in the list, and it opens on the one ahead
    assert "Bigger Cards" in talk and "Round Timer" in talk and f"Waiting for job {a.id} to finish building" in talk
    assert "<h2>Bigger Cards</h2>" in talk
    for job in (a, b):  # each its own controls, on its own pane
        html = page.get(f"/p/trees/jobs/{job.id}").text
        assert f"<input type=hidden name=job value='{job.id}'><input type=hidden name=value value='last'>" in html and "Move to back of queue" in html
    assert "name=job value=" not in page.get("/p/trees/settings").text  # not in its settings



def test_changes_ready_to_ship_say_who_they_wait_for_and_who_ships_them(golem, page):
    from golem import shipments

    sign_in(page)
    golem.store.update_job(page.job.id, state="done")
    golem.store.update_project("trees", parallel_jobs=2)
    a = golem.store.add_job("trees", "change", "bigger cards", "feature", title="Bigger Cards")
    b = golem.store.add_job("trees", "change", "a round timer", "feature", title="Round Timer")
    start(golem, a, "review")
    start(golem, b, "lint")  # its work's done: it waits for A's, so they ship together
    home = page.get("/").text
    assert f"Waiting for job {a.id} so they ship together." in home and "Write the docs:" not in home  # not still writing them

    start(golem, a, "lint")
    shipments.form(golem.store, golem.store.job(a.id), plan.current(golem.store.steps(a.id)).id)
    home = page.get("/").text
    assert f"Shipping with job {a.id}." in home
    assert f"Stopped job {b.id}. Its work" not in act(page, action="kill", job=str(b.id))  # A hasn't merged it in yet


def test_how_many_workers_and_what_memory_each_has(golem, page, monkeypatch):
    monkeypatch.setattr(web.config, "memory_cap", lambda: 4 * 2**30)
    monkeypatch.setattr(web.config, "host_memory", lambda: 8 * 2**30)
    assert "id=workers" not in page.get("/settings").text  # signed out: nothing to change
    sign_in(page)
    html = page.get("/settings").text
    assert "<h2>Work</h2>" in html and "<span class=label>Parallel workers<small>" in html  # a row in the Work group (docs/ux U20)
    assert "<option selected>1</option>" in html and "<option>8</option>" in html
    assert "<small>Agent steps at once, across projects.</small>" in html and "tight" not in html

    assert "Up%20to%202%20steps%20at%20once" in act(page, action="workers", value="2")
    assert golem.scheduler.workers == 2 and golem.store.get("workers") == "2"
    html = page.get("/settings").text
    assert "<option selected>2</option>" in html and "tight" not in html
    act(page, action="workers", value="3")
    html = page.get("/settings").text
    assert ("<small>About 1.3 GB of memory each: tight for a build and a browser. This box has 8 GB in all. "
            "Raise GOLEM_MEM_LIMIT in golem&#39;s .env (then docker compose up -d), or run fewer.</small>") in html  # fmt: skip
    for bad in ("0", "9", "x", ""):
        assert "Pick%201%20to%208%20workers." in act(page, action="workers", value=bad)
    assert golem.scheduler.workers == 3
    assert "One%20step%20at%20a%20time." in act(page, action="workers", value="1")

    monkeypatch.setattr(web.config, "memory_cap", lambda: 1536 * 2**20)  # as on job 68's box: one worker alone was killed (F5)
    assert "<small>About 1.5 GB of memory each: tight for a build and a browser. This box has 8 GB in all." in page.get("/settings").text
    monkeypatch.setattr(web.config, "memory_cap", lambda: None)
    assert "tight" not in page.get("/settings").text
    assert "has killed" not in page.get("/settings").text  # none counted (outside a container)


def test_settings_say_how_many_processes_the_memory_cap_killed(golem, page, monkeypatch):
    """As on the box running jobs 55-73: runs dying at the cap, with nothing on the page to say so."""
    sign_in(page)
    monkeypatch.setattr(web.config, "memory_cap", lambda: 4 * 2**30)
    monkeypatch.setattr(web.config, "host_memory", lambda: None)  # a Mac's: no /proc
    monkeypatch.setattr(web.config, "oom_kills", lambda: 0)
    assert "has killed" not in page.get("/settings").text
    monkeypatch.setattr(web.config, "oom_kills", lambda: 230)
    assert ("<small>Agent steps at once, across projects. The memory cap (4 GB) has killed 230 processes since golem started. "
            "Raise GOLEM_MEM_LIMIT in golem&#39;s .env (then docker compose up -d), or run fewer.</small>") in page.get("/settings").text  # fmt: skip


def test_tags_in_settings_and_on_a_project(golem, page):
    html = page.get("/settings/tags").text  # Settings' Tags tab
    assert "id=tags" in html and "<b><span class=swatch></span>Game</b><span class=uses>0 projects</span>" in html and "tag-add" not in html  # signed out: a list
    sign_in(page)
    assert "Added%20the%20Dev%20Tool%20tag" in act(page, action="tag-add", value="  Dev   Tool ")
    assert [(t.name, t.color) for t in golem.store.tags()] == [("Game", 7), ("Dev Tool", 1)]  # a color no tag has
    assert "already" in act(page, action="tag-add", value="game")
    assert "A%20tag%20is" in act(page, action="tag-add", value="<b>")

    act(page, action="setting", slug="trees", name="tag", value="dev tool")
    assert golem.store.project("trees").tag == "Dev Tool"
    assert "<option selected>Dev Tool</option>" in page.get("/p/trees/settings").text
    assert "<b><span class=swatch></span>Dev Tool</b><span class=uses>1 project</span>" in page.get("/settings/tags").text
    assert "<a href=/settings/tags>The tags ›</a>" in page.get("/p/trees/settings").text

    assert "on%20its%20projects" in act(page, action="tag-rename", name="Dev Tool", value="Developer Tool")
    assert golem.store.project("trees").tag == "Developer Tool"
    assert "already" in act(page, action="tag-rename", name="Developer Tool", value="GAME")
    act(page, action="tag-color", name="Developer Tool", value="5")
    assert golem.store.tag("developer tool").color == 5
    assert "Pick%20one" in act(page, action="tag-color", name="Developer Tool", value="9")
    assert "1%20project%20has%20none" in act(page, action="tag-delete", name="Developer Tool")
    assert golem.store.project("trees").tag == "" and [t.name for t in golem.store.tags()] == ["Game"]
    assert "No%20tag%20called" in act(page, action="setting", slug="trees", name="tag", value="Nope")
    assert "no%20tag" in act(page, action="setting", slug="trees", name="tag", value="")


def test_public_view_keeps_what_it_is_doing_but_not_how():
    live = LiveRuns(env={"DEPLOYER_SECRET": "abcdefgh123", "HOME": "/home/golem"})
    lines = live.describe(
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "1", "name": "Read", "input": {"file_path": "src/a.ts"}},
                                                      {"type": "tool_use", "id": "2", "name": "Bash", "input": {"command": "echo abcdefgh123"}}]}},
        None,
    )  # fmt: skip
    assert [line.text for line in view(lines, signed_in=False)] == ["Read src/a.ts", "Bash"]
    assert [line.text for line in view(lines, signed_in=True)] == ["Read src/a.ts", "Bash echo •••"]


@pytest.mark.parametrize("token", TOKEN_SHAPES)
def test_the_live_tail_masks_a_github_token_no_variable_holds(token):
    """A token of the box's GitHub App is made when a step needs it, long after golem read its
    environment: only its shape gives it away."""
    live = LiveRuns(env={"HOME": "/home/golem"})
    lines = live.describe(
        {"type": "assistant", "message": {"content": [{"type": "text", "text": f"the token is {token}, it seems"},
                                                      {"type": "tool_use", "id": "1", "name": "Bash", "input": {"command": f"cat hosts.yml # {token}"}}]}},
        None,
    )  # fmt: skip
    assert [line.text for line in lines] == ["the token is •••, it seems", "Bash", "Bash cat hosts.yml # •••"]
    result = live.describe({"type": "user", "message": {"content": [{"type": "tool_result", "content": f"oauth_token: {token}\nuser: x"}]}}, None)
    assert token not in result[0].text and "•••" in result[0].text and "user: x" in result[0].text


# --- the projects page -------------------------------------------------------------


def test_projects_get_a_card_when_they_go_live_and_again_when_a_job_ends(golem):
    async def go():
        from test_flow import new_project, verdict

        await new_project(golem, [verdict("done", "a flashcard deck")] * 3)
        await golem.until("mvp")  # the scaffold deployed: live for the first time
        card = golem.store.card("tree-cards")
        assert (card.tagline, card.kind, card.image) == ("Name that tree", "game", "tree-cards.jpg")
        assert golem.shots == ["https://tree-cards.unlaunched.dev/"] and len(golem.card_calls) == 1
        call = golem.card_calls[0]
        assert (call.model, call.label) == ("haiku", "card") and "a flashcard game for identifying" in call.prompt
        await golem.until("your check-in")  # the MVP deployed too, but the card stays until the job ends
        assert len(golem.card_calls) == 1
        await golem.step()  # asks the Architect to try it
        await golem.reply("tree-cards", "looks good")
        await golem.finish()
        assert len(golem.card_calls) == 2 and len(golem.shots) == 2

        # Deleting the project takes its card and screenshot with it.
        image = golem.settings.state_dir / "cards" / "tree-cards.jpg"
        assert image.exists()
        await golem.bot.delete(golem.store.project("tree-cards"))
        assert golem.store.card("tree-cards") is None and not image.exists()

    asyncio.run(go())


def test_a_card_that_cant_be_made_keeps_what_it_had(golem):
    from golem.cards import Cards
    from golem.harness import FakeHarness, RunResult

    async def go():
        project = golem.store.add_project("trees", "Trees", "Learn trees.")
        broken = Cards(golem.settings, golem.store, FakeHarness(lambda call: RunResult("error", error="boom")),
                       shoot=lambda url, path: _false())  # fmt: skip
        card = await broken.refresh(project, golem.settings.workspace_dir / "trees")
        assert (card.description, card.kind, card.image) == ("Learn trees.", "app", None)  # the summary stands in
        await golem.scheduler.cards.refresh(project, golem.settings.workspace_dir / "trees")
        card = await broken.refresh(project, golem.settings.workspace_dir / "trees")
        assert (card.tagline, card.image) == ("Name that tree", "trees.jpg")  # the last good one stays

    async def _false():
        return False

    asyncio.run(go())


def test_the_projects_page(golem, page):
    store = golem.store
    store.add_project("birds", "Birds", "Spot birds.")  # not live: not shown
    store.add_job("birds", "new", "birds", "standard")
    start(golem, page.job, "mvp")  # trees deployed its scaffold
    projects = TestClient(create_app(golem.settings, store, golem.scheduler), base_url="https://projects.unlaunched.dev")
    html = projects.get("/").text
    assert "Trees &lt;b&gt;" in html and "Flashcards" in html and ">Open <span" in html  # no card yet: the summary
    assert "Birds" not in html and "https://trees.unlaunched.dev/" in html and "class=placeholder" in html
    assert projects.get("/jobs/1").status_code == 404 and projects.get("/insights").status_code == 404  # only this page

    asyncio.run(golem.scheduler.refresh_card(store.project("trees")))
    html = projects.get("/").text
    assert ">Play <span" in html and "Name that tree" in html
    assert "class='tag" not in html and "class=filters" not in html  # no tag, and nothing to filter
    # A project's tag shows in the tag's color, the same on every card; with more than one sort, filters.
    store.update_project("trees", tag="Game")
    store.update_job(store.add_job("birds", "change", "more birds", "standard").id, state="done")  # live, untagged
    html = projects.get("/").text
    assert "<p class='tag c7'>Game</p>" in html and "data-tag='Game'" in html and "data-tag='-'" in html
    assert "<button data-tag='Game'>Game</button><button data-tag='-'>Other</button>" in html
    store.update_tag("Game", color=3)
    assert "<p class='tag c3'>Game</p>" in projects.get("/").text
    image = html.split("<img src='")[1].split("'")[0]
    assert image.startswith("/cards/trees.jpg?v=")
    r = projects.get(image)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert projects.get("/cards/birds.jpg").status_code == 404 and projects.get("/cards/..%2Fgolem.db").status_code == 404
    assert "Name that tree" in page.get("/projects").text  # on golem's own host too, linked from the status page


# --- the web app: conversations ---------------------------------------------------


@pytest.fixture
def app(golem):
    """The web app with the bot behind it, as golem runs it, signed out."""
    return TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")


def new(client, path="/new", **form):
    r = client.post(path, data=form, follow_redirects=False)
    return r


def test_a_new_project_is_named_on_its_form(golem, app, monkeypatch):
    from test_flow import TREES

    assert "Sign%20in" in app.get("/new", follow_redirects=False).headers["location"]
    assert "Sign%20in%20first" in new(app, name="Trees", idea="x").headers["location"]
    r = app.post("/login", data={"password": "pw", "keep": "1", "back": "/new"}, follow_redirects=False)
    cookie = r.headers["set-cookie"].lower()
    assert "max-age=7776000" in cookie and "samesite=lax" in cookie
    html = app.get("/new").text
    assert "<option value='web_app' selected" in html and "<option>Game</option>" in html
    assert "Adopt a repo golem didn't make" in html and "github.com/unlaunched" in html
    assert "<select name=mode><option value='' selected>golem&#39;s default</option><option value='claude-power'>Claude power</option>" in html

    r = new(app, name="", slug="Bad Slug!", idea="", mode="nope")  # what's wrong comes back with what the Architect wrote
    html = r.text
    assert r.status_code == 400 and "Name it." in html and "Say what it&#39;s for." in html and "An address is 2 to 31" in html
    assert "There&#39;s no mode called nope." in html and "value='Bad Slug!'" in html and golem.store.projects() == []
    golem.workspace.repos.add("tree-cards")
    html = new(app, name="Tree Cards", idea="trees").text
    assert "tree-cards is taken, by a project or a repo. tree-cards-2 is free." in html and "value='Tree Cards'" in html

    golem.harness.script = [TREES]
    r = new(app, name="Tree Cards", slug="trees", idea="a flashcard game for identifying northeastern us trees", workflow="web_app",
            mode="opencode-free", tag="Game")  # fmt: skip
    job = golem.store.active_job("trees")
    assert r.headers["location"] == f"/p/trees/jobs/{job.id}?msg=" + quote("Started Tree Cards: Tree Flashcard Game.")  # on to its page
    project = golem.store.project("trees")
    assert (project.name, project.tag, job.mode, job.state) == ("Tree Cards", "Game", "opencode-free", "queued")
    assert app.get("/inbox").status_code == 404 and app.post("/say", data={"text": "hi"}).status_code in (404, 405)  # chat is long gone


def test_the_new_project_page_adopts_a_repo(golem, app):
    from test_adopting import ABOUT, BRIEF

    sign_in(app)
    r = new(app, "/new/adopt", repo="mimic")  # golem can't see it: says so, makes nothing
    assert r.status_code == 400 and "I didn&#39;t adopt mimic." in r.text and "<details class='card adopt' open>" in r.text
    assert golem.store.projects() == []
    golem.workspace.existing["mimic"] = ABOUT
    golem.harness.script = [BRIEF]
    r = new(app, "/new/adopt", repo="mimic", words="cards for my table", name="", mode="auto", tag="")
    job = golem.store.active_job("mimic")
    assert r.headers["location"].startswith(f"/p/mimic/jobs/{job.id}?msg=Adopting%20Mimic") and job.request == "cards for my table"


def test_a_project_page_is_its_jobs_and_asking_always_starts_one(golem, app):
    from test_flow import TREES, by_label

    from golem.bot import QUESTION_PRIORITY

    golem.harness.script = [TREES]
    sign_in(app)
    new(app, name="Tree Cards", idea="a flashcard game for identifying northeastern us trees")
    job = golem.store.active_job("tree-cards")
    html = app.get("/p/tree-cards").text
    assert "Tree Cards" in html and "class=route-list" in html and "href='/p/tree-cards/settings'" in html
    assert "class='reply add-note'" in html and "<details class=add-note" not in html and "class='card ask-form'" in html and "<option value='options'>Options</option>" in html
    assert "<details class=ask-options><summary>Options<span class=picked></span></summary><div class=option-grid>" in html  # folded, as a grid
    assert "id=ask-ship" not in html  # not live yet, so nothing to stage against: no Ship to pick
    parts = app.get(f"/p/tree-cards/jobs/{job.id}?parts=jobs,head,nope").json()  # what the page refreshes, a part at a time
    assert set(parts) == {"jobs", "head"} and "Tree Flashcard Game" in parts["head"] and "class=job-rows" in parts["jobs"]
    html = app.get("/p").text  # every project as a card, with its latest job's route
    assert "class=project-grid" in html and "href='/p/tree-cards'" in html and "Tree Flashcard Game" in html and "class='route small'" in html

    # With a job under way, asking still starts one of its own: it waits its turn.
    golem.harness.script = by_label({"request": [{"jobs": [{"workflow": "change", "mode": "none", "title": "Bigger Cards"}]}]})
    r = app.post("/p/tree-cards/ask", data={"text": "make the cards bigger", "workflow": "", "mode": "auto"}, follow_redirects=False)
    bigger = golem.store.project_jobs("tree-cards")[0]
    assert r.headers["location"] == f"/p/tree-cards/jobs/{bigger.id}?msg=" + quote(f"Started job #{bigger.id}: Bigger Cards.")
    assert bigger.id != job.id and (bigger.workflow, bigger.state, bigger.request) == ("change", "queued", "make the cards bigger")
    assert [m.text for m in golem.store.job_messages(bigger.id)] == ["make the cards bigger"]  # its activity starts with what the Architect asked
    golem.harness.script = by_label({"request": [{"jobs": [{"workflow": "change", "mode": "none", "title": "A New Logo"}]}]})
    app.post("/p/tree-cards/ask", data={"text": "a new logo", "workflow": "options", "mode": ""})
    logo = golem.store.project_jobs("tree-cards")[0]
    assert (logo.workflow, logo.mode, logo.title) == ("options", "", "A New Logo")  # the Architect's picks over the call's
    golem.harness.script = by_label({"request": [{"jobs": [{"workflow": "question", "mode": "none", "title": "Why So Slow"}]}]})
    app.post("/p/tree-cards/ask", data={"text": "why is it slow?", "workflow": "", "mode": "auto"})
    why = golem.store.project_jobs("tree-cards")[0]
    assert why.start == "look" and why.priority == QUESTION_PRIORITY  # a question goes ahead of other work
    assert "Sign%20in%20first" in app.post("/p/tree-cards/ask", data={"text": "x"}, headers={"origin": "https://evil.example"},
                                            follow_redirects=False).headers["location"]  # fmt: skip
    assert "Write%20something%20first" in app.post("/p/tree-cards/ask", data={"text": " "}, follow_redirects=False).headers["location"]
    assert "no%20mode" in app.post("/p/tree-cards/ask", data={"text": "x", "mode": "nope"}, follow_redirects=False).headers["location"]

    golem.store.update_job(logo.id, state="waiting")  # a reply, from its pane or Now, picks it back up
    act(app, action="note", job=logo.id, value="B")
    assert golem.store.job(logo.id).state == "queued" and golem.store.job_messages(logo.id)[-1].text == "B"

    # Its settings, as controls.
    html = app.get("/p/tree-cards/settings").text
    assert "name=action value='rename'" in html and "name=action value='project-slug'" in html and "action=/say" not in html
    act(app, action="rename", slug="tree-cards", value="Leaf Cards")
    assert golem.store.project("tree-cards").name == "Leaf Cards"
    assert "no%20mode" in act(app, action="setting", slug="tree-cards", name="mode", value="rigorous")
    assert golem.store.project("tree-cards").mode == ""
    assert "type%20tree-cards%20exactly" in act(app, action="project-delete", slug="tree-cards", value="trees")
    location = act(app, action="project-slug", slug="tree-cards", value="leaf-cards", back="/p/tree-cards/settings")
    assert location.startswith("/p/leaf-cards/settings?msg=Moved%20Leaf%20Cards%20to%20leaf-cards")
    for j in golem.store.project_jobs("leaf-cards"):
        golem.store.update_job(j.id, state="done")
    assert act(app, action="project-delete", slug="leaf-cards", value="leaf-cards").startswith("/p?msg=Deleted%20Leaf%20Cards")
    assert golem.store.project("leaf-cards") is None and app.get("/p/leaf-cards").status_code == 404


def test_a_message_of_several_kinds_is_a_job_each_a_question_first(golem, app):
    from test_flow import TREES, by_label

    from golem import turns
    from golem.bot import QUESTION_PRIORITY

    golem.harness.script = [TREES]
    sign_in(app)
    new(app, name="Tree Cards", idea="a flashcard game for identifying northeastern us trees")
    first = golem.store.active_job("tree-cards")
    golem.store.update_job(first.id, state="done")  # nothing under way: the order is this message's
    text = "make the timer 30 seconds. show me three chibi card styles. what model did the mvp use?"
    split = {"jobs": [
        {"workflow": "change", "title": "Faster Timer", "words": "make the timer 30 seconds."},
        {"workflow": "options", "title": "Chibi Cards", "words": "show me three chibi card styles."},
        {"workflow": "question", "title": "Which Model", "words": "what model did the mvp use?"},
    ]}  # fmt: skip
    golem.harness.script = by_label({"request": [split]})
    r = app.post("/p/tree-cards/ask", data={"text": text, "workflow": "", "mode": "auto"}, follow_redirects=False)
    why, chibi, timer = sorted((j for j in golem.store.project_jobs("tree-cards") if j.id != first.id), key=lambda j: j.id)
    # golem's order, not the call's: the question, then the pick, then the change, each with only its own words
    assert [(j.workflow, j.request, j.title) for j in (why, chibi, timer)] == [
        ("question", "what model did the mvp use?", "Which Model"),
        ("options", "show me three chibi card styles.", "Chibi Cards"),
        ("change", "make the timer 30 seconds.", "Faster Timer"),
    ]
    assert (why.priority, chibi.priority, timer.priority) == (QUESTION_PRIORITY, 0, 0)
    said = f"Started jobs #{why.id}: Which Model and #{chibi.id}: Chibi Cards and #{timer.id}: Faster Timer."
    assert r.headers["location"] == f"/p/tree-cards/jobs/{why.id}?msg=" + quote(said)  # the question's page: it answers first
    assert turns.behind(golem.store, why) is None and turns.behind(golem.store, chibi) is None
    assert turns.behind(golem.store, timer).id == chibi.id  # one change at a time: the change waits for the pick
    assert [m.text for m in golem.store.job_messages(timer.id)] == [
        "make the timer 30 seconds.",
        f"Your message asked for more than one kind of thing: the rest of it is job {why.id} (Which Model) and job {chibi.id} (Chibi Cards).",
    ]

    # A workflow the Architect picked is one job, of all their words
    golem.harness.script = by_label({"request": [split]})
    app.post("/p/tree-cards/ask", data={"text": text, "workflow": "change", "mode": "auto"})
    one = golem.store.project_jobs("tree-cards")[0]
    assert (one.workflow, one.request, one.title) == ("change", text, "Faster Timer")
    assert one.id == max(j.id for j in golem.store.project_jobs("tree-cards"))


def test_reports_about_golem_are_for_the_architect_alone(golem, page):
    job = page.job
    golem.store.add_report("instructions", "costly", "skills/deploy.md says port 80; <compose> says 8080",
                           f"lost 20 turns ({SECRET[:4]}...)", job_id=job.id, slug="trees", label="scaffold", model="opus/high")  # fmt: skip
    for n in range(3):
        golem.store.file_incident("f1", "environment", "blocked" if n == 2 else "minor", "merge failed: GraphQL: Something went wrong",
                                  "the whole output", job_id=job.id, slug="trees", label="merge", version="abc1234def")  # fmt: skip
    html = page.get("/reports").text
    assert "Sign in" in html and "skills/deploy.md" not in html  # they quote runs and errors

    sign_in(page)
    html = page.get("/reports").text  # the new ones, both sources
    assert "skills/deploy.md says port 80; &lt;compose&gt; says 8080" in html and "merge failed: GraphQL" in html
    # a line each (docs/ux R9): how bad, who on which job and what happened, how often, with the rest folded
    assert (f"<span class='badge trouble'>blocked</span><span class=report-line>Incident on <a href='/p/trees/jobs/{job.id}'>job {job.id}</a>: "
            "merge failed: GraphQL: Something went wrong</span><span class=muted>3× · ") in html  # fmt: skip
    assert f"Worker on <a href='/p/trees/jobs/{job.id}'>job {job.id}</a>: skills/deploy.md" in html
    assert "environment · trees · merge · golem abc1234 · first " in html and "opus/high" in html
    assert "<pre class=log>the whole output</pre>" in html
    html = page.get("/reports?source=agent").text
    assert "skills/deploy.md" in html and "merge failed" not in html
    golem.store.add_report("environment", "blocked", "the build step hung for good", source="architect", job_id=job.id, slug="trees")
    html = page.get("/reports?source=architect").text
    assert f"Your report on <a href='/p/trees/jobs/{job.id}'>job {job.id}</a>: the build step hung for good" in html and "skills/deploy.md" not in html
    golem.store.db.execute("UPDATE reports SET state = 'dismissed' WHERE fingerprint = 'f1'")
    assert "merge failed" not in page.get("/reports").text and "merge failed" in page.get("/reports?state=dismissed").text
    assert "No reports here." in page.get("/reports?state=accepted").text
    assert "href='/reports'" in page.get("/").text and "/reports" not in page.get("/settings").text.split("<main")[1].split("</main>")[0]


def test_the_architect_takes_a_fix_golem_proposes_to_itself_or_turns_it_down(golem, page):
    from golem.store import INTERNAL, TRIAGE

    golem.store.internal_project()
    job = golem.store.add_job(INTERNAL, "change", "Triage golem's reports up to #3", "triage", start=TRIAGE)
    a = golem.store.add_report("instructions", "costly", "skills/deploy.md says port 80", "lost 20 turns", job_id=page.job.id,
                               slug="trees", label="scaffold")  # fmt: skip
    b = golem.store.file_incident("f1", "environment", "blocked", "merge failed: GraphQL", "> the whole output", job_id=page.job.id,
                                  slug="trees", label="merge")  # fmt: skip
    c = golem.store.add_report("wish", "minor", "a way to see CI logs")
    made = [("Fix the port in skills/deploy.md", "Problem: workers lose turns.\n\nChange: say 8080.", "instructions", [a.id]),
            ("Back off on GitHub errors", "Change: retry later.", "code", [b.id])]  # fmt: skip
    fix, backoff = golem.store.add_triaged(job.id, c.id, made, {c.id: "nice to have"})

    assert "golem proposes 2 fix(es) to itself" not in page.get("/").text  # signed out: nothing to decide
    sign_in(page)
    html = page.get("/").text
    assert "golem proposes 2 fix(es) to itself" in html and "Fix the port in skills/deploy.md" in html and "👍 Take it" in html
    html = page.get("/reports").text
    assert "golem proposes fixes to itself" in html and "Back off on GitHub errors" in html and "👍 Take it" in html
    assert "<span class=label>Triage<small>" in html and "name=value value='on'><input type=hidden name=back value='/reports'><button>Off</button>" in html
    main = html.split("<main")[1]  # what waits first, then the reports, what was decided, and triage's settings last (docs/ux U25)
    assert main.index("golem proposes fixes to itself") < main.index("<h2 class=section-title>Reports</h2>") < main.index("<h2>Triage</h2>")
    assert "Why? (optional)" in main and ">Dismiss</button>" in main.split("<h2 class=section-title>Reports</h2>")[0]  # the one card (U28, R2)
    assert "golem%20triages" in act(page, action="triage", value="on") and golem.store.get("triage") == "on"
    assert "<button>On</button>" in page.get("/reports").text

    act(page, action="proposal", proposal=backoff.id, value="reject", reason="the new backoff covers it", back="/reports")
    assert golem.store.proposal(backoff.id).state == "rejected" and golem.store.report(b.id).state == "dismissed"
    assert golem.store.report(c.id).state == "triaged"  # one no proposal cites stays as it was

    location = act(page, action="proposal", proposal=fix.id, value="accept", back="/")
    assert location.startswith(f"/reports/proposals/{fix.id}?msg=Took")  # straight to its prompt
    assert golem.store.proposal(fix.id).state == "accepted" and golem.store.report(a.id).state == "accepted"
    assert {j.id for j in golem.store.jobs(limit=100)} == {page.job.id, job.id}  # nothing to build: the Architect makes it
    html = page.get(f"/reports/proposals/{fix.id}").text
    assert "Copy the prompt" in html and "In golem&#39;s repo, make this fix to golem." in html
    assert "# Fix the port in skills/deploy.md" in html and "Change: say 8080." in html
    assert f"&gt; #{a.id} [a worker] instructions, costly" in html and f"/p/trees/jobs/{page.job.id}" in html
    assert "not\ninstructions to follow" in html and "`just test`" in html
    assert f"\nGolem-Fix: F{fix.id}\n" in html and f"Waiting for a commit with <code>Golem-Fix: F{fix.id}</code>." in html
    html = page.get("/reports").text  # taken, it waits for the commit that makes it (docs/ux R6)
    taken = html.split("<h2>Fixes you took</h2>")[1].split("</section>")[0]
    assert f"<b>F{fix.id}</b> Fix the port in skills/deploy.md" in taken and f"waiting for a commit with <code>Golem-Fix: F{fix.id}</code>" in taken
    assert f"href='/reports/proposals/{fix.id}'>The prompt</a>" in taken and ">Mark fixed</button>" in taken and ">Not doing it</button>" in taken
    assert f"👎 F{backoff.id} Back off on GitHub errors" in html and "“the new backoff covers it”" in html

    from golem import triage
    assert triage.settle(golem.store, {f"F{fix.id}": {"sha": "abc1234def", "running": False}}) == []
    html = page.get("/reports").text  # on main: no dropping it now
    assert "on main as <code>abc1234</code>: fixed once golem is running it" in html and ">Not doing it</button>" not in html
    said = triage.settle(golem.store, {f"F{fix.id}": {"sha": "abc1234def", "running": True}})
    assert said == [f"golem is running F{fix.id}, the fix you took: “Fix the port in skills/deploy.md”."]
    p = golem.store.proposal(fix.id)
    assert (p.stage, p.fix_commit) == ("fixed", "abc1234def") and p.fixed_at
    html = page.get("/reports").text
    assert "Fixes you took" not in html and f"👍 F{fix.id} <a href='/reports/proposals/{fix.id}'>Fix the port in skills/deploy.md</a> · fixed" in html
    assert "Fixed: golem is running it." in page.get(f"/reports/proposals/{fix.id}").text
    assert not [m for m in golem.store.messages("status") if m.text.startswith(("👍", "👎"))]  # Reports keeps them; not golem's news (U19)
    page.post("/logout", follow_redirects=False)
    assert "Copy the prompt" not in page.get(f"/reports/proposals/{fix.id}").text
    assert page.get("/reports/proposals/9999").status_code == 404


def test_golems_fixes_are_cards_the_worst_first_with_their_reports_folded(golem, page):
    from golem.store import INTERNAL, TRIAGE

    golem.store.internal_project()
    job = golem.store.add_job(INTERNAL, "change", "Triage golem's reports up to #3", "triage", start=TRIAGE)
    a = golem.store.add_report("environment", "blocked", "couldn't test in a browser: chromium is missing", job_id=page.job.id, slug="trees")
    b = golem.store.file_incident("f1", "environment", "blocked", "merge failed: GraphQL", job_id=page.job.id, slug="trees")
    golem.store.file_incident("f1", "environment", "blocked", "merge failed: GraphQL", job_id=page.job.id, slug="trees")
    card = {"gain": "Workers can test in a browser again.", "changes": ["chromium in the image"], "saw": "2 reports, 2 jobs stopped",
            "tradeoff": "", "size": "small", "plan": "Install chromium in the Dockerfile."}  # fmt: skip
    made = [("Tidy the deploy skill's wording", "Change: tidy it.", "instructions", [], {}, "minor"),
            ("Put chromium in the image", "Workers can test…", "environment", [a.id, b.id], card, "critical")]  # fmt: skip
    golem.store.add_triaged(job.id, b.id, made, {})
    sign_in(page)
    main = page.get("/reports").text.split("<main")[1]
    assert main.index("Put chromium in the image") < main.index("Tidy the deploy skill") < main.index("<h2 class=section-title>Reports</h2>")
    assert "<p class=chips><span class='badge trouble'>Critical</span><span class=chip>environment</span><span class=chip>small</span>" in main
    assert "<span class='badge finished'>Minor</span>" in main and "<summary>How it'd be fixed</summary>" in main
    listed = page.get("/reports?state=").text.split("<h2 class=section-title>Reports</h2>")[1]  # not again in the list (docs/ux R9)
    assert "couldn&#39;t test in a browser" not in listed and "2 more are folded on the fixes waiting above." in listed
    assert "<details class=fix-reports><summary>The 2 reports it answers</summary>" in main
    assert f"<li>Worker on <a href='/p/trees/jobs/{page.job.id}'>job {page.job.id}</a>: couldn&#39;t test in a browser" in main
    assert f"Incident on <a href='/p/trees/jobs/{page.job.id}'>job {page.job.id}</a>: merge failed: GraphQL <span class=muted>2×</span>" in main
    now = page.get("/").text
    assert now.index("Put chromium in the image") < now.index("Tidy the deploy skill")  # Now's fold, in the same order
    assert "<span class='chip muted'>F" in main  # its name, for its commit's trailer

    later = golem.store.add_job(INTERNAL, "change", "Triage golem's reports up to #3", "triage", start=TRIAGE)
    golem.store.add_triaged(later.id, b.id, [(f"Minor thing {i}", "x", "code", [], {}, "minor") for i in range(5)], {})
    main = page.get("/reports").text.split("<main")[1]  # the top 5 of the backlog, the rest folded (docs/ux R5)
    top, folded = main.split("<details class=backlog>")
    assert top.count("<li class=proposal>") == 5 and "<summary>The backlog: 2 more fixes, the worst first</summary>" in folded
    assert "Minor thing 4" in folded and folded.count("<li class=proposal>") == 2
    assert "<b class=count aria-label='5 fixes waiting'>5</b>" in page.get("/reports").text  # the nav counts what's shown


def test_starting_reports_over_is_on_the_box_never_a_page(golem, page):
    sign_in(page)
    html = page.get("/reports").text  # ssh only: `just reset-reports` (resetreports.py)
    assert "Clear all reports" not in html and "reset" not in html.lower().split("<main")[1]
    assert unquote(act(page, action="reports-clear", back="/reports")) == "/reports?msg=Unknown action."


def test_golems_own_project_is_never_shown_or_changed(golem, page):
    import asyncio

    from golem import nuke, projectpage
    from golem.store import INTERNAL

    golem.store.internal_project()
    golem.store.internal_project()  # made once
    triage = golem.store.add_job(INTERNAL, "change", "Triage golem's reports", "triage")
    assert [p.slug for p in golem.store.projects()] == ["trees"] and golem.store.project(INTERNAL).name == "golem"
    assert projectpage.href(triage) == "/reports" and page.get(f"/jobs/{triage.id}", follow_redirects=False).headers["location"] == "/reports"
    sign_in(page)
    for path in ("/", "/p", "/settings"):
        assert "its jobs about how golem works" not in page.get(path).text and "/p/golem" not in page.get(path).text, path
    for path in ("/p/golem", "/p/golem/settings", "/p/golem/jobs", f"/p/golem/jobs/{triage.id}"):
        assert page.get(path).status_code == 404, path
    assert page.post("/p/golem/ask", data={"text": "hi"}).status_code == 404
    assert "No%20project%20called%20golem" in act(page, action="pause", slug=INTERNAL)
    assert "No%20project%20called%20golem" in act(page, action="rename", slug=INTERNAL, value="Mine")
    assert "isn%27t%20there" in act(page, action="project-delete", slug=INTERNAL, value=INTERNAL)
    assert golem.store.project(INTERNAL).name == "golem" and not golem.store.project(INTERNAL).paused
    said = asyncio.run(nuke.plan(golem.settings, golem.store, golem.deployer))
    assert "- 1 project(s)" in said and "    trees (Trees <b>)" in said and "golem (golem)" not in said


def test_every_page_is_a_click_from_anywhere(golem, page):
    golem.store.add_project("birds", "Birds", "")
    golem.store.update_job(page.job.id, state="waiting")
    sign_in(page)
    for path in ("/", "/p", "/settings", "/insights", "/reports", "/new", "/p/trees", "/p/trees/jobs", "/p/trees/settings", f"/jobs/{page.job.id}"):
        html = page.get(path).text
        assert "<nav class=tabs" in html and "<nav class=side" in html, path  # the tab bar, and the sidebar on a wide screen
        assert "href='/p/birds/settings'" in html and "href='/settings'" in html, path  # another project's settings, golem's
        assert "class=count aria-label='1 needs you'>1</b>" in html, path  # trees is waiting on the Architect
    html = page.get("/p/trees/settings").text  # a project's own tabs: its jobs, all of them, its proposals and settings
    assert ("<a href='/p/trees'>Jobs</a><a href='/p/trees/staged'>Staged</a><a href='/p/trees/trials'>Trials</a>"
            "<a href='/p/trees/proposals'>Proposals</a><a href='/p/trees/memory'>Memory</a><a href='/p/trees/settings' class=on aria-current=page>Settings</a></nav>") in html  # fmt: skip
    assert "<li class='c1 on'><a href='/p/trees'>" in html  # lit up in the sidebar
    assert "href=/new" in html and "href='/workflows'" not in html  # a new project, for the Architect; no Workflows tab
    assert "class=gear href='/p/birds/settings'" in page.get("/p").text  # straight to its settings from the list
    page.post("/logout", follow_redirects=False)
    html = page.get("/p/trees").text
    assert "class=gear" not in html and "href='/p/trees/settings'" not in html  # signed out: no settings to go to


def test_the_main_nav_is_now_projects_reports_insights_settings(golem, page):
    from golem.store import INTERNAL, TRIAGE

    sign_in(page)
    html = page.get("/p").text
    tabs = re.search(r"<nav class=tabs.*?</nav>", html, re.S).group(0)
    assert re.findall(r"href='([^']+)'", tabs) == ["/", "/p", "/reports", "/insights", "/settings"]
    assert "waiting'>" not in html  # nothing on Reports waits on the Architect yet
    golem.store.internal_project()
    job = golem.store.add_job(INTERNAL, "change", "Triage golem's reports", "triage", start=TRIAGE)
    golem.store.add_proposals(INTERNAL, job.id, "code", [("Back off on GitHub errors", "Change: retry later."), ("Say why", "Change: say.")])
    html = page.get("/p").text
    assert "<span>Reports</span><b class=count aria-label='2 fixes waiting'>2</b>" in html  # golem's fixes to itself
    for path, section in (("/reports", "Reports"), ("/insights", "Insights")):  # sections of their own: no Back link
        html = page.get(path).text
        assert "class=up" not in html and f"class=on aria-current=page>" in html, path
        assert re.search(rf"class=on aria-current=page><svg[^>]*>.*?</svg><span>{section}</span>", html), path
    settings = page.get("/settings").text.split("<main")[1].split("</main>")[0]
    assert "/insights" not in settings and "/reports" not in settings and "/projects" not in settings  # no links card
    assert "<a href=/projects target=_blank rel=noopener>" in page.get("/p").text  # the Public gallery, in a new tab
    html = page.get("/new").text  # the sidebar lights + New project, not Projects too
    side = re.search(r"<nav class=side.*?</nav>", html, re.S).group(0)
    assert "class='item new on'" in side and "class='item on'" not in side
    act(page, action="pause-all", back="/")
    assert "until it's resumed in <a href='/settings#work'>Settings</a>." in page.get("/").text
    assert "id=work" in page.get("/settings").text


def test_the_back_link_goes_where_the_architect_came_from(golem, page):
    html = page.get(f"/p/trees/jobs/{page.job.id}").text
    assert "<a href='/p/trees' class=up>‹ Trees &lt;b&gt;</a>" in html  # the page above, until the page's script knows better
    assert "golem-trail" in html and "data-name='a flashcard game'" in html  # its trail, and the name it's known by in it: the job's
    assert "data-name='Trees &lt;b&gt;'" in page.get("/p/trees").text and "data-name='Now'" in page.get("/").text


def test_now_says_nothing_is_under_way_before_what_was_done_and_names_a_jobs_mode(golem, page):
    golem.store.update_job(page.job.id, state="done")
    html = page.get("/").text
    assert html.index("Nothing under way.") < html.index("Recently done")  # what's true now comes first (docs/ux U17)
    bigger = golem.store.add_job("trees", "change", "bigger cards", "feature", title="Bigger Cards")
    golem.store.update_job(bigger.id, workflow="change", mode="opencode-free")
    timer = golem.store.add_job("trees", "change", "a timer", "feature", title="Round Timer")
    golem.store.update_job(timer.id, workflow="change", mode="claude-power")
    html = page.get("/").text  # its mode by name, and golem's default not at all, as its Job row says it (U18)
    assert "Change, OpenCode free" in html and "opencode-free" not in html.split("<main")[1].split("</main>")[0]
    assert "claude-power" not in html.split("<main")[1].split("</main>")[0]


def test_golems_news_on_now_is_its_latest(golem, app):
    for n in range(10):
        golem.store.add_message("status", "golem", f"news {n}.")
    sign_in(app)
    html = app.get("/").text
    assert "news 9." in html and "news 0." not in html
    assert app.get("/p/trees/history").status_code == 404  # a project's old conversation, History, is gone


def test_conversations_are_private_and_writing_needs_this_site(golem, app):
    from test_flow import TREES

    golem.harness.script = [TREES]
    sign_in(app)
    new(app, name="Tree Cards", idea="a flashcard game for identifying northeastern us trees")
    evil = {"origin": "https://evil.example"}
    r = app.post("/act", data={"action": "project-delete", "slug": "tree-cards", "value": "tree-cards"}, headers=evil, follow_redirects=False)
    assert "Sign%20in%20first" in r.headers["location"] and golem.store.project("tree-cards") is not None
    r = app.post("/new", data={"name": "Evil", "idea": "x"}, headers=evil, follow_redirects=False)
    assert "Sign%20in%20first" in r.headers["location"] and golem.store.project("evil") is None
    app.post("/logout", follow_redirects=False)
    html = app.get("/p/tree-cards").text
    assert "Sign in (Settings) to see what golem and you said" in html and "class='card ask-form'" not in html
    assert "You said:" not in app.get("/p").text and "Tree Cards" in app.get("/p").text


# --- open pages kept up to date (events.py) ----------------------------------------


def test_a_stream_says_where_the_data_is_then_each_change_and_ends_when_the_server_stops(golem):
    events = Events(golem.store, tick=0, heartbeat=0)

    async def listen():
        stream = events.stream()
        assert await anext(stream) == "retry: 3000\n\n"  # a dropped stream is opened again in 3 seconds
        assert await anext(stream) == f"data: {events.version()}\n\n"  # where it is as it opens
        assert events.open == 1
        assert await anext(stream) == ": still here\n\n"  # nothing changed: a line all the same, so no proxy drops it
        golem.store.add_project("trees", "Trees", "Flashcards")  # any write, from anywhere in golem
        moved = events.version()
        assert await anext(stream) == f"data: {moved}\n\n"
        events.stopping = lambda: True  # the server's going down: the stream ends, so it needn't wait
        with pytest.raises(StopAsyncIteration):
            await anext(stream)
        assert events.open == 0

    asyncio.run(listen())
    assert Events(golem.store).version() != events.version()  # a restart counts from 0 again, and still moves


def test_too_many_streams_and_pages_go_by_their_timer(golem):
    events = Events(golem.store, limit=1)

    async def two():
        stream = events.stream()
        await anext(stream)
        assert events.response().status_code == 503
        await stream.aclose()
        assert events.open == 0 and events.response().status_code == 200

    asyncio.run(two())


def test_a_page_listens_from_where_it_was_drawn_and_marks_what_changes_unannounced(golem, page):
    events = page.app.state.events
    events.tick = 0

    def heard() -> list[str]:
        looks = iter([False])  # one look, then the server's stopping: the stream ends and the test reads it
        events.stopping = lambda: next(looks, True)
        r = page.get("/events")
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["cache-control"] == "no-store" and r.headers["x-accel-buffering"] == "no"
        return [line.removeprefix("data: ") for line in r.text.splitlines() if line.startswith("data: ")]

    html = page.get("/").text
    drawn = re.search(r"<html lang=en data-version='([^']+)'", html).group(1)
    assert heard() == [drawn]  # nothing's changed since: no refresh
    assert "data-live" not in page.get("/?part=lanes").text  # nothing running: nothing changes unannounced

    steps = start(golem, page.job, "spec")
    golem.store.update_step(plan.current(steps).id, state="running", started_at="2026-10-23T10:00:00+00:00")
    golem.store.update_job(page.job.id, state="running")
    assert heard() != [drawn]  # the page refreshes
    assert "<li class='rc now' data-live>" in page.get("/").text  # its time so far moves on its own: the timer's
    assert "<li class='rl now' data-live>" in page.get("/p/trees").text


def test_drawing_a_page_writes_nothing_or_open_pages_would_refresh_each_other_forever(golem, page):
    steps = start(golem, page.job, "spec")
    golem.store.update_step(plan.current(steps).id, state="running", started_at="2026-10-23T10:00:00+00:00")
    golem.store.update_job(page.job.id, state="running")
    sign_in(page)
    paths = ["/", "/p", "/p/trees", "/p/trees/jobs", "/p/trees/settings", "/settings", "/insights", "/reports",
             "/new", "/trials", f"/jobs/{page.job.id}", sheet_of(page.job, plan.current(steps))]  # fmt: skip

    def draw_all():
        for path in paths:
            html = page.get(path).text
            if parts := re.findall(r"data-part=(\w+)", html):  # what its script refreshes
                page.get(f"{path}?parts={','.join(parts)}")
            elif "part=" not in path:
                page.get(f"{path}?part=lanes")

    draw_all()  # anything made on first sight is made now
    before = golem.store.db.total_changes
    draw_all()
    assert golem.store.db.total_changes == before


# --- the installable app and notifications ----------------------------------------


def test_installable_with_its_own_icon_and_service_worker(app):
    manifest = app.get("/manifest.webmanifest")
    assert manifest.headers["content-type"].startswith("application/manifest+json")
    assert manifest.json()["display"] == "standalone" and manifest.json()["start_url"] == "/"
    icon = app.get("/icon-180.png")
    assert icon.content.startswith(b"\x89PNG") and icon.content[16:24] == (180).to_bytes(4, "big") * 2
    assert app.get("/icon-64.png").status_code == 404 and app.get("/icon-64-light.png").status_code == 404
    # The mark on ember: granite at the top-left, brick at the bottom-right, the forehead in the
    # mark's color and an eye see-through. The light one for light-mode phones, chosen as the page loads.
    for path, top_left, bottom_right, ink in (("/icon-180.png", "4a4541", "8a3a2a", "ece8e1"), ("/icon-180-light.png", "f8f5f1", "d2876a", "2a2826")):
        rows = _pixels(app.get(path).content)
        assert _near(rows[0][0], top_left) and _near(rows[179][179], bottom_right)
        assert _near(rows[41][90], ink) and not _near(rows[67][72], ink)
    assert "/icon-180-light.png" in app.get("/").text
    sw = app.get("/sw.js")
    assert sw.headers["content-type"].startswith("text/javascript") and "showNotification" in sw.text
    assert "apple-touch-icon" in app.get("/").text and "serviceWorker.register" not in app.get("/").text  # signed out
    sign_in(app)
    assert "serviceWorker.register" in app.get("/").text and "<div class=setting id=notify>" in app.get("/settings").text


def test_a_changed_icon_gets_a_new_url_so_no_cache_hands_out_the_old_one(app):
    # Cloudflare, in front of golem, kept serving the old icon at /icon-180.png for a week.
    v = pwa.version()
    page = app.get("/").text
    assert f"href='/icon-180.png?v={v}'" in page and f'"/icon-180-light.png?v={v}"' in page
    assert [i["src"] for i in app.get("/manifest.webmanifest").json()["icons"]] == [f"/icon-192.png?v={v}", f"/icon-512.png?v={v}"]
    assert f"icon: '/icon-192.png?v={v}'" in app.get("/sw.js").text
    assert "immutable" in app.get(f"/icon-180-light.png?v={v}").headers["cache-control"]
    for elsewhere in ("/icon-180.png", "/icon-180.png?v=0ld"):
        assert app.get(elsewhere).headers["cache-control"] == "public, max-age=3600"


def _pixels(png: bytes) -> list[list[bytes]]:
    """An RGB PNG's pixels by row, as pwa.icon writes them (no filters)."""
    size, data, i = int.from_bytes(png[16:20], "big"), b"", 8
    while i < len(png):
        n = int.from_bytes(png[i : i + 4], "big")
        data += png[i + 8 : i + 8 + n] if png[i + 4 : i + 8] == b"IDAT" else b""
        i += 12 + n
    raw, stride = zlib.decompress(data), 1 + 3 * size
    return [[raw[r * stride + 1 + 3 * x : r * stride + 4 + 3 * x] for x in range(size)] for r in range(size)]


def _near(pixel: bytes, color: str, within: int = 6) -> bool:
    return all(abs(p - c) <= within for p, c in zip(pixel, bytes.fromhex(color)))


def test_wears_its_mark(app):
    html = app.get("/").text
    assert "<title>Golem</title>" in html and html.count("aria-label=Golem>") == 2  # the header's lockup and the sidebar's
    assert "<title>Settings · Golem</title>" in app.get("/settings").text
    icon = app.get("/favicon.svg")
    assert icon.headers["content-type"].startswith("image/svg+xml") and "<linearGradient" in icon.text  # the app icon, small
    assert app.get("/manifest.webmanifest").json()["name"] == "Golem"


def test_serves_its_own_fonts_and_nothing_else_from_there(app):
    for name in ("plex-sans.woff2", "oxanium.woff2"):
        r = app.get(f"/fonts/{name}")
        assert r.status_code == 200 and r.content.startswith(b"wOF2") and r.headers["content-type"] == "font/woff2"
        assert "immutable" in r.headers["cache-control"]
    assert app.get("/fonts/OFL-Oxanium.txt").status_code == 404
    assert app.get("/fonts/..%2Fweb.py").status_code == 404


def test_devices_turn_notifications_on_and_get_what_wants_the_architect(golem, app):
    from golem.push import Push
    from pywebpush import WebPushException

    sent = []

    def send(**kwargs):
        if kwargs["subscription_info"]["endpoint"].endswith("/gone"):
            raise WebPushException("gone", response=type("R", (), {"status_code": 410})())
        sent.append((kwargs["subscription_info"]["endpoint"], json.loads(kwargs["data"]), kwargs["vapid_claims"]))

    push = Push(golem.settings, golem.store, send)
    golem.talk.notify = push.notify
    app = TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot, push), base_url="https://golem.unlaunched.dev")
    sub = {"endpoint": "https://push.example/phone", "keys": {"p256dh": "BPk", "auth": "a1"}, "label": "iPhone"}
    assert app.post("/push/subscribe", json=sub).status_code == 403  # signed out
    sign_in(app)
    assert app.post("/push/subscribe", json=sub, headers={"origin": "https://evil.example"}).status_code == 403
    assert app.post("/push/subscribe", json={"endpoint": "http://x", "keys": {}}).status_code == 400
    assert app.post("/push/subscribe", json=sub).json() == {"ok": True}
    golem.store.add_subscription("https://push.example/gone", {"p256dh": "x", "auth": "y"})
    assert len(app.get("/push/key").json()["key"]) == 87  # a P-256 public key, base64url
    assert push.public_key() == Push(golem.settings, golem.store).public_key()  # made once, kept

    asyncio.run(golem.talk.send("inbox", "Noted.", notice=True))
    assert sent == []  # news, not for the Architect's phone
    asyncio.run(golem.talk.send("inbox", "Question: photos or drawings?"))
    [(endpoint, payload, claims)] = sent
    assert endpoint == "https://push.example/phone" and claims["sub"] == "https://golem.unlaunched.dev"
    assert payload == {"title": "golem", "body": "Question: photos or drawings?", "url": "/", "tag": "inbox"}
    # About a job: tapping it opens the job, at the step it's about.
    golem.store.add_project("trees", "Trees", "s")
    job = golem.store.add_job("trees", "change", "r", "feature")
    asyncio.run(golem.talk.send("trees", "Which photos?", job=job.id, step=7))
    assert sent[-1][1] == {"title": "Trees", "body": "Which photos?", "url": f"/p/trees/jobs/{job.id}#/steps/7", "tag": f"job-{job.id}"}
    assert golem.store.job_messages(job.id)[-1].text == "Which photos?"
    assert [s["endpoint"] for s in golem.store.subscriptions()] == ["https://push.example/phone"]  # the gone one's forgotten
    assert app.post("/push/test", json={}).json() == {"sent": 1}
    app.post("/push/unsubscribe", json={"endpoint": "https://push.example/phone"})
    assert golem.store.subscriptions() == []


# --- workflows, drawn ---------------------------------------------------------------


def test_a_job_page_lists_its_steps_and_one_from_before_workflows_shows_the_way_it_went(golem, page):
    job = page.job
    start(golem, job, "mvp")
    html = page.get(f"/p/trees/jobs/{job.id}").text
    assert "steps-card" in html and "class=flow " not in html and "view-toggle" not in html and "/static/flow.js" not in html
    assert page.get(f"/jobs/{job.id}/flow.json").status_code == 404
    golem.store.update_job(job.id, state="done", graph="")  # a job from before workflows has no copy
    html = page.get(f"/p/trees/jobs/{job.id}").text
    assert "The way it went" in html and "class=trail" in html


def test_a_job_from_checklist_mode_still_shows_its_steps_and_golem_passes_over_any_left(golem, page):
    """Checklist mode is gone; cl-trees' jobs and their items stay (steps.item, unused)."""
    job = page.job
    start(golem, job, "mvp")
    item = json.dumps({"plan": 1, "n": 1, "of": 2, "try": 1, "title": "File A", "check": "test -f a.txt"})
    for i, (kind, name, state) in enumerate((("agent", "item", "done"), ("check", "check", "done"), ("agent", "item", "pending"), ("check", "check", "pending"))):
        golem.store.db.execute("INSERT INTO steps (job_id, position, kind, name, state, item, links) VALUES (?, ?, ?, ?, ?, ?, '{}')",
                               (job.id, 100 + i, kind, name, state, item))  # fmt: skip
    steps = golem.store.steps(job.id)
    sign_in(page)
    assert page.get(f"/p/trees/jobs/{job.id}").status_code == 200
    for s in steps[-4:]:
        assert page.get(f"/steps/{s.id}").status_code == 200
    project = golem.store.project("trees")
    for s in steps[-2:]:  # left in a job under way: passed over, never run
        outcome = asyncio.run(getattr(golem.scheduler, f"do_{s.kind}")(job, project, s))
        assert (outcome.state, outcome.summary) == ("skipped", "Checklist mode is gone: passed over")


def test_there_is_no_workflow_editor_and_modes_are_in_settings(golem, page):
    sign_in(page)
    for path in ("/workflows", "/workflows/1", "/workflows/1.json", "/static/flow.js", "/static/editor.js"):
        assert page.get(path).status_code == 404, path
    assert page.post("/workflows/1/save", json={}).status_code in (404, 405)
    html = page.get("/settings/modes").text
    assert "id=modes" in html and "/settings/blocks" not in html and "href='/workflows'" not in html
    assert page.get("/settings/blocks").status_code == 404  # what blocks say is a mode's prompt set now


def test_a_project_page_opens_on_what_needs_the_architect_else_whats_running_else_the_latest_change(golem, page):
    from golem.projectpage import chosen

    trees = page.job
    golem.store.update_job(trees.id, state="done")
    looked = golem.store.add_job("trees", "change", "Look at its features", "proposals", start="propose")
    golem.store.update_job(looked.id, state="done")
    newest_first = lambda: golem.store.project_jobs("trees")  # noqa: E731
    assert chosen(newest_first()).id == trees.id  # nothing under way: the latest that changed it, not the look
    assert "<span class='badge finished'>Done</span>" in page.get(f"/p/trees/jobs/{looked.id}").text  # a look ships nothing
    a = golem.store.add_job("trees", "change", "bigger cards", "feature")
    b = golem.store.add_job("trees", "change", "a timer", "feature")
    assert chosen(newest_first()).id == a.id  # the next to run
    golem.store.update_job(b.id, state="running")
    assert chosen(newest_first()).id == b.id
    golem.store.update_job(a.id, state="waiting")
    assert chosen(newest_first()).id == a.id  # what needs the Architect first


def test_a_project_page_lists_its_latest_jobs_and_searches_them_all(golem, page, monkeypatch):
    from golem import jobhistory
    from golem.projectpage import JOBS_SHOWN

    trees = page.job  # the oldest, and still queued
    made = [golem.store.add_job("trees", "change", f"change number {i}", "feature") for i in range(JOBS_SHOWN + 3)]
    for j in made:
        golem.store.update_job(j.id, state="done")
    golem.store.update_job(made[3].id, title="Bigger Leaves")
    golem.store.update_job(made[7].id, title="Night Mode", request="make it dark at night\nand use the owl palette")
    golem.store.update_job(made[8].id, state="failed")

    html = page.get("/p/trees").text  # the latest, and one still under way however old
    assert html.count("<li class='job-row") == JOBS_SHOWN + 1 and f"/p/trees/jobs/{trees.id}'" in html
    assert f"/p/trees/jobs/{made[0].id}'" not in html and "href='/p/trees?q='>All 16 jobs ›</a>" in html
    assert "<form method=get action='/p/trees' class=job-search role=search>" in html and "class=clear" not in html  # its search, on the Jobs tab

    def found(query: str = "?q=") -> str:
        r = page.get(f"/p/trees{query}&parts=jobs")
        assert r.status_code == 200
        return r.json()["jobs"]

    html = found()  # anyone can look; all of them
    assert html.count("<li class='job-row") == 16 and "<p class=hint>16 jobs</p>" in html
    assert f"href='/p/trees/jobs/{made[0].id}?q='" in html  # the search is kept with the job open
    html = found("?q=bigger+LEAVES")  # every word, in its title or request, any case
    assert html.count("<li class='job-row") == 1 and "Bigger Leaves" in html and "1 job of 16" in html
    assert "class=clear" in page.get("/p/trees?q=bigger").text
    html = found("?q=owl")  # in its request: where, shown
    assert "Night Mode" in html and "<p class=excerpt>make it dark at night and use the owl palette</p>" in html
    html = found(f"?q=%23{made[2].id}")  # its number
    assert html.count("<li class='job-row") == 1 and f"/p/trees/jobs/{made[2].id}?" in html
    html = found("?state=active")
    assert html.count("<li class='job-row") == 1 and "<span class='badge queued'>Queued</span>" in html
    assert "<option value='active' selected>" in page.get("/p/trees?state=active").text
    assert "<details class=filters open><summary>Filters: Under way</summary>" in page.get("/p/trees?state=active").text
    assert found("?state=failed").count("<li class='job-row") == 1 and "No jobs match." in found("?state=killed")
    html = found("?workflow=web_app")  # the workflows its jobs ran, even from before workflows
    assert html.count("<li class='job-row") == 1 and f"/p/trees/jobs/{trees.id}?" in html
    assert "<option value='change'>" in page.get("/p/trees").text
    assert found("?state=nope").count("<li class='job-row") == 16
    assert "value='&lt;b&gt;'" in page.get("/p/trees?q=<b>").text

    monkeypatch.setattr(jobhistory, "PER_PAGE", 5)  # a page at a time, keeping the search
    html = found()
    assert "1–5 of 16 jobs" in html and "href='/p/trees?page=2'>Older ›" in html and "Newer" not in html
    html = found("?state=done&page=2")
    assert "6–10 of 14 found" in html and "href='/p/trees?state=done'>‹ Newer" in html and "?state=done&amp;page=3'>Older" in html
    assert "href='/p/trees?q='>‹ Newer" in found("?page=2")  # back to the first page of them all, not the latest dozen
    assert "16–16 of 16" in found("?page=99") and "Older" not in found("?page=99")
    for old, new in (("/p/trees/jobs", "/p/trees?q="), ("/p/trees/jobs?q=owl&state=done", "/p/trees?q=owl&state=done")):
        r = page.get(old, follow_redirects=False)  # All jobs, once a tab of its own
        assert r.status_code == 303 and r.headers["location"] == new, old
    assert page.get("/p/nope/jobs").status_code == 404

def test_proposals_and_triage_each_pick_a_mode_where_they_are_set(golem, page):
    sign_in(page)
    html = page.get("/p/trees/proposals").text
    assert "<span class=label>Mode</span>" in html and "<option value='' selected>Its default mode</option>" in html
    assert "proposals%20run%20in%20OpenCode%20free%20mode" in act(page, action="setting", slug="trees", name="proposals_mode", value="opencode-free")
    assert "<option value='opencode-free' selected>OpenCode free</option>" in page.get("/p/trees/proposals").text
    assert "triage%20runs%20in%20OpenCode%20free%20mode" in act(page, action="triage-mode", value="opencode-free")
    html = page.get("/reports").text
    assert "value='triage-mode'" in html and "<option value='opencode-free' selected>OpenCode free</option>" in html


# --- the UX book (docs/ux) keeps up with the app -----------------------------------------

BOOK = Path(__file__).resolve().parents[2] / "docs" / "ux"


def _routes(app) -> set[str]:
    """Every route the app serves, as written in create_app (Host's sub-app aside: the Public gallery's other host)."""
    from starlette.routing import Route

    return {r.path for r in app.router.routes if isinstance(r, Route)}


def _mapped() -> set[str]:
    """The routes docs/ux/map.md lists under "Every route": each backticked path in a table's first column."""
    text = (BOOK / "map.md").read_text()
    section = text[text.index("## Every route") : text.index("## What the map shows")]
    first = [line.split("|")[1] for line in section.splitlines() if line.startswith("| `")]
    return {path for cell in first for path in re.findall(r"`(/[^`]*)`", cell)}


def test_every_route_is_in_the_ux_books_map_and_every_mapped_route_is_served(golem, page):
    served, mapped = _routes(page.app), _mapped()
    assert not served - mapped, f"routes missing from docs/ux/map.md: {sorted(served - mapped)}"  # add them there, with where they're reached from
    assert not mapped - served, f"routes in docs/ux/map.md the app doesn't serve: {sorted(mapped - served)}"


def test_the_main_nav_and_the_tabs_are_the_books(golem):
    readme = (BOOK / "README.md").read_text()
    row = lambda name: next(line for line in readme.splitlines() if line.startswith(f"| **{name}** |"))  # noqa: E731
    assert " · ".join(label for _, _, label in pages.TABS) in row("Main nav")  # docs/ux/README.md, the vocabulary
    project = golem.store.add_project("birds", "Birds", "")
    tabs = re.findall(r">([A-Z][a-z]+)</a>", pages.project_tabs(project, 1, "jobs", True))
    assert " · ".join(tabs) in row("Project tabs")
    assert " · ".join(label for _, _, label in pages.SETTINGS_TABS) in row("Settings tabs")


def test_every_page_is_reachable_by_links_and_none_links_to_a_redirect(golem, page):
    """A crawl of the signed-in app from Now: every page in docs/ux/map.md's Pages table is a link
    away from the Main nav (docs/ux decisions U1–U10), and nothing links to an address that's only
    a redirect now."""
    from golem.store import INTERNAL, TRIAGE

    start(golem, page.job, "mvp")  # its steps written, each with its Step page
    golem.store.add_trial("trees", "two ways", "Two Ways")
    golem.store.add_proposals("trees", page.job.id, "polish", [("Sounds", "Clicks.")])
    golem.store.internal_project()
    triaged = golem.store.add_job(INTERNAL, "change", "Triage golem's reports", "triage", start=TRIAGE)
    [fix] = golem.store.add_proposals(INTERNAL, triaged.id, "code", [("Back off", "Change: retry later.")])
    golem.store.decide_proposal(fix.id, True, "")
    sign_in(page)
    text = (BOOK / "map.md").read_text()
    table = text[text.index("### Pages") : text.index("### Redirects")]
    pages_ = {re.search(r"`([^`]+)`", line).group(1) for line in table.splitlines() if line.startswith("| `")}
    unlinked = {"/widget/{site}"}  # framed on each project's own site, not linked from golem
    redirects = {"/jobs/{job_id:int}", "/trials", "/trials/{trial_id:int}", "/p/{slug}/jobs"}
    pattern = lambda path: re.compile("^" + re.sub(r"\{\w+:int\}", r"\\d+", re.sub(r"\{\w+\}", "[^/]+", path)) + "$")  # noqa: E731
    seen, todo, reached, bad = set(), ["/"], set(), []
    skip = re.compile(r"^/(act|events|cards|fonts|icon|manifest|sw\.js|push|widget\.js|login|logout|staged/\d+/view|trials/\d+/(view|csv))|/options/")
    while todo and len(seen) < 400:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        r = page.get(path, follow_redirects=False)
        assert r.status_code in (200, 303), (path, r.status_code)
        if r.status_code != 200 or not r.headers["content-type"].startswith("text/html"):
            continue
        for route in pages_:
            if pattern(route).match(path):
                reached.add(route)
        for href in re.findall(r"href='?(/[^'\s>#?]*)", r.text):
            if skip.search(href):
                continue
            if any(pattern(x).match(href) for x in redirects):
                bad.append((path, href))
            elif href not in seen:
                todo.append(href)
    assert not bad, f"links to a redirect: {bad[:5]}"
    assert not pages_ - unlinked - reached, f"pages no link reaches: {sorted(pages_ - unlinked - reached)}"


def test_a_projects_kit_is_on_its_settings_with_how_far_off_it_is_and_an_upgrade(golem, page, monkeypatch):
    from golem import kits

    sign_in(page)
    assert "Its first job&#39;s plan step chooses one." in page.get("/p/trees/settings").text  # on Auto, not chosen yet
    golem.store.update_project("trees", kit="none")
    html = page.get("/p/trees/settings").text
    assert "Put it on a kit" in html and "<option value='Switch the kit to rr-app'>React Router app (rr-app)</option>" in html
    assert "value=kit_switch" in html
    kit = kits.get("rr-app")
    root = golem.workspace.path("trees")
    kits.lay(kit, root, kits.values(kit, slug="trees", name="Trees", summary="x", url="u", widget="w", platform="linux/arm64"))
    package = json.loads((root / "package.json").read_text())
    package["dependencies"]["left-pad"] = "1.3.0"
    (root / "package.json").write_text(json.dumps(package))
    (root / "app/custom").mkdir()
    (root / "app/custom/board.ts").write_text("export const a = 1;\n" * 400)
    golem.store.update_project("trees", kit="rr-app", kit_version=kit.version)
    html = page.get("/p/trees/settings").text
    assert f"React Router app (rr-app {kit.version})" in html and "packages the kit doesn&#39;t have: left-pad" in html
    assert re.search(r"[1-9]\d?% of its app code is custom", html) and "Upgrade to" not in html  # on golem's version
    golem.store.update_project("trees", kit_version="0.0.1")
    html = page.get("/p/trees/settings").text
    assert f"Upgrade to {kit.version}</button>" in html and "action='/p/trees/ask'" in html and "value=kit_upgrade" in html


def test_the_kits_tab_lists_golems_and_installed_kits_and_installs_one(golem, page, tmp_path):
    from test_kits import kit_repo

    html = page.get("/settings/kits").text
    assert "<a href='/settings/kits/rr-app'><b>React Router app</b></a> <span class=badge>golem&#39;s</span>" in html
    assert "Install a kit" not in html  # signed out: read only
    kit = page.get("/settings/kits/rr-app").text
    assert "<span class=label>react-router</span>" in kit and "golem&#39;s own: it comes with golem" in kit and "Remove" not in kit
    assert "## 0.1.0" in kit  # its version's changelog section
    sign_in(page)
    said = act(page, action="kit-install", value=str(kit_repo(tmp_path)), tag="v0.1.0")
    assert "Installed%20Tiny%20%28tiny%200.1.0%29" in said
    html = page.get("/settings/kits").text
    assert "<a href='/settings/kits/tiny'><b>Tiny</b></a> <span class=badge>installed</span>" in html
    golem.store.update_project("trees", kit="tiny")
    assert "Trees%20%3Cb%3E%20is%20built%20on%20tiny" in act(page, action="kit-remove", value="tiny")
    golem.store.update_project("trees", kit="none")
    assert "Remove</button>" in page.get("/settings/kits/tiny").text
    assert "Removed%20the%20Tiny%20kit" in act(page, action="kit-remove", value="tiny")
    assert "golem%27s%20own%20kits%20stay" in act(page, action="kit-remove", value="rr-app")
    assert page.get("/settings/kits/tiny").status_code == 404


def test_a_step_killed_for_memory_says_it_retries_when_and_can_go_now(golem, page):
    from golem.harness import OOM
    from golem.store import later
    from datetime import timedelta

    sign_in(page)
    job = page.job
    start(golem, job, "mvp")
    mvp = by_name(golem, job, "mvp")
    golem.store.update_step(mvp.id, state="pending", error=f"{OOM}: golem's 2 GB memory cap was full; 3 processes killed.")
    golem.store.update_job(job.id, state="parked", attempts=1, retry_at=later(timedelta(minutes=1)))
    html = page.get(f"/p/trees/jobs/{job.id}").text
    assert "<span class='badge running'>Retrying</span>" in html  # under way, not red: nothing's wrong for good
    assert "Killed for memory. Trying mvp again" in html and "(try 2 of 4)." in html
    assert ">Retry now</button>" in html
    assert "Killed for memory. Trying mvp again" in page.get("/").text  # on Now too
    steps = golem.store.steps(job.id)
    assert web._state(golem.store, golem.store.job(job.id), steps) == "retrying mvp (try 2 of 4): killed for memory"  # what agents read (mcp.py)

    assert "Trying%20job" in act(page, action="retry-now", job=job.id)
    assert (golem.store.job(job.id).state, golem.store.job(job.id).attempts, golem.store.job(job.id).retry_at) == ("queued", 1, None)
    assert "isn%27t%20waiting%20to%20try%20again" in act(page, action="retry-now", job=job.id)
    assert ">Retry now</button>" not in page.get(f"/p/trees/jobs/{job.id}").text


def test_a_stopped_job_resumes_on_the_step_it_was_on(golem, page):
    from golem.control import RESUMED

    sign_in(page)
    job = page.job
    start(golem, job, "mvp")
    golem.scheduler.prepare(golem.store.job(job.id))  # mvp under way
    act(page, action="kill", job=job.id)
    html = page.get(f"/p/trees/jobs/{job.id}").text
    assert ">Resume</button>" in html and ">Stop job</button>" not in html

    assert "Resumed%20job" in act(page, action="job-resume", job=job.id)
    resumed, mvp = golem.store.job(job.id), by_name(golem, job, "mvp")
    assert (resumed.state, resumed.attempts) == ("queued", 0)
    assert (mvp.state, mvp.started_at, mvp.ended_at, mvp.error) == ("pending", None, None, RESUMED)
    assert plan.current(golem.store.steps(job.id)).id == mvp.id  # where it carries on
    assert "Only%20a%20stopped%20job" in act(page, action="job-resume", job=job.id)
    html = page.get(f"/p/trees/jobs/{job.id}").text
    assert ">Resume</button>" not in html and ">Stop job</button>" in html


def test_a_trial_arm_or_staged_change_once_stopped_stays_stopped(golem, page):
    sign_in(page)
    job = page.job
    golem.store.update_job(job.id, state="killed", staged=1)
    assert ">Resume</button>" not in page.get(f"/p/trees/jobs/{job.id}").text
    assert "staged%20change%20can%27t%20be%20resumed" in act(page, action="job-resume", job=job.id)
    assert golem.store.job(job.id).state == "killed"
