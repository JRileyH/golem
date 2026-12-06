"""golem's widget: a panel on golem's own apps, for the Architect only.

Every golem app loads golem's script (`<script src="https://golem.<domain>/widget.js" defer>`,
skills/new-repo.md). On a browser without golem's cookie `golem-widget` it does nothing, so the
apps' visitors never see it or load more of it. golem sets that cookie for the whole domain when
the Architect signs in (and their Settings turn it on or off on a device). With it, the script
draws a small panel the Architect can drag anywhere and tuck into a tab on the side of the screen,
both remembered on that site. The panel's inside is golem's own page, /widget/<the site>, framed:

- It's golem's: the Architect's sign-in stays on golem's side, and the app's code can't read it
  or press its buttons. Only golem's apps' addresses may frame it (`frame-ancestors`); signed out,
  it tells the script to go, and clears the cookie.
- It acts only on the Architect's clicks inside it, through the same actions golem's pages take
  (/act). The script and the panel speak by postMessage, each checking the other's origin. The
  panel only ever tells the script to resize it, reload the page, go, start or stop pointing, or
  outline an element it pointed at: it hands the app's page nothing of golem's. The script tells
  the panel only about the page (its address, title and window) and the elements the Architect
  picks on it, and the panel only shows those, for them to send with a request or not: nothing
  the page says reaches golem without their click.
- It has tabs, so it can do more without taking more room: Ask, to ask for a change to what's on
  the page, pointing at the elements it's about (pointing.py: the job's agents get the page and
  each element, its selector, text, attributes, look and HTML), or, on a staged change's preview,
  a change to that change; Staged, to see each staged change's preview at the site's own address
  and promote or drop it (staged.py); and Trials, to see a trial's arms the same way and pick one
  (trials.py). Staged and Trials switch what the site shows by the project's cookie, so one
  preview shows at a time.
"""

from __future__ import annotations

import json

from . import plan, staged, trials
from .pages import TOKENS, _count, _hidden, _money
from .render import Markup, macros, static
from .staged import Item
from .store import ACTIVE, Job, Project, Trial
from .trials import Side

T = macros("widget.html")
COOKIE = "golem-widget"  # on a browser where the Architect is signed in to golem: the apps load the panel
TABS = (("ask", "Ask"), ("staged", "Staged"), ("trials", "Trials"))  # (key, name): what the panel can do, a tab each
SHOWN = ("ready", "changing", "promoting")  # a staged change whose preview is up to look at (changing: the one before the change)


def slug_of(site: str, base_domain: str) -> str:
    """The project a site is (`counter.unlaunched.dev`, a port and all locally), or "" for none."""
    host = site.split(":", 1)[0].lower()
    suffix = f".{base_domain}"
    slug = host[: -len(suffix)] if host.endswith(suffix) else ""
    return slug if slug and "." not in slug else ""


def script(golem: str) -> str:
    """widget.js, for golem at `golem` (its origin)."""
    return SCRIPT.replace("__GOLEM__", json.dumps(golem)[1:-1])


def frame_ancestors(base_domain: str, secure: bool) -> str:
    """Who may frame the panel: golem's apps, and nobody else."""
    return f"frame-ancestors https://*.{base_domain}" if secure else "frame-ancestors http://*.localhost:*"


def showing(viewing: str, staged_jobs: list[Job], arms: list[Job]) -> str:
    """What the site shows a browser whose cookie says `viewing`, as a job's agents read it
    (pointing.Pointed.showing): "" for the live site, or a preview that's gone."""
    for job in staged_jobs:
        if viewing and staged.variant(job) == viewing:
            return f"the preview of staged change #{job.id} ({plan.title(job)}), which isn't live yet"
    for job in arms:
        if viewing and trials.variant(job) == viewing:
            return f"arm {trials.arm_name(job)} of trial {job.trial} ({plan.title(job)}), which isn't live"
    return ""


def page(parent: str, cookie_domain: str, secure: bool, project: Project | None, signed_in: bool,
         trial: Trial | None, sides: list[Side], viewing: str, flash: str, site: str, items: list[Item] = (),
         asked: int = 0) -> Markup:  # fmt: skip
    """The panel's inside. `parent`: the origin of the site it's on, the only one it speaks to;
    `viewing`: the variant that site's cookie says this browser sees ("" for the live site);
    `items`: the project's staged changes; `asked`: the job a request from the Ask tab just started."""
    config = {"parent": parent, "domain": cookie_domain, "secure": secure, "signedIn": signed_in,
              "cookie": trials.cookie(project.slug) if project else "", "stale": False, "acted": bool(flash),
              "asked": bool(asked), "draft": f"golem-ask-{site}"}  # fmt: skip
    tabs, ask, staged_part, trials_part = [], "", "", ""
    if signed_in and project is not None:
        up = {trials.variant(s.job) for s in sides if s.preview == "up" and s.job.state in ACTIVE} if trial and not trial.pick else set()
        shown = {staged.variant(i.job) for i in items if i.where in SHOWN}
        config["stale"] = bool(viewing) and viewing not in up | shown  # its preview is gone: the live site again
        now = "" if config["stale"] else viewing
        counts = {"ask": 0, "staged": len(items), "trials": 1 if trial else 0}
        first = next((key for key, _ in TABS if counts[key]), TABS[0][0])  # what's waiting, else Ask (unless they were elsewhere: PANEL_JS)
        tabs = [(key, name, counts[key], key == first) for key, name in TABS]
        ask = _ask(project, site, showing(now, [i.job for i in items], [s.job for s in sides]), _shown(items, now))
        staged_part = _staged(project, items, now, shown, site)
        trials_part = _trials(project, trial, sides, now, up, site)
    return T.page(STYLE, config, PANEL_JS, signed_in, project, tabs, flash, asked, ask, staged_part, trials_part)


def _shown(items: list[Item], viewing: str) -> Job | None:
    """The staged change whose preview the site shows this browser, if it's ready to change."""
    return next((i.job for i in items if i.ready and viewing and staged.variant(i.job) == viewing), None)


def _ask(project: Project, site: str, shows: str, changing: Job | None = None) -> Markup:
    """A request about what's on the page, pointing at what it's about: the panel's script fills in
    the page and what's picked (PANEL_JS), and sends them only with the request. On a staged
    change's preview, ready to look at (`changing`), it can be a change to that change instead
    (Scheduler.change): built again on its branch, its preview comes back to look at."""
    return T.ask(site, shows, changing.id if changing is not None else None, project.yolo)


WHERE = {"building": "being built", "changing": "being changed as you asked", "ready": "ready to look at", "rebuilding": "being built again on top of what went live",
         "promoting": "going live"}  # fmt: skip


def _staged(project: Project, items: list[Item], viewing: str, shown: set[str], site: str) -> Markup:
    """The project's staged changes: which the site shows, each change in a line with what's new,
    and promoting or dropping it."""
    views = [("", "Live")] + [(staged.variant(i.job), plan.title(i.job)) for i in items]
    back = f"/widget/{site}"
    rows = []
    for i in items:
        job = i.job
        notes = [WHERE[i.where]]
        if i.unseen and i.rebuilt:
            notes.append("rebuilt since you looked")
        elif i.unseen:
            notes.append("new: you haven't looked yet")
        rows.append({
            "title": plan.title(job), "slug": job.slug, "id": job.id, "notes": notes,
            "promote": _hidden(action="staged-promote", job=job.id, back=back) if i.ready else "",
            "drop": _hidden(action="staged-drop", job=job.id, back=back) if i.where != "promoting" else "",
            "confirm": f"Drop {plan.title(job)}? Its PR closes and its preview goes.",
        })  # fmt: skip
    return T.staged(project, [(key, name, key == viewing, key == "" or key in shown) for key, name in views], rows)


def _trials(project: Project, trial: Trial | None, sides: list[Side], viewing: str, up: set[str], site: str) -> Markup:
    """The project's trial waiting on the Architect: which arm the site shows, each arm in a line,
    and the pick. Nothing waiting: says so."""
    if trial is None:
        return T.trials(project, None, "", "", [], "", [], "")
    views = [("", "Live")] + [(trials.variant(s.job), f"{trials.arm_name(s.job)} · {s.mode}") for s in sides]
    choices = [(s.job.arm, trials.arm_name(s.job), s.ready) for s in sides if s.job.state in ACTIVE]
    return T.trials(
        project, trial, trials.title(trial), trials.address(trial.slug, trial.id),
        [(key, name, key == viewing, key == "" or key in up) for key, name in views], Markup().join(_arm(s) for s in sides), choices,
        _hidden(action="trial-pick", trial=trial.id, back=f"/widget/{site}"),
    )  # fmt: skip


def _arm(s: Side) -> Markup:
    job: Job = s.job
    if job.state not in ACTIVE:
        where = {"done": "done", "killed": "stopped", "failed": "failed"}.get(job.state, job.state)
    elif s.ready:
        where = "ready"
    else:
        step = plan.current(s.steps)
        where = f"on {plan.label(step)}" if step else "starting"
    bits = [where]
    if s.cost.runs:
        bits += [_money(s.cost.cost), f"{_count(s.cost.tokens_in + s.cost.tokens_out)} tokens"]
    return T.arm(trials.arm_name(job), s.mode, bits, s.pr)


STYLE = Markup(TOKENS + str(static("widget.css")))  # golem's own CSS, a constant

# The panel's own script: its size, its tabs, switching which preview the site shows (by the
# project's cookie on the whole domain, as golem's pages set it), and the Ask tab. It says only
# size, reload, hide, pick and outline; what the page says back it only shows, until a click sends it.
PANEL_JS = static("panel.js")

# widget.js: what golem's apps load. Nothing without golem's cookie; with it, the panel.
SCRIPT = str(static("widget.js"))  # served as it is, not put in a page
