"""Emet: golem's memory of how to work on a project, and of golem's work everywhere.

A golem was brought to life by *emet*, truth, written on its forehead; rub out a letter and it
reads *met*, dead. golem's memories keep it working only while they're true.

**A memory is a file:** one lesson, decision or fact, with a few fields saying what it is and what
it's about (skills/memory.md has the format workers write). A project's are in its repo,
`docs/memory/<name>.md`, so they go with its branches, and deleting code deletes its memory in
the same commit. golem's own, for every project, are in its state (Settings.memory); a project in
a vacuum has its own, starting empty. One file each, so two changes adding memories never
conflict, and golem, not a worker, puts the index together.

**What a step sees:** the index, the summary of each memory every step should know (`scope:
always`), within a budget per tier. The rest (`scope: local`) are each about one part of the code
and are reached there: a `memory: <name>` comment at the code, or `golem memory for <path>`
(cli.py). An agent pays for a memory only where it matters.

**What golem sees of them** is kept in its database, never in the files, so nothing a run does
there is a commit: each memory shown in a prompt, opened by a run (`golem memory show`, or its
file read), touched (a change merged that changed what it's about) or flagged as wrong. golem
observes these; it never asks a worker what helped (a counterfactual it can't know, so it would
make one up). Upkeep (upkeep.py) reads them nightly to keep a project's memories true and small. Each job's are kept a row
each too, with how a run opened a memory and the files it wrote, edited or deleted (snapshot), for
the job's page (stories): where workers lean on memory, and where it fails them.

What a run knows is its prompt, its repo and golem's memory, never something an earlier run left
where golem can't see it: Claude Code's own memory is off for every run golem starts
(harness.model_env), and what a run leaves in Claude Code's user-level configuration is moved
out of the way before the next (quarantine).

Standard library only: `golem memory` (cli.py) reads memories from a worker's shell.
"""

from __future__ import annotations

import fnmatch
import hashlib
import re
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path

from .glance import _text

FOLDER = "docs/memory"  # a project's memories, in its repo
TIERS = ("project", "golem")
KINDS = {
    "rule": "do this, or don't",
    "gotcha": "a trap: something that doesn't work as you'd think",
    "decision": "a choice made, and why",
    "preference": "the Architect's taste, or what they want to approve",
    "fact": "how things are: a limit, another system",
}
SCOPES = ("always", "local")
BY = ("worker", "architect", "upkeep")
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SUMMARY_CHARS = 120
BODY_WORDS = 150  # about: a longer one is two memories, or a story to cut
BUDGET = 30  # index lines per tier: past it the strongest show, and upkeep is due
LISTS = ("paths", "enforced_by")


@dataclass(frozen=True)
class Entry:
    """A memory as written. `problems` says what's wrong with how it's written: it's still read,
    as well as it can be. golem's lint holds back a push of a project's with one (lint.py), and
    upkeep finds any that got through (upkeep.py)."""

    name: str
    tier: str
    kind: str = "fact"
    scope: str = "local"  # a memory that doesn't say is reached where it's about, never in every prompt
    summary: str = ""
    body: str = ""
    paths: tuple[str, ...] = ()
    enforced_by: tuple[str, ...] = ()
    by: str = "worker"
    since: str = ""
    problems: tuple[str, ...] = ()

    @property
    def gist(self) -> str:
        """Its summary, as the index shows it: one line, cut to SUMMARY_CHARS."""
        line = " ".join((self.summary or _first_sentence(self.body)).split())
        return line if len(line) <= SUMMARY_CHARS else line[: SUMMARY_CHARS - 1].rstrip() + "…"


# --- reading the files ----------------------------------------------------------------------


def frontmatter(text: str) -> tuple[dict[str, str | list[str]], str] | None:
    """The fields between a file's opening `---` lines, and the body after them; None if it has
    none. YAML's simple cases only (`key: value`, lists as `[a, b]` or `- a` lines), which is all
    the format uses, so nothing outside the standard library is needed to read it."""
    lines = text.lstrip("﻿").splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        return None
    fields: dict[str, str | list[str]] = {}
    key = ""
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s*-\s+(.*)$", line)
        if item and key and isinstance(fields.get(key), list):
            fields[key].append(_unquote(item.group(1)))
            continue
        key, colon, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not colon or not key:
            continue
        if value.startswith("[") and value.endswith("]"):
            fields[key] = [_unquote(v) for v in value[1:-1].split(",") if v.strip()]
        elif not value:
            fields[key] = []  # a list on the lines below, or nothing
        else:
            fields[key] = _unquote(value)
    return fields, "\n".join(lines[end + 1 :]).strip()


def parse(text: str, name: str, tier: str) -> Entry:
    """A memory from its file's text (`name` from the file's name)."""
    found = frontmatter(text)
    if found is None:
        return Entry(name, tier, body=text.strip(), problems=("no fields: it doesn't start with a --- block (skills/memory.md)",))
    fields, body = found
    problems = []

    def one(key: str, allowed: Iterable[str] | None, default: str, required: bool = True) -> str:
        value = fields.get(key, "")
        value = value if isinstance(value, str) else ", ".join(value)
        if not value:
            if allowed is not None and required:
                problems.append(f"no {key}")
            return default
        if allowed is not None and value not in allowed:
            problems.append(f"{key} {value!r} isn't one of {', '.join(allowed)}")
            return default
        return value

    def many(key: str) -> tuple[str, ...]:
        value = fields.get(key, [])
        return tuple(v for v in ([value] if isinstance(value, str) else value) if v)

    said = one("name", None, name)
    if said != name:
        problems.append(f"its name says {said!r} but its file is {name}.md")
    if not NAME_RE.match(name):
        problems.append(f"{name!r} isn't lowercase words joined by hyphens")
    entry = Entry(
        name, tier, kind=one("kind", KINDS, "fact"), scope=one("scope", SCOPES, "local"), summary=one("summary", None, ""),
        body=body, paths=many("paths"), enforced_by=many("enforced_by"), by=one("by", BY, "worker", required=False), since=one("since", None, ""),
    )  # fmt: skip
    if not entry.summary:
        problems.append("no summary")
    elif len(entry.summary) > SUMMARY_CHARS:
        problems.append(f"its summary is {len(entry.summary)} characters, past {SUMMARY_CHARS}")
    if not body:
        problems.append("no body: say what it is and why")
    elif len(body.split()) > BODY_WORDS * 2:
        problems.append(f"its body is {len(body.split())} words: one lesson is about {BODY_WORDS}")
    if entry.scope == "local" and not entry.paths and tier == "project":
        problems.append("local, but no paths: nothing leads to it")
    return replace(entry, problems=tuple(problems))


def load(folder: Path | None, tier: str) -> list[Entry]:
    """Every memory in a folder, by name. Its README, if it has one, isn't a memory."""
    if folder is None or not folder.is_dir():
        return []
    found = []
    for path in sorted(folder.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        try:
            found.append(parse(path.read_text(errors="replace"), path.stem, tier))
        except OSError:
            continue
    return found


def find(entries: Iterable[Entry], name: str) -> Entry | None:
    return next((e for e in entries if e.name == name), None)


# --- what a step sees -----------------------------------------------------------------------


@dataclass(frozen=True)
class Index:
    text: str  # for the step's prompt
    shown: dict[str, list[str]] = field(default_factory=dict)  # by tier: the memories it lists
    over: dict[str, int] = field(default_factory=dict)  # by tier: always-memories past the budget, left out


LEGACY = ("docs/lessons.md", "docs/decisions.md")  # where a project kept its memory before, until it's moved


def index(
    tiers: dict[str, list[Entry]], budget: int = BUDGET, strength: Callable[[Entry], float] = lambda e: 0.0, legacy: str = "",
    older: Iterable[str] = (),
) -> Index:  # fmt: skip
    """The memories every step should know, a line each, tier by tier (TIERS): past `budget` in a
    tier, the strongest (`strength`, from what golem has seen of them). Until they're moved into
    memories: `legacy`, golem's lessons file from before, whole; `older`, the project's files
    from before that are still there (LEGACY), for a worker to read as it did."""
    parts, shown, over = [], {}, {}
    heads = {"project": "This project's (`docs/memory/`)", "golem": "golem's, from every project (`$GOLEM_MEMORY_GOLEM`)"}
    for tier in TIERS:
        entries = tiers.get(tier, [])
        always = sorted((e for e in entries if e.scope == "always"), key=lambda e: (-strength(e), e.name))
        listed = sorted(always[:budget], key=lambda e: e.name)
        local = len(entries) - len(always)
        lines = [f"- {e.name} ({e.kind}): {e.gist}" for e in listed] or ["(none yet)"]
        if len(always) > budget:
            lines.append(f"- …and {len(always) - budget} more (`golem memory search <words>`)")
            over[tier] = len(always) - budget
        if local:
            lines.append(f"And {local} about one part of the code each: a `memory: <name>` comment there points at one, "
                         "and `golem memory for <path>...` lists those about files.")  # fmt: skip
        if tier == "project" and (older := [f"`{name}`" for name in older]):
            lines.append(f"Its older lessons and decisions are still in {' and '.join(older)}, until golem moves them into memories: "
                         "read them before you change what they're about, as before.")  # fmt: skip
        parts.append(f"## {heads[tier]}\n\n" + "\n".join(lines))
        shown[tier] = [e.name for e in listed]
    if legacy.strip():
        parts.append("## golem's lessons from before memories (being moved into them)\n\n" + legacy.strip())
    return Index("\n\n".join(parts), shown, over)


# --- finding memories -----------------------------------------------------------------------


def about(entry: Entry, path: str) -> bool:
    """Whether a memory is about a file or folder (`path`, relative to the repo): one of its paths
    is it, holds it, is in it, or matches it as a glob."""
    path = path.strip().removeprefix("./").rstrip("/")
    for p in entry.paths:
        p = p.strip().removeprefix("./").rstrip("/")
        if not p:
            continue
        if path == p or path.startswith(p + "/") or p.startswith(path + "/") or fnmatch.fnmatch(path, p):
            return True
    return False


def touched(entries: Iterable[Entry], changed: Iterable[str]) -> list[str]:
    """The memories about any of the files a change changed: what's about them may have changed with them."""
    changed = list(changed)
    return [e.name for e in entries if any(about(e, path) for path in changed)]


def search(entries: Iterable[Entry], words: str) -> list[Entry]:
    """The memories with every one of `words` in their name, summary, paths or body."""
    wanted = words.lower().split()
    return [e for e in entries if all(w in " ".join((e.name, e.summary, " ".join(e.paths), e.body)).lower() for w in wanted)]


def render(entry: Entry) -> str:
    """A memory in full, as `golem memory show` prints it."""
    fields = [f"{entry.tier} memory {entry.name} ({entry.kind}, {entry.scope})", f"summary: {entry.gist}"]
    if entry.paths:
        fields.append(f"about: {', '.join(entry.paths)}")
    if entry.enforced_by:
        fields.append(f"checked by: {', '.join(entry.enforced_by)}")
    if entry.since:
        fields.append(f"since: {entry.since}" + (" (the Architect's call)" if entry.by == "architect" else ""))
    return "\n".join(fields) + "\n\n" + entry.body.strip() + "\n"


# --- what golem sees of them ----------------------------------------------------------------


def opened(events: list[dict], folders: dict[str, Path | None]) -> set[tuple[str, str]]:
    """The memories a run read as files, (tier, name): with its Read tool, or a command naming
    one (`cat docs/memory/x.md`, `cat $GOLEM_MEMORY_GOLEM/x.md`): workers read files with the
    shell more often than not. A glob (`cat docs/memory/*.md`) names none, so it counts for none.
    `golem memory` calls are seen where they're logged (cli.py)."""
    found = set()
    places = {str(f): tier for tier, f in folders.items() if f is not None}  # as given: as the run was told them
    for r in reads(events):
        path = Path(r.path)
        if path.suffix == ".md" and str(path.parent) in places and path.stem.lower() != "readme":
            found.add((places[str(path.parent)], path.stem))
    named = [(re.compile(re.escape(FOLDER) + r"/([a-z0-9-]+)\.md"), "project")]
    named += [(re.compile(r"\$\{?GOLEM_MEMORY_" + tier.upper() + r"\}?/([a-z0-9-]+)\.md"), tier) for tier in TIERS]
    named += [(re.compile(re.escape(folder) + r"/([a-z0-9-]+)\.md"), tier) for folder, tier in places.items()]
    for command in commands(events):
        for pattern, tier in named:
            found |= {(tier, name) for name in pattern.findall(command) if name != "readme"}
    return found


def strength(signals: dict[str, dict]) -> Callable[[Entry], float]:
    """How much a memory has earned its place in the index, from what golem has seen of it: read
    and about what changes, and not flagged as wrong."""

    def of(e: Entry) -> float:
        s = signals.get(e.name) or {}
        return 2 * s.get("opened", 0) + s.get("touched", 0) - 3 * s.get("flagged", 0)

    return of


# --- what a job did with them ---------------------------------------------------------------


def snapshot(folders: dict[str, Path | None]) -> dict[tuple[str, str], str]:
    """Each memory's file as it is, (tier, name) -> a hash of it: taken before a run and after, what
    changed is what the run wrote, edited or deleted, whichever harness ran it and however it wrote."""
    found = {}
    for tier, folder in folders.items():
        if folder is None or not folder.is_dir():
            continue
        for path in folder.glob("*.md"):
            if path.stem.lower() == "readme":
                continue
            try:
                found[(tier, path.stem)] = hashlib.sha1(path.read_bytes()).hexdigest()
            except OSError:
                continue
    return found


def changes(before: dict[tuple[str, str], str], after: dict[tuple[str, str], str]) -> dict[tuple[str, str], str]:
    """What became of each memory between two snapshots: wrote, edited or deleted."""
    found = {key: "wrote" for key in after.keys() - before.keys()}
    found |= {key: "deleted" for key in before.keys() - after.keys()}
    return found | {key: "edited" for key in before.keys() & after.keys() if before[key] != after[key]}


@dataclass
class Story:
    """One memory in a job: the steps whose prompts listed it, and what else happened to it, in
    order: (what, how, step id), what being opened, wrote, edited, deleted, flagged (how: why) or
    touched (the change merged changed what it's about)."""

    tier: str
    name: str
    shown: list[int] = field(default_factory=list)
    did: list[tuple[str, str, int | None]] = field(default_factory=list)


def stories(events: list[dict], flags: list[dict]) -> list[Story]:
    """What a job did with each memory (Store.memory_events, job_memory_flags): those it did more
    with than list first, in the order it first did."""
    rows = [(e["at"], 0, e["id"], e["tier"], e["name"], e["what"], e["how"], e["step_id"]) for e in events]
    rows += [(f["created_at"], 1, f["id"], f["tier"], f["name"], "flagged", f["why"], f["step_id"]) for f in flags]
    found: dict[tuple[str, str], Story] = {}
    done: list[Story] = []
    for _, _, _, tier, name, what, how, step in sorted(rows):
        story = found.setdefault((tier, name), Story(tier, name))
        if what == "shown":
            story.shown += [step] if step not in story.shown else []
            continue
        if not story.did:
            done.append(story)
        story.did.append((what, how, step))
    return done + [s for s in found.values() if not s.did]


# --- what a run read ------------------------------------------------------------------------


@dataclass(frozen=True)
class Read:
    """A file a run read with its Read tool, and how many characters came back into its context."""

    path: str
    chars: int


def reads(events: list[dict]) -> list[Read]:
    """Each file the run read, in order (Claude Code's stream-json, as watch.py reads it;
    OpenCode's is rewritten into the same shape, opencode.py). A subagent's reads count: they're
    in its context too."""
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
    return [s.command for s in shell(events)]


@dataclass(frozen=True)
class Shell:
    """A shell command a run ran, and how many characters it printed into the run's context."""

    command: str
    chars: int


def shell(events: list[dict]) -> list[Shell]:
    """Each shell command the run ran, in order, with what it printed (0 until its result is in)."""
    asked: dict[str, int] = {}  # a call's id -> its place in `found`
    found: list[Shell] = []
    for event in events:
        content = (event.get("message") or {}).get("content") if isinstance(event.get("message"), dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if event.get("type") == "assistant" and block.get("type") == "tool_use" and block.get("name") == "Bash":
                data = block.get("input") if isinstance(block.get("input"), dict) else {}
                if data.get("command"):
                    asked[str(block.get("id"))] = len(found)
                    found.append(Shell(str(data["command"]), 0))
            elif event.get("type") == "user" and block.get("type") == "tool_result" and str(block.get("tool_use_id")) in asked:
                at = asked.pop(str(block.get("tool_use_id")))
                found[at] = Shell(found[at].command, len(_text(block.get("content"))))
    return found


# --- nothing outside golem's memory ---------------------------------------------------------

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


def _unquote(value: str) -> str:
    value = value.strip()
    return value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?])\s", " ".join(text.split()), maxsplit=1)[0] if text else ""
