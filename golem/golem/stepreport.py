"""A report the Architect asks for (reports.py, source `architect`): from the sheet of a step that
was stopped or failed (one that hung for good, say), with what they saw if they like, a small
agent reads that step's logs and writes one report about golem itself, for golem's triage.

The job belongs to golem's own project (store.INTERNAL) and is one agent block, `report`, built
here as triage's is (triage.py), so nothing that touches a repo can ever be wired into it. It
runs in triage's mode (the Architect's setting on the Reports page) with few turns, in a scratch
directory, and reads what golem knows of the step (written out there as step.json), the job's
logs, and golem's source and process files. Its verdict is the report: golem files it where the
step was, with what the Architect said, and says so in that job's activity. One report a step: while one is
being written, or once it's filed, the sheet says so instead of offering another.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import engine, plan, reports, workflows
from .glance import Glance
from .harness import VERDICT_SCHEMA
from .store import ACTIVE, INTERNAL, REPORT, Job, Report, Step, Store

# A report job's request: the step it's about on the first line, then what the Architect said.
REQUEST = "Report what went wrong at step #{}"
TITLE = "Report a step's trouble to golem's triage"
TURNS = 40
SAID_CHARS = 2000  # of what the Architect said
REPORTABLE = ("stopped", "failed")  # a step's states the Architect can ask for a report on
SOURCE = Path(__file__).resolve().parent  # golem's source as it runs: read-only in the image

# The report block's own text: prompts/report-step.md says the rest, around the step.
MD = """\
A report about golem itself, which the Architect asked for, from a step's logs.

## report

Read the step's logs, find what went wrong and what in golem let it, and write one report for
golem's triage (prompts/report-step.md has the step and the rest)."""

# The report step's verdict: a step verdict, and the report.
SCHEMA = {
    **VERDICT_SCHEMA,
    "properties": {
        **VERDICT_SCHEMA["properties"],
        "report": {
            "type": "object",
            "properties": {
                "kind": {"enum": list(reports.KINDS)},
                "impact": {"enum": list(reports.IMPACTS)},
                "summary": {"type": "string", "description": "What went wrong, in one line in the past tense"},
                "detail": {"type": "string", "description": "What happened, with the evidence; what it cost; what in golem caused or allowed it; what would have helped"},
            },
            "required": ["kind", "impact", "summary", "detail"],
            "additionalProperties": False,
        },
    },
}


def graph() -> dict:
    """The report job's workflow: its one agent block, then End (silent: golem says what it filed)."""
    return workflows.build([{"agent": "report", "turns": TURNS, "turn": "none"}, "end"], MD, False, {})


def snapshot() -> dict:
    """A report job's own copy of its workflow, as a job keeps one (engine.flatten)."""

    def nothing_to_open(key: str) -> engine.Sub:
        raise engine.GraphError("a report has no containers")

    return engine.flatten(engine.Sub("report", "Report", graph()), REPORT, nothing_to_open)


def reportable(job: Job, step: Step) -> bool:
    """Whether the Architect can ask for a report on a step: one of their projects' that was
    stopped or failed. golem's own jobs report nothing: it'd be reports about reports."""
    return bool(step.id) and step.job_id == job.id and step.state in REPORTABLE and job.slug != INTERNAL


def start(store: Store, step: Step, said: str) -> Job:
    """A report job on golem's own project about the step, with what the Architect said, its copy
    of its workflow taken now. It works in a scratch directory, not a tree."""
    store.internal_project()
    request = REQUEST.format(step.id) + (f"\n\n{said.strip()[:SAID_CHARS]}" if said.strip() else "")
    job = store.add_job(INTERNAL, "change", request, "report", title=TITLE, start=REPORT)
    snap = snapshot()
    mode = store.get("triage_mode") or ""  # triage's mode: what the Architect set for golem's looks at itself
    return store.update_job(job.id, worktree=0, workflow="report", mode=mode, graph=json.dumps(snap), graph_hash=engine.digest(snap))


_ABOUT = re.compile(r"step #(\d+)")


def step_of(job: Job) -> int:
    """The step a report job is about, from its request; 0 if it doesn't say."""
    found = _ABOUT.search(job.request.split("\n", 1)[0])
    return int(found[1]) if found else 0


def said_of(job: Job) -> str:
    """What the Architect said about the step as they asked, "" if nothing."""
    return job.request.split("\n\n", 1)[1].strip() if "\n\n" in job.request else ""


def under_way(store: Store, step_id: int) -> Job | None:
    """The report job writing one about the step, if one is."""
    return next((j for j in store.jobs_from(REPORT, limit=200) if j.state in ACTIVE and step_of(j) == step_id), None)


def filed(store: Store, step_id: int) -> Report | None:
    """The report the Architect asked for about the step, once it's filed."""
    return next((r for r in store.reports(source="architect", limit=1000) if r.step_id == step_id), None)


def facts(store: Store, job: Job, step: Step, said: str) -> dict:
    """What golem knows of the step, for the report's worker: where it was, how it ended, its runs
    (each one's log, how it ended and what golem saw of its time and trouble: glance.py)."""
    project = store.project(job.slug)
    runs = []
    for r in store.runs(job.id):
        if r["step_id"] != step.id:
            continue
        g = Glance.from_json(r.get("glance"))
        seen = {k: v for k, v in json.loads(g.to_json()).items() if not k.endswith("_public")} if g else {}
        runs.append({k: r.get(k) for k in ("id", "phase", "model", "outcome", "num_turns", "started_at", "ended_at", "log_path")} | {"glance": seen})
    return {
        "architect_said": said or "(nothing)",
        "project": {"slug": job.slug, "name": project.name if project else job.slug},
        "job": {"id": job.id, "title": plan.title(job), "request": job.request[:1500], "state": job.state, "workflow": job.workflow},
        "step": {"id": step.id, "label": plan.label(step), "kind": step.kind, "name": step.name, "position": step.position,
                 "state": step.state, "started_at": step.started_at, "ended_at": step.ended_at, "summary": step.summary,
                 "error": step.error, "problem": (step.problem or "")[:2000]},  # fmt: skip
        "runs": runs,
    }


def write_facts(path: Path, found: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found, indent=2))


def collect(raw: object, said: str) -> dict | None:
    """The report a report job returned, checked as a worker's is (reports.make), what the
    Architect said put first in its detail; None if it gave none golem can take."""
    if not isinstance(raw, dict):
        return None
    try:
        made = reports.make(raw.get("kind"), raw.get("impact"), raw.get("summary") or "", raw.get("detail") or "")
    except reports.Invalid:
        return None
    if said:
        made["detail"] = f"The Architect said: {said}\n\n{made['detail']}"[: reports.DETAIL_CHARS + SAID_CHARS]
    return made


def announcement(r: Report, label: str, triage_on: bool, dev: bool = True) -> str:
    """What golem says in the job's activity once it's filed the report. On a box that isn't a
    golem dev's there's no triage: the Architect sends it to golem's maintainers, if they like."""
    if not dev:
        return f"Filed report #{r.id} about {label}: {r.summary} Send it to golem's maintainers from the Reports page, if you like."
    after = (
        "Triage reads it first, the next time golem's idle, an hour from now at the soonest."
        if triage_on
        else "Triage is off, so it waits on the Reports page until you turn it on."
    )
    return f"Filed report #{r.id} about {label}, for golem's triage: {r.summary} {after}"
