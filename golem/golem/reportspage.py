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
from urllib.parse import quote, urlencode

from . import reports, triage
from .pages import _hidden, action_form, select_form, setting_row, settings_card
from .proposalspage import learned, proposals_card, report_line
from .render import Markup, macros
from .store import Job, Proposal, Report
from .watch import span

STATES = (("new", "New"), ("triaged", "Triaged"), ("accepted", "Taken"), ("dismissed", "Dismissed"), ("", "All"))
SENT_STATES = (("new", "New"), ("", "All"))  # with no triage, reports stay new
SOURCES = (("", "All"), ("agent", "Workers'"), ("golem", "Golem's"), ("architect", "Yours"))
TONES = {"blocked": "trouble", "costly": "waiting", "minor": "finished"}  # the badges' colors
SHOWN = 200
ISSUE_URL_MAX = 7000  # characters in a new-issue link: GitHub turns much longer ones away
DETAIL_MIN = 200  # a detail clipped shorter than this says nothing: left out instead

T = macros("reportspage.html")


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


def page(rows: list[Report], state: str, source: str, now: datetime, t: Triage, on_fixes: int = 0) -> Markup:
    """`rows` leave out the reports on a fix waiting above, `on_fixes` of them (docs/ux R9)."""
    filters = Markup().join((_filters("state", state, STATES, {"source": source}), _filters("source", source, SOURCES, {"state": state})))
    return T.page(proposals_card(t.waiting, "/reports", golems=True, cited=t.cited, backlog=t.backlog), taken_card(t.taken), filters,
                  [_row(r, now) for r in rows], on_fixes, decided_card(t.decided), triage_card(t, now))  # fmt: skip


def maintainers_page(rows: list[Report], state: str, source: str, now: datetime, repo: str, channel: str = "") -> Markup:
    """The page on a box that isn't a golem dev's (GOLEM_DEV): the reports, each with Send to
    maintainers (`send_url`) on `repo`, golem's source on GitHub. No triage and no fixes: golem's
    maintainers make those, in golem's repo."""
    filters = Markup().join((_filters("state", state, SENT_STATES, {"source": source}), _filters("source", source, SOURCES, {"state": state})))
    return T.maintainers_page(repo, filters, [_row(r, now, send_url(r, repo, channel) if repo else "") for r in rows])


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


def triage_card(t: Triage, now: datetime) -> Markup:
    """Triage's settings, as setting rows (docs/ux decision U42): on or off, and the mode it runs
    in; then its latest jobs. Starting over is `just reset-reports` on the box (resetreports.py)."""
    toggle = action_form("triage", "On" if t.on else "Off", value="off" if t.on else "on", back="/reports")
    names = dict(t.modes)
    rows = [setting_row("Triage", toggle, "Turns new reports into proposed fixes to golem.")]
    if names:
        rows.append(setting_row("Mode", select_form("triage-mode", t.mode if t.mode in names else "", tuple(names), "golem's default mode", names,
                                                    action="triage-mode", back="/reports")))  # fmt: skip
    jobs = [(j, f"{cost:.2f}", step, span(now - datetime.fromisoformat(j.created_at))) for j, cost, step in t.jobs]
    lately = T.lately(jobs) if jobs else ""
    return settings_card("Triage", Markup().join(rows), id="triage", after=Markup().join((lately, learned(t.brief, now))))


def taken_card(taken: list[Proposal]) -> Markup | str:
    """The fixes the Architect took that golem isn't running yet, each closed by the commit that
    makes it (docs/ux R6): its prompt again, Mark fixed, and Not doing it until a commit names it."""
    if not taken:
        return ""
    rows = [
        (p, triage.name(p), _hidden(action="fix-fixed", proposal=p.id, back="/reports"),
         _hidden(action="proposal", proposal=p.id, value="reject", back="/reports"))
        for p in taken
    ]  # fmt: skip
    return T.taken_card(rows)


def decided_card(decided: list[Proposal]) -> Markup | str:
    if not decided:
        return ""
    return T.decided_card([(p, triage.name(p)) for p in decided])


def fix_page(p: Proposal, prompt: str) -> Markup:
    """A fix to golem the Architect took: its prompt, to copy into a Claude Code session in golem's
    repo. Mark fixed until golem is running it."""
    fixed = _hidden(action="fix-fixed", proposal=p.id, back=f"/reports/proposals/{p.id}") if p.state == "accepted" and p.stage != "fixed" else ""
    return T.fix_page(p, triage.name(p), fixed, prompt)


def _filters(name: str, current: str, choices: tuple[tuple[str, str], ...], keep: dict[str, str]) -> Markup:
    return T.filters(name, [(f"/reports?{urlencode({**keep, name: value})}", label, value == current) for value, label in choices])


def _row(r: Report, now: datetime, send: str = "") -> Markup:
    """A report in a line (docs/ux decision R9): how bad, what happened, how often and when, with
    where, triage's word on it and its detail folded; and, off a golem dev's box, `send`: its
    Send to maintainers link (send_url), read after the detail."""
    when = span(now - datetime.fromisoformat(r.last_seen)) + " ago"
    times = f"{r.count}× · " if r.count > 1 else ""
    where = [x for x in (r.kind, r.slug, r.label, r.model, f"golem {r.version[:7]}" if r.version else "") if x]
    if r.count > 1:
        where.append(f"first {span(now - datetime.fromisoformat(r.first_seen))} ago")
    return T.row(r, TONES.get(r.impact, "finished"), report_line(r), times, when, where, send)

