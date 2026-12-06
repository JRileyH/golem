"""The projects page at projects.<base domain>: a card for each live project, for anyone.

Each card has a screenshot, the project's tag (in the tag's color, the same on every card),
name, tagline and description, and a button to it that says what you'll do there: Play a
game, Open an app. The words and screenshot come from cards.py; until a project has a card,
its summary stands in. With more than one sort of project live, buttons at the top show
one tag's, or the untagged ("Other").
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from . import brand
from .cards import ACTIONS
from .pages import FONT_PRELOADS, TOKENS
from .render import Markup, render, static
from .store import Card, Project, Tag


@dataclass
class Entry:
    project: Project
    card: Card
    url: str
    image: str | None  # the screenshot's URL
    live_at: str  # when it last went live
    color: int  # 1-8, as in the web app
    tag: Tag | None = None


def page(entries: list[Entry], now: datetime, org: str, tags: list[Tag] = ()) -> Markup:
    """`tags`: all of them, in the order their filters go."""
    shown = [t.name for t in tags if any(e.tag and e.tag.name == t.name for e in entries)]
    groups = [(t, t) for t in shown] + ([("Other", "-")] if shown and any(not e.tag for e in entries) else [])
    return render(
        "gallery.html", org=org, filters=groups if len(groups) > 1 else [], cards=[card(e, now) for e in entries],
        preloads=FONT_PRELOADS, style=STYLE, script=SCRIPT, mark=brand.mark(),
    )  # fmt: skip


def card(e: Entry, now: datetime) -> dict:
    """What a card shows, for gallery.html's `card` (a macro of the page's own template)."""
    p, c = e.project, e.card
    when = ""
    if e.live_at:
        days = (now - datetime.fromisoformat(e.live_at)).days
        when = "Updated today" if days < 1 else f"Updated {_days(days)}"
    return {
        "color": e.color, "key": e.tag.name if e.tag else "-", "url": e.url, "image": e.image, "initial": p.name[:1].upper(),
        "tag": e.tag, "name": p.name, "tagline": c.tagline, "description": c.description, "action": ACTIONS.get(c.kind, "Open"),
        "when": when,
    }  # fmt: skip


def _days(days: int) -> str:
    if days == 1:
        return "yesterday"
    if days < 14:
        return f"{days}d ago"
    if days < 60:
        return f"{days // 7}w ago"
    return f"{days // 30}mo ago"


STYLE = Markup(TOKENS + str(static("gallery.css")))  # golem's own CSS, a constant
SCRIPT = static("gallery.js")  # the tag filters
