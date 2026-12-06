"""A project's Trials tab (trials.py): its trials, the latest first, and one trial's arms side by
side, on its page under the project. Insights lists them across projects, with which mode won.

Each arm shows what it ran in (its mode, and its model for most steps), where it is, its PR and
CI, what its work came to (its last word), and its numbers: how long it took to be ready (from
its first step to its pick), how long its agents ran, what it cost at API prices, its tokens,
runs and fixes. Of each pair, the lower is marked. Signed in, the Architect picks one, or neither, with a
note: the trial's verdict, kept with it. The arms' every step, run and message download as
compare.py's CSV.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from . import plan, trials
from .pages import _count, _hidden, _money
from .render import Markup, macros
from .store import ACTIVE, Job, Project, Trial
from .trials import Side
from .watch import day, span

T = macros("trialspage.html")


def index(project: Project, rows: list[tuple[Trial, list[Job], str]], since: str = "") -> Markup:
    """A project's trials, the latest first, on its Trials tab: each its title, its arms' modes, and
    where it stands. Only those started `since` trials last started over (trials.listed), if they have."""
    items = [_row(trial, arms, status) for trial, arms, status in rows]
    return T.index(project.name, day(since) if since else "", items)


def across(rows: list[tuple[Trial, Project | None, list[Job], str]]) -> Markup:
    """Every trial in Insights' window, across projects, with which mode was picked how often:
    comparing modes is an insight, not a place to work."""
    tally = " · ".join(f"{name}: {n}" for name, n in trials.tally([(trial, arms) for trial, _, arms, _ in rows]))
    items = [_row(trial, arms, status, project.name if project else trial.slug) for trial, project, arms, status in rows]
    return T.across(tally, items)


def _row(trial: Trial, arms: list[Job], status: str, where: str = "") -> Markup:
    vs = " vs ".join(f"{trials.arm_name(j)}: {trials.mode_name(j)}" for j in arms)
    return T.row(trials.address(trial.slug, trial.id), trial.id, trials.title(trial), status, where, vs, trial.created_at[:10])


def page(trial: Trial, sides: list[Side], status: str, signed_in: bool, now: datetime) -> Markup:
    """One trial: what was asked, its arms side by side, and the pick (or the form to make it)."""
    live = any(s.preview == "up" for s in sides)
    arms = [_arm(s, trial, sides, now) for s in sides]
    return T.page(trial.id, trials.title(trial), trial.created_at[:16].replace("T", " "), status, live, signed_in, trial.request, arms,
                  _verdict(trial, sides, signed_in))  # fmt: skip


def _arm(s: Side, trial: Trial, sides: list[Side], now: datetime) -> Markup:
    job = s.job
    other = next((x for x in sides if x.job.id != job.id), None)
    return T.arm(
        picked=trial.pick == job.arm,
        name=trials.arm_name(job),
        mode=s.mode,
        harness="OpenCode" if s.harness == "opencode" else "Claude Code",
        model=s.model,
        slug=job.slug,
        job_id=job.id,
        where=_where(s, trial),
        ready=_better(s.ready_seconds, other.ready_seconds if other else None, _took),
        agents=_better(s.cost.agent_seconds or None, other.cost.agent_seconds or None if other else None, _took),
        cost=_better(s.cost.cost if s.cost.runs else None, other.cost.cost if other and other.cost.runs else None, _money),
        tokens=_better(s.cost.tokens_in + s.cost.tokens_out or None, (other.cost.tokens_in + other.cost.tokens_out or None) if other else None, _count),
        tokens_in=_count(s.cost.tokens_in),
        tokens_out=_count(s.cost.tokens_out),
        runs=s.cost.runs,
        fixes=s.cost.fixes,
        pr=s.pr,
        pr_number=s.pr.rsplit("/", 1)[-1] if s.pr else "",
        ci=s.ci,
        ci_link=s.ci_link,
        preview=_preview(s, trial),
        said=plan.last_said(s.steps),
    )  # fmt: skip


def _preview(s: Side, trial: Trial) -> Markup:
    """The way to see the arm: its preview, at the project's own address, while it waits on the pick."""
    if s.preview == "up" and not trial.pick and s.job.state in ACTIVE:
        return T.preview(f"/trials/{trial.id}/view/{s.job.arm}", trials.arm_name(s.job), "")
    return T.preview("", "", "taken down" if s.preview == "up" else s.preview or "not yet")


def _where(s: Side, trial: Trial) -> str:
    job = s.job
    if job.state not in ACTIVE:
        return {"done": "Done", "killed": "Stopped", "failed": "Failed"}.get(job.state, job.state)
    if s.ready:
        return "Done: waiting for your pick"
    step = plan.current(s.steps)
    if trial.pick and step and step.kind == "pick":  # picked, about to go on
        return "Shipping it next" if trial.pick == job.arm else "Closing its PR"
    if trial.pick == job.arm and step:
        return f"Shipping: {plan.label(step)}"
    if job.state == "waiting":
        return f"Needs you, at {plan.label(step)}" if step else "Needs you"
    return f"On {plan.label(step)}" if step else "Starting"


def _took(seconds: float) -> str:
    return span(timedelta(seconds=seconds))


def _better(mine: float | None, theirs: float | None, show) -> Markup:
    """A number, marked when it's the lower of the pair (less time, cost or tokens)."""
    if mine is None:
        return T.better(None, False)
    return T.better(show(mine), theirs is not None and mine < theirs)


def _verdict(trial: Trial, sides: list[Side], signed_in: bool) -> Markup | str:
    """The Architect's pick and note, once made; before, the form to make it (signed in)."""
    if trial.pick:
        which = f"arm {trial.pick.upper()}" if trial.pick in trials.ARMS else "neither"
        return T.verdict(which, (trial.decided_at or "")[:16].replace("T", " "), trial.note, None, [], "")
    if not signed_in:
        return ""
    buttons = [(s.job.arm, s.ready, trials.arm_name(s.job)) for s in sides if s.job.state in ACTIVE]
    waiting = [trials.arm_name(s.job) for s in sides if s.job.state in ACTIVE and not s.ready]
    hint = f"Arm {' and '.join(waiting)} isn't done yet." if waiting else "The other arm's PR closes."
    hidden = _hidden(action="trial-pick", trial=trial.id, back=trials.address(trial.slug, trial.id))
    return T.verdict("", "", "", hidden, buttons, hint)
