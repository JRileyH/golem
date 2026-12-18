"""The scheduler: worker slots, each running one job's current step.

A job walks its own copy of a workflow (engine.py), taken when it starts: each step is a
visit to a block, and the output the block leaves by decides the next; nothing else does.
Agent blocks are headless Claude Code runs that do one piece of work and commit it (and,
with several outputs, choose the way on). Every other block is golem's own code: setting
up the repo, pushing, pull requests, waiting for CI, merging, deploying, asking the Architect,
showing them options to pick from (options.py), scripts, counters, conditions and telling
them it's done. Jobs that only look (a question's, proposals') commit, push and deploy
nothing.

With nothing else to do, golem looks for improvements to propose on projects that want
them, and builds the ones the Architect accepts once their project is free (proposals.py).

An upgrade of golem itself waits for the running steps to finish, and holds new steps
until it's done (upgrade.py).

When CI fails or the deployer refuses a commit, the block leaves by its `fail` output: in
golem's built-ins, to a fix and back to the push (workflows/ship.yml). Each step's outcome
is saved, so a crash or a usage limit costs at most the step that was running. Catching up
with main before a turn at building or shipping (turns.py), and merging it in when that
conflicts, are steps golem puts in itself.

Adopting a repo golem didn't make starts with `vet` (adopt.py): golem's own checks and a
survey that changes nothing. Something blocking and golem forgets the project and says why;
otherwise the job goes on like any other that ships.

A trial's two arms (trials.py) run in worker slots of their own, from the same commit of main,
and leave their work on their PRs until the Architect picks one: the one they pick ships the usual way.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import shutil
import signal
import traceback
from contextvars import ContextVar
from string import Template
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import about, adopt, config, digest, engine, glance, inbox, kits, lint, memory, modes, options, plan, pricing, proposals, reports, shipments, staged, stages, stepreport, teardown, trials, triage, turns, upkeep
from .workflows import Library, parts_for
from .cards import Cards
from .config import Settings
from .deployer_client import IMAGE_GONE, Deployer, DeployerError, Deployment
from .harness import OOM, VERDICT_SCHEMA, VERDICTS, WRAPUP_SCHEMA, Harness, RunResult, model_env, wrapup_schema
from .history import records
from .talk import STATUS, Talk
from .upgrade import Upgrades
from .prompts import Prompts
from .tokens import REWRITE_EVERY, RUN_LEFT, Tokens, write_hosts
from .store import ACTIVE, DIGEST, INTERNAL, LOOKS, MAX_WORKERS, REPORT, TRIAGE, UPKEEP, Job, Project, Proposal, Shipment, Step, Store, Trial, later, now
from .watch import Steps, Tail, span
from .workspace import JOB_BRANCHES, PullRequest, Workspace, WorkspaceError

log = logging.getLogger(__name__)
# The job and step a worker slot is on: what golem says while it's on them is their activity.
DOING: ContextVar[tuple[int | None, int | None]] = ContextVar("doing", default=(None, None))

WRAPUP_TURNS = 15
FIX_TURNS = 150
TEST_TIMEOUT = 1200  # seconds a Test block gives bin/test
GITHUB_RETRY = 60  # seconds before a run's GitHub token that couldn't be renewed is tried again
SCRIPT_TAIL = 4096  # bytes of a failed script's output the next agent block gets
SURVEY_TURNS = 100  # install, run the tests, read for what it needs
# With HARNESS=fake there's no worker to survey a repo golem adopts: its own checks still run.
FAKE_SURVEY = {"tests": {"result": "passed", "command": "", "detail": "not run (HARNESS=fake)"}, "missing": [], "needs": []}
# How long a step that failed waits before each try again; after the last, golem asks the Architect. Waiting
# frees its worker slot for other jobs, so a longer wait costs this job time, not the queue; it gives
# a blip at GitHub, Anthropic or npm time to pass.
ERROR_BACKOFF = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))
MAX_ATTEMPTS = len(ERROR_BACKOFF) + 1  # failed attempts at one step before asking the Architect for help
RESOLVE_TURNS = 150
MAX_RESOLVES = 3  # resolve steps in one job (conflicts with main) before asking the Architect for a hint
LIMIT_RETRY = timedelta(minutes=30)
CI_POLL = timedelta(seconds=20)  # how often CI is checked while a step waits for it
CI_START_TIMEOUT = timedelta(minutes=10)  # no workflow run on a commit by then: the repo has no CI
CI_TIMEOUT = timedelta(minutes=60)  # CI started but still not finished: something's wrong at GitHub
IDLE_POLL_SECONDS = 30
GONE = "Checklist mode is gone: passed over"  # a checklist's step left in a job (its records stay: steps.item)
# Each slot's localhost ports for dev servers: GOLEM_PORT to GOLEM_PORT+9 (worker_env), clear of
# the usual defaults (3000, 4173, 5173, 8080) so a worker that forgets still can't take another's.
PORTS = 20000
PORTS_PER_SLOT = 100
MONITOR_SECONDS = 15  # how often a running agent step is checked on
VARIANTS_EVERY = timedelta(minutes=10)  # how often golem stops the deployer's variants it no longer wants (tidy_variants)
HEARTBEAT_SECONDS = 20 * 60  # no news from an agent step this long: say what it's on
# Nothing logged this long and the run is stopped and retried. Claude Code logs while it
# thinks, and its commands time out after ten minutes, so a live run is never this quiet.
STUCK_SECONDS = 30 * 60
RUN_ERROR = 500  # characters of a run's error kept with it (runs.error): enough to tell a memory kill (harness.OOM)
# Never handed to workers: only the Architect deleting a project deletes its data, and only the
# Architect changes jobs in the web app.
# GH_TOKEN: a run reads GitHub with a token of its own, for its one project and read-only (give_github).
WORKER_ENV_DENY = frozenset({"DEPLOYER_ADMIN_SECRET", "GOLEM_WEB_PASSWORD", "GH_TOKEN", "GITHUB_TOKEN"})
# Golem's own steps whose results are posted in the project's conversation (for a pick, how the
# Architect's reply was read). The rest (setup, push, CI, merge) show in the web app;
# failures are always posted.
ANNOUNCED = {"pr", "deploy", "choose"}
# Steps that work in the job's tree (made by setup, vet or refresh, the first step).
USES_TREE = ("agent", "test", "lint", "push", "merge", "deploy", "alert", "sync")
class Unstageable(Exception):
    """A job that's only ever staged (staged.ALWAYS) on a project whose changes can't be: why."""


SWITCH = "kit_switch"  # the workflow that moves a project to another kit (kits.py, do_kit_switch)
TREE_STEPS = ("setup", "vet", "starter", "kit-upgrade", "kit-switch", "agent", "test", "sync", "push", "merge")  # steps after which the branch's commit is kept


@dataclass
class Running:
    """A job whose current step is running: its project, the worker slot it has, its task."""

    slug: str
    slot: int
    task: asyncio.Task
    own: bool = False  # a trial's arm (trials.py): in a slot of its own, beside the workers setting's


@dataclass
class Outcome:
    """How a step went.

    done, skipped: on to the next step.  wait: check again shortly (CI is running).
    fix: something the project's code has to fix; a fix step and a retry follow.
    error: try the step again later, then ask the Architect.  limit: out of Claude usage.
    blocked: the worker asked the Architect a question.  checkin: the step waits for the
    Architect's reply (a check-in, or their pick of some options).  refused: golem won't adopt
    the repo; `problem` says why, and the project goes.  resolve: main moved under the job and
    conflicts with its work; a resolve step merges them, and the catch-up goes again.
    """

    state: str
    summary: str = ""
    links: dict[str, str] = field(default_factory=dict)
    problem: str = ""
    session_id: str | None = None
    port: str = ""  # the block's output it leaves by; "" for its usual one (its first)
    counters: dict[str, int] = field(default_factory=dict)  # counters it sets, at its level (vet's gaps)
    context: str | None = None  # what it found for the next agent block, if anything
    said: str = ""  # what golem tells the Architect about it, where that isn't the usual
    detail: str = ""  # for an error: all a failed command printed, for the step's log


class Scheduler:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        chat: Talk,
        harness: Harness,
        workspace: Workspace,
        prompts: Prompts,
        deployer: Deployer,
        agents: dict[str, Harness] | None = None,
        tokens: Tokens | None = None,
    ):
        self.settings = settings
        self.tokens = tokens  # each project's GitHub token (tokens.py); None where there's no GitHub (the fake harness, tests)
        self.store = store
        self.chat = chat
        self.harness = harness  # Claude Code: workers, and golem's own reading (cards, replies)
        self.agents = agents or {}  # who else can do a job's agent steps, by name (store.AGENTS)
        self.workspace = workspace
        self.prompts = prompts
        self.deployer = deployer
        self.cards = Cards(settings, store, harness)
        self.upgrades = Upgrades(store, deployer, chat)
        # The workflows jobs run (workflows.py), signed with a secret workers never get.
        self.library = Library(store, settings.process_dir / "workflows", settings.web_password)
        kits.installed_in(settings.installed_kits)  # beside golem's own
        self.running: dict[int, Running] = {}  # by job id
        self.shipping_out: set[int] = set()  # shipments whose riders are being seen out (ship_out)
        self.trial_locks: dict[int, asyncio.Lock] = {}  # by trial: its arms set up one at a time (do_setup)
        self.variants_tidied: datetime | None = None  # when tidy_variants last looked
        self._wake = asyncio.Event()

    # --- control --------------------------------------------------------------

    @property
    def paused(self) -> bool:
        return self.store.get("scheduler_paused") == "1"

    def set_paused(self, paused: bool) -> None:
        self.store.put("scheduler_paused", "1" if paused else "0")
        self.wake()

    def wake(self) -> None:
        self._wake.set()

    @property
    def workers(self) -> int:
        """How many steps may run at once, across projects (set on the settings page). One by default."""
        value = self.store.get("workers") or "1"
        return min(max(int(value), 1), MAX_WORKERS) if value.isdigit() else 1

    def counted(self) -> int:
        """The steps running in the workers setting's slots: a trial's arms run in slots of their own."""
        return sum(1 for r in self.running.values() if not r.own)

    def running_jobs(self) -> list[Job]:
        """The jobs whose current step is running, in the order they started."""
        return [job for job in map(self.store.job, self.running) if job is not None]

    def kill(self, job_id: int) -> bool:
        """Stop a job for good. Returns False if it had already finished."""
        job = self.store.job(job_id)
        if job is None or job.state in ("done", "failed", "killed"):
            return False
        self.store.update_job(job_id, state="killed")
        self.store.stop_steps(job_id)  # red, not under way for good
        if job_id in self.running:
            self.running[job_id].task.cancel()
        for s in self.store.shipping(job.slug):  # it was shipping others' changes with its own: they're ready again
            if s.carrier == job_id:
                self.store.end_shipment(s.id, "dropped")
                log.info("shipment %s dropped: job %s stopped", s.id, job_id)
        if job.trial or job.staged:  # a trial's arm or a staged change: its preview goes at the scheduler's next look (tidy_variants)
            self.variants_tidied = None
        self.wake()
        return True

    async def drop_project(self, slug: str) -> None:
        """Kill the project's unfinished jobs and wait for its running steps to stop."""
        tasks = {r.task for r in self.running.values() if r.slug == slug}
        for job in self.store.jobs(ACTIVE, limit=10_000):
            if job.slug == slug:
                self.kill(job.id)
        if tasks:
            await asyncio.wait(tasks)

    # --- loop -----------------------------------------------------------------

    async def run_forever(self) -> None:
        for job in self.store.requeue_interrupted():
            log.info("job %s was interrupted; it carries on from its current step", job.id)
        for job in self.store.jobs(ACTIVE, limit=10_000):  # under way from before workflows: a graph of their own
            if not job.graph and (self.store.steps(job.id) or self.store.runs(job.id)):
                try:
                    self.ensure_started(job)
                except Exception:
                    log.exception("job %s from before workflows couldn't carry on as one", job.id)
                    self.store.update_job(job.id, state="waiting")
        self.backfill = asyncio.create_task(self.missing_cards())
        self.costs = asyncio.create_task(self.missing_costs())
        self.versions = asyncio.create_task(self.upgrades.watch_forever())
        try:
            while True:
                await self.tidy()  # what jobs that ended left
                await self.tidy_variants()  # previews no arm waits with any more
                await self.ship_out()  # the jobs that rode along in a shipment that's over
                if self.upgrades.holding():  # nothing new starts; the upgrade goes once nothing's running
                    if self.upgrades.state == "pending" and not self.running:
                        await self.upgrades.start()
                    await self.idle()
                    continue
                if not self.paused:
                    await self.build_accepted()
                    if not self.fill() and (self.propose() or self.triage_reports() or self.condense() or self.keep_memories()) is not None:
                        continue
                await self.idle()
        except asyncio.CancelledError:  # golem is shutting down; the jobs carry on when it starts
            for r in list(self.running.values()):
                r.task.cancel()
            raise

    def pick(self, at: str | None = None, full: bool = False) -> Job | None:
        """The next job to start a step of: the highest priority queued one that can go. On a
        project that allows several changes at once, a job goes unless another has the turn its
        step needs (turns.py); otherwise a project's steps run one at a time. A trial's arm not
        yet picked goes beside anything, in a slot of its own (trials.py): with every other slot
        taken (`full`), only one of those can."""
        busy = {r.slug for r in self.running.values() if not r.own}
        for job in self.store.ready_jobs(at):
            if job.id in self.running or (full and not self.store.on_trial(job)):
                continue
            if turns.behind(self.store, job) is not None:  # it waits to start: in order
                continue
            if shipments.rides(self.store, job):  # another job's ship steps are shipping its work (shipments.py)
                continue
            if self.side_by_side(job):
                if turns.blocked_by(self.store, job, set(self.running)) is None:
                    return job
            elif job.slug not in busy:
                return job
        return None

    def side_by_side(self, job: Job) -> bool:
        """Whether the job's steps can run beside others on its project: each job in a tree of
        its own, on a project that allows more than one change at once (or as a trial's arm),
        with nothing from before trees under way there."""
        project = self.store.project(job.slug)
        if not job.worktree or project is None or (project.parallel_jobs <= 1 and not self.store.on_trial(job)):
            return False
        others = self.store.change_jobs(job.slug, arms=True) + [j for j in self.running_jobs() if j.slug == job.slug]
        return all(j.worktree for j in others)

    def fill(self) -> bool:
        """Start steps while there's a free worker slot and a job to give it. Whether any started.
        With fewer slots than are running (the setting was lowered), nothing new starts. A trial's
        arms run in slots of their own, so neither waits for one (trials.py)."""
        started = False
        while (job := self.pick(full=self.counted() >= self.workers)) is not None:
            self.dispatch(job)
            started = True
        return started

    def dispatch(self, job: Job) -> None:
        """Start the job's current step in the lowest free worker slot. Made ready here, before
        the next pick, so that pick sees the turn it takes."""
        self.prepare(job)
        taken = {r.slot for r in self.running.values()}
        slot = next(i for i in range(len(taken) + 1) if i not in taken)
        self.running[job.id] = Running(job.slug, slot, asyncio.create_task(self.work(job)), own=self.store.on_trial(job))

    async def work(self, job: Job) -> None:
        """A step in its slot, giving the slot back when it ends however it ends."""
        try:
            await self.step(job)
        except asyncio.CancelledError:
            log.info("job %s stopped", job.id)
            raise
        except Exception as e:
            log.error("job %s crashed", job.id, exc_info=e)
            await self.retry_or_ask(job, f"golem error: {e!r}", traceback.format_exc())
        finally:
            self.running.pop(job.id, None)
            self.wake()

    async def idle(self) -> None:
        """Wait to be woken, or IDLE_POLL_SECONDS."""
        try:
            await asyncio.wait_for(self._wake.wait(), IDLE_POLL_SECONDS)
        except TimeoutError:
            pass
        self._wake.clear()

    def propose(self) -> Job | None:
        """With nothing else to do (a worker spare), a proposals job for the project most overdue for one."""
        project = proposals.due(self.store, datetime.now(UTC), spare=self.counted() < self.workers)
        if project is None:
            return None
        job = proposals.start(self.store, project)
        log.info("job %s: %s on %s", job.id, job.request, project.slug)
        return job

    def triage_reports(self) -> Job | None:
        """With nothing else to do (a worker spare), golem's triage of the reports about itself, if
        it's on and they're due one (triage.py). Only on a golem dev's box: anyone else's sends
        reports to golem's maintainers instead, since its fixes are to golem's repo."""
        if not self.settings.dev or not triage.due(self.store, datetime.now(UTC), spare=self.counted() < self.workers):
            return None
        job = triage.start(self.store)
        log.info("job %s: %s", job.id, job.request)
        return job

    def condense(self) -> Job | None:
        """With nothing else to do (a worker spare), a rewrite of the brief golem's proposals prompts
        have of what the Architect decided, once enough decisions have come since (digest.py)."""
        slug = digest.due(self.store, spare=self.counted() < self.workers)
        if not slug:
            return None
        job = digest.start(self.store, slug)
        log.info("job %s: %s", job.id, job.request)
        return job

    def keep_memories(self) -> Job | None:
        """With nothing else to do (a worker spare), golem's upkeep of a project's memories, nightly
        or when the Architect asked, once nothing is under way on it (upkeep.py)."""
        found = upkeep.due(self.store, datetime.now(UTC), spare=self.counted() < self.workers)
        if found is None:
            return None
        slug, asked = found
        run = asked or self.store.add_upkeep(slug, "nightly", "asked")
        wanted = any(t.get("restore") for t in self.store.memory_tombstones(slug, "project").values())
        if not (self.workspace.path(slug) / memory.FOLDER).is_dir() and not wanted:  # nothing to keep: no job, no tree
            self.store.update_upkeep(run, state="quiet", notes="No memories yet.")
            return None
        job = upkeep.start(self.store, slug, run)
        log.info("job %s: %s", job.id, job.request)
        return job

    async def build_accepted(self) -> None:
        """A change job for each proposal the Architect accepted, queued at once like anything they ask
        for: it waits its turn behind the project's changes under way (turns.behind), and says so."""
        for p in self.store.unbuilt_proposals():
            project = self.store.project(p.slug)
            if project is None:
                continue
            wf = self.library.fallback("change")
            job = self.store.add_job(p.slug, "change", proposals.request(p), wf.key if wf else "feature", title=plan.clean_title(p.title))
            job = self.store.update_job(job.id, workflow=wf.key if wf else "", mode=plan.mode_for(project))
            if p.issue:  # the job works on the proposal's issue, and its PR closes it
                job = self.store.update_job(job.id, issue=p.issue)
            self.store.set_built_by(p.id, job.id)
            await self.say(project, f"Building the proposal you accepted: {p.title} (job {job.id}).", notice=True, job=job)
            self.wake()

    async def record_decision(self, p: Proposal) -> None:
        """The Architect's decision on the proposal's issue, closing it if they turned it down or dismissed it. Only a record."""
        if p.issue:
            await self.workspace.comment_issue(p.slug, p.issue, proposals.decision(p), close=p.state in ("rejected", "dismissed"))

    def ensure_started(self, job: Job) -> list[Step]:
        """The job's steps; the first time, its own copy of its workflow and its first step."""
        job = self.store.job(job.id) or job
        steps = self.store.steps(job.id)
        if job.state not in ACTIVE or steps:
            return steps
        job = self.pin(job)
        moved = engine.advance(plan.snapshot(job), plan.vars_of(job), [], None, None, job.id)
        return self.store.advance(job.id, None, {}, moved.rows, moved.vars)

    ensure_steps = ensure_started

    def pin(self, job: Job) -> Job:
        """The job's own copy of its workflow: nothing done to the workflow from now on changes it.
        One golem doesn't have (any more), its start type's fallback, and the Architect is told. A triage
        job took its copy when it was made, from golem's code (triage.py), as does a report job
        (stepreport.py): no workflow is one."""
        if job.start in (TRIAGE, REPORT, DIGEST, UPKEEP):
            if job.graph:
                return job
            mode = plan.mode_of(self.store, job)
            made = {TRIAGE: triage, REPORT: stepreport, DIGEST: digest, UPKEEP: upkeep}[job.start]
            snap = {**made.snapshot(), "mode": mode.record()}
            return self.store.update_job(job.id, workflow=job.start, mode=mode.key, graph=json.dumps(snap), graph_hash=engine.digest(snap))
        project = self.store.project(job.slug)
        key, _ = plan.workflow_for(job, project)
        mode = plan.mode_of(self.store, job, project)
        wf = self.library.get(key)
        if wf is None or wf.start != job.start:
            fallback = self.library.fallback(job.start)
            if fallback is None:
                raise engine.GraphError(f"golem has no workflow for {job.start} jobs")
            log.warning("job %s: no workflow %s for it; using %s", job.id, key, fallback.key)
            self.store.add_message(job.slug, "golem", f"Job {job.id} couldn't use {key or 'its workflow'}, so it's running {fallback.name}.", job_id=job.id)
            wf = fallback
        wf = self.library.instead(wf, mode)
        snap = self.library.pin(wf, job.start, mode)
        if job.trial:  # an arm: it waits for the Architect's pick at the end (trials.py)
            snap = trials.with_pick(snap)
        return self.store.update_job(job.id, workflow=wf.key, mode=mode.key, graph=json.dumps(snap), graph_hash=engine.digest(snap))

    def stage(self, job: Job, project: Project) -> tuple[Job, str]:
        """Whether a change is staged (staged.py), settled at its setup, once its tree has the latest
        main (whether the project's CI keeps PR images is main's to say): staged, its copy of its
        workflow gets a promote block before End. The job, and how it ships, in words."""
        if not staged.stageable(job, project):
            return job, ""
        if job.staged:
            return job, "It'll be staged: a preview for you to promote."
        always = job.workflow in staged.ALWAYS  # moving its kit: never straight to live
        if self.store.card(project.slug) is None:  # not live yet: nothing to stage it against, and nothing to say
            if always:
                raise Unstageable("it isn't live yet")
            return job, ""
        if not staged.chosen(job, project):
            return job, "YOLO: straight to the live site."
        why = staged.why_not(project, True, trials.keeps_previews(self.checkout(project, job)))
        if why:
            if always:
                raise Unstageable(why)
            return job, f"Straight to the live site, not staged: {why}."
        snap = plan.snapshot(job)
        if snap is None or staged.BLOCK in snap["nodes"]:
            return job, ""
        snap = staged.with_promote(snap)
        job = self.store.update_job(job.id, graph=json.dumps(snap), graph_hash=engine.digest(snap), staged=staged.BUILDING)
        return job, "It'll be staged: a preview for you to promote."

    def insert(self, job_id: int, steps: list[Step], after: int) -> None:
        """Steps golem puts in where they're needed (a fix, a catch-up with main, another round),
        after the step at position `after`, each with the turn it takes (plan.turn_of): one put in
        is part of the turn of the step it comes before."""
        self.store.add_steps(job_id, steps, after=after)
        steps = self.store.steps(job_id)
        for s in steps:
            if not s.turn:
                self.store.update_step(s.id, turn=plan.turn_of(steps, s))

    def prepare(self, job: Job) -> Step | None:
        """The job's current step, ready to run: the job's steps written the first time, a catch-up
        with main put in where its turn at building or shipping begins (turns.py), the other changes
        ready to ship going with it if it's shipping (shipments.py), the job running and its step
        started. None if it has no step left."""
        steps = self.ensure_steps(job)
        step = plan.current(steps)
        if step is None:
            return None
        if self.needs_sync(job, steps, step):
            self.insert(job.id, [Step(0, job.id, 0, "sync", "sync", turn=plan.turn_of(steps, step))], after=step.position - 1)
            steps = self.store.steps(job.id)
            step = plan.current(steps)
            if plan.turn_of(steps, step) == "ship" and (found := shipments.form(self.store, self.store.job(job.id), step.id)):
                log.info("job %s ships jobs %s with it", job.id, ", ".join(map(str, found.riders)))
        self.store.update_job(job.id, state="running")
        if step.started_at is None:
            step = self.store.update_step(step.id, state="running", started_at=now())
        return step

    def needs_sync(self, job: Job, steps: list[Step], step: Step) -> bool:
        """Whether a change's branch should catch up with main before this step: the first of a
        turn at building or shipping, on a project where changes take turns. Others may have
        shipped since it branched; building and shipping start from what's live. A trial's arm
        stays on the commit its trial started from until the Architect picks it, and the one they pick
        catches up wherever it is: main moved on while it waited (trials.py). A staged change catches
        up wherever it is too, before its preview and once it's promoted, and on a project with staged
        changes main can move under any change, as one is promoted (staged.py)."""
        if job.kind != "change" or job.start in LOOKS or not job.worktree or step.started_at or step.kind == "sync":
            return False
        if self.store.on_trial(job):
            return False
        project = self.store.project(job.slug)
        alone = project is not None and project.parallel_jobs <= 1 and not job.trial and not job.staged and not self.store.has_staged(job.slug)
        if project is None or alone or plan.turn_of(steps, step) not in turns.TURNS:
            return False
        return plan.run_before(steps, step)[0].position == step.position  # a catch-up before it would be in its turn

    async def step(self, job: Job) -> None:
        """Do the job's current step and act on how it went."""
        project = self.store.project(job.slug)
        step = self.prepare(job)
        if step is None:
            self.store.update_job(job.id, state="done")
            return
        job = self.store.job(job.id)
        DOING.set((job.id, step.id))  # what's said from here on is this job's, at this step
        if await self.guarded(job, project, step):
            return
        try:
            if job.worktree and step.kind in USES_TREE:  # made by its first step; back if it was lost
                await self.workspace.ensure_tree(project.slug, job.id)
            outcome = await getattr(self, "do_" + step.kind.replace("-", "_"))(job, project, step)
        except (WorkspaceError, DeployerError) as e:
            outcome = Outcome("error", problem=str(e), detail=getattr(e, "detail", ""))
        if self.store.job(job.id).state == "killed":
            return
        if outcome.state in ("done", "skipped", "failed") and job.worktree and step.kind in TREE_STEPS:
            await self.mark_head(job, project, step)
        await self.settle(self.store.job(job.id), project, self.store.step(step.id), outcome)

    async def mark_head(self, job: Job, project: Project, step: Step) -> None:
        """Where the job's branch is after a step: what came after it is told from here (about.py),
        and the lines its commits changed, since the step before that kept one (Insights' size of a change)."""
        try:
            head = await self.workspace.head(project.slug, job=self.tree(job))
            before = about.head_before(self.store.steps(job.id), step)
            lines = await self.workspace.lines(project.slug, before, job=self.tree(job)) if before and head else None
            self.store.update_step(step.id, head=head, lines=lines)
        except WorkspaceError:
            pass

    async def settle(self, job: Job, project: Project, step: Step, outcome: Outcome) -> None:
        name = plan.label(step)
        match outcome.state:
            case "done" | "skipped" | "failed":  # on to the block its output is wired to
                state = outcome.state
                closed = {"state": state, "summary": outcome.summary, "links": outcome.links, "ended_at": now(),
                          "error": outcome.problem if state == "failed" else None}  # fmt: skip
                finished, steps = self.walk_on(job, step, outcome, closed)
                self.store.update_job(job.id, state="done" if finished else "queued", attempts=0, resume_session=None)
                quiet = job.start in LOOKS  # its last step says it
                nxt = plan.current(steps)
                if state == "failed" and not (nxt and nxt.kind == "checkin"):  # a check-in after says it itself
                    fixing = " Fixing it." if nxt and nxt.kind == "agent" else ""
                    await self.say(project, f"✗ {name}: {outcome.summary}.{fixing}", notice=True)
                elif state == "done" and not quiet and (step.kind == "agent" or step.kind in ANNOUNCED):
                    link = next(iter(outcome.links.values()), "")
                    ahead = "" if finished else f"\nNext: {plan.upcoming(plan.planned(self.settings, self.store, self.store.job(job.id)), step)}."
                    await self.say(project, _join(f"✓ {name}: {outcome.summary}", link) + ahead, notice=True)
            case "wait":
                self.store.update_step(step.id, summary=outcome.summary, links=outcome.links)
                self.store.update_job(job.id, state="parked", retry_at=later(CI_POLL), attempts=0)
            case "resolve":  # main moved under it and conflicts: a worker merges them, then it catches up again
                self.store.update_step(step.id, state="failed", summary=outcome.summary, error=outcome.problem, ended_at=now())
                steps = self.store.steps(job.id)
                tries = sum(1 for s in steps if s.kind == "agent" and s.name == "resolve")
                resolve = Step(0, job.id, 0, "agent", "resolve", RESOLVE_TURNS, problem=outcome.problem, turn=step.turn)
                self.insert(job.id, [resolve, Step(0, job.id, 0, "sync", "sync", turn=step.turn)], after=step.position)
                if tries < MAX_RESOLVES:
                    self.store.update_job(job.id, state="queued", attempts=0)
                    said = outcome.said or f"Main moved on under {plan.title(job)}: {outcome.summary}. Merging it in."
                    await self.say(project, said, notice=True)
                else:
                    self.store.update_job(job.id, state="waiting", attempts=0)
                    self.incident(
                        job, step, ("resolve",), "friction", "blocked",
                        f"Merging main into a change still conflicted after {tries} resolve steps", outcome.problem,
                    )  # fmt: skip
                    await self.say(
                        project,
                        f"I've tried to merge main into {plan.title(job)} {tries} times and it still conflicts: "
                        f"{outcome.summary}.\n\nReply with a hint and I'll try again, or stop the job.",
                    )
            case "checkin":
                self.store.update_step(step.id, state="waiting", summary=outcome.summary or "Waiting for your reply.")
                self.store.update_job(job.id, state="waiting", attempts=0)
            case "blocked":
                self.store.update_step(step.id, summary=f"Asked you: {outcome.summary}")
                self.store.update_job(job.id, state="waiting", attempts=0, resume_session=outcome.session_id)
                await self.say(project, _join(f"Question: {outcome.summary}", outcome.links.get("link", "")) + "\n\nReply here and I'll carry on.")
            case "limit":
                self.store.update_job(job.id, state="parked", retry_at=later(LIMIT_RETRY))
                if self.store.get("limit_notice") != "1":
                    self.store.put("limit_notice", "1")
                    await self.status(f"Hit the Claude usage limit during {project.name}; parked it and retrying every 30 minutes.")
                return
            case "error":
                self.store.update_step(step.id, state="pending", error=outcome.problem, started_at=None)
                if outcome.detail:  # the whole of what failed, each try, kept where its runs' logs are
                    with self.error_log(job, step).open("a") as out:
                        out.write(f"--- {now()}: {outcome.problem}\n{outcome.detail}\n\n")
                await self.retry_or_ask(job, outcome.problem, outcome.detail)
            case "refused":  # nothing was written to the repo: golem forgets it was ever asked
                await self.status(outcome.problem)  # golem's news, on Now: the project's page goes with it
                await teardown.forget_project(project, self.settings, self.store, self.workspace)
                log.info("didn't adopt %s: %s", project.slug, outcome.summary)
                return
        self.store.put("limit_notice", "0")
        await self.ship_out()  # past its run of ship steps, it's shipped what rode along with it

    async def skip_now(self, job: Job, step: Step, summary: str) -> None:
        """The Architect skipped a step from the web app: it's passed over by its `skip_to` output."""
        await self.settle(self.store.job(job.id), self.store.project(job.slug), step, Outcome("skipped", summary))

    def walk_on(self, job: Job, step: Step, outcome: Outcome, closed: dict) -> tuple[bool, list[Step]]:
        """Close a step and write what comes after it: for a block of the job's workflow, the
        block its output is wired to (engine.advance), in the same transaction. Whether the job's
        finished, and its steps."""
        block = plan.node(job, step)
        if block is None:  # golem put it in (a catch-up with main), or from before workflows: the next is written already
            self.store.update_step(step.id, **closed)
            steps = self.store.steps(job.id)
            return plan.current(steps) is None, steps
        snap, vars = plan.snapshot(job), plan.vars_of(job)
        outs = engine.ports(block)
        port = outcome.port or (block.get("skip_to") if outcome.state == "skipped" and outcome.summary == engine.SKIPPED else "") or (outs[0] if outs else "")
        closed["port"] = port
        for name, value in outcome.counters.items():
            vars["counters"][engine.counter_key(block, name)] = value
        if outcome.context is not None:
            vars["context"] = outcome.context
        if outcome.state == "failed":  # for a check-in after it to say, and the next agent to fix
            vars["context"] = outcome.problem
            vars["failure"] = {"label": plan.label(step), "summary": outcome.summary}
        if not outs:  # an End: nothing comes after it
            steps = self.store.advance(job.id, step.id, closed, [], vars)
            return True, steps
        trace = self.store.steps(job.id)
        for s in trace:  # the step closing, as it will be, for the counts the walk makes
            if s.id == step.id:
                s.state, s.port = outcome.state, port
        moved = engine.advance(snap, vars, trace, step.node_id, port, job.id, self.guard())
        steps = self.store.advance(job.id, step.id, closed, moved.rows, moved.vars)
        return moved.finished or plan.current(steps) is None, steps

    def guard(self) -> tuple[int, int]:
        """Visits to one block, and agent runs in a job, before golem stops to ask whether to go on."""
        visits, runs = self.store.get("guard_visits") or "", self.store.get("guard_runs") or ""
        return (int(visits) if visits.isdigit() else engine.GUARD_VISITS, int(runs) if runs.isdigit() else engine.GUARD_RUNS)

    async def guarded(self, job: Job, project: Project, step: Step) -> bool:
        """Whether the loop guard stopped the job before this step (engine.advance set it): it's
        been round a loop too often, so golem asks the Architect before it spends more. Their reply lets it
        go round as many times again."""
        vars = plan.vars_of(job)
        guard = vars["guard"]
        if not step.node_id or guard.get("hit") != step.node_id:
            return False
        if guard.get("asked"):  # the Architect has replied
            vars["guard"] = {"rounds": guard.get("rounds", 0) + 1, "hit": ""}
            self.store.update_job(job.id, vars=vars)
            return False
        vars["guard"] = {**guard, "asked": True}
        self.store.update_job(job.id, vars=vars, state="waiting", attempts=0)
        steps = self.store.steps(job.id)
        runs = sum(1 for s in steps if s.kind == "agent" and s.started_at and s.id != step.id)
        lately = [f"- {plan.label(s)} ({s.state}): {s.error or s.summary or ''}"[:300] for s in steps if s.started_at][-8:]
        self.incident(
            job, step, ("guard", job.workflow, step.name), "friction", "blocked",
            f"The loop guard stopped a job at {plan.label(step)}: {step.visit} visits, {runs} agent runs",
            "The steps before it:\n" + "\n".join(lately),
        )  # fmt: skip
        await self.say(
            project,
            f"{plan.title(job)} has come round to {plan.label(step)} {step.visit} times ({runs} agent runs so far), "
            "more than I'll go without asking. Reply to let it carry on (with a hint, if you have one), or stop the job.",
        )
        return True

    async def retry_or_ask(self, job: Job, error: str, detail: str = "") -> None:
        """A step that failed: tried again a while later, or after the last try, the Architect asked.
        Each failure is one of golem's incidents (reports.py): `detail` is all that failed said."""
        job = self.store.job(job.id)
        if job is None or job.state == "killed":  # gone with its project, or stopped
            return
        attempts = job.attempts + 1
        project = self.store.project(job.slug)
        step = plan.current(self.store.steps(job.id))
        if step is not None:
            kind = "bug" if error.startswith("golem error:") else "friction" if step.kind == "agent" else "environment"
            same = OOM if error.startswith(OOM) else reports.normalize(error, job.slug)  # whatever command it was running
            self.incident(
                job, step, ("retry", step.kind, step.name, same), kind,
                "minor" if attempts < MAX_ATTEMPTS else "blocked", f"{plan.label(step)} failed: {_first_line(error, 160)}",
                f"{error}\n\n{detail}".strip(),
            )  # fmt: skip
        if attempts < MAX_ATTEMPTS:
            wait = ERROR_BACKOFF[attempts - 1]
            self.store.update_job(job.id, state="parked", attempts=attempts, retry_at=later(wait), resume_session=None)
            log.warning("job %s attempt %s failed: %s", job.id, attempts, error)
            return
        if job.start in ("propose", TRIAGE, REPORT, DIGEST, UPKEEP):  # nothing waits on it: no reason to interrupt the Architect, just stop
            self.store.update_job(job.id, state="failed", attempts=0, resume_session=None)
            self.store.stop_steps(job.id)
            if job.start == UPKEEP and (run := self.store.upkeep_of(job.id)):
                self.store.update_upkeep(run["id"], state="failed", notes=error[:2000])
            what = {TRIAGE: "triaging the reports about golem", REPORT: f"the report you asked for on step #{stepreport.step_of(job)}",
                    DIGEST: "condensing what you decided on golem's proposals", UPKEEP: f"keeping the memories of {upkeep.of(job)} true"}  # fmt: skip
            what = what.get(job.start, "looking for proposals")
            await self.say(project, f"I couldn't finish {what}: {error[:300]}", notice=True)
            return
        # Stuck after retries is one of the few reasons to interrupt the Architect.
        self.store.update_job(job.id, state="waiting", attempts=0, resume_session=None)
        name = plan.label(step) if step else "the job"
        # Only a worker reads a hint; golem's own steps (merge, deploy...) just go again.
        ask = "Reply with a hint and I'll try again" if step and step.kind == "agent" else "Reply to try again"
        await self.say(project, f"I'm stuck on {name} after {MAX_ATTEMPTS} tries: {error[:400]}\n\n{ask}, or stop the job.")

    # --- agent steps ----------------------------------------------------------

    async def do_agent(self, job: Job, project: Project, step: Step) -> Outcome:
        """One headless run that does the step's work on the job's branch and commits it. A
        question's or a proposal's looks at the checkout as it is (main, or a job's work under
        way), and anything it changes there is put back."""
        if step.name == "item" and not step.node_id:  # a checklist item's build, from checklist mode (gone)
            return Outcome("skipped", GONE)
        block = plan.node(job, step) or {}
        looking, tree = job.start in LOOKS, self.tree(job)
        if project.slug == INTERNAL:  # golem's own job: no repo, a scratch directory (checkout)
            branch, was_clean = "", False
        elif looking:
            branch = await self.workspace.current_branch(project.slug, job=tree)
            was_clean = await self.workspace.clean(project.slug, job=tree)
        else:
            branch = self.branch(job)
            await self.workspace.start_branch(project.slug, branch, job=tree)
        notes = self.store.pending_notes(job.id, step.id, step.node_id)
        feedback = [text for _, text in notes]
        intro, instructions = self.instructions(job, step, block)
        outputs = [o for o in block.get("outputs") or [] if not block.get("contract")]
        if job.resume_session:
            prompt, resume = self.prompts.resume(feedback), job.resume_session
        elif job.start == "propose":
            jobs, said = self.history(project, job)
            brief = self.store.digest(project.slug)  # decisions up to its `upto` are condensed in it (digest.py)
            earlier = [p for p in self.store.proposals(project.slug, limit=proposals.PAST_SHOWN)
                       if p.job_id != job.id and (p.state == "open" or not brief or (p.decided_at or "") > brief[1])]  # fmt: skip
            lens = proposals.lens(self.store, job)
            prompt, resume = self.prompts.proposals(project, job, intro, instructions, step, branch, lens, jobs, said, earlier,
                                                    brief[0] if brief else ""), None  # fmt: skip
        elif job.start == "look":
            busy = self.store.active_job(project.slug, questions=False) is not None
            jobs, said = self.history(project, job)
            prompt, resume = self.prompts.question(project, job, intro, instructions, step, branch, busy, jobs, said, feedback), None
        elif job.start == TRIAGE:
            prompt, resume = self.triage_prompt(job, project), None
        elif job.start == REPORT:
            prompt, resume = self.report_prompt(job, project), None
        elif job.start == DIGEST:
            prompt, resume = self.digest_prompt(job, project), None
        elif job.start == UPKEEP:
            prompt, resume = self.upkeep_prompt(job, project), None
        else:
            steps = plan.shown(self.store.steps(job.id))
            prompt, resume = self.prompts.step(project, job, intro, instructions, step, steps, branch, feedback,
                                               self.memory_index(project, job, step), outputs, self.after(job, step, outputs)), None  # fmt: skip

        contract = block.get("contract") or ""
        schema = {"options": options.SCHEMA, "design": options.DESIGN_SCHEMA, "propose": proposals.SCHEMA}.get(contract)
        if job.start == TRIAGE:
            schema = triage.SCHEMA
        elif job.start == REPORT:
            schema = stepreport.SCHEMA
        elif job.start == DIGEST:
            schema = digest.SCHEMA
        elif job.start == UPKEEP:
            schema = upkeep.SCHEMA
        if outputs:  # its verdict is the output it takes, or blocked
            schema = {**VERDICT_SCHEMA, "properties": {**VERDICT_SCHEMA["properties"], "verdict": {"enum": [*(o["name"] for o in outputs), "blocked"]}}}
        turns = step.max_turns or FIX_TURNS
        result = await self.execute(job, project, step, step.name, turns, prompt, resume, schema, block=block)
        heard = result.heard  # notes it heard as it ran: given to this step, like those in its prompt
        if result.outcome == "max_turns" and result.session_id:
            wrapped = wrapup_schema(schema)
            wrapup = await self.execute(
                job, project, step, f"{step.name}-wrapup", WRAPUP_TURNS, self.prompts.wrapup(bool(schema)), result.session_id, wrapped
            )
            heard = heard + wrapup.heard
            said = str((wrapup.verdict or {}).get("message", "")).strip()
            self.incident(
                job, step, ("max_turns", job.workflow, step.name), "friction", "costly",
                f"{plan.label(step)} ran out of its {turns} turns", f"What it said it had left: {said or '(nothing)'}",
            )  # fmt: skip
            if wrapup.outcome != "verdict":
                result = wrapup
            elif wrapup.verdict.get("finished") is True:  # with what the step made, if it says
                made = {k: v for k, v in wrapup.verdict.items() if k not in WRAPUP_SCHEMA["properties"]}
                result = RunResult("verdict", {**made, "verdict": "done", "message": said}, session_id=wrapup.session_id)
            else:
                result = RunResult("error", error=f"ran out of turns: {said}")
        if looking and was_clean:
            await self.workspace.discard(project.slug, job=tree)
        if result.outcome == "limit":
            return Outcome("limit")
        if result.outcome != "verdict":
            return Outcome("error", problem=result.error or result.outcome, detail=result.detail)

        v = result.verdict
        allowed = [*(o["name"] for o in outputs), "blocked"] if outputs else VERDICTS
        if v.get("verdict") not in allowed:
            return Outcome("error", problem=f"unknown verdict {v.get('verdict')!r}")
        port = v["verdict"] if outputs and v["verdict"] != "blocked" else ""
        if contract in ("options", "design") and v["verdict"] == "done":
            problem = self.keep_options(job, project, step, v, contract)
            if problem:
                return Outcome("error", problem=problem)
            if contract == "design":
                port = "nothing" if options.design_of(self.store.step(step.id)).skip else "directions"
        self.store.consume_notes([i for i, _ in notes] + heard)
        message, link = str(v.get("message", "")).strip(), str(v.get("link") or "").strip()
        links = {"link": link} if link.startswith(("https://", "http://")) else {}
        if job.start == "propose":  # nobody is waiting to answer: a question back is nothing to propose
            made = self.store.add_proposals(project.slug, job.id, proposals.lens(self.store, job).name, proposals.collect(v.get("proposals")))
            return Outcome("done", message or f"Proposed {len(made)}.", links)
        if job.start == TRIAGE:  # nor here
            read = triage.shown(self.store, job)
            found, said = triage.collect(v.get("proposals"), v.get("notes"), read, {p.id for p in self.store.fixed_lately()})
            changed = triage.updates(v.get("updates"), read, {p.id for p in self.store.proposals(INTERNAL, ("open",))})
            made = self.store.add_triaged(job.id, triage.upto(job), found, said, changed)
            triage.trim(self.store)
            await self.say(project, triage.announcement(len(read), made, f"{self.settings.url('golem')}/reports", len(changed)), notice=True)
            return Outcome("done", message or f"Proposed {len(made)} fix(es) to golem.", links)
        if job.start == REPORT:  # nor here: its verdict is the report, or it tries again
            return await self.file_asked_report(job, v, message)
        if job.start == DIGEST:  # nor here: its verdict is the brief, or it tries again
            if not digest.keep(self.store, job, v.get("brief")):
                return Outcome("error", problem="no brief: it needs the new brief")
            return Outcome("done", message or "Condensed the Architect's decisions.")
        if job.start == UPKEEP:  # nor here: what it did is landed by golem's next block (do_upkeep_apply)
            done = upkeep.actions(v.get("actions"))
            if run := self.store.upkeep_of(job.id):
                self.store.update_upkeep(run["id"], actions=run["actions"] + done)
            return Outcome("done", message or upkeep.report(done))
        if v["verdict"] == "blocked":
            return Outcome("blocked", message, links, session_id=result.session_id)
        if not looking:
            await self.workspace.commit_all(project.slug, f"{step.name}: work left uncommitted", job=tree)
        passed_on = message if block.get("stage") and port == "fail" else None  # a Review that reports: what to fix, for the next block
        return Outcome("done", message, links, port=port, context=passed_on)

    def triage_prompt(self, job: Job, project: Project) -> str:
        """A triage step's prompt (triage.py), the reports it reads written out in full where it works,
        those the Architect asked for listed first."""
        read = triage.shown(self.store, job)
        path = self.checkout(project, job) / "reports.json"
        triage.write_reports(path, read)
        brief = self.store.digest(INTERNAL)  # decisions up to its `upto` are condensed in it (digest.py)
        earlier = [p for p in self.store.proposals(INTERNAL, ("accepted", "rejected"), limit=proposals.PAST_SHOWN)
                   if not brief or (p.decided_at or "") > brief[1]]  # fmt: skip
        backlog = [triage.backlog_line(p, self.store.proposal_reports(p.id)) for p in triage.ranked(self.store) if p.job_id != job.id]
        lines = [triage.line(r) for r in triage.asked_first(read)]
        fixed = [triage.fixed_line(p, datetime.now(UTC)) for p in self.store.fixed_lately()]
        return self.prompts.triage(lines, path, path.parent, triage.SOURCE, self.version(), earlier, triage.MAX_PER_RUN, backlog, fixed,
                                   brief[0] if brief else "")  # fmt: skip

    def digest_prompt(self, job: Job, project: Project) -> str:
        """A digest job's prompt (digest.py): the brief so far for its project (or golem's fixes) and the decisions since."""
        slug, _ = digest.of(job)
        brief = self.store.digest(slug)
        if slug == INTERNAL:
            what = "fixes to golem itself, from its triage of the reports its workers file about it"
        else:
            named = self.store.project(slug)
            what = f"improvements to {named.name if named else slug}, one of the Architect's projects"
        lines = [digest.line(p) for p in digest.folded(self.store, job)]
        return self.prompts.digest(what, brief[0] if brief else "", lines, digest.WORDS, self.checkout(project, job))

    def upkeep_prompt(self, job: Job, project: Project) -> str:
        """An upkeep job's prompt (upkeep.py): what golem's code found to weigh, written out by its check."""
        target = self.store.project(upkeep.of(job))
        found = self.settings.job_logs(job.id) / "upkeep.md"
        return self.prompts.upkeep(target.name if target else upkeep.of(job), found.read_text() if found.is_file() else "(nothing)", self.checkout(project, job))

    async def do_upkeep_check(self, job: Job, project: Project, step: Step) -> Outcome:
        """golem's code checks a project's memories on a tree of its main (upkeep.checkup), and puts
        back any the Architect asked back: with something to judge, on to the agent; with only
        memories put back, straight to landing them; else a quiet night, at no cost."""
        slug = upkeep.of(job)
        target, run = self.store.project(slug), self.store.upkeep_of(job.id)
        if target is None or run is None:
            return Outcome("done", "Nothing to keep: the project is gone.", port="quiet")
        if not upkeep.idle(self.store, slug):
            self.store.update_upkeep(run["id"], state="asked", job_id=None)  # again once it's idle
            return Outcome("done", f"Waited: work started on {target.name} meanwhile.", port="quiet")
        tree = await self.workspace.ensure_tree(slug, job.id, at="origin/main")
        entries = memory.load(tree / memory.FOLDER, "project")
        running = self.version()
        last = next((r for r in self.store.upkeeps(slug, limit=10) if r["id"] != run["id"] and r["golem"]), None)
        theirs = frozenset(e.name for e in memory.load(self.settings.memory(slug if target.vacuum else ""), "golem"))
        checkout = await asyncio.to_thread(lambda: lint.Checkout(tree, lint.files(tree), self.settings.url("golem"), theirs))
        signals, tombstones = self.store.memory_signals(slug, "project"), self.store.memory_tombstones(slug, "project")
        found = await asyncio.to_thread(upkeep.checkup, entries, checkout, signals, self.store.memory_flags(slug, "project"), tombstones,
                                        datetime.now(UTC), bool(running and last and last["golem"] != running))  # fmt: skip
        back, notes = [], list(found.notes)
        for name in found.restores:
            text = await self.workspace.deleted_memory(slug, name)
            if text is None:
                notes.append(f"{name} couldn't be put back: git has no file of it")
                continue
            (tree / memory.FOLDER).mkdir(parents=True, exist_ok=True)
            (tree / memory.FOLDER / f"{name}.md").write_text(text)
            back.append({"name": name, "action": "put back", "why": "You asked for it back.", "into": "", "test": ""})
        logs = self.settings.job_logs(job.id)
        logs.mkdir(parents=True, exist_ok=True)
        (logs / "upkeep-before.json").write_text(json.dumps({e.name: e.summary for e in entries}))  # what a retired one said
        self.store.update_upkeep(run["id"], findings=[asdict(f) for f in found.findings], actions=back, notes="\n".join(notes), golem=running)
        if found.findings:
            (logs / "upkeep.md").write_text(upkeep.dossier(found, entries, signals, tombstones))
            names = list(dict.fromkeys(f.name for f in found.findings))
            return Outcome("done", f"{len(names)} memor{'y' if len(names) == 1 else 'ies'} to weigh: {', '.join(names[:6])}"
                                   + ("…" if len(names) > 6 else "") + ".", port="judge")  # fmt: skip
        if back:
            return Outcome("done", f"Putting back {', '.join(a['name'] for a in back)}.", port="apply")
        self.store.update_upkeep(run["id"], state="quiet")
        return Outcome("done", f"Nothing to weigh: all {len(entries)} memories check out.", port="quiet")

    async def do_upkeep_apply(self, job: Job, project: Project, step: Step) -> Outcome:
        """Land what upkeep did: memories alone, checked by golem's lint, each retired one leaving a
        tombstone with why, pushed straight to main and never forced (workspace.push_memory)."""
        slug = upkeep.of(job)
        target, run = self.store.project(slug), self.store.upkeep_of(job.id)
        if target is None or run is None:
            return Outcome("done", "Nothing to land: the project is gone.")
        tree, acts = self.workspace.tree_path(job.id), run["actions"]
        before = json.loads(p.read_text()) if (p := self.settings.job_logs(job.id) / "upkeep-before.json").is_file() else {}
        now_ = {e.name for e in memory.load(tree / memory.FOLDER, "project")}
        notes = [run["notes"]] if run["notes"] else []
        if strays := await self.workspace.strays(slug, job=job.id):  # put back: what's checked is what's pushed
            notes.append(f"Left out, as not memories: {', '.join(strays[:10])}")
            await self.workspace.drop_strays(slug, job=job.id)
        theirs = frozenset(e.name for e in memory.load(self.settings.memory(slug if target.vacuum else ""), "golem"))
        theirs |= set(self.store.memory_tombstones(slug, "project")) | {n for n in before if n not in now_}  # retired, and retiring now
        checked = lint.check_memory(await asyncio.to_thread(lambda: lint.Checkout(tree, lint.files(tree), self.settings.url("golem"), theirs)))

        def failed(why: str) -> Outcome:
            self.store.update_upkeep(run["id"], state="failed", notes="\n".join([*notes, why]))
            return Outcome("done", f"Nothing pushed: {why}")

        if checked.problems:
            return failed(f"golem's lint found {len(checked.problems)} problem(s) with the memories: " + "; ".join(checked.problems[:5]))
        if not upkeep.idle(self.store, slug):
            return failed(f"work started on {target.name} meanwhile; the next run will look again")
        message = f"Memory upkeep: {upkeep.report(acts)}\n\n" + "\n".join(f"- {a['name']}: {upkeep.ACTIONS[a['action']]}. {a['why']}" for a in acts)
        try:
            sha = await self.workspace.push_memory(slug, message, job=job.id)
        except WorkspaceError as e:
            return failed(f"main moved before it could push ({str(e)[:200]}); the next run will look again")
        why = {a["name"]: a for a in acts}
        for name in [n for n in before if n not in now_]:
            said = why.get(name) or next((a for a in acts if a["action"] == "merge" and a["name"] == name), {})
            self.store.retire_memory(slug, "project", name, before[name], said.get("why") or "Retired by golem's upkeep.", job.id)
        for a in acts:
            if a["action"] == "put back" and a["name"] in now_:
                self.store.unretire(slug, "project", a["name"])
        self.store.flags_weighed([i for f in run["findings"] for i in f.get("flags") or []])
        if tests := [a for a in acts if a["action"] == "test"]:
            self.store.add_proposals(slug, job.id, "tests", proposals.collect([upkeep.test_proposal(a) for a in tests]))
        self.store.update_upkeep(run["id"], state="done", sha=sha or "", notes="\n".join(notes))
        if sha:
            await self.say(project, f"Kept the memories of {target.name} true: {upkeep.report(acts)} ({self.settings.url('golem')}/p/{slug}/memory).")
        links = {"commit": self.commit_url(target, sha)} if sha else {}
        return Outcome("done", f"Pushed {sha[:7]} to main: {upkeep.report(acts)}." if sha else "Nothing in the memories changed.", links)

    def report_prompt(self, job: Job, project: Project) -> str:
        """A report job's prompt (stepreport.py): what golem knows of the step, written out in full
        where it works, and where the step's logs are."""
        about = self.store.step(stepreport.step_of(job))
        of = self.store.job(about.job_id) if about else None
        if about is None or of is None:
            raise WorkspaceError(f"the step to report on (#{stepreport.step_of(job)}) is gone")
        said = stepreport.said_of(job)
        path = self.checkout(project, job) / "step.json"
        stepreport.write_facts(path, stepreport.facts(self.store, of, about, said))
        where = self.store.project(of.slug)
        return self.prompts.report_step(where.name if where else of.slug, of, about, said, path, path.parent, stepreport.SOURCE,
                                        self.version(), self.settings.job_logs(of.id))  # fmt: skip

    async def file_asked_report(self, job: Job, v: dict, message: str) -> Outcome:
        """The report a report job wrote (stepreport.py), filed where its step was, with what the
        Architect said, and said in that job's activity. No report golem can take: an error, so
        it tries again."""
        about = self.store.step(stepreport.step_of(job))
        of = self.store.job(about.job_id) if about else None
        made = stepreport.collect(v.get("report"), stepreport.said_of(job))
        if made is None or about is None or of is None:
            return Outcome("error", problem="no report golem could take: it needs a kind, an impact and a summary")
        runs = [r for r in self.store.runs(of.id) if r["step_id"] == about.id]
        filed = self.store.add_report(
            made["kind"], made["impact"], reports.redact(made["summary"], os.environ), reports.redact(made["detail"], os.environ),
            source="architect", job_id=of.id, step_id=about.id, run_id=runs[-1]["id"] if runs else None, slug=of.slug,
            label=plan.label(about), model=runs[-1]["model"] if runs else "", version=self.version(),
        )  # fmt: skip
        where = self.store.project(of.slug)
        if where is not None:
            on = self.store.get("triage") == triage.ON
            said = stepreport.announcement(filed, plan.label(about), on, self.settings.dev)
            await self.say(where, said, notice=True, job=of.id, step=about.id)
        return Outcome("done", message or f"Filed report #{filed.id}.")

    def after(self, job: Job, step: Step, outputs: list[dict]) -> str:
        """For the worker: what comes after its step, as the job's workflow has it, so its
        instructions' words about the next steps can be checked against what's really next."""
        if outputs:
            return "What comes next depends on the verdict you choose (below)."
        ahead = plan.upcoming(plan.planned(self.settings, self.store, job), step)
        if ahead == "nothing":
            return "Yours is the job's last step."
        return f"After your step: {ahead}."

    def instructions(self, job: Job, step: Step, block: dict) -> tuple[str, str]:
        """The text every agent block of the job's workflow gets, and this step's own: its block's
        instructions, with what the blocks before it found (a failure to fix, an adoption's gaps)
        put in at $problem or added after. Steps golem puts in itself (merging main in, a fix
        from before workflows) have theirs in prompts/."""
        snap = plan.snapshot(job) or {}
        intros = snap.get("intros") or {}
        intro = intros.get("", "")
        if block.get("path") and intros.get(block["path"]):  # a sub-workflow's own text, after the job's
            intro = f"{intro}\n\n{intros[block['path']]}".strip()
        kit, said = self.kit_intro(job)
        intro = f"{intro}\n\n{said}".strip() if said else intro
        if not block:
            if step.name == "resolve":  # merging main in, put in where a catch-up conflicted
                return intro, self.prompts.render(step.name, problem=step.problem or "")
            return intro, ""
        text = block.get("instructions") or ""
        if block.get("stage"):  # golem's text for its settings, taken when the job started, and what it's about now
            found = about.about(snap.get("nodes") or {}, self.store.steps(job.id), step, job.request)
            parts = block.get("parts") or parts_for(block, modes.load()[modes.DEFAULT].prompts)
            if kit is not None:  # the project's kit's codebase parts, now: on Auto it was only chosen during this job
                parts = kit.stage_parts(block["stage"], parts)
            checklist = kit.review if kit is not None and block["stage"] == "review" else ""
            text = stages.compose(block, parts, found.text, found.variant, checklist)
        if "$problem" in text:
            return intro, Template(text).safe_substitute(problem=step.problem or "(nothing reported)")
        if step.problem:
            text += f"\n\n## What golem's checks found\n\n{step.problem}"
        return intro, text

    def kit_intro(self, job: Job) -> tuple[kits.Kit | None, str]:
        """The project's kit, as it is when a step runs (kits.py), and what every step is told of it:
        its instructions; or, on Auto before one's chosen, the kits to choose from."""
        project = self.store.project(job.slug)
        if project is None or project.slug == INTERNAL:
            return None, ""
        project = self.on_kit(job, project)
        if not project.kit:
            return None, (
                "# Choosing the kit\n\nThis new project has no kit yet: its plan step chooses one with "
                "`golem kit choose <key> --why \"<one line>\"` (`golem kit list` says more). golem's kits:\n\n"
                f"{kits.choosing(kits.load())}"
            )
        kit = kits.get(project.kit)
        return kit, kits.intro(kit)

    def history(self, project: Project, job: Job) -> tuple[list[str], list[str]]:
        """For a job that only looks: the project's latest jobs, and its conversation lately."""
        jobs = []
        for j in [j for j in self.store.jobs(limit=300) if j.slug == project.slug and j.id != job.id][:5]:
            said = plan.last_said(self.store.steps(j.id))
            when = (j.updated_at or j.created_at)[:10]
            jobs.append(f"- #{j.id}, {j.playbook}, {j.state} {when}: “{_first_line(j.request, 200)}”" + (f" → {said}" if said else ""))
        said = [f"- {m.who}: {_first_line(m.text, 300)}" for m in self.store.messages(project.slug, limit=20) if m.text]
        return jobs, said

    def keep_options(self, job: Job, project: Project, step: Step, v: dict, contract: str) -> str:
        """Keep what a step that makes options returned with them (options.collect; a design
        round's doc and pages too, collect_design), or say what's wrong with it."""
        checkout, folder = self.checkout(project, job), options.folder(self.settings, job.id)
        design, problem = options.collect_design(v, checkout, folder, str(step.id)) if contract == "design" else (None, "")
        if problem:
            return problem
        made = [] if design and design.skip else options.collect(v.get("options"), checkout, folder, str(step.id))
        if len(made) < 2 and not (design and design.skip):
            return f"The {step.name} step returned fewer than two options with their files."
        self.store.update_step(step.id, options=[asdict(o) for o in made], **({"design": asdict(design)} if design else {}))
        return ""

    async def execute(
        self,
        job: Job,
        project: Project,
        step: Step,
        label: str,
        max_turns: int,
        prompt: str,
        resume: str | None,
        schema: dict | None = None,
        kind: str | None = None,
        block: dict | None = None,
    ) -> RunResult:
        """One run of the step, with the model and effort chosen for it as it starts (plan.engine):
        as a step of its own name, or of `kind` (a vet step's survey)."""
        project = self.store.project(project.slug)
        current = self.store.step(step.id) or step
        job = self.store.job(job.id) or job  # with its copy of its workflow, and its mode in it
        mode = plan.mode_of(self.store, job, project)
        chosen = plan.engine(self.settings, self.store, project, replace(current, name=kind) if kind else current, block, job)
        harness = self.harness if mode.harness == "claude" else self.agents.get(mode.harness)
        if harness is None:
            return RunResult("error", error=f"golem has no {mode.harness} worker")
        if mode.harness == "opencode":
            if chosen.model == modes.FREE:
                chosen = replace(chosen, model=await self.free_model(job, harness))
            if "/" not in chosen.model:  # Claude Code's names mean nothing to it
                return RunResult("error", error=f"OpenCode runs a provider/model, not {chosen.model or 'nothing'}")
        log_path = self.settings.job_logs(job.id) / f"{len(self.store.runs(job.id)) + 1:03d}-{label}.jsonl.gz"
        self.settings.job_tmp(job.id).mkdir(parents=True, exist_ok=True)
        try:
            await self.give_github(project, job)
        except DeployerError as e:  # before the run is started: nothing of it to finish
            return RunResult("error", error=f"no GitHub token for the run: {e}")
        if mode.harness == "claude" and not project.vacuum:  # a vacuum's job has a Claude Code of its own (worker_env)
            self.clear_claude_config(job, current)
        run_id = self.store.start_run(job.id, label, str(chosen), str(log_path), step.id)
        env = {**self.worker_env(project, job), "GOLEM_RUN": str(run_id)}
        mailbox = self.inbox_path(job)
        if mode.harness == "claude":  # Claude Code hears notes sent while it runs (harness.HOOKS); OpenCode's wait for the next step
            inbox.open_(mailbox)
            env["GOLEM_INBOX"] = str(mailbox)
        notes = self.progress_path(job)
        seen = notes.stat().st_size if notes.exists() else 0  # notes from earlier steps were passed on then
        filed = self.reports_path(job)
        filed_before = filed.stat().st_size if filed.exists() else 0  # earlier runs' reports were read then
        asked = self.memory_log(job)
        asked_before = asked.stat().st_size if asked.exists() else 0  # and what they asked of golem's memory
        self.write_retired(project, job)
        files = memory.snapshot(self.memory_folders(project, job))  # its memories' files, to see what the run writes
        run = asyncio.create_task(
            harness.run(
                cwd=self.checkout(project, job),
                prompt=prompt,
                model=chosen.model,
                effort=chosen.effort,
                max_turns=max_turns,
                log_path=log_path,
                env=env,
                resume=resume,
                schema=schema,
                label=label,
            )
        )
        monitor = asyncio.create_task(self.monitor(job, project, step, label, log_path, seen, run))
        github = asyncio.create_task(self.keep_github(project, job))
        try:
            await asyncio.wait({run})
        except asyncio.CancelledError:
            run.cancel()
            await asyncio.wait({run})
            self.store.finish_run(run_id, "killed", glance=_glance(log_path), **pricing.fill({}, log_path))
            self.take_reports(job, project, current, run_id, str(chosen), filed_before)
            self.take_memory(job, project, current, run_id, asked_before, log_path, files)
            raise
        finally:
            monitor.cancel()
            github.cancel()
            heard = inbox.close(mailbox)  # a note heard by a run stopped part way stays pending: the next one gets it again
        if run.cancelled():  # the monitor stopped it
            result = RunResult("error", error=f"no sign of life for {STUCK_SECONDS // 60} minutes")
        elif (e := run.exception()) is not None:  # golem broke reading the run: it ends like any failed run, not left open
            log.error("job %s run %s: golem error", job.id, run_id, exc_info=e)
            result = RunResult("error", error=f"golem error: {e!r}", detail="".join(traceback.format_exception(e)))
        else:
            result = run.result()
        self.store.finish_run(run_id, result.outcome, session_id=result.session_id, glance=_glance(log_path), error=result.error[:RUN_ERROR],
                              **pricing.fill(result.usage, log_path))  # fmt: skip
        self.take_reports(job, project, current, run_id, str(chosen), filed_before)
        self.take_memory(job, project, current, run_id, asked_before, log_path, files)
        return replace(result, heard=heard)

    def clear_claude_config(self, job: Job, step: Step) -> None:
        """What runs left in the Claude Code configuration every worker shares, that every run
        after them would load (memory.quarantine), moved aside before the next run, with a report
        about golem so the Architect learns a run did it."""
        if self.settings.claude_config is None:
            return
        into = self.settings.state_dir / "quarantine" / now().replace(":", "-")
        moved = memory.quarantine(self.settings.claude_config, into)
        if moved:
            self.incident(
                job, step, ("quarantine",), "environment", "costly",
                "A run left instructions in Claude Code's shared configuration, for every later run to follow",
                f"Moved {', '.join(moved)} from {self.settings.claude_config} to {into}. A worker's memory is its repo and golem's "
                "(memory.py); nothing a run writes outside them may reach the next. Look at what it wrote, and at the run before this one.",
            )  # fmt: skip

    async def free_model(self, job: Job, harness: Harness) -> str:
        """The free model an OpenCode job runs (modes.FREE): the first OpenCode Zen offers when its
        first step runs, kept for the rest of the job, so its runs are one model's. "" if none is."""
        found = plan.vars_of(job)
        if not found.get("free_model"):
            offered = await harness.free_models() if hasattr(harness, "free_models") else []
            if not offered:
                return ""
            found["free_model"] = offered[0]
            self.store.update_job(job.id, vars=found)
        return found["free_model"]

    def take_reports(self, job: Job, project: Project, step: Step, run_id: int, model: str, offset: int) -> None:
        """The reports about golem a run filed (`golem report`, past byte `offset` of the job's
        reports file), into the store with where they came from. At most reports.MAX_PER_RUN, and
        no secrets: they're shown on golem's pages and pasted into prompts."""
        lines, _ = _new_lines(self.reports_path(job), offset)
        made = [r for r in map(reports.parse, lines) if r]
        if len(made) < len(lines):
            log.warning("job %s run %s: %s line(s) in its reports file weren't reports", job.id, run_id, len(lines) - len(made))
        for r in made[: reports.MAX_PER_RUN]:
            self.store.add_report(
                r["kind"], r["impact"], reports.redact(r["summary"], os.environ), reports.redact(r["detail"], os.environ),
                job_id=job.id, step_id=step.id, run_id=run_id, slug=project.slug, label=plan.label(step), model=model,
                version=self.version(),
            )  # fmt: skip

    def incident(self, job: Job, step: Step, same: tuple[str, ...], kind: str, impact: str, summary: str, detail: str = "") -> None:
        """One of golem's own incidents, as a report about golem (reports.py): the same again (by
        `same`, what makes two of them one) counts up on its report. Costs no tokens. golem's own
        jobs (its triage) file none: they'd be reports about reading reports."""
        if job.slug == INTERNAL:
            return
        detail = reports.redact(detail, os.environ)[-reports.INCIDENT_CHARS :]
        self.store.file_incident(
            reports.fingerprint(*same), kind, impact, reports.redact(summary, os.environ)[: reports.SUMMARY_CHARS], detail,
            job_id=job.id, step_id=step.id or None, slug=job.slug, label=plan.label(step), version=self.version(),
        )  # fmt: skip

    def version(self) -> str:
        """The commit of golem that's running, as the deployer last said ("" if it can't say)."""
        return (self.upgrades.version() or {}).get("running", "")

    async def monitor(
        self, job: Job, project: Project, step: Step, label: str, log_path: Path, seen: int, run: asyncio.Task
    ) -> None:
        """While an agent step runs, keep the Architect posted: the worker's progress notes (past byte `seen`)
        as it writes them, what it's on when there's been no news for a while, and a restart if it stops."""
        notes = self.progress_path(job)
        tail, started = Tail(log_path), datetime.now(UTC)
        steps, news = Steps(started), started
        total = len(plan.planned(self.settings, self.store, job))
        while True:
            await asyncio.sleep(MONITOR_SECONDS)
            steps.lines(tail.events())
            now_ = datetime.now(UTC)
            new, seen = _new_lines(notes, seen)
            for note in new[-3:]:
                await self.say(project, f"▸ {_first_line(note, 300)}", notice=True)
                news = now_
            quiet = now_ - (tail.modified() or started)
            if quiet.total_seconds() >= STUCK_SECONDS:
                await self.say(project, f"No sign of life in {label} for {span(quiet)}, so I'm restarting it.", notice=True)
                run.cancel()
                return
            if (now_ - news).total_seconds() >= HEARTBEAT_SECONDS:
                said = f' Last said: "{steps.said}"' if steps.said else ""
                where = f"{label} (step {step.position}/{total})"
                await self.say(project, f"Still on {where}, {span(now_ - started)} in.{said} Now {steps.doing(now_)}.", notice=True)
                news = now_

    # --- golem's own steps ---------------------------------------------------

    async def do_vet(self, job: Job, project: Project, step: Step) -> Outcome:
        """An adoption's first step: golem's checklist (adopt.py), before anything is written to
        the repo. Waits while CI on main is running; the survey runs once golem's own checks have."""
        slug, s = project.slug, self.settings
        await self.workspace.ensure_repo(slug, project.summary)  # a clone: preflight saw the repo
        await self.workspace.sync_main(slug)
        if job.worktree:
            await self.workspace.ensure_tree(slug, job.id)
        sha = await self.workspace.main_sha(slug)
        result = await self.workspace.ci(slug, sha)
        links = {"repo": s.repo_url(slug), **({"ci": result.url} if result.url else {})}
        if result.state == "pending":
            waited = datetime.now(UTC) - datetime.fromisoformat(step.started_at)
            if waited >= CI_TIMEOUT:
                return Outcome("error", problem=f"CI on main still hasn't finished after {span(waited)}: {result.detail}")
            return Outcome("wait", f"Waiting for CI on main to finish before checking it over: {result.detail}", links)
        path = self.checkout(project, job)
        checks = [adopt.ci(result), *adopt.files(path, s.org, slug, s.platform, s.project_url(slug))]
        present = (path / "deploy" / "compose.yml").is_file()
        checks.append(adopt.compose(present, await self.deployer.validate(slug, sha) if present else None))
        found = await self.survey(job, project, step)
        if isinstance(found, Outcome):  # out of usage, or the run failed: the step goes again
            return found
        checks += adopt.survey(found)

        if adopt.decide(checks) == "refuse":
            return Outcome("refused", "Something's in the way: not adopted.", problem=adopt.refusal(slug, checks))
        # What the workflow's next blocks go by: how many gaps a worker has to fix (a condition
        # counts them), and what they are, for the agent block that fixes them.
        gaps, context = 0, ""
        if adopt.needs_worker(checks):
            gaps, context = sum(c.state == adopt.FIXABLE for c in checks), adopt.task(checks)
            fixing, nxt = gaps, "I'll fix what's marked →, then PR, CI, merge and deploy it."
        else:
            fixing = 0
            nxt = "I'll write its brief, then deploy it." if any(c.state == adopt.FIXABLE for c in checks) else "Next I deploy main as it is."
        await self.say(
            project,
            f"I checked it over, and I'm adopting it.\n\n{adopt.report(checks)}\n\n{nxt}\n\n"
            f"Its requests run in {plan.settings_line(self.store.project(slug))} unless they ask for another (its settings change that).",
        )
        summary = f"Adopting it: {fixing} thing(s) to fix." if fixing else "Adopting it as it is."
        return Outcome("done", summary, links, counters={"gaps": max(gaps, 1) if context else 0}, context=context)

    async def survey(self, job: Job, project: Project, step: Step) -> dict | Outcome:
        """The survey: a worker run that builds and tests the repo here and reads it for what it needs
        (prompts/survey.md), and changes nothing. Its report, or how the run went wrong."""
        if self.settings.harness == "fake":
            return FAKE_SURVEY
        tree = self.tree(job)
        branch = await self.workspace.current_branch(project.slug, job=tree)
        was_clean = await self.workspace.clean(project.slug, job=tree)
        prompt = self.prompts.survey(project, branch, plan.adopt_words(job))
        result = await self.execute(job, project, step, "survey", SURVEY_TURNS, prompt, None, adopt.SURVEY_SCHEMA, kind="survey")
        if was_clean:
            await self.workspace.discard(project.slug, job=tree)
        if result.outcome == "limit":
            return Outcome("limit")
        if result.outcome == "max_turns":
            return Outcome("error", problem=f"the survey ran out of turns ({SURVEY_TURNS})")
        if result.outcome != "verdict" or not isinstance(result.verdict, dict):
            return Outcome("error", problem=f"the survey failed: {result.error or result.outcome}", detail=result.detail)
        return result.verdict

    async def do_setup(self, job: Job, project: Project, step: Step) -> Outcome:
        """The repo, with a first commit on main if it's new, the checkout up to date, and an issue.
        An adopted repo gets its past golem jobs back, and docs/brief.md from golem if it has none."""
        slug, url = project.slug, self.settings.project_url(project.slug)
        await self.workspace.ensure_repo(slug, project.summary)
        await self.workspace.ensure_main(slug, f"# {project.name}\n\nLive at {url}\n\n{project.summary}\n")
        await self.workspace.sync_main(slug)
        if job.trial:  # an arm: from the commit of main its trial started from, on the trial's issue
            job = await self.arm_setup(job, project)
        elif job.worktree:  # the job's own, from the latest main
            await self.workspace.ensure_tree(slug, job.id)
        if job.kind == "adopt" and job.issue is None:  # before its own issue, which would look like one of them
            await self.bring_back_history(job, project)
            if closed := await self.workspace.close_leftover_prs(slug):  # or a new job could take one for its own
                await self.say(
                    project,
                    f"Closed {len(closed)} PR(s) an earlier golem left open on it ({', '.join(f'#{n}' for n in closed)}): "
                    "new jobs reuse its branch names. Their work stays on GitHub.",
                    notice=True,
                )
        if job.issue is None:
            title = project.name if job.kind in ("new", "adopt") else plan.title(job)
            head = "Adopted" if job.kind == "adopt" else "Requested"  # so a later golem can tell (history.py)
            body = f"{head}:\n\n> {job.request}\n\nWorked on by golem (job {job.id})."
            issue = await self.workspace.open_issue(slug, title, body)
            job = self.store.update_job(job.id, issue=issue)
        if job.kind == "adopt":
            await self.write_brief(job, project)
        job = await self.kit_patch(job, project)
        try:
            job, ships = self.stage(job, project)
        except Unstageable as e:
            return Outcome("error", problem=f"Moving a project's kit is only ever staged, for you to try on a preview first, and this one can't be: {e}.")
        if job.workflow == "options":
            await self.say(project, _also(f"Making options: {plan.title(job)}", ships), notice=True)
        elif job.workflow == "design":
            await self.say(project, _also(f"Making design directions: {plan.title(job)}", ships), notice=True)
        elif job.trial:
            await self.say(project, f"Working on it, as {trials.label(job)} ({trials.mode_name(job)}): {plan.title(job)}", notice=True)
        elif job.kind == "change":
            await self.say(project, _also(f"Working on it: {plan.title(job)}", ships), notice=True)
        links = {"repo": self.settings.repo_url(slug)}
        if job.issue:
            links["issue"] = f"{self.settings.repo_url(slug)}/issues/{job.issue}"
        return Outcome("done", _also("Repo, checkout and issue ready.", ships), links)

    async def do_starter(self, job: Job, project: Project, step: Step) -> Outcome:
        """A new project's kit (kits.py), laid down as the first commit on the job's branch, and the
        project pinned to it: the kit the Architect picked, else the one the plan step chose (`golem
        kit choose`), else none, said so and reported (a plan step that didn't choose is golem's to
        fix). On the branch, not main, so the starter's own migrations are the branch's until it
        ships, and the skeleton step can make them the project's. Once a project has its kit, this
        step does nothing: kits change only by a switch-kits job."""
        project = self.store.project(project.slug) or project
        if project.kit_version:
            return Outcome("skipped", f"Already on its kit: {project.kit} {project.kit_version}".strip() + ".")
        found, key, why = kits.load(), project.kit, ""
        if not key:
            chosen = kits.read_choice(self.kit_choice(job))
            key, why = chosen if chosen else ("", "")
            if key not in found:
                said = f"chose {key}, which golem doesn't have" if key else "didn't choose one"
                self.incident(job, step, ("starter", "no-choice"), "bug", "minor", f"A new project's plan step {said} (golem kit choose): built kit-less",
                              f"{project.name}: the plan step {said}, so the starter block fell back to the kit-less way.")  # fmt: skip
                await self.say(project, "No kit was chosen for it, so it's built kit-less: the way golem picked per project before kits.", notice=True)
                key, why = kits.NONE, ""
        kit = found.get(key)
        if kit is None:
            return Outcome("error", problem=f"golem has no kit called {key} (kits/): it may have gone in an upgrade.")
        written: list[str] = []
        if kit.starter is not None:
            tree = self.tree(job)
            await self.workspace.start_branch(project.slug, self.branch(job), job=tree)
            try:
                written = await asyncio.to_thread(kits.lay, kit, self.checkout(project, job), self.kit_values(project, kit))
            except kits.KitError as e:
                return Outcome("error", problem=f"The {kit.key} starter couldn't be laid down: {e}")
            await self.workspace.commit_all(project.slug, kits.STARTER_COMMIT.format(name=kit.name, key=kit.key, version=kit.version), job=tree)
        self.store.update_project(project.slug, kit=kit.key, kit_version=kit.version)
        self.store.update_job(job.id, kit=kit.key, kit_version=kit.version)
        if kit.key == kits.NONE:
            return Outcome("done", "Kit-less: its stack is picked for it, as golem did before kits.")
        await self.say(project, f"It's built on the {kit.name} kit ({kit.label}): {kit.about}" + (f" Why: {why}" if why else ""))
        return Outcome("done", f"Laid down the {kit.name} kit ({kit.label}): {len(written)} files.")

    async def do_kit_upgrade(self, job: Job, project: Project, step: Step) -> Outcome:
        """golem's half of moving a project to its kit's newer version: the kit's own files rewritten
        to it, in code, on the job's branch, and the kit's changelog from the project's version to
        golem's passed on to the next step, which moves the project's code across. A project
        already on golem's version leaves by `current`."""
        project = self.store.project(project.slug) or project
        kit = kits.get(project.kit) if project.kit else None
        if kit is None or kit.starter is None:
            return Outcome("skipped", f"Nothing to upgrade: it isn't on a kit with files of its own ({project.kit or 'none chosen yet'}).", port="current")
        root = self.checkout(project, job)
        have = job.kit_version or kits.checkout_version(root) or project.kit_version  # main's, as setup read it: a retry starts from it too
        if not (kits.newer_minor(have, kit) or kits.newer_patch(have, kit)):
            return Outcome("skipped", f"Nothing to upgrade: it's on {kit.key} {have}, and golem has {kit.version}.", port="current")
        tree = self.tree(job)
        await self.workspace.start_branch(project.slug, self.branch(job), job=tree)
        written = await asyncio.to_thread(kits.patch, kit, root, self.kit_values(project, kit))
        await self.workspace.commit_all(project.slug, f"{kit.name} {have} → {kit.version}: the kit's own files", job=tree)  # any left by a try before
        # The project moves when this merges (do_merge): dropped, it stays where it was.
        notes = kits.changes_since(kit, have) or f"(The changelog says nothing between {have} and {kit.version}.)"
        context = f"From {kit.key} {have} to {kit.version}. golem has rewritten the kit's own files ({', '.join(written) or 'none changed'}).\n\n{notes}"
        return Outcome("done", f"Moved the kit's own files from {have} to {kit.version}: {len(written)} changed.", context=context)

    async def do_kit_switch(self, job: Job, project: Project, step: Step) -> Outcome:
        """golem's half of moving a project to another kit: the kit the record step chose (`golem kit
        choose`), its starter laid down on the job's branch in place of the old code (docs and the
        behaviour checks stay: kits.KEEP_ON_SWITCH), and the job on it, so every step after builds
        and is checked its way. The project moves when the change is merged (do_merge): until
        then, main and every other job stay on the old kit."""
        project = self.store.project(project.slug) or project
        chosen = kits.read_choice(self.kit_choice(job))
        kit = kits.get(chosen[0]) if chosen else None
        if kit is None or kit.starter is None:
            said = f"chose {chosen[0]}, which golem has no starter for" if chosen else "didn't choose a kit"
            self.incident(job, step, ("kit-switch", "no-choice"), "bug", "minor", f"A switch of kits' record step {said} (golem kit choose)",
                          f"{project.name}: the record step {said}, so there's nothing to switch to.")  # fmt: skip
            return Outcome("error", problem=f"The record step {said}: `golem kit choose <key>` names the kit to move to.")
        if kit.key == job.kit and kits.checkout_kit(self.checkout(project, job))[0] == kit.key:
            return Outcome("skipped", f"Already on {kit.label}: laid down by an earlier try at this step.")
        if kit.key == project.kit:
            return Outcome("error", problem=f"It's on {kit.key} already: a switch moves it to another kit.")
        tree, root = self.tree(job), self.checkout(project, job)
        await self.workspace.start_branch(project.slug, self.branch(job), job=tree)
        gone = await asyncio.to_thread(kits.clear_for_switch, root, await asyncio.to_thread(lint.files, root))
        try:
            written = await asyncio.to_thread(kits.lay, kit, root, self.kit_values(project, kit))
        except kits.KitError as e:
            return Outcome("error", problem=f"The {kit.key} starter couldn't be laid down: {e}")
        await self.workspace.commit_all(project.slug, f"Switching kits: the {kit.name} starter ({kit.label}) in place of the old code", job=tree)
        self.store.update_job(job.id, kit=kit.key, kit_version=kit.version)
        context = (f"golem took out the old code ({len(gone)} files; `docs/` and `tests/behavior/` stay) and laid down the {kit.name} "
                   f"starter ({len(written)} files). The old app is on main: `git ls-tree -r --name-only origin/main`, "
                   "`git show origin/main:<path>`.")  # fmt: skip
        return Outcome("done", f"Laid down {kit.label} in place of the old code: {len(gone)} files out, {len(written)} in.", context=context)

    def on_kit(self, job: Job, project: Project) -> Project:
        """The project as the job's code sees it: a switch of kits, once its starter's laid down, on
        its new kit; every other job on the project's, which a merged switch changes under it."""
        if job.workflow == SWITCH and job.kit and job.kit != project.kit:  # only a switch is ever on another kit than main's
            return replace(project, kit=job.kit, kit_version=job.kit_version)
        return project

    async def kit_patch(self, job: Job, project: Project) -> Job:
        """The job, with the kit its project's code is on recorded (for Insights). If golem has a
        later patch of that kit, its own files are brought up to it first, on the job's branch, so
        the patch ships with the job's work: a patch changes nothing the project owns (kits.patch).
        The version is the checkout's (`.golem/kit.json`), so a patch whose job never shipped is
        applied again by the next."""
        project = self.store.project(project.slug) or project
        kit = kits.get(project.kit) if project.kit else None
        have = project.kit_version
        if kit is not None and kit.starter is not None and job.worktree and have:
            root = self.checkout(project, job)
            have = kits.checkout_version(root) or have
            if have != project.kit_version:  # main is the record: an upgrade that never shipped leaves it where it was
                self.store.update_project(project.slug, kit_version=have)
            if kits.newer_patch(have, kit):
                tree = self.tree(job)
                await self.workspace.start_branch(project.slug, self.branch(job), job=tree)
                written = await asyncio.to_thread(kits.patch, kit, root, self.kit_values(project, kit))
                await self.workspace.commit_all(project.slug, f"{kit.name} {have} → {kit.version}: the kit's own files", job=tree)
                await self.say(project, f"Brought its kit up to {kit.label} ({len(written)} of the kit's own files): it ships with this change.", notice=True)
                have = kit.version
        return self.store.update_job(job.id, kit=project.kit, kit_version=have)

    def kit_values(self, project: Project, kit: kits.Kit) -> dict[str, str]:
        """The vars a kit's files are filled in with, for a project (kits.values)."""
        return kits.values(kit, slug=project.slug, name=project.name, summary=project.summary, url=self.settings.project_url(project.slug),
                           widget=f"{self.settings.url('golem')}/widget.js", platform=self.settings.platform)  # fmt: skip

    def kit_choice(self, job: Job) -> Path:
        """Where a worker's `golem kit choose` leaves the kit it chose, for the starter block (cli.py)."""
        return self.settings.job_logs(job.id) / "kit-choice.json"

    async def arm_setup(self, job: Job, project: Project) -> Job:
        """A trial's arm's tree, at the commit of main its trial started from (the first arm to
        set up says which), and the trial's issue, opened by the first: both arms start alike."""
        async with self.trial_locks.setdefault(job.trial, asyncio.Lock()):
            trial = self.store.trial(job.trial)
            if not trial.base:
                trial = self.store.update_trial(trial.id, base=await self.workspace.main_sha(project.slug))
            if job.worktree:
                await self.workspace.ensure_tree(project.slug, job.id, at=trial.base)
            if job.issue is None:
                if trial.issue is None:
                    body = f"Requested:\n\n> {job.request}\n\nWorked on by golem two ways, as trial {trial.id} (jobs {', '.join(str(j.id) for j in self.store.arms(trial.id))})."
                    trial = self.store.update_trial(trial.id, issue=await self.workspace.open_issue(project.slug, plan.title(job), body))
                job = self.store.update_job(job.id, issue=trial.issue)
        return job

    async def bring_back_history(self, job: Job, project: Project) -> None:
        """An adopted repo's past golem jobs, from its issues and PRs (history.py), as finished jobs
        under new numbers, once per adoption. Only a record: if GitHub can't be read, adopting it
        goes on without."""
        key = f"history_{job.id}"
        if self.store.get(key):  # an earlier try at this step got this far
            return
        try:
            found = records(self.settings, project.slug, await self.workspace.issues_and_prs(project.slug))
        except WorkspaceError as e:
            log.warning("history of %s: %s", project.slug, e)
            found = []
            await self.say(project, f"I couldn't read its earlier jobs from GitHub ({e}), so its history here starts now.", notice=True)
        if found:
            self.store.import_jobs(found)
            await self.say(project, f"Brought back its history: {len(found)} earlier job(s), from golem's issues and PRs on it.", notice=True)
        self.store.put(key, "1")

    async def write_brief(self, job: Job, project: Project) -> None:
        """docs/brief.md for an adopted repo without one, committed on the job's branch so it ships
        with the rest: the brief, and what the Architect said the repo is."""
        await self.workspace.start_branch(project.slug, self.branch(job), job=self.tree(job))
        path = self.checkout(project, job) / adopt.BRIEF
        if path.exists():
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(adopt.brief(project.name, project.summary, plan.adopt_words(job), self.settings.repo_url(project.slug), now()[:10]))
        await self.workspace.commit_all(project.slug, "Brief: what golem was asked to adopt", job=self.tree(job))

    async def do_refresh(self, job: Job, project: Project, step: Step) -> Outcome:
        """The first step of a job that only looks: the checkout up to date with main, unless a
        job's work is under way (then that's what a question is about, most likely). In a tree of
        its own, that's main or the work so far: what it touches there touches nothing else."""
        await self.workspace.ensure_repo(project.slug, project.summary)
        busy = self.store.active_job(project.slug, questions=False)
        if busy is None:
            await self.workspace.sync_main(project.slug)
        if job.worktree:
            await self.workspace.ensure_tree(project.slug, job.id, at=self.branch(busy) if busy else None)
        if job.start == "propose":
            await self.say(project, f"Nothing else on, so I'm looking at its {proposals.lens(self.store, job).name} for things to propose.", notice=True)
        else:
            await self.say(project, f"Looking into it: {plan.title(job)}", notice=True)
        return Outcome("done", "Looking at what's live." if busy is None else f"Looking at job {busy.id}'s work so far.")

    async def do_answer(self, job: Job, project: Project, step: Step) -> Outcome:
        """A question's last step: the answer, as a message that notifies the Architect."""
        found = next((s for s in reversed(self.store.steps(job.id)) if s.kind == "agent" and s.state == "done"), None)
        answer = found.summary if found and found.summary else "I looked into it but came up without an answer. Try asking another way?"
        await self.say(project, _join(answer, found.links.get("link", "") if found else ""))
        return Outcome("done", "Answered you.")

    async def do_proposals(self, job: Job, project: Project, step: Step) -> Outcome:
        """A proposals job's last step: what it proposed, in the conversation to decide on on the
        project's page, and an issue for each on its repo as a record."""
        made, name = self.store.job_proposals(job.id), proposals.lens(self.store, job).name
        if not made:
            said = plan.last_said(self.store.steps(job.id))
            await self.say(project, f"I looked at its {name} and found nothing worth proposing." + (f" {said}" if said else ""), notice=True)
            return Outcome("done", "Nothing worth proposing.")
        page = f"{self.settings.url('golem')}/p/{project.slug}"
        for p in made:
            if p.issue is None:  # not opened by an earlier try at this step
                self.store.set_proposal_issue(p.id, await self.workspace.open_issue(project.slug, *proposals.issue(p, page)))
        await self.say(project, proposals.announcement(name, made, page))
        return Outcome("done", f"Proposed {len(made)} for you to decide on.")

    async def do_sync(self, job: Job, project: Project, step: Step) -> Outcome:
        """Catch the job's branch up with main where its turn at building or shipping begins
        (turns.py): another change may have shipped since it branched. Shipping others' changes
        with its own (shipments.py), it merges their branches in too; a conflict with any of
        them goes to one resolve step. A staged change the Architect promoted that finds main has moved
        since goes back to its preview: what would ship isn't what they saw (staged.py)."""
        branch, tree = self.branch(job), self.tree(job)
        await self.workspace.start_branch(project.slug, branch, job=tree)
        await self.workspace.commit_all(project.slug, "Work left uncommitted", job=tree)
        promoted = job.staged == staged.PROMOTE and await self.workspace.moved(project.slug, job=tree)  # not for upkeep's memory commits
        merged, conflicts = await self.workspace.sync_branch(project.slug, job=tree)
        if promoted and (merged or conflicts):
            self.store.update_job(job.id, staged=staged.STAGED)
            await self.say(project, f"Something went live after you promoted {plan.title(job)}, so it isn't what you looked at any more: "
                                    "building its preview again on top, for you to look at before it ships.", notice=True, job=job)  # fmt: skip
        problems = []
        if conflicts:
            shipped = [f"#{j.id} “{plan.title(j)}”" for j in self.store.jobs(("done",), limit=20) if j.slug == project.slug][:3]
            problems.append(
                f"Main has {merged} commit(s) this job's branch ({branch}) doesn't, from other work on this project "
                f"that shipped since it branched{(' (' + ', '.join(shipped) + ')') if shipped else ''}. Merging main "
                f"in (`git fetch origin && git merge origin/main`) conflicts in:\n" + "\n".join(f"- {f}" for f in conflicts)
            )
        riders, clashes, gathered, clashing = self.riders(job), [], [], set(conflicts)
        for rider in riders:  # waiting at their first ship step: nothing of theirs is running
            theirs = self.branch(rider)
            await self.workspace.ensure_tree(project.slug, rider.id)
            await self.workspace.commit_all(project.slug, "Work left uncommitted", job=rider.id)
            found, files = await self.workspace.merge_branch(project.slug, theirs, job=tree)
            if files:
                clashes.append(rider)
                clashing |= set(files)
                problems.append(
                    f"Job {rider.id} (“{plan.title(rider)}”) is ready to ship too, so it ships with this job: golem merges "
                    f"its branch ({theirs}) into this one. It was asked for: “{_first_line(rider.request, 300)}”. Merging it "
                    f"in (`git merge {theirs}`) conflicts in:\n" + "\n".join(f"- {f}" for f in files)
                )
            elif found:
                gathered.append(rider)
        if problems:
            if not clashes:
                return Outcome("resolve", f"{len(conflicts)} file(s) conflict with what shipped since", problem="\n\n".join(problems))
            summary = f"{len(clashing)} file(s) conflict with what ships with it ({shipments.names(clashes)})"
            said = f"{plan.title(job)} ships with {shipments.names(riders)}, and merging them conflicts: {summary}. Merging them in."
            return Outcome("resolve", summary, problem="\n\n".join(problems), said=said)
        done = [f"merged in {merged} new commit(s) from main"] if merged else []
        if gathered:
            done.append(f"merged in {shipments.names(gathered)} to ship with it")
        if not done:
            return Outcome("skipped", "Up to date with main" + (f", and has {shipments.names(riders)} in already." if riders else "."))
        return Outcome("done", f"Caught up: {' and '.join(done)}." if gathered else f"Caught up with main: merged in {merged} new commit(s).")

    async def do_lint(self, job: Job, project: Project, step: Step) -> Outcome:
        """golem's rules, checked by code on the job's checkout before its push (lint.py). A rule
        broken fails it, and what's wrong, file by file, goes to the fix step after it."""
        root, golem = self.checkout(project, job), self.settings.url("golem")
        project = self.on_kit(job, project)  # a switch of kits is held to its new kit's rules
        theirs = [e.name for e in memory.load(self.memory_folders(project, job)["golem"], "golem")]
        theirs += list(self.store.memory_tombstones(project.slug, "project"))  # retired: golem memory show says why
        kit = kits.get(project.kit)
        values = self.kit_values(project, kit) if kit is not None else None
        have = kits.checkout_version(root)
        if kit is not None and kit.starter is not None and job.worktree and kits.newer_patch(have, kit):
            # golem was updated to a newer patch since this job set up: its own files come up to it, as at setup
            await asyncio.to_thread(kits.patch, kit, root, values or {})
            await self.workspace.commit_all(project.slug, f"{kit.name} {have} → {kit.version}: the kit's own files", job=self.tree(job))
        results = await asyncio.to_thread(lint.run, root, project, golem, theirs, values)
        if not results:
            return Outcome("skipped", "Nothing to check: golem's widget is off for this project, and it has no memories.", port="pass")
        for r in results:  # a rule that couldn't see what it's for here: golem's report, so its blind spots come to light
            if r.found.blind:
                self.incident(job, step, ("lint", r.rule.key, project.slug), "bug", "minor", f"{r.found.blind} in {project.name}", r.found.blind_detail)
        if all(r.ok for r in results):
            return Outcome("done", lint.summary(results), port="pass")
        return self.carrying(job, Outcome("failed", lint.summary(results), problem=lint.problem(results, root, golem), port="fail"))

    async def do_push(self, job: Job, project: Project, step: Step) -> Outcome:
        branch, tree = self.branch(job), self.tree(job)
        await self.workspace.commit_all(project.slug, "Work left uncommitted", job=tree)
        sha = await self.workspace.push_branch(project.slug, branch, job=tree)
        if sha is None:
            return Outcome("skipped", "Nothing new to push.")
        return Outcome("done", f"Pushed {sha[:7]} to {branch}.", {"branch": f"{self.settings.repo_url(project.slug)}/tree/{branch}"})

    async def do_pr(self, job: Job, project: Project, step: Step) -> Outcome:
        """The job's PR, opened if need be. Shipping others' changes with its own (shipments.py),
        it's all of theirs: each one's issue closed by it, and what each did."""
        riders = self.riders(job)
        parts = [self.pr_part(job, project, step)]
        for rider in riders:
            at = plan.current(self.store.steps(rider.id))
            parts.append(self.pr_part(rider, project, at, rider=True) if at else (plan.title(rider), "", ""))
        if job.trial:  # an arm's: it merges only if the Architect picks it (trials.py)
            title, issue, work = parts[0]
            said = (f"Opened by golem (job {job.id}) as {trials.label(job)}, in {trials.mode_name(job)}: the same request is being "
                    f"worked on another way beside it. golem merges this only if it's the one picked.")  # fmt: skip
            body = "\n\n".join([p for p in (issue, work) if p] + [said])
        elif job.staged:  # a staged change's: it merges once the Architect promotes it (staged.py)
            title, issue, work = parts[0]
            said = (f"Opened by golem (job {job.id}) as a staged change: it's built as a preview at the live site's address, for "
                    "the Architect only, and golem merges this once they promote it.")  # fmt: skip
            body = "\n\n".join([p for p in (issue, work) if p] + [said])
        elif not riders:
            title, issue, work = parts[0]
            body = "\n\n".join([p for p in (issue, work) if p] + [f"Opened by golem (job {job.id}); it merges this once CI passes."])
        else:
            jobs = [job, *riders]
            title = "; ".join(plan.title(j) for j in jobs)
            sections = [
                "\n\n".join(p for p in (f"### Job {j.id}: {plan.title(j)}", issue, work) if p) for j, (_, issue, work) in zip(jobs, parts)
            ]
            body = "\n\n".join([*sections, f"Opened by golem (job {job.id}), shipping {shipments.names(jobs)} together; it merges this once CI passes."])
        labels = (trials.PREVIEW_LABEL,) if self.store.off_main(job) or job.staged else ()  # its CI keeps the image, for its preview
        pr = await self.workspace.open_pr(project.slug, self.branch(job), title, body, labels)
        if pr is None:
            return Outcome("skipped", "Nothing to merge.")
        return Outcome("done", f"PR #{pr.number} is open{self.along(riders)}.", {"pr": pr.url})

    def pr_part(self, job: Job, project: Project, step: Step, rider: bool = False) -> tuple[str, str, str]:
        """A job's part of a PR, from its steps up to `step` (its PR step, or for one riding along in
        another's shipment, its first ship step): a title, its issue's line, and what each step did."""
        steps = plan.planned(self.settings, self.store, job)
        work = _since_last(steps, step, "merge")
        names = " + ".join(s.name for s in work) or ("brief" if job.kind == "adopt" else "changes")
        title = project.name if job.kind in ("new", "adopt") else plan.title(job)
        later = [s for s in steps if s.kind == "pr" and s.state == "pending" and (s.position >= step.position if rider else s.position > step.position)]
        last = len(later) <= 1 if rider else not later  # riding along: the first of its own is this one
        issue = f"{'Closes' if last else 'Part of'} #{job.issue}" if job.issue else ""
        return f"{title}: {names}", issue, "\n".join(f"- **{s.name}:** {s.summary}" for s in work if s.summary)

    async def do_checks(self, job: Job, project: Project, step: Step) -> Outcome:
        pr = await self.workspace.pull_request(project.slug, self.branch(job))
        if pr is None:
            return Outcome("skipped", "No PR to check.", port="pass")
        if lagging := await self.lagging(job, project, step, pr):
            return lagging
        return self.carrying(job, await self.wait_for_ci(project, step, pr.sha, f"PR #{pr.number}"))

    async def lagging(self, job: Job, project: Project, step: Step, pr: PullRequest) -> Outcome | None:
        """A wait while GitHub's PR still shows an older commit than the one golem pushed from the
        job's tree: push, PR and checks are a second or two apart, and GitHub catches up after. Its
        CI isn't this one's, and neither checks, a preview nor a merge goes on it. None once it shows it."""
        sha = await self.workspace.head(project.slug, job=self.tree(job))
        if not sha or pr.sha == sha:
            return None
        waited = datetime.now(UTC) - datetime.fromisoformat(step.started_at)
        if waited >= CI_START_TIMEOUT:
            return Outcome("error", problem=f"GitHub still shows {pr.sha[:7]} on PR #{pr.number} after {span(waited)}, not {sha[:7]}, the commit golem pushed.")
        return Outcome("wait", f"Waiting for GitHub to show {sha[:7]} on PR #{pr.number}: it still shows {pr.sha[:7]}.")

    async def do_merge(self, job: Job, project: Project, step: Step) -> Outcome:
        if self.store.on_trial(job):
            return Outcome("skipped", "Not merged: a trial's arm waits on its PR until you pick one.")
        if self.store.off_main(job):
            return Outcome("skipped", "Not merged: a staged change waits on its PR until you promote it.")
        pr = await self.workspace.pull_request(project.slug, self.branch(job))
        if pr is None:
            # An earlier try GitHub carried out though it answered with an error: finish it.
            number = _unmerged_pr(self.store.steps(job.id), step)
            sha = number and await self.workspace.merged(project.slug, number)
            if not sha:
                return Outcome("skipped", "Nothing to merge.")
            await self.workspace.after_merge(project.slug, self.branch(job), job=self.tree(job))
            url = f"{self.settings.repo_url(project.slug)}/pull/{number}"
            return Outcome("done", f"PR #{number} was merged already, as {sha[:7]}.", {"pr": url, "commit": self.commit_url(project, sha)})
        if lagging := await self.lagging(job, project, step, pr):  # the commit checks judged, and nothing older
            return lagging
        try:  # what it changes, read before the merge takes the branch away
            changed = await self.workspace.changed(project.slug, job=self.tree(job))
        except WorkspaceError:
            changed = []
        on = kits.checkout_kit(self.checkout(project, job))  # the kit main is on once it's merged: the branch has main in it
        sha = await self.workspace.merge(project.slug, pr, self.branch(job), job=self.tree(job))
        self.memory_touched(project, job, step, changed)
        if on[0] and on != (project.kit, project.kit_version):  # a switch of kits, or an upgrade, is the project's now
            self.store.update_project(project.slug, kit=on[0], kit_version=on[1])
        return Outcome("done", f"Merged PR #{pr.number} as {sha[:7]}.", {"pr": pr.url, "commit": self.commit_url(project, sha)})

    def memory_touched(self, project: Project, job: Job, step: Step, changed: list[str]) -> None:
        """The project's memories about what a change merged changed, counted as touched: what
        they say may have changed with it, and one never touched may be about nothing now."""
        if changed:
            entries = memory.load(self.memory_folders(project, job)["project"], "project")
            self.store.memory_seen(project.slug, "project", memory.touched(entries, changed), "touched", job.id, step.id)

    async def do_deploy(self, job: Job, project: Project, step: Step) -> Outcome:
        """Deploy main once its CI passes; done only when the deployer has the site answering.
        Skipped if this job already deployed that commit (nothing new since: a skipped design pass).
        A trial's arm until it's picked, and a staged change until it's promoted, deploy their
        preview instead: nothing of theirs is on main. Once main is live, the project's staged
        changes waiting on the Architect build their previews again on top of it (staged.py)."""
        if self.store.off_main(job):
            return await self.preview(job, project, step)
        sha = await self.workspace.main_sha(project.slug)
        deployed = [s for s in self.store.steps(job.id) if s.kind == "deploy" and s.state == "done" and s.position < step.position]
        if deployed and deployed[-1].links.get("commit") == self.commit_url(project, sha):
            return Outcome("skipped", f"{sha[:7]} is live already.", port="pass")
        ci = await self.wait_for_ci(project, step, sha, "main")
        if ci.state != "done":
            return self.carrying(job, ci)
        deployment = await self.deployer.deploy(project.slug, sha)
        if rebuilding := await self.image_gone(project, step, sha, deployment):
            return rebuilding
        if not deployment.ok:
            problem = f"The deployer couldn't deploy {sha[:7]}:\n{deployment.problem}"
            refused = Outcome("failed", f"the deployer refused {sha[:7]}", {"commit": self.commit_url(project, sha)}, problem, port="fail")
            return self.carrying(job, refused)
        await self.drop_artifact(project, sha)
        url = self.settings.project_url(project.slug)
        if self.store.card(project.slug) is None:  # live for the first time: on the projects page
            await self.refresh_card(project, job)
        if job.staged == staged.PROMOTE:  # promoted and live: its preview, and its copy of the data, go
            await self.stop_variant(project.slug, staged.variant(job))
        self.restage(project, job)
        live = f"{sha[:7]} is live{self.along(self.riders(job))}."
        return Outcome("done", live, {"site": url, "commit": self.commit_url(project, sha)}, port="pass")

    async def image_gone(self, project: Project, step: Step, sha: str, deployment: Deployment) -> Outcome | None:
        """A deploy the deployer refused because the commit's image is neither on GitHub nor on
        the box: an artifact lasts a day, and a kept image exists only on the box that fetched
        it. golem runs the commit's build again and the step waits for it, as it waits for any
        CI. Once for a step: None when that's not why, or it was tried already, and the
        deployer's refusal stands."""
        if deployment.ok or deployment.code not in IMAGE_GONE:
            return None
        key = f"rebuilt:{step.id}:{sha}"
        if self.store.get(key):
            return None
        self.store.put(key, datetime.now(UTC).isoformat(timespec="seconds"))
        try:
            running = await self.workspace.rebuild(project.slug, sha)
        except WorkspaceError as e:
            log.warning("running the build of %s on %s again: %s", sha[:7], project.slug, e)
            return None
        if not running:
            return None
        return Outcome("wait", f"The image of {sha[:7]} is no longer on GitHub or this box: its build is running again.")

    async def drop_artifact(self, project: Project, sha: str) -> None:
        """The box has the commit's image: its artifact on GitHub goes. Best effort: it would
        expire in a day anyway."""
        try:
            await self.workspace.delete_image(project.slug, sha)
        except WorkspaceError as e:
            log.warning("deleting the image artifact of %s on %s: %s", sha[:7], project.slug, e)

    def restage(self, project: Project, shipped: Job) -> None:
        """Something went live: the project's staged changes waiting on the Architect go on from their
        promote block, which builds each preview again on top of it (staged.py)."""
        for job in self.store.staged_jobs(project.slug):
            at = plan.current(self.store.steps(job.id)) if job.id != shipped.id and job.state == "waiting" else None
            if at is not None and at.kind == staged.BLOCK and job.staged == staged.STAGED:
                self.store.update_job(job.id, state="queued", attempts=0)
        self.wake()

    async def preview(self, job: Job, project: Project, step: Step) -> Outcome:
        """A trial's arm's deploy, or a staged change's: its PR's commit as a variant of the project,
        at its address for anyone with its cookie, on a copy of its data (trials.py, staged.py).
        Nothing if the project's CI doesn't keep PR images; a fix follows if the deployer refuses it
        or it doesn't answer. A staged change's preview up, it's staged: waiting on the Architect."""
        if not trials.keeps_previews(self.checkout(project, job)):
            return Outcome("skipped", "No preview: this project's CI doesn't keep PR images yet (skills/new-repo.md).", port="pass")
        pr = await self.workspace.pull_request(project.slug, self.branch(job))
        if pr is None:
            return Outcome("skipped", "No preview: it has no PR.", port="pass")
        if lagging := await self.lagging(job, project, step, pr):
            return lagging
        ci = await self.wait_for_ci(project, step, pr.sha, f"PR #{pr.number}")
        if ci.state != "done":
            return ci
        name = trials.variant(job) if job.trial else staged.variant(job)
        deployment = await self.deployer.deploy_variant(project.slug, name, pr.sha)
        if rebuilding := await self.image_gone(project, step, pr.sha, deployment):
            return rebuilding
        if not deployment.ok:
            problem = f"The deployer couldn't run {pr.sha[:7]} as a preview:\n{deployment.problem}"
            return Outcome("failed", f"the deployer refused {pr.sha[:7]} as a preview", {"commit": self.commit_url(project, pr.sha)}, problem, port="fail")
        await self.drop_artifact(project, pr.sha)
        golem = self.settings.url("golem")
        view = f"{golem}/trials/{job.trial}/view/{job.arm}" if job.trial else f"{golem}/staged/{job.id}/view"
        if job.staged == staged.BUILDING:
            self.store.update_job(job.id, staged=staged.STAGED)
        links = {"preview": view, "commit": self.commit_url(project, pr.sha)}
        return Outcome("done", f"Its preview is up: {pr.sha[:7]}, on a copy of the live site's data.", links, port="pass")

    async def tidy_variants(self, force: bool = False) -> None:
        """Stop the deployer's variants no job wants any more, with their copies of the projects'
        data: a trial's arm's lives only while it's under way and its trial undecided, a staged
        change's while it's under way and not dropped (until its promotion is live). Every
        VARIANTS_EVERY, or now (`force`). Best effort: the next look tries again."""
        at = datetime.now(UTC)
        if not force and self.variants_tidied and at - self.variants_tidied < VARIANTS_EVERY:
            return
        self.variants_tidied = at
        try:
            found = await self.deployer.variants()
        except DeployerError as e:
            log.warning("listing the deployer's variants: %s", e)
            return
        wanted = set()
        for job in self.store.jobs(ACTIVE, limit=10_000):
            trial = self.store.trial(job.trial) if job.trial else None
            if trial and not trial.pick:
                wanted.add((job.slug, trials.variant(job)))
            elif job.staged in (*staged.UNPROMOTED, staged.PROMOTE):
                wanted.add((job.slug, staged.variant(job)))
        for v in found:
            if (v.get("slug"), v.get("variant")) not in wanted:
                await self.stop_variant(v.get("slug", ""), v.get("variant", ""))

    async def stop_variant(self, slug: str, variant: str) -> None:
        try:
            await self.deployer.stop_variant(slug, variant)
            log.info("stopped %s's variant %s", slug, variant)
        except DeployerError as e:
            log.warning("stopping %s's variant %s: %s", slug, variant, e)

    async def do_checkin(self, job: Job, project: Project, step: Step) -> Outcome:
        """Ask the Architect and wait for their reply: by default, to try the live site. Their reply goes to
        the block's `reply_to` (the buildout, past a design pass's steps, which see it under
        "Done so far"), else to the next agent. With several outputs, a cheap call says which their
        reply means."""
        block = plan.node(job, step) or {}
        if step.state == "waiting":  # the Architect has replied (the bot queued the job again)
            replies = self.store.pending_notes(job.id, step.id, step.node_id)
            said = _first_line(replies[-1][1], 200) if replies else ""
            if replies and block.get("reply_to"):
                to = f"{block['path']}/{block['reply_to']}" if block.get("path") else block["reply_to"]
                self.store.aim_notes_at(job.id, [i for i, _ in replies], to)
            port = ""
            if len(block.get("outputs") or []) > 1:
                port = await options.read_choice(self.harness, self.settings, "\n\n".join(t for _, t in replies), block["outputs"])
            return Outcome("done", f"You said: “{said}”" if said else "You replied.", port=port)
        steps = plan.planned(self.settings, self.store, job)
        if block.get("message"):
            vars = plan.vars_of(job)
            failure = vars.get("failure") or {}
            here = block.get("path", "")
            counters = {k.removeprefix(f"{here}/") if here else k: v for k, v in vars["counters"].items() if (k.rsplit("/", 1)[0] if "/" in k else "") == here}
            text = Template(block["message"]).safe_substitute(
                failed=failure.get("label", "it"), failure=failure.get("summary", ""), last=plan.last_said(steps),
                url=self.settings.project_url(project.slug), **{k: str(v) for k, v in counters.items()},
            )  # fmt: skip
            await self.say(project, text)
            return Outcome("checkin")
        message = plan.last_said(steps) or "Something to try is live."
        then = next((s for s in steps if s.position > step.position and s.kind == "agent"), None)
        maker = then and (plan.node(job, then) or plan.snapshot(job)["nodes"].get(then.node_id, {})).get("contract") == "design"
        design = " Then I'll make a few design directions for its look, for you to pick from." if maker and then.state == "pending" else ""
        await self.say(
            project,
            f"{message}\n{self.settings.project_url(project.slug)}\n\n"
            f"Try it and reply here: say it looks good, or what to change.{design}",
        )
        return Outcome("checkin")

    async def do_choose(self, job: Job, project: Project, step: Step) -> Outcome:
        """Show the Architect the options the step before made and wait for their pick, which goes to the
        next step with where its files are; or, if they want other options, another round. A
        design round comes with its doc, the pages its directions share, its pick and its questions."""
        made, shown = options.shown(self.store.steps(job.id), step)
        if not shown:
            return Outcome("skipped", "No options to pick from.")
        design = options.design_of(made)
        if step.state == "waiting":  # the Architect has replied (the bot queued the job again)
            said = "\n\n".join(text for _, text in self.store.pending_notes(job.id))
            reply = await options.read_reply(self.harness, self.settings, said, shown, design.questions if design else [])
            if reply.more:  # back to the block that made them; the Architect's reply goes to its new round
                return Outcome("done", options.again(reply, shown, said, design is not None), port="more")
            return Outcome("done", options.picked(reply, shown, said), port="picked")
        for o in shown:  # after "✓ options: <what they are>"
            await self.show_option(project, job, o)
        if design:
            await self.show_design(project, job, step, design, shown)
            return Outcome("checkin", "Waiting for your pick.")
        letters = ", ".join(o.letter for o in shown[:-1]) + f" or {shown[-1].letter}"
        await self.say(
            project,
            f"Which one? Reply {letters}, with anything you'd change (“{shown[1].letter}, but bigger”), or ask for "
            f"other options. Side by side: {self.settings.url('golem')}/steps/{step.id}",
        )
        return Outcome("checkin", "Waiting for your pick.")

    async def show_design(self, project: Project, job: Job, step: Step, design: options.Design, shown: list[options.Option]) -> None:
        """The rest of a design round, after its directions: the pages they share, then the doc,
        the round's pick and its questions, in the message that asks for the Architect's."""
        folder = options.folder(self.settings, job.id)
        for i, page in enumerate(design.pages):
            await self.send_image(project, folder / page, "The pages they share" if i == 0 else f"Shared ({i + 1})")
        golem = self.settings.url("golem")
        letters = ", ".join(o.letter for o in shown[:-1]) + f" or {shown[-1].letter}"
        lines = [f"The whole doc: {golem}/jobs/{job.id}/options/{design.doc}"] if design.doc else []
        if design.recommendation:
            lines.append(f"My pick: {design.recommendation}")
        if design.questions:
            lines.append("Also to decide:\n" + "\n".join(f"{n}. {q}" for n, q in enumerate(design.questions, start=1)))
        answers = ", and your answers by number" if design.questions else ""
        lines.append(
            f"Which one? Reply {letters}{answers}, or ask for another round (“{shown[0].letter}, but show me more icons”). "
            f"Side by side: {golem}/steps/{step.id}"
        )
        await self.say(project, "\n\n".join(lines))

    async def show_option(self, project: Project, job: Job, option: options.Option) -> None:
        """An option in the project's conversation: its pictures, the first captioned with what it is."""
        caption = f"{option.letter}: {option.title}. {option.description}".strip()
        if not option.images:
            await self.say(project, caption, notice=True)
            return
        folder = options.folder(self.settings, job.id)
        for i, image in enumerate(option.images):
            await self.send_image(project, folder / image, caption if i == 0 else f"{option.letter} ({i + 1})")

    async def do_promote(self, job: Job, project: Project, step: Step) -> Outcome:
        """A staged change, its preview up: wait for the Architect to promote it to the live site,
        change it or drop it (staged.py). Promoted, it goes back to the lint before its last push to
        ship (the next time here, once that's live, on to End); dropped, on to End, which closes its
        PR; changed, back to the block that built it (Scheduler.change takes that on itself).
        Something went live since its preview was built: it's built again on top, on a fresh copy
        of the data."""
        steps = self.store.steps(job.id)
        visits = [s for s in steps if s.kind == staged.BLOCK and s.id != step.id]
        if job.staged == staged.PROMOTE:
            sent = max((s.position for s in visits if s.port == "ship"), default=None)
            live = sent is not None and any(s.kind == "deploy" and s.state == "done" and s.links.get("site") and s.position > sent for s in steps)
            return Outcome("done", "Promoted: it's live.", port="end") if live else Outcome("done", "You promoted it: shipping it to the live site.", port="ship")
        if job.staged == staged.DROP:
            return Outcome("done", "Dropped.", port="end")
        if job.staged != staged.STAGED:  # no preview came up: it changed nothing to look at
            self.store.update_job(job.id, staged="")
            return Outcome("done", "Nothing to stage: it changed nothing.", port="end")
        if await self.workspace.moved(project.slug, job=self.tree(job)):  # a memory commit of golem's upkeep isn't
            await self.stop_variant(project.slug, staged.variant(job))  # built again on a fresh copy of the live data
            return Outcome("done", "Something went live since its preview was built: building it again on top, on a fresh copy of the live data.",
                           port="refresh")  # fmt: skip
        if step.state != "waiting":  # here with its preview freshly up: the Architect's told
            view = f"{self.settings.url('golem')}/staged/{job.id}/view"
            back = visits[-1].port if visits else ""  # how it last left here: built again on top, or changed as they asked
            if back == "refresh":
                await self.say(project, f"{plan.title(job)} is built again on top of what just went live: look at it again before you promote it.\n{view}",
                               notice=True)  # fmt: skip
            elif back == staged.CHANGE:
                await self.say(project, f"{plan.title(job)} is changed as you asked: look at it again before you promote it.\n{view}", notice=True)
            else:
                await self.say(project, f"Staged: {plan.title(job)}. Only you see it, on the live site's address with golem's widget, "
                                        f"or this link shows it to your browser. Promote it to go live, say what to change, or drop it.\n{view}")  # fmt: skip
        return Outcome("checkin", staged.WAITING)

    async def change(self, job: Job, text: str, said: str = "") -> str:
        """The Architect would change a staged change, neither promoting nor dropping it: `text`
        goes to the block that built it, on the same branch, and it comes back to its promote block
        with its preview built again (staged.py). `said`: their words as the step's summary shows
        them, if `text` carries more (what they pointed at in golem's widget)."""
        at = plan.current(self.store.steps(job.id))
        if job.staged != staged.STAGED or job.state != "waiting" or at is None or at.kind != staged.BLOCK:
            raise ValueError(f"Job {job.id} isn't staged and waiting on you" + (": its preview is being built again on top of what went live."
                             if job.staged == staged.STAGED and job.state in ACTIVE else "."))  # fmt: skip
        if not text.strip():
            raise ValueError("Say what to change first.")
        snap = plan.snapshot(job)
        if staged.CHANGE not in snap["edges"][staged.BLOCK]:  # a copy taken before the promote block had a way back
            snap = staged.changeable(snap)
            self.store.update_job(job.id, graph=json.dumps(snap), graph_hash=engine.digest(snap))
        self.store.add_note(job.id, text.strip(), node_id=snap["edges"][staged.BLOCK][staged.CHANGE])
        job = self.store.update_job(job.id, staged=staged.BUILDING)
        words = _first_line(said or text, 200)
        await self.settle(job, self.store.project(job.slug), at, Outcome("done", f"You asked for a change: “{words}”", port=staged.CHANGE))
        self.wake()
        return f"Changing {plan.title(job)}: you'll see it again once its preview's built."

    async def promote(self, job: Job) -> str:
        """The Architect promotes a staged change: what they saw in its preview ships to the live site (staged.py)."""
        at = plan.current(self.store.steps(job.id))
        if job.staged != staged.STAGED or job.state != "waiting" or at is None or at.kind != staged.BLOCK:
            raise ValueError(f"Job {job.id} isn't staged and ready to promote" + (": its preview is being built again on top of what went live."
                             if job.staged == staged.STAGED and job.state in ACTIVE else "."))  # fmt: skip
        self.store.update_job(job.id, staged=staged.PROMOTE)
        await self.answered(job.id)
        return f"Promoted {plan.title(job)}: shipping it to the live site."

    async def answered(self, job_id: int) -> None:
        """The Architect's decision at a staged change's promote block or a trial's pick, taken on as
        they make it, as approving a check-in is: the block's done, with what it would say once a
        worker got to it, and the job's queued at its next step. So a job they've decided on never
        still looks like it's waiting on them while every worker is busy."""
        job = self.store.job(job_id)
        project, step = self.store.project(job.slug), plan.current(self.store.steps(job_id))
        decided = await (self.do_promote if step.kind == staged.BLOCK else self.do_pick)(job, project, step)
        await self.settle(job, project, step, decided)
        self.wake()

    async def drop(self, job: Job) -> str:
        """The Architect drops a staged change: its PR closes, and its preview and copy of the data go."""
        if job.staged not in staged.UNPROMOTED or job.state not in ACTIVE:
            raise ValueError(f"Job {job.id} isn't a staged change waiting on you.")
        at = plan.current(self.store.steps(job.id))
        self.store.update_job(job.id, staged=staged.DROP)
        if job.state == "waiting" and at is not None and at.kind == staged.BLOCK:
            await self.answered(job.id)  # on to its End, which closes its PR
        else:  # still being built or rebuilt: no more to look at
            self.kill(job.id)
            await self.close_staged(job)
        await self.stop_variant(job.slug, staged.variant(job))
        self.wake()
        return f"Dropped {plan.title(job)}: its PR closes, and its preview goes."

    async def close_staged(self, job: Job) -> None:
        """A dropped change's PR closed, its branch gone, and its issue closed. Best effort: it's only tidying."""
        try:
            await self.workspace.close_pr(job.slug, self.branch(job), "Closed: dropped from staging.")
            if job.issue:
                await self.workspace.close_issue(job.slug, job.issue, "Dropped from staging: not shipped.")
        except WorkspaceError as e:
            log.warning("closing job %s's PR: %s", job.id, e)

    async def do_pick(self, job: Job, project: Project, step: Step) -> Outcome:
        """A trial's arm, its work on its PR: wait for the Architect's pick on the Trials page (trials.py).
        Picked, it goes back to its last push to ship (the next time here, past it to End);
        otherwise on to End, which closes its PR."""
        trial = self.store.trial(job.trial)
        if trial is None:
            return Outcome("done", "Not on trial any more.", port="end")
        if trial.pick == job.arm:
            shipped = any(s.kind == "pick" and s.port == "ship" for s in self.store.steps(job.id) if s.id != step.id)
            return Outcome("done", "Shipped: you picked it." if shipped else "You picked it: shipping it.", port="end" if shipped else "ship")
        if trial.pick:
            return Outcome("done", f"Not shipped: {self.unpicked(trial)}.", port="end")
        page = self.settings.url("golem") + trials.address(trial.slug, trial.id)
        if step.state != "waiting":  # here for the first time: the Architect's told, once both arms are
            others = [j for j in self.store.arms(trial.id) if j.id != job.id]
            pending = [j for j in others if j.state in ACTIVE and not trials.at_pick(j, self.store.steps(j.id))]
            pr = next((s.links["pr"] for s in reversed(self.store.steps(job.id)) if s.kind == "pr" and s.links.get("pr")), "")
            done = _join(f"{trials.label(job, first=True)} ({trials.mode_name(job)}) is done" + (": its PR is open." if pr else "."), pr)
            if pending:
                await self.say(project, f"{done}\nWaiting for {', '.join(trials.label(j) for j in pending)} before you pick.", notice=True)
            else:
                await self.say(project, f"{done}\nTrial {trial.id} is ready: compare its arms and pick one to ship.\n{page}")
        return Outcome("checkin", f"Waiting for your pick: trial {trial.id}.")

    def unpicked(self, trial: Trial | None) -> str:
        """Why an arm isn't shipping, in words: "you picked arm B", "you picked neither"."""
        if trial is None or not trial.pick:
            return "nobody picked it"
        return f"you picked arm {trial.pick.upper()}" if trial.pick in trials.ARMS else "you picked neither"

    async def decide(self, trial: Trial, pick: str, note: str = "") -> str:
        """The Architect's pick of a trial's arm, or neither (trials.py), with what they said about it: the
        arm they picked ships, the other closes its PR. An arm still working stops: there's no
        more to compare."""
        if trial.pick:
            raise ValueError(f"Trial {trial.id} is decided already: {self.unpicked(trial)}.")
        if pick not in (*trials.ARMS, trials.NEITHER):
            raise ValueError("Pick A, B or neither.")
        arms = self.store.arms(trial.id)
        chosen = next((j for j in arms if j.arm == pick), None)
        if pick != trials.NEITHER and (chosen is None or not trials.at_pick(chosen, self.store.steps(chosen.id))):
            raise ValueError(f"Arm {pick.upper()} isn't ready to pick: it's done once it's waiting for you.")
        trial = self.store.update_trial(trial.id, pick=pick, note=note.strip()[:4000], decided_at=now())
        project = self.store.project(trial.slug)
        why = self.unpicked(trial)
        for job in arms:
            if job.state in ACTIVE and trials.at_pick(job, self.store.steps(job.id)):
                await self.answered(job.id)  # on from its pick: to ship, or to close its PR
            elif job.arm != pick:  # still working, or over: its PR (if any) goes
                if job.state in ACTIVE:
                    self.kill(job.id)
                await self.close_arm(job, f"Closed: {why}.")
        for job in arms:  # its previews: the arm picked ships to the live site, the other is closing
            await self.stop_variant(trial.slug, trials.variant(job))
        if pick == trials.NEITHER and trial.issue and project:
            await self.workspace.close_issue(trial.slug, trial.issue, _join(f"Neither arm of trial {trial.id} was picked.", note.strip()))
        said = f"Trial {trial.id}: {why}." + (f" “{_first_line(note, 200)}”" if note.strip() else "")
        if project:
            await self.say(project, said + (" Shipping it." if chosen and pick != trials.NEITHER else ""), notice=True, job=chosen or arms[0])
        self.wake()
        return said

    async def close_arm(self, job: Job, comment: str) -> None:
        """An arm's PR closed, its branch gone from GitHub. Best effort: it's only tidying."""
        try:
            await self.workspace.close_pr(job.slug, self.branch(job), comment)
        except WorkspaceError as e:
            log.warning("closing job %s's PR: %s", job.id, e)

    async def do_test(self, job: Job, project: Project, step: Step) -> Outcome:
        """A Test block: the project's own `bin/test`, run in the job's checkout (run)."""
        block = plan.node(job, step) or {}
        if not (self.checkout(project, job) / "bin" / "test").is_file():
            problem = ("This project has no `bin/test`. Add one: an executable script that runs the project's tests (as CI does) "
                       "and exits 0 when they pass.")  # fmt: skip
            return Outcome("failed", "No bin/test to run", problem=problem, port="fail")
        return await self.run(job, project, step, "bin/test", int(block.get("timeout") or TEST_TIMEOUT))

    async def do_check(self, job: Job, project: Project, step: Step) -> Outcome:
        """A checklist item's check, from checklist mode (gone): passed over, should one be left."""
        return Outcome("skipped", GONE)

    async def run(self, job: Job, project: Project, step: Step, command: str, timeout: int) -> Outcome:
        """A command run in the job's checkout, as a worker would run it (its environment, ports
        and TMPDIR). Passes on exit 0; otherwise fails, and the end of what it printed goes to the
        next agent block. Its output is kept with the job's logs."""
        log_path = self.settings.job_logs(job.id) / f"{len(self.store.runs(job.id)) + 1:03d}-{_safe(step.name)}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings.job_tmp(job.id).mkdir(parents=True, exist_ok=True)
        await self.workspace.commit_all(project.slug, "Work left uncommitted", job=self.tree(job))
        try:  # as a worker has it, for the script's twenty minutes at most: one writing lasts it (tokens.RUN_LEFT)
            await self.give_github(project, job)
        except DeployerError as e:
            log.warning("job %s: no GitHub token for %s: %s", job.id, command, e)
        proc = await asyncio.create_subprocess_shell(
            command, cwd=self.checkout(project, job), env=self.worker_env(project, job), stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True,
        )  # fmt: skip
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), timeout)
            code = proc.returncode
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            out, code = b"", None
        except asyncio.CancelledError:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            raise
        text = out.decode(errors="replace")
        log_path.write_text(f"$ {command}\n{text}")
        tail = text[-SCRIPT_TAIL:]
        last = _first_line(tail.strip().splitlines()[-1] if tail.strip() else "", 160)
        links = {"log": f"{self.settings.url('golem')}/steps/{step.id}"}
        if code == 0:
            return Outcome("done", f"Passed{': ' + last if last else '.'}", links, port="pass")
        why = f"timed out after {timeout} seconds" if code is None else f"exited {code}"
        problem = f"`{command}` {why}. The end of what it printed:\n\n{tail.strip() or '(nothing)'}"
        return Outcome("failed", f"{step.name} {why}" + (f": {last}" if last else ""), links, problem, port="fail")

    async def do_alert(self, job: Job, project: Project, step: Step) -> Outcome:
        """The End of a job's workflow: the Architect told it's done, its issue closed if no PR did, and
        its card brought up to date. Live only if it deployed (or was live already): a workflow
        needn't deploy."""
        if self.store.on_trial(job):  # an arm the Architect didn't pick: its PR goes, and the issue stays for the other's
            why = self.unpicked(self.store.trial(job.trial))
            await self.close_arm(job, f"Closed: {why}.")
            await self.say(project, f"Closed {trials.label(job)}'s PR: {why}.", notice=True)
            return Outcome("done", f"Closed its PR: {why}.")
        if job.staged == staged.DROP:  # a staged change the Architect dropped: its PR and issue close
            await self.close_staged(job)
            await self.say(project, f"Dropped {plan.title(job)}: its PR is closed and its preview is gone.", notice=True)
            self.variants_tidied = None
            return Outcome("done", "Dropped: its PR is closed.")
        url = self.settings.project_url(project.slug)
        steps = self.store.steps(job.id)
        live = any(s.kind == "deploy" and s.state == "done" for s in steps) or self.store.card(project.slug) is not None
        message = plan.last_said(steps) or (f"{project.name} is live." if live else f"{plan.title(job)} is done.")
        link = url if live else (f"{self.settings.repo_url(project.slug)}/issues/{job.issue}" if job.issue else "")
        if job.issue and not any(s.kind == "pr" and s.state == "done" and s.links.get("pr") for s in steps):  # no PR closed it
            await self.workspace.close_issue(project.slug, job.issue, _join(f"Done: {message}", f"\n{url}" if live else ""))
        await self.say(project, _join(f"Done: {message}", link))
        await self.status(f"Finished job {job.id} on {project.name}" + (f": {url}" if live else "."), notice=True)
        if live:
            await self.refresh_card(project, job)  # what it is now, on the projects page
        return Outcome("done", "Told you it's live." if live else "Told you it's done.", {"site": url} if live else {})

    async def refresh_card(self, project: Project, job: Job | None = None) -> None:
        """The project's card on the projects page (cards.py), from what the job just shipped (its
        checkout, on main now) or the project's checkout. Never holds up or fails a step."""
        try:
            checkout = self.checkout(project, job) if job else self.workspace.path(project.slug)
            await self.cards.refresh(self.store.project(project.slug) or project, checkout)
        except Exception:
            log.exception("couldn't make the card for %s", project.slug)

    async def ship_out(self) -> None:
        """Shipments whose carrier is past its run of ship steps (shipments.py): once it shipped,
        the riders' ship steps go by as done with its PR and deploy, and each carries on from
        there; if it was stopped first, they're ready to ship again."""
        for s in self.store.shipping():
            state = shipments.over(self.store, s)
            if state == "shipping" or s.id in self.shipping_out:  # another step's settling is seeing to it
                continue
            self.shipping_out.add(s.id)
            try:
                if state == "shipped":
                    await self.ride_out(s)
                self.store.end_shipment(s.id, state)
            finally:
                self.shipping_out.discard(s.id)
            log.info("shipment %s (jobs %s): %s", s.id, ", ".join(map(str, s.jobs)), state)
            self.wake()

    async def ride_out(self, s: Shipment) -> None:
        """The riders' runs of ship steps, done: what the carrier's did, said as theirs. Each
        one's tree goes back to main, where its work is now, and its branch goes."""
        carrier = self.store.job(s.carrier)
        theirs: dict[str, Step] = {}  # the carrier's ship steps that went through, the last of each kind
        for x in shipments.run_from(self.store.steps(s.carrier), s.jobs[s.carrier]):
            if x.state == "done":
                theirs[x.kind] = x
        links = {k: v for kind in ("pr", "merge", "deploy") if kind in theirs for k, v in theirs[kind].links.items()}
        for rid in s.riders:
            rider = self.store.job(rid)
            if rider is None or rider.state not in ACTIVE:
                continue
            if rider.worktree:
                try:
                    await self.workspace.back_to_main(s.slug, self.branch(rider), job=rider.id)
                except WorkspaceError as e:
                    log.warning("job %s's tree after shipping with job %s: %s", rid, s.carrier, e)
            for _ in range(engine.INLINE_LIMIT):
                rider = self.store.job(rid)
                steps = self.store.steps(rid)
                at = plan.current(steps)
                if at is None or not shipments.in_run(steps, at, s.jobs[rid]):
                    break
                same = theirs.get(at.kind)
                summary = f"With job {s.carrier}: {same.summary}" if same and same.summary else f"Shipped with job {s.carrier}."
                when = now()
                closed = {"state": "done", "summary": summary, "links": links, "started_at": at.started_at or when, "ended_at": when, "error": None}
                finished, _ = self.walk_on(rider, at, Outcome("done", summary, links), closed)
                self.store.update_job(rid, state="done" if finished else "queued", attempts=0, resume_session=None)
                if finished:
                    break
        if carrier is not None:
            log.info("job %s shipped jobs %s with it", carrier.id, ", ".join(map(str, s.riders)))

    async def missing_costs(self) -> None:
        """Once: runs that ended before golem worked out a cut-short run's cost from its log
        (pricing.py, 2026-12-16) get one now, where their log is still there."""
        if self.store.get(pricing.FILLED):
            return
        filled = 0
        for run in self.store.runs_without_cost():
            usage = pricing.fill({k: run[k] for k in ("num_turns", "input_tokens", "output_tokens")}, run["log_path"])
            if usage.get("cost_estimated"):
                self.store.set_usage(run["id"], **usage)
                filled += 1
            await asyncio.sleep(0)  # a log at a time: the loop carries on between them
        self.store.put(pricing.FILLED, "1")
        if filled:
            log.info("worked out the cost of %s earlier runs that ended without one", filled)

    async def missing_cards(self) -> None:
        """Cards for live projects that don't have one yet: those live before cards existed."""
        for project, _ in self.store.live_projects():
            if self.store.card(project.slug) is None:
                await self.refresh_card(project)

    async def wait_for_ci(self, project: Project, step: Step, sha: str, what: str) -> Outcome:
        ci = await self.workspace.ci(project.slug, sha)
        waited = datetime.now(UTC) - datetime.fromisoformat(step.started_at)
        links = {"ci": ci.url} if ci.url else {}
        match ci.state:
            case "passed":
                return Outcome("done", f"CI passed on {what} ({sha[:7]}).", links, port="pass")
            case "failed":
                problem = f"CI failed on {what} (commit {sha[:7]}):\n{ci.detail}"
                return Outcome("failed", f"CI failed on {what}", links, problem, port="fail")
            case "none" if waited >= CI_START_TIMEOUT:
                problem = (
                    f"No CI workflow ran on {what} (commit {sha[:7]}) in {span(waited)}. The repo needs "
                    ".github/workflows/build.yml, running on pull requests and pushes to main (skills/new-repo.md)."
                )
                return Outcome("failed", f"no CI ran on {what}", links, problem, port="fail")
            case "pending" if waited >= CI_TIMEOUT:
                return Outcome("error", problem=f"CI on {what} still hasn't finished after {span(waited)}: {ci.detail}")
        return Outcome("wait", f"Waiting for CI on {what}: {ci.detail or 'not started yet'}", links)

    # --- helpers --------------------------------------------------------------

    def branch(self, job: Job) -> str:
        """Where a job's work goes between merges."""
        return f"{JOB_BRANCHES}{job.id}"

    def riders(self, job: Job) -> list[Job]:
        """The changes riding along in the shipment the job carries (shipments.py), oldest first:
        those still under way."""
        found = shipments.shipment_of(self.store, job)
        if found is None or found.carrier != job.id:
            return []
        return [r for r in map(self.store.job, found.riders) if r is not None and r.state in ACTIVE]

    @staticmethod
    def along(riders: list[Job]) -> str:
        """What a step shipping riders' work too adds to what it says: ", with jobs 13 and 14"; "" for none."""
        return f", with {shipments.names(riders)}" if riders else ""

    def carrying(self, job: Job, outcome: Outcome) -> Outcome:
        """A failure while shipping others' changes with the job's own: the fix that follows is
        told the branch has their work too."""
        riders = self.riders(job)
        if outcome.state != "failed" or not riders:
            return outcome
        theirs = ", ".join(f"{r.id} (“{plan.title(r)}”)" for r in riders)
        note = (
            f"This job's branch has the work of job{'s' if len(riders) > 1 else ''} {theirs} in it too: they're shipping "
            "together with this job, so what failed may be in theirs. Fix it wherever it is, keeping what each job was for."
        )
        return replace(outcome, problem=f"{outcome.problem}\n\n{note}")

    def tree(self, job: Job) -> int | None:
        """Which checkout the job works in, for the workspace's calls: its own tree (its id), or
        None for the project's checkout (a job from before trees)."""
        return job.id if job.worktree else None

    def checkout(self, project: Project, job: Job) -> Path:
        """Where the job's files are: its tree, or the project's checkout. golem's own jobs have
        no repo: a scratch directory of their own."""
        if job.start == UPKEEP:  # a tree of the project its memories are of, at main (upkeep.py)
            return self.workspace.tree_path(job.id)
        if project.slug == INTERNAL:
            scratch = self.settings.job_tmp(job.id) / "work"
            scratch.mkdir(parents=True, exist_ok=True)
            return scratch
        return self.workspace.tree_path(job.id) if job.worktree else self.workspace.path(project.slug)

    def commit_url(self, project: Project, sha: str) -> str:
        return f"{self.settings.repo_url(project.slug)}/commit/{sha}"

    def lessons_path(self, project: Project) -> Path:
        """golem's lessons file from before memories (a project in a vacuum's own): whole in every
        step's prompt, after the memory index, until it's moved into memories."""
        return self.settings.lessons(project.slug if project.vacuum else "")

    # --- memory (memory.py) ---------------------------------------------------

    def memory_folders(self, project: Project, job: Job) -> dict[str, Path]:
        """Where a job's memories are, by tier: the project's in the job's checkout (a branch sees
        what it wrote), and golem's for every project (a project in a vacuum's own)."""
        return {"project": self.checkout(project, job) / memory.FOLDER, "golem": self.settings.memory(project.slug if project.vacuum else "")}

    def memory_owner(self, project: Project, tier: str) -> str:
        """Whose a tier's memories are, as golem keeps what it sees of them: the project's own, or
        golem's (a project in a vacuum's golem tier is its own)."""
        return project.slug if tier == "project" or project.vacuum else INTERNAL

    def memory_index(self, project: Project, job: Job, step: Step) -> str:
        """What a step's prompt says of golem's memory (memory.index), each memory it lists
        counted as shown."""
        folders, checkout = self.memory_folders(project, job), self.checkout(project, job)
        tiers = {tier: memory.load(folder, tier) for tier, folder in folders.items()}
        seen = {tier: memory.strength(self.store.memory_signals(self.memory_owner(project, tier), tier)) for tier in tiers}
        legacy = self.lessons_path(project)
        idx = memory.index(
            tiers, strength=lambda e: seen[e.tier](e), legacy=legacy.read_text(errors="replace") if legacy.is_file() else "",
            older=[name for name in memory.LEGACY if (checkout / name).is_file()],
        )  # fmt: skip
        for tier, names in idx.shown.items():
            self.store.memory_seen(self.memory_owner(project, tier), tier, names, "shown", job.id, step.id)
        return idx.text

    def memory_log(self, job: Job) -> Path:
        """Where a worker's `golem memory` notes what it opened and flagged, a JSON line each (cli.py)."""
        return self.settings.job_logs(job.id) / "memory.jsonl"

    def memory_retired(self, job: Job) -> Path:
        """The memories retired, for `golem memory` to say so of one asked after: written as each run starts."""
        return self.settings.job_logs(job.id) / "memory-retired.json"

    def write_retired(self, project: Project, job: Job) -> None:
        retired = {tier: self.store.memory_tombstones(self.memory_owner(project, tier), tier) for tier in memory.TIERS}
        path = self.memory_retired(job)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(retired))

    def take_memory(self, job: Job, project: Project, step: Step, run_id: int, offset: int, log_path: Path,
                    files: dict[tuple[str, str], str]) -> None:  # fmt: skip
        """What a run did with golem's memory, counted: the memories it opened (`golem memory show`
        or `for`, or their files read) and flagged (`golem memory flag`, its words with no secrets:
        upkeep's prompt and golem's pages show them), and for the job's pages, how it opened each
        and the files it wrote, edited or deleted (`files`: them as the run started, memory.snapshot).
        Another job's run writing golem's own memories meanwhile would show here too: rare enough."""
        if project.slug == INTERNAL:
            return
        folders = self.memory_folders(project, job)
        for (tier, name), what in sorted(memory.changes(files, memory.snapshot(folders)).items()):
            self.store.memory_happened(self.memory_owner(project, tier), tier, what, {name: ""}, job.id, step.id, run_id)
        lines, _ = _new_lines(self.memory_log(job), offset)
        how: dict[tuple[str, str], str] = {}
        for line in lines:
            try:
                said = json.loads(line)
            except ValueError:
                continue
            if not isinstance(said, dict) or str(said.get("run")) != str(run_id) or said.get("tier") not in memory.TIERS or not said.get("name"):
                continue
            tier, name = said["tier"], str(said["name"])
            if said.get("do") in ("show", "for"):
                how.setdefault((tier, name), f"golem memory for {said['path']}" if said.get("path") else f"golem memory {said['do']}")
            elif said.get("do") == "flag" and str(said.get("why") or "").strip():
                why = reports.redact(str(said["why"])[:2000], os.environ)
                self.store.flag_memory(self.memory_owner(project, tier), tier, name, why, job.id, step.id, run_id)
        for key in memory.opened(Tail(log_path).events(), folders):
            how.setdefault(key, "read its file")
        for tier in memory.TIERS:
            if names := {n: h for (t, n), h in how.items() if t == tier}:
                self.store.memory_seen(self.memory_owner(project, tier), tier, names, "opened", job.id, step.id, run_id, names)

    def error_log(self, job: Job, step: Step) -> Path:
        """Where all that a step's failed commands printed is kept, each try after the last."""
        path = self.settings.job_logs(job.id) / f"{step.position:03d}-{_safe(step.name)}-errors.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def inbox_path(self, job: Job) -> Path:
        """Where the Architect's notes wait for the job's run under way to hear them (inbox.py)."""
        return self.settings.job_logs(job.id) / "inbox"

    def progress_path(self, job: Job) -> Path:
        """Where the worker appends progress notes for the Architect, one line each (prompts/step.md)."""
        return self.settings.job_logs(job.id) / "progress.txt"

    def reports_path(self, job: Job) -> Path:
        """Where the worker's `golem report` appends its reports about golem, a JSON line each (cli.py)."""
        return self.settings.job_logs(job.id) / "reports.jsonl"

    def worker_env(self, project: Project, job: Job) -> dict[str, str]:
        """What a worker is told. Workers on other projects may run beside it, so it gets ports
        and a TMPDIR of its own: its slot's GOLEM_PORT to GOLEM_PORT+9, and its job's directory."""
        env = model_env(WORKER_ENV_DENY)  # Claude Code's own memory off: what it knows is its repo and golem's memory
        slot = self.running[job.id].slot if job.id in self.running else 0
        tmp = str(self.settings.job_tmp(job.id))
        folders = self.memory_folders(project, job)
        folders["golem"].mkdir(parents=True, exist_ok=True)  # where a worker writes golem's memories (skills/memory.md)
        env.update(
            GOLEM_SLUG=project.slug,
            GOLEM_JOB=str(job.id),
            GOLEM_PROGRESS=str(self.progress_path(job)),
            # golem's own jobs (its triage) file no reports about golem: they'd be about themselves.
            GOLEM_REPORTS="" if project.slug == INTERNAL else str(self.reports_path(job)),
            # golem's memory (memory.py, cli.py): where each tier's memories are, and where `golem
            # memory` notes what the run opened and flagged (nowhere for golem's own jobs).
            GOLEM_MEMORY_PROJECT=str(folders["project"]),
            GOLEM_MEMORY_GOLEM=str(folders["golem"]),
            GOLEM_MEMORY_LOG="" if project.slug == INTERNAL else str(self.memory_log(job)),
            GOLEM_MEMORY_RETIRED=str(self.memory_retired(job)),
            GOLEM_URL=self.settings.project_url(project.slug),
            GOLEM_WIDGET=f"{self.settings.url('golem')}/widget.js",  # every page of the app loads it (skills/new-repo.md)
            # The project's kit for `golem kit` (cli.py, kits.py): "" until chosen; where its pick goes on Auto.
            GOLEM_KITS=os.pathsep.join(str(f) for f in kits.folders()),
            GOLEM_KIT=self.on_kit(job, project).kit,
            GOLEM_KIT_VERSION=self.on_kit(job, project).kit_version,
            GOLEM_KIT_CHOICE=str(self.kit_choice(job)),
            GOLEM_KIT_SWITCH="1" if job.workflow == SWITCH else "",  # `golem kit choose` may choose a project's next kit
            GITHUB_ORG=self.settings.org,
            GOLEM_PLATFORM=self.settings.platform,
            DEPLOYER_URL=self.settings.deployer_url,
            GOLEM_SLOT=str(slot),
            GOLEM_PORT=str(PORTS + PORTS_PER_SLOT * slot),
            GOLEM_TMP=tmp,
            TMPDIR=tmp,
            # golem's memory cap is shared by golem, every worker beside this one and all they run
            # (prompts/step.md), so test runners that read it run lighter: a kit's bin/test, pytest-xdist.
            GOLEM_MEMORY_CAP=str(config.memory_cap() or ""),
            GOLEM_WORKERS=str(self.workers),
            PYTEST_WORKERS="2",
            # Nothing in the background: a command it moved there (Claude Code does, past its
            # timeout) had the worker polling it, and kept the run going after its verdict. A long
            # command (a whole test suite) gets five minutes to finish instead, ten if it asks.
            CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1",
            BASH_DEFAULT_TIMEOUT_MS="300000",
            BASH_MAX_TIMEOUT_MS="600000",
        )
        if project.vacuum:  # a Claude Code of the job's own, as freshly installed: it signs in with the token in the environment
            own = self.settings.job_claude(job.id)
            own.mkdir(parents=True, exist_ok=True)
            env["CLAUDE_CONFIG_DIR"] = str(own)
        if self.tokens is not None:  # where its gh finds its sign-in (give_github)
            env["GH_CONFIG_DIR"] = str(self.github_dir(job))
        return env

    def github_dir(self, job: Job) -> Path:
        """A job's runs' GH_CONFIG_DIR: in its scratch directory, so it goes when that does (tidy)."""
        return self.settings.job_tmp(job.id) / "gh"

    async def give_github(self, project: Project, job: Job) -> None:
        """What a run of the job reads GitHub with: a token for its project's repo alone that can
        only read (golem pushes, opens PRs and merges itself), in the file its gh signs in from.
        Never in its environment: a run outlasts a token, and the file can be written again
        (keep_github). With no App connected it's the token variable, as runs always had. golem's
        own jobs have no repo, and get none. DeployerError if the deployer can't give one."""
        if self.tokens is None:
            return
        token = "" if project.slug == INTERNAL else await self.tokens.get(project.slug, "read", RUN_LEFT)
        await asyncio.to_thread(write_hosts, self.github_dir(job), token)

    async def keep_github(self, project: Project, job: Job) -> None:
        """While a run goes on, its token written again before the one it has runs out; a writing
        that fails is tried again in a minute, while the old one still has its five to go."""
        if self.tokens is None:
            return
        wait = REWRITE_EVERY
        while True:
            await asyncio.sleep(wait)
            try:
                await self.give_github(project, job)
                wait = REWRITE_EVERY
            except DeployerError as e:
                log.warning("job %s: its run's GitHub token wasn't renewed: %s", job.id, e)
                wait = GITHUB_RETRY

    async def tidy(self) -> None:
        """Remove the scratch directories and trees of jobs that are over. Best effort. What to keep
        is read before anything is awaited, so a tree made meanwhile is never among what goes."""
        keep = self.store.active_job_ids() | set(self.running)
        ids = {p: p.name.removeprefix("job-") for p in self.settings.tmp_dir.glob("job-*")}
        ids |= {p: p.name.removeprefix("claude-") for p in self.settings.tmp_dir.glob("claude-*")}  # a job in a vacuum's Claude Code
        scratch = [p for p, n in ids.items() if n.isdigit() and int(n) not in keep]
        try:
            await self.workspace.prune_trees(keep)  # lists the trees before it awaits anything
        except WorkspaceError as e:
            log.warning("tidying job trees: %s", e)
        for path in scratch:
            await asyncio.to_thread(shutil.rmtree, path, True)

    async def say(self, project: Project, text: str, notice: bool = False, job: Job | int | None = None, step: int | None = None) -> None:
        """Something for the Architect about a project: about a job (and a step) if given, else the job
        and step this worker slot is on (DOING), so it's that job's activity."""
        doing_job, doing_step = DOING.get()
        job_id = (job.id if isinstance(job, Job) else job) if job is not None else doing_job
        step_id = step if step is not None else (doing_step if job_id == doing_job else None)
        channel = STATUS if project.slug == INTERNAL else project.slug  # golem's own jobs: golem's news, on Now
        await self.chat.send(channel, text, notice=notice, job=job_id, step=step_id)

    async def send_image(self, project: Project, path: Path, caption: str = "") -> None:
        """A picture for the Architect, about the job and step this worker slot is on."""
        job_id, step_id = DOING.get()
        await self.chat.send_image(project.slug, path, caption, job=job_id, step=step_id)

    async def status(self, text: str, notice: bool = False) -> None:
        await self.chat.send(STATUS, text, notice=notice)


def _glance(log_path: Path) -> str:
    """Where a run's time went and what went wrong (glance.py), from its log, secrets taken out:
    it's shown on golem's pages. Only a record: "" if the log can't be read."""
    try:
        return glance.of(Tail(log_path).events(), lambda text: reports.redact(text, os.environ)).to_json()
    except Exception as e:  # a log it can't make sense of must never stop the run ending
        log.warning("glance of %s: %r", log_path, e)
        return ""


def _safe(name: str) -> str:
    """A block's name as part of a file name."""
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in name)[:40] or "script"


def _since_last(steps: list[Step], step: Step, kind: str) -> list[Step]:
    """The agent steps done since the last `kind` step before `step`."""
    work = []
    for s in steps:
        if s.position >= step.position:
            break
        if s.kind == kind and s.state == "done":
            work = []
        elif s.kind == "agent" and s.state == "done":
            work.append(s)
    return work


def _unmerged_pr(steps: list[Step], step: Step) -> int | None:
    """The PR the job's last PR step before `step` opened, unless a merge was done since: the one
    a merge step is merging."""
    number = None
    for s in steps:
        if s.position >= step.position:
            break
        if s.kind == "pr" and s.state == "done" and s.links.get("pr"):
            tail = s.links["pr"].rstrip("/").rsplit("/", 1)[-1]
            number = int(tail) if tail.isdigit() else None
        elif s.kind == "merge" and s.state == "done":
            number = None
    return number


def _first_line(text: str, limit: int = 80) -> str:
    line = text.strip().splitlines()[0] if text.strip() else ""
    return line if len(line) <= limit else line[: limit - 1] + "…"


def _new_lines(path: Path, offset: int) -> tuple[list[str], int]:
    """Whole lines added to the file since `offset`, and the offset after them."""
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            data = f.read()
    except FileNotFoundError:
        return [], offset
    complete = data[: data.rfind(b"\n") + 1]
    lines = [line.strip() for line in complete.decode(errors="replace").splitlines()]
    return [line for line in lines if line], offset + len(complete)


def _join(message: str, link: str) -> str:
    return f"{message}\n{link}" if link else message


def _also(message: str, more: str) -> str:
    """A message with another sentence after it, if there's one."""
    return f"{message}{'' if message.endswith('.') else '.'} {more}" if more else message
