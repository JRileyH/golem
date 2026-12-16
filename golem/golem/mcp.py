"""golem's MCP server: the Architect's own agent sessions use golem through it, at golem.<base domain>/mcp.

An agent session (Claude Code in another repo, say) given a key from Settings → Agents (agents.py) can
read everything golem knows and, as its key allows, ask for work and steer it, much as the Architect
does from the web app. So a change the Architect thinks of mid-session goes straight to golem, with no
prompt written out for them to paste into a project's Ask box.

    claude mcp add --transport http golem https://golem.<base domain>/mcp --header "Authorization: Bearer golem_…"

The transport is MCP's Streamable HTTP, statelessly: each POST is a JSON-RPC message (or a batch of them)
and gets its answer as JSON, with no session and no event stream. That's all the tools need, and it keeps
this a plain Starlette route, signed in by its bearer key alone (no cookie, so no Origin check of the web
app's; a request a browser sends from another site is turned away all the same). A key that can only
read lists only the tools that read; one that may ask lists `ask` too; a full one, the rest (TOOLS).

Answers are JSON, as text: what golem shows the Architect, in its words (a job's state is the web app's
"waiting for your pick"), with addresses for the Architect to open. Everything a tool changes goes
through bot.ask and control.py, so it keeps their rules and is posted in the project's conversation as
if done from the web app.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from . import agents, modes, plan, projectpage
from .config import Settings
from .control import Control, ControlError
from .live import LiveRuns, view
from .store import ACTIVE, INTERNAL, AgentKey, Job, Project, Said, Step, Store

if TYPE_CHECKING:
    from .bot import Bot

log = logging.getLogger(__name__)

TOOLS_VERSION = "1"  # of the tools golem serves: up it when one changes how it's called
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")  # MCP's, the latest first
MAX_BODY = 1_000_000
RECENT = timedelta(days=7)  # finished jobs golem_status lists
TRANSCRIPT_LINES = 120  # of a step's latest run, for get_step
TEXT_CHARS = 4000  # of a request or a message, in lists; get_job has them whole

INSTRUCTIONS = """\
golem builds and runs the Architect's web projects: each request on a project is a job, which headless \
Claude Code workers carry through its workflow's steps (plan, build, review, ship…) to a deployed site. \
The Architect is the person this golem works for; this session acts for them.

Start with golem_status (what's happening now, and what waits on the Architect) or list_projects. \
Projects go by slug; jobs and steps by number. With a key that may ask, ask() starts a job on a project \
from a plain request, written as the Architect would type it into the project's Ask box: what to \
change and why, not how. Its job may wait for the Architect's OK before it starts, as its key says."""


class ToolError(Exception):
    """A tool couldn't do what was asked, said for the agent."""


@dataclass(frozen=True)
class Param:
    type: str  # string | integer | boolean
    description: str
    required: bool = False
    enum: Callable[[], list[str]] | None = None  # its allowed values, read when the tools are listed


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    needs: str  # read | ask | steer: what a key must allow (agents.can_ask, agents.can_steer)
    run: Callable[[AgentKey, dict[str, Any]], Awaitable[Any]]
    params: dict[str, Param] = field(default_factory=dict)
    read_only: bool = True
    destructive: bool = False

    def spec(self) -> dict:
        properties = {}
        for name, p in self.params.items():
            properties[name] = {"type": p.type, "description": p.description}
            if p.enum and (values := p.enum()):
                properties[name]["enum"] = values
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {"type": "object", "properties": properties, "required": [n for n, p in self.params.items() if p.required],
                            "additionalProperties": False},
            "annotations": {"readOnlyHint": self.read_only, "destructiveHint": self.destructive, "openWorldHint": False},
        }  # fmt: skip


def allowed(tool: Tool, key: AgentKey) -> bool:
    return tool.needs == "read" or (tool.needs == "ask" and agents.can_ask(key)) or (tool.needs == "steer" and agents.can_steer(key))


class Server:
    """The tools, over golem's store and controls, and the MCP endpoint that serves them."""

    def __init__(self, settings: Settings, store: Store, control: Control, bot: Bot | None, live: LiveRuns,
                 state_of: Callable[[Job], str]):  # fmt: skip
        self.settings, self.store, self.control, self.bot, self.live = settings, store, control, bot, live
        self.state_of = state_of  # a job's state in the web app's words
        self.tools = {t.name: t for t in self._tools()}

    # --- the endpoint -------------------------------------------------------------------------

    async def endpoint(self, request: Request) -> Response:
        if request.method != "POST":
            return Response(status_code=405, headers={"Allow": "POST"})  # no event stream: answers come with each POST
        origin = request.headers.get("origin")
        if origin and origin.split("://", 1)[-1] != request.headers.get("host", ""):  # a browser on another site
            return JSONResponse({"error": "Not from another site."}, 403)
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        key = agents.find(self.store, token.strip()) if scheme.lower() == "bearer" else None
        if key is None:
            return JSONResponse({"error": "A golem agent key is needed: make one on golem's Settings → Agents."}, 401,
                                headers={"WWW-Authenticate": 'Bearer realm="golem"'})  # fmt: skip
        version = request.headers.get("mcp-protocol-version")
        if version and version not in VERSIONS:
            return JSONResponse(_error(None, -32600, f"Unsupported MCP protocol version {version}."), 400)
        body = await request.body()
        if len(body) > MAX_BODY:
            return JSONResponse(_error(None, -32600, "Too big."), 413)
        try:
            message = json.loads(body)
        except ValueError:
            return JSONResponse(_error(None, -32700, "Not JSON."), 400)
        if isinstance(message, list):
            answers = [a for m in message if (a := await self.answer(m, key)) is not None]
            return JSONResponse(answers) if answers else Response(status_code=202)
        answer = await self.answer(message, key)
        return JSONResponse(answer) if answer is not None else Response(status_code=202)

    async def answer(self, message: Any, key: AgentKey) -> dict | None:
        """A JSON-RPC message's answer; None for a notification (or a response), which gets none."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
            return None if isinstance(message, dict) and "method" not in message else _error(None, -32600, "Not a JSON-RPC request.")
        if "id" not in message:
            return None
        id, method, params = message["id"], message["method"], message.get("params") or {}
        if not isinstance(params, dict):
            return _error(id, -32602, "Params must be an object.")
        match method:
            case "initialize":
                asked = params.get("protocolVersion")
                return _result(id, {
                    "protocolVersion": asked if asked in VERSIONS else VERSIONS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "golem", "title": "golem", "version": TOOLS_VERSION},
                    "instructions": INSTRUCTIONS,
                })  # fmt: skip
            case "ping":
                return _result(id, {})
            case "tools/list":
                return _result(id, {"tools": [t.spec() for t in self.tools.values() if allowed(t, key)]})
            case "tools/call":
                tool = self.tools.get(params.get("name", ""))
                if tool is None:
                    return _error(id, -32602, f"No tool called {params.get('name')!r}.")
                return _result(id, await self.call(tool, key, params.get("arguments") or {}))
            case _:
                return _error(id, -32601, f"golem has no {method}.")

    async def call(self, tool: Tool, key: AgentKey, args: Any) -> dict:
        """A tool's result: its answer as JSON text, or what went wrong (isError), for the agent to read."""
        try:
            if not allowed(tool, key):
                what = "ask for work" if tool.needs == "ask" else "steer jobs"
                raise ToolError(f"The {key.name} key can't {what}. The Architect can change what it may do on golem's Settings → Agents.")
            found = await tool.run(key, _checked(tool, args))
        except (ToolError, ControlError, agents.AgentKeyError) as e:
            return {"content": [{"type": "text", "text": str(e)}], "isError": True}
        except Exception as e:
            log.exception("MCP tool %s", tool.name)
            return {"content": [{"type": "text", "text": f"golem hit a problem doing that ({type(e).__name__})."}], "isError": True}
        text = found if isinstance(found, str) else json.dumps(found, indent=1, ensure_ascii=False, default=str)
        return {"content": [{"type": "text", "text": text}]}

    # --- the tools ----------------------------------------------------------------------------

    def _tools(self) -> list[Tool]:
        project = Param("string", "The project's slug, as list_projects gives it (its site is <slug>.<golem's domain>).", required=True)
        job = Param("integer", "The job's number.", required=True)
        return [
            Tool("golem_status", "What golem is doing across every project right now, as its Now page shows it: what waits on the "
                 "Architect (a question, a check-in, a pick, an agent's ask to OK), what's running, what's up next, and what finished "
                 "in the last week.", "read", self.status),  # fmt: skip
            Tool("list_projects", "Every project: its slug, name, what it is, its live site, and whether it's paused.", "read", self.list_projects),
            Tool("get_project", "One project: its settings, its latest jobs, its open proposals and its staged changes.", "read",
                 self.get_project, {"project": project}),  # fmt: skip
            Tool("list_jobs", "Jobs, the latest first: a project's, or every project's.", "read", self.list_jobs, {
                "project": Param("string", "A project's slug; leave out for every project's."),
                "which": Param("string", "active (under way or waiting), finished, or all (the default).", enum=lambda: ["all", "active", "finished"]),
                "limit": Param("integer", "How many, at most (20 unless you say; up to 200)."),
            }),  # fmt: skip
            Tool("get_job", "One job in full: what was asked, its state and what it waits on, each step (done, now and still to come) "
                 "and its conversation with the Architect.", "read", self.get_job, {"job_id": job}),  # fmt: skip
            Tool("get_step", "One step of a job: what it did or found (its summary and any error), the notes it was given, its "
                 "runs with their cost, and the latest run's transcript (what the agent said, ran and saw).", "read", self.get_step,
                 {"step_id": Param("integer", "The step's number, from get_job.", required=True)}),  # fmt: skip
            Tool("read_conversation", "A project's conversation: what the Architect and golem said about it, the latest last.", "read",
                 self.read_conversation, {"project": project, "limit": Param("integer", "How many messages, at most (50 unless you say; up to 500).")}),  # fmt: skip
            Tool("list_proposals", "Improvements golem proposed for a project, and what the Architect decided on each.", "read",
                 self.list_proposals, {"project": project, "which": Param("string", "open (the default) or all.", enum=lambda: ["open", "all"])}),  # fmt: skip
            Tool("list_reports", "Reports about golem itself (what got in its workers' way), the latest first.", "read", self.list_reports,
                 {"limit": Param("integer", "How many, at most (30 unless you say; up to 200).")}),  # fmt: skip
            Tool("ask", "Ask for something on a project, as the Architect would in its Ask box: a change (a feature, a fix, a "
                 "redesign) or a question about it (a question only looks, and its answer comes in the job's conversation). golem "
                 "titles it, picks its workflow and queues it behind changes under way. Write what's wanted and why in plain "
                 "words, with what this session knows that a worker on the project wouldn't (an error, a URL, what was seen), "
                 "not how to build it: the project's workers plan that. Depending on this key, the job starts at once or waits "
                 "for the Architect's OK; follow it with get_job.", "ask", self.ask, {
                     "project": project,
                     "text": Param("string", "The request, as the Architect would write it.", required=True),
                     "mode": Param("string", "The mode to run it in; leave out for the project's default.", enum=lambda: list(modes.load())),
                     "release": Param("string", "A change: staged (a preview for the Architect to promote) or live (straight to the "
                                      "live site). Leave out for the project's way.", enum=lambda: ["staged", "live"]),
                 }, read_only=False),  # fmt: skip
            Tool("reply", "Say something to a job, as the Architect would on its page: the answer to what it's waiting on (a "
                 "question, a pick, or at a check-in what to change), or a note for a job under way, which the agent working on "
                 "it gets after its next action.", "steer", self.reply,
                 {"job_id": job, "text": Param("string", "What to say.", required=True)}, read_only=False),  # fmt: skip
            Tool("approve", "Approve what a job waits on as it is: at a check-in, it looks good; at a pick, go with golem's "
                 "(or leave it to golem). The job carries on.", "steer", self.approve, {"job_id": job}, read_only=False),  # fmt: skip
            Tool("move_job", "Move a job to the front or the back of the queue across every project. It takes the next free "
                 "worker at a step's end: a running step isn't interrupted.", "steer", self.move_job,
                 {"job_id": job, "where": Param("string", "first or last.", required=True, enum=lambda: ["first", "last"])}, read_only=False),  # fmt: skip
            Tool("stop_job", "Stop a job: its running step is cut short, and what that step hadn't committed is lost. "
                 "resume_job starts it again.", "steer", self.stop_job, {"job_id": job}, read_only=False, destructive=True),  # fmt: skip
            Tool("resume_job", "Start a stopped job again: back in the queue, on the step it was stopped at, carrying on from what "
                 "that step committed. A trial's arm or a staged change can't be resumed; ask again instead. Also, for a job "
                 "waiting to retry a step that failed, retry it now.", "steer", self.resume_job, {"job_id": job}, read_only=False),  # fmt: skip
            Tool("pause_project", "Pause a project (nothing of it starts until it's resumed; a running step finishes) or resume it.",
                 "steer", self.pause_project, {"project": project, "paused": Param("boolean", "true to pause, false to resume.", required=True)},
                 read_only=False),  # fmt: skip
        ]

    async def status(self, key: AgentKey, args: dict) -> dict:
        active = [j for j in self.store.jobs(ACTIVE, limit=500) if j.slug != INTERNAL]
        since = (datetime.now(UTC) - RECENT).isoformat(timespec="seconds")
        done = [j for j in self.store.jobs(limit=60) if j.state not in ACTIVE and j.slug != INTERNAL and j.updated_at >= since]
        waiting = [j for j in active if j.state == "waiting"]
        running = [j for j in active if j.state == "running"]
        later = [j for j in active if j not in waiting and j not in running]
        paused = [p.slug for p in self.store.projects() if p.paused]
        return {
            "web_app": self.settings.url("golem"),
            "all_work_paused": bool(self.control.scheduler.paused),
            "paused_projects": paused,
            "needs_the_architect": [self.brief(j) | {"waiting_for": self.waiting_for(j)} for j in waiting],
            "running": [self.brief(j) for j in running],
            "up_next": [self.brief(j) for j in later],
            "finished_this_week": [self.brief(j) for j in done[:20]],
            "open_proposals": {p.slug: n for p in self.store.projects() if (n := len(self.store.proposals(p.slug, ("open",))))},
        }

    async def list_projects(self, key: AgentKey, args: dict) -> list[dict]:
        return [self.project_info(p) for p in self.store.projects()]

    async def get_project(self, key: AgentKey, args: dict) -> dict:
        p = self.project(args["project"])
        jobs = self.store.project_jobs(p.slug, limit=15)
        return self.project_info(p) | {
            "settings": {"mode": p.mode or "golem's default", "ships": "straight to live" if p.yolo else "staged, for the Architect to promote",
                         "changes_at_once": p.parallel_jobs, "kit": p.kit or "chosen by its first job", "proposals": p.proposals},
            "latest_jobs": [self.brief(j) for j in jobs],
            "staged_changes": [self.brief(j) for j in self.store.staged_jobs(p.slug)],
            "open_proposals": [self.proposal_info(x) for x in self.store.proposals(p.slug, ("open",))],
        }  # fmt: skip

    async def list_jobs(self, key: AgentKey, args: dict) -> list[dict]:
        limit, which = _limit(args.get("limit"), 20, 200), args.get("which") or "all"
        if args.get("project"):
            jobs = self.store.project_jobs(self.project(args["project"]).slug, limit=1000)
        else:
            jobs = [j for j in self.store.jobs(limit=1000) if j.slug != INTERNAL]
        if which != "all":
            jobs = [j for j in jobs if (j.state in ACTIVE) == (which == "active")]
        return [self.brief(j) for j in jobs[:limit]]

    async def get_job(self, key: AgentKey, args: dict) -> dict:
        job = self.job(args["job_id"])
        steps = plan.planned(self.settings, self.store, job)
        info = self.brief(job) | {"request": job.request, "workflow": job.workflow, "mode": job.mode, "kind": job.kind}
        if job.state == "waiting":
            info["waiting_for"] = self.waiting_for(job)
        if job.trial:
            info["trial"] = {"id": job.trial, "arm": job.arm}
        info["steps"] = [self.step_info(s) for s in steps]
        info["conversation"] = [_said(m) for m in self.store.job_messages(job.id, limit=100)]
        return info

    async def get_step(self, key: AgentKey, args: dict) -> dict:
        step = self.store.step(args["step_id"])
        if step is None:
            raise ToolError(f"There's no step {args['step_id']}.")
        job = self.job(step.job_id)
        runs = [r for r in self.store.runs(job.id, limit=10_000) if r["step_id"] == step.id]
        info = {"job": self.brief(job)} | self.step_info(step, whole=True)
        info["notes"] = self.store.step_notes(step.id) + (self.store.node_notes(job.id, step.node_id) if step.node_id else [])
        info["runs"] = [{"id": r["id"], "model": r["model"], "started_at": r["started_at"], "ended_at": r["ended_at"], "outcome": r["outcome"],
                         "turns": r["num_turns"], "cost_usd": r["cost_usd"]} for r in runs]  # fmt: skip
        if runs and runs[-1].get("log_path"):
            lines = view(self.live.transcript(runs[-1]), signed_in=True, limit=TRANSCRIPT_LINES)
            info["latest_run_transcript"] = [f"{x.at} {x.kind}: {x.text}" for x in lines]
        return info

    async def read_conversation(self, key: AgentKey, args: dict) -> list[dict]:
        p = self.project(args["project"])
        return [_said(m) for m in self.store.messages(p.slug, limit=_limit(args.get("limit"), 50, 500))]

    async def list_proposals(self, key: AgentKey, args: dict) -> list[dict]:
        p = self.project(args["project"])
        states = ("open",) if (args.get("which") or "open") == "open" else None
        return [self.proposal_info(x) for x in self.store.proposals(p.slug, states)]

    async def list_reports(self, key: AgentKey, args: dict) -> list[dict]:
        return [{"id": r.id, "summary": r.summary, "kind": r.kind, "impact": r.impact, "times": r.count, "last_seen": r.last_seen,
                 "state": r.state, "project": r.slug, "job_id": r.job_id, "step_id": r.step_id, "detail": r.detail[:TEXT_CHARS]}
                for r in self.store.reports(limit=_limit(args.get("limit"), 30, 200))]  # fmt: skip

    async def ask(self, key: AgentKey, args: dict) -> dict:
        p = self.project(args["project"])
        if self.bot is None:
            raise ToolError("This golem can't take requests.")
        text = args["text"].strip()[:8000]
        if not text:
            raise ToolError("Say what's wanted.")
        held = not agents.can_steer(key)
        job = await self.bot.ask(p, text, mode=args.get("mode"), release=args.get("release", ""), asked_by=key.name, held=held)
        job = self.store.job(job.id)
        said = (f"Job {job.id} waits on golem's Now page for the Architect's OK before it starts." if held else
                f"Started job {job.id}: {plan.title(job)}, {self.state_of(job)}.")  # fmt: skip
        return {"said": said, "job": self.brief(job)}

    async def reply(self, key: AgentKey, args: dict) -> str:
        job = self.unheld(args["job_id"])
        return await self.control.note(job.id, args["text"])

    async def approve(self, key: AgentKey, args: dict) -> str:
        job = self.unheld(args["job_id"])
        step = plan.current(self.store.steps(job.id))
        if job.state != "waiting" or step is None or not self.control.approvable(job, step):
            raise ToolError(f"Job {job.id} isn't waiting on a check-in or a pick: it's {self.state_of(job)}.")
        return await self.control.approve(job.id, step.id)

    async def move_job(self, key: AgentKey, args: dict) -> str:
        job = self.job(args["job_id"])
        if job.state not in ACTIVE:
            raise ToolError(f"Job {job.id} has finished.")
        return await self.control.move(job.id, args["where"])

    async def stop_job(self, key: AgentKey, args: dict) -> str:
        job = self.job(args["job_id"])
        if job.state not in ACTIVE:
            raise ToolError(f"Job {job.id} has finished.")
        return await self.control.kill(job.id)

    async def resume_job(self, key: AgentKey, args: dict) -> str:
        job = self.job(args["job_id"])
        if job.state == "parked" and job.attempts:  # between tries at a failed step
            return await self.control.retry_now(job.id)
        if job.state != "killed":
            raise ToolError(f"Job {job.id} isn't stopped: it's {self.state_of(job)}.")
        return await self.control.resume(job.id)

    async def pause_project(self, key: AgentKey, args: dict) -> str:
        return await self.control.pause(self.project(args["project"]).slug, args["paused"])

    def unheld(self, job_id: int) -> Job:
        """A job an agent may answer: not one held for the Architect's OK, which is theirs alone to give."""
        job = self.job(job_id)
        if agents.held(job):
            raise ToolError(f"Job {job.id} waits for the Architect's OK, which only they give, in golem's web app.")
        return job

    # --- what the tools say about things ------------------------------------------------------

    def project(self, slug: str) -> Project:
        p = self.store.project(slug) if slug != INTERNAL else None
        if p is None:
            raise ToolError(f"There's no project {slug!r}. list_projects says what there is.")
        return p

    def job(self, job_id: int) -> Job:
        job = self.store.job(job_id)
        if job is None:
            raise ToolError(f"There's no job {job_id}.")
        return job

    def project_info(self, p: Project) -> dict:
        return {"slug": p.slug, "name": p.name, "summary": p.summary, "site": self.settings.project_url(p.slug),
                "page": self.settings.url("golem") + f"/p/{p.slug}", "paused": p.paused, "tag": p.tag}  # fmt: skip

    def brief(self, job: Job) -> dict:
        info = {"id": job.id, "project": job.slug, "title": plan.title(job), "state": self.state_of(job), "asked": job.created_at,
                "updated": job.updated_at, "page": self.settings.url("golem") + projectpage.href(job)}  # fmt: skip
        if job.asked_by:
            info["asked_by_agent"] = job.asked_by
        if agents.held(job):
            info["held"] = "waiting for the Architect's OK to start"
        if job.staged:
            info["staged"] = job.staged
        return info

    def waiting_for(self, job: Job) -> str:
        if agents.held(job):
            return f"The Architect's OK to start: the {job.asked_by} key asked for it."
        step = plan.current(self.store.steps(job.id))
        if step is None:
            return "The Architect."
        what = {"checkin": "The Architect to try it and approve it, or say what to change", "choose": "The Architect's pick",
                "pick": "The Architect's pick between the arms of its trial", "promote": "The Architect to promote it to live, change it or drop it"}  # fmt: skip
        said = f"{what.get(step.kind, 'An answer from the Architect')}."
        return f"{said} {step.summary}" if step.summary else said

    def step_info(self, s: Step, whole: bool = False) -> dict:
        info = {"id": s.id or None, "position": s.position, "name": plan.label(s), "kind": s.kind, "state": s.state}
        if s.summary:
            info["summary"] = s.summary if whole else s.summary[:TEXT_CHARS]
        if s.error:
            info["error"] = s.error if whole else s.error[:TEXT_CHARS]
        if whole and s.problem:
            info["problem"] = s.problem
        if s.started_at:
            info |= {"started": s.started_at, "ended": s.ended_at}
        if s.links:
            info["links"] = s.links
        return info

    def proposal_info(self, x) -> dict:
        info = {"id": x.id, "title": x.title, "state": x.state, "lens": x.lens, "proposed": x.created_at, "body": x.body}
        if x.reason:
            info["reason"] = x.reason
        if x.built_by:
            info["built_by_job"] = x.built_by
        return info


def _checked(tool: Tool, args: Any) -> dict[str, Any]:
    """The arguments, as the tool's schema says, or what's wrong with them."""
    if not isinstance(args, dict):
        raise ToolError("Arguments must be an object.")
    if extra := set(args) - set(tool.params):
        raise ToolError(f"{tool.name} takes no {', '.join(sorted(extra))}.")
    checked = {}
    for name, p in tool.params.items():
        value = args.get(name)
        if value is None or value == "":
            if p.required:
                raise ToolError(f"{tool.name} needs {name}.")
            continue
        if p.type == "integer" and isinstance(value, str) and value.strip().lstrip("-").isdigit():
            value = int(value)  # some clients send numbers as strings
        ok = {"string": isinstance(value, str), "integer": isinstance(value, int) and not isinstance(value, bool),
              "boolean": isinstance(value, bool)}[p.type]  # fmt: skip
        if not ok:
            raise ToolError(f"{name} must be a{'n' if p.type == 'integer' else ''} {p.type}.")
        if p.enum and value not in (allowed := p.enum()):
            raise ToolError(f"{name} must be one of: {', '.join(allowed)}.")
        checked[name] = value
    return checked


def _limit(value: int | None, default: int, most: int) -> int:
    return max(1, min(value or default, most))


def _said(m: Said) -> dict:
    info = {"who": m.who, "at": m.at, "text": m.text}
    if m.job_id:
        info["job_id"] = m.job_id
    return info


def _result(id: Any, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id, "result": result}


def _error(id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": message}}
