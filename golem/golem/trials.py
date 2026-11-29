"""Trials: one request run two ways on one project, side by side, for the Architect to pick one.

A trial's two arms, a and b, are jobs: the same request, each in a mode of its own (modes.py),
so a trial pits harnesses, models or prompt sets against each other. The Architect starts one from a
project's request box ("Compare with"). Each arm:

- starts from the same commit of main, and works on its own branch, in a tree of its own
- takes no turns on its project, and nothing waits for it (turns.py, shipments.py)
- runs in a worker slot of its own, beside the workers setting's, so neither arm's step waits
  for the other's to free one (Scheduler.fill)
- opens its PR and runs CI like any change, but merges nothing: its work waits on its PR
- deploys a preview instead: its PR's commit as a variant of the project, at the project's own
  address for anyone with its cookie (golem-<slug>=t<trial><arm>), on a copy of the project's
  data, so whatever it migrates or writes never touches the live site's (the deployer's
  deploy.py). Its PR has the `preview` label, which has the project's CI keep its image; a
  project whose CI doesn't yet (skills/new-repo.md) gets no preview

At the end of its workflow, an arm waits at its pick (a block golem puts in the arm's copy of
the workflow, `with_pick`). The Trials page shows the arms side by side: what each did, how long
it took and what it cost, its PR and its CI. The Architect picks one, or neither, with a note: the
trial's verdict. The arm they pick ships the usual way, from its push on (catching up with main
first: Scheduler.needs_sync), and is from then on a change like any other. The other closes its
PR. Picking while an arm is still working stops it. Either way each preview comes down, its
copies with it: a variant lives only while its arm waits on the Architect's pick, and golem stops any
other it finds (Scheduler.tidy_variants), so copies of a project's data never pile up.

Once the Architect starts trials over (`just reset-trials`, resettrials.py), a project's Trials tab
and Insights list only the trials started after that (`listed`). The older ones keep their arms'
jobs, and each stays at its own page, which those jobs link to.

Pure, but for `csv`, which reads the arms' logs (compare.py).
"""

from __future__ import annotations

import csv as _csv
import io
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import engine, ledger, modes, plan
from .store import ACTIVE, Job, Step, Store, Trial

ARMS = ("a", "b")
NEITHER = "neither"
PICK = "pick"  # the id of the block an arm waits at
SINCE = "trials_since"  # kv: when the Architect last started trials over (resettrials.py); "" or unset for never
PREVIEW_LABEL = "preview"  # on an arm's PR: the project's CI keeps its image, for its preview
# The line of a project's build workflow that keeps a labelled PR's image (skills/new-repo.md).
KEEPS_PREVIEWS = re.compile(r"labels\.\*\.name,\s*['\"]preview['\"]")


def with_pick(snap: dict) -> dict:
    """An arm's copy of its workflow: everything that went to End goes to a pick first, which
    leaves for End once the Architect's picked (its usual way on: nothing more is predicted), or for the
    arm they picked, back to its last push first (to the lint in front of it), to ship it. Only
    workflows that ship can be run two ways."""
    nodes, edges = snap["nodes"], snap["edges"]
    ends = [nid for nid, n in nodes.items() if n["type"] == "end"]
    pushes = [nid for nid in engine.happy_path(snap) if nodes[nid]["type"] == "push"]
    if not ends or not pushes:
        raise engine.GraphError("only a workflow that ships can be run two ways")
    for outs in edges.values():
        for port, to in outs.items():
            if to in ends:
                outs[port] = PICK
    nodes[PICK] = {"id": PICK, "type": "pick", "ref": PICK, "path": "", "name": PICK}
    lint = next((nid for nid, outs in edges.items() if nodes[nid]["type"] == "lint" and outs.get("pass") == pushes[-1]), pushes[-1])
    edges[PICK] = {"end": ends[0], "ship": lint}
    return snap


def variant(job: Job) -> str:
    """An arm's preview, as the deployer names it: "t3a" (trial 3, arm a)."""
    return f"t{job.trial}{job.arm}"


def cookie(slug: str) -> str:
    """The cookie that says which of a project's variants a browser sees (the deployer's compose.cookie_name)."""
    return f"golem-{slug}"


def keeps_previews(checkout: Path) -> bool:
    """Whether the project's CI keeps a PR's image when it has the preview label."""
    path = checkout / ".github" / "workflows" / "build.yml"
    return path.is_file() and KEEPS_PREVIEWS.search(path.read_text(errors="replace")) is not None


def arm_name(job: Job) -> str:
    """"A", "B": the arm, as the Architect reads it."""
    return job.arm.upper()


def label(job: Job, first: bool = False) -> str:
    """The job as one of its trial's arms: "trial 3, arm A" ("Trial…", `first` in a sentence)."""
    if not job.trial:
        return ""
    return f"{'Trial' if first else 'trial'} {job.trial}, arm {arm_name(job)}"


def mode_name(job: Job) -> str:
    """The arm's mode by name: the one it kept when it started, else the one it was asked to run in."""
    kept = modes.kept((plan.snapshot(job) or {}).get("mode"))
    if kept:
        return kept.name
    found = modes.load().get(job.mode)
    return found.name if found else job.mode


def title(trial: Trial) -> str:
    return trial.title or plan.clean_title(trial.request) or f"Trial {trial.id}"


def at_pick(job: Job, steps: list[Step]) -> bool:
    """Whether the arm is waiting for the Architect's pick: its work done, its PR open."""
    step = plan.current(steps)
    return job.state == "waiting" and step is not None and step.kind == "pick"


def state(trial: Trial, arms: list[Job], steps: dict[int, list[Step]]) -> str:
    """Where the trial stands, in a word or two: "under way", "ready" (every arm still going is at
    its pick), "picked A", "picked neither", or "stopped" (no arm left to pick)."""
    if trial.pick:
        return f"picked {trial.pick.upper() if trial.pick in ARMS else trial.pick}"
    going = [j for j in arms if j.state in ACTIVE]
    if not going:
        return "stopped"
    return "ready" if all(at_pick(j, steps[j.id]) for j in going) else "under way"


def address(slug: str, trial_id: int) -> str:
    """Where a trial's page is: under its project, on its Trials tab (docs/ux decision U9)."""
    return f"/p/{slug}/trials/{trial_id}"


def open_trial(store: Store, slug: str) -> Trial | None:
    """The project's trial still waiting for the Architect's pick, if any: one at a time on a project."""
    for trial in store.trials(slug, limit=20):
        if not trial.pick and going(store, trial):
            return trial
    return None


def going(store: Store, trial: Trial) -> bool:
    """Whether an arm of the trial is still going: working, waiting on the pick, or picked and shipping."""
    return any(j.state in ACTIVE for j in store.arms(trial.id))


def listed(store: Store, slug: str = "", limit: int = 200) -> list[Trial]:
    """The trials a project's Trials tab and Insights list, the latest first: those started since
    the Architect last started trials over (resettrials.py)."""
    return store.trials(slug, limit, since=store.get(SINCE) or "")


def won(trial: Trial, arms: list[Job]) -> str:
    """The mode the Architect picked, by name; "neither"; or "" until they've picked."""
    if not trial.pick:
        return ""
    return next((mode_name(j) for j in arms if j.arm == trial.pick), NEITHER)


def tally(rows: list[tuple[Trial, list[Job]]]) -> list[tuple[str, int]]:
    """How often each mode was picked over these trials, the most first and neither last."""
    counts: dict[str, int] = {}
    for trial, arms in rows:
        if name := won(trial, arms):
            counts[name] = counts.get(name, 0) + 1
    return sorted(counts.items(), key=lambda kv: (kv[0] == NEITHER, -kv[1], kv[0]))


@dataclass
class Side:
    """An arm, for the Trials page: what it ran in, where it is, its PR and CI, and its numbers."""

    job: Job
    steps: list[Step]
    mode: str  # its mode's name
    harness: str  # its mode's: claude | opencode
    model: str  # its model for every other step ("*"), as it ran: a free model by its name
    cost: ledger.Row
    ready_seconds: float | None  # from its first step to its pick; None until it gets there
    preview: str  # how its preview went: "up", or why there's none ("" while it's to come)
    pr: str  # its PR's address, once it has one
    ci: str  # passed | failed | waiting | "" for none yet
    ci_link: str

    @property
    def ready(self) -> bool:
        return at_pick(self.job, self.steps)


def side(job: Job, steps: list[Step], runs: list[dict], now: datetime | None = None) -> Side:
    snap = plan.snapshot(job) or {}
    kept = modes.kept(snap.get("mode"))
    model = ""
    if kept and (every := kept.models.steps.get("*")):
        model = plan.vars_of(job).get("free_model") if every.model == modes.FREE else every.model
        model = "/".join(x for x in (model or every.model, every.effort) if x)
    started = [s.started_at for s in steps if s.started_at]
    picks = [s for s in steps if s.kind == "pick" and s.started_at]
    ready = ledger.seconds(min(started), picks[0].started_at) if started and picks else None
    deploy = next((s for s in reversed(steps) if s.kind == "deploy" and s.started_at), None)
    preview = ("up" if deploy.links.get("preview") else deploy.summary) if deploy and deploy.state in ("done", "skipped") else ""
    pr = next((s.links["pr"] for s in reversed(steps) if s.kind == "pr" and s.links.get("pr")), "")
    checks = next((s for s in reversed(steps) if s.kind == "checks" and s.started_at), None)
    ci = ""
    if checks is not None:
        ci = {"pass": "passed", "fail": "failed"}.get(checks.port, "waiting" if checks.state in ("running", "pending", "waiting") else checks.state)
    harness = kept.harness if kept else (modes.load().get(job.mode).harness if job.mode in modes.load() else "claude")
    return Side(job, steps, mode_name(job), harness, model, ledger.row(job, steps, runs, now or datetime.now(UTC)), ready, preview, pr, ci,
                checks.links.get("ci", "") if checks else "")  # fmt: skip


def csv(store: Store, settings, trial: Trial) -> str:
    """The trial's arms in compare.py's CSV: a row per job, step, run and message, side A then B."""
    from . import compare

    out = io.StringIO()
    w = _csv.DictWriter(out, fieldnames=list(compare.COLUMNS), restval="", lineterminator="\n")
    w.writeheader()
    for job in store.arms(trial.id):
        w.writerows(compare.job_rows(store, arm_name(job), job.slug, 1, job))
    return out.getvalue()
