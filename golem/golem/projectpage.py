"""A project's page: its jobs on one side, the one being looked at on the other.

On the left, the way to ask for something (always a job of its own, with its workflow and mode
picked or left to golem), a line to its Proposals tab while golem's proposals wait, the search,
and its latest jobs and any still under way, newest first, each drawn by its route; or what the
search found (jobhistory.py). On the right, the job: where it is, what it's cost and what it
needs from the Architect (answered right there), a note for its next step, its steps as a list, its
activity (what each block did, notes, questions and replies), and the request and its runs.

On a phone it's one side at a time: the list at /p/<slug>, the job at /p/<slug>/jobs/<id>. The
page refreshes in parts (pages.region).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from . import attachments, jobhistory, memory, modes, plan, route, trials
from .control import resumable
from .conversation import thread
from .jobhistory import Search
from .ledger import Row
from .pages import (LaneData, _count, _hidden, _money, action_form, ask_card, badge, headline, memory_deed, memory_name, memory_tally, region, request_card, route_list,
                    route_strip, trail, working)  # fmt: skip
from .render import Markup, macros
from .store import ACTIVE, INTERNAL, LOOKS, Job, Project, Proposal, Said, Step
from .watch import span

JOBS_SHOWN = 12  # the latest jobs in the list (and any older one still under way); the rest are a search away (jobhistory.py)

T = macros("projectpage.html")


@dataclass
class Picks:
    """What a request on the page can ask for, rather than leave to golem."""

    workflows: list[tuple[str, str]]  # (key, name): changes, then those that only look
    modes: list[tuple[str, str]]  # (key, name): golem's modes (modes.py)


def href(job: Job) -> str:
    """Where a job is shown: its project's page, open on it; golem's own jobs, on the Reports page."""
    return "/reports" if job.slug == INTERNAL else f"/p/{job.slug}/jobs/{job.id}"


def chosen(jobs: list[Job]) -> Job | None:
    """The job a project's page opens on: one waiting on the Architect, else one running, else the next
    to run, else the latest that changed it (else the latest). `jobs`: newest first."""
    for want in ("waiting", "running"):
        if found := next((j for j in jobs if j.state == want), None):
            return found
    return (next((j for j in reversed(jobs) if j.state in ACTIVE), None) or next((j for j in jobs if j.start not in LOOKS), None)
            or (jobs[0] if jobs else None))  # fmt: skip


def layout(project: Project, parts: dict[str, str], lane: LaneData | None, signed_in: bool, picks: Picks,
           focus: str, details: str, links: dict[str, str], search: str = "", ships: bool = True) -> Markup:  # fmt: skip
    """The page around its parts. `focus`: which side a phone shows, "list" or "job"; `links`:
    where it's live and its repo, by name; `search`: the form to search its jobs (jobhistory.form);
    `ships`: whether its changes can be staged, so a request can say how it ships."""
    job_id = None if lane is None or lane.job is None else lane.job.id
    job = ""
    if job_id is not None:
        job = Markup().join([region("head", parts["head"]), region("steps", parts["steps"]), region("activity", parts.get("activity", "")),
                             region("memory", parts.get("memory", "")), details])  # fmt: skip
    return T.layout(focus, project.summary, list(links.items()), ask_form(project, picks, ships) if signed_in else "",
                    region("proposals", parts.get("proposals", "")), search, region("jobs", parts["jobs"]), job_id, job, signed_in)  # fmt: skip


# --- the left: asking, proposals, the jobs ----------------------------------------------------


def ask_form(project: Project, picks: Picks, ships: bool = True) -> Markup:
    """A request: a job of its own (docs/ux decision U11). The text and Ask, then its options folded,
    their summary naming any not left as they are: the workflow (on Auto, golem's pick: the request
    call), the mode (on Auto, the project's default, else golem's: modes.py), another mode to compare
    with (a trial: the request run both ways, trials.py), and how it ships, where `ships` (the
    project's changes can be staged: staged.why_not). A trial ships its pick, so the page's script
    sets Ship aside while Compare with is set. Files can go with it (attachments.py)."""
    return T.ask_form(project.slug, picks.workflows, picks.modes, ships, project.yolo, attachments.field())


def proposals_part(project: Project, waiting: list[Proposal]) -> Markup | str:
    """While golem's proposals wait on the Architect, a line to the Proposals tab (proposalspage.py)."""
    if not waiting:
        return ""
    oldest = sorted(waiting, key=lambda p: p.id)
    titles = ", ".join(p.title for p in oldest[:3]) + ("…" if len(waiting) > 3 else "")
    return T.proposals_part(project.slug, len(waiting), titles)


def jobs_part(lanes: list[LaneData], selected: int | None, flows: dict[str, str], now: datetime, *, count: str = "",
              footer: str = "", query: str = "", search: Search | None = None) -> Markup:  # fmt: skip
    """The jobs, newest first: each its title, workflow, where it is and its route. `count`: what a
    search found, in words; `footer`: the way to more of them; `query`: the search, kept in each
    row's link so it's still there with the job open; `search`: it, to show where in a request its
    words are."""
    asked = bool(search and search.asked)
    if not lanes:
        return T.jobs_part([], "No jobs match." if asked else "No jobs yet.", "", asked, "")
    rows = [
        {"on": x.job.id == selected, "href": href(x.job) + query, "title": plan.title(x.job), "badge": badge(x), "what": what(x, flows),
         "id": x.job.id, "headline": headline(x, now), "excerpt": jobhistory.excerpt(x.job, search) if search else "",
         "route": route_strip(x.job, route.chips(x.job, x.steps), small=True, ahead=3)}
        for x in lanes
    ]  # fmt: skip
    return T.jobs_part(rows, "", count, asked, footer)


def pager(slug: str, found: jobhistory.Found) -> Markup | str:
    """The way to the found jobs' other pages."""
    return T.pager(f"/p/{slug}", found.newer, found.older) if found.newer or found.older else ""


def what(lane: LaneData, flows: dict[str, str]) -> Markup:
    return workflow_words(lane.job, lane.project, flows)


def workflow_words(job: Job, project: Project | None, flows: dict[str, str]) -> Markup:
    """The job's workflow, and its mode unless it's golem's own default (modes.py), in words: "Change, OpenCode free".
    A trial's arm says which, its mode always, and links to the trial (trials.py)."""
    key, mode = plan.workflow_for(job, project)
    found = modes.load().get(mode)
    named = found.name if found else mode  # a mode golem no longer has (cl-trees' "checklist") by its key
    words = flows.get(key) or plan.what(job).capitalize()
    if job.trial:
        return T.workflow_words(words, named, True, trials.address(job.slug, job.trial), trials.label(job))
    return T.workflow_words(words, named, bool(mode and mode != modes.DEFAULT), "", "")


# --- the right: the job ------------------------------------------------------------------------


def head_part(lane: LaneData, flows: dict[str, str], signed_in: bool, now: datetime, cost: Row | None = None) -> Markup:
    """Where the job is and what it needs: its title and state, what it's cost (ledger.py), what
    the running step is doing, what it's waiting on the Architect for (answered here), a note for its next
    step, and its controls."""
    job, back = lane.job, href(lane.job)
    active = job.state in ACTIVE
    answer = plan.last_said(lane.steps) if job.start == "look" and not active else ""
    note = _hidden(action="note", job=job.id, back=back) if signed_in and active and job.state != "waiting" else ""
    controls = ""
    if signed_in and active:
        # its place in golem's one queue, across every project (Control.move), and stopping it
        first = "" if lane.position == 1 else action_form("move", "Move to front of queue", job=job.id, value="first", back=back)
        controls = Markup().join([
            first,
            action_form("move", "Move to back of queue", job=job.id, value="last", back=back),
            action_form("kill", "Stop job", job=job.id, back=back, confirm=f"Stop job {job.id}?", danger=True),
        ])  # fmt: skip
        if job.state == "parked" and job.attempts:  # between tries at a step that failed: the next, now
            controls = action_form("retry-now", "Retry now", job=job.id, back=back) + controls
    elif signed_in and resumable(job):  # stopped: back in the queue, on the step it was on (Control.resume)
        controls = action_form("job-resume", "Resume", job=job.id, back=back)
    return T.head_part(
        lane.color, plan.title(job), badge(lane), what(lane, flows), job.id, headline(lane, now), costs(cost, active) if cost else "",
        answer, working(lane, signed_in, now) if active else "", ask_card(lane, signed_in, back=back), note, controls,
    )  # fmt: skip


def costs(r: Row, active: bool) -> Markup | str:
    """What the job's cost, in a line (ledger.py): usage at API prices, tokens, how long its agents
    ran, its cost by model, and fixes."""
    if not r.runs:
        return ""
    bits = [f"{_money(r.cost)} at API prices", f"{_count(r.tokens_in)} in / {_count(r.tokens_out)} out", f"agents {span(timedelta(seconds=r.agent_seconds))}"]
    if r.cost:
        bits.append(", ".join(f"{m} {round(100 * c / r.cost)}%" for m, c in sorted(r.by_model.items(), key=lambda x: -x[1]) if c))
    if r.fixes:
        bits.append(f"{r.fixes} fix{'es' if r.fixes != 1 else ''}")
    return T.costs(active, " · ".join(bits))


def steps_part(lane: LaneData, signed_in: bool, now: datetime, trace: list[Step]) -> Markup:
    """Its route stood up; for a job from before workflows (it has no copy of one), the way it went."""
    if not lane.job.graph and lane.job.state not in ACTIVE:
        return T.steps_part(True, trail(trace, lane.job))
    return T.steps_part(False, route_list(lane, route.chips(lane.job, lane.steps), signed_in, now))


def activity_part(said: list[Said], signed_in: bool) -> Markup:
    return T.activity_part(signed_in, thread(said, "Nothing said about this job yet.") if signed_in else "")


def memory_part(job: Job, steps: list[Step], told: list[memory.Story]) -> Markup | str:
    """What the job did with memories, step by step (memory.stories): folded, its summary the tally."""
    if not told:
        return ""
    at = {s.id: s for s in steps}
    rows = [
        (memory_name(t), Markup(", ").join(memory_deed(what, how, at.get(step), job) for what, how, step in t.did), len(t.shown))
        for t in told if t.did
    ]  # fmt: skip
    return T.memory_part(job.id, memory_tally(told), rows, [t.name for t in told if not t.did])


def details(job: Job, runs: list[dict], signed_in: bool = False) -> Markup:
    """The request in full (with its files, for the signed-in Architect to open), and the job's agent runs: folded."""
    rows = [
        {"phase": r["phase"], "model": r["model"], "outcome": str(r["outcome"] or "running"), "turns": r["num_turns"] or "",
         "tokens": _tokens(r), "cost": _cost(r), "started": r["started_at"][:16].replace("T", " ")}
        for r in runs
    ]  # fmt: skip
    return T.details(job.id, request_card(job, signed_in), rows)


def _cost(run: dict) -> str:
    """A run's cost: `~` before one worked out from its log (pricing.py), as a run cut short has."""
    if not run["cost_usd"]:
        return ""
    return f"{'~' if run.get('cost_estimated') else ''}${run['cost_usd']:.2f}"


def _tokens(run: dict) -> str:
    if run["input_tokens"] is None and run["output_tokens"] is None:
        return ""
    return f"{run['input_tokens'] or 0:,} / {run['output_tokens'] or 0:,}"
