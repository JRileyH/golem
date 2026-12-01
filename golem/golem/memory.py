"""Emet: golem's memory of how to work on a project, and of golem's work everywhere.

A golem was brought to life by *emet*, truth, written on its forehead; rub out a letter and it
reads *met*, dead. golem's memories keep it working only while they're true.

What a run knows is its prompt, its repo and golem's memory, never something an earlier run left
where golem can't see it: Claude Code's own memory is off for every run golem starts
(harness.model_env), and what a run leaves in Claude Code's user-level configuration is moved
out of the way before the next (quarantine).

What a run looked at is read from its log: the files it read, with what they cost in context,
and the commands it ran (Claude Code's stream-json, as watch.py reads it; OpenCode's is rewritten
into the same shape, opencode.py). golem tells from it which memories were opened, and
`memorybaseline.py` how much of a project's past runs went on reading its docs.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .glance import _text

# What Claude Code loads into every run from its user-level configuration besides settings, which
# workers don't load (harness.py: --setting-sources): instructions, and things that bring their
# own. golem writes none of them. One there was left by a run, for every run after it to follow:
# a memory outside golem's, that nothing tends and the Architect can't see.
USER_INSTRUCTIONS = ("CLAUDE.md", "rules", "skills", "agents", "commands", "output-styles")


def quarantine(config: Path, into: Path) -> list[str]:
    """Move what runs left in Claude Code's user-level configuration (USER_INSTRUCTIONS, in
    `config`) into `into`, out of every later run's way; the names moved. An empty file or
    folder is left: it says nothing."""
    moved = []
    for name in USER_INSTRUCTIONS:
        path = config / name
        try:
            said = path.stat().st_size > 0 if path.is_file() else any(p.is_file() for p in path.rglob("*"))
            if not said:
                continue
            into.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(into / name))
        except OSError:  # gone meanwhile (another run moved it), or never there
            continue
        moved.append(name)
    return moved


@dataclass(frozen=True)
class Read:
    """A file a run read with its Read tool, and how many characters came back into its context."""

    path: str
    chars: int


def reads(events: list[dict]) -> list[Read]:
    """Each file the run read, in order. A subagent's reads count: they're in its context too."""
    asked: dict[str, str] = {}  # a Read call's id -> its file
    found: list[Read] = []
    for event in events:
        content = (event.get("message") or {}).get("content") if isinstance(event.get("message"), dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if event.get("type") == "assistant" and block.get("type") == "tool_use" and block.get("name") == "Read":
                data = block.get("input") if isinstance(block.get("input"), dict) else {}
                if data.get("file_path"):
                    asked[str(block.get("id"))] = str(data["file_path"])
            elif event.get("type") == "user" and block.get("type") == "tool_result":
                path = asked.pop(str(block.get("tool_use_id")), None)
                if path is not None and not block.get("is_error"):
                    found.append(Read(path, len(_text(block.get("content")))))
    return found


def commands(events: list[dict]) -> list[str]:
    """Each shell command the run ran: a file read with `cat` or `sed` shows only here."""
    found = []
    for event in events:
        if event.get("type") != "assistant":
            continue
        content = (event.get("message") or {}).get("content") if isinstance(event.get("message"), dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Bash":
                data = block.get("input") if isinstance(block.get("input"), dict) else {}
                if data.get("command"):
                    found.append(str(data["command"]))
    return found
