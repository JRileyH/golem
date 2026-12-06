"""A project's Proposals tab (docs/ux/pages/proposals.md): golem's proposals for it waiting on the
Architect, each to thumb up (it's built) or down, with why; what the Architect decided lately; and
how golem proposes for it: how often, how many may wait, the mode and the kinds (proposals.py).
Now shows the waiting ones too, folded per project, with the same card.
"""

from __future__ import annotations

from datetime import UTC, datetime

from . import proposals, reports
from .conversation import linked
from .pages import _hidden, select_form, setting_row, settings_card, signin_card
from .proposals import LENSES, WAITING, kinds
from .render import Markup, macros
from .store import EVERY, Project, Proposal, Report
from .watch import span

PRIORITY_TONES = {"critical": "trouble", "major": "waiting", "minor": "finished"}  # a fix's priority, as a Badge's colors

T = macros("proposalspage.html")


def href(project: Project) -> str:
    return f"/p/{project.slug}/proposals"


def page(project: Project, waiting: list[Proposal], decided: list[Proposal], modes: list[tuple[str, str]], signed_in: bool,
         brief: tuple[str, str, str] | None = None, now: datetime | None = None) -> Markup:  # fmt: skip
    back = href(project)
    if not signed_in:
        return signin_card(back)
    return Markup().join((open_card(project, waiting, back), decided_card(decided), settings(project, modes, back, brief, now)))


def open_card(project: Project, waiting: list[Proposal], back: str) -> Markup:
    """The waiting proposals, or when the next may come."""
    if waiting:
        return proposals_card(waiting, back)
    return T.open_card("Proposals are off." if project.proposals == "off" else f"golem looks {project.proposals}.")


def proposals_card(waiting: list[Proposal], back: str, golems: bool = False, cited: dict[int, list[Report]] | None = None,
                   backlog: list[Proposal] = ()) -> Markup | str:  # fmt: skip
    """golem's proposals awaiting the Architect, each with a thumbs up or down and room for why: the
    one Proposal card (docs/ux decision U28). A project's, oldest first: 👍 builds it, and Dismiss
    takes one off the list saying nothing. golem's own fixes to itself (`golems`, triage.py), the top
    of its backlog in the order given (triage.ranked): 👍 takes it (its prompt opens, for the
    Architect to make), and Dismiss puts its reports back for a later triage (docs/ux R2); each with
    its priority and, folded, the reports it answers (`cited`, by id); and the rest of the backlog
    folded after them (R5)."""
    if not waiting:
        return ""
    items = proposal_items(waiting if golems else sorted(waiting, key=lambda p: p.id), back, golems, cited or {})
    more = proposal_items(backlog, back, golems, cited or {}) if backlog else ""
    return T.proposals_card(golems, items, len(backlog), more)


def proposal_items(listed: list[Proposal], back: str, golems: bool, cited: dict[int, list[Report]]) -> Markup:
    """Proposal cards in the order given, each with its form: Why? and the buttons."""
    items = [(p, _proposal(p, golems), fix_reports(cited.get(p.id, [])), _hidden(action="proposal", proposal=p.id, back=back)) for p in listed]
    return T.proposal_items(items, golems)


def _proposal(p: Proposal, golems: bool = False) -> Markup:
    """A proposal's card, to take in at a glance: a fix's priority, its kind and size, what it gets the
    Architect, what changes, what golem saw and what it costs, with the worker's plan folded away. One
    from before cards has only its body. Golem's own fixes show their name (triage.name), for its
    commit's trailer and the prompts, and the fix one came back after, one that didn't work (docs/ux R7)."""
    c = proposals.card(p)
    tone = PRIORITY_TONES.get(p.priority, "")
    if not c:
        return T.proposal(p, tone, golems, False, body=linked(p.body))
    rerated = None
    if (r := c.get("rerated")) and isinstance(r, dict):
        was = str(r.get("from") or "unrated").capitalize() if r.get("from") != p.priority else ""
        rerated = (was, linked(str(r["why"])) if r.get("why") else "")
    return T.proposal(
        p, tone, golems, True,
        chips=[x for x in (p.lens, c.get("size")) if x],
        after=c["after"] if isinstance(c.get("after"), int) else None,
        gain=linked(c["gain"]) if c.get("gain") else "",
        changes=[linked(x) for x in c.get("changes") or []],
        facts=[(k, linked(c[f])) for k, f in (("Seen", "saw"), ("Trade-off", "tradeoff")) if c.get(f)],
        rerated=rerated,
        plan=linked(c["plan"]) if c.get("plan") else "",
    )  # fmt: skip


def report_line(r: Report) -> Markup:
    """A report's line (reports.headline), its job a link: "Worker on job 87: couldn't test in a browser"."""
    text = reports.headline(r.source, r.job_id, r.summary)
    job = f"job {r.job_id}"
    if r.job_id and r.slug and job in text:
        before, after = text.split(job, 1)
        return T.report_line(before, job, f"/p/{r.slug}/jobs/{r.job_id}", after)
    return T.report_line(text, "", "", "")


def fix_reports(cited: list[Report]) -> Markup | str:
    """The reports a fix to golem answers, folded: a line each, with how often (docs/ux decision R1)."""
    if not cited:
        return ""
    return T.fix_reports([(report_line(r), r.count) for r in cited], len(cited))


def decided_card(decided: list[Proposal]) -> Markup | str:
    """What the Architect made of the latest: 👍 or 👎, the job a 👍 became, and why."""
    if not decided:
        return ""
    return T.decided_card(decided)


def learned(brief: tuple[str, str, str] | None, now: datetime | None) -> Markup | str:
    """What golem has learned from the Architect's decisions (digest.py): the brief the prompts get
    in place of the older ones, folded, so it's never a hidden input. "" before there's one."""
    if not brief:
        return ""
    text, _, at = brief
    ago = span((now or datetime.now(UTC)) - datetime.fromisoformat(at)) if at else ""
    return T.learned(linked(text), ago)


def settings(project: Project, modes: list[tuple[str, str]], back: str, brief: tuple[str, str, str] | None = None,
             now: datetime | None = None) -> Markup:  # fmt: skip
    """How often golem looks for improvements to propose, how many may wait on the Architect, the mode
    they run in (its default mode unless the Architect says), and which kinds it looks for; and what
    it has learned from the Architect's decisions (`learned`)."""
    slug = project.slug
    names = dict(modes)
    every = select_form("proposals", "" if project.proposals == "off" else project.proposals, EVERY[1:], "off",
                        action="setting", slug=slug, back=back)  # fmt: skip
    most = T.most(_hidden(action="setting", name="proposals_max", slug=slug, back=back), project.proposals_max, WAITING)
    rows = [setting_row("How often", every), setting_row("At most waiting on you", most)]
    if names:
        own = f"Its default ({names[project.mode]})" if project.mode in names else "Its default mode"
        rows.append(setting_row("Mode", select_form("proposals_mode", project.proposals_mode if project.proposals_mode in names else "",
                                                    tuple(names), own, names, action="setting", slug=slug, back=back)))  # fmt: skip
    on = kinds(project)
    rows.append(T.lenses([(_hidden(action="proposal-kind", name=x.name, slug=slug, back=back), x, x in on) for x in LENSES]))
    return settings_card("Settings", Markup().join(rows), id="how", after=learned(brief, now))
