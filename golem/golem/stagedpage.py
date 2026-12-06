"""A project's Staged tab (docs/ux/pages/staged.md): its staged changes, each a preview at the live
site's address for the Architect alone, to look at, promote, change or drop (staged.py); and whether its
changes are staged at all (YOLO: straight to live). The same list is the widget's Staged tab, on
the site itself (widget.py).
"""

from __future__ import annotations

import json
from html import escape

from . import plan
from .pages import CHANGE_HINT, _hidden, reply_form, setting_row, settings_card
from .staged import Item
from .store import Project

# Each staged change's state, in a word for its badge, and its tone (pages.badge's colours).
WHERE = {"building": ("Building", "running"), "changing": ("Changing", "running"), "ready": ("Ready to look at", "waiting"),
         "rebuilding": ("Rebuilding", "running"), "promoting": ("Going live", "running")}  # fmt: skip


def href(project: Project) -> str:
    return f"/p/{project.slug}/staged"


def ready(items: list[Item]) -> int:
    """How many wait on the Architect to look at: the tab's count."""
    return sum(1 for i in items if i.ready)


def page(project: Project, items: list[Item], why_not: str, signed_in: bool) -> str:
    """`why_not`: why the project's changes can't be staged ("" if they can: staged.why_not)."""
    return changes(project, items, why_not, signed_in) + (shipping(project, why_not) if signed_in else "")


def changes(project: Project, items: list[Item], why_not: str, signed_in: bool) -> str:
    if not items:
        if why_not:
            way = "It can't be staged yet, so its changes go straight to the live site."
        elif project.yolo:
            way = "YOLO is on: its changes go straight to the live site."
        else:
            way = "A staged change waits here, built but not live, until you promote it."
        return f"<section class='card staged'><h2>Staged changes</h2><p class=empty>Nothing staged. {way}</p></section>"
    back = href(project)
    rows = []
    for i in items:
        job = i.job
        word, tone = WHERE[i.where]
        notes = [f"<a href='/p/{escape(job.slug)}/jobs/{job.id}'>job #{job.id}</a>"]
        if i.unseen:
            notes.append("rebuilt since you looked" if i.rebuilt else "new since you looked")
        elif i.rebuilt:
            notes.append("rebuilt on top of what went live")
        acts = ""
        if signed_in and i.ready:
            acts += (
                f"<a class=button href='/staged/{job.id}/view' target=_blank rel=noopener>See it ↗</a>"
                f"<form method=post action=/act class=inline>{_hidden(action='staged-promote', job=job.id, back=back)}"
                "<button class=primary>Promote to live</button></form>"
            )
        if signed_in and i.where != "promoting":
            confirm = escape(json.dumps(f"Drop {plan.title(job)}? Its PR closes and its preview goes."))
            acts += (
                f"<form method=post action=/act class=inline onsubmit='return confirm({confirm})'>"
                f"{_hidden(action='staged-drop', job=job.id, back=back)}<button>Drop it</button></form>"
            )
        change = f"<p class=hint>{escape(CHANGE_HINT)}</p>{reply_form(job, 'What to change…', back, action='staged-change')}" if signed_in and i.ready else ""
        rows.append(
            f"<li><div class=row-head><b>{escape(plan.title(job))}</b><span class='badge {tone}'>{word}</span></div>"
            f"<p class=muted>{' · '.join(notes)}</p>" + (f"<div class=row-form>{acts}</div>" if acts else "") + change + "</li>"
        )
    return (
        "<section class='card staged'><h2>Staged changes</h2><p class=sub>Each is the live site with that one change on top, "
        f"on its own copy of the live data, for you alone, until you promote or drop it. Say what to change and it's built again.</p><ol class=links-list>{''.join(rows)}</ol></section>"
    )


def shipping(project: Project, why_not: str) -> str:
    """Whether its changes are staged or go straight to live: today's YOLO switch, as a choice."""
    if why_not:
        rows = setting_row("Ships", "<span class=muted>Straight to live</span>", f"It can't be staged: {why_not}.")
    else:
        options = "".join(
            f"<option value={v}{' selected' if project.yolo == (v == 'on') else ''}>{label}</option>"
            for v, label in (("off", "Staged"), ("on", "YOLO: straight to live"))
        )
        control = (
            f"<form method=post action=/act class=inline>{_hidden(action='setting', slug=project.slug, name='yolo', back=href(project))}"
            f"<select name=value aria-label='How its changes ship' onchange='this.form.submit()'>{options}</select></form>"
        )
        rows = setting_row("Ships", control, "A request can say either way for itself.")
    how = (
        "<p>Each change is built as a preview at the live site's address, for you only, on a copy of its data. See it, "
        "here or in golem's widget on the site, shows you it there in place of the live site; then promote it, say what to change, or drop it. "
        "Anything else going live first rebuilds it on top, so what you promote is what you saw. YOLO skips that: "
        "changes go straight to the live site.</p>"
    )
    return settings_card("How changes ship", rows, how, id="ships")
