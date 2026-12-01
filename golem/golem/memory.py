"""Emet: golem's memory of how to work on a project, and of golem's work everywhere.

A golem was brought to life by *emet*, truth, written on its forehead; rub out a letter and it
reads *met*, dead. golem's memories keep it working only while they're true.

This part reads what a run looked at, from its log: the files it read, with what they cost in
context, and the commands it ran. golem tells from it which memories were opened, and
`memorybaseline.py` how much of a project's past runs went on reading its docs.

Pure: events in (Claude Code's stream-json, as watch.py reads them; OpenCode's are rewritten into
the same shape, opencode.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from .glance import _text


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
