"""Now: everything golem is doing, across projects, a job at a time.

What needs the Architect first (a job waiting on them, answered right there; golem's proposals, thumbed
right there), then what's running, what's up next, and what finished lately. Each job is drawn
by its route through its workflow (route.py). golem's own news, what's true right now (out of
usage, paused, upgrading), sits on top.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from . import plan, route
from .projectpage import workflow_words
from .proposalspage import proposals_card
from .pages import LaneData, ask_card, badge, headline, route_strip, signin_card, when, _dt
from .render import Markup, macros
from .store import INTERNAL, Proposal, Project, Said
from .watch import span

RECENT = timedelta(days=7)  # finished jobs shown
RECENT_SHOWN = 6

T = macros("now.html")


@dataclass
class News:
    """What's true of golem right now, and what it said lately."""

    conditions: list[str]  # one line each: "Out of Claude usage: …"
    said: list[Said]  # its latest golem-wide messages, newest last


def page(active: list[LaneData], finished: list[LaneData], waiting: dict[str, tuple[Project, list[Proposal]]], news: News,
         flows: dict[str, str], signed_in: bool, now: datetime) -> Markup:  # fmt: skip
    """`active`: every unfinished job's lane, in the queue's order; `finished`: the latest finished
    ones; `waiting`: open proposals by project; `flows`: workflow names by key."""
    needs = [x for x in active if x.job.state == "waiting"]
    running = [x for x in active if x not in needs and _under_way(x) and not x.project.paused]
    later = [x for x in active if x not in needs and x not in running]
    recent = [x for x in finished if x.job.updated_at and now - _dt(x.job.updated_at) < RECENT][:RECENT_SHOWN]
    asks = Markup().join(_card(x, flows, signed_in, now, ask=True) for x in needs)
    thumbs = Markup().join(_proposals(project, items) for project, items in waiting.values()) if signed_in else ""
    nothing = not (needs or running or later or thumbs)  # before what's done: what's true now comes first (docs/ux U17)
    return T.page(
        "" if signed_in else signin_card("/"), _news(news), asks, thumbs, Markup().join(_card(x, flows, signed_in, now) for x in running),
        Markup().join(_row(x, flows, now) for x in later), nothing, Markup().join(_row(x, flows, now) for x in recent), signed_in,
    )  # fmt: skip


def _under_way(lane: LaneData) -> bool:
    return lane.job.state == "running" or any(s.started_at for s in lane.steps)


def _what(lane: LaneData, flows: dict[str, str]) -> Markup:
    """Its workflow, and its mode by name unless it's golem's default: as its Job row says it (docs/ux U18)."""
    return workflow_words(lane.job, lane.project, flows)


def _card(lane: LaneData, flows: dict[str, str], signed_in: bool, now: datetime, ask: bool = False) -> Markup:
    p, job = lane.project, lane.job
    return T.card(
        lane.color, job.id, p.slug, p.name, f"/p/{p.slug}/jobs/{job.id}", plan.title(job), badge(lane), _what(lane, flows), headline(lane, now),
        route_strip(job, route.chips(job, lane.steps), ahead=4), lane.notes[-1] if lane.notes and not ask else None,
        ask_card(lane, signed_in, back="/") if ask else "",
    )  # fmt: skip


def _row(lane: LaneData, flows: dict[str, str], now: datetime) -> Markup:
    p, job = lane.project, lane.job
    if job.state in ("done", "failed", "killed"):
        word = {"done": "Done", "killed": "Stopped", "failed": "Failed"}[job.state]
        at = f"{word} {span(now - _dt(job.updated_at))} ago" if job.updated_at else word
        said = plan.last_said(lane.steps)[:240] if job.start == "look" else ""
    else:
        at, said = headline(lane, now), ""
    return T.row(lane.color, p.slug, p.name, f"/p/{p.slug}/jobs/{job.id}", plan.title(job), _what(lane, flows), at,
                 route_strip(job, route.chips(job, lane.steps), small=True, ahead=4), said)  # fmt: skip


def _proposals(project: Project, items: list[Proposal]) -> Markup:
    """A project's undecided proposals, folded to a line: open it to thumb each. golem's for
    itself (triage.py) open with the Reports page's card, in the order given (the worst first)."""
    golems = project.slug == INTERNAL
    oldest = items if golems else sorted(items, key=lambda p: p.id)
    titles = ", ".join(p.title for p in oldest[:3]) + ("…" if len(items) > 3 else "")
    card = proposals_card(items, "/", golems=True) if golems else proposals_card(items, "/")
    return T.proposals(golems, project.slug, project.name, len(items), titles, card)


def _news(news: News) -> Markup | str:
    if not news.conditions and not news.said:
        return ""
    said = [(when(_dt(m.at), datetime.now(_dt(m.at).tzinfo)), m.text[:300]) for m in news.said[::-1]]
    return T.news(news.conditions, said)


# --- projects -----------------------------------------------------------------------------


def projects(lanes: list[LaneData], flows: dict[str, str], tags: dict[str, int], images: dict[str, str], signed_in: bool, now: datetime) -> Markup:
    """Every project as a card: its screenshot if it's live, what it is, where, and its latest
    job's route."""
    cards = []
    for x in lanes:
        p, job = x.project, x.job
        cards.append({
            "color": x.color, "slug": p.slug, "name": p.name, "image": images.get(p.slug), "badge": badge(x), "summary": p.summary[:220],
            "tag": p.tag if p.tag in tags else None, "tag_color": tags.get(p.tag), "site": x.site,
            "site_name": x.site.removeprefix("https://").removeprefix("http://").rstrip("/"), "job": bool(job),
            "href": f"/p/{p.slug}/jobs/{job.id}" if job else "", "title": plan.title(job) if job else "",
            "what": _what(x, flows) if job else "", "headline": headline(x, now) if job else "",
            "route": route_strip(job, route.chips(job, x.steps), small=True, ahead=4) if job else "",
        })  # fmt: skip
    return T.projects(cards, signed_in)
