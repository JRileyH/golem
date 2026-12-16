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
