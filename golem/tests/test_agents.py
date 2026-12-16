"""Agent keys: made once, kept only as a hash, each with what it may do (agents.py)."""

from __future__ import annotations

import pytest

from golem import agents
from golem.agents import AgentKeyError


def test_a_key_is_shown_once_and_kept_only_as_its_hash(golem):
    record, key = agents.make(golem.store, "  Laptop  ", "read")
    assert key.startswith(agents.PREFIX) and len(key) > 40
    assert record.name == "Laptop" and record.hint == key[-4:] and record.used_at is None
    dump = "\n".join(golem.store.db.iterdump())
    assert key not in dump and key[len(agents.PREFIX):] not in dump  # nothing a worker can read has it
    found = agents.find(golem.store, key)
    assert found is not None and found.id == record.id and golem.store.agent_key(record.id).used_at


def test_wrong_keys_find_nothing(golem):
    _, key = agents.make(golem.store, "Laptop", "full")
    for wrong in ("", key[:-1], key + "x", key[len(agents.PREFIX):], "Bearer " + key, agents.PREFIX + "x" * 300):
        assert agents.find(golem.store, wrong) is None


def test_names_and_levels_are_checked(golem):
    agents.make(golem.store, "Laptop", "read")
    with pytest.raises(AgentKeyError, match="already"):
        agents.make(golem.store, "laptop", "read")
    with pytest.raises(AgentKeyError, match="Name it"):
        agents.make(golem.store, "<script>", "read")
    with pytest.raises(AgentKeyError, match="Pick"):
        agents.make(golem.store, "Desk", "admin")


def test_levels_change_and_keys_go(golem):
    record, key = agents.make(golem.store, "Laptop", "read")
    assert not agents.can_ask(record) and not agents.can_steer(record)
    agents.set_level(golem.store, record.id, "held")
    record = golem.store.agent_key(record.id)
    assert agents.can_ask(record) and not agents.can_steer(record)
    agents.set_level(golem.store, record.id, "full")
    assert agents.can_steer(golem.store.agent_key(record.id))
    assert "can't any more" in agents.revoke(golem.store, record.id)
    assert agents.find(golem.store, key) is None
    with pytest.raises(AgentKeyError):
        agents.revoke(golem.store, record.id)


# --- Settings → Agents -----------------------------------------------------------------------

from starlette.testclient import TestClient  # noqa: E402

from golem.web import COOKIE, create_app  # noqa: E402


def settings_app(golem) -> TestClient:
    return TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")


def sign_in(client) -> None:
    r = client.post("/login", data={"password": "pw", "back": "/"}, follow_redirects=False)
    assert r.status_code == 303 and COOKIE in r.cookies


def test_a_key_is_made_on_settings_and_shown_only_on_the_page_that_made_it(golem):
    app = settings_app(golem)
    assert "Sign in" in app.get("/settings/agents").text and "Make a key" not in app.get("/settings/agents").text
    r = app.post("/settings/agents", data={"name": "Laptop", "level": "held"}, follow_redirects=False)
    assert r.status_code == 303 and not golem.store.agent_keys()  # signed out: nothing made
    sign_in(app)
    assert "No keys yet." in app.get("/settings/agents").text
    r = app.post("/settings/agents", data={"name": "Laptop", "level": "held"}, headers={"Origin": "https://evil.example"}, follow_redirects=False)
    assert r.status_code == 303 and not golem.store.agent_keys()  # from another site: nothing made
    r = app.post("/settings/agents", data={"name": "Laptop", "level": "held"}, follow_redirects=False)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"  # the page itself: the key is in no address
    (made,) = golem.store.agent_keys()
    key = next(w for w in r.text.replace("<", " ").replace(">", " ").split() if w.startswith("golem_") and w.endswith(made.hint))
    assert agents.find(golem.store, key).name == "Laptop" and made.level == "held"
    assert "claude mcp add --transport http golem https://golem.unlaunched.dev/mcp --header" in r.text
    assert "Read, and ask with my OK" in r.text
    again = app.get("/settings/agents")
    assert key not in again.text and "Laptop" in again.text and "Used " in again.text
    parts = app.get("/settings/agents?parts=keys").json()
    assert "Laptop" in parts["keys"] and key not in parts["keys"]  # what a refresh swaps: never the key's card
    r = app.post("/settings/agents", data={"name": "laptop", "level": "read"})
    assert "already" in r.text and len(golem.store.agent_keys()) == 1


def test_a_keys_level_changes_and_it_can_be_deleted(golem):
    app = settings_app(golem)
    sign_in(app)
    made, key = agents.make(golem.store, "Laptop", "read")
    r = app.post("/act", data={"action": "agent-key-level", "value_id": made.id, "value": "full", "back": "/settings/agents"}, follow_redirects=False)
    assert "steer" in r.headers["location"] and golem.store.agent_key(made.id).level == "full"
    r = app.post("/act", data={"action": "agent-key-level", "value_id": made.id, "value": "root", "back": "/settings/agents"}, follow_redirects=False)
    assert "Pick" in r.headers["location"] and golem.store.agent_key(made.id).level == "full"
    r = app.post("/act", data={"action": "agent-key-delete", "value": made.id, "back": "/settings/agents"}, follow_redirects=False)
    assert "can%27t%20any%20more" in r.headers["location"] and agents.find(golem.store, key) is None
    rpc = app.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers={"Authorization": f"Bearer {key}"})
    assert rpc.status_code == 401
