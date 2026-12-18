"""What the Architect starts from the web app (web.py): projects, jobs, and the few changes to a project
that need more than its settings.

- A new project, from the New project form: the Architect names it and says what it's for, which
  workflow and mode it starts with, and its tag; golem only writes its summary and its first
  job's title (intake.summarize), and the job starts straight away.
- Adopting a repo in the org that golem didn't make, from the same page: the quick checks
  answer at once (adopt.py); then it's a project like any other, its job checking it over.
- A request on a project's page: always a job of its own, queued behind any change under way
  (turns.py). The request call titles it and, unless the Architect picked them, says which workflow it's
  for (a change, options first, a design pass, only an answer…). A change they ask to compare
  with another mode is a trial: two jobs, one in each mode (trials.py).
- Moving a project to a new address, and deleting one.

One at a time, so two can't both take the same address.
"""

from __future__ import annotations

import asyncio
import logging

from . import adopt, attachments, intake, kits, modes, options, plan, pointing, teardown, trials
from .config import Settings
from .deployer_client import Deployer, DeployerError
from .harness import Harness, model_env
from .prompts import Prompts
from .scheduler import WORKER_ENV_DENY, Scheduler
from .store import Job, Project, Store
from .talk import Talk
from .workflows import Builtin
from .workspace import About, Workspace, WorkspaceError

log = logging.getLogger(__name__)

QUESTION_PRIORITY = 1000  # questions go ahead of other work: an answer shouldn't wait behind a build


class Bot:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        chat: Talk,
        scheduler: Scheduler,
        harness: Harness,
        workspace: Workspace,
        prompts: Prompts,
        deployer: Deployer,
    ):
        self.settings = settings
        self.store = store
        self.chat = chat
        self.scheduler = scheduler
        self.harness = harness
        self.workspace = workspace
        self.prompts = prompts
        self.deployer = deployer
        self.library = scheduler.library
        self.lock = asyncio.Lock()

    # --- new projects ---------------------------------------------------------

    async def new_project(self, name: str, idea: str, *, slug: str, workflow: str = "", mode: str | None = None, tag: str = "",
                          vacuum: bool = False, kit: str = "", files: attachments.Staged | None = None) -> Job:  # fmt: skip
        """A project as the Architect named it on the New project form, and its first job, which starts
        straight away: the form already said all a minute's grace was for. `workflow`: one for new
        projects by key, else the fallback; `mode` one of golem's (modes.py), or "" for golem's default. The
        project's own default mode stays unset: only the Architect sets that, in its settings. `kit`: one
        of golem's (kits.py), or "" for Auto, which the plan step chooses. `files`: what the Architect attached to
        the idea (attachments.stage), for its first job. Raises ValueError if the address
        can't be had (web.py checks first, and says why)."""
        async with self.lock:
            if not intake.valid_slug(slug) or await self.slug_taken(slug):
                raise ValueError(f"{slug} can't be had.")
            wf = self.library.get(workflow)
            if wf is None or wf.start != "new":
                wf = self.library.fallback("new")
            about = await self.summarize(name, idea)
            project = self.store.add_project(slug, name.strip()[:60], about.summary, mode="", kit=kit)
            if tag and (found := self.store.tag(tag)):
                project = self.store.update_project(slug, tag=found.name)
            if vacuum:  # golem's memory of its own, from nothing (Settings.memory; Settings.lessons from before)
                project = self.store.update_project(slug, vacuum=1)
                own = self.settings.lessons(slug)
                own.parent.mkdir(parents=True, exist_ok=True)
                own.write_text("")
                self.settings.memory(slug).mkdir(parents=True, exist_ok=True)
            title = about.title or project.name  # without a model: what the Architect called it, not their first line cut short
            job = self.start_job(project, wf, plan.mode_for(project, mode or ""), idea.strip(), title, kind="new", files=files)
            await self.chat.heard(slug, idea.strip(), job=job.id)
            return job

    async def summarize(self, name: str, idea: str) -> intake.Summary:
        if self.settings.harness == "fake":
            return intake.Summary(intake.idea_summary(idea), "")
        return await intake.summarize(
            self.harness,
            self.prompts.dir / "summary.md",
            name,
            idea,
            cwd=self.settings.state_dir / "triage",
            log_path=self.settings.state_dir / "triage" / "summary.jsonl.gz",
            env=model_env(WORKER_ENV_DENY),
        )

    async def slug_taken(self, slug: str) -> bool:
        return self.store.project(slug) is not None or await self.workspace.repo_exists(slug)

    # --- adopting a repo golem didn't make (adopt.py) ---------------------------

    async def adopt(self, repo: str, words: str = "", *, name: str = "", mode: str | None = None, tag: str = "") -> tuple[Job | None, str]:
        """A repo in the org golem didn't make, taken on: the quick checks answer at once (a
        refusal says what's in the way, and nothing's made); then it's a project like a new one,
        its job checking it over (vet), tidying what's missing and deploying it. `name` "" names
        it from its README; what the Architect says it is (`words`) wins over its README for the summary."""
        slug, words = repo.strip().lower(), words.strip()
        async with self.lock:
            if existing := self.store.project(slug):
                return None, f"{existing.name} ({slug}) is already one of golem's projects."
            about = await self.workspace.about(slug) if intake.valid_slug(slug) else None
            if blocked := adopt.preflight(slug, about, False, self.settings.org):
                return None, adopt.refusal(slug, blocked)
            brief = await self.adopt_brief(slug, words, about)
            # Kit-less: a repo golem didn't make is built its own way (a switch-kits job can move it onto one).
            project = self.store.add_project(slug, (name.strip() or brief.name)[:60], brief.summary, mode="", kit=kits.NONE)
            if tag and (found := self.store.tag(tag)):
                project = self.store.update_project(slug, tag=found.name)
            wf = self.builtin("adopt", "adopt")
            job = self.start_job(project, wf, plan.mode_for(project, mode or ""), words or plan.adopting(slug), brief.title, kind="adopt")
            if words:
                await self.chat.heard(slug, words, job=job.id)
            return job, f"Adopting {project.name}: first golem checks it over."

    async def adopt_brief(self, slug: str, words: str, about: About) -> intake.Brief:
        if self.settings.harness == "fake":
            return intake.adopt_fallback(slug, words, about)
        return await intake.adopt_triage(
            self.harness,
            self.prompts.dir / "adopt.md",
            slug,
            words,
            about,
            cwd=self.settings.state_dir / "triage",
            log_path=self.settings.state_dir / "triage" / "adopt.jsonl.gz",
            env=model_env(WORKER_ENV_DENY),
            tags=[t.name for t in self.store.tags()],
        )

    # --- workflows (workflows.py) -------------------------------------------------

    def kinds(self) -> list[options.Kind]:
        """The workflows a project's request can be for: changes, and those that only look."""
        return [options.Kind(w.key, w.start == "look", w.ingest, w.asks_you) for w in self.library.choices(("change", "look"))]

    def builtin(self, key: str, start: str) -> Builtin | None:
        """One of golem's own workflows by key, if it's there, else the start type's fallback."""
        wf = self.library.get(key)
        return wf if wf and wf.start == start else self.library.fallback(start)

    def start_job(self, project: Project, wf: Builtin, mode: str, request: str, title: str = "", priority: int = 0, kind: str = "",
                  release: str = "", pointed: str = "", asked_by: str = "", held: bool = False,
                  files: attachments.Staged | None = None) -> Job:  # fmt: skip
        """A job for a request, running a workflow in a mode; a change staged or straight to live as `release` says, or its
        project's way (staged.py). `pointed`: asked from golem's widget, the page and what was pointed at (pointing.py).
        `asked_by`: the agent key that asked (agents.py); `held`, it waits for the Architect's OK before it starts.
        `files`: what the Architect attached to the request (attachments.py), the job's own copy taken here."""
        kind = kind or {"new": "new", "adopt": "adopt"}.get(wf.start, "change")
        job = self.store.add_job(project.slug, kind, request, wf.key, priority=priority, title=title, start=wf.start, release=release)
        hold = {"state": "waiting", "held": 1} if held else {}  # before the scheduler's next look, so it never starts it
        kept = attachments.claim(files, attachments.folder(self.settings.job_logs(job.id)))  # before it can start, too
        job = self.store.update_job(job.id, workflow=wf.key, mode=mode, pointed=pointed, asked_by=asked_by, files=kept, **hold)
        self.scheduler.wake()
        return job

    # --- requests on a project's page -------------------------------------------

    async def ask(self, project: Project, text: str, **how) -> Job:
        """The first job a request on a project's page starts (ask_jobs)."""
        return (await self.ask_jobs(project, text, **how))[0]

    async def ask_jobs(self, project: Project, text: str, *, workflow: str = "", mode: str | None = None, compare: str = "", release: str = "",
                       pointed: str = "", asked_by: str = "", held: bool = False, files: attachments.Staged | None = None) -> list[Job]:  # fmt: skip
        """What the Architect asked for on a project's page, or from golem's widget on its site: always a
        job of its own, queued behind any change under way (turns.behind). The request call titles it
        and, unless they picked them, says which workflow it's for. A message with asks of several
        kinds (a question beside a change, options beside a change) is a job for each, with its own
        part of their words, started in golem's order (options.Kind.rank: a question, then what
        waits on their pick, then the rest), so a change waits behind the pick on a project that
        takes one at a time; only when they left the workflow on Auto, and never a trial or an
        agent session's. Every job it started, in that order (a trial's: its arms). `mode` None for the project's
        default, "" for none. A change to `compare` with another mode is a trial (start_trial): its
        first arm's job. A question has nothing to compare. `release`: a change staged, or straight to
        live; "" for the project's way. `pointed`: from the widget, the page it was asked on and what
        they pointed at there (pointing.py), for the request call and the job's agents. `asked_by`: an agent
        session's, the key it used (mcp.py); `held`, the job waits on Now for the Architect's OK (agents.held).
        `files`: what they attached to it (attachments.stage), for the request call by name and each job's agents.
        Agents don't run trials."""
        fallback = self.library.fallback("change")
        asked = await options.read_request(self.harness, self.settings, text, self.kinds(), fallback.key if fallback else "",
                                           pointing.aside(pointed) + attachments.aside(files.files if files else []))  # fmt: skip
        chosen = self.library.get(workflow)
        if chosen is not None and chosen.start not in ("change", "look"):
            chosen = None
        if chosen or compare or asked_by or len(asked) == 1:  # one job, of all their words
            first = next((a for a in asked if chosen and a.workflow == chosen.key), asked[0])
            asked = [options.Request((chosen or self.library.get(first.workflow) or fallback).key, first.title)]
        mode = plan.mode_for(project) if mode is None else plan.mode_for(None, mode)
        split = len(asked) > 1
        async with self.lock:
            picked = self.library.get(asked[0].workflow) or fallback
            if compare in modes.load() and picked.start == "change" and not asked_by:
                jobs = self.start_trial(project, picked, mode, compare, text, asked[0].title, files)
                said = [text] * len(jobs)
            else:  # a message of several kinds of ask: a job each, in golem's order (options.Kind.rank)
                jobs, said = [], []
                for a in asked:
                    wf = self.library.get(a.workflow) or fallback
                    look = wf.start == "look"
                    words = a.words if split else text  # only its own part: its workers never see the rest
                    jobs.append(self.start_job(project, wf, mode, words, a.title, priority=QUESTION_PRIORITY if look else 0,
                                               release="" if look else release, pointed=pointed, asked_by=asked_by, held=held, files=files))  # fmt: skip
                    said.append(words)
        for job, words in zip(jobs, said):  # each job's activity starts with what the Architect said
            await self.chat.heard(project.slug, words, job=job.id)
        if split:  # and says where the rest of it went
            for job in jobs:
                others = " and ".join(f"job {o.id} ({plan.title(o)})" for o in jobs if o.id != job.id)
                await self.chat.send(project.slug, f"Your message asked for more than one kind of thing: the rest of it is {others}.",
                                     notice=True, job=job.id)  # fmt: skip
        if held:  # pushed to their devices: it's theirs to start
            await self.chat.send(project.slug, f"An agent session asked for this with the {asked_by} key. Start it, or turn it down.", job=jobs[0].id)
        return jobs

    def start_trial(self, project: Project, wf: Builtin, mode: str, other: str, request: str, title: str = "",
                    files: attachments.Staged | None = None) -> list[Job]:  # fmt: skip
        """A request run two ways (trials.py): a job for each arm, A in `mode` (settled now, so
        each arm says what it runs in from the start) and B in `other`. Each has its own copy of the files."""
        first = modes.chosen(mode, project.mode, self.store.get("default_mode") or "").key
        trial = self.store.add_trial(project.slug, request, title)
        jobs = []
        for arm, key in zip(trials.ARMS, (first, other)):
            job = self.store.add_job(project.slug, "change", request, wf.key, title=title, start=wf.start)
            kept = attachments.claim(files, attachments.folder(self.settings.job_logs(job.id)))
            jobs.append(self.store.update_job(job.id, workflow=wf.key, mode=key, trial=trial.id, arm=arm, files=kept))
        self.scheduler.wake()
        return jobs

    # --- a project's address, and deleting it -----------------------------------

    async def move(self, project: Project, new: str) -> str:
        """A new slug means a new address and a new repo: golem moves the code, a job fixes the references."""
        old, new = project.slug, new.strip().lower()
        if new == old:
            return f"{project.name} is already at {old}."
        if not intake.valid_slug(new):
            return f"{new} won't work as an address: 2 to 31 lowercase letters, digits and hyphens, not reserved."
        if await self.slug_taken(new):
            return f"{new} is taken (by a project or an existing repo)."
        job = self.store.active_job(old)
        if any(j.slug == old for j in self.scheduler.running_jobs()) or (job and job.state == "running"):
            return "A step is running. Try again when it finishes, or pause the project first."
        try:
            await self.workspace.move_repo(old, new, project.summary)
        except WorkspaceError as e:
            return f"Couldn't move the repo: {e}"
        await self.deployer.stop(old)
        project = self.store.move_project(old, new)
        if (lessons := self.settings.lessons(old)).exists():  # a project in a vacuum's own lessons go with it
            lessons.rename(self.settings.lessons(new))
        if (own := self.settings.memory(old)).exists():  # and its own memories
            own.rename(self.settings.memory(new))
        url, repo = self.settings.project_url(new), self.settings.repo_url(new)

        request = (
            f"This project moved from `{old}` to `{new}`. The code is now in {repo} (pushed by golem, with "
            f"the full history) and it will live at {url}. Update every reference to the old slug (the image "
            f"in deploy/compose.yml, README, AGENTS.md, docs, code), wait for CI on main, deploy, and check "
            f"the new URL works. The old site has been stopped."
        )
        if job:
            self.store.add_note(job.id, request)
            follow = "The current job will update the references and redeploy."
        else:
            self.start_job(project, self.library.fallback("change"), plan.mode_for(project), request,
                           f"Move to {new}")  # fmt: skip
            follow = "A job is updating the references and will redeploy."
        return (
            f"Moved {project.name} to {new}: {repo}, soon live at {url}. {follow} "
            f"The old repo {self.settings.repo_url(old)} is still there; delete it on GitHub when you like "
            "(golem holds nothing that can)."
        )

    async def delete(self, project: Project) -> str:
        """All of a project but its repo (web.py has the Architect type its slug to confirm)."""
        await self.scheduler.drop_project(project.slug)
        try:
            await teardown.delete_project(project, self.settings, self.store, self.workspace, self.deployer)
        except (DeployerError, WorkspaceError) as e:
            return f"Couldn't delete all of {project.name}: {e}. Its jobs are stopped; delete it again to try again."
        return (
            f"Deleted {project.name}: its site and data, checkout, jobs, logs and history are gone. "
            f"Delete the repo yourself on GitHub (Settings, at the bottom): {self.settings.repo_url(project.slug)}/settings"
        )
