"""A project's Proposals tab (docs/ux/pages/proposals.md): golem's proposals for it waiting on the
Architect, each to thumb up (it's built) or down, with why; what the Architect decided lately; and
how golem proposes for it: how often, how many may wait, the mode and the kinds (proposals.py).
Now shows the waiting ones too, folded per project, with the same card.
"""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape

from . import proposals, reports
from .conversation import _linked
from .pages import _hidden, select_form, setting_row, settings_card, signin_card
from .proposals import LENSES, WAITING, kinds
from .digest import AFTER
from .store import EVERY, Project, Proposal, Report
from .watch import span

PRIORITY_TONES = {"critical": "trouble", "major": "waiting", "minor": "finished"}  # a fix's priority, as a Badge's colors


def href(project: Project) -> str:
    return f"/p/{project.slug}/proposals"


def page(project: Project, waiting: list[Proposal], decided: list[Proposal], modes: list[tuple[str, str]], signed_in: bool,
         brief: tuple[str, str, str] | None = None, now: datetime | None = None) -> str:  # fmt: skip
    back = href(project)
    if not signed_in:
        return signin_card(back)
    return open_card(project, waiting, back) + decided_card(decided) + settings(project, modes, back, brief, now)


def open_card(project: Project, waiting: list[Proposal], back: str) -> str:
    """The waiting proposals, or when the next may come."""
    if waiting:
        return proposals_card(waiting, back)
    if project.proposals == "off":
        when = "Proposals are off for it: How often, below, turns them on."
    else:
        when = f"golem looks {escape(project.proposals)}, when there's nothing else to do."
    return f"<section class='card proposals'><h2>golem proposes</h2><p class=empty>Nothing waiting on you. {when}</p></section>"


def proposals_card(waiting: list[Proposal], back: str, golems: bool = False, cited: dict[int, list[Report]] | None = None,
                   backlog: list[Proposal] = ()) -> str:  # fmt: skip
    """golem's proposals awaiting the Architect, each with a thumbs up or down and room for why: the
    one Proposal card (docs/ux decision U28). A project's, oldest first: 👍 builds it, and Dismiss
    takes one off the list saying nothing. golem's own fixes to itself (`golems`, triage.py), the top
    of its backlog in the order given (triage.ranked): 👍 takes it (its prompt opens, for the
    Architect to make), and Dismiss puts its reports back for a later triage (docs/ux R2); each with
    its priority and, folded, the reports it answers (`cited`, by id); and the rest of the backlog
    folded after them (R5)."""
    if not waiting:
        return ""
    if golems:
        title, about = "golem proposes fixes to itself", (
            "From its triage of the reports about golem, the worst first. Taking one gives you a prompt to paste into a "
            "Claude Code session in golem's repo; golem never changes itself. Saying why, either way, steers what triage "
            "proposes next. Dismiss takes one off your list and tells triage nothing: its reports go back for a later triage.")
    else:
        title, about = "golem proposes", (
            "A thumbs up builds it. Saying why, either way, steers what golem proposes next. Dismiss takes one off your list "
            "and tells golem nothing.")
    items = proposal_items(waiting if golems else sorted(waiting, key=lambda p: p.id), back, golems, cited or {})
    more = ""
    if backlog:
        n = len(backlog)
        more = (
            f"<details class=backlog><summary>The backlog: {n} more fix{'es' if n != 1 else ''}, the worst first</summary>"
            "<p class=sub>Each comes up as you decide on those above.</p>"
            f"{proposal_items(backlog, back, golems, cited or {})}</details>"
        )
    return f"<section class='card proposals'><h2>{title}</h2><p class=sub>{about}</p>{items}{more}</section>"


def proposal_items(listed: list[Proposal], back: str, golems: bool, cited: dict[int, list[Report]]) -> str:
    """Proposal cards in the order given, each with its form: Why? and the buttons."""
    if golems:
        buttons = "<button name=value value=accept class=primary>👍 Take it</button>"
        off = "Off your list with no feedback: its reports go back for a later triage"
    else:
        buttons = "<button name=value value=accept class=primary>👍 Build it</button>"
        off = "Off your list with no feedback: golem may suggest it again"
    buttons += f"<button name=value value=reject>👎 Not this</button><button name=value value=dismiss class='quiet dismiss' title='{off}'>Dismiss</button>"
    items = "".join(
        f"<li class=proposal><h4>{escape(p.title)}</h4>{_proposal(p, golems)}{fix_reports(cited.get(p.id, []))}"
        f"<form method=post action=/act>{_hidden(action='proposal', proposal=p.id, back=back)}"
        f"<input name=reason placeholder='Why? (optional)' aria-label='Why, for {escape(p.title)}' maxlength=1000>"
        f"<div class=row-form>{buttons}</div></form></li>"
        for p in listed
    )
    return f"<ol>{items}</ol>"


def _proposal(p: Proposal, golems: bool = False) -> str:
    """A proposal's card, to take in at a glance: a fix's priority, its kind and size, what it gets the
    Architect, what changes, what golem saw and what it costs, with the worker's plan folded away. One
    from before cards has only its body."""
    c = proposals.card(p)
    priority = f"<span class='badge {PRIORITY_TONES[p.priority]}'>{p.priority.capitalize()}</span>" if p.priority in PRIORITY_TONES else ""
    if not c:
        return f"<p class=muted>{priority}{escape(p.lens)}</p><p class=fix-body>{_linked(p.body)}</p>"
    chips = priority + "".join(f"<span class=chip>{escape(x)}</span>" for x in (p.lens, c.get("size")) if x)
    if golems:
        chips += f"<span class='chip muted'>F{p.id}</span>"  # its name (triage.name), for its commit's trailer and the prompts
        if isinstance(c.get("after"), int):
            chips += f"<span class='badge trouble'>Came back after F{c['after']}</span>"  # a fix that didn't work (docs/ux R7)
    changes = "".join(f"<li>{_linked(x)}</li>" for x in c.get("changes") or [])
    facts = "".join(f"<p class=fact><b>{k}</b> {_linked(c[f])}</p>" for k, f in (("Seen", "saw"), ("Trade-off", "tradeoff")) if c.get(f))
    if (r := c.get("rerated")) and isinstance(r, dict):
        was = f" from {escape(str(r.get('from') or 'unrated')).capitalize()}" if r.get("from") != p.priority else ""
        facts += f"<p class=fact><b>Re-rated</b>{was}{': ' + _linked(str(r['why'])) if r.get('why') else ''}</p>"
    how = "How it'd be fixed" if golems else "How it'd be built"
    folded = f"<details class=plan><summary>{how}</summary><p>{_linked(c['plan'])}</p></details>" if c.get("plan") else ""
    return (
        f"<p class=chips>{chips}</p>" + (f"<p class=gain>{_linked(c['gain'])}</p>" if c.get("gain") else "")
        + (f"<ul class=changes>{changes}</ul>" if changes else "") + facts + folded
    )  # fmt: skip


def report_line(r: Report) -> str:
    """A report's line (reports.headline), its job a link: "Worker on job 87: couldn't test in a browser"."""
    text = escape(reports.headline(r.source, r.job_id, r.summary))
    if r.job_id and r.slug:
        job = f"job {r.job_id}"
        text = text.replace(job, f"<a href='/p/{escape(r.slug)}/jobs/{r.job_id}'>{job}</a>", 1)
    return text


def fix_reports(cited: list[Report]) -> str:
    """The reports a fix to golem answers, folded: a line each, with how often (docs/ux decision R1)."""
    if not cited:
        return ""
    lines = "".join(f"<li>{report_line(r)}{f' <span class=muted>{r.count}×</span>' if r.count > 1 else ''}</li>" for r in cited)
    n = len(cited)
    said = f"The {n} reports it answers" if n != 1 else "The report it answers"
    return f"<details class=fix-reports><summary>{said}</summary><ul>{lines}</ul></details>"


def decided_card(decided: list[Proposal]) -> str:
    """What the Architect made of the latest: 👍 or 👎, the job a 👍 became, and why."""
    if not decided:
        return ""
    rows = "".join(
        f"<li>{'👍' if p.state == 'accepted' else '👎'} {escape(p.title)}"
        + (f" <a href='/p/{escape(p.slug)}/jobs/{p.built_by}'>job #{p.built_by}</a>" if p.built_by else "")
        + (f"<span class=sub>“{escape(p.reason)}”</span>" if p.reason else "")
        + "</li>"
        for p in decided
    )
    return f"<section class=card><h2>What you decided</h2><ol class=links-list>{rows}</ol></section>"


def learned(brief: tuple[str, str, str] | None, now: datetime | None) -> str:
    """What golem has learned from the Architect's decisions (digest.py): the brief the prompts get
    in place of the older ones, folded, so it's never a hidden input. "" before there's one."""
    if not brief:
        return ""
    text, _, at = brief
    when = f", {span((now or datetime.now(UTC)) - datetime.fromisoformat(at))} ago" if at else ""
    return (
        f"<details class=learned><summary>What golem has learned from your decisions</summary><p class=sub>Condensed by golem "
        f"every {AFTER} decisions{when}: proposing gets this in place of the older ones.</p><p class=brief>{_linked(text)}</p></details>"
    )


def settings(project: Project, modes: list[tuple[str, str]], back: str, brief: tuple[str, str, str] | None = None,
             now: datetime | None = None) -> str:  # fmt: skip
    """How often golem looks for improvements to propose, how many may wait on the Architect, the mode
    they run in (its default mode unless the Architect says), and which kinds it looks for; and what
    it has learned from the Architect's decisions (`learned`)."""
    slug = project.slug
    names = dict(modes)
    every = select_form("proposals", "" if project.proposals == "off" else project.proposals, EVERY[1:], "off",
                        action="setting", slug=slug, back=back)  # fmt: skip
    most = (
        f"<form method=post action=/act class=inline>{_hidden(action='setting', name='proposals_max', slug=slug, back=back)}"
        "<select name=value aria-label='proposals waiting' onchange='this.form.submit()'>"
        + "".join(f"<option{' selected' if n == project.proposals_max else ''}>{n}</option>" for n in WAITING)
        + "</select></form>"
    )
    rows = setting_row("How often", every) + setting_row("At most waiting on you", most, "golem skips its turn while this many wait.")
    if names:
        own = f"Its default ({names[project.mode]})" if project.mode in names else "Its default mode"
        rows += setting_row("Mode", select_form("proposals_mode", project.proposals_mode if project.proposals_mode in names else "",
                                                tuple(names), own, names, action="setting", slug=slug, back=back))  # fmt: skip
    on = kinds(project)
    boxes = "".join(
        f"<li><form method=post action=/act>{_hidden(action='proposal-kind', name=x.name, slug=slug, back=back)}"
        f"<label><input type=checkbox name=value value=on{' checked' if x in on else ''} onchange='this.form.submit()'>"
        f"<b>{escape(x.name.capitalize())}</b></label><span class=sub>{escape(x.focus)}</span></form></li>"
        for x in LENSES
    )
    rows += (
        "<div class='setting wide'><span class=label>What it looks for<small>One kind each time, in this order. "
        f"Untick the ones it doesn't need.</small></span><ul class=lenses>{boxes}</ul></div>"
    )
    how = (
        "<p>When there's nothing else to do, golem looks the project over for one kind of improvement at a time "
        "(features, security, polish…) and proposes the best it finds for you to thumb up or down, each also an issue "
        "on its repo as a record. One each time, so they come as a steady trickle: while as many wait on you as you "
        "allow, golem skips its turn, and the next comes the turn after you decide on one.</p>"
    )
    return settings_card("How golem proposes", rows, how, id="how", after=learned(brief, now))
