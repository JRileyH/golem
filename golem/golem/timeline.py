"""How a job's time went, from the Architect's request until golem's part of it was done: its time
to live, and what it went on.

Golem's part is done when the job first gets to a pick (a trial's arm, ready to compare) or a promote
(a staged change, its preview up), or else when it ends. What it spent waiting on the Architect on
the way (a check-in, options to pick from, a question a run asked) isn't golem's: it's taken out and
counted apart. The rest goes in segments, each moment in the first of these that it fits:

- an agent run: the step's name (change, review, docs, fix…)
- one of golem's own steps: its label (CI, deploy, lint…)
- inside an agent step but between its runs, or parked: `retries` (after a failure, or a usage limit)
- anything else: `queue` (waiting for a worker, its project's turn, or golem between steps)

The job's states over time (store.job_states) tell waiting on the Architect and parked apart from
the rest; a job from before they were kept has only its steps' and runs' times to go by.

Pure: a job, its steps, runs and states in; a JobTime out.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from . import glance, plan
from .glance import Glance
from .store import Job, Step

QUEUE = "queue"
RETRIES = "retries"
YOU = "you"  # waiting on the Architect: not golem's time
STOPS = ("pick", "promote")  # golem's part is done once a job gets to one of these
SHIPS = ("change", "new", "adopt")  # where jobs that build something start (store.STARTS): not questions or proposals
DEAD = ("error", "limit", "max_turns")  # run outcomes that didn't finish their step (killed: the Architect stopped it)
# Size bands, by the lines a change's building steps changed (lockfiles aside): at most this many.
SMALL, MEDIUM = 60, 400
BANDS = ("small", "medium", "large")
MAKES = ("build", "design")  # stages whose commits are the change itself; review, docs and fixes come after it


@dataclass
class StepTime:
    step: Step
    label: str  # what it's called (plan.label)
    stage: str  # the stage block it's a visit to (build, review, docs, fix…); "" for golem's own steps
    seconds: float  # an agent step: its runs' time; golem's: from its start to its end
    runs: list[dict]
    glance: Glance | None  # its runs' glances as one (glance.merged)
    model: str  # its last run's model and effort ("opus/high"); "" for golem's own steps

    @property
    def lines(self) -> int | None:
        return self.step.lines

    @property
    def makes(self) -> bool:
        """Whether its commits are the change itself (MAKES), not a review's, the docs or a fix."""
        return self.stage in MAKES or (not self.stage and plan.CLASSES.get(self.label) == "build")

    @property
    def dead(self) -> list[dict]:
        """Its runs that ended without finishing it."""
        return [r for r in self.runs if r["outcome"] in DEAD]


@dataclass
class JobTime:
    job: Job
    steps: list[StepTime]  # those that began before golem's part was done
    stop: str  # ISO: when golem's part was done
    seconds: float  # golem's part, without waiting on the Architect: its time to live
    waiting: float  # waiting on the Architect along the way
    segments: dict[str, float]  # golem's part, by segment
    cost: float  # its runs', at API prices
    shipped: bool  # False: it was stopped or failed before golem's part was done

    @property
    def lines(self) -> int | None:
        """Lines the change itself changed: its building steps' (MAKES); None if none of them says."""
        made = [s.lines for s in self.steps if s.makes]
        known = [n for n in made if n is not None]
        return sum(known) if known else None

    @property
    def band(self) -> str:
        """small, medium or large, by its lines; "" if they aren't known."""
        n = self.lines
        if n is None:
            return ""
        return "small" if n <= SMALL else "medium" if n <= MEDIUM else "large"


def of(job: Job, steps: list[Step], runs: list[dict], states: list[tuple[str, str]]) -> JobTime | None:
    """How the job's time went; None while golem's part of it is still under way."""
    stop, shipped = _stop(job, steps)
    if not stop:
        return None
    start, end = _t(job.created_at), _t(stop)
    nodes = (plan.snapshot(job) or {}).get("nodes") or {}
    by_step: dict[int, list[dict]] = {}
    for r in runs:
        if r["step_id"]:
            by_step.setdefault(r["step_id"], []).append(r)
    before = [s for s in steps if s.started_at and _t(s.started_at) <= end]  # times are to the second: a quick step can start as it ends

    you = [(_t(s.started_at), _end(s, end)) for s in before if s.kind in plan.ASKS]
    spans = _spans(states, end)
    you += spans.get("waiting", [])
    parked = spans.get("parked", [])
    work: list[tuple[float, float, str]] = []  # agent runs, labelled
    golems: list[tuple[float, float, str]] = []  # golem's own steps
    agents: list[tuple[float, float]] = []  # agent steps, start to end
    timed = []
    for s in before:
        label = plan.label(s)
        if s.kind == "agent":
            mine = by_step.get(s.id, [])
            agents.append((_t(s.started_at), _end(s, end)))
            ranges = [(_t(r["started_at"]), _t(r["ended_at"])) for r in mine]
            work += [(a, b, label) for a, b in ranges]
            glances = [g for r in mine if (g := Glance.from_json(r.get("glance")))]
            stage = (nodes.get(s.node_id) or {}).get("stage") or ""
            model = mine[-1]["model"] if mine else ""
            timed.append(StepTime(s, label, stage, _union(ranges), mine, glance.merged(glances), model))
        elif s.kind not in plan.ASKS:
            golems.append((_t(s.started_at), _end(s, end), label))
            timed.append(StepTime(s, label, "", _end(s, end) - _t(s.started_at), [], None, ""))

    segments: dict[str, float] = {}
    edges = sorted({start, end, *(t for a, b in you + parked + agents for t in (a, b)),
                    *(t for a, b, _ in work + golems for t in (a, b))})  # fmt: skip
    for a, b in zip(edges, edges[1:]):
        if b <= start or a >= end or b <= a:
            continue
        a, b = max(a, start), min(b, end)
        mid = (a + b) / 2
        label = _which(mid, you, work, golems, agents, parked)
        segments[label] = segments.get(label, 0.0) + (b - a)
    waiting = segments.pop(YOU, 0.0)
    cost = sum(r["cost_usd"] or 0.0 for r in runs if _t(r["started_at"]) < end)
    return JobTime(job, timed, stop, sum(segments.values()), waiting, segments, cost, shipped)


def run_seconds(run: dict) -> float:
    """How long a run that ended ran."""
    return max(_t(run["ended_at"]) - _t(run["started_at"]), 0.0)


def _which(t: float, you, work, golems, agents, parked) -> str:
    if any(a <= t < b for a, b in you):
        return YOU
    if hit := next((label for a, b, label in work if a <= t < b), None):
        return hit
    if hit := next((label for a, b, label in golems if a <= t < b), None):
        return hit
    if any(a <= t < b for a, b in agents) or any(a <= t < b for a, b in parked):
        return RETRIES
    return QUEUE


def _stop(job: Job, steps: list[Step]) -> tuple[str, bool]:
    """When golem's part of the job was done, and whether it got there (rather than being stopped
    or failing first); "" while it's under way."""
    if at := next((s.started_at for s in steps if s.kind in STOPS and s.started_at), None):
        return at, True
    if job.state in ("done", "failed", "killed"):
        ended = [s.ended_at for s in steps if s.ended_at]
        return max(ended, default=job.updated_at), job.state == "done"
    return "", False


def _spans(states: list[tuple[str, str]], end: float) -> dict[str, list[tuple[float, float]]]:
    """Each state's stretches of time, up to `end`."""
    found: dict[str, list[tuple[float, float]]] = {}
    for (state, at), nxt in zip(states, [*states[1:], None]):
        a, b = _t(at), min(_t(nxt[1]) if nxt else end, end)
        if b > a:
            found.setdefault(state, []).append((a, b))
    return found


def _union(ranges: list[tuple[float, float]]) -> float:
    total, reach = 0.0, None
    for a, b in sorted(ranges):
        if reach is None or a > reach:
            total += b - a
            reach = b
        elif b > reach:
            total += b - reach
            reach = b
    return total


def _end(step: Step, end: float) -> float:
    return min(_t(step.ended_at), end) if step.ended_at else end


def _t(at: str) -> float:
    return datetime.fromisoformat(at).timestamp()
