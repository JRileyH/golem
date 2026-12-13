"""The Architect's notes to a step while it runs: an inbox folder per job, open only while one of
its runs that can hear them is going.

A note sent to a job under way (control.note) is kept in the database as always, and, when its
job's inbox is open, also put there as `<note id>.md`. The run's Claude Code runs `golem inbox`
after each tool call (harness.HOOKS): it takes what's there, renames each to `<id>.heard`, and
hands the notes to the agent ahead of whatever it does next. Once the run ends, golem reads which
were heard (`heard`) and counts them as given to that step, like the notes in its prompt. A note
nobody heard (the run ended first, or the worker can't hear: OpenCode's) goes to the next step.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

NOTE, HEARD = ".md", ".heard"

HEADING = """\
The Architect sent you this while you work on this step. It comes first: read it before your next
move, and change what you're doing if it says to. It may save you work, or a mistake."""


def open_(folder: Path) -> None:
    """Open the inbox for a run: empty, so only what's sent during it is heard in it."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)


def close(folder: Path) -> list[int]:
    """Close the inbox once the run ends: the ids of the notes it heard."""
    ids = heard(folder)
    shutil.rmtree(folder, ignore_errors=True)
    return ids


def is_open(folder: Path) -> bool:
    return folder.is_dir()


def post(folder: Path, note_id: int, text: str) -> bool:
    """Put a note in the inbox, if it's open. Written aside and moved in, so `take` never reads half."""
    if not is_open(folder):
        return False
    part = folder / f"{note_id}.part"
    try:
        part.write_text(text)
        part.rename(folder / f"{note_id}{NOTE}")
    except FileNotFoundError:  # it closed just then: the note waits for the next step
        return False
    return True


def take(folder: Path) -> list[str]:
    """The notes waiting, oldest first, each marked heard as it's taken."""
    if not is_open(folder):
        return []
    taken = []
    for path in sorted(folder.glob(f"*{NOTE}"), key=_id):
        try:
            text = path.read_text()
            path.rename(path.with_suffix(HEARD))
        except FileNotFoundError:  # taken by another hook at the same moment
            continue
        taken.append(text)
    return taken


def heard(folder: Path) -> list[int]:
    return sorted(i for p in folder.glob(f"*{HEARD}") if (i := _id(p))) if is_open(folder) else []


def hook_output(notes: list[str]) -> str:
    """What Claude Code's PostToolUse hook prints to put the notes before the agent's next move."""
    quoted = "\n\n".join("\n".join(f"> {line}".rstrip() for line in note.splitlines()) for note in notes)
    context = f"{HEADING}\n\n{quoted}"
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}})


def _id(path: Path) -> int:
    try:
        return int(path.stem)
    except ValueError:
        return 0
