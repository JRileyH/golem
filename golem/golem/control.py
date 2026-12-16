"""What the Architect can change from the web app, with the rules that keep a job sound.

- Skip an upcoming step its workflow marks optional (a review, docs, the MVP check-in,
  picking between options), or undo that while nothing after it has started. The work itself and golem's
  push-to-deploy steps can't be skipped, so a job still always ends deployed.
- Move a job to the front or the back of the queue. It takes the worker at the next
  step boundary: a running step isn't interrupted.
- Pause and resume a project, or all work; stop a job.
- Choose the model and effort: for an agent step that hasn't started, for a project, or
  as the default for a kind of step (all docs steps, say). The most specific wins
  (plan.engine).
- Send a job a note, as if said in its conversation: feedback for the next agent step, or the
  answer to a question, a check-in or some options (a pick), which picks the job back up. Or give one upcoming
  agent step some context, which only that step gets.
- Give a project a tag, or none; add, rename, recolor and delete the tags themselves.
- Say how often golem looks for improvements to propose for a project, and give each
  proposal a thumbs up (it becomes a change job) or down, with why (proposals.py).
- Check for a new version of golem, upgrade to it (once the running step is done), and
  turn upgrading automatically on or off (upgrade.py).
- Turn golem's triage of the reports about itself on or off, and take each fix it proposes
  to golem (a prompt for the Architect to paste into a session in golem's repo) or turn it down, with
  why (triage.py). Or clear all the reports and triage at once, once they're out of date.
- Ask for a report on a step that was stopped or failed, saying what they saw: a small agent
  writes it from the step's logs, for triage (stepreport.py).

Each change to a project is posted in its conversation, so it stays the record of the job.
"""

from __future__ import annotations

import asyncio

import re
from dataclasses import replace

from . import agents, inbox, insights, kits, modes, options, plan, pointing, shipments, staged, stepreport, triage, upkeep
from .proposals import LENSES, WAITING, kinds
from .scheduler import Outcome, Scheduler
from .deployer_client import KEEP_MAX, KEEP_MIN
from .store import ACTIVE, CHANGES_AT_ONCE, EFFORTS, EVERY, INTERNAL, MAX_WORKERS, MODELS, TRIAGE, UPKEEPS, Job, Project, Step, Store, Tag

SKIPPED = "Skipped."  # a step the Architect skipped: its summary
OLD_SKIPPED = "Skipped from the status page."  # the same, before 2026-11-29
RESUMED = "the Architect stopped the job part way through this step, then resumed it."  # a resumed step's earlier attempt (prompts.step)
TAG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ]{0,19}")


def resumable(job: Job) -> bool:
    """Whether a job can be resumed (Control.resume): stopped, and not a trial's arm or a staged
    change, which have moved on without it."""
    return job.state == "killed" and not job.trial and not job.staged


class ControlError(Exception):
    """A change that isn't allowed, with a reason to show."""


class Control:
    def __init__(self, store: Store, scheduler: Scheduler):
        self.store = store
        self.scheduler = scheduler

    def _job(self, job_id: int) -> tuple[Job, Project]:
        job = self.store.job(job_id)
        if job is None or job.state not in ACTIVE:
            raise ControlError("That job has finished.")
        return job, self.store.project(job.slug)

    def _project(self, slug: str) -> Project:
        project = self.store.project(slug) if slug != INTERNAL else None  # golem's own isn't the Architect's to change
        if project is None:
            raise ControlError(f"No project called {slug}.")
        return project

    def step(self, job: Job, step_id: int, position: int = 0) -> Step:
        """A job's step by id, or by position: one still to come isn't written yet (id 0), so it's
        known by where it is on the job's way through its workflow (plan.planned)."""
        if not step_id and position:
            step = next((s for s in plan.planned(self.scheduler.settings, self.store, job) if s.position == position), None)
        else:
            step = self.store.step(step_id) if step_id else None
        if step is None or step.job_id != job.id:
            raise ControlError("No such step.")
        return step

    def _block_settings(self, job: Job, step: Step, **changes: object) -> None:
        """The Architect's settings for a block of the job's workflow still to come: kept with the job, and
        given to its step when it's written (engine.advance). None unsets one."""
        vars = plan.vars_of(job)
        mine = {**vars["nodes"].get(step.node_id, {}), **changes}
        vars["nodes"][step.node_id] = {k: v for k, v in mine.items() if v not in (None, "", False)}
        self.store.update_job(job.id, vars=vars)

    def configurable(self, job: Job, step: Step) -> bool:
        """Whether a step's model, effort and context can still change: an agent step not yet started."""
        return job.state in ACTIVE and step.kind == "agent" and step.state == "pending" and step.started_at is None

    def skippable(self, job: Job, step: Step) -> bool:
        """Whether an upcoming step can be skipped: optional, and not under way. One waiting on the
        Architect isn't skipped but answered: approving it is their answer (approve)."""
        if step.job_id != job.id or not step.optional or job.state not in ACTIVE:
            return False
        return step.state == "pending" and step.started_at is None

    def approvable(self, job: Job, step: Step) -> bool:
        """Whether a step is waiting on the Architect for something they can approve as it is: a
        check-in (it looks good), or a pick (go with golem's, or leave it to golem)."""
        return step.job_id == job.id and job.state in ACTIVE and step.kind in ("checkin", "choose") and step.state == "waiting"

    async def approve(self, job_id: int, step_id: int) -> str:
        """The Architect's answer to a check-in or a pick, with nothing to add: it looks good, or go with
        golem's pick. Their answer, not a skip: the step is done, and says they approved it."""
        job, project = self._job(job_id)
        step = self.step(job, step_id)
        if not self.approvable(job, step):
            raise ControlError("That isn't waiting on you any more.")
        if step.kind == "checkin":
            summary, said = "Approved.", "Approved: it looks good."
        else:
            design = options.design_of(options.shown(self.store.steps(job.id), step)[0])
            if design and design.recommendation:
                summary = said = f"You went with golem's pick: {design.recommendation.rstrip('.')}."
            else:
                summary = said = "You left the pick to golem: the next step picks the strongest option."
        await self.scheduler.settle(self.store.job(job.id), project, step, Outcome("done", summary))
        self.scheduler.wake()
        await self.scheduler.say(project, said, notice=True, job=job, step=step.id)
        return summary

    def restorable(self, job: Job, step: Step) -> bool:
        """Whether a skip can be undone: one still to come, or one nothing after has started."""
        if step.job_id != job.id or step.state != "skipped" or step.summary not in (SKIPPED, OLD_SKIPPED) or job.state not in ACTIVE:
            return False
        if not step.id:
            return bool(plan.vars_of(job)["nodes"].get(step.node_id, {}).get("skip"))
        later = [s for s in self.store.steps(job.id) if s.position > step.position]
        return all(s.state in ("pending", "skipped", "done") and s.started_at is None for s in later)

    async def skip(self, job_id: int, step_id: int, position: int = 0) -> str:
        job, project = self._job(job_id)
        step = self.step(job, step_id, position)
        if not self.skippable(job, step):
            raise ControlError("That step can't be skipped: only optional steps that haven't started can.")
        if not step.id:  # still to come: it'll be passed over when the job gets there
            self._block_settings(job, step, skip=True)
        else:
            await self.scheduler.skip_now(job, step, SKIPPED)
        self.scheduler.wake()
        design = options.design_of(options.shown(self.store.steps(job.id), step)[0]) if step.kind == "choose" else None
        what = {
            "checkin": "your check-in (carrying on without asking you)",
            "choose": f"your pick (going with mine: {design.recommendation.rstrip('.')})"
            if design and design.recommendation
            else "your pick (the next step picks the strongest option)",
        }.get(step.kind, step.name)
        await self.scheduler.say(project, f"Skipped {what}.", notice=True, job=job, step=step.id or None)
        return f"Skipped {plan.label(step)}."

    async def restore(self, job_id: int, step_id: int, position: int = 0) -> str:
        job, project = self._job(job_id)
        step = self.step(job, step_id, position)
        if not self.restorable(job, step):
            raise ControlError("That skip can't be undone any more: the steps after it have started.")
        if not step.id:
            self._block_settings(job, step, skip=None)
        else:  # what walking on from it wrote goes, and it's the job's next step again
            self.store.drop_steps_after(job.id, step.position)
            step = self.store.update_step(step.id, state="pending", summary=None, port="", ended_at=None)
            if job.state == "done":
                self.store.update_job(job.id, state="queued")
        await self.scheduler.say(project, f"Put {plan.label(step)} back in.", notice=True, job=job, step=step.id or None)
        return f"Put {plan.label(step)} back."

    async def move(self, job_id: int, where: str) -> str:
        job, project = self._job(job_id)
        others = [j.priority for j in self.store.jobs(ACTIVE) if j.id != job.id]
        if where == "first":
            priority = max(others, default=job.priority) + 1
        elif where == "last":
            priority = min(others, default=job.priority) - 1
        else:
            raise ControlError("Move it first or last.")
        self.store.update_job(job.id, priority=priority)
        self.scheduler.wake()
        return f"{project.name} goes {where} in the queue, from the next step."

    async def pause(self, slug: str, paused: bool) -> str:
        project = self._project(slug)
        self.store.set_paused(slug, paused)
        self.scheduler.wake()
        word = "Paused" if paused else "Resumed"
        return f"{word} {project.name}."

    def pause_all(self, paused: bool) -> str:
        self.scheduler.set_paused(paused)
        return "Paused all work: a running step finishes first." if paused else "Resumed all work."

    def workers(self, value: str) -> str:
        """How many steps may run at once, across projects. Fewer than are running: those finish first."""
        if not value.isdigit() or not 1 <= int(value) <= MAX_WORKERS:
            raise ControlError(f"Pick 1 to {MAX_WORKERS} workers.")
        self.store.put("workers", str(int(value)))
        self.scheduler.wake()
        running = len(self.scheduler.running)
        if int(value) < running:
            return f"Up to {value} at once: the {running} steps running now finish first."
        return "One step at a time." if value == "1" else f"Up to {value} steps at once, across projects."

    async def images_keep(self, value: str) -> str:
        """How many of each project's releases have their images kept on the box. The deployer
        holds the number, and takes it only from golem (the admin secret)."""
        if not value.isdigit() or not KEEP_MIN <= int(value) <= KEEP_MAX:
            raise ControlError(f"Pick {KEEP_MIN} to {KEEP_MAX} images.")
        keep = (await self.scheduler.deployer.images_keep(int(value)))["keep"]
        if keep == 1:
            return "Each project keeps only its live release's image, from its next deploy."
        return f"Each project keeps the images of its latest {keep} releases, from its next deploy."

    async def kill(self, job_id: int) -> str:
        job, project = self._job(job_id)
        riding = shipments.rides(self.store, job)
        self.scheduler.kill(job.id)
        note = ""
        if riding is not None and shipments.gathered(self.store, riding):  # merged into the carrier's branch already
            note = f" Its work was already merged in to ship with job {riding.carrier}'s, so it still goes out with it."
        await self.scheduler.say(project, f"Stopped job {job.id}.{note}", notice=True, job=job)
        return f"Stopped job {job.id}.{note}"

    async def setting(self, slug: str, name: str, value: str) -> str:
        """A project's tag, "" for none; its default mode (modes.py), "" for golem's; how often golem looks for improvements to propose, ""
        for never; how many proposals may await the Architect before it stops; or how many changes may be
        under way at once (turns.py). The page's flash says what changed."""
        project = self._project(slug)
        if name == "mode":  # what its requests run in unless they ask for another: only the Architect sets it
            found = modes.load()
            if value and value not in found:
                raise ControlError(f"There's no mode called {value}.")
            self.store.update_project(slug, mode=value)
            said = f"{project.name}: requests run in {found[value].name + ' mode' if value else 'golem’s default mode'} unless they ask for another"
            job = self.store.active_job(slug, questions=False)
            if job and not job.graph and not self.store.steps(job.id):  # not started: it runs in that mode too
                self.store.update_job(job.id, mode=value)
                said += f"; job {job.id}, not started yet, too"
            return said + "."
        if name == "parallel_jobs":
            if not value.isdigit() or int(value) not in CHANGES_AT_ONCE:
                raise ControlError(f"Pick {CHANGES_AT_ONCE[0]} to {CHANGES_AT_ONCE[-1]} changes at once.")
            self.store.update_project(slug, parallel_jobs=int(value))
            said = "One change at a time" if value == "1" else f"Up to {value} changes at once, taking turns building and shipping together"
            if len(under_way := self.store.change_jobs(slug)) > int(value):
                said += f" (the {len(under_way)} under way carry on)"
            self.scheduler.wake()
            return f"{project.name}: {said[0].lower()}{said[1:]}."
        if name == "proposals_max":
            if not value.isdigit() or int(value or 0) not in WAITING:
                raise ControlError(f"Pick how many: {', '.join(map(str, WAITING))}.")
            self.store.update_project(slug, proposals_max=int(value))
            self.scheduler.wake()
            return f"{project.name}: up to {value} proposals waiting on you."
        if name == "proposals_mode":  # what its proposals run in, over its default mode
            found = modes.load()
            if value and value not in found:
                raise ControlError(f"There's no mode called {value}.")
            self.store.update_project(slug, proposals_mode=value)
            return f"{project.name}: proposals run in {found[value].name + ' mode' if value else 'its default mode'}."
        if name == "proposals":
            every = value or "off"
            if every not in EVERY:
                raise ControlError(f"Proposals can't be {value}.")
            self.store.update_project(slug, proposals=every)
            said = "No proposals now" if every == "off" else f"Proposals {every}, when there's nothing else to do"
            self.scheduler.wake()
            return f"{project.name}: {said.lower()}."
        if name == "yolo":  # its changes straight to live, or staged for the Architect to promote (staged.py)
            if value not in ("on", "off"):
                raise ControlError("YOLO is on or off.")
            self.store.update_project(slug, yolo=int(value == "on"))
            if value == "on":
                return f"{project.name}: YOLO, its changes go straight to the live site unless a request says to stage it."
            return f"{project.name}: its changes are staged, for you to promote from its Staged tab or golem's widget, unless a request says YOLO."
        if name == "widget":  # its pages load golem's widget, and golem's lint checks they do (lint.py)
            if value not in ("on", "off"):
                raise ControlError("golem's widget is on or off.")
            self.store.update_project(slug, widget=int(value == "on"))
            if value == "on":
                return f"{project.name}: every page loads golem's widget, and golem's lint checks it before each push."
            return f"{project.name}: golem's widget is off, and golem's lint doesn't look for it."
        if name == "upkeep":  # when golem's upkeep keeps its memories true (upkeep.py)
            when = value or "off"
            if when not in UPKEEPS:
                raise ControlError(f"Upkeep can't be {value}.")
            self.store.update_project(slug, upkeep=when)
            self.scheduler.wake()
            at = self.store.get("upkeep_at") or upkeep.AT
            said = {"off": "no upkeep of its memories", "manual": "its memories are kept when you press Run now on its Memory tab",
                    "nightly": f"its memories are kept nightly at {at} UTC, once nothing's under way on it"}[when]  # fmt: skip
            return f"{project.name}: {said}."
        if name == "tag":
            tag = self._tag(value) if value else None
            self.store.update_project(slug, tag=tag.name if tag else "")
            return f"{project.name}: {tag.name if tag else 'no tag'}."
        raise ControlError(f"A project has no setting {name}: its default mode says how golem works on it.")

    async def upkeep_now(self, slug: str) -> str:
        """Run golem's upkeep of a project's memories as soon as nothing's under way on it (upkeep.py)."""
        project = self._project(slug)
        if project.upkeep == "off":
            raise ControlError(f"{project.name}'s upkeep is off: set it to Manual or Nightly first.")
        if self.store.ask_upkeep(slug) is None:
            return f"{project.name}: its upkeep is asked for already."
        self.scheduler.wake()
        return f"{project.name}: upkeep runs as soon as nothing's under way on it; what it does shows on its Memory tab."

    async def upkeep_at(self, value: str) -> str:
        """The time of night golem's upkeep runs for every project, UTC."""
        if not re.fullmatch(r"([01]\d|2[0-3]):00", value):
            raise ControlError("Pick an hour, 00:00 to 23:00 UTC.")
        self.store.put("upkeep_at", value)
        self.scheduler.wake()
        return f"Upkeep runs nightly at {value} UTC, for every project set to Nightly."

    async def memory_restore(self, slug: str, name: str) -> str:
        """Put a retired memory back: upkeep's next run takes it from git and pushes it to main."""
        project = self._project(slug)
        if project.upkeep == "off":
            raise ControlError(f"{project.name}'s upkeep is off, and it's upkeep that puts memories back: set it to Manual or Nightly first.")
        if not self.store.ask_restore(slug, "project", name):
            raise ControlError(f"{name} isn't one of {project.name}'s retired memories.")
        self.store.ask_upkeep(slug)
        self.scheduler.wake()
        return f"{project.name}: {name} goes back at upkeep's next run, as soon as nothing's under way on it."

    async def proposal_kind(self, slug: str, name: str, on: bool) -> str:
        """Turn one kind of proposal (a lens) on or off for the project. One stays on: "How often"
        is what turns proposals off."""
        project = self._project(slug)
        if not any(x.name == name for x in LENSES):
            raise ControlError(f"There's no kind of proposal called {name}.")
        off = {x.name for x in LENSES} - {x.name for x in kinds(project)}
        off = off - {name} if on else off | {name}
        if len(off) == len(LENSES):
            raise ControlError("Leave one kind on: to stop proposals, set How often to off.")
        self.store.update_project(slug, proposals_off=",".join(x.name for x in LENSES if x.name in off))
        said = f"Proposals can look at its {name} again" if on else f"No proposals about its {name} now"
        self.scheduler.wake()
        return f"{project.name}: {said[0].lower()}{said[1:]}."

    async def step_setting(self, job_id: int, step_id: int, position: int, name: str, value: str) -> str:
        """One upcoming agent step's model or effort; "" to go back to the defaults."""
        job, project = self._job(job_id)
        step = self.step(job, step_id, position)
        if not self.configurable(job, step):
            raise ControlError("Only agent steps that haven't started can change.")
        _check(name, value)
        if step.id:
            step = self.store.update_step(step.id, **{name: value or None})
        else:  # still to come: kept for its block, and given to it when it's written
            self._block_settings(job, step, **{name: value or None})
            step = replace(step, **{name: value or None})
        engine = plan.engine(self.scheduler.settings, self.store, project, step, plan.node(self.store.job(job.id), step), job)
        await self.scheduler.say(project, f"{step.name} will run on {engine}.", notice=True, job=job, step=step.id or None)
        return f"{step.name} will run on {engine}."

    def default_mode(self, value: str) -> str:
        """golem's default mode (modes.py): what a request runs in when neither it nor its project
        asks for another. "" for golem's own default."""
        found = modes.load()
        if value and value not in found:
            raise ControlError(f"There's no mode called {value}.")
        self.store.put("default_mode", value)
        mode = found[value or modes.DEFAULT]
        return f"Requests run in {mode.name} mode unless they or their project ask for another. From the next job."

    def _tag(self, name: str) -> Tag:
        tag = self.store.tag(name)
        if tag is None:
            raise ControlError(f"No tag called {name}.")
        return tag

    async def install_kit(self, url: str, tag: str) -> str:
        """A kit from a git repo at a tag, into golem's state folder (kits.install): checked as
        golem's own are, and replacing an installed one with the same key (its new version)."""
        into = self.scheduler.settings.installed_kits
        before = {k.key: k.version for k in kits.load().values() if k.source}
        try:
            kit = await asyncio.to_thread(kits.install, url, tag, into)
        except kits.KitError as e:
            raise ControlError(f"Not installed: {e}") from None
        again = f" (was {before[kit.key]})" if kit.key in before else ""
        return f"Installed {kit.name} ({kit.label}){again} from {url} at {tag}, commit {kit.source.get('commit', '')[:7]}."

    def remove_kit(self, key: str) -> str:
        kit = kits.load().get(key)
        if kit is None or not kit.source:
            raise ControlError(f"There's no installed kit called {key}: golem's own kits stay.")
        if on := [p.name for p in self.store.projects() if p.kit == key]:
            raise ControlError(f"{', '.join(on)} {'is' if len(on) == 1 else 'are'} built on {key}: switch {'it' if len(on) == 1 else 'them'} to another kit first.")
        kits.remove(key, self.scheduler.settings.installed_kits)
        return f"Removed the {kit.name} kit ({key})."

    def add_tag(self, name: str) -> str:
        name = _tag_name(name)
        if same := self.store.tag(name):
            raise ControlError(f"There's a {same.name} tag already.")
        self.store.add_tag(name)
        return f"Added the {name} tag. golem uses it from the next new idea."

    def rename(self, slug: str, name: str) -> str:
        """A project's name; its address stays (bot.move changes that)."""
        project = self._project(slug)
        name = " ".join(name.split())[:60]
        if not name:
            raise ControlError("Give it a name.")
        self.store.update_project(slug, name=name)
        return f"Renamed {project.name} to {name}. Its address stays {slug}."

    def rename_tag(self, name: str, new: str) -> str:
        tag, new = self._tag(name), _tag_name(new)
        same = self.store.tag(new)
        if same and same.name != tag.name:
            raise ControlError(f"There's a {same.name} tag already.")
        self.store.update_tag(tag.name, new_name=new)
        return f"{tag.name} is now {new}, on its projects too."

    def tag_color(self, name: str, value: str) -> str:
        tag = self._tag(name)
        if not value.isdigit() or not 1 <= int(value) <= 8:
            raise ControlError("Pick one of the colors.")
        self.store.update_tag(tag.name, color=int(value))
        return f"{tag.name} has its new color on the projects page."

    def delete_tag(self, name: str) -> str:
        tag = self._tag(name)
        n = self.store.tag_counts().get(tag.name, 0)
        self.store.delete_tag(tag.name)
        return f"Deleted the {tag.name} tag." + (f" {n} project{'s have' if n != 1 else ' has'} none now." if n else "")

    async def decide(self, proposal_id: int, accepted: bool, reason: str) -> str:
        """The Architect's thumbs up or down on a proposal, with why if they say. Up queues it as a change
        at once, like a request: behind the project's changes under way, if it allows no more beside them."""
        p = self.store.proposal(proposal_id)
        dropped = p is not None and p.slug == INTERNAL and p.state == "accepted" and p.stage == "" and not accepted  # taken, then not made
        if p is None or (p.state != "open" and not dropped):
            raise ControlError("That proposal has been decided already.")
        reason = " ".join(reason.split())[:1000]
        if dropped:
            self.store.decide_proposal(p.id, False, reason)
            self.store.decide_reports(p.id, "dismissed")
            return f"Not doing {triage.name(p)}, “{p.title}”." + (" golem's triage takes why into account next time." if reason else "")
        if p.slug == INTERNAL:  # a fix to golem itself (triage.py): the Architect makes it, so nothing's built
            p = self.store.decide_proposal(p.id, accepted, reason)
            self.store.decide_reports(p.id, "accepted" if accepted else "dismissed")
            if accepted:
                return f"Took “{p.title}”: paste its prompt into a Claude Code session in golem's repo."
            return f"Turned down “{p.title}”." + (" golem's triage takes why into account next time." if reason else "")
        p = self.store.decide_proposal(p.id, accepted, reason)
        self._project(p.slug)
        await self.scheduler.record_decision(p)
        if not accepted:
            return f"Turned down “{p.title}”. golem takes that into account next time."
        await self.scheduler.build_accepted()
        return f"Accepted “{p.title}”: job {self.store.proposal(p.id).built_by} builds it."

    def mark_fixed(self, proposal_id: int) -> str:
        """The Architect says a fix to golem they took is made, when its commit didn't say so (docs/ux R6)."""
        p = self.store.proposal(proposal_id)
        if p is None or p.slug != INTERNAL or p.state != "accepted":
            raise ControlError("That's not a fix to golem you took.")
        if p.stage == "fixed":
            raise ControlError(f"{triage.name(p)} is fixed already.")
        self.store.ship_fix(p.id, "fixed")
        return f"Marked {triage.name(p)}, “{p.title}”, fixed."

    async def dismiss(self, proposal_id: int) -> str:
        """The Architect clears a proposal off their list without a thumbs up or down: it stops waiting on
        them, and workers never see it, so it tells golem nothing and the idea is free to come back. A
        fix to golem itself (triage.py) puts its reports back as new, for a later triage (docs/ux R2)."""
        p = self.store.proposal(proposal_id)
        if p is None or p.state != "open":
            raise ControlError("That proposal has been decided already.")
        if p.slug == INTERNAL:
            n = self.store.untriage_reports(p.id)
            self.store.dismiss_proposal(p.id)
            back = f" its {n} report{'s go' if n != 1 else ' goes'} back to the next triage." if n else ""
            return f"Dismissed “{p.title}”, telling triage nothing:{back}" if back else f"Dismissed “{p.title}”, telling triage nothing."
        p = self.store.dismiss_proposal(p.id)
        await self.scheduler.record_decision(p)
        return f"Dismissed “{p.title}”, with no feedback: golem may propose it again."

    def upgrade(self) -> str:
        message = self.scheduler.upgrades.request()
        self.scheduler.wake()
        return message

    async def check_version(self) -> str:
        v = await self.scheduler.upgrades.check(fetch=True)
        if v is None:
            return "Couldn't reach the deployer to check."
        if blocked := self.scheduler.upgrades.blocked(v):
            return blocked
        n = v.get("behind", 0)
        return f"{n} new commit{'s' if n != 1 else ''} on GitHub." if n else "golem is up to date."

    def triage_mode(self, value: str) -> str:
        """The mode golem's triage runs in (triage.py), "" for golem's default mode."""
        found = modes.load()
        if value and value not in found:
            raise ControlError(f"There's no mode called {value}.")
        self.store.put("triage_mode", value)
        return f"golem's triage runs in {found[value].name + ' mode' if value else 'golem’s default mode'}."

    def set_triage(self, on: bool) -> str:
        """Whether golem triages the reports about itself when it's idle (triage.py). A golem dev's
        box only: its fixes are to golem's repo."""
        if not self.scheduler.settings.dev:
            raise ControlError("Triage is for golem's maintainers' boxes (GOLEM_DEV): send reports to them from the Reports page.")
        self.store.put("triage", triage.ON if on else "off")
        if on:
            return "golem triages the reports about itself when it has nothing else to do."
        return "golem keeps the reports about itself, and doesn't triage them."

    def report_step(self, job_id: int, step_id: int, said: str = "") -> str:
        """The Architect asks for a report on a step that was stopped or failed (stepreport.py): a
        small agent writes one from its logs, with what they saw, for golem's triage. One a step."""
        job, step = self.store.job(job_id), self.store.step(step_id) if step_id else None
        if job is None or step is None or step.job_id != job.id:
            raise ControlError("No such step.")
        if not stepreport.reportable(job, step):
            raise ControlError("Only a step that was stopped or failed can be reported.")
        if found := stepreport.filed(self.store, step.id):
            raise ControlError(f"You reported that step already: report #{found.id}, on the Reports page.")
        if stepreport.under_way(self.store, step.id):
            raise ControlError("A report on that step is being written already.")
        stepreport.start(self.store, step, said)
        self.scheduler.wake()
        if not self.scheduler.settings.dev:
            return "An agent's reading the step's logs to write a report. It's filed on the Reports page, to send to golem's maintainers."
        return "An agent's reading the step's logs to write a report. It's filed on the Reports page, for golem's triage."

    def report_insight(self, value: str) -> str:
        """The Architect files one of Insights' Fix next suggestions as a report, for golem's triage to
        turn into a fix to golem (insights.as_report). `value` is the window and the suggestion's key
        ("30:rework:CI"): it's worked out again here, so what's filed is what golem found. One at a time."""
        window, _, key = value.partition(":")
        days = int(window) if window.isdigit() and 0 < int(window) <= 3650 else None
        r = insights.report(self.store, insights.window(days), days)
        found = next((f for f in r.findings if f.key == key), None)
        if found is None:
            raise ControlError("That suggestion isn't on Insights any more.")
        fingerprint = insights.REPORTED + key
        if (filed := self.store.report_by_fingerprint(fingerprint)) and filed.state in ("new", "triaged"):
            raise ControlError(f"You reported that already: report #{filed.id}, on the Reports page.")
        summary, detail = insights.as_report(found, r, days)
        filed = self.store.add_report(found.kind, "costly", summary, detail, source="architect", fingerprint=fingerprint)
        self.scheduler.wake()
        if not self.scheduler.settings.dev:
            return f"Reported: report #{filed.id}, on the Reports page, to send to golem's maintainers."
        return f"Reported for golem's triage: report #{filed.id}, on the Reports page."

    def auto_upgrade(self, on: bool) -> str:
        self.store.put("auto_upgrade", "1" if on else "0")
        if on:
            return "golem upgrades itself when it's behind and has no work going."
        return "golem only upgrades when you say."

    async def promote(self, job_id: int) -> str:
        """The Architect promotes a staged change to the live site (staged.py)."""
        job, _ = self._job(job_id)
        try:
            return await self.scheduler.promote(job)
        except ValueError as e:
            raise ControlError(str(e)) from None

    async def change(self, job_id: int, text: str, pointed: str = "") -> str:
        """The Architect would change a staged change, neither promoting nor dropping it: it's built
        again with what they said, and comes back to its preview (staged.py). `pointed`: what they
        pointed at on its preview in golem's widget (pointing.py), for the agent, as data."""
        job, project = self._job(job_id)
        text = text.strip()[:4000]
        if not text:
            raise ControlError("Say what to change first.")
        try:
            message = await self.scheduler.change(job, text + pointing.for_agent(pointed), said=text)
        except ValueError as e:
            raise ControlError(str(e)) from None
        await self.scheduler.chat.heard(project.slug, text + pointing.aside(pointed), job=job.id)
        return message

    async def drop(self, job_id: int) -> str:
        """The Architect drops a staged change: it never goes live (staged.py)."""
        job, _ = self._job(job_id)
        try:
            return await self.scheduler.drop(job)
        except ValueError as e:
            raise ControlError(str(e)) from None

    async def pick_arm(self, trial_id: int, pick: str, note: str = "") -> str:
        """The Architect's pick of a trial's arm, or neither (trials.py)."""
        trial = self.store.trial(trial_id)
        if trial is None:
            raise ControlError("No such trial.")
        try:
            return await self.scheduler.decide(trial, pick, note)
        except ValueError as e:
            raise ControlError(str(e)) from None

    async def retry_now(self, job_id: int) -> str:
        """A step that failed and waits to be tried again (Scheduler.retry_or_ask): tried now, not
        when its wait is up. It counts as the same try."""
        job, _ = self._job(job_id)
        if job.state != "parked" or not job.attempts:
            raise ControlError("That isn't waiting to try again.")
        self.store.update_job(job.id, state="queued", retry_at=None)
        self.scheduler.wake()
        return f"Trying job {job.id} again now."

    async def resume(self, job_id: int) -> str:
        """A stopped job back in the queue, the step it was on open again: it carries on from what
        that step committed, as an automatic retry does (its tree comes back from the job's branch,
        workspace.ensure_tree). What it hadn't committed went with its tree once golem tidied it.
        A trial's arm and a staged change have moved on without it; ask again instead."""
        job = self.store.job(job_id)
        if job is None or job.state != "killed":
            raise ControlError("Only a stopped job can be resumed.")
        project = self.store.project(job.slug)
        if project is None:
            raise ControlError("Its project is gone.")
        if not resumable(job):
            raise ControlError(f"A {'trial' if job.trial else 'staged change'} can't be resumed: ask for it again.")
        if shipments.rides(self.store, job) is not None:
            raise ControlError("Its work is shipping with another job's: it can't be resumed.")
        steps = self.store.resume_steps(job.id, RESUMED)
        self.store.update_job(job.id, state="queued", attempts=0, retry_at=None, resume_session=None)
        self.scheduler.wake()
        where = f" from {plan.label(steps[0])}" if steps else ""
        await self.scheduler.say(project, f"Resumed{where}: it carries on from what it committed.", notice=True, job=job)
        return f"Resumed job {job.id}{where}."

    async def start_held(self, job_id: int) -> str:
        """The Architect's OK for a job an agent asked for with a held key (agents.py): it starts like any other."""
        job, project = self._job(job_id)
        if not agents.held(job):
            raise ControlError("That isn't waiting on you any more.")
        self.store.update_job(job.id, state="queued", held=0)
        self.scheduler.wake()
        await self.scheduler.say(project, "Started.", notice=True, job=job)
        return f"Started job {job.id}."

    async def turn_down(self, job_id: int) -> str:
        """The Architect won't have a job an agent asked for: it's stopped before it ever started."""
        job, project = self._job(job_id)
        if not agents.held(job):
            raise ControlError("That isn't waiting on you any more.")
        self.store.update_job(job.id, held=0)
        self.scheduler.kill(job.id)
        await self.scheduler.say(project, "Turned down: it won't start.", notice=True, job=job)
        return f"Turned down job {job.id}."

    async def note(self, job_id: int, text: str, step_id: int = 0, position: int = 0) -> str:
        job, project = self._job(job_id)
        text = text.strip()
        if not text:
            raise ControlError("Write something first.")
        if agents.held(job):  # what the Architect adds to an agent's ask: their OK too
            self.store.add_note(job.id, text[:4000])
            await self.scheduler.chat.heard(project.slug, text[:4000], job=job.id)
            self.store.update_job(job.id, state="queued", held=0)
            self.scheduler.wake()
            return "Sent, and started it."
        if step_id or position:  # context for one upcoming step
            step = self.step(job, step_id, position)
            if not self.configurable(job, step):
                if not (job.state == "running" and step.id and step.state == "running"):
                    raise ControlError("That step has started: send a note to the job instead.")
                step_id = position = 0  # the step running now: it hears it as a note to the job
        if step_id or position:
            if step.id:
                self.store.add_note(job.id, text[:4000], step.id)
            else:  # still to come: for its block, whenever the job gets there
                self.store.add_note(job.id, text[:4000], node_id=step.node_id)
            await self.scheduler.chat.heard(project.slug, f"For {step.name}: {text[:4000]}", job=job.id, step=step.id or None)
            return f"{step.name} gets that when it starts."
        at = plan.current(self.store.steps(job.id)) if job.state == "waiting" else None
        if at is not None and at.kind == staged.BLOCK and job.staged == staged.STAGED:  # a note to a staged change waiting on them: a change to it
            return await self.change(job.id, text)
        note = self.store.add_note(job.id, text[:4000])
        await self.scheduler.chat.heard(project.slug, text[:4000], job=job.id)
        if job.state == "waiting":
            self.store.update_job(job.id, state="queued", attempts=0)
            self.scheduler.wake()
            return "Sent. Picking the job back up."
        if job.state == "running" and inbox.post(self.scheduler.inbox_path(job), note, text[:4000]):
            return "Sent. The agent working now gets it after its next action."
        return "Sent. The next agent step gets it."


def _tag_name(name: str) -> str:
    """A tag's name: a few words of letters and digits, as the Architect typed them."""
    name = " ".join(name.split())
    if not TAG_RE.fullmatch(name):
        raise ControlError("A tag is a word or two: letters, digits and spaces, at most 20 characters.")
    return name


def _check(name: str, value: str) -> None:
    allowed = {"model": MODELS, "effort": EFFORTS}.get(name)
    if allowed is None or (value and value not in allowed):
        raise ControlError(f"{name} can't be {value}.")

