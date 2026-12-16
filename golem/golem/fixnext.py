"""What to fix next: checks over the changes golem finished in a window. Each finds time golem
could have saved, says about how much a change it would save, which lever would fix it, and which
jobs show it, so Insights can lead with the next thing to fix rather than where the time went.

Time to live is the measure (timeline.py): how long golem took over a change, without waiting on the
Architect. A finding's minutes are the time it found, spread over every change in the window: what
fixing it would have saved a change on average, at most. They're estimates, and say so ("up to").

Every check looks for waste or for something out of line, never for what's merely biggest: the
build step is always the longest, and saying so changes nothing. A check finding too little (under
MIN_MINUTES a change, or only once where it needs a pattern) says nothing.

Pure: JobTimes in (timeline.of), Findings out.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from statistics import median

from . import glance
from .timeline import BANDS, QUEUE, RETRIES, SMALL, JobTime, StepTime, run_seconds
from .watch import span

# The levers the Architect pulls, each with where it is.
LEVERS = {
    "capacity": ("Workers", "Parallel workers in Settings, and a busy project's Changes at once"),
    "model": ("Model and effort", "the mode's models (modes/ in golem's repo)"),
    "prompt": ("Stage prompt", "what the stage is told (workflows/stages/, or the mode's prompts)"),
    "workflow": ("Workflow", "its stages, care and turn caps (workflows/ in golem's repo)"),
    "environment": ("Worker environment", "the worker image, and projects' bin/test and CI"),
}
REPORT_KIND = {"environment": "environment", "prompt": "instructions"}  # reports.KINDS, by lever; friction for the rest
MIN_MINUTES = 0.5  # a finding saving less than this a change isn't worth the Architect's time
EXAMPLES = 5
SLOW_CI, SLOW_DEPLOY = 180, 120  # seconds: a median under these is fine
WAITED = 300  # seconds in the queue worth counting a change as having waited
OUTLIER, OUTLIER_OVER = 3.0, 300  # a step this many times its usual, and this many seconds over it, is out of line
CHECKED = {"lint": "lint", "checks": "CI", "deploy": "deploy", "test": "test"}  # golem's steps that pass or fail, by kind
TIMEOUT_COST, MISSING_COST, COMPACT_COST = 120, 60, 60  # seconds each is reckoned to cost: the logs don't say
RERUNS = 2.5  # whole-suite runs a step, on average, worth telling a stage to run it once
SLOW_SUITE = 120  # seconds a whole-suite run: slower is worth making quicker


@dataclass
class Finding:
    key: str  # what it's known by, from one look to the next: a report on it is filed under this
    title: str
    minutes: float  # up to this much time to live it would save a change, on average
    lever: str  # LEVERS
    detail: list[str]  # the numbers behind it, a sentence each
    fix: str  # what to try
    examples: list[JobTime] = field(default_factory=list)  # the jobs that show it most, worst first

    @property
    def kind(self) -> str:
        """Its report's kind, if the Architect reports it (reports.KINDS)."""
        return REPORT_KIND.get(self.lever, "friction")


def checks(changes: list[JobTime]) -> list[Finding]:
    """What every check found in the changes, most time saved first."""
    if not changes:
        return []
    found = [f for check in CHECKS for f in check(changes)]
    return sorted((f for f in found if f.minutes >= MIN_MINUTES), key=lambda f: -f.minutes)


def _per(seconds: float, changes: list[JobTime]) -> float:
    return seconds / len(changes) / 60


def _worst(items: list[tuple[JobTime, float]]) -> list[JobTime]:
    """The jobs with the most, each once, worst first."""
    seen, out = set(), []
    for c, _ in sorted(items, key=lambda x: -x[1]):
        if c.job.id not in seen:
            seen.add(c.job.id)
            out.append(c)
    return out[:EXAMPLES]


def _of(n: int, whole: int, what: str) -> str:
    return f"{n} of {whole} {what}"


def _s(seconds: float) -> str:
    return span(timedelta(seconds=seconds))


def _stage(s: StepTime) -> str:
    return s.stage or s.label


def _agent_steps(changes: list[JobTime]) -> list[tuple[JobTime, StepTime]]:
    return [(c, s) for c in changes for s in c.steps if s.step.kind == "agent" and s.runs]


# --- the checks ---------------------------------------------------------------------------------


def queue(changes: list[JobTime]) -> list[Finding]:
    """Changes waiting for a worker, their project's turn, or golem between steps."""
    waits = [(c, c.segments.get(QUEUE, 0.0)) for c in changes]
    waited = [(c, w) for c, w in waits if w >= WAITED]
    if len(waited) < 2:
        return []
    total = sum(w for _, w in waits)
    longest = max(waited, key=lambda x: x[1])
    return [Finding(
        "queue", f"{_of(len(waited), len(changes), 'changes')} waited over {_s(WAITED)} for a worker or their turn",
        _per(total, changes), "capacity",
        [f"Waiting came to {_s(total / len(changes))} a change on average; the longest wait was {_s(longest[1])} (#{longest[0].job.id}).",
         "That's time with nothing running on them, before they started or between steps."],
        "More parallel workers, if the box has room for them; or more Changes at once on the projects that queue up behind themselves.",
        _worst(waited),
    )]  # fmt: skip


def _commits(c: JobTime, s: StepTime) -> int | None:
    """Lines a step changed: its own count, else whether its commit moved at all; None if unknown."""
    if s.lines is not None:
        return s.lines
    if not s.step.head:
        return None
    before = next((p.step.head for p in reversed(c.steps) if p.step.position < s.step.position and p.step.head), "")
    return None if not before else 0 if before == s.step.head else 1


def reviews(changes: list[JobTime]) -> list[Finding]:
    """Reviews that changed nothing: their time bought a pass and no more."""
    done = [(c, s) for c, s in _agent_steps(changes) if _stage(s) == "review" and s.step.state == "done"]
    known = [(c, s, n) for c, s in done if (n := _commits(c, s)) is not None]
    idle = [(c, s) for c, s, n in known if n == 0]
    if len(idle) < 2:
        return []
    seconds = sum(s.seconds for _, s in idle)
    bands = []
    for band in BANDS:
        here = [n for c, _, n in known if c.band == band]
        if here:
            bands.append(f"{band}: {sum(1 for n in here if n == 0)} of {len(here)}")
    return [Finding(
        "reviews", f"{_of(len(idle), len(known), 'reviews')} changed nothing", _per(seconds, changes), "workflow",
        [f"Those took {_s(seconds / len(idle))} each, for a pass and no fixes."]
        + ([f"Reviews that changed nothing, by size of change: {', '.join(bands)}."] if bands else []),
        "Review at quick care, or not at all, where it rarely finds anything (small changes, if the sizes say so); keep it where it does.",
        _worst([(c, s.seconds) for c, s in idle]),
    )]  # fmt: skip


def finish(changes: list[JobTime]) -> list[Finding]:
    """Small changes spending longer after building (review, docs) than on building."""
    rows = []
    for c in changes:
        if c.band != "small":
            continue
        built = sum(s.seconds for s in c.steps if s.makes)
        after = sum(s.seconds for s in c.steps if _stage(s) in ("review", "docs"))
        if built:
            rows.append((c, built, after))
    over = sum(max(after - built, 0) for _, built, after in rows)
    if len(rows) < 3 or sum(a for *_, a in rows) <= sum(b for _, b, _ in rows):
        return []
    return [Finding(
        "finish", "Small changes take longer to review and document than to make", _per(over, changes), "workflow",
        [f"On {len(rows)} small changes (up to {SMALL} lines): making them took {_s(median(b for _, b, _ in rows))}, "
         f"review and docs {_s(median(a for *_, a in rows))} (medians)."],
        "A lighter finish for small changes: quick care for review and docs, or docs only when something a person would read changed.",
        _worst([(c, after - built) for c, built, after in rows]),
    )]  # fmt: skip


def rework(changes: list[JobTime]) -> list[Finding]:
    """Lint, CI, tests or a deploy failing, then a fix and everything after it again."""
    rounds: dict[str, list[tuple[JobTime, float, str]]] = defaultdict(list)
    for c in changes:
        open_: tuple[str, float, str] | None = None  # (what failed, time since, why)
        for s in c.steps:
            what = CHECKED.get(s.step.kind)
            if open_ is not None:
                open_ = (open_[0], open_[1] + s.seconds, open_[2])
                if what == open_[0] and s.step.port != "fail":
                    rounds[open_[0]].append((c, open_[1], open_[2]))
                    open_ = None
                    continue
            if what and s.step.port == "fail" and open_ is None:
                why = (s.step.error or s.step.summary or "").strip().splitlines()
                open_ = (what, 0.0, why[0] if why else "")
        if open_ is not None:  # never passed again before golem's part was done
            rounds[open_[0]].append((c, open_[1], open_[2]))
    found = []
    for what, items in rounds.items():
        jobs = {c.job.id for c, _, _ in items}
        if len(items) < 2:
            continue
        seconds = sum(t for _, t, _ in items)
        why = next((w for _, _, w in reversed(items) if w), "")
        lever, fix = {
            "lint": ("prompt", "golem's lint caught what building left: tell the build stage the house rules it keeps breaking, so it keeps them first time."),
            "CI": ("prompt", "CI caught what the worker's focused tests didn't. Workers leave the whole suite to CI, so some of this is the cost of that: "
                   "see what CI caught on the examples, and if it's the same kind of test each time, tell the build stage to run that kind too."),
            "test": ("prompt", "The tests failed after building said it was done: tell the build stage which tests to run for what it touches."),
            "deploy": ("environment", "Deploys failed after CI passed: see what the deployer said on the examples, and check it before shipping (a health check, the image's size)."),
        }[what]  # fmt: skip
        found.append(Finding(
            f"rework:{what}", f"{what} failed on {_of(len(jobs), len(changes), 'changes')}, then a fix", _per(seconds, changes), lever,
            [f"Each round took {_s(seconds / len(items))}: the fix, then everything from lint on again."]
            + ([f"The latest: {why[:160]}"] if why else []),
            fix, _worst([(c, t) for c, t, _ in items]),
        ))  # fmt: skip
    return found


def dead(changes: list[JobTime]) -> list[Finding]:
    """Runs that ended without finishing their step (an error, out of turns, a usage limit), and
    the wait before the next try."""
    by: dict[str, list[tuple[JobTime, StepTime, dict, float]]] = defaultdict(list)
    for c in changes:
        died = [(s, r) for s in c.steps for r in s.dead]
        if not died:
            continue
        wait = c.segments.get(RETRIES, 0.0) / len(died)  # the job's waits between tries, shared among its dead runs
        for s, r in died:
            by[r["outcome"]].append((c, s, r, run_seconds(r) + wait))
    found = []
    for outcome, items in by.items():
        if len(items) < 2:
            continue
        seconds = sum(t for *_, t in items)
        stages = _most(_stage(s) for _, s, _, _ in items)
        examples = _worst([(c, t) for c, _, _, t in items])
        if outcome == "max_turns":
            caps = sorted({s.step.max_turns for _, s, _, _ in items if s.step.max_turns})
            found.append(Finding(
                "dead:max_turns", f"{len(items)} runs ran out of turns", _per(seconds, changes), "workflow",
                [f"Mostly {stages}{f' (a cap of {caps[0]} turns)' if len(caps) == 1 else ''}; each then wrapped up and went again."],
                f"Raise {stages}'s turn cap in its workflow, or give it less to do in one go.", examples,
            ))  # fmt: skip
        elif outcome == "limit":
            found.append(Finding(
                "dead:limit", f"Usage limits stopped runs {len(items)} times", _per(seconds, changes), "model",
                ["Each waited for the limit to lift, then went again."],
                "Spend less of the allowance where it buys least: a smaller model or lower effort for the stages that use the most (Usage, below).",
                examples,
            ))  # fmt: skip
        else:
            why = next(((s.step.error or "").strip().splitlines()[0] for _, s, _, _ in reversed(items) if (s.step.error or "").strip()), "")
            found.append(Finding(
                "dead:error", f"{len(items)} runs ended in an error", _per(seconds, changes), "environment",
                [f"Mostly in {stages}."] + ([f"The latest: {why[:160]}"] if why else []),
                "See what failed on the examples' sheets; Create a report on one if it was golem's doing.", examples,
            ))  # fmt: skip
    return found


def tests(changes: list[JobTime]) -> list[Finding]:
    """A stage running everything CI runs, which workers leave to CI (workflows/stages/build.md);
    else one running the whole suite over and over, or a whole suite slow to run at all. Rerunning
    the tests it picks while it works is what a stage should do, so only whole-suite runs count
    against it. Steps whose glance is from before runs were told apart (glance.VERSION) are left
    out: those counted screenshot scripts and heredocs as test runs."""
    by: dict[str, list[tuple[JobTime, StepTime]]] = defaultdict(list)
    for c, s in _agent_steps(changes):
        if s.glance and s.glance.test_runs and s.glance.version >= glance.VERSION:
            by[_stage(s)].append((c, s))
    found = []
    for stage, items in by.items():
        took = sum(s.glance.tests for _, s in items)
        runs = sum(s.glance.test_runs for _, s in items)
        full = sum(s.glance.full_test_runs for _, s in items)
        full_took = sum(s.glance.full_tests for _, s in items)
        whole = sum(s.seconds for _, s in items)
        if len(items) < 2 or not whole or took / whole < 0.2 or not full:
            continue
        each, per_step = full_took / full, full / len(items)
        share = f"Tests are {round(100 * took / whole)}% of {stage}'s time"
        split = f"{full} whole-suite runs and {runs - full} targeted, over {len(items)} steps"
        examples = _worst([(c, s.glance.full_tests) for c, s in items])
        if every := [(c, s) for c, s in items if s.glance.everything_runs]:
            n = sum(s.glance.everything_runs for _, s in every)
            spent = sum(s.glance.full_tests * s.glance.everything_runs / s.glance.full_test_runs for _, s in every)  # their share of the whole-suite time
            found.append(Finding(
                f"tests:everything:{stage}", f"{stage.capitalize()} ran everything CI runs in {_of(len(every), len(items), 'steps')}",
                _per(spent, changes), "prompt", [f"{share}: {n} run{'s' if n != 1 else ''} of the whole bin/test or every browser test, {_s(spent / n)} each."],
                f"Tell {stage} again that CI runs the whole suite: it runs the tests for what it touched (`golem tests <files>`).",
                _worst([(c, s.glance.full_tests) for c, s in every]),
            ))  # fmt: skip
        elif each >= SLOW_SUITE:
            found.append(Finding(
                f"tests:slow:{stage}", f"The whole suite takes {_s(each)} a run in {stage}", _per(full_took - 60 * full, changes), "prompt",
                [f"{share}: {split}."],
                f"Workers leave the whole suite to CI: tell {stage} to run only the tests for what it touched.",
                examples,
            ))  # fmt: skip
        elif per_step >= RERUNS:
            extra = sum((g.full_test_runs - 1) * g.full_tests / g.full_test_runs for _, s in items if (g := s.glance).full_test_runs > 1)
            found.append(Finding(
                f"tests:reruns:{stage}", f"{stage.capitalize()} runs the whole suite {_n(per_step)} times a step", _per(extra, changes),
                "prompt", [f"{share}, at {_s(each)} a whole-suite run: {split}."],
                f"Tell {stage} to run only the tests for what it touched: CI runs the whole suite.", examples,
            ))  # fmt: skip
    return found


def _n(x: float) -> str:
    """2.5, or 3 for 3.0."""
    return f"{x:.1f}".removesuffix(".0")


def idle(changes: list[JobTime]) -> list[Finding]:
    """Runs sleeping or polling, and runs going on after their verdict."""
    found = []
    steps = [(c, s) for c, s in _agent_steps(changes) if s.glance]
    for name, title, lever, fix in (
        ("waiting", "sleeping or polling", "prompt", "Tell {stage} to run things in the foreground with a timeout, not to start them and sleep or poll."),
        ("after", "going on after their verdict", "environment", "golem should end a run at its verdict: stop what it left running in the background."),
    ):  # fmt: skip
        items = [(c, s, getattr(s.glance, name)) for c, s in steps if getattr(s.glance, name) >= 30]
        if len(items) < 2:
            continue
        seconds = sum(t for *_, t in items)
        stage = _most(_stage(s) for _, s, _ in items)
        found.append(Finding(
            f"idle:{name}", f"Runs spent {_s(seconds / len(changes))} a change {title}", _per(seconds, changes), lever,
            [f"In {len(items)} steps, mostly {stage}."], fix.format(stage=stage), _worst([(c, t) for c, _, t in items]),
        ))  # fmt: skip
    return found


def trouble(changes: list[JobTime]) -> list[Finding]:
    """Commands hitting their time limit, tools that aren't installed, and contexts compacted."""
    steps = [(c, s) for c, s in _agent_steps(changes) if s.glance]
    found = []
    timed = [(c, s) for c, s in steps if s.glance.timeouts]
    n = sum(s.glance.timeouts for _, s in timed)
    if n >= 2:
        slow = max((s.glance for _, s in timed), key=lambda g: g.slowest_seconds)
        found.append(Finding(
            "trouble:timeouts", f"{n} commands hit their time limit", _per(n * TIMEOUT_COST, changes), "environment",
            [f"Mostly in {_most(_stage(s) for _, s in timed)}." + (f" The slowest call: {slow.slowest_public[:120]}" if slow.slowest_public else ""),
             f"Reckoned at {_s(TIMEOUT_COST)} each: the time limit, waited out."],
            "Find what hangs (a dev server left running, a command waiting for input) and give it a timeout, or run it in the background.",
            _worst([(c, s.glance.timeouts) for c, s in timed]),
        ))  # fmt: skip
    missing = [(c, s) for c, s in steps if s.glance.missing]
    if len(missing) >= 2:
        tools = sorted({t for _, s in missing for t in s.glance.missing})
        found.append(Finding(
            "trouble:missing", f"Workers reached for tools that aren't installed: {', '.join(tools[:5])}", _per(len(missing) * MISSING_COST, changes),
            "environment", [f"In {len(missing)} steps; reckoned at {_s(MISSING_COST)} each, finding another way."],
            "Install them in the worker image, or tell the stages what to use instead.", _worst([(c, len(s.glance.missing)) for c, s in missing]),
        ))  # fmt: skip
    packed = [(c, s) for c, s in steps if s.glance.compacted]
    n = sum(s.glance.compacted for _, s in packed)
    if n >= 2:
        found.append(Finding(
            "trouble:compacted", f"Contexts filled up and were compacted {n} times", _per(n * COMPACT_COST, changes), "workflow",
            [f"Mostly in {_most(_stage(s) for _, s in packed)}. A compacted run carries on with less of what it had read."],
            "A stage that fills its context does too much in one go: split it, or give it less to read up front.",
            _worst([(c, s.glance.compacted) for c, s in packed]),
        ))  # fmt: skip
    return found


def shipping(changes: list[JobTime]) -> list[Finding]:
    """CI or deploys slow even when they pass: their first run on each change."""
    found = []
    for kind, label, slow, fix in (
        ("checks", "CI", SLOW_CI, "Speed up the projects' CI: cache dependencies, and build the image once, after the tests pass."),
        ("deploy", "deploy", SLOW_DEPLOY, "Deploys take long: a smaller image, or a health check that answers sooner."),
    ):  # fmt: skip
        first: dict[int, tuple[JobTime, float]] = {}  # each change's first run of it: later ones are rework
        for c in changes:
            for s in c.steps:
                if s.step.kind == kind and s.seconds and c.job.id not in first:
                    first[c.job.id] = (c, s.seconds)
        items = list(first.values())
        if len(items) < 3:
            continue
        times = sorted(t for _, t in items)
        typical, quick = median(times), times[len(times) // 4]
        if typical < slow:
            continue
        found.append(Finding(
            f"shipping:{label}", f"{label} takes {_s(typical)} a change", _per(sum(max(t - quick, 0) for t in times), changes), "environment",
            [f"The quickest quarter took {_s(quick)} or less; the slowest {_s(times[-1])}. Counted: the time above the quickest quarter's."],
            fix, _worst(items),
        ))  # fmt: skip
    return found


def outliers(changes: list[JobTime]) -> list[Finding]:
    """Agent steps that took far longer than their stage usually does for a change that size."""
    by_stage: dict[str, list[tuple[JobTime, StepTime]]] = defaultdict(list)
    for c, s in _agent_steps(changes):
        if s.step.state == "done":
            by_stage[_stage(s)].append((c, s))
    found = []
    for stage, items in by_stage.items():
        if len(items) < 4:
            continue
        whole, bands = baselines([(c, s.seconds) for c, s in items])
        out = []
        for c, s in items:
            usual = usual_for(c, whole, bands)
            if usual is not None and outlying(s.seconds, usual):
                out.append((c, s, usual))
        if not out:
            continue
        out.sort(key=lambda x: -(x[1].seconds - x[2]))
        c, s, usual = out[0]
        sized = f" for a {c.band} change" if c.band in bands else ""
        found.append(Finding(
            f"outliers:{stage}", f"{len(out)} {stage} step{'s' if len(out) != 1 else ''} took {OUTLIER:.0f}× their usual or more",
            _per(sum(s.seconds - u for _, s, u in out), changes), "prompt",
            [f"#{c.job.id}'s took {_s(s.seconds)}, against {_s(usual)} usually{sized}: {_why(s)}."],
            f"Read what slowed them down on their sheets; if it's what {stage} is told, tighten it.",
            [c for c, _, _ in out][:EXAMPLES],
        ))  # fmt: skip
    return found


def models(changes: list[JobTime]) -> list[Finding]:
    """The same stage, on changes the same size, quicker on another model or effort."""
    groups: dict[tuple[str, str], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    examples: dict[tuple[str, str, str], list[tuple[JobTime, float]]] = defaultdict(list)
    for c, s in _agent_steps(changes):
        if s.step.state == "done" and s.model:
            groups[(_stage(s), c.band)][s.model].append(s.seconds)
            examples[(_stage(s), c.band, s.model)].append((c, s.seconds))
    found = []
    for (stage, band), by_model in groups.items():
        enough = {m: median(t) for m, t in by_model.items() if len(t) >= 3}
        if len(enough) < 2:
            continue
        fast = min(enough, key=enough.get)
        for slow, took in enough.items():
            if slow == fast or took < 1.3 * enough[fast] or took - enough[fast] < 60:
                continue
            sized = f"{band} changes" if band else "changes"
            found.append(Finding(
                f"models:{stage}:{band}:{slow}", f"{stage.capitalize()} takes {_s(took)} on {slow}, {_s(enough[fast])} on {fast}",
                _per((took - enough[fast]) * len(by_model[slow]), changes), "model",
                [f"Medians over {len(by_model[slow])} and {len(by_model[fast])} {sized}. Quicker isn't better: compare what they made in a trial before switching."],
                f"Try {fast} for {stage}: in a trial first, then in the mode's models.", _worst(examples[(stage, band, slow)]),
            ))  # fmt: skip
    return found


def baselines(values: list[tuple[JobTime, float]]) -> tuple[float, dict[str, float]]:
    """What's usual: the median of all the values, and of each size band with at least 4 of them."""
    return median(v for _, v in values), {b: median(here) for b in BANDS if len(here := [v for c, v in values if c.band == b]) >= 4}


def usual_for(c: JobTime, whole: float, bands: dict[str, float]) -> float | None:
    """What's usual for a change of c's size; None when its band has too few changes to say (a large
    change isn't out of line for being large)."""
    return bands.get(c.band) if c.band else whole


def outlying(value: float, usual: float) -> bool:
    """Far enough out of line to point at."""
    return value >= OUTLIER * usual and value - usual >= OUTLIER_OVER


CHECKS: list[Callable[[list[JobTime]], list[Finding]]] = [queue, reviews, finish, rework, dead, tests, idle, trouble, shipping, outliers, models]


def _why(s: StepTime) -> str:
    """What stands out about a step that took long, from what golem measures."""
    g, said = s.glance, []
    if len(s.runs) > 1:
        said.append(f"{len(s.runs)} runs")
    if s.dead:
        said.append(", ".join(sorted({r['outcome'].replace('max_turns', 'out of turns') for r in s.dead})))
    if g:
        if g.compacted:
            said.append(f"its context compacted {g.compacted}×")
        if g.test_runs:
            split = f"{glance.runs(g)}; " if g.version >= glance.VERSION else ""
            said.append(f"tests run {g.test_runs}× ({split}{_s(g.tests)})")
        if g.timeouts:
            said.append(f"{g.timeouts} command{'s' if g.timeouts != 1 else ''} timed out")
        if g.waiting >= 60:
            said.append(f"{_s(g.waiting)} sleeping or polling")
    return ", ".join(said) if said else "nothing golem measures stands out, so read its log"


def _most(names) -> str:
    """The name that comes up most."""
    counts: dict[str, int] = defaultdict(int)
    for n in names:
        counts[n] += 1
    return max(counts, key=counts.get) if counts else ""

