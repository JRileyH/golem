"""Agent access: keys that let the Architect's own agent sessions use golem as they do from the web app.

The Architect is often in an agent session about something else (Claude Code in another repo, say) when
they want a change to one of golem's projects, or want to know how one is going. Rather than have that
session write a prompt for them to paste into a project's Ask box, they give it a key, and it talks to
golem's MCP server (mcp.py) at golem.<base domain>/mcp, with the key as its bearer token.

Each key is made on Settings → Agents, named for where it's used, and shown once. What it may do is its
level (LEVELS), which the Architect can change at any time:

- **read**: everything golem knows, as the web app shows it to the Architect: projects, jobs and their
  steps, the conversation, proposals, reports. Nothing changes.
- **held**: that, and asking for something on a project. The job waits on Now as an Ask card (Needs you,
  pushed to their devices) until the Architect starts it or turns it down (`held`): for a session no one
  is watching, or one reading pages it can't trust.
- **full**: that, and asks start at once, as if typed on the project's page. And it can do what the
  Architect does with a job: reply to what it asks or send it a note, approve a check-in or a pick, move
  it in the queue, stop it, pause and resume a project. Deleting, upgrading and golem's own settings stay
  in the web app.

Only each key's SHA-256 is kept, never the key: workers run as golem's user and can read its database,
so a key kept whole would be every run's. A key is long and random, so a plain hash is enough. A job an
agent asked for says which key asked (Job.asked_by), on its page and in the MCP server's answers.
"""

from __future__ import annotations

import hashlib
import re
import secrets

from .store import AgentKey, Job, Store, now

PREFIX = "golem_"  # every key starts with it, so one pasted where it shouldn't be is easy to spot (and to scan for)
LEVELS = {
    "read": "Read only",
    "held": "Read, and ask with my OK",
    "full": "Read, ask and steer",
}
NAME_CHARS = 40
NAME_RE = re.compile(r"[\w .'-]{1,40}")


class AgentKeyError(Exception):
    """Something wrong with a key the Architect is making or changing, said for them."""


def make(store: Store, name: str, level: str) -> tuple[AgentKey, str]:
    """A new key: its record, and the key itself, to show the Architect once."""
    name = " ".join(name.split())
    if not NAME_RE.fullmatch(name):
        raise AgentKeyError(f"Name it for where it's used, like Laptop: letters, digits and spaces, at most {NAME_CHARS} characters.")
    if level not in LEVELS:
        raise AgentKeyError("Pick what it may do.")
    if any(k.name.lower() == name.lower() for k in store.agent_keys()):
        raise AgentKeyError(f"There's a key called {name} already.")
    key = PREFIX + secrets.token_urlsafe(32)
    return store.add_agent_key(name, level, digest(key), key[-4:]), key


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def find(store: Store, key: str) -> AgentKey | None:
    """The key's record if it's one of golem's, noting that it was used. The lookup is by its hash, so
    nothing about a wrong key is compared character by character."""
    if not key.startswith(PREFIX) or len(key) > 200:
        return None
    found = store.agent_key_by_hash(digest(key))
    if found is not None:
        store.update_agent_key(found.id, used_at=now())
    return found


def set_level(store: Store, key_id: int, level: str) -> str:
    found = store.agent_key(key_id)
    if found is None:
        raise AgentKeyError("That key is gone.")
    if level not in LEVELS:
        raise AgentKeyError("Pick what it may do.")
    store.update_agent_key(found.id, level=level)
    return f"{found.name}: {LEVELS[level].lower()}."


def revoke(store: Store, key_id: int) -> str:
    found = store.agent_key(key_id)
    if found is None:
        raise AgentKeyError("That key is gone.")
    store.delete_agent_key(found.id)
    return f"Deleted the {found.name} key: agents using it can't any more."


def can_ask(key: AgentKey) -> bool:
    return key.level in ("held", "full")


def can_steer(key: AgentKey) -> bool:
    return key.level == "full"


def held(job: Job) -> bool:
    """Waiting on the Architect's OK to start: asked for by an agent with a held key."""
    return bool(job.held) and job.state == "waiting"
