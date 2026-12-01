"""golem's upkeep of a project's memories: rubbing out the letter that turns emet into met (memory.py).

Each night (a project's `upkeep` setting, at kv `upkeep_at`, UTC), or when the Architect presses
Run now on its Memory tab, and only with nothing under way on the project, a hidden job keeps its
memories true:

1. **Golem's code checks them, for free** (`checkup`), on a tree of the project at main: the
   memories workers flagged as wrong, those golem can't read right, those naming files that are
   gone, those nobody has opened and nothing they're about has changed in a month (cold), always
   ones past the index's budget, and, when golem has changed since the last run, those naming
   golem's tools. It also puts back any memory the Architect asked back from its tombstone.
2. **Only if there's something to judge, a small agent judges it** (prompts/upkeep.md): keep,
   rewrite, merge, split, change its scope, retire, or say a test should hold it. It edits
   nothing but docs/memory/.
3. **Golem's code lands it**: golem's lint checks the memories (lint.check_memory), each retired
   one leaves a tombstone with why, and the commit goes straight to main (workspace.push_memory),
   memories alone, never forced. CI runs on it like any commit, but nothing is deployed, and a
   staged change isn't built again for it (workspace.moved).

What it found and did, each with why, is the run's report on the Memory tab (memory_upkeeps).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import engine, lint, memory, workflows
from .harness import VERDICT_SCHEMA
from .store import ACTIVE, INTERNAL, LOOKS, UPKEEP, UPKEEPS, Job, Store

AT = "08:00"  # when it runs each night, UTC, unless kv upkeep_at says otherwise
COLD = timedelta(days=30)  # unopened and untouched this long, a local memory may be about nothing now
TURNS = 60
PRIORITY = -1000  # behind everything else
TOOLS_RE = re.compile(r"\bgolem-[a-z]+\b|\bgolem (?:memory|report|deploy)\b")  # golem's own tools, named in a memory
ACTIONS = {
    "keep": "kept",
    "rewrite": "rewritten",
    "merge": "merged",
    "split": "split",
    "scope": "rescoped",
    "retire": "retired",
    "test": "proposed as a test",
    "put back": "put back",
}
REQUEST = "Keep the memories of {slug} true"
TITLE = "Memory upkeep"
MD = """## upkeep

Weigh what golem's check of the project's memories found (prompts/upkeep.md has it).
"""
SCHEMA = {
    **VERDICT_SCHEMA,
    "properties": {
        **VERDICT_SCHEMA["properties"],
        "actions": {
            "type": "array",
            "description": "What you did about each memory you weighed, one entry each",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "the memory's name"},
                    "action": {"type": "string", "enum": [a for a in ACTIONS if a != "put back"]},
                    "why": {"type": "string", "description": "why, in a sentence: what you checked and what you found"},
                    "into": {"type": "string", "description": "merge: the memory it went into; split: the new ones, comma-separated"},
                    "test": {"type": "string", "description": "test: what the test would check"},
                },
                "required": ["name", "action", "why"],
            },
        },
    },
}


# --- the code's check ---------------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    """Something about one memory for the agent to weigh."""

    name: str
    kind: str  # flagged | misread | gone | cold | over | golem
    detail: str
    flags: tuple[int, ...] = ()  # the flags it weighs, marked seen once it has


@dataclass
class Checkup:
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # what's off on the code's side: not upkeep's to fix
    restores: list[str] = field(default_factory=list)  # retired memories the Architect asked back

    def flags(self) -> list[int]:
        return [i for f in self.findings for i in f.flags]


def checkup(entries: list[memory.Entry], c: lint.Checkout, signals: dict[str, dict], flags: list[dict], tombstones: dict[str, dict],
            at: datetime, golem_changed: bool = False, budget: int = memory.BUDGET) -> Checkup:  # fmt: skip
    """What golem's code finds to weigh in a project's memories (`entries`, read from the checkout
    `c` of its main), from what it has seen of them: nothing but reading."""
    found = Checkup(restores=sorted(name for name, t in tombstones.items() if t.get("restore")))
    names = {e.name for e in entries}
    flagged: dict[str, list[dict]] = {}
    for f in flags:
        if f["name"] in names:
            flagged.setdefault(f["name"], []).append(f)
    for e in entries:
        add = lambda kind, detail, ids=(): found.findings.append(Finding(e.name, kind, detail, tuple(ids)))  # noqa: E731
        if e.name in flagged:
            add("flagged", " · ".join(f"“{f['why']}” (job {f['job_id']})" if f.get("job_id") else f"“{f['why']}”" for f in flagged[e.name]),
                [f["id"] for f in flagged[e.name]])  # fmt: skip
        if e.problems:
            add("misread", "; ".join(e.problems))
        gone = [p for p in e.paths if not lint._there(p, c.files)] + [t for t in e.enforced_by if not lint._there(t.split("::")[0], c.files)]
        if gone:
            add("gone", "names what isn't in the repo: " + ", ".join(gone))
        seen = signals.get(e.name) or {}
        born = _born(e, seen)  # not knowing how old it is, it isn't cold
        if e.scope == "local" and born and _older(born, at) and _older(seen.get("last_opened"), at) and _older(seen.get("last_touched"), at):
            add("cold", f"not opened in {COLD.days} days, and nothing it's about changed in {COLD.days} days")
        if golem_changed and TOOLS_RE.search(f"{e.summary}\n{e.body}"):
            add("golem", "it names golem's tools, and golem has changed since the last upkeep: does it still hold?")
    always = [e for e in entries if e.scope == "always"]
    if len(always) > budget:
        strength = memory.strength(signals)
        for e in sorted(always, key=lambda e: (strength(e), e.name))[: len(always) - budget]:
            found.findings.append(Finding(e.name, "over", f"one of {len(always)} always memories, past the {budget} every prompt lists: the weakest"))
    anchored = set()
    for name in c.files:
        if name.startswith("docs/") or name.rsplit(".", 1)[-1].lower() in ("md", "markdown", "txt", "rst"):
            continue
        text = c.text(name)
        if text is None or "memory:" not in text:
            continue
        for m in lint.ANCHOR_RE.finditer(text):
            if m.group(1) in names:
                anchored.add(m.group(1))
            elif m.group(1) in tombstones:
                found.notes.append(f"{name} points at `{m.group(1)}`, which was retired: a change there can drop the comment")
            elif "-" in m.group(1) and m.group(1) not in c.memories:
                found.notes.append(f"{name} points at `{m.group(1)}`, which isn't a memory (golem's lint asks the next change to fix it)")
    found.notes += [f"{e.name} is local, but no `memory:` comment in the code points at it" for e in entries
                    if e.scope == "local" and e.name not in anchored and not e.enforced_by]  # fmt: skip
    return found


def _born(e: memory.Entry, seen: dict) -> str | None:
    """When a memory was written: its `since`'s date, else when golem first saw it."""
    m = re.match(r"\s*(\d{4}-\d{2}-\d{2})", e.since)
    return m.group(1) if m else seen.get("first_seen")


def _older(when: str | None, at: datetime) -> bool:
    """Whether a time (ISO, or a date) is longer ago than COLD, or never was."""
    if not when:
        return True
    try:
        then = datetime.fromisoformat(when if "T" in when else when + "T00:00:00+00:00")
    except ValueError:
        return False
    return at - then > COLD


def dossier(found: Checkup, entries: list[memory.Entry], signals: dict[str, dict], tombstones: dict[str, dict]) -> str:
    """What the agent is given to weigh: each memory with something found, its findings and what
    golem has seen of it, then the tombstones (so a memory isn't written back as it was retired)."""
    by = {e.name: e for e in entries}
    parts = []
    for name in dict.fromkeys(f.name for f in found.findings):
        e, s = by[name], signals.get(name) or {}
        said = "\n".join(f"- {f.kind}: {f.detail}" for f in found.findings if f.name == name)
        seen = (f"listed in {s.get('shown', 0)} prompts, opened {s.get('opened', 0)} times (last {(s.get('last_opened') or 'never')[:10]}), "
                f"about code changed {s.get('touched', 0)} times (last {(s.get('last_touched') or 'never')[:10]}), flagged {s.get('flagged', 0)} times")  # fmt: skip
        whose = " It records the Architect's own call." if e.by == "architect" else ""
        parts.append(f"### {name} ({e.kind}, {e.scope}), docs/memory/{name}.md\n\n{said}\n\nWhat golem has seen of it: {seen}.{whose}")
    retired = [f"- {name}: {t['summary']} (retired: {t['why']})" for name, t in sorted(tombstones.items()) if not t.get("restore")]
    if retired:
        parts.append("### Retired before\n\n" + "\n".join(retired))
    return "\n\n".join(parts)


# --- when it runs -------------------------------------------------------------------------


def threshold(now: datetime, at: str = AT) -> datetime:
    """The latest time of day `at` (HH:MM, UTC) at or before `now`."""
    hour, minute = (int(x) for x in (at if re.fullmatch(r"\d{1,2}:\d{2}", at or "") else AT).split(":"))
    today = now.replace(hour=hour % 24, minute=minute % 60, second=0, microsecond=0)
    return today if today <= now else today - timedelta(days=1)


def idle(store: Store, slug: str) -> bool:
    """Nothing under way on the project that could ship: questions and proposals never push, and a
    staged change or a trial's arm waiting on the Architect doesn't move."""
    for j in store.jobs(ACTIVE, limit=1000):
        if j.slug != slug or j.start in LOOKS:
            continue
        if j.state == "waiting" and (j.staged == "staged" or store.on_trial(j)):
            continue
        return False
    return True


def due(store: Store, now: datetime, spare: bool) -> tuple[str, int | None] | None:
    """The next project whose memories are due a run, and the run it was asked for as (None for a
    nightly one): asked for with Run now, or nightly and not run since the last `upkeep_at`. Only
    when golem has nothing else to do and no upkeep is under way, and the project is idle."""
    if store.jobs(("queued", "parked"), limit=1) or (not spare and store.jobs(("running",), limit=1)):
        return None
    if any(j.state in ACTIVE for j in store.jobs_from(UPKEEP, limit=20)):
        return None
    since = threshold(now, store.get("upkeep_at") or AT).isoformat(timespec="seconds")
    for project in store.projects():
        if project.upkeep not in UPKEEPS[1:] or not idle(store, project.slug):
            continue
        runs = store.upkeeps(project.slug, limit=5)
        asked = next((r for r in runs if r["state"] == "asked"), None)
        if asked:
            return project.slug, asked["id"]
        if project.upkeep == "nightly" and not any(r["created_at"] >= since for r in runs):
            return project.slug, None
    return None


# --- its hidden job -----------------------------------------------------------------------

CHECK, APPLY = "upkeep-check", "upkeep-apply"  # golem's own blocks round the agent (engine.CODE, GOLEMS)


def graph() -> dict:
    """An upkeep job's agent block, then End (silent); golem's own blocks go round it (snapshot)."""
    return workflows.build([{"agent": "upkeep", "turns": TURNS, "turn": "none"}, "end"], MD, False, {})


def snapshot() -> dict:
    """Its copy of its workflow: golem's check first, which goes to the agent with something to
    judge, straight to landing with only memories to put back, or to End; the agent then to landing."""

    def nothing_to_open(key: str) -> engine.Sub:
        raise engine.GraphError("an upkeep has no containers")

    snap = engine.flatten(engine.Sub("upkeep", TITLE, graph()), UPKEEP, nothing_to_open)
    nodes, edges = snap["nodes"], snap["edges"]
    end = next(nid for nid, n in nodes.items() if n["type"] == "end")
    for kind in (CHECK, APPLY):
        nodes[kind] = {"id": kind, "type": kind, "ref": kind, "path": "", "name": kind}
    edges[CHECK] = {"judge": "upkeep", "apply": APPLY, "quiet": end}
    edges["upkeep"] = {port: APPLY for port in edges["upkeep"]}
    edges[APPLY] = {"next": end}
    snap["start"] = CHECK
    return snap


def start(store: Store, slug: str, run: int) -> Job:
    """The hidden job for a run of a project's upkeep, on golem's own project: it takes no turn and
    is never listed with the project's jobs."""
    store.internal_project()
    job = store.add_job(INTERNAL, "change", REQUEST.format(slug=slug), "upkeep", priority=PRIORITY, title=TITLE, start=UPKEEP)
    snap = snapshot()
    store.update_job(job.id, worktree=0, workflow="upkeep", mode=store.get("triage_mode") or "", graph=json.dumps(snap), graph_hash=engine.digest(snap))
    store.update_upkeep(run, state="running", job_id=job.id)
    return store.job(job.id)


def of(job: Job) -> str:
    """The project an upkeep job keeps the memories of."""
    m = re.search(r"of (\S+) true$", job.request)
    return m.group(1) if m else ""


def actions(raw: object) -> list[dict]:
    """What the agent said it did, each memory's action with why, kept to what upkeep can do."""
    found = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict) or item.get("action") not in ACTIONS or item.get("action") == "put back":
            continue
        made = {k: " ".join(str(item.get(k) or "").split())[:600] for k in ("name", "action", "why", "into", "test")}
        if memory.NAME_RE.match(made["name"]):
            found.append(made)
    return found[:200]


def test_proposal(action: dict) -> dict:
    """A proposal for a test that holds what a memory says better than the memory can (proposals.collect)."""
    return {"title": f"A test for what the memory {action['name']} says", "gain": f"golem's tests check what {action['name']} says, "
            "so no worker has to remember it.", "changes": [action.get("test") or action["why"]], "saw": action["why"], "size": "small"}  # fmt: skip


def report(actions: list[dict]) -> str:
    """What a run did, in a line: "1 rewritten, 2 kept"."""
    counts: dict[str, int] = {}
    for a in actions:
        counts[a.get("action", "")] = counts.get(a.get("action", ""), 0) + 1
    return ", ".join(f"{n} {ACTIONS.get(a, a)}" for a, n in counts.items()) or "nothing changed"
