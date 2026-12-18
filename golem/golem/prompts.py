"""Turn the templates in prompts/ into the text a worker gets."""

from __future__ import annotations

from pathlib import Path
from string import Template

from . import attachments, plan, pointing
from .config import Settings
from .harness import OOM
from .proposals import LENSES, Lens, history, kinds
from .reports import KIND_HELP, WATCH_DAYS
from .triage import SHOWN_FIXES
from .store import Job, Project, Proposal, Step

# Golem's own steps worth telling a worker about in "Done so far".
TOLD = {"merge", "deploy", "checkin", "choose"}


class Prompts:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.dir = settings.process_dir / "prompts"

    def render(self, template: str, **values: object) -> str:
        text = (self.dir / f"{template}.md").read_text()
        return Template(text).safe_substitute({k: str(v) for k, v in values.items()})

    def snippet(self, name: str) -> str:
        """A piece of text several prompts share, as it is (no placeholders)."""
        return (self.dir / f"{name}.md").read_text().rstrip("\n")

    def step(
        self,
        project: Project,
        job: Job,
        intro: str,
        instructions: str,
        step: Step,
        steps: list[Step],
        branch: str,
        feedback: list[str],
        memory: str,
        outputs: list[dict] = (),
        after: str = "",
    ) -> str:
        """An agent step: its block's instructions (with what the blocks before found, Scheduler.instructions)
        in golem's frame, with the memory every step should know (memory.index). A block with several
        outputs ends with the one it takes instead of done."""
        s = self.settings
        if outputs:
            ways = "\n".join(f"- `{o['name']}`: {o.get('about') or ''}".rstrip(": ") for o in outputs)
            instructions += (
                "\n\n## How this step ends\n\nInstead of `done`, your verdict is the one of these that fits "
                f"(or `blocked`, as below). It decides what golem does next.\n\n{ways}"
            )
        earlier = ""
        if step.error:
            earlier = (
                "# An earlier attempt\n\nThis step was started before and didn't finish: "
                f"{step.error}\nWhatever it committed is on the branch; carry on from there."
            )
            if step.error.startswith(OOM):
                earlier += (
                    "\nThe memory cap is shared by you, your subagents and every command you run. Don't run the whole "
                    "test suite (CI runs it once golem pushes): run the tests for what you changed. Run builds, type "
                    "checks, tests and browsers one at a time and with fewer workers (`tsc --singleThreaded`, "
                    "`pytest -n 2`, `playwright test --workers=1`), and don't have parallel subagents run them."
                )
        return self.render(
            "step",
            name=project.name,
            slug=project.slug,
            summary=project.summary,
            url=s.project_url(project.slug),
            repo=s.repo_url(project.slug),
            branch=branch,
            kind={"new": "new project", "adopt": "adopting a repo golem didn't make"}.get(job.kind, "change to an existing project"),
            request=job.request,
            pointed=pointing.for_agent(job.pointed),
            files=attachments.for_agent(job.files, attachments.folder(s.job_logs(job.id))),
            issue=f"#{job.issue} ({s.repo_url(project.slug)}/issues/{job.issue})" if job.issue else "none",
            intro=intro,
            done=format_done(steps),
            step=step.name,
            after=after or "Golem decides what comes after your step by the job's workflow.",
            instructions=instructions,
            earlier=earlier,
            feedback=format_feedback(feedback),
            memory=memory.strip() or "(none yet)",
            report=self.snippet("report"),
            skills=s.process_dir / "skills",
        )

    def question(self, project: Project, job: Job, intro: str, instructions: str, step: Step, branch: str, busy: bool,
                 jobs: list[str], said: list[str], feedback: list[str]) -> str:  # fmt: skip
        """A question's step: what the project is, what's happened lately, and what the Architect asked."""
        s = self.settings
        more = "\n\n".join(feedback)
        return self.render(
            "question",
            name=project.name,
            slug=project.slug,
            summary=project.summary,
            url=s.project_url(project.slug),
            repo=s.repo_url(project.slug),
            branch=branch,
            where=" (a job is under way: this is its work so far, not yet live)" if busy else " (what's live)",
            request=job.request,
            pointed=pointing.for_agent(job.pointed),
            files=attachments.for_agent(job.files, attachments.folder(s.job_logs(job.id))),
            feedback=f"They added:\n\n{format_feedback(feedback)}" if more else "",
            jobs="\n".join(jobs) or "(none yet)",
            said="\n".join(said) or "(nothing yet)",
            step=step.name,
            intro=intro,
            instructions=instructions,
            report=self.snippet("report"),
            skills=s.process_dir / "skills",
        )

    def proposals(self, project: Project, job: Job, intro: str, instructions: str, step: Step, branch: str, lens: Lens,
                  jobs: list[str], said: list[str], earlier: list[Proposal], brief: str = "") -> str:  # fmt: skip
        """A proposals job's step: the project, what's happened lately, the lens to look through,
        and what the Architect made of earlier proposals: the brief they were condensed into
        (digest.py) and those since, word for word."""
        s = self.settings
        return self.render(
            "proposals",
            name=project.name,
            slug=project.slug,
            summary=project.summary,
            url=s.project_url(project.slug),
            repo=s.repo_url(project.slug),
            branch=branch,
            lens=lens.name,
            focus=lens.focus,
            lenses=", ".join(x.name for x in LENSES if x in kinds(project) or x == lens),
            jobs="\n".join(jobs) or "(none yet)",
            said="\n".join(said) or "(nothing yet)",
            past=history(brief, earlier),
            step=step.name,
            intro=intro,
            instructions=instructions,
            report=self.snippet("report"),
            skills=s.process_dir / "skills",
        )

    def survey(self, project: Project, branch: str, said: str) -> str:
        """The survey an adoption's check runs (adopt.py): build and test it here, and say what it
        needs that golem can't give. `said`: what the Architect said the repo is."""
        s = self.settings
        return self.render(
            "survey",
            name=project.name,
            slug=project.slug,
            summary=project.summary,
            url=s.project_url(project.slug),
            repo=s.repo_url(project.slug),
            branch=branch,
            platform=s.platform,
            said=format_feedback([said]) if said.strip() else "(nothing more)",
            report=self.snippet("report"),
        )

    def triage(self, lines: list[str], reports_file: Path, cwd: Path, source: Path, version: str, earlier: list[Proposal],
               most: int, backlog: list[str] = (), fixed: list[str] = (), brief: str = "") -> str:  # fmt: skip
        """golem's triage of the reports about itself (triage.py): the new reports, where golem's
        source, process files and job logs are, the fixes waiting on the Architect (the backlog,
        a line each), and the earlier ones with what the Architect made of them."""
        s = self.settings
        return self.render(
            "triage",
            count=len(lines),
            reports="\n".join(lines),
            reports_file=reports_file,
            source=source,
            version=version[:12] or "unknown",
            process=s.process_dir,
            logs=s.state_dir / "jobs",
            past=history(brief, earlier),
            backlog="\n".join(backlog) or "(none waiting)",
            fixed="\n".join(fixed) or "(none lately)",
            watch=WATCH_DAYS,
            shown=SHOWN_FIXES,
            max=most,
            cwd=cwd,
        )

    def digest(self, what: str, brief: str, decisions: list[str], words: int, cwd: Path) -> str:
        """A digest job's step (digest.py): the brief so far and the decisions since, to condense."""
        return self.render("digest", what=what, brief=brief or "(none yet: this is the first)", decisions="\n".join(decisions),
                           words=words, cwd=cwd)  # fmt: skip

    def upkeep(self, project: str, found: str, cwd: Path) -> str:
        """An upkeep job's step (upkeep.py): what golem's code found to weigh in a project's memories."""
        return self.render("upkeep", project=project, found=found, cwd=cwd)

    def report_step(self, name: str, job: Job, step: Step, said: str, step_file: Path, cwd: Path, source: Path, version: str,
                    logs: Path) -> str:  # fmt: skip
        """A report the Architect asked for on a step that was stopped or failed (stepreport.py):
        the step, what they said, and where its logs and golem's source and process files are."""
        how = {"stopped": "was under way when the job was stopped", "failed": "failed"}.get(step.state, step.state)
        return self.render(
            "report-step",
            project=name,
            job=job.id,
            title=plan.title(job),
            label=plan.label(step),
            how=how,
            said=said or "(nothing: they only asked for a report)",
            step_file=step_file,
            logs=logs,
            source=source,
            version=version[:12] or "unknown",
            process=self.settings.process_dir,
            kinds="\n".join(f"  - `{k}`: {v}" for k, v in KIND_HELP.items()),
            cwd=cwd,
        )

    def resume(self, feedback: list[str]) -> str:
        return self.render("resume", feedback=format_feedback(feedback))

    def wrapup(self, makes: bool = False) -> str:
        """`makes`: the step returns what it made with its verdict (options, proposals…)."""
        more = (
            "If it's finished, also give what the step said to return with its verdict (its "
            "options, or whatever else the step asked for), exactly as you would have.\n"
            if makes
            else ""
        )
        return self.render("wrapup", made=more)



def format_done(steps: list[Step]) -> str:
    lines = [
        f"- {plan.label(s)}: {s.summary}"
        for s in steps
        if s.state == "done" and s.summary and (s.kind == "agent" or s.kind in TOLD)
    ]
    return "\n".join(lines) or "(nothing yet: this is the first step)"


def format_feedback(notes: list[str]) -> str:
    if not notes:
        return "(none)"
    return "\n\n".join("\n".join(f"> {line}".rstrip() for line in note.splitlines()) for note in notes)
