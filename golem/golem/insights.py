"""What to fix next, and how long golem takes over a change: Insights' numbers. And how long each
kind of step usually takes, and from that, when the steps still to come should happen (Now).

Insights leads with time to live: how long golem takes over a change, from the Architect's request
until it's live (or its preview is up, or it's ready for their pick), without the time it waits on
them (timeline.py). The page opens with what to fix next (fixnext.py): the checks that found time
golem could have saved, most first, each with the lever that would fix it. Below that, where an
average change's time goes and the slowest 10%'s, how much each step varies from change to change,
and the Claude usage, at API prices: the fair weight for how much of the allowance it took.

Once the Architect starts Insights over (`just reset-insights`, resetinsights.py), it counts only
what golem finished after that: the jobs keep their runs and steps, so the time estimates still learn from them.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from statistics import median

from . import fixnext, plan, timeline
from .fixnext import Finding
from .glance import VERSION
from .harness import OOM
from .store import ERRORS_SINCE, OPEN, Job, Step, Store
from .timeline import QUEUE, RETRIES, JobTime
from .watch import span

# Minutes a step takes before golem has timed one of its kind.
GUESS = {"agent": 20, "fix": 15, "setup": 1, "starter": 0.2, "kit-upgrade": 0.2, "kit-switch": 0.2, "push": 0.5, "pr": 0.5, "checks": 4, "merge": 0.5,
         "lint": 0.1, "deploy": 5, "checkin": 0, "choose": 0, "pick": 0, "promote": 0, "alert": 0.1, "sync": 0.5}  # fmt: skip
RECENT = 20  # a kind's estimate is the median of its latest this many steps
UNFINISHED = {"error", "limit", "max_turns", "killed"}  # run outcomes that didn't finish the step
SINCE = "insights_since"  # kv: when the Architect last started Insights over (resetinsights.py); "" or unset for never
REPORTED = "insights:"  # a report the Architect filed from one of Insights' suggestions: its fingerprint starts with this
POINTS = 26  # a trend line has at most this many points
NAMES = {QUEUE: "waiting to go on", RETRIES: "retries and limits"}  # segments as the page says them
BESIDES = {"look": "questions", "propose": "proposals", "triage": "triage", "report": "step reports", "digest": "digests", "upkeep": "memory upkeep",
           "change": "golem's own changes", "new": "golem's own", "adopt": "golem's own"}  # other jobs, by where they started


def kind(step: Step) -> str:
    """What steps are grouped by: an agent step's name (spec, docs, fix…), else golem's label (CI, deploy…)."""
    return plan.label(step)


@dataclass
class Tally:
    """Some agent runs added up: a step's, on its job's pane (per_step)."""

    key: str
    steps: int = 0
    seconds: float = 0.0
    cost: float = 0.0
    tokens: int = 0
    runs: int = 0
    unfinished: int = 0  # runs that ended without finishing their step
    unfinished_cost: float = 0.0

    def add_run(self, run: dict) -> None:
        self.runs += 1
        self.seconds += _seconds(run["started_at"], run["ended_at"])
        cost = run["cost_usd"] or 0.0
        self.cost += cost
        self.tokens += (run["input_tokens"] or 0) + (run["output_tokens"] or 0)
        if run["outcome"] in UNFINISHED:
            self.unfinished += 1
            self.unfinished_cost += cost

    @property
    def per_step(self) -> float:
        return self.seconds / self.steps if self.steps else 0.0

    @property
    def cost_per_step(self) -> float:
        return self.cost / self.steps if self.steps else 0.0


@dataclass
class Report:
    changes: list[JobTime]  # golem's part done in the window, and got there
    unshipped: list[JobTime]  # stopped or failed in the window before golem's part was done
    before: list[JobTime]  # golem's part done in the window as long just before this one; [] for all time
    findings: list[Finding] = field(default_factory=list)
    besides: dict[str, float] = field(default_factory=dict)  # other jobs' usage in the window, by where they started
    since: str = ""  # what it counts from: the window's start, or when Insights last started over if that's later
    reset: str = ""  # when Insights last started over, if it has
    errors_since: str = ""  # when runs started keeping their error: memory kills are counted from then


def report(store: Store, since: str = "", days: int | None = None) -> Report:
    """The jobs golem finished its part of since `since` (an ISO time; "" for all of them), and since
    Insights last started over; with a window of `days`, those in the window as long before it too."""
    reset = store.get(SINCE) or ""
    since = max(since, reset)
    earlier = ""
    if days and since:
        earlier = max((datetime.fromisoformat(since) - timedelta(days=days)).isoformat(timespec="seconds"), reset)
    frm = earlier or since
    jobs = store.jobs_ran_since(frm, timeline.SHIPS)
    ids = [j.id for j in jobs]
    steps, runs, states = store.steps_of(ids), store.runs_of(ids), store.job_states(ids)
    now, before, unshipped = [], [], []
    for job in jobs:
        t = timeline.of(job, steps[job.id], runs[job.id], states[job.id])
        if t is None or t.stop < frm:
            continue
        if t.stop < since:
            if t.shipped and earlier:
                before.append(t)
        elif t.shipped:
            now.append(t)
        else:
            unshipped.append(t)
    now.sort(key=lambda t: t.stop)
    return Report(now, unshipped, before, fixnext.checks(now), store.usage_besides(since, timeline.SHIPS), since, reset,
                  store.get(ERRORS_SINCE) or "")  # fmt: skip


# --- tests in agent steps ------------------------------------------------------------------------


@dataclass
class TestRow:
    """A stage's agent steps' testing, to see whether workers leave the whole suite to CI
    (workflows/stages/build.md). A number is None when no step's glance counts it (glance.VERSION)."""

    stage: str
    steps: int = 0
    share: float | None = None  # of its steps' time, the part running tests
    everything: float | None = None  # runs of everything CI runs, or every browser test, a step
    targeted: float | None = None  # runs of the tests it picked, a step
    oom: int = 0  # its runs killed for memory (harness.OOM), since runs kept their error
    timeouts: int = 0  # its commands that hit their time limit


def tests(changes: list[JobTime]) -> list[TestRow]:
    """Each stage's testing in its agent steps, the stage with the most steps first."""
    by: dict[str, list[timeline.StepTime]] = defaultdict(list)
    for _, s in fixnext._agent_steps(changes):
        by[fixnext._stage(s)].append(s)
    rows = []
    for stage, steps in by.items():
        row = TestRow(stage, len(steps))
        seen = [s for s in steps if s.glance]
        if took := sum(s.seconds for s in seen):
            row.share = sum(s.glance.tests for s in seen) / took
        if told := [s.glance for s in seen if s.glance.version >= 1]:
            row.targeted = sum(g.test_runs - g.full_test_runs for g in told) / len(told)
        if counted := [s.glance for s in seen if s.glance.version >= VERSION]:
            row.everything = sum(g.everything_runs for g in counted) / len(counted)
        row.oom = sum(1 for s in steps for r in s.runs if (r.get("error") or "").startswith(OOM))
        row.timeouts = sum(s.glance.timeouts for s in seen)
        rows.append(row)
    return sorted(rows, key=lambda r: -r.steps)


def ci_failed(changes: list[JobTime]) -> int:
    """How many changes CI failed on at least once, and a fix followed: the cost of leaving the
    whole suite to it."""
    return sum(1 for c in changes if any(fixnext.CHECKED.get(s.step.kind) == "CI" and s.step.port == "fail" for s in c.steps))


def typical(changes: list[JobTime]) -> float:
    """The median change's time to live, in seconds."""
    return median(c.seconds for c in changes) if changes else 0.0


def slowest(changes: list[JobTime]) -> float:
    """The time to live the slowest 10% of changes take or more, in seconds."""
    if not changes:
        return 0.0
    times = sorted(c.seconds for c in changes)
    return times[max(math.ceil(0.9 * len(times)) - 1, 0)]


def bands(changes: list[JobTime]) -> list[tuple[str, int, float]]:
    """Each size band's changes (small, medium, large; "" for those whose size isn't known): how
    many, and their median time to live."""
    out = []
    for band in (*timeline.BANDS, ""):
        here = [c.seconds for c in changes if c.band == band]
        if here:
            out.append((band, len(here), median(here)))
    return out


def trend(changes: list[JobTime], start: str, now: datetime, days: int | None) -> list[tuple[datetime, float | None, int]]:
    """The median time to live over time: (when each stretch began, its median or None, how many),
    a day each over a week or less, else a week each (longer, if that's too many points)."""
    if not changes:
        return []
    begin = datetime.fromisoformat(start) if start else datetime.fromisoformat(changes[0].stop)
    width = timedelta(days=1 if days and days <= 7 else 7)
    n = max(math.ceil((now - begin) / width), 1)
    if n > POINTS:
        width, n = (now - begin) / POINTS, POINTS
    out = []
    for i in range(n):
        a = now - (n - i) * width
        here = [c.seconds for c in changes if a <= datetime.fromisoformat(c.stop) < a + width]
        out.append((a, median(here) if here else None, len(here)))
    return out


def order(changes: list[JobTime]) -> list[str]:
    """The segments in the order a change usually meets them: waiting to go on first, then its
    steps as they come, retries and limits last."""
    where: dict[str, list[float]] = defaultdict(list)
    for c in changes:
        seen = []
        for s in c.steps:
            if s.label not in seen:
                seen.append(s.label)
        for i, label in enumerate(seen):
            where[label].append(i / max(len(seen), 1))
    found = {k for c in changes for k, v in c.segments.items() if v}
    rank = {k: sum(v) / len(v) for k, v in where.items()}
    return sorted(found, key=lambda k: (-1 if k == QUEUE else 2 if k == RETRIES else rank.get(k, 1.5), k))


def anatomy(changes: list[JobTime]) -> list[tuple[str, float]]:
    """Each segment's average seconds a change, in order: they add up to the average time to live."""
    if not changes:
        return []
    return [(k, sum(c.segments.get(k, 0.0) for c in changes) / len(changes)) for k in order(changes)]


def slow_tail(changes: list[JobTime]) -> list[JobTime]:
    """The slowest 10% of changes (at least one), slowest first."""
    return sorted(changes, key=lambda c: -c.seconds)[: max(len(changes) // 10, 1)]


def spread(changes: list[JobTime]) -> list[tuple[str, list[tuple[JobTime, float]], float]]:
    """Each segment's seconds in every change that had it, and their median, in order."""
    out = []
    for k in order(changes):
        values = [(c, c.segments[k]) for c in changes if c.segments.get(k, 0.0) >= 1]
        if values:
            out.append((k, values, median(v for _, v in values)))
    return out


@dataclass
class Usage:
    total: float = 0.0
    per_change: float = 0.0  # the median change's
    stages: list[tuple[str, float]] = field(default_factory=list)  # cost by step name, most first
    models: list[tuple[str, float]] = field(default_factory=list)  # by model and effort, most first
    kits: list[tuple[str, float, int]] = field(default_factory=list)  # a typical change's cost on each kit, and how many changes


def usage(changes: list[JobTime]) -> Usage:
    """What the changes' runs would have cost at API prices, by stage and by model."""
    stages: dict[str, float] = defaultdict(float)
    models: dict[str, float] = defaultdict(float)
    for c in changes:
        for s in c.steps:
            for r in s.runs:
                stages[s.label] += r["cost_usd"] or 0.0
                models[r["model"]] += r["cost_usd"] or 0.0
    total = sum(c.cost for c in changes)
    ranked = lambda d: sorted(((k, v) for k, v in d.items() if v), key=lambda x: -x[1])  # noqa: E731
    on: dict[str, list[float]] = defaultdict(list)
    for c in changes:
        on[c.job.kit or "before kits"].append(c.cost)
    by_kit = sorted(((k, median(v), len(v)) for k, v in on.items()), key=lambda x: -x[2])
    return Usage(total, median(c.cost for c in changes) if changes else 0.0, ranked(stages), ranked(models), by_kit)


def window(days: int | None) -> str:
    """A window's start (an ISO time) for `days` back from now; "" for all time."""
    return (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds") if days else ""


def as_report(f: Finding, r: Report, days: int | None) -> tuple[str, str]:
    """A suggestion as a report for golem's triage (reports.py): its summary line and its detail."""
    lever, where = fixnext.LEVERS[f.lever]
    jobs = ", ".join(f"#{c.job.id} ({c.job.slug}: {plan.title(c.job)})" for c in f.examples)
    detail = "\n".join([
        f"From Insights' Fix next, over {f'the last {days} days' if days else 'all time'}: {len(r.changes)} changes, "
        f"a typical one taking {_span(typical(r.changes))} of golem's time to live (without waiting on the Architect).",
        *f.detail,
        f"Try: {f.fix}",
        f"Lever: {lever} ({where}).",
        *([f"Jobs that show it most: {jobs}."] if jobs else []),
    ])  # fmt: skip
    return f"Insights: {f.title}, up to ~{_span(f.minutes * 60)} a change", detail


def group(segment: str) -> str:
    """What sort of time a segment is, for its color: queue, retries, rework (a fix), or the
    class of step it is (plan.CLASSES: plan, build, finish, ship)."""
    if segment in (QUEUE, RETRIES):
        return segment
    if segment == "fix":
        return "rework"
    kind = {v: k for k, v in plan.LABELS.items()}.get(segment, segment)
    return plan.CLASSES.get(kind, "build" if kind not in plan.LABELS else "ship")


def name(segment: str) -> str:
    return NAMES.get(segment, segment)


# --- estimates and the forecast -------------------------------------------------------


def estimates(store: Store) -> dict[str, float]:
    """Seconds each kind of step usually takes: the median of its latest finished steps."""
    took: dict[int, float] = defaultdict(float)
    for run in store.finished_runs():
        if run["step_id"]:
            took[run["step_id"]] += _seconds(run["started_at"], run["ended_at"])
    samples: dict[str, list[float]] = defaultdict(list)
    for step, _ in store.finished_steps():
        if step.state != "done" or step.kind in plan.ASKS:
            continue
        seconds = took.get(step.id, 0.0) if step.kind == "agent" else _seconds(step.started_at, step.ended_at)
        if seconds > 0:
            samples[kind(step)].append(seconds)
    return {k: median(v[-RECENT:]) for k, v in samples.items()}


def estimate(known: dict[str, float], step: Step) -> float:
    if kind(step) in known:
        return known[kind(step)]
    minutes = GUESS.get(step.name) if step.kind == "agent" else None
    return 60 * (minutes or GUESS.get(step.kind, GUESS["agent"]))


@dataclass
class Eta:
    start: datetime
    end: datetime


def forecast(
    order: list[tuple[Job, list[Step]]], known: dict[str, float], now: datetime, workers: int = 1, beside: set[str] = frozenset()
) -> dict[int, dict[int, Eta]]:
    """When each step still to come should start and end: {job id: {position: Eta}}.

    The first free of `workers` takes each job in `order` (the queue's), once nothing else on
    its project is running, until it's done or reaches something the Architect has to answer: a
    check-in, options to pick from or a question. A running step has its usual time left, or a
    minute if it's over. Jobs on projects `beside` don't wait for each other: their changes
    overlap, taking turns only at building and shipping, so their times are rougher."""
    free = [now] * max(workers, 1)  # when each worker is next free
    project_free: dict[str, datetime] = {}  # a project's steps run one at a time
    found: dict[int, dict[int, Eta]] = {}
    for job, steps in order:
        etas = found[job.id] = {}
        if job.state == "waiting":
            continue
        t = max(min(free), now if job.slug in beside else project_free.get(job.slug, now))
        # The worker free latest by then: one free sooner is left for a job that can start sooner.
        worker = max((i for i, f in enumerate(free) if f <= t), key=lambda i: free[i])
        for step in steps:
            if step.state not in OPEN:
                continue
            if step.state == "waiting":
                break
            if step.kind in plan.ASKS:
                etas[step.position] = Eta(t, t)
                break
            took = estimate(known, step)
            if step.started_at:
                took = max(took - (now - datetime.fromisoformat(step.started_at)).total_seconds(), 60)
            etas[step.position] = Eta(t, t + timedelta(seconds=took))
            t += timedelta(seconds=took)
        free[worker] = project_free[job.slug] = t
    return found


def per_step(store: Store, job_id: int) -> dict[int, Tally]:
    """Each of a job's steps' runs, added up, by step id."""
    tallies: dict[int, Tally] = {}
    for run in store.runs(job_id):
        if run["step_id"] and run["ended_at"]:
            tallies.setdefault(run["step_id"], Tally(str(run["step_id"]))).add_run(run)
    return tallies


def _seconds(start: str | None, end: str | None) -> float:
    if not start or not end:
        return 0.0
    return max((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds(), 0.0)


def _span(seconds: float) -> str:
    return span(timedelta(seconds=seconds))
