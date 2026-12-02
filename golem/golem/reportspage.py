"""The Reports page (/reports): what got in the way of golem's workers, about golem itself
(reports.py), from both sources: their own reports and golem's incidents. The Architect reads it to see
how many there are and whether they say anything, turns golem's triage of them on or off, and
takes or turns down the fixes to golem it proposes (triage.py): taking one opens its prompt
(/reports/proposals/<id>), to paste into a Claude Code session in golem's repo. Starting it all
over, after a big change to golem, is `just reset-reports` on the box (resetreports.py), never a
page. Signed in only: they quote runs and errors.

That's a golem dev's box (GOLEM_DEV). Anyone else's doesn't change golem, so it has no triage
and no fixes (`maintainers_page`): each report has Send to maintainers instead, a new GitHub issue
on golem's repo with the report filled in (`send_url`), which the Architect reads over and
submits from their own account, or doesn't.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from urllib.parse import quote, urlencode

from . import reports, triage
from .pages import _hidden, action_form, select_form, setting_row, settings_card
from .proposalspage import learned, proposals_card, report_line
from .store import Job, Proposal, Report
from .watch import span

STATES = (("new", "New"), ("triaged", "Triaged"), ("accepted", "Taken"), ("dismissed", "Dismissed"), ("", "All"))
SENT_STATES = (("new", "New"), ("", "All"))  # with no triage, reports stay new
SOURCES = (("", "All"), ("agent", "Workers'"), ("golem", "Golem's"), ("architect", "Yours"))
TONES = {"blocked": "trouble", "costly": "waiting", "minor": "finished"}  # the badges' colors
SHOWN = 200
ISSUE_URL_MAX = 7000  # characters in a new-issue link: GitHub turns much longer ones away
DETAIL_MIN = 200  # a detail clipped shorter than this says nothing: left out instead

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


def maintainers_page(rows: list[Report], state: str, source: str, now: datetime, repo: str, channel: str = "") -> str:
    """The page on a box that isn't a golem dev's (GOLEM_DEV): the reports, each with Send to
    maintainers (`send_url`) on `repo`, golem's source on GitHub. No triage and no fixes: golem's
    maintainers make those, in golem's repo."""
    filters = _filters("state", state, SENT_STATES, {"source": source}) + _filters("source", source, SOURCES, {"state": state})
    body = (
        "<div class=card><ol class=reports>" + "".join(_row(r, now, send_url(r, repo, channel) if repo else "") for r in rows) + "</ol></div>"
        if rows else "<p class=empty>No reports here.</p>"
    )  # fmt: skip
    if repo:
        how = (f"<p class=hint>golem's maintainers fix golem itself. Open a report and <b>Send to maintainers</b> opens a new "
               f"issue on <a href='https://github.com/{escape(repo)}/issues'>{escape(repo)}</a> with it filled in, to read over "
               "and submit from your GitHub account: it can quote this golem's logs. Nothing is sent unless you submit it.</p>")  # fmt: skip
    else:
        how = "<p class=hint>golem doesn't know where its source is on GitHub (GOLEM_SOURCE: run <code>bin/bootstrap.sh</code> on the box).</p>"
    return f"<section class=reports-page><h2 class=section-title>Reports</h2>{ABOUT}{how}{filters}{body}</section>"


def send_url(r: Report, repo: str, channel: str = "") -> str:
    """A new issue on golem's repo (`repo`, owner/name) with the report filled in, for the
    Architect to read over and submit from their own GitHub account. It leaves out what's only
    this box's (the project, the job's number); its detail, if the link would be too long, keeps
    its start and its end."""
    title = f"[{r.kind}] {reports.headline(r.source, None, r.summary)}"
    running = f"golem {r.version[:7]}" if r.version else "golem"
    facts = [f"**Impact:** {r.impact}", f"**Running:** {running}{f' on {channel}' if channel else ''}"]
    if r.label or r.model:
        facts.append("**Where:** " + ", ".join(x for x in (f"step {r.label}" if r.label else "", f"model {r.model}" if r.model else "") if x))
    if r.count > 1:
        facts.append(f"**Seen:** {r.count} times since {r.first_seen[:10]}")

    def url(detail: str) -> str:
        lines = [f"Sent from a golem's Reports page (its report #{r.id}).", "", *(f"- {f}" for f in facts)]
        if detail:
            lines += ["", "**What happened**", "", "````", detail, "````"]
        lines += ["", "<!-- Read it over before you submit it: it can quote this golem's logs. -->"]
        return f"https://github.com/{quote(repo)}/issues/new?" + urlencode({"title": title[:200], "body": "\n".join(lines)})

    keep = len(r.detail)
    while True:
        clipped = keep < len(r.detail)
        if clipped and keep < DETAIL_MIN:
            return url("")
        link = url(f"{r.detail[: keep // 2]}\n…\n{r.detail[-(keep // 2):]}" if clipped else r.detail)
        if len(link) <= ISSUE_URL_MAX:
            return link
        keep = keep * 2 // 3


def triage_card(t: Triage, now: datetime) -> str:
    """Triage's settings, as setting rows (docs/ux decision U42): on or off, and the mode it runs
    in; then its latest jobs. Starting over is `just reset-reports` on the box (resetreports.py)."""
    toggle = action_form("triage", "On" if t.on else "Off", value="off" if t.on else "on", back="/reports")
    names = dict(t.modes)
    rows = setting_row("Triage", toggle, "golem's own look at the new reports: what in golem causes them, and what to change.")
    if names:
        rows += setting_row("Mode", select_form("triage-mode", t.mode if t.mode in names else "", tuple(names), "golem's default mode", names,
                                                action="triage-mode", back="/reports"))  # fmt: skip
    how = (
        f"<p>When golem has nothing else to do, at most every {_hours(triage.MIN_GAP)} hours, once {triage.BATCH} reports are "
        f"new, the oldest has waited {_hours(triage.WAIT)} hours or one you asked for has waited "
        f"{_hours(triage.ASKED_WAIT)} hour{'' if _hours(triage.ASKED_WAIT) == 1 else 's'}, "
        f"It reads yours first. Its fixes join a backlog, the worst first; you see the top {triage.SHOWN_FIXES}, and the "
        f"rest come up as you decide. It adds new reports to a fix already waiting rather than proposing it again, and "
        f"re-rates it when the evidence says so. Past {triage.BACKLOG} waiting, the lowest are set aside.</p>"
        "<p>After a big change to golem, start reports and triage over from the box: <code>just reset-reports</code> "
        "(over ssh) says what it would delete and asks first.</p>"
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


def _row(r: Report, now: datetime, send: str = "") -> str:
    """A report in a line (docs/ux decision R9): how bad, what happened, how often and when, with
    where, triage's word on it and its detail folded; and, off a golem dev's box, `send`: its
    Send to maintainers link (send_url), read after the detail."""
    when = span(now - datetime.fromisoformat(r.last_seen)) + " ago"
    times = f"{r.count}× · " if r.count > 1 else ""
    where = [escape(x) for x in (r.kind, r.slug, r.label, r.model, f"golem {r.version[:7]}" if r.version else "") if x]
    if r.count > 1:
        where.append(f"first {span(now - datetime.fromisoformat(r.first_seen))} ago")
    note = f"<p class=hint>Triage: {escape(r.note)}</p>" if r.note else ""
    detail = f"<pre class=log>{escape(r.detail)}</pre>" if r.detail else ""
    back = f" <span class='badge trouble'>came back after F{r.came_back}</span>" if r.came_back else ""
    sending = f"<div class=row-form><a class=button href='{escape(send)}' target=_blank rel=noopener>Send to maintainers ↗</a></div>" if send else ""
    return (
        f"<li class=report><details><summary><span class='badge {TONES.get(r.impact, 'finished')}'>{escape(r.impact)}</span>"
        f"<span class=report-line>{report_line(r)}{back}</span><span class=muted>{times}{when}</span></summary>"
        f"<p class=sub>#{r.id} · {' · '.join(where)}</p>{note}{detail}{sending}</details></li>"
    )
