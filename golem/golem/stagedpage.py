"""A project's Staged tab (docs/ux/pages/staged.md): its staged changes, each a preview at the live
site's address for the Architect alone, to look at, promote, change or drop (staged.py); and whether its
changes are staged at all (YOLO: straight to live). The same list is the widget's Staged tab, on
the site itself (widget.py).
"""

from __future__ import annotations

from . import plan
from .pages import CHANGE_HINT, _hidden, reply_form, setting_row, settings_card
from .render import Markup, macros
from .staged import Item
from .store import Project

T = macros("stagedpage.html")

# Each staged change's state, in a word for its badge, and its tone (pages.badge's colours).
WHERE = {"building": ("Building", "running"), "changing": ("Changing", "running"), "ready": ("Ready to look at", "waiting"),
         "rebuilding": ("Rebuilding", "running"), "promoting": ("Going live", "running")}  # fmt: skip


def href(project: Project) -> str:
    return f"/p/{project.slug}/staged"


def ready(items: list[Item]) -> int:
    """How many wait on the Architect to look at: the tab's count."""
    return sum(1 for i in items if i.ready)


def page(project: Project, items: list[Item], why_not: str, signed_in: bool) -> Markup:
    """`why_not`: why the project's changes can't be staged ("" if they can: staged.why_not)."""
    return changes(project, items, why_not, signed_in) + (shipping(project, why_not) if signed_in else "")


def changes(project: Project, items: list[Item], why_not: str, signed_in: bool) -> Markup:
    if not items:
        return T.changes([], bool(why_not or project.yolo))
    back = href(project)
    rows = []
    for i in items:
        job = i.job
        word, tone = WHERE[i.where]
        notes = []
        if i.unseen:
            notes.append("rebuilt since you looked" if i.rebuilt else "new since you looked")
        elif i.rebuilt:
            notes.append("rebuilt on top of what went live")
        see, drop = signed_in and i.ready, signed_in and i.where != "promoting"
        rows.append({
            "title": plan.title(job), "word": word, "tone": tone, "slug": job.slug, "id": job.id, "notes": notes, "see": see, "drop": drop,
            "promote_hidden": _hidden(action="staged-promote", job=job.id, back=back) if see else "",
            "drop_hidden": _hidden(action="staged-drop", job=job.id, back=back) if drop else "",
            "confirm": f"Drop {plan.title(job)}? Its PR closes and its preview goes.", "hint": CHANGE_HINT,
            "change": reply_form(job, "What to change…", back, action="staged-change") if see else "",
        })  # fmt: skip
    return T.changes(rows, False)


def shipping(project: Project, why_not: str) -> Markup:
    """Whether its changes are staged or go straight to live: today's YOLO switch, as a choice."""
    if why_not:
        rows = setting_row("Ships", T.straight(), f"Can't be staged: {why_not}.")
    else:
        control = T.shipping(_hidden(action="setting", slug=project.slug, name="yolo", back=href(project)), project.yolo)
        rows = setting_row("Ships", control, "A request can override this.")
    return settings_card("Shipping", rows, id="ships")
