"""golem's MCP server (mcp.py): an agent session with a key reads golem and, as its key allows, asks and steers."""

from __future__ import annotations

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
