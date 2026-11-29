"""The Reports page (/reports): what got in the way of golem's workers, about golem itself
(reports.py), from both sources: their own reports and golem's incidents. The Architect reads it to see
how many there are and whether they say anything, turns golem's triage of them on or off, and
takes or turns down the fixes to golem it proposes (triage.py): taking one opens its prompt
(/reports/proposals/<id>), to paste into a Claude Code session in golem's repo. Once a big
change to golem has made most of them out of date, the Architect clears them all, triage too, after an
are-you-sure. Signed in only: they quote runs and errors.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from urllib.parse import urlencode

from . import triage
from .pages import _hidden, action_form, select_form, setting_row, settings_card
from .proposalspage import learned, proposals_card, report_line
from .store import Job, Proposal, Report
from .watch import span

STATES = (("new", "New"), ("triaged", "Triaged"), ("accepted", "Taken"), ("dismissed", "Dismissed"), ("", "All"))
SOURCES = (("", "All"), ("agent", "Workers'"), ("golem", "Golem's"), ("architect", "Yours"))
TONES = {"blocked": "trouble", "costly": "waiting", "minor": "finished"}  # the badges' colors
SHOWN = 200

ABOUT = (
    "<p class=hint>What got in the way of golem's workers, about golem itself, not the projects: their own "
    "reports (<code>golem report</code>, at most two a step), golem's incidents (a failed try at a step, "
    "the loop guard, merges with main that keep conflicting, runs out of turns), counted up when the same "
    "trouble comes again, and yours: <b>Create a report</b> on a stopped or failed step has an agent write "
    "one from its logs.</p>"
)


@dataclass
class Triage:
    """What the page says about golem's triage: whether it's on, its latest jobs with what each
    cost, golem's proposals for itself awaiting the Architect, and those they've decided on."""

    on: bool
    jobs: list[tuple[Job, float, int | None]]  # the latest first: each with its cost and its triage step
    waiting: list[Proposal]  # the top of the backlog, in order (triage.ranked)
    decided: list[Proposal]
    mode: str = ""  # the mode it runs in (the Architect's setting), "" for golem's default
    modes: tuple[tuple[str, str], ...] = ()  # (key, name): golem's modes, to pick from
    cited: dict[int, list[Report]] = field(default_factory=dict)  # the reports each waiting fix answers, by its id
    backlog: list[Proposal] = field(default_factory=list)  # the rest of the backlog, in order
    taken: list[Proposal] = field(default_factory=list)  # fixes the Architect took that golem isn't running yet
    brief: tuple[str, str, str] | None = None  # what golem has learned from the Architect's decisions on its fixes (digest.py)


def page(rows: list[Report], state: str, source: str, now: datetime, t: Triage, on_fixes: int = 0) -> str:
    """`rows` leave out the reports on a fix waiting above, `on_fixes` of them (docs/ux R9)."""
    filters = _filters("state", state, STATES, {"source": source}) + _filters("source", source, SOURCES, {"state": state})
    body = "<div class=card><ol class=reports>" + "".join(_row(r, now) for r in rows) + "</ol></div>" if rows else "<p class=empty>No reports here.</p>"
    if on_fixes:
        body += f"<p class=hint>{on_fixes} more {'are' if on_fixes != 1 else 'is'} folded on the fixes waiting above.</p>"
    # what waits on the Architect, then what happened, then the feature's settings (docs/ux decision U25)
    return (
        f"<section class=reports-page>{proposals_card(t.waiting, '/reports', golems=True, cited=t.cited, backlog=t.backlog)}"
        f"{taken_card(t.taken)}<h2 class=section-title>Reports</h2>"
        f"{ABOUT}{filters}{body}{decided_card(t.decided)}{triage_card(t, now)}</section>"
    )


CLEAR = (
    "Clear every report about golem and all its triage? This deletes every report, new or old, golem's "
    "proposals for itself (waiting or decided, so triage forgets why you turned any down) and its triage "
    "jobs. It can't be undone."
)


def triage_card(t: Triage, now: datetime) -> str:
    """Triage's settings, as setting rows (docs/ux decision U42): on or off, the mode it runs in,
    and clearing it all; then its latest jobs."""
    toggle = action_form("triage", "On" if t.on else "Off", value="off" if t.on else "on", back="/reports")
    names = dict(t.modes)
    rows = setting_row("Triage", toggle, "golem's own look at the new reports: what in golem causes them, and what to change.")
    if names:
        rows += setting_row("Mode", select_form("triage-mode", t.mode if t.mode in names else "", tuple(names), "golem's default mode", names,
                                                action="triage-mode", back="/reports"))  # fmt: skip
    rows += setting_row("Clear", action_form("reports-clear", "Clear all reports and triage", back="/reports", confirm=CLEAR, danger=True),
                        "Once they're out of date.")  # fmt: skip
    how = (
        f"<p>When golem has nothing else to do, at most every {_hours(triage.MIN_GAP)} hours, once {triage.BATCH} reports are "
        f"new, the oldest has waited {_hours(triage.WAIT)} hours or one you asked for has waited "
        f"{_hours(triage.ASKED_WAIT)} hour{'' if _hours(triage.ASKED_WAIT) == 1 else 's'}, "
        f"It reads yours first. Its fixes join a backlog, the worst first; you see the top {triage.SHOWN_FIXES}, and the "
        f"rest come up as you decide. It adds new reports to a fix already waiting rather than proposing it again, and "
        f"re-rates it when the evidence says so. Past {triage.BACKLOG} waiting, the lowest are set aside.</p>"
    )
    jobs = "".join(
        (f"<li><a href='/steps/{step}'>job #{j.id}</a>" if step else f"<li>job #{j.id}")
        + f" {escape(j.state)} · {span(now - datetime.fromisoformat(j.created_at))} ago · ${cost:.2f}</li>"
        for j, cost, step in t.jobs
    )
    lately = f"<p class=sub>Lately:</p><ol class=links-list>{jobs}</ol>" if jobs else ""
    return settings_card("Triage", rows, how, id="triage", after=lately + learned(t.brief, now))


def taken_card(taken: list[Proposal]) -> str:
    """The fixes the Architect took that golem isn't running yet, each closed by the commit that
    makes it (docs/ux R6): its prompt again, Mark fixed, and Not doing it until a commit names it."""
    if not taken:
        return ""
    rows = ""
    for p in taken:
        if p.stage == "merged":
            where = f"on main as <code>{escape(p.fix_commit[:7])}</code>: fixed once golem is running it"
            drop = ""
        else:
            where = f"waiting for a commit with <code>Golem-Fix: {triage.name(p)}</code>"
            drop = (f"<form method=post action=/act class=inline>{_hidden(action='proposal', proposal=p.id, value='reject', back='/reports')}"
                    "<button class=quiet>Not doing it</button></form>")  # fmt: skip
        fixed = f"<form method=post action=/act class=inline>{_hidden(action='fix-fixed', proposal=p.id, back='/reports')}<button>Mark fixed</button></form>"
        rows += (
            f"<li><b>{triage.name(p)}</b> {escape(p.title)}<span class=sub>{where}</span>"
            f"<div class=row-form><a class=button href='/reports/proposals/{p.id}'>The prompt</a>{fixed}{drop}</div></li>"
        )
    return (
        "<section class='card taken' id=taken><h2>Fixes you took</h2><p class=sub>Each is closed by the commit that makes it: "
        "its prompt asks for a <code>Golem-Fix</code> trailer, and golem marks it merged once main has it and fixed once "
        f"it's running it. Mark fixed covers one made without it.</p><ol class=links-list>{rows}</ol></section>"
    )


def decided_card(decided: list[Proposal]) -> str:
    if not decided:
        return ""
    rows = "".join(
        f"<li>{'👍' if p.state == 'accepted' else '👎'} {triage.name(p)} "
        + (f"<a href='/reports/proposals/{p.id}'>{escape(p.title)}</a>" if p.state == "accepted" else escape(p.title))
        + (" · fixed" if p.stage == "fixed" else "")
        + (f"<span class=sub>“{escape(p.reason)}”</span>" if p.reason else "")
        + "</li>"
        for p in decided
    )
    return f"<section class=card><h2>What you decided</h2><ol class=links-list>{rows}</ol></section>"


def fix_page(p: Proposal, prompt: str) -> str:
    """A fix to golem the Architect took: its prompt, to copy into a Claude Code session in golem's repo."""
    copy = (
        "<button type=button class=primary onclick=\"navigator.clipboard.writeText(document.getElementById('fix').value)"
        ".then(() => this.textContent = 'Copied')\">Copy the prompt</button>"
    )
    name = triage.name(p)
    state = {"open": "Not decided yet.", "rejected": "You turned it down.", "dismissed": "You dismissed it."}.get(p.state, "")
    fixed = ""
    if p.state == "accepted":
        state = {
            "": f"You took it: golem marks it merged once a commit on main ends with <code>Golem-Fix: {name}</code>.",
            "merged": f"You took it, and it's on main as <code>{escape(p.fix_commit[:7])}</code>: fixed once golem is running it.",
            "fixed": "Fixed: golem is running it.",
        }.get(p.stage, "You took it.")
        if p.stage != "fixed":
            fixed = f"<form method=post action=/act class=inline>{_hidden(action='fix-fixed', proposal=p.id, back=f'/reports/proposals/{p.id}')}<button>Mark fixed</button></form>"
    return (
        f"<section class='card fix'><h2>{name}: {escape(p.title)}</h2><p class=sub>{state} Paste this into a Claude Code session "
        f"in golem's repo: it has the fix and the reports it answers.</p><div class=row-form>{copy}{fixed}</div>"
        f"<textarea id=fix readonly rows=24 aria-label='The prompt'>{escape(prompt)}</textarea></section>"
    )


def _hours(delta) -> int:
    return int(delta.total_seconds() // 3600)


def _filters(name: str, current: str, choices: tuple[tuple[str, str], ...], keep: dict[str, str]) -> str:
    links = "".join(
        f"<a href='/reports?{urlencode({**keep, name: value})}'{' class=on' if value == current else ''}>{label}</a>"
        for value, label in choices
    )
    return f"<nav class=windows aria-label='{name}'>{links}</nav>"


def _row(r: Report, now: datetime) -> str:
    """A report in a line (docs/ux decision R9): how bad, what happened, how often and when, with
    where, triage's word on it and its detail folded."""
    when = span(now - datetime.fromisoformat(r.last_seen)) + " ago"
    times = f"{r.count}× · " if r.count > 1 else ""
    where = [escape(x) for x in (r.kind, r.slug, r.label, r.model, f"golem {r.version[:7]}" if r.version else "") if x]
    if r.count > 1:
        where.append(f"first {span(now - datetime.fromisoformat(r.first_seen))} ago")
    note = f"<p class=hint>Triage: {escape(r.note)}</p>" if r.note else ""
    detail = f"<pre class=log>{escape(r.detail)}</pre>" if r.detail else ""
    back = f" <span class='badge trouble'>came back after F{r.came_back}</span>" if r.came_back else ""
    return (
        f"<li class=report><details><summary><span class='badge {TONES.get(r.impact, 'finished')}'>{escape(r.impact)}</span>"
        f"<span class=report-line>{report_line(r)}{back}</span><span class=muted>{times}{when}</span></summary>"
        f"<p class=sub>#{r.id} · {' · '.join(where)}</p>{note}{detail}</details></li>"
    )
