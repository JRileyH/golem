"""The web app at golem.<base domain>, and the health check.

Three tabs: Now, every job and what needs the Architect (now.py); Projects, a card each, each opening
its page of jobs beside the one being looked at (projectpage.py); and Settings (home.py), with
golem's modes (modes.py). Anyone can look at what's under way: each project's
jobs, each job's route and steps, each step's details (with the pictures of any options the Architect is
picking from), and where the time and usage go (insights.py).

Signed in with GOLEM_WEB_PASSWORD, it's how the Architect works with golem: asking for something on a
project's page (always a job of its own: bot.ask), replying to what a job asks and adding
notes, and the web app's own controls (control.py): skipping optional steps, reordering the
queue, pausing, stopping, a step's own model and effort, and modes (a request's, a project's
default, golem's). New projects start on the New project form (newproject.py).

The sign-in cookie is an expiry signed with a key made from a random secret in the
database and the password, so changing the password signs everyone out. It lasts 90
days on a device the Architect says to keep, 24 hours otherwise. It's HttpOnly and SameSite=Lax
(so a notification's link opens signed in), and changes must come from this site's own
pages (Origin check).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from typing import TYPE_CHECKING
from collections import deque
from dataclasses import replace
from datetime import UTC, datetime
from urllib.parse import parse_qs, quote

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Host, Route, Router

from . import agents, attachments, brand, config, gallery, home, insights, intake, kitrules, ledger, lint, mcp, memory, options, pages, plan, pwa, turns, upkeep
from . import now as now_page
from . import insightspage, jobhistory, kits, kitspage, memorypage, modes, newproject, pointing, projectpage, projectsettings, proposalspage, reports, reportspage, staged, stagedpage, stepreport, trials, trialspage, triage, widget
from .cards import fallback
from .config import Settings
from .control import Control, ControlError
from .deployer_client import DeployerError
from .events import Events
from .render import macros
from .github import GitHub, create_url, make_state, manifest_json, problems, state_ok
from .glance import Glance, merged
from .harness import OOM
from .live import LiveRuns
from .pages import LaneData, NavProject, SheetData
from .push import Push
from .scheduler import MAX_ATTEMPTS, Scheduler
from .store import ACTIVE, INTERNAL, LOOKS, TRIAGE, Job, Project, Proposal, Step, Store
from .talk import STATUS

if TYPE_CHECKING:
    from .bot import Bot

COOKIE = "golem_token"
TOKEN_SECONDS = 24 * 3600
KEEP_SECONDS = 90 * 24 * 3600  # on a device the Architect keeps signed in: their phone's home-screen app
PASSWORD_KEY = "web_password"  # kv: the password set from Settings, hashed, and the box's password it replaced
MAX_FAILURES = 10  # wrong passwords in FAILURE_WINDOW before sign-in is refused for a while
FAILURE_WINDOW = 15 * 60
UPLOADS = "uploads"  # in the state directory: a request's files, read and waiting for its job (attachments.stage)
FORM_ROOM = 1024 * 1024  # bytes a form with files may have beyond the files themselves: its fields, each part's headers
# A design doc is a worker's HTML on golem's own site, where the Architect is signed in. In a sandbox its
# origin is no one's (a request from it says Origin: null, which _same_site refuses), and it can
# run nothing and load nothing but what's in the file. golem-render-doc renders it the same way.
DOC_POLICY = (
    "sandbox; default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; "
    "form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
)


class Auth:
    def __init__(self, settings: Settings, store: Store, clock=time.time):
        self.settings = settings
        self.store = store
        self.clock = clock
        self.failures: deque[float] = deque()

    def secret(self) -> str:
        secret = self.store.get("web_secret")
        if not secret:
            secret = secrets.token_hex(32)
            self.store.put("web_secret", secret)
        return secret

    def key(self) -> bytes:
        """What sign-ins are signed with: a new password makes a new key, signing every device out."""
        current = chosen["hash"] if (chosen := self.chosen()) else self.settings.web_password
        return hashlib.sha256(f"{self.secret()}:{current}".encode()).digest()

    def chosen(self) -> dict | None:
        """The password set from Settings, if there is one and the box's (GOLEM_WEB_PASSWORD) is still
        the one it replaced: changing the box's password resets a forgotten one."""
        raw = self.store.get(PASSWORD_KEY)
        if not raw:
            return None
        stored = json.loads(raw)
        return stored if hmac.compare_digest(stored.get("replaces", ""), self._box()) else None

    def _box(self) -> str:
        return hmac.new(self.secret().encode(), self.settings.web_password.encode(), hashlib.sha256).hexdigest()

    def change_password(self, new: str) -> None:
        salt = secrets.token_hex(16)
        self.store.put(PASSWORD_KEY, json.dumps({"salt": salt, "hash": _scrypt(new, salt), "replaces": self._box()}))

    def expires(self, token: str | None) -> int:
        """When a valid sign-in ends, in seconds from now; 0 if it isn't one."""
        return int(token.partition(".")[0]) - int(self.clock()) if self.valid(token) else 0

    def token(self, seconds: int = TOKEN_SECONDS) -> str:
        expires = str(int(self.clock()) + seconds)
        return f"{expires}.{hmac.new(self.key(), expires.encode(), hashlib.sha256).hexdigest()}"

    def valid(self, token: str | None) -> bool:
        expires, _, signature = (token or "").partition(".")
        if not expires.isdigit() or int(expires) < self.clock():
            return False
        expected = hmac.new(self.key(), expires.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(signature, expected)

    def check_password(self, password: str) -> bool | None:
        """True or False; None while too many wrong guesses are recent."""
        now = self.clock()
        while self.failures and self.failures[0] < now - FAILURE_WINDOW:
            self.failures.popleft()
        if len(self.failures) >= MAX_FAILURES:
            return None
        chosen = self.chosen()
        if chosen and hmac.compare_digest(_scrypt(password, chosen["salt"]), chosen["hash"]):
            return True
        if not chosen and hmac.compare_digest(password.encode(), self.settings.web_password.encode()):
            return True
        self.failures.append(now)
        return False


def create_app(
    settings: Settings, store: Store, scheduler: Scheduler, bot: Bot | None = None, push: Push | None = None,
    github: GitHub | None = None,
) -> Starlette:
    auth = Auth(settings, store)
    github = github or GitHub(settings, scheduler.deployer)  # the box's GitHub App, as Settings shows and changes it
    push = push or Push(settings, store)
    control = Control(store, scheduler)
    live = LiveRuns()
    events = Events(store)
    agent_server = mcp.Server(settings, store, control, bot, live, lambda job: _state(store, job, plan.planned(settings, store, job)))
    secure = settings.base_domain != "localhost"
    # Cookies for every site golem serves (the widget's, a trial's): set on the domain they share. Locally, the browser's own rules.
    shared = settings.base_domain if "." in settings.base_domain else None

    def signed_in(request: Request) -> bool:
        return auth.valid(request.cookies.get(COOKIE))

    def visible_project(slug: str) -> Project | None:
        """One of the Architect's projects by slug; never golem's own (INTERNAL), which has no pages."""
        return store.project(slug) if slug != INTERNAL else None

    def colors() -> dict[str, int]:
        """Each project's color, 1-8, in the order they were made: it stays as others come and go."""
        made = sorted(store.projects(), key=lambda p: p.created_at)
        return {p.slug: i % 8 + 1 for i, p in enumerate(made)}

    def lane(job: Job | None, project: Project, position: int | None, signed: bool, ctx: dict) -> LaneData:
        steps = plan.planned(settings, store, job) if job else []
        current = plan.current(steps)
        lines, notes = [], []
        runs = store.runs(job.id) if job else []
        going = runs[-1] if runs and runs[-1]["outcome"] is None and job.state == "running" else None
        if job and current and current.kind == "agent" and job.state == "running":
            if going:
                lines = live.lines(going)
            notes = pages.read_notes(scheduler.progress_path(job))
        active = job is not None and job.state in ACTIVE
        return LaneData(
            project=project,
            job=job,
            steps=steps,
            state=_state(store, job, steps) if job else "idle",
            live=lines,
            notes=notes,
            skippable={s.position for s in steps if active and signed and control.skippable(job, s)},
            restorable={s.position for s in steps if active and signed and control.restorable(job, s)},
            position=position,
            site=settings.project_url(project.slug),
            repo=settings.repo_url(project.slug),
            color=ctx["colors"].get(project.slug, 1),
            etas=ctx["etas"].get(job.id, {}) if job else {},
            tallies=insights.per_step(store, job.id) if job else {},
            known=ctx["known"],
            glances=glances(runs, going),
        )

    def glances(runs: list[dict], going: dict | None) -> dict[int, Glance]:
        """Each step's runs at a glance (glance.py): kept once a run ended, read as it goes while it runs."""
        found: dict[int, list[Glance]] = {}
        for r in runs:
            g = live.glance(r, datetime.now(UTC)) if r is going else Glance.from_json(r.get("glance"))
            if r["step_id"] and g is not None:
                found.setdefault(r["step_id"], []).append(g)
        return {step_id: merged(gs) for step_id, gs in found.items()}

    def queue_order() -> list[Job]:
        """Unfinished jobs in the order the workers will take them, the running ones first."""
        jobs = store.jobs(ACTIVE)
        running = [j for j in jobs if j.state == "running"]
        ready = [j for j in jobs if j.state in ("queued", "parked") and not store.project(j.slug).paused]
        return running + ready

    def context(now: datetime) -> dict:
        """What every lane needs: the queue, colors, usual step times and the forecast. A running
        job is first in the queue, and so is each beside it: the job after them is second."""
        order = queue_order()
        known = insights.estimates(store)
        planned = [(j, plan.planned(settings, store, j)) for j in order]
        beside = {p.slug for p in store.projects() if p.parallel_jobs > 1}  # their changes overlap: roughly
        etas = {} if scheduler.paused else insights.forecast(planned, known, now, scheduler.workers, beside)
        extra = max(sum(j.state == "running" for j in order) - 1, 0)
        places = {j.id: 1 if j.state == "running" else i - extra for i, j in enumerate(order, start=1)}
        return {"order": places, "colors": colors(), "known": known, "etas": etas}

    def sheet_html(job: Job, step: Step, signed: bool) -> str:
        project = store.project(job.slug)
        now = datetime.now(UTC)
        ctx = context(now)
        data = lane(job, project, ctx["order"].get(job.id), signed, ctx)
        if step.state in ("running", "waiting") and step.kind == "agent" and not data.live:
            runs = [r for r in store.runs(job.id) if r["step_id"] == step.id and r["outcome"] is None]
            data.live = live.lines(runs[-1]) if runs else []
        runs = [r for r in store.runs(job.id) if step.id and r["step_id"] == step.id]
        engine = inherited = None
        block = plan.block_of(settings, store, job, step)
        if step.kind == "agent":
            engine = plan.engine(settings, store, project, step, block, job)
            inherited = plan.engine(settings, store, project, replace(step, model=None, effort=None), block, job)
        if step.kind == "agent":
            does = step.problem.splitlines()[0] if step.name in ("fix", "resolve") and step.problem else ""
            if not does and block:
                does = _first_paragraph(block.get("instructions") or "")
        elif step.kind == "script" and block:
            does = f"Runs `{block.get('command', '')}` in the job's checkout: it passes if that exits 0."
        else:
            does = pages.DOES.get(step.kind, "")
        href = pages.step_href(job, step)
        reportable = signed and stepreport.reportable(job, step)
        return pages.sheet(
            SheetData(
                lane=data,
                step=step,
                href=href,
                engine=engine,
                inherited=inherited,
                does=does,
                runs=runs,
                transcripts={r["id"]: live.transcript(r) for r in runs if r["outcome"] is not None},
                notes=(store.step_notes(step.id) if step.id else []) + (store.node_notes(job.id, step.node_id) if step.node_id else []),
                configurable=control.configurable(job, step),
                reportable=reportable,
                reporting=reportable and stepreport.under_way(store, step.id) is not None,
                reported=filed.id if reportable and (filed := stepreport.filed(store, step.id)) else None,
                memory=memory.stories(store.memory_events(job.id), store.job_memory_flags(job.id)) if signed and step.id else [],
                dev=settings.dev,
            ),
            signed,
            now,
        )

    def nav() -> list[NavProject]:
        """Every project for the sidebar, by name so each stays where it's looked for."""
        palette = colors()
        out = []
        for p in sorted(store.projects(), key=lambda p: p.name.lower()):
            job = store.active_job(p.slug)
            if p.parallel_jobs > 1:  # several changes: one waiting on the Architect shows first, then one working
                changes = store.change_jobs(p.slug, arms=True)
                job = next((j for j in changes if j.state == "waiting"), None) or next((j for j in changes if j.state == "running"), job)
            state = job.state if job and job.state in ("waiting", "running") and not p.paused else ""
            out.append(NavProject(p.slug, p.name, palette.get(p.slug, 1), state))
        return out

    def respond(request: Request, title: str, body: str, signed: bool, here: str = "",
                up: tuple[str, str] | None = None, subnav: str = "", parts: dict[str, str] | None = None, name: str = "") -> Response:  # fmt: skip
        """A page; or, for its script's refresh, the parts it asks for (a page in regions: pages.region)
        or the whole of its main part. `name` is what a Back link to it says, if not its title."""
        if parts is not None and "parts" in request.query_params:
            wanted = request.query_params["parts"].split(",")
            return JSONResponse({k: parts[k] for k in wanted if k in parts}, headers={"Cache-Control": "no-store"})
        if request.query_params.get("part") == "lanes":
            return HTMLResponse(body, headers={"Cache-Control": "no-store"})
        flash = request.query_params.get("msg", "")[:300]
        behind = signed and scheduler.upgrades.behind() > 0
        fixes = min(len(store.proposals(INTERNAL, ("open",))), triage.SHOWN_FIXES) if signed and settings.dev else 0  # golem's fixes to itself shown on Reports
        html = pages.page(title, body, signed, scheduler.paused, flash, here=here, up=up, subnav=subnav,
                          nav=nav(), behind=behind, version=events.version(), fixes=fixes, name=name)  # fmt: skip
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    def tabs(project: Project, here: str, signed: bool) -> str:
        """A project's tabs (pages.project_tabs), each with how many wait on the Architect in it."""
        counts = {}
        if signed:
            trial = trials.open_trial(store, project.slug)
            waiting = trial is not None and trial_rows([trial])[0][3] == "ready"
            counts = {"staged": stagedpage.ready(staged_items(project)), "trials": int(waiting), "proposals": len(store.proposals(project.slug, ("open",))),
                      "memory": len(store.memory_flags(project.slug, "project"))}  # fmt: skip
        return pages.project_tabs(project, colors().get(project.slug, 1), here, signed, counts)

    def staged_items(project: Project) -> list[staged.Item]:
        return [staged.item(j, store.steps(j.id)) for j in store.staged_jobs(project.slug)]

    def stage_why_not(project: Project) -> str:
        """Why the project's changes can't be staged, "" if they can (staged.why_not)."""
        live = store.card(project.slug) is not None
        return staged.why_not(project, live, live and trials.keeps_previews(scheduler.workspace.path(project.slug)))

    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "harness": settings.harness})

    async def event_stream(request: Request) -> Response:
        """Says when anything changed, for open pages to refresh then (events.py). Anyone's: it
        carries no data, only that the data moved."""
        return events.response()

    def job_lanes(signed: bool, now: datetime) -> tuple[list[LaneData], list[LaneData]]:
        """A lane for every unfinished job, in the queue's order, and for the latest finished ones."""
        ctx = context(now)
        order = ctx["order"]
        active = sorted(store.jobs(ACTIVE, limit=1000), key=lambda j: (order.get(j.id, 999), j.id))
        lanes_ = [lane(j, store.project(j.slug), order.get(j.id), signed, ctx) for j in active if visible_project(j.slug)]
        recent = [j for j in store.jobs(limit=60) if j.state not in ACTIVE and visible_project(j.slug)][: now_page.RECENT_SHOWN]
        finished = [lane(j, store.project(j.slug), None, signed, ctx) for j in recent]
        live.forget({r["id"] for j in active for r in store.runs(j.id)[-1:]})
        return lanes_, finished

    def flow_names() -> dict[str, str]:
        return {w.key: w.name for w in scheduler.library.all()}

    async def news() -> now_page.News:
        """What's true of golem right now (paused is the page's own banner), and what it said lately."""
        conditions = []
        if line := await github.news():
            conditions.append(line)
        if store.get("limit_notice") == "1":
            conditions.append("Out of Claude usage: jobs are parked and retry every 30 minutes.")
        if scheduler.upgrades.holding():
            conditions.append("Upgrading golem: nothing new starts until it's back.")
        return now_page.News(conditions, store.messages(STATUS, limit=5))

    async def index(request: Request) -> Response:
        """Now: every job golem has, what needs the Architect first."""
        signed = signed_in(request)
        now = datetime.now(UTC)
        active, finished = job_lanes(signed, now)
        waiting = {}
        if signed:
            for p in store.projects():
                if open_ := store.proposals(p.slug, ("open",)):
                    waiting[p.slug] = (p, open_)
            if settings.dev and (open_ := golems_fixes()):  # golem's fixes to itself (triage.py), a golem dev's to make
                waiting[INTERNAL] = (store.project(INTERNAL), open_)
        body = now_page.page(active, finished, waiting, await news(), flow_names(), signed, now)
        return respond(request, "golem", body, signed, here="now")

    async def projects_list(request: Request) -> Response:
        """Every project as a card, with its latest job's route: the busiest and latest first."""
        signed = signed_in(request)
        now = datetime.now(UTC)
        ctx = context(now)
        recent = store.jobs(limit=500)
        cards = []
        images = {}
        for project in store.projects():
            mine = [j for j in recent if j.slug == project.slug]
            job = store.active_job(project.slug, questions=False) or next((j for j in mine if j.start not in LOOKS), None) or (mine[0] if mine else None)
            cards.append(lane(job, project, ctx["order"].get(job.id) if job else None, signed, ctx))
            card = store.card(project.slug)
            if card and card.image:
                images[project.slug] = f"/cards/{card.image}?v={quote(card.updated_at)}"
        cards.sort(key=lambda x: (x.job is None or x.job.state not in ACTIVE, -(_dt_seconds(x.job.updated_at) if x.job else 0)))
        tags = {t.name: t.color for t in store.tags()}
        return respond(request, "Projects", now_page.projects(cards, flow_names(), tags, images, signed, now), signed, here="projects")

    def settings_tabs(here: str) -> str:
        return pages.page_tabs(pages.SETTINGS_TABS, here, "Settings")

    async def settings_page(request: Request) -> Response:
        """golem Settings' General tab (home.py)."""
        signed = signed_in(request)
        work = home.work_card(scheduler.paused, scheduler.workers, config.memory_cap(), config.oom_kills(), config.host_memory()) if signed else ""
        version = home.version_card(scheduler.upgrades) if signed else ""
        card = images = ""
        if signed and "parts" not in request.query_params:  # a refresh of the page's regions doesn't ask the deployer
            status = await github.status()
            card = home.github_card(status, create_url(settings.org, make_state(auth.key(), time.time())),
                                    manifest_json(settings, status.get("wanted") or {}), github.has_token)  # fmt: skip
            try:
                usage = await scheduler.deployer.images()
            except DeployerError as e:
                usage = {"error": str(e)}
            images = home.images_card(usage)
        return respond(request, "Settings", home.general(signed, work, version, card, images), signed, here="settings", subnav=settings_tabs("general"),
                       parts={"work": work, "golem": version})  # fmt: skip

    def to_settings(message: str) -> RedirectResponse:
        return _back({"back": "/settings#github"}, message)

    async def github_created(request: Request) -> Response:
        """Where GitHub sends the Architect back once they've created the App (github.py): with a one-time
        code, and the state Connect GitHub sent. The code goes to the deployer, which trades it for
        the App and keeps its key; then on to GitHub again, to install it on the org."""
        if not signed_in(request):
            return to_settings("Sign in, then Connect GitHub again.")
        if not state_ok(auth.key(), request.query_params.get("state", ""), time.time()):
            return to_settings("That didn't start from this page, or took over an hour: Connect GitHub again.")
        try:
            status = await github.connect(request.query_params.get("code", ""))
        except DeployerError as e:
            return to_settings(f"Couldn't connect GitHub: {e}")
        install = str(status.get("install_url", ""))
        if status.get("installed") or not install.startswith("https://github.com/"):
            return to_settings("GitHub is connected.")
        return RedirectResponse(install, status_code=303)

    async def github_installed(request: Request) -> Response:
        """Where GitHub sends the Architect back once they've installed the App. Nothing GitHub (or
        anyone) puts in this address is used: the deployer asks GitHub itself what's installed."""
        if not signed_in(request):
            return to_settings("Sign in to see GitHub's settings.")
        return to_settings(_github_said(await github.look_again()))

    async def modes_page(request: Request) -> Response:
        """golem Settings' Modes tab: every mode, and the one requests run in by default (home.py)."""
        signed = signed_in(request)
        body = home.modes_tab(modes.load(), store.get("default_mode") or "", signed)
        return respond(request, "Modes", body, signed, here="settings", subnav=settings_tabs("modes"))

    async def mode_page(request: Request) -> Response:
        """One mode, and what it's made of (home.mode_page)."""
        found = modes.load()
        m = found.get(request.path_params["key"])
        if m is None:
            return HTMLResponse("No such mode.", 404)
        signed, chosen = signed_in(request), store.get("default_mode") or ""
        default = m.key == (chosen if chosen in found else modes.DEFAULT)
        used_by = [(p.slug, p.name) for p in sorted(store.projects(), key=lambda p: p.name.lower()) if p.mode == m.key]
        return respond(request, m.name, home.mode_page(m, default, used_by, signed), signed, here="settings",
                       up=("/settings/modes", "Modes"), subnav=settings_tabs("modes"))  # fmt: skip

    async def kits_page(request: Request) -> Response:
        """golem Settings' Kits tab (kitspage.py): golem's kits and the installed ones, and installing one."""
        signed = signed_in(request)
        try:
            found, problem = kits.load(), "; ".join(f"{k}: {why}" for k, why in kits.broken().items())
        except kits.KitError as e:
            found, problem = {}, str(e)
        on = {k: [p.name for p in store.projects() if p.kit == k] for k in found}
        body = kitspage.tab(list(found.values()), on, signed, problem)
        return respond(request, "Kits", body, signed, here="settings", subnav=settings_tabs("kits"))

    async def kit_page(request: Request) -> Response:
        """One kit, and what it's made of (kitspage.page)."""
        kit = kits.load().get(request.path_params["key"])
        if kit is None:
            return HTMLResponse("No such kit.", 404)
        on = [(p.slug, p.name) for p in sorted(store.projects(), key=lambda p: p.name.lower()) if p.kit == kit.key]
        return respond(request, kit.name, kitspage.page(kit, on, signed_in(request)), signed_in(request), here="settings",
                       up=("/settings/kits", "Kits"), subnav=settings_tabs("kits"))  # fmt: skip

    async def tags_page(request: Request) -> Response:
        """golem Settings' Tags tab (home.tags_card)."""
        signed = signed_in(request)
        body = home.tags_card(store.tags(), store.tag_counts(), signed)
        return respond(request, "Tags", body, signed, here="settings", subnav=settings_tabs("tags"))

    async def agents_page(request: Request) -> Response:
        """golem Settings' Agents tab (home.agents_tab)."""
        signed = signed_in(request)
        keys = home.agent_keys(store.agent_keys(), settings.url("golem") + "/mcp") if signed else ""
        body = home.agents_tab(keys, settings.url("golem") + "/mcp", signed)
        return respond(request, "Agents", body, signed, here="settings", subnav=settings_tabs("agents"), parts={"keys": keys} if signed else None)

    async def make_agent_key(request: Request) -> Response:
        """A new key, shown on the page this once: answered here, not redirected, so it's never in an address."""
        form = await _form(request)
        form["back"] = "/settings/agents"
        if not signed_in(request) or not _same_site(request):
            return _back(form, "Sign in first.")
        made, said = None, ""
        try:
            made = agents.make(store, form.get("name", ""), form.get("level", ""))
        except agents.AgentKeyError as e:
            said = str(e)
        endpoint = settings.url("golem") + "/mcp"
        body = home.agents_tab(home.agent_keys(store.agent_keys(), endpoint, said), endpoint, True, made)
        response = respond(request, "Agents", body, True, here="settings", subnav=settings_tabs("agents"))
        response.headers["Cache-Control"] = "no-store"
        return response

    async def step_page(request: Request) -> Response:
        step = store.step(request.path_params["step_id"])
        if step is None:
            return HTMLResponse("No such step.", 404)
        return show_step(request, store.job(step.job_id), step)

    async def planned_page(request: Request) -> Response:
        """A step of a job that hasn't started, by position (it's stored once the job starts)."""
        job = store.job(request.path_params["job_id"])
        if job is None:
            return HTMLResponse("No such job.", 404)
        position = request.path_params["position"]
        step = next((s for s in plan.planned(settings, store, job) if s.position == position), None)
        if step is None:
            return HTMLResponse("No such step.", 404)
        return show_step(request, job, step)

    def show_step(request: Request, job: Job, step: Step) -> Response:
        signed = signed_in(request)
        body = sheet_html(job, step, signed)
        if request.query_params.get("part") == "sheet":
            return HTMLResponse(body, headers={"Cache-Control": "no-store"})
        body = macros("web.html").step_page(body, projectpage.href(job))
        project = visible_project(job.slug)
        if project is None:  # one of golem's own jobs (its triage): shown with its reports
            return respond(request, plan.label(step), body, signed, here="reports", up=("/reports", "Reports"))
        return respond(request, plan.label(step), body, signed, here=job.slug, up=(projectpage.href(job), f"Job #{job.id}"),
                       subnav=tabs(project, "", signed))  # fmt: skip

    async def insights_page(request: Request) -> Response:
        signed = signed_in(request)
        raw = request.query_params.get("days", "30")
        days = int(raw) if raw.isdigit() and 0 < int(raw) <= 3650 else None
        since = insights.window(days)
        report = insights.report(store, since, days)
        filed = {f.key: found for f in report.findings if (found := store.report_by_fingerprint(insights.REPORTED + f.key))}
        tried = [r for r in trial_rows(trials.listed(store)) if r[0].created_at >= since and visible_project(r[0].slug)]
        body = insightspage.page(report, days, signed, filed, dev=settings.dev) + trialspage.across(tried)
        return respond(request, "Insights", body, signed, here="insights")

    async def reports_page(request: Request) -> Response:
        """Reports about golem itself, from its workers and its own incidents (reportspage.py)."""
        signed = signed_in(request)
        if not signed:
            body = pages.signin_card("/reports")
        elif not settings.dev:  # anyone else's box: no triage or fixes, Send to maintainers instead
            state = request.query_params.get("state", "new")
            state = state if state in dict(reportspage.SENT_STATES) else ""
            source = request.query_params.get("source", "")
            source = source if source in reports.SOURCES else ""
            rows = store.reports((state,) if state else None, source, limit=reportspage.SHOWN)
            channel = (scheduler.upgrades.version() or {}).get("branch", "")
            body = reportspage.maintainers_page(rows, state, source, datetime.now(UTC), settings.source, channel)
        else:
            state = request.query_params.get("state", "new")
            state = state if state in reports.STATES else ""
            source = request.query_params.get("source", "")
            source = source if source in reports.SOURCES else ""
            rows = store.reports((state,) if state else None, source, limit=reportspage.SHOWN)
            waiting = {p.id for p in store.proposals(INTERNAL, ("open",))}
            listed = [r for r in rows if r.proposal_id not in waiting]  # those on a waiting fix are folded on its card (docs/ux R9)
            body = reportspage.page(listed, state, source, datetime.now(UTC), triage_info(), len(rows) - len(listed))
        return respond(request, "Reports", body, signed, here="reports")

    def trial_rows(trials_: list) -> list[tuple]:
        """Each trial with its project, its arms and where it stands (trials.state)."""
        rows = []
        for trial in trials_:
            arms = store.arms(trial.id)
            rows.append((trial, store.project(trial.slug), arms, trials.state(trial, arms, {j.id: store.steps(j.id) for j in arms})))
        return rows

    async def trials_page(request: Request) -> Response:
        """Where the list of every trial was: it's Insights' now (trialspage.across)."""
        return RedirectResponse("/insights#trials", 303)

    async def trial_page(request: Request) -> Response:
        """A trial's old address: it lives under its project now."""
        trial = store.trial(request.path_params["trial_id"])
        if trial is None or visible_project(trial.slug) is None:
            return HTMLResponse("No such trial.", 404)
        return RedirectResponse(trials.address(trial.slug, trial.id), 303)

    async def project_trials(request: Request) -> Response:
        """A project's Trials tab (trialspage.py)."""
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        signed = signed_in(request)
        rows = [(trial, arms, status) for trial, _, arms, status in trial_rows(trials.listed(store, project.slug))]
        since = store.get(trials.SINCE) or ""
        return respond(request, f"{project.name}: trials", trialspage.index(project, rows, since), signed, here=project.slug,
                       up=(f"/p/{project.slug}", project.name), subnav=tabs(project, "trials", signed))  # fmt: skip

    async def project_trial(request: Request) -> Response:
        """A trial's arms side by side, and the Architect's pick (trialspage.py), under its project."""
        project = visible_project(request.path_params["slug"])
        trial = store.trial(request.path_params["trial_id"])
        if project is None or trial is None or trial.slug != project.slug:
            return HTMLResponse("No such trial.", 404)
        signed, now = signed_in(request), datetime.now(UTC)
        arms = store.arms(trial.id)
        steps = {j.id: store.steps(j.id) for j in arms}
        sides = [trials.side(j, steps[j.id], store.runs(j.id), now) for j in arms]
        part = trialspage.page(trial, sides, trials.state(trial, arms, steps), signed, now)
        return respond(request, f"Trial {trial.id}", pages.region("trial", part), signed, here=project.slug,
                       up=(f"/p/{project.slug}/trials", "Trials"), subnav=tabs(project, "trials", signed), parts={"trial": part})  # fmt: skip

    async def staged_view(request: Request) -> Response:
        """See a staged change's preview (or with ?live, the live site again): the cookie that says
        which, for the project's address on the domain golem's sites share, then the site (staged.py)."""
        job = store.job(request.path_params["job_id"])
        if job is None or not job.staged or visible_project(job.slug) is None:
            return HTMLResponse("No such staged change.", 404)
        response = RedirectResponse(settings.project_url(job.slug), 303)
        domain = settings.base_domain if "." in settings.base_domain else None  # localhost: the browser's own rules
        if "live" in request.query_params:
            response.delete_cookie(trials.cookie(job.slug), domain=domain, path="/")
        else:
            response.set_cookie(trials.cookie(job.slug), staged.variant(job), max_age=7 * 86400, domain=domain, path="/", samesite="lax", secure=secure)
        return response

    async def trial_view(request: Request) -> Response:
        """See an arm's preview, or the live site: the cookie that says which, for the project's
        address (on the whole domain golem's sites share), then the site. Not a secret: anyone
        who guessed the cookie would see a preview, and nothing more (trials.py)."""
        trial, which = store.trial(request.path_params["trial_id"]), request.path_params["which"]
        if trial is None or which not in (*trials.ARMS, "live"):
            return HTMLResponse("No such trial.", 404)
        response = RedirectResponse(settings.project_url(trial.slug), 303)
        domain = settings.base_domain if "." in settings.base_domain else None  # localhost: the browser's own rules
        name = trials.cookie(trial.slug)
        if which == "live":
            response.delete_cookie(name, domain=domain, path="/")
        else:
            response.set_cookie(name, f"t{trial.id}{which}", max_age=7 * 86400, domain=domain, path="/", samesite="lax", secure=secure)
        return response

    async def trial_csv(request: Request) -> Response:
        """A trial's arms in compare.py's CSV: what was said is in it, so signed in only."""
        trial = store.trial(request.path_params["trial_id"])
        if trial is None:
            return HTMLResponse("No such trial.", 404)
        if not signed_in(request):
            return _back({"back": trials.address(trial.slug, trial.id)}, "Sign in (Settings) to download a trial.")
        headers = {"Content-Disposition": f"attachment; filename=trial-{trial.id}.csv", "Cache-Control": "no-store"}
        return Response(trials.csv(store, settings, trial), media_type="text/csv; charset=utf-8", headers=headers)

    def triage_info() -> reportspage.Triage:
        """golem's triage of the reports about itself, for the Reports page (triage.py)."""
        jobs = []
        for job in store.jobs_from(TRIAGE, limit=5)[::-1]:
            runs = store.runs(job.id)
            step = next((s.id for s in store.steps(job.id) if s.kind == "agent"), None)
            jobs.append((job, sum(r["cost_usd"] or 0 for r in runs), step))
        backlog, taken = triage.ranked(store), store.taken_fixes()
        decided = [p for p in store.proposals(INTERNAL, ("accepted", "rejected"), limit=20) if p not in taken]
        return reportspage.Triage(
            store.get("triage") == triage.ON, jobs, backlog[: triage.SHOWN_FIXES], decided, store.get("triage_mode") or "",
            tuple(mode_choices()), {p.id: store.proposal_reports(p.id) for p in backlog}, backlog[triage.SHOWN_FIXES :], taken,
            store.digest(INTERNAL),
        )

    def golems_fixes() -> list[Proposal]:
        """golem's fixes to itself awaiting the Architect: the top of the backlog (triage.ranked)."""
        return triage.ranked(store)[: triage.SHOWN_FIXES]

    async def fix_page(request: Request) -> Response:
        """A fix to golem the Architect took from its triage: the prompt for a Claude Code session in golem's repo."""
        p = store.proposal(request.path_params["proposal_id"])
        if p is None or p.slug != INTERNAL or not settings.dev:  # golem's fixes are its maintainers' to make
            return HTMLResponse("No such proposal.", 404)
        if not signed_in(request):
            body = pages.signin_card(f"/reports/proposals/{p.id}")
        else:
            prompt = triage.fix_prompt(p, store.proposal_reports(p.id), settings.url("golem"), scheduler.version())
            body = reportspage.fix_page(p, prompt)
        return respond(request, f"{triage.name(p)}: {p.title}", body, signed_in(request), here="reports", up=("/reports", "Reports"))

    async def projects_page(request: Request) -> Response:
        """Every live project as a card, for anyone (gallery.py)."""
        palette, tags = colors(), {t.name: t for t in store.tags()}
        entries = []
        for project, live_at in store.live_projects():
            card = store.card(project.slug) or fallback(project)
            image = f"/cards/{card.image}?v={quote(card.updated_at)}" if card.image else None
            entries.append(
                gallery.Entry(project, card, settings.project_url(project.slug), image, live_at, palette.get(project.slug, 1),
                              tags.get(project.tag))  # fmt: skip
            )
        html = gallery.page(entries, datetime.now(UTC), settings.org, list(tags.values()))
        return HTMLResponse(html, headers={"Cache-Control": "public, max-age=60"})

    async def card_image(request: Request) -> Response:
        name = request.path_params["name"]
        card = store.card(name.removesuffix(".jpg"))
        path = scheduler.cards.image_path(card) if card else None
        if path is None or path.name != name or not path.is_file():
            return Response("No such image.", 404)
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})

    async def option_image(request: Request) -> Response:
        """A picture of an option, or a design round's doc (options.collect and collect_design made
        the copies). Only those names, never sniffed as anything else; a doc in a sandbox (DOC_POLICY)."""
        name = request.path_params["name"]
        path = options.folder(settings, request.path_params["job_id"]) / name
        if options.is_doc(name) and path.is_file():
            headers = {"Content-Security-Policy": DOC_POLICY, "X-Content-Type-Options": "nosniff",
                       "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache"}  # fmt: skip
            return FileResponse(path, media_type="text/html; charset=utf-8", headers=headers)
        if not options.is_image(name) or not path.is_file():
            return Response("No such image.", 404)
        headers = {"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"}
        return FileResponse(path, media_type=options.IMAGE_TYPES[path.suffix], headers=headers)

    async def job_file(request: Request) -> Response:
        """One of the files attached to a job's request (attachments.py): the signed-in Architect's alone.
        Pictures and PDFs open in the browser; anything else downloads, never sniffed as something else."""
        if not signed_in(request):
            return Response("Sign in to open it.", 403)
        job = store.job(request.path_params["job_id"])
        found = attachments.served(job.files, request.path_params["name"]) if job else None
        path = attachments.folder(settings.job_logs(job.id)) / found.name if job and found else None
        if path is None or not path.is_file():
            return Response("No such file.", 404)
        headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600", "Referrer-Policy": "no-referrer"}
        if found.kind == "image" and found.format in attachments.IMAGE_TYPES:
            return FileResponse(path, media_type=attachments.IMAGE_TYPES[found.format], headers=headers | {"Content-Security-Policy": "sandbox"})
        if found.kind == "pdf":
            return FileResponse(path, media_type="application/pdf", headers=headers, filename=found.name, content_disposition_type="inline")
        return FileResponse(path, media_type="application/octet-stream", headers=headers, filename=found.name)

    def mode_choices() -> list[tuple[str, str]]:
        return [(key, mode.name) for key, mode in modes.load().items()]

    def picks() -> projectpage.Picks:
        return projectpage.Picks([(w.key, w.name) for w in scheduler.library.choices(("change", "look"))], mode_choices())

    def project_view(request: Request, project: Project, job: Job | None) -> Response:
        """A project's page, open on `job` (else the one it opens on: projectpage.chosen). A job
        asked for by its address is the side a phone shows; the project's address shows its list."""
        signed = signed_in(request)
        now = datetime.now(UTC)
        ctx = context(now)
        search, every = jobhistory.Search.of(request.query_params), store.job_list(project.slug)
        flows_ = flow_names()
        if search.asked:  # what the search found, a page of it (jobhistory.py)
            found = jobhistory.find(project, every, search)
            jobs, count, footer = found.jobs, found.count, projectpage.pager(project.slug, found)
        else:  # the latest, and any older one still under way
            jobs = store.project_jobs(project.slug, limit=projectpage.JOBS_SHOWN)
            listed = {j.id for j in jobs}
            older = [j for j in store.jobs(ACTIVE, limit=1000) if j.slug == project.slug and j.id not in listed]
            jobs, count = sorted(jobs + older, key=lambda j: (j.created_at, j.id), reverse=True), ""
            footer = macros("web.html").all_jobs(project.slug, len(every)) if len(every) > len(jobs) else ""
        focus = "job" if job else "list"
        job = job or projectpage.chosen(jobs)
        lanes_ = [lane(j, project, ctx["order"].get(j.id), signed, ctx) for j in jobs]
        open_ = next((x for x in lanes_ if job and x.job.id == job.id), None) or (lane(job, project, ctx["order"].get(job.id), signed, ctx) if job else None)
        query = search.query() if search.asked else ""
        parts = {
            "jobs": projectpage.jobs_part(lanes_, job.id if job else None, flows_, now, count=count, footer=footer, query=query, search=search),
            "proposals": projectpage.proposals_part(project, store.proposals(project.slug, ("open",))) if signed else "",
        }
        details = ""
        if job:
            parts["head"] = projectpage.head_part(open_, flows_, signed, now, ledger.row(job, store.steps(job.id), store.runs(job.id)))
            parts["steps"] = projectpage.steps_part(open_, signed, now, store.steps(job.id))
            parts["activity"] = projectpage.activity_part(store.job_messages(job.id) if signed else [], signed)
            told = memory.stories(store.memory_events(job.id), store.job_memory_flags(job.id)) if signed else []
            parts["memory"] = projectpage.memory_part(job, store.steps(job.id), told)
            details = projectpage.details(job, store.runs(job.id), signed)
            live.forget({r["id"] for r in store.runs(job.id)[-1:]} if job.state in ACTIVE else set())
        links = {"Site": settings.project_url(project.slug), "Repo": settings.repo_url(project.slug)}
        body = projectpage.layout(project, parts, open_, signed, picks(), focus, details, links, jobhistory.form(project, every, search, flows_),
                                  ships=not stage_why_not(project))  # fmt: skip
        up = (f"/p/{project.slug}", project.name) if focus == "job" else ("/p", "Projects")
        return respond(request, project.name, body, signed, here=project.slug, up=up, subnav=tabs(project, "jobs", signed), parts=parts,
                       name=plan.title(job) if job and focus == "job" else "")  # fmt: skip

    async def project_page(request: Request) -> Response:
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        return project_view(request, project, None)

    async def project_job_page(request: Request) -> Response:
        project = visible_project(request.path_params["slug"])
        job = store.job(request.path_params["job_id"])
        if project is None or job is None or job.slug != project.slug:
            return HTMLResponse("No such job.", 404)
        return project_view(request, project, job)

    async def project_jobs_page(request: Request) -> Response:
        """Where All jobs was: its search is the Jobs tab's now (jobhistory.py), so the same search there."""
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        return RedirectResponse(f"/p/{project.slug}" + (jobhistory.Search.of(request.query_params).query() or "?q="), 303)

    async def project_ask(request: Request) -> Response:
        """A request on a project's page: always a job of its own (bot.ask), with any files attached (attachments.py)."""
        form, files, wrong = await _with_files(request, signed_in(request) and _same_site(request))
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        form["back"] = f"/p/{project.slug}"
        if not signed_in(request) or not _same_site(request):
            return _back(form, "Sign in first.")
        if not bot:
            return _back(form, "golem can't take that here.")
        if wrong:
            return _back(form, wrong)
        text = form.get("text", "").strip()[:8000]
        mode, compare, release = form.get("mode", "auto"), form.get("compare", ""), form.get("release", "")
        if release not in ("", "staged", "live"):
            return _back(form, "Ship it staged or straight to live.")
        if not text:
            return _back(form, "Write something first.")
        if mode not in ("auto", "") and mode not in modes.load():
            return _back(form, f"There's no mode called {mode}.")
        if compare and compare not in modes.load():
            return _back(form, f"There's no mode called {compare}.")
        if compare and (going := trials.open_trial(store, project.slug)):
            return _back(form, f"Trial {going.id} on {project.name} is waiting for your pick: one trial at a time on a project.")
        staged = await attachments.stage(files, settings.state_dir / UPLOADS) if files else None
        try:
            jobs = await bot.ask_jobs(project, text, workflow=form.get("workflow", ""), mode=None if mode == "auto" else mode, compare=compare,
                                      release=release, files=staged)  # fmt: skip
        finally:
            attachments.drop(staged)
        job = jobs[0]
        if job.trial:
            arms = store.arms(job.trial)
            return _back({"back": trials.address(project.slug, job.trial)}, f"Started trial {job.trial}: jobs {' and '.join(f'#{j.id}' for j in arms)}.")
        unasked = " It's a question, so there's nothing to compare." if compare else ""
        return _back({"back": projectpage.href(job)}, f"{started(jobs)}{unasked}")

    def kit_standing(project: Project) -> projectsettings.KitStanding:
        """Where the project stands with its kit, from its checkout of main."""
        found = kits.get(project.kit) if project.kit and project.kit != kits.NONE else None
        others = [k for k in kits.load().values() if k.starter is not None and k.key != project.kit] if project.kit else []
        root = scheduler.workspace.path(project.slug)
        if found is None or found.starter is None or not root.is_dir():
            return projectsettings.KitStanding(found, others=others)
        checkout = lint.Checkout(root, lint.files(root), "")
        return projectsettings.KitStanding(found, kitrules.off_kit_share(checkout, found), kitrules.extras(found, checkout), others)

    async def project_settings(request: Request) -> Response:
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        signed = signed_in(request)
        if not signed:
            return _back({"back": f"/p/{project.slug}"}, "Sign in (Settings) to change a project.")
        page = projectsettings.page(project, [t.name for t in store.tags()], modes=mode_choices(), standing=kit_standing(project))
        return respond(request, f"{project.name}: settings", page, signed, here=project.slug, up=(f"/p/{project.slug}", project.name),
                       subnav=tabs(project, "settings", signed))  # fmt: skip

    async def project_staged(request: Request) -> Response:
        """A project's Staged tab (stagedpage.py)."""
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        signed = signed_in(request)
        body = stagedpage.page(project, staged_items(project), stage_why_not(project), signed)
        return respond(request, f"{project.name}: staged", body, signed, here=project.slug, up=(f"/p/{project.slug}", project.name),
                       subnav=tabs(project, "staged", signed))  # fmt: skip

    async def project_memory(request: Request) -> Response:
        """A project's Memory tab (memorypage.py)."""
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        signed, slug = signed_in(request), project.slug
        entries = memory.load(scheduler.workspace.path(slug) / memory.FOLDER, "project") if signed else []  # as on main
        body = memorypage.page(
            project, entries, store.memory_signals(slug, "project"), store.memory_flags(slug, "project") if signed else [],
            store.memory_tombstones(slug, "project") if signed else {}, store.upkeeps(slug, limit=20) if signed else [],
            store.project_memory_events(slug, "project") if signed else [], store.get("upkeep_at") or upkeep.AT, signed, datetime.now(UTC),
            settings.repo_url(slug), store.pending_upkeep(slug) if signed else None,
        )  # fmt: skip
        return respond(request, f"{project.name}: memory", body, signed, here=slug, up=(f"/p/{slug}", project.name),
                       subnav=tabs(project, "memory", signed))  # fmt: skip

    async def project_proposals(request: Request) -> Response:
        """A project's Proposals tab (proposalspage.py)."""
        project = visible_project(request.path_params["slug"])
        if project is None:
            return HTMLResponse("No such project.", 404)
        signed = signed_in(request)
        waiting = store.proposals(project.slug, ("open",)) if signed else []
        decided = store.proposals(project.slug, ("accepted", "rejected"), limit=20) if signed else []
        body = proposalspage.page(project, waiting, decided, mode_choices(), signed, store.digest(project.slug), datetime.now(UTC))
        return respond(request, f"{project.name}: proposals", body, signed, here=project.slug, up=(f"/p/{project.slug}", project.name),
                       subnav=tabs(project, "proposals", signed))  # fmt: skip

    # --- making a project (newproject.py) ------------------------------------

    def new_choices() -> newproject.Choices:
        flows_ = scheduler.library.choices(("new",))
        fallback = scheduler.library.fallback("new")
        return newproject.Choices([(w.key, w.name, " ".join(w.ingest.split())) for w in flows_], fallback.key if fallback else "",
                                  mode_choices(), [t.name for t in store.tags()], settings.org,
                                  [(k.key, k.name, k.for_) for k in kits.load().values()])  # fmt: skip

    def new_page(request: Request, new: newproject.Filled | None = None, adopting: newproject.Filled | None = None, status: int = 200) -> Response:
        signed = signed_in(request)
        if not signed:
            return _back({"back": "/settings"}, "Sign in to start a project.")
        response = respond(request, "New project", newproject.page(new_choices(), new, adopting), signed, here="new", up=("/p", "Projects"))
        response.status_code = status
        return response

    def picked_mode(value: str, errors: dict[str, str]) -> str | None:
        """A form's mode: "" for golem's default, else one of golem's (modes.py)."""
        if value in ("auto", ""):
            return ""
        if value not in modes.load():
            errors["mode"] = f"There's no mode called {value}."
        return value

    async def new_form(request: Request) -> Response:
        return new_page(request)

    async def new_create(request: Request) -> Response:
        """The New project form: a project as the Architect named it, and its first job (bot.new_project), with any
        files attached (attachments.py)."""
        form, files, wrong = await _with_files(request, signed_in(request) and _same_site(request))
        if not signed_in(request) or not _same_site(request):
            return _back({"back": "/new"}, "Sign in first.")
        if not bot:
            return _back({"back": "/"}, "golem can't make projects here.")
        if wrong:
            return new_page(request, newproject.Filled(form, {"files": wrong}), status=400)
        name, idea = " ".join(form.get("name", "").split())[:60], form.get("idea", "").strip()[:8000]
        slug = (form.get("slug", "").strip().lower() or intake.slugify(name)) if name or form.get("slug") else ""
        errors: dict[str, str] = {}
        if not name:
            errors["name"] = "Name it."
        if not idea:
            errors["idea"] = "Say what it's for."
        if slug and not intake.valid_slug(slug):
            errors["slug"] = "An address is 2 to 31 lowercase letters, digits and hyphens, and not a reserved word."
        elif slug and await bot.slug_taken(slug):
            errors["slug"] = f"{slug} is taken, by a project or a repo. {await intake.unique_slug(slug, bot.slug_taken)} is free."
        mode = picked_mode(form.get("mode", "auto"), errors)
        if (kit := form.get("kit", "")) and kit not in kits.load():
            errors["kit"] = f"There's no kit called {kit}."
        if errors:
            if files:  # a browser never fills a file field in again
                errors["files"] = "Attach the files again."
            return new_page(request, newproject.Filled(form, errors), status=400)
        args = {"slug": slug, "workflow": form.get("workflow", ""), "tag": form.get("tag", ""), "kit": kit}
        staged = await attachments.stage(files, settings.state_dir / UPLOADS) if files else None
        try:
            job = await bot.new_project(name, idea, mode=mode, files=staged, **args)
        except ValueError:
            errors = {"slug": f"{slug} was just taken. Try another."} | ({"files": "Attach the files again."} if files else {})
            return new_page(request, newproject.Filled(form, errors), status=400)
        finally:
            attachments.drop(staged)
        return _back({"back": projectpage.href(job)}, f"Started {name}: {plan.title(job)}.")

    async def new_adopt(request: Request) -> Response:
        """Adopting a repo golem didn't make (bot.adopt): what's in the way, if anything, comes back here."""
        form = await _form(request)
        if not signed_in(request) or not _same_site(request):
            return _back({"back": "/new"}, "Sign in first.")
        if not bot:
            return _back({"back": "/"}, "golem can't adopt repos here.")
        errors: dict[str, str] = {}
        repo = form.get("repo", "").strip().lower()
        if not repo:
            errors["repo"] = "Which repo?"
        mode = picked_mode(form.get("mode", "auto"), errors)
        if errors:
            return new_page(request, adopting=newproject.Filled(form, errors), status=400)
        job, said = await bot.adopt(repo, form.get("words", ""), name=form.get("name", ""), mode=mode, tag=form.get("tag", ""))
        if job is None:
            return new_page(request, adopting=newproject.Filled(form, {"": said}), status=400)
        return _back({"back": projectpage.href(job)}, said)

    # --- the installable app and its notifications (pwa.py, push.py) ---------

    async def manifest(request: Request) -> Response:
        return JSONResponse(pwa.manifest(), media_type="application/manifest+json")

    async def icon(request: Request) -> Response:
        size = request.path_params["size"]
        if size not in pwa.ICON_SIZES:
            return Response("No such icon.", 404)
        png = pwa.icon(size, light=request.url.path.endswith("-light.png"))
        # Kept for good at its versioned URL (pwa.version); an hour at any other.
        keep = "public, max-age=31536000, immutable" if request.query_params.get("v") == pwa.version() else "public, max-age=3600"
        return Response(png, media_type="image/png", headers={"Cache-Control": keep})

    async def favicon(request: Request) -> Response:
        return Response(brand.FAVICON, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})

    async def font(request: Request) -> Response:
        name = request.path_params["name"]
        if name not in pages.FONT_FILES:
            return Response("No such font.", 404)
        return FileResponse(pages.FONTS / name, media_type="font/woff2", headers={"Cache-Control": "public, max-age=31536000, immutable"})

    async def service_worker(request: Request) -> Response:
        return Response(pwa.service_worker(), media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    async def push_key(request: Request) -> Response:
        return JSONResponse({"key": push.public_key()})

    async def push_change(request: Request) -> Response:
        """Turning notifications on or off for a device, or sending it a test. Signed in, from this site."""
        if not signed_in(request) or not _same_site(request):
            return JSONResponse({"error": "Sign in first."}, 403)
        try:
            body = json.loads((await request.body())[:10_000] or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return JSONResponse({"error": "Expected JSON."}, 400)
        match request.path_params["what"]:
            case "subscribe":
                endpoint, keys = body.get("endpoint"), body.get("keys") or {}
                if not (isinstance(endpoint, str) and endpoint.startswith("https://") and isinstance(keys, dict)
                        and isinstance(keys.get("p256dh"), str) and isinstance(keys.get("auth"), str)):  # fmt: skip
                    return JSONResponse({"error": "That isn't a push subscription."}, 400)
                store.add_subscription(endpoint, {"p256dh": keys["p256dh"], "auth": keys["auth"]}, str(body.get("label", ""))[:200])
            case "unsubscribe":
                store.forget_subscription(str(body.get("endpoint", "")))
            case "test":
                sent = await push.to_all({"title": "golem", "body": "Notifications work.", "url": "/", "tag": "test"})
                return JSONResponse({"sent": sent})
            case _:
                return JSONResponse({"error": "No such thing."}, 404)
        return JSONResponse({"ok": True})

    async def job_page(request: Request) -> Response:
        """Where a job's page was: it's its project's page, open on it, now."""
        job = store.job(request.path_params["job_id"])
        if job is None or store.project(job.slug) is None:
            return HTMLResponse("No such job.", 404)
        return RedirectResponse(projectpage.href(job), 302)

    async def login(request: Request) -> Response:
        form = await _form(request)
        if not _same_site(request):
            return HTMLResponse("Sign in on golem's own pages.", 403)
        ok = auth.check_password(form.get("password", ""))
        if ok is None:
            return _back(form, "Too many wrong passwords. Try again in a while.")
        if not ok:
            return _back(form, "Wrong password.")
        seconds = KEEP_SECONDS if form.get("keep") else TOKEN_SECONDS
        response = _back(form, "Signed in for 90 days on this device." if form.get("keep") else "Signed in for 24 hours.")
        response.set_cookie(COOKIE, auth.token(seconds), max_age=seconds, httponly=True, samesite="lax", secure=secure)
        show_widget(response, seconds)  # golem's apps show the Architect the widget on this device (widget.py)
        return response

    async def change_password(request: Request) -> Response:
        """A new password, from Settings: every other device is signed out, this one stays signed in."""
        form = await _form(request)
        token = request.cookies.get(COOKIE)
        if not _same_site(request) or not auth.valid(token):
            return HTMLResponse("Sign in on golem's own pages.", 403)
        ok = auth.check_password(form.get("current", ""))
        new = form.get("new", "")
        if ok is None:
            return _back(form, "Too many wrong passwords. Try again in a while.")
        if not ok:
            return _back(form, "Wrong current password.")
        if len(new) < home.MIN_PASSWORD:
            return _back(form, f"The new password needs at least {home.MIN_PASSWORD} characters.")
        if new != form.get("repeat", ""):
            return _back(form, "The new passwords don't match.")
        left = auth.expires(token)
        auth.change_password(new)
        response = _back(form, "Password changed. Every other device is signed out.")
        response.set_cookie(COOKIE, auth.token(left), max_age=left, httponly=True, samesite="lax", secure=secure)
        return response

    async def logout(request: Request) -> Response:
        response = _back(await _form(request), "Signed out.")
        response.delete_cookie(COOKIE, httponly=True, samesite="lax", secure=secure)
        show_widget(response, 0)
        return response

    def show_widget(response: Response, seconds: int) -> None:
        """Whether golem's apps load the widget in this browser: a flag for every site on the
        domain, not a secret (the widget asks golem, with its own sign-in, what to show)."""
        if seconds:
            response.set_cookie(widget.COOKIE, "1", max_age=seconds, domain=shared, path="/", samesite="lax", secure=secure)
        else:
            response.delete_cookie(widget.COOKIE, domain=shared, path="/", samesite="lax", secure=secure)

    async def widget_js(request: Request) -> Response:
        """What golem's apps load: nothing happens without the widget's cookie (widget.py)."""
        headers = {"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"}
        return Response(widget.script(settings.url("golem")), media_type="text/javascript; charset=utf-8", headers=headers)

    async def widget_page(request: Request) -> Response:
        """The widget's panel, framed on one of golem's apps: only they may frame it. Signed out,
        it tells the app's page to drop it, and the widget's cookie goes."""
        site = request.path_params["site"]
        slug = widget.slug_of(site, settings.base_domain)
        project = visible_project(slug) if slug else None
        signed = signed_in(request)
        trial, sides, viewing, items = None, [], "", []
        if signed and project:
            trial = trials.open_trial(store, project.slug)
            if trial:
                now = datetime.now(UTC)
                sides = [trials.side(j, store.steps(j.id), store.runs(j.id), now) for j in store.arms(trial.id)]
            viewing = request.cookies.get(trials.cookie(project.slug), "")
            items = [staged.item(j, store.steps(j.id)) for j in store.staged_jobs(project.slug)]
            for i in items:  # the one this browser's looking at: the Architect's seen this build of it
                if i.ready and viewing == staged.variant(i.job) and i.unseen:
                    i.job, i.unseen = store.update_job(i.job.id, seen=i.preview), False
        parent = f"{'https' if secure else 'http'}://{site}"
        flash = request.query_params.get("msg", "")[:300]
        asked = _int(request.query_params.get("asked")) if flash else 0
        body = widget.page(parent, shared or "", secure, project, signed, trial, sides, viewing, flash, site, items, asked)
        headers = {"Content-Security-Policy": widget.frame_ancestors(settings.base_domain, secure), "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff"}  # fmt: skip
        response = HTMLResponse(body, headers=headers)
        if not signed:
            show_widget(response, 0)
        return response

    async def widget_ask(request: Request) -> Response:
        """A request from the widget's Ask tab, on one of golem's apps: a job like one asked on the
        project's page (bot.ask), with the page it was asked on and what the Architect pointed at
        (pointing.py), and back to the panel."""
        site = request.path_params["site"]
        form = await _form(request, 120_000)  # what was pointed at, URL-encoded, can be long
        back = f"/widget/{quote(site, safe=':')}"
        form["back"] = back
        if not signed_in(request) or not _same_site(request):
            return _back(form, "Sign in first.")
        slug = widget.slug_of(site, settings.base_domain)
        project = visible_project(slug) if slug else None
        if project is None or bot is None:
            return _back(form, "golem can't take that here.")
        text = form.get("text", "").strip()[:8000]
        if not text:
            return _back(form, "Write something first.")
        trial = trials.open_trial(store, project.slug)
        viewing = request.cookies.get(trials.cookie(project.slug), "")
        if change := _int(form.get("change")):  # a change to the staged change the site shows: built again on its branch
            job = store.job(change)
            if job is None or job.slug != project.slug or staged.variant(job) != viewing:
                return _back(form, "That staged change isn't what this site shows you any more.")
            pointed = pointing.dumps(pointing.read(form.get("pointed", ""), site))  # what it shows is this change's own branch
            try:
                said = await control.change(job.id, text, pointed=pointed)
            except ControlError as e:
                return _back(form, str(e))
            return RedirectResponse(f"{back}?msg={quote(said)}&asked={job.id}", status_code=303)
        shows = widget.showing(viewing, store.staged_jobs(project.slug), store.arms(trial.id) if trial else [])
        pointed = pointing.read(form.get("pointed", ""), site, shows)
        jobs = await bot.ask_jobs(project, text, pointed=pointing.dumps(pointed))
        job, said = jobs[0], started(jobs)
        return RedirectResponse(f"{back}?msg={quote(said)}&asked={job.id}", status_code=303)

    async def act(request: Request) -> Response:
        form = await _form(request, 120_000)  # a block's text, URL-encoded, can be long
        if not signed_in(request) or not _same_site(request):
            return _back(form, "Sign in first.")
        action, job, step = form.get("action", ""), _int(form.get("job")), _int(form.get("step"))
        slug, value, position = form.get("slug", ""), form.get("value", ""), _int(form.get("position"))
        try:
            match action:
                case "skip":
                    message = await control.skip(job, step, position)
                case "approve":
                    message = await control.approve(job, step)
                case "agent-key-level":
                    message = agents.set_level(store, _int(form.get("value_id")), value)
                case "agent-key-delete":
                    message = agents.revoke(store, _int(value))
                case "held-start":
                    message = await control.start_held(job)
                case "held-turn-down":
                    message = await control.turn_down(job)
                case "restore":
                    message = await control.restore(job, step, position)
                case "move":
                    message = await control.move(job, value)
                case "pause" | "resume":
                    message = await control.pause(slug, action == "pause")
                case "pause-all" | "resume-all":
                    message = control.pause_all(action == "pause-all")
                case "workers":
                    message = control.workers(value)
                case "images-keep":
                    message = await control.images_keep(value)
                case "kill":
                    message = await control.kill(job)
                case "retry-now":
                    message = await control.retry_now(job)
                case "job-resume":
                    message = await control.resume(job)
                case "report-step":
                    message = control.report_step(job, step, value)
                case "report-insight":
                    message = control.report_insight(value)
                case "setting":
                    message = await control.setting(slug, form.get("name", ""), value)
                case "upkeep-now":
                    message = await control.upkeep_now(slug)
                case "upkeep-at":
                    message = await control.upkeep_at(value)
                case "memory-restore":
                    message = await control.memory_restore(slug, value)
                case "proposal-kind":
                    message = await control.proposal_kind(slug, form.get("name", ""), value == "on")
                case "step-setting":
                    message = await control.step_setting(job, step, position, form.get("name", ""), value)
                case "default-mode":
                    message = control.default_mode(value)
                case "kit-install":
                    message = await control.install_kit(value, form.get("tag", ""))
                case "kit-remove":
                    message = control.remove_kit(value)
                case "tag-add":
                    message = control.add_tag(value)
                case "tag-rename":
                    message = control.rename_tag(form.get("name", ""), value)
                case "tag-color":
                    message = control.tag_color(form.get("name", ""), value)
                case "tag-delete":
                    message = control.delete_tag(form.get("name", ""))
                case "note":
                    message = await control.note(job, value, step, position)
                case "trial-pick":
                    message = await control.pick_arm(_int(form.get("trial")), value, form.get("note", ""))
                case "staged-promote":
                    message = await control.promote(job)
                case "staged-change":
                    message = await control.change(job, value)
                case "staged-drop":
                    message = await control.drop(job)
                case "rename":
                    message = control.rename(slug, value)
                case "project-slug" | "project-delete":
                    project = visible_project(slug)
                    if project is None or bot is None:
                        raise ControlError("That project isn't there.")
                    if action == "project-slug":
                        message = await bot.move(project, value)
                        if moved := store.project(value.strip().lower()) if store.project(slug) is None else None:
                            return _back({"back": f"/p/{moved.slug}/settings"}, message)
                    elif value.strip().lower() != slug:
                        raise ControlError(f"To delete it, type {slug} exactly.")
                    else:
                        message = await bot.delete(project)
                        if store.project(slug) is None:
                            return _back({"back": "/p"}, message)
                case "upgrade":
                    message = control.upgrade()
                case "check-version":
                    message = await control.check_version()
                case "auto-upgrade":
                    message = control.auto_upgrade(value == "on")
                case "proposal":
                    if value not in ("accept", "reject", "dismiss"):
                        raise ControlError("Thumbs up or down?")
                    if value == "dismiss":
                        message = await control.dismiss(_int(form.get("proposal")))
                    else:
                        message = await control.decide(_int(form.get("proposal")), value == "accept", form.get("reason", ""))
                    taken = store.proposal(_int(form.get("proposal")))
                    if taken and taken.slug == INTERNAL and taken.state == "accepted":  # a fix to golem: its prompt, to copy
                        return _back({"back": f"/reports/proposals/{taken.id}"}, message)
                case "fix-fixed":
                    message = control.mark_fixed(_int(form.get("proposal")))
                case "triage":
                    message = control.set_triage(value == "on")
                case "triage-mode":
                    message = control.triage_mode(value)
                case "github-check":
                    message = _github_said(await github.look_again())
                case "github-disconnect":
                    was = await github.disconnect()
                    message = "Disconnected." + (f" The App is still on GitHub: delete it at {was['url']}/advanced" if was.get("url") else "")
                case _:
                    message = "Unknown action."
        except (ControlError, DeployerError, agents.AgentKeyError) as e:
            message = str(e)
        return _back(form, message)

    projects_host = Router(
        routes=[
            Route("/", projects_page),
            Route("/cards/{name}", card_image),
            Route("/fonts/{name}", font),
            Route("/favicon.svg", favicon),
            Route("/healthz", healthz),
        ]
    )
    app = Starlette(
        routes=[
            # projects.<domain> shows only the projects page; everything else is golem.<domain>.
            Host(f"projects.{settings.base_domain}", projects_host),
            Route("/healthz", healthz),
            Route("/mcp", agent_server.endpoint, methods=["GET", "POST", "DELETE"]),
            Route("/events", event_stream),
            Route("/projects", projects_page),
            Route("/cards/{name}", card_image),
            Route("/", index),
            Route("/manifest.webmanifest", manifest),
            Route("/icon-{size:int}.png", icon),
            Route("/icon-{size:int}-light.png", icon),
            Route("/fonts/{name}", font),
            Route("/favicon.svg", favicon),
            Route("/sw.js", service_worker),
            Route("/push/key", push_key),
            Route("/push/{what}", push_change, methods=["POST"]),
            Route("/p", projects_list),
            Route("/p/{slug}", project_page),
            Route("/p/{slug}/settings", project_settings),
            Route("/p/{slug}/staged", project_staged),
            Route("/p/{slug}/trials", project_trials),
            Route("/p/{slug}/trials/{trial_id:int}", project_trial),
            Route("/p/{slug}/proposals", project_proposals),
            Route("/p/{slug}/memory", project_memory),
            Route("/p/{slug}/jobs", project_jobs_page),
            Route("/p/{slug}/jobs/{job_id:int}", project_job_page),
            Route("/p/{slug}/ask", project_ask, methods=["POST"]),
            Route("/new", new_form),
            Route("/new", new_create, methods=["POST"]),
            Route("/new/adopt", new_adopt, methods=["POST"]),
            Route("/settings", settings_page),
            Route("/settings/modes", modes_page),
            Route("/settings/modes/{key}", mode_page),
            Route("/settings/kits", kits_page),
            Route("/settings/kits/{key}", kit_page),
            Route("/settings/tags", tags_page),
            Route("/settings/agents", agents_page),
            Route("/settings/agents", make_agent_key, methods=["POST"]),
            Route("/github/created", github_created),
            Route("/github/installed", github_installed),
            Route("/jobs/{job_id:int}", job_page),
            Route("/jobs/{job_id:int}/planned/{position:int}", planned_page),
            Route("/jobs/{job_id:int}/options/{name}", option_image),
            Route("/jobs/{job_id:int}/files/{name}", job_file),
            Route("/steps/{step_id:int}", step_page),
            Route("/insights", insights_page),
            Route("/reports", reports_page),
            Route("/trials", trials_page),
            Route("/trials/{trial_id:int}", trial_page),
            Route("/trials/{trial_id:int}/csv", trial_csv),
            Route("/trials/{trial_id:int}/view/{which}", trial_view),
            Route("/staged/{job_id:int}/view", staged_view),
            Route("/reports/proposals/{proposal_id:int}", fix_page),
            Route("/login", login, methods=["POST"]),
            Route("/logout", logout, methods=["POST"]),
            Route("/password", change_password, methods=["POST"]),
            Route("/act", act, methods=["POST"]),
            Route("/widget.js", widget_js),
            Route("/widget/{site}", widget_page),
            Route("/widget/{site}/ask", widget_ask, methods=["POST"]),
        ],
        middleware=[Middleware(NoFraming)],
    )
    app.state.events = events  # for __main__ to end its streams when the server stops
    return app


class NoFraming:
    """No page of golem's may be framed by any site, unless it says who may (the widget's panel:
    golem's apps). Stops another page from laying golem's buttons under its own."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def framed(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers") or [])
                if not any(k.lower() == b"content-security-policy" for k, _ in headers):
                    headers.append((b"content-security-policy", b"frame-ancestors 'none'"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, framed)


def _dt_seconds(at: str | None) -> float:
    try:
        return datetime.fromisoformat(at).timestamp() if at else 0.0
    except ValueError:
        return 0.0


async def _form(request: Request, cap: int = 20_000) -> dict[str, str]:
    """A plain URL-encoded form."""
    body = (await request.body())[:cap].decode(errors="replace")
    return {k: v[0] for k, v in parse_qs(body, keep_blank_values=True).items()}


async def _with_files(request: Request, allowed: bool) -> tuple[dict[str, str], list[tuple[str, bytes]], str]:
    """A form that may carry files (the Request box, the New project form: attachments.py): its fields, its
    files (each a name as sent and what's in it), and what's wrong with them, if anything. Files are read
    only from the signed-in Architect (`allowed`), and only up to attachments' caps."""
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        return await _form(request), [], ""
    if not allowed:
        return {}, [], ""
    length = request.headers.get("content-length", "")
    if not length.isdigit() or int(length) > attachments.MAX_TOTAL + FORM_ROOM:
        return {}, [], attachments.too_many(0, attachments.MAX_TOTAL + 1, 0)
    fields: dict[str, str] = {}
    files: list[tuple[str, bytes]] = []
    try:
        async with request.form(max_files=attachments.MAX_FILES, max_fields=100) as form:
            for key, value in form.multi_items():
                if isinstance(value, str):
                    fields.setdefault(key, value)
                elif value.filename and value.size:  # a file field with nothing chosen still sends a part, nameless
                    files.append((value.filename, await value.read()))
    except HTTPException:  # more files than allowed, or a form that isn't one
        return {}, [], attachments.too_many(attachments.MAX_FILES + 1, 0, 0)
    return fields, files, attachments.too_many(len(files), sum(len(d) for _, d in files), max((len(d) for _, d in files), default=0))


def _scrypt(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


def _same_site(request: Request) -> bool:
    """A change has to come from this site's own page, not a form on someone else's."""
    origin = request.headers.get("origin")
    if origin is None or origin == "null":
        return origin is None  # no Origin: a same-site navigation by an older browser
    host = request.headers.get("host", "")
    return origin.split("://", 1)[-1] == host


def _safe(back: str) -> str:
    """A path on this site to go back to, or ""."""
    return back if back.startswith("/") and not back.startswith("//") and "\\" not in back else ""


def _back(form: dict[str, str], message: str) -> RedirectResponse:
    back = _safe(form.get("back", "/")) or "/"
    path, _, anchor = back.partition("#")
    joiner = "&" if "?" in path else "?"  # a page with a query of its own (/insights?days=7) keeps it
    return RedirectResponse(f"{path}{joiner}msg={quote(message)}" + (f"#{anchor}" if anchor else ""), status_code=303)


def started(jobs: list[Job]) -> str:
    """The toast for a request: the job it started, or each of them when one message asked for
    more than one kind of thing (bot.ask_jobs)."""
    said = " and ".join(f"#{j.id}: {plan.title(j)}" for j in jobs)
    return f"Started job{'s' if len(jobs) > 1 else ''} {said}."


def _github_said(status: dict) -> str:
    """What looking at the box's GitHub App again found, for the toast."""
    if status.get("error"):
        return f"Couldn't ask the deployer: {status['error']}"
    if not status.get("connected"):
        return "GitHub isn't connected."
    wrong = problems(status)
    return "GitHub is connected: " + wrong[0][0].lower() + wrong[0][1:] if wrong else "GitHub is connected and installed."


def _int(value: str | None) -> int:
    return int(value) if value and value.isdigit() else 0


def _state(store: Store, job: Job, steps) -> str:
    step = plan.current(steps)
    project = store.project(job.slug)
    if job.state not in ACTIVE:
        return {"done": "done", "killed": "stopped", "failed": "failed"}.get(job.state, job.state)
    if project and project.paused:
        return "paused"
    match job.state:
        case "waiting" if job.held:
            return "waiting for your OK to start"
        case "waiting" if step and step.kind == "checkin":
            return "waiting for you to try it"
        case "waiting" if step and step.kind == "choose":
            return "waiting for your pick"
        case "waiting":
            return "waiting for you"
        case "running":
            return f"working: {plan.label(step)}" if step else "working"
        case "parked" if not store.steps(job.id):
            return "starting shortly"
        case "parked" if step and step.state == "running" and not step.error:
            return "waiting for CI"
        case "parked" if job.attempts and step and step.error:
            why = "killed for memory" if step.error.startswith(OOM) else "it failed"
            return f"retrying {plan.label(step)} (try {job.attempts + 1} of {MAX_ATTEMPTS}): {why}"
        case "parked":
            return "retrying soon"
    return turns.waiting_for(store, job) or "queued"


def _first_paragraph(text: str) -> str:
    return " ".join(text.strip().split("\n\n")[0].split())
