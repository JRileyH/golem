"""The web app's HTML, phone first: the page around everything, and the pieces the pages are
made of (now.py, projectpage.py, home.py, conversation.py). Every page has the same frame: the
main nav (Now, Projects, Settings) in a tab bar on a phone, and on a wide screen in a sidebar with
every project, each a click from its page or its settings. A project's pages share a row of
project tabs: its jobs, all of them to search, and its settings. docs/ux/ names every part.

A job shows as its route through its workflow, a chip a block (route.py); each chip opens a
sheet: what the step did (with its runs and transcript), what it's doing (a live tail), or,
before it starts, when it should and what it will run on, with the changes allowed
(control.py). What golem is waiting on the Architect for shows as an ask card: try the site,
pick an option (side by side, a button each), promote a staged change, compare a trial's
arms, or answer. The insights page shows where the time and Claude usage go.
"""

from __future__ import annotations


from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import agents, attachments, brand, glance, memory, options, plan, pointing, progress, pwa, staged, trials
from .control import SKIPPED
from .glance import Glance
from .harness import OOM
from .insights import Eta, Tally, estimate
from .live import Line, view
from .scheduler import MAX_ATTEMPTS
from .store import ACTIVE, EFFORTS, MODELS, OPEN, Job, Project, Step
from .render import Markup, escape, macros, render, static
from .watch import day, span

ICONS = {"done": "✓", "skipped": "–", "running": "▶", "waiting": "?", "failed": "✗", "stopped": "■", "pending": ""}
# The Main nav (docs/ux/README.md): work first, then golem's own health, then its settings.
TABS = (("now", "/", "Now"), ("projects", "/p", "Projects"), ("reports", "/reports", "Reports"), ("insights", "/insights", "Insights"),
        ("settings", "/settings", "Settings"))  # fmt: skip
# Which section a page is under: any other (a project's, a job's, a new project) is under Projects.
TAB_OF = {"now": "now", "settings": "settings", "insights": "insights", "reports": "reports"}
# Marks what changes with nothing written (a running step's tail and time so far): no change is
# announced for it (events.py), so a page showing it refreshes on its timer every 10 seconds.
LIVE = " data-live"
# What golem's own steps do, for their sheets.
DOES = {
    "setup": "Makes sure the repo, the checkout and the job's issue exist.",
    "starter": "Lays the project's kit down as its first commit, and pins its version.",
    "kit-upgrade": "Moves the kit's own files to golem's newer version of the kit, and passes its changelog on.",
    "kit-switch": "Lays another kit's starter down in place of the old code, keeping the docs and the behaviour checks.",
    "lint": "Checks the checkout against golem's rules before a push.",
    "push": "Commits anything left and pushes the job's branch to GitHub.",
    "pr": "Opens a pull request for the work since the last merge.",
    "checks": "Waits for CI to pass on the pull request.",
    "merge": "Squash-merges the pull request into main.",
    "deploy": "Waits for CI on main, then deploys it.",
    "checkin": "Waits for you to try the live site. Skipping means it looks good.",
    "choose": "Waits for your pick of the options. Skipping lets the next step pick.",
    "alert": "Tells you it's live.",
    "refresh": "Brings the checkout up to date with what's live.",
    "test": "Runs the project's bin/test.",
    "answer": "Sends you the answer. Nothing is changed or deployed.",
    "sync": "Brings the job's branch up to date with main.",
    "promote": "Waits for you to promote, change or drop the staged change.",
    "pick": "Waits for your pick on the Trials page.",
}


@dataclass
class LaneData:
    """Everything one project's lane shows, gathered by the web app."""

    project: Project
    job: Job | None  # the active job, or the latest finished one
    steps: list[Step]
    state: str  # a few words: "working", "waiting for CI", "waiting for you"…
    live: list[Line]  # the running agent step's latest lines
    notes: list[str]  # the worker's progress notes, latest last
    skippable: set[int]  # positions of the steps the Architect can skip
    restorable: set[int]  # and of those whose skip the Architect can undo
    position: int | None  # place in the queue, 1 = next to run
    site: str
    repo: str
    color: int = 1  # the project's color, 1-8, by when it was made
    etas: dict[int, Eta] = field(default_factory=dict)  # by step position
    tallies: dict[int, Tally] = field(default_factory=dict)  # each agent step's runs, by step id
    known: dict[str, float] = field(default_factory=dict)  # seconds each kind of step usually takes
    glances: dict[int, Glance] = field(default_factory=dict)  # each agent step's runs at a glance, by step id (glance.py)


@dataclass
class NavProject:
    """A project in the sidebar."""

    slug: str
    name: str
    color: int
    state: str  # "waiting" (needs the Architect), "running" or ""


@dataclass
class SheetData:
    """One step, for its sheet."""

    lane: LaneData
    step: Step
    href: str
    engine: plan.Engine | None  # agent steps
    inherited: plan.Engine | None  # what it would run on without its own choice
    does: str  # what the step does, in a sentence or two
    runs: list[dict]  # its runs, oldest first
    transcripts: dict[int, list[Line]]  # by run id, for finished runs
    notes: list[str]  # context the Architect gave this step
    configurable: bool
    reportable: bool = False  # stopped or failed: the Architect can ask for a report on it (stepreport.py)
    reporting: bool = False  # a report on it is being written
    reported: int | None = None  # the report on it they asked for, once it's filed
    memory: list[memory.Story] = field(default_factory=list)  # what its job did with memories (signed in)
    dev: bool = True  # a golem dev's box: reports go to its triage, not to golem's maintainers (GOLEM_DEV)


# --- the page -------------------------------------------------------------------------

T = macros("pages.html")


def page(title: str, body: str, signed_in: bool, paused: bool, flash: str = "", here: str = "",
         up: tuple[str, str] | None = None, subnav: str = "", nav: list[NavProject] = (), behind: bool = False,
         version: str = "", fixes: int = 0, name: str = "") -> Markup:  # fmt: skip
    """The page around `body` (the part the script refreshes). `here` is where it is: "now",
    "projects", "reports", "insights", "settings", "new" or a project's slug; the tab bar
    and sidebar light it up. A page below the top level also has a Back link: `up` is the page above
    (where, and its name), which the page's script swaps for the page the Architect came from, when
    there is one (BACK). `subnav` is a row of tabs under the header (a project's: project_tabs).
    `behind` marks Settings: a new version of golem is on GitHub. `fixes` counts golem's fixes to
    itself waiting on the Architect, on Reports. `name` is what a Back link to this page says (its
    title if not given). `version` is the data's as it was drawn (events.py): with it, the page
    listens for changes and refreshes then."""
    tab, needs = TAB_OF.get(here, "projects"), sum(1 for p in nav if p.state == "waiting")
    marks = {
        "now": _count_mark(needs, "needs you", "need you"),
        "reports": _count_mark(fixes, "fix waiting", "fixes waiting"),
        "settings": T.new_dot() if behind else "",
    }
    return render(
        "page.html", title=title, up=up, tab=tab, tabs=TABS, icons=ICONS_SVG, marks=marks, signed_in=signed_in, paused=paused,
        flash=flash, version=version, name=name or ("Now" if title == "golem" else title), body=body, subnav=subnav,
        sidebar=sidebar(nav, here, signed_in, marks), lockup=brand.LOCKUP, preloads=FONT_PRELOADS, style=STYLE, back=BACK,
        script=SCRIPT, touch_icon=pwa.touch_icon(), client=pwa.CLIENT,
    )  # fmt: skip


def region(name: str, body: str) -> Markup:
    """A part of a page that refreshes on its own: the page's script asks for the page's parts
    (?parts=a,b) and swaps each that changed, unless something in it is being typed in."""
    return T.region(name, body)


def sidebar(nav: list[NavProject], here: str, signed_in: bool, marks: dict[str, str]) -> Markup:
    """The way around on a wide screen: the top level, a new project, then every project, each with
    a way straight to its settings. After `main` in the page, so the page's own content comes first
    to a screen reader; the style puts it on the left. On a new project, + New project is lit, not
    Projects as well."""
    lit = "" if here == "new" else TAB_OF.get(here, "projects" if here else "")
    current = "" if here == "new" else TAB_OF.get(here, "")
    return T.sidebar(TABS, ICONS_SVG, marks, lit, current, here, signed_in, nav, brand.LOCKUP)


def project_tabs(project: Project, color: int, here: str, signed_in: bool, counts: dict[str, int] | None = None) -> Markup:
    """A project's own row of tabs, on each of its pages (docs/ux decisions U6, U44): its jobs (with
    their search), its staged changes, its trials, its proposals, its memory, and its settings
    (signed in). `here`: "jobs", "staged", "trials", "proposals", "memory" or "settings"; `counts`:
    how many wait on the Architect in a tab, by tab."""
    slug = project.slug
    tabs = [("jobs", f"/p/{slug}", "Jobs"), ("staged", f"/p/{slug}/staged", "Staged"), ("trials", f"/p/{slug}/trials", "Trials"),
            ("proposals", f"/p/{slug}/proposals", "Proposals"), ("memory", f"/p/{slug}/memory", "Memory")]  # fmt: skip
    if signed_in:
        tabs.append(("settings", f"/p/{slug}/settings", "Settings"))
    return page_tabs(tabs, here, project.name, counts, f"c{color}")


SETTINGS_TABS = (("general", "/settings", "General"), ("modes", "/settings/modes", "Modes"), ("kits", "/settings/kits", "Kits"), ("tags", "/settings/tags", "Tags"), ("agents", "/settings/agents", "Agents"))


def page_tabs(tabs, here: str, label: str, counts: dict[str, int] | None = None, color: str = "") -> Markup:
    """A row of tabs under the Top bar (docs/ux/components.md, Page tabs): a project's, or golem
    Settings' (SETTINGS_TABS). `tabs`: (key, address, name); `here`: the lit one's key; `counts`: how
    many wait on the Architect in a tab, by key."""
    return T.page_tabs(tabs, here, label, counts or {}, color)


def _count_mark(n: int, one: str, more: str) -> Markup | str:
    """The number on a Main nav section: how many things there wait on the Architect."""
    return T.count_mark(n, one if n == 1 else more) if n else ""


# The Main nav's icons, in the tab bar and the sidebar (pages.html, icon).
ICONS_SVG = {key: T.icon(key) for key in ("now", "projects", "reports", "insights", "settings")}


def signin_card(back: str) -> Markup:
    return T.signin_card(back)


# --- a project's job ------------------------------------------------------------------


def badge(lane: LaneData) -> Markup:
    tone = _tone(lane)
    if tone == "queued" and any(s.started_at for s in lane.steps):  # under way, between steps (waiting for CI)
        tone = "running"
    if tone == "finished":
        word, tone = plan.ended(lane.job, plan.picked(lane.job, lane.steps)) if lane.job else ("Idle", tone)
    else:
        word = {"running": "Working", "waiting": "Needs you", "retrying": "Retrying", "queued": "Queued", "paused": "Paused"}[tone]
        tone = "running" if tone == "retrying" else tone  # under way: it tries again by itself, nothing's wrong for good
    return T.badge(word, tone)


def headline(lane: LaneData, now: datetime) -> Markup:
    """Where the job is, in words: what's under way and when it's next live, or how it ended."""
    job = lane.job
    if job is None:
        return Markup("No jobs yet.")
    if job.state not in ACTIVE:
        word, _ = plan.ended(job, plan.picked(job, lane.steps))
        word = "Done" if word == "Live" else word
        return Markup("{} {} ago.").format(word, span(now - _dt(job.updated_at))) if job.updated_at else Markup("{}.").format(word)
    if lane.project.paused:
        return Markup("Paused: nothing starts until it's resumed.")
    if agents.held(job):
        return Markup("Waiting for your OK to start: an agent asked for it.")
    if job.state == "waiting":
        step = plan.current(lane.steps)
        asks = {"checkin": "Waiting for you to try it.", "choose": "Waiting for your pick.", "pick": "Done: waiting for your pick in its trial.",
                "promote": staged.WAITING}  # fmt: skip
        return escape(asks.get(step.kind if step else "", "Has a question for you." if job.resume_session else "Needs a hint from you."))
    if retry := retrying(lane, now):
        return retry
    piece = progress.current(progress.pieces(lane.steps))
    if piece is None:
        return Markup("{}.").format(lane.state.capitalize())
    turn = lane.state.startswith(("waiting for job", "shipping with job"))  # waiting its turn (turns.py, shipments.py)
    if turn and piece.step.state in ("done", "skipped") and not piece.shipping:  # its work's done: it waits to ship it
        return Markup("{}.").format(lane.state.capitalize())
    if piece.state == "todo" and turn:
        return Markup("{}, then {}.").format(lane.state.capitalize(), piece.name.lower())
    if piece.state == "todo":
        eta = lane.etas.get(piece.step.position)
        start = Markup(", starting {}").format(when(eta.start, now)) if eta else ""
        place = f"#{lane.position} in the queue" if lane.position and lane.position > 1 else "Next up"
        return Markup("{}: {}{}.").format(place, piece.name.lower(), start)
    live = next((s for s in lane.steps if s.kind == "deploy" and s.state in OPEN), None)
    eta = lane.etas.get(live.position) if live else None
    then = Markup(" Live {}.").format(when(eta.end, now)) if eta else ""
    return Markup("{}: {}.{}").format(piece.name, piece_meta(lane, piece, now), then)


def retrying(lane: LaneData, now: datetime) -> Markup | str:
    """A step that failed and is tried again by itself (Scheduler.retry_or_ask), in words: why,
    when, and which try, so a job between tries doesn't look stuck or dead."""
    job, step = lane.job, plan.current(lane.steps)
    if job is None or job.state != "parked" or not job.attempts or not job.retry_at or step is None or not step.error:
        return ""
    why = "Killed for memory" if step.error.startswith(OOM) else "Failed"
    return Markup("{}. Trying {} again {} (try {} of {}).").format(
        why, plan.label(step), when(_dt(job.retry_at), now), job.attempts + 1, MAX_ATTEMPTS
    )


def piece_meta(lane: LaneData, x: progress.Piece, now: datetime) -> Markup | str:
    s = x.step
    match x.state:
        case "done":
            took = sum(_took(lane, step) for step in x.steps if step.kind not in plan.ASKS) if s.kind not in plan.ASKS else _took(lane, s)
            return span(timedelta(seconds=took)) if took >= 1 else ""
        case "skipped":
            return "skipped"
        case "failed":
            return "failed: a fix follows"
        case "stopped":
            return "stopped"
        case "waiting":
            return "your turn"
        case "now":
            if x.shipping:
                return progress.SHIPPING.get(x.shipping.kind, "shipping")
            if s.state in ("done", "skipped"):  # its work's done and its shipping hasn't started: waiting its turn
                return "ready to ship"
            if not s.started_at:
                return "starting"
            usual = estimate(lane.known, s)
            about = f", usually {span(timedelta(seconds=usual))}" if s.kind == "agent" and plan.label(s) in lane.known else ""
            return f"{span(now - _dt(s.started_at))} so far{about}"
    eta = lane.etas.get(s.position)
    return when(eta.start, now) if eta else ""


def working(lane: LaneData, signed_in: bool, now: datetime) -> Markup | str:
    """What the running step is doing: what the worker last said, its ▸ notes, and a live tail."""
    step = plan.current(lane.steps)
    if step is None or lane.job.state == "waiting":
        return ""
    said, notes, live_tail = "", [], ""
    if step.kind == "agent" and step.started_at:
        said = next((line.text for line in reversed(lane.live) if line.kind == "says"), "")
        notes = lane.notes[-4:]
        live_tail = tail(lane.live, signed_in, f"tail-{lane.job.id}", opened=False)
    error = _short(step.error, 200) if step.error else ""
    if not (said or notes or live_tail or error):
        return ""
    return T.working(said, notes, live_tail, error, bool(lane.live))


def ask_card(lane: LaneData, signed_in: bool, back: str) -> Markup | str:
    """What golem is waiting on the Architect for, with what answers it: try the site and say how it
    is, pick an option, or answer a question, with a box to answer in."""
    job, step = lane.job, plan.current(lane.steps)
    if job is not None and agents.held(job):  # an agent's ask, before anything has run
        buttons = (action_form("held-start", "Start it", job=job.id, back=back) +
                   action_form("held-turn-down", "Turn it down", job=job.id, back=back)) if signed_in else ""  # fmt: skip
        body = T.ask_held(job.asked_by, job.request, buttons)
        if signed_in:
            body += T.hint("Or start it with something to add.") + reply_form(job, "Also…", back)
        return T.ask(lane.color, body)
    if job is None or job.state != "waiting" or step is None:
        return ""
    if step.kind == "checkin":
        body = T.ask_checkin(plan.last_said(lane.steps) or "It’s live: have a look.", lane.site, approve_button(job, step, "Approve", back) if signed_in else "")
        hint, placeholder = "Or say what to change.", "What to change…"
    elif step.kind == "promote":  # a staged change: look at its preview on the live site, then promote, change or drop it
        buttons = (action_form("staged-promote", "Promote to live", job=job.id, back=back) + action_form("staged-drop", "Drop it", job=job.id, back=back,
                   confirm=f"Drop {plan.title(job)}? Its PR closes and its preview goes.")) if signed_in else ""  # fmt: skip
        change = T.hint(CHANGE_HINT) + reply_form(job, "What to change…", back, action="staged-change") if signed_in else ""
        return T.ask(lane.color, T.ask_promote(f"/staged/{job.id}/view", buttons, change))
    elif step.kind == "pick":  # a trial's arm: picked on the Trials page, side by side with the other
        return T.ask(lane.color, T.ask_pick(trials.label(job, first=True), trials.address(job.slug, job.trial)))
    elif step.kind == "choose":
        made, shown = options.shown(lane.steps, step)
        design = options.design_of(made)
        mine = "Go with your pick" if design and design.recommendation else "Let it pick"
        body = T.ask_choose(made.summary if made and made.summary else "Pick one.", options_html(job, shown, signed_in, back),
                            design_html(job, design) if design else "", approve_button(job, step, mine, back) if signed_in else "")  # fmt: skip
        if design:
            hint, placeholder = "Or reply with a direction and your answers by number, or ask for another round.", "A, and your answers… or: another round"
        else:
            hint, placeholder = "Or pick with what you'd change (“B, but bigger”), or ask for other options.", "B, but bigger… or: other options"
    else:
        body = T.ask_other(step.summary or "It needs your help.", _short(step.error, 300) if step.error else "")
        hint, placeholder = "", "Your answer or a hint…"
    if signed_in:
        body += (T.hint(hint) if hint else "") + reply_form(job, placeholder, back)
    return T.ask(lane.color, body)


def tail(lines: list[Line], signed_in: bool, key: str, limit: int = 14, title: str = "Live", opened: bool = True) -> Markup | str:
    shown = view(lines, signed_in, limit)
    if not shown:
        return ""
    return T.tail(shown, MARKS, key, title, opened)


def request_card(job: Job, signed_in: bool = False) -> Markup:
    """Where the job came from: the words that started it, in full, as they were said; asked from
    golem's widget, the page and what they pointed at (pointing.card); and the files attached to it,
    which only the signed-in Architect opens (attachments.card). Its title (plan.title) is what the
    rest of the app calls it."""
    return T.request_card(job.request.strip(), pointing.card(job.pointed), attachments.card(job.id, job.files, signed_in))


# --- a step's sheet -------------------------------------------------------------------


def sheet(d: SheetData, signed_in: bool, now: datetime) -> Markup:
    lane, s, job = d.lane, d.step, d.lane.job
    words = {"pending": "to come", "running": "now", "waiting": "waiting for you"}.get(s.state, s.state)
    kind = "Agent step" if s.kind == "agent" else "Golem's own step"
    head = T.sheet_head(lane.color, lane.project.name, job.id, s.position, len(lane.steps), plan.label(s), _state_tone(s),
                        ICONS.get(s.state, ""), words, kind, s.optional)  # fmt: skip
    body = T.para(d.does) if d.does else Markup()
    if s.name in ("fix", "resolve") and s.problem and signed_in:
        body += T.sheet_problem(_short(s.problem, 3000))
    facts = []
    if s.state in OPEN and not s.started_at:
        eta = lane.etas.get(s.position)
        usual = estimate(lane.known, s)
        if eta:
            facts.append(("Starts", when(eta.start, now) + ", if the queue goes as planned"))
        facts.append(("Usually takes", span(timedelta(seconds=usual)) if usual >= 1 else "a moment"))
    if s.started_at:
        facts.append(("Started", when(_dt(s.started_at), now)))
    if s.ended_at:
        facts.append(("Took", span(timedelta(seconds=_took(lane, s)))))
    elif s.started_at:
        facts.append(("So far", span(now - _dt(s.started_at))))
    if d.engine:
        e = d.engine
        source = f"from {e.model_from}" if e.model_from == e.effort_from else f"model from {e.model_from}, effort from {e.effort_from}"
        facts.append(("Runs on", T.runs_on(str(e), source)))
    tally = lane.tallies.get(s.id)
    if tally and tally.runs:
        facts.append(("Usage", f"{_money(tally.cost)} · {_count(tally.tokens)} tokens · {tally.runs} run{'s' if tally.runs != 1 else ''}"))
    if facts:
        body += T.facts(facts)
    if s.summary and s.state != "pending":
        body += T.para(s.summary, "summary")
    if s.error:
        body += T.para(f"Last try: {_short(s.error, 400)}", "muted")
    if s.kind == "agent":  # its runs at a glance: where the time went, what it's on, what went wrong
        body += glance_html(lane.glances.get(s.id), signed_in)
    body += _links(s.links)
    body += step_memory(d.memory, s)
    made, shown = options.shown(lane.steps, s)
    if shown:
        pick = signed_in and s.kind == "choose" and s.state == "waiting" and job.state in ACTIVE
        design = options.design_of(made)
        title = ("The directions" if design else "The options") if s.kind == "choose" else ("Its directions" if design else "Its options")
        body += T.heading(title) + options_html(job, shown, pick, back=f"/p/{job.slug}/jobs/{job.id}") + (design_html(job, design) if design else "")
    if d.notes:
        body += T.notes("Your context for it", d.notes)
    if s.state in ("running", "waiting") and s.kind == "agent":
        body += T.live(tail(lane.live, signed_in, f"sheet-tail-{s.id}", limit=30))
    for run in d.runs:
        lines = d.transcripts.get(run["id"])
        if lines:
            title = f"{run['phase']} on {run['model']}: {_outcome(run)}, {span(timedelta(seconds=_seconds(run)))}"
            body += tail(lines, signed_in, f"run-{run['id']}", limit=400, title=title, opened=False)
    if signed_in:
        body += sheet_controls(d)
    elif s.state == "pending":
        body += T.hint("Sign in to change this step.")
    return head + body


# --- what a job did with memories (memory.stories) -----------------------------------------

DEEDS = {"opened": "opened", "wrote": "written", "edited": "edited", "deleted": "deleted", "flagged": "flagged as wrong",
         "touched": "about code it merged"}  # fmt: skip


def memory_name(story: memory.Story) -> Markup:
    return T.memory_name(story.name, story.tier == "golem")


def memory_deed(what: str, how: str, step: Step | None = None, job: Job | None = None) -> Markup:
    """One thing a job did with a memory, in words; `step` (and its `job`): where, linked to its Sheet."""
    out = escape(DEEDS.get(what, what))
    if step is not None and job is not None:
        out += T.memory_where(step_href(job, step), plan.label(step))
    if what == "flagged" and how:
        return out + T.memory_how(_short(how, 300), True)
    return out + (T.memory_how(how, False) if how else "")


def memory_tally(told: list[memory.Story]) -> str:
    """How many memories were listed, opened, written…: "12 listed · 2 opened · 1 flagged as wrong"."""
    counts = [("listed", sum(1 for t in told if t.shown))]
    counts += [(word, sum(1 for t in told if any(d[0] == what for d in t.did))) for what, word in DEEDS.items()]
    return " · ".join(f"{n} {word}" for word, n in counts if n)


def step_memory(told: list[memory.Story], s: Step) -> Markup | str:
    """What one step did with memories, on its Sheet."""
    did = [(t, [d for d in t.did if d[2] == s.id]) for t in told]
    rows = [(memory_name(t), Markup(", ").join(memory_deed(what, how) for what, how, _ in deeds)) for t, deeds in did if deeds]
    listed = [t.name for t in told if s.id in t.shown]
    return T.step_memory(rows, listed) if rows or listed else ""


def sheet_controls(d: SheetData) -> Markup | str:
    """A step's controls. Each comes back to its page; opened as the Sheet, the page's script points
    them back at the page under it, with the Sheet open again (docs/ux decision U14)."""
    lane, s, job = d.lane, d.step, d.lane.job
    back = d.href
    ids = {"job": job.id, "step": s.id, "value": ""}
    if not s.id:
        ids["position"] = s.position
    out = []
    if d.configurable and d.inherited:
        picks = Markup().join(
            select_form(name, getattr(s, name) or "", values, f"default: {getattr(d.inherited, name)}",
                        action="step-setting", back=back, **ids)  # fmt: skip
            for name, values in (("model", MODELS), ("effort", EFFORTS))
        )
        out.append(T.step_settings(picks))
        out.append(T.step_note(_hidden(job=job.id, step=s.id or "", position="" if s.id else s.position, back=back)))
    if s.position in lane.skippable:
        out.append(skip_button(job, s, back=back))
    if s.position in lane.restorable:
        out.append(action_form("restore", "Undo skip", job=job.id, step=s.id, position=s.position, back=back))
    if report := report_part(d, back):
        out.append(report)
    return T.sheet_controls(out) if out else ""


def report_part(d: SheetData, back: str) -> Markup | str:
    """Asking for a report about golem on a step that was stopped or failed (stepreport.py), with
    what the Architect saw; or, once they have, where it's at."""
    if not (d.reported or d.reporting or d.reportable):
        return ""
    return T.report_part(d.reported, d.reporting, _hidden(action="report-step", job=d.lane.job.id, step=d.step.id, back=back))


# --- pieces ---------------------------------------------------------------------------


ROUTE_MARKS = {"done": "✓", "now": "▶", "waiting": "?", "failed": "✗", "stopped": "■", "skipped": "↷", "next": "•", "todo": ""}


def route_strip(job: Job, chips: list, small: bool = False, ahead: int | None = None) -> Markup | str:
    """A job's route through its workflow, as chips (route.py): where it's been, lit by how each
    went, then what's likely next, faded. A loop says ×N; a container fills as it goes. Each chip
    opens its block's sheet. `small`: a compact strip for lists. `ahead`: show at most this many
    of the blocks still to come, and how many more there are."""
    later = [c for c in chips if c.predicted]
    hidden = later[ahead:] if ahead is not None else []
    items = [
        {"state": c.state, "container": c.container, "fill": round(c.fill * 100) if c.container else 0, "href": step_href(job, c.last),
         "label": c.label, "mark": ROUTE_MARKS.get(c.state, ""), "visits": c.visits}
        for c in chips if c not in hidden
    ]  # fmt: skip
    more = {"href": f"/p/{job.slug}/jobs/{job.id}", "n": len(hidden)} if hidden else None
    return T.route_strip(items, more, small) if items or more else ""


def route_list(lane: LaneData, chips: list, signed_in: bool, now: datetime) -> Markup | str:
    """A job's route stood up (route.py): a row a block, with how long it took or when it's due,
    what it said, its links, and skipping it or undoing that (signed in). A container's row has
    its steps as chips. Its pane's Steps, and a phone's way through a job."""
    job = lane.job
    back = f"/p/{job.slug}/jobs/{job.id}"
    rows = []
    for c in chips:
        ran = [s for s in c.steps if s.id and s.state != "pending"]
        said = next((s.summary for s in reversed(ran) if s.summary), "")
        if c.state == "failed" and ran and ran[-1].error:
            said = ran[-1].error.strip().splitlines()[0]
        inner, chip_rows = "", []
        if c.container:
            chip_rows = [{"state": s.state, "href": step_href(job, s), "icon": ICONS.get(s.state, ""), "label": plan.label(s)} for s in c.steps]
        elif agent := next((s for s in reversed(ran) if s.kind == "agent"), None):
            inner = glance_html(lane.glances.get(agent.id), signed_in)
        button = ""
        if signed_in and (s := next((s for s in c.steps if s.position in lane.skippable), None)):
            button = skip_button(job, s, back=back)
        elif signed_in and (s := next((s for s in c.steps if s.position in lane.restorable), None)):
            button = action_form("restore", "Undo skip", job=job.id, step=s.id, position=s.position, back=back)
        rows.append({
            "state": c.state, "container": c.container, "href": step_href(job, c.last), "mark": ROUTE_MARKS.get(c.state, ""),
            "label": c.label, "visits": c.visits, "optional": not c.container and c.steps[0].optional and c.state == "todo",
            "meta": _chip_meta(lane, c, now), "button": button, "said": _short(said, 300) if said else "", "chips": chip_rows,
            "inner": inner, "links": Markup().join(_links(s.links) for s in ran if s.state in ("done", "failed")),
        })  # fmt: skip
    return T.route_list(rows) if rows else ""


def glance_html(g: Glance | None, signed_in: bool, times: bool = True) -> Markup | str:
    """An agent step's runs at a glance (glance.py): where its time went, what it's on while it
    runs, its slowest call, and what went wrong. `times`: the time and slowest lines too, else
    only what went wrong."""
    if g is None:
        return ""
    lines = []
    if times and (line := glance.times(g)):
        lines.append(line)
    if doing := glance.doing(g, signed_in):
        lines.append(doing)
    elif times and (slow := glance.slowest(g, signed_in)):
        lines.append(slow)
    found = glance.warnings(g)
    return T.glance(lines, found) if lines or found else ""


def _chip_meta(lane: LaneData, c, now: datetime) -> Markup | str:
    """A block's line in the route list: how long it took, how it's going, or when it's due."""
    ran = [s for s in c.steps if s.id]
    match c.state:
        case "done":
            took = sum(_took(lane, s) for s in ran if s.kind not in plan.ASKS)
            return span(timedelta(seconds=took)) if took >= 1 else ""
        case "skipped":
            return "skipped"
        case "failed":
            return "failed"
        case "stopped":
            at = next((s for s in reversed(ran) if s.started_at), None)
            took = _dt(at.ended_at) - _dt(at.started_at) if at and at.ended_at else None
            return f"stopped {span(took)} in" if took else "stopped"
        case "waiting":
            return "your turn"
        case "now":
            live = next((s for s in ran if s.state == "running"), c.last)
            if c.container or live.kind != "agent":
                return _doing(lane, live, now)
            if not live.started_at:
                return "starting"
            usual = estimate(lane.known, live)
            about = f", usually {span(timedelta(seconds=usual))}" if plan.label(live) in lane.known else ""
            return f"{span(now - _dt(live.started_at))} so far{about}"
        case "next":
            return "under way" if c.container and ran else "next"
    eta = lane.etas.get(c.steps[0].position)
    return when(eta.start, now) if eta else ""


def trail(steps: list[Step], job: Job) -> Markup:
    """The way a job went through its workflow, block by block: each step that ran or was passed
    over, and the output it left by where it chose one."""
    shown = [s for s in plan.shown(steps) if s.state in ("done", "failed", "skipped", "stopped")]
    items = [
        {"state": s.state, "href": step_href(job, s), "label": plan.label(s), "visit": s.visit,
         "port": s.port if s.port and s.port not in ("next", "done", "replied") else ""}
        for s in shown
    ]  # fmt: skip
    return T.trail(items)


def step_href(job: Job, step: Step) -> str:
    """A step's sheet. Steps of a job that hasn't started aren't stored yet, so go by position."""
    return f"/steps/{step.id}" if step.id else f"/jobs/{job.id}/planned/{step.position}"


def when(at: datetime, now: datetime) -> Markup:
    """A time to come or gone, in words; the page's script shows it on the viewer's clock."""
    delta = at - now
    words = f"in {span(delta)}" if delta.total_seconds() > 30 else ("now" if delta.total_seconds() > -60 else f"{span(-delta)} ago")
    return T.when(at.isoformat(), words)


def action_form(action: str, label: str, *, job: int | None = None, step: int | None = None, value: str = "",
                slug: str = "", back: str = "", confirm: str = "", danger: bool = False, position: int | None = None) -> Markup:  # fmt: skip
    """A button that posts an action. A step still to come has no id yet: it goes by its position."""
    where = {"step": step} if step else {"position": position} if position else {}
    return T.action_form(_hidden(action=action, job=job, value=value, slug=slug, back=back, **where), label, confirm, danger)


def select_form(name: str, current: str, values: tuple[str, ...], unset: str, labels: dict[str, str] | None = None, **fields) -> Markup:
    """A select that saves on change. The first option is "" (`unset` says what that means); each
    value shows as its label, if it has one."""
    fields = {k: v for k, v in fields.items() if k != "value"}
    return T.select_form(name, _hidden(name=name, **fields), current, values, unset, labels or {})


def setting_row(label: str, control: str, hint: str = "") -> Markup:
    """One simple setting (docs/ux/components.md, Setting row): its label, a short hint under it if
    it needs one, and its control on the right."""
    return T.setting_row(label, control, hint)


def settings_card(title: str, rows: str, id: str = "", after: str = "") -> Markup:
    """A group of setting rows in one card, then anything `after` them (a list)."""
    return T.settings_card(title, rows, id, after)


CHANGE_HINT = "Or say what to change."  # a staged change's


def reply_form(job: Job, placeholder: str, back: str, action: str = "note") -> Markup:
    return T.reply_form(_hidden(action=action, job=job.id, back=back), placeholder)


def approve_button(job: Job, step: Step, label: str, back: str) -> Markup:
    """The Architect's answer to a check-in or a pick with nothing to add (Control.approve): theirs, not a skip."""
    return action_form("approve", label, job=job.id, step=step.id, back=back or f"/p/{job.slug}")


def skip_button(job: Job, step: Step, label: str = "Skip", back: str = "") -> Markup:
    return action_form("skip", label, job=job.id, step=step.id, position=step.position, back=back or f"/p/{job.slug}",
                       confirm="" if step.kind in plan.ASKS else f"Skip {plan.label(step)}?")  # fmt: skip


def options_html(job: Job, shown: list[options.Option], pick: bool, back: str) -> Markup:
    """Options side by side, each with its pictures (tap one for the whole thing) and, while
    the Architect's pick is awaited, a button to pick it: the same as replying with its letter."""
    items = [
        {"urls": [option_image(job, name) for name in o.images], "letter": o.letter, "title": o.title, "description": o.description,
         "where": o.where, "button": action_form("note", f"Pick {o.letter}", job=job.id, value=o.letter, back=back) if pick else ""}
        for o in shown
    ]  # fmt: skip
    return T.options(items)


def design_html(job: Job, design: options.Design) -> Markup:
    """The rest of a design round, under its directions: the doc, the pages they share, the
    round's pick and what else it asks."""
    return T.design(option_image(job, design.doc) if design.doc else "", [option_image(job, name) for name in design.pages],
                    design.recommendation, design.questions)  # fmt: skip


def option_image(job: Job, name: str) -> str:
    return f"/jobs/{job.id}/options/{name}"


def read_notes(path: Path, keep: int = 4) -> list[str]:
    try:
        lines = path.read_text(errors="replace").splitlines()
    except FileNotFoundError:
        return []
    return [line.strip() for line in lines if line.strip()][-keep:]


def _hidden(**fields) -> Markup:
    return T.hidden([(k, str(v)) for k, v in fields.items() if v not in (None, "")])


def _links(links: dict[str, str]) -> Markup | str:
    safe = [(k, v) for k, v in links.items() if v.startswith(("https://", "http://"))]
    return T.links(safe) if safe else ""


def _pause(p: Project, back: str) -> Markup:
    if p.paused:
        return action_form("resume", "Resume project", slug=p.slug, back=back)
    return action_form("pause", "Pause project", slug=p.slug, back=back)


def _tone(lane: LaneData) -> str:
    job, step = lane.job, plan.current(lane.steps)
    if job is None or job.state not in ACTIVE:
        return "finished"
    if lane.project.paused:
        return "paused"
    if job.state == "waiting":
        return "waiting"
    if step and step.error:
        return "retrying"
    return "running" if job.state == "running" else "queued"


def _state_tone(s: Step) -> str:
    return {"done": "finished", "failed": "trouble", "stopped": "trouble", "running": "running", "waiting": "waiting"}.get(s.state, "")


def _doing(lane: LaneData, s: Step, now: datetime) -> str:
    if s.kind == "agent":
        so_far = now - _dt(s.started_at) if s.started_at else timedelta(0)
        usual = estimate(lane.known, s)
        about = f" (usually {span(timedelta(seconds=usual))})" if plan.label(s) in lane.known else ""
        return f"{s.name}, {span(so_far)} in{about}"
    return {"checks": "waiting for CI", "deploy": "deploying", "merge": "merging", "pr": "opening a PR",
            "lint": "checking golem's rules", "push": "pushing", "setup": "setting up",
            "checkin": "waiting for you to try it", "choose": "waiting for your pick",
            "pick": "waiting for your pick of its trial's arms",
            "promote": "staged, waiting for you to promote it"}.get(s.kind, plan.label(s))  # fmt: skip


def _took(lane: LaneData, s: Step) -> float:
    """Seconds a step took: an agent step's runs, or golem's step start to end."""
    tally = lane.tallies.get(s.id)
    if s.kind == "agent" and tally and tally.seconds:
        return tally.seconds
    if s.started_at and s.ended_at:
        return (_dt(s.ended_at) - _dt(s.started_at)).total_seconds()
    return 0.0


def _seconds(run: dict) -> float:
    if not run.get("ended_at"):
        return 0.0
    return (_dt(run["ended_at"]) - _dt(run["started_at"])).total_seconds()


def _outcome(run: dict) -> str:
    return {"verdict": "finished", "max_turns": "out of turns", "limit": "hit the usage limit", None: "running"}.get(
        run["outcome"], str(run["outcome"])
    )


def _money(cost: float) -> str:
    return f"${cost:,.2f}" if cost < 100 else f"${cost:,.0f}"


def _count(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        return f"{n / 1000:.0f}k"
    return str(n)


def _n(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


MARKS = {"says": "💬", "call": "→", "result": "←", "error": "✗"}  # a live tail's line, by its kind


def _dt(value: str | None) -> datetime:
    return datetime.fromisoformat(value) if value else datetime.now(UTC)


def _short(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


# The two typefaces, served from /fonts/ (web.py) and kept by browsers for a year, so a changed
# file needs a new name: IBM Plex Sans (variable, 100-700) to read, and Oxanium (variable,
# 200-800), the wordmark's face, for titles. Latin only; anything else falls back to the
# system's. Both are OFL, licences alongside.
FONTS = Path(__file__).parent / "fonts"
FONT_FILES = ("plex-sans.woff2", "oxanium.woff2")
FONT_PRELOADS = Markup().join(T.preload(name) for name in FONT_FILES)

# Masonry: slate and brick. The fonts, the colors (light and dark) and the project colors, shared
# with the projects page (gallery.py). Every text color passes WCAG AA on the surface it's used on.
TOKENS = str(static("tokens.css"))
# Ember, the app icon's gradient, recurs at its angle (135deg, lit from the top-left): --ember
# itself on golem's own face and the toast, --band (slate warming into it) along the header and
# down the sidebar, and --rust, brick lit the same way, on the main buttons and what the Architect says.
TOKENS += f":root {{ --ember:{brand.gradient(brand.EMBER)}; --ember-ink:{brand.EMBER_INK}; }}\n"

STYLE = Markup(TOKENS + str(static("style.css")))  # golem's own CSS, a constant

# Refresh the page's main part when anything changed (events.py), without losing what's open, scrolled
# or being typed; show times on the viewer's clock; open a step's sheet in place.
# The Back link goes back to where the Architect was, and says its name (docs/ux decision U39): a
# trail of the pages they've been to in this tab, kept in sessionStorage. A page that's the same
# place as the last one replaces it (an action coming back, a filter, another job of the same
# project), and going back to the one before takes the last off. A top-level page (no Back link)
# starts the trail again. With nowhere to go back to, the link is the page above, as drawn.
BACK = Markup(static("back.js").rstrip("\n"))


SCRIPT = static("page.js")
