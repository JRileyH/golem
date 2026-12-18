"""golem's MCP server (mcp.py): an agent session with a key reads golem and, as its key allows, asks and steers."""

from __future__ import annotations

import asyncio
import json

import pytest
from starlette.testclient import TestClient

from golem import agents
from golem.web import create_app

BASE = "https://golem.unlaunched.dev"


@pytest.fixture
def app(golem):
    golem.store.add_project("trees", "Trees", "Flashcards of trees")
    golem.store.add_project("birds", "Birds", "Birdsong quiz")
    return TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url=BASE)


def key(golem, level: str = "read", name: str = "Laptop") -> str:
    return agents.make(golem.store, name, level)[1]


def rpc(app, token: str | None, method: str, params: dict | None = None, id: int = 1, headers: dict | None = None):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    return app.post("/mcp", json={"jsonrpc": "2.0", "id": id, "method": method, "params": params or {}}, headers=h | (headers or {}))


def call(app, token: str, tool: str, **arguments) -> tuple[object, bool]:
    """A tool's answer (its JSON, parsed, or its text) and whether it's an error."""
    r = rpc(app, token, "tools/call", {"name": tool, "arguments": arguments})
    assert r.status_code == 200, r.text
    result = r.json()["result"]
    text = result["content"][0]["text"]
    try:
        return json.loads(text), result.get("isError", False)
    except ValueError:
        return text, result.get("isError", False)


def tools(app, token: str) -> set[str]:
    return {t["name"] for t in rpc(app, token, "tools/list").json()["result"]["tools"]}


def test_only_a_key_gets_in(golem, app):
    token = key(golem)
    assert rpc(app, None, "ping").status_code == 401
    assert "Bearer" in rpc(app, None, "ping").headers["www-authenticate"]
    assert rpc(app, "golem_not-a-key", "ping").status_code == 401
    assert app.post("/mcp", json={}, headers={"Authorization": token}).status_code == 401  # a bearer token, said so
    assert rpc(app, token, "ping").json() == {"jsonrpc": "2.0", "id": 1, "result": {}}
    # a browser on another site can't use a key it found
    assert rpc(app, token, "ping", headers={"Origin": "https://evil.example"}).status_code == 403
    assert rpc(app, token, "ping", headers={"Origin": BASE}).status_code == 200
    # and on the projects host, there's no such thing
    other = TestClient(app.app, base_url="https://projects.unlaunched.dev")
    assert rpc(other, token, "ping").status_code == 404


def test_the_protocol(golem, app):
    token = key(golem)
    init = rpc(app, token, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}).json()
    assert init["result"]["protocolVersion"] == "2025-06-18" and init["result"]["serverInfo"]["name"] == "golem"
    assert "tools" in init["result"]["capabilities"] and "Architect" in init["result"]["instructions"]
    newer = rpc(app, token, "initialize", {"protocolVersion": "2099-01-01"}).json()["result"]["protocolVersion"]
    assert newer == "2025-11-25"  # golem's latest, for the client to take or leave
    note = app.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers={"Authorization": f"Bearer {token}"})
    assert note.status_code == 202 and not note.content
    assert rpc(app, token, "resources/list").json()["error"]["code"] == -32601
    assert rpc(app, token, "tools/call", {"name": "nope"}).json()["error"]["code"] == -32602
    assert app.get("/mcp", headers={"Authorization": f"Bearer {token}"}).status_code == 405  # no event stream
    bad = app.post("/mcp", content=b"{nope", headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == -32700
    assert rpc(app, token, "ping", headers={"MCP-Protocol-Version": "1999-01-01"}).status_code == 400
    batch = app.post("/mcp", json=[{"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/x"},
                                   {"jsonrpc": "2.0", "id": 2, "method": "ping"}], headers={"Authorization": f"Bearer {token}"})  # fmt: skip
    assert [a["id"] for a in batch.json()] == [1, 2]


def test_a_read_key_lists_only_what_reads(golem, app):
    listed = rpc(app, key(golem), "tools/list").json()["result"]["tools"]
    assert {"golem_status", "list_projects", "get_project", "list_jobs", "get_job", "get_step", "read_conversation"} <= {t["name"] for t in listed}
    assert all(t["annotations"]["readOnlyHint"] for t in listed)
    get_job = next(t for t in listed if t["name"] == "get_job")
    assert get_job["inputSchema"]["required"] == ["job_id"] and get_job["inputSchema"]["properties"]["job_id"]["type"] == "integer"


def test_reading_projects_jobs_and_steps(golem, app):
    token = key(golem)
    job = golem.store.add_job("trees", "change", "add a quiz mode", "change", title="Quiz Mode")
    golem.store.add_message("trees", "architect", "add a quiz mode", job_id=job.id)
    projects, _ = call(app, token, "list_projects")
    assert {p["slug"] for p in projects} == {"trees", "birds"}
    assert next(p for p in projects if p["slug"] == "trees")["site"] == "https://trees.unlaunched.dev/"
    status, _ = call(app, token, "golem_status")
    assert [j["id"] for j in status["up_next"]] == [job.id] and status["web_app"] == BASE
    project, _ = call(app, token, "get_project", project="trees")
    assert project["latest_jobs"][0]["title"] == "Quiz Mode"
    found, _ = call(app, token, "get_job", job_id=job.id)
    assert found["request"] == "add a quiz mode" and found["steps"] and found["page"] == f"{BASE}/p/trees/jobs/{job.id}"
    assert found["conversation"][0] == {"who": "architect", "at": found["conversation"][0]["at"], "text": "add a quiz mode", "job_id": job.id}
    golem.scheduler.ensure_steps(job)
    step = golem.store.steps(job.id)[0]
    golem.store.update_step(step.id, state="done", summary="Planned it.")
    got, error = call(app, token, "get_step", step_id=step.id)
    assert not error and got["summary"] == "Planned it." and got["job"]["id"] == job.id
    jobs, _ = call(app, token, "list_jobs", project="trees", which="finished")
    assert jobs == []
    jobs, _ = call(app, token, "list_jobs", which="active", limit="5")  # a number as a string is fine
    assert [j["id"] for j in jobs] == [job.id]


def test_a_tool_says_what_was_wrong(golem, app):
    token = key(golem)
    said, error = call(app, token, "get_project", project="nope")
    assert error and "list_projects" in said
    said, error = call(app, token, "get_project")
    assert error and "needs project" in said
    said, error = call(app, token, "get_job", job_id="seven")
    assert error and "integer" in said
    said, error = call(app, token, "list_jobs", which="some")
    assert error and "one of" in said
    said, error = call(app, token, "get_project", project="trees", extra=1)
    assert error and "takes no extra" in said
    said, error = call(app, token, "get_project", project="golem")  # golem's own, which has no pages
    assert error


# --- asking and steering -------------------------------------------------------------------------

from test_flow import by_label  # noqa: E402

from golem import plan  # noqa: E402
from golem.web import COOKIE  # noqa: E402


def asks(golem, title: str = "Quiz Mode", workflow: str = "change") -> None:
    golem.harness.script = by_label({"request": [{"jobs": [{"workflow": workflow, "title": title}]}]})


def signed_in(app):
    r = app.post("/login", data={"password": "pw", "back": "/"}, follow_redirects=False)
    assert r.status_code == 303 and COOKIE in r.cookies
    return app


def test_what_each_level_lists_and_may_do(golem, app):
    read, held, full = key(golem, "read", "A"), key(golem, "held", "B"), key(golem, "full", "C")
    assert "ask" not in tools(app, read) and "reply" not in tools(app, read)
    assert "ask" in tools(app, held) and "reply" not in tools(app, held) and "stop_job" not in tools(app, held)
    assert {"ask", "reply", "approve", "move_job", "stop_job", "resume_job", "pause_project"} <= tools(app, full)
    assert "resume_job" not in tools(app, held)
    said, error = call(app, read, "ask", project="trees", text="add a quiz")
    assert error and "can't ask" in said and "Settings → Agents" in said
    said, error = call(app, held, "pause_project", project="trees", paused=True)
    assert error and "can't steer" in said and not golem.store.project("trees").paused
    stop = next(t for t in rpc(app, full, "tools/list").json()["result"]["tools"] if t["name"] == "stop_job")
    assert stop["annotations"] == {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False}
    release = next(t for t in rpc(app, full, "tools/list").json()["result"]["tools"] if t["name"] == "ask")["inputSchema"]["properties"]["release"]
    assert release["enum"] == ["staged", "live"]


def test_a_full_keys_ask_starts_at_once(golem, app):
    asks(golem)
    token = key(golem, "full", "Laptop")
    got, error = call(app, token, "ask", project="trees", text="Add a quiz mode: ten cards, a score at the end.")
    assert not error and got["said"].startswith("Started job")
    job = golem.store.job(got["job"]["id"])
    assert job.state == "queued" and not job.held and job.asked_by == "Laptop" and job.title == "Quiz Mode"
    assert got["job"]["asked_by_agent"] == "Laptop"
    assert golem.store.job_messages(job.id)[0].text.startswith("Add a quiz mode")  # its activity starts with what was asked
    assert golem.scheduler.pick(at="9999").id == job.id


def test_a_held_keys_ask_waits_for_the_architects_ok(golem, app):
    asks(golem)
    token = key(golem, "held", "Laptop")
    got, error = call(app, token, "ask", project="trees", text="Add a quiz mode")
    assert not error and "Architect's OK" in got["said"] and got["job"]["held"]
    job = golem.store.job(got["job"]["id"])
    assert job.state == "waiting" and job.held and golem.scheduler.pick(at="9999") is None  # nothing starts it
    pushed = golem.store.job_messages(job.id)[-1]
    assert pushed.who == "golem" and pushed.notify and "Laptop key" in pushed.text
    status, _ = call(app, token, "golem_status")
    assert status["needs_the_architect"][0]["waiting_for"].startswith("The Architect's OK")
    # no agent can OK it, even with a full key
    said, error = call(app, key(golem, "full", "Desk"), "reply", job_id=job.id, text="go")
    assert error and "only they give" in said and golem.store.job(job.id).held
    # Now shows it under Needs you, with its answers
    signed_in(app)
    html = app.get("/").text
    assert "asked for this with the Laptop key" in html and "Start it</button>" in html and "Turn it down</button>" in html
    assert "Needs you" in html
    pane = app.get(f"/p/trees/jobs/{job.id}").text
    assert "Start it</button>" in pane and "Waiting for your OK to start" in pane
    r = app.post("/act", data={"action": "held-start", "job": job.id, "back": "/"}, follow_redirects=False)
    assert "Started%20job" in r.headers["location"]
    job = golem.store.job(job.id)
    assert job.state == "queued" and not job.held and golem.scheduler.pick(at="9999").id == job.id
    r = app.post("/act", data={"action": "held-start", "job": job.id, "back": "/"}, follow_redirects=False)
    assert "any%20more" in r.headers["location"]


def test_turning_down_an_agents_ask_or_starting_it_with_a_note(golem, app):
    asks(golem)
    token = key(golem, "held", "Laptop")
    first, _ = call(app, token, "ask", project="trees", text="Make it purple")
    asks(golem, "Dark Mode")
    second, _ = call(app, token, "ask", project="birds", text="Add dark mode")
    signed_in(app)
    app.post("/act", data={"action": "held-turn-down", "job": first["job"]["id"], "back": "/"})
    assert golem.store.job(first["job"]["id"]).state == "killed"
    r = app.post("/act", data={"action": "note", "job": second["job"]["id"], "value": "and keep the logo", "back": "/"}, follow_redirects=False)
    assert "started%20it" in r.headers["location"]
    job = golem.store.job(second["job"]["id"])
    assert job.state == "queued" and not job.held and golem.store.pending_notes(job.id)[-1][1] == "and keep the logo"


def test_steering_a_job(golem, app):
    token = key(golem, "full")
    trees = golem.store.add_job("trees", "change", "quiz", "change")
    birds = golem.store.add_job("birds", "change", "songs", "change")
    said, error = call(app, token, "move_job", job_id=birds.id, where="first")
    assert not error and golem.store.next_job(at="9999").id == birds.id
    said, error = call(app, token, "pause_project", project="birds", paused=True)
    assert not error and golem.store.project("birds").paused
    call(app, token, "pause_project", project="birds", paused=False)
    golem.store.update_job(trees.id, state="waiting")
    said, error = call(app, token, "reply", job_id=trees.id, text="use oak first")
    assert not error and "Picking the job back up" in said and golem.store.pending_notes(trees.id)[-1][1] == "use oak first"
    said, error = call(app, token, "approve", job_id=trees.id)
    assert error and "isn't waiting on a check-in" in said
    said, error = call(app, token, "stop_job", job_id=birds.id)
    assert not error and golem.store.job(birds.id).state == "killed"
    said, error = call(app, token, "stop_job", job_id=birds.id)
    assert error and "finished" in said
    said, error = call(app, token, "resume_job", job_id=birds.id)  # a stopped job starts again
    assert not error and said.startswith(f"Resumed job {birds.id}") and golem.store.job(birds.id).state == "queued"
    said, error = call(app, token, "resume_job", job_id=birds.id)
    assert error and "isn't stopped" in said
    golem.store.update_job(birds.id, state="parked", attempts=2, retry_at="9999")  # between tries at a failed step
    said, error = call(app, token, "resume_job", job_id=birds.id)
    assert not error and said == f"Trying job {birds.id} again now." and golem.store.job(birds.id).state == "queued"


def test_approving_a_checkin(golem):
    """A new project's first job stops at its check-in for the Architect to try it: a full key approves it."""
    from test_flow import new_project, verdict

    asyncio.run(new_project(golem, [verdict("done")] * 3))
    asyncio.run(golem.finish())
    job = golem.store.jobs()[0]
    checkin = plan.current(golem.store.steps(job.id))
    assert job.state == "waiting" and checkin.kind == "checkin"
    app = TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url=BASE)
    token = key(golem, "full")
    got, _ = call(app, token, "get_job", job_id=job.id)
    assert got["waiting_for"].startswith("The Architect to try it")
    said, error = call(app, token, "approve", job_id=job.id)
    assert not error and said == "Approved." and golem.store.step(checkin.id).state == "done"
    assert golem.store.job(job.id).state == "queued"
