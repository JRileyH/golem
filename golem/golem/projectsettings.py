"""A project's Settings tab (docs/ux/pages/project-settings.md): what's about the whole project, in
groups of setting rows (docs/ux decisions U23, U42). How it runs: its default mode, how many changes
at once, and pausing it. golem's widget and lint: whether lint requires the widget on its pages. Its
tag. Its name and address. Deleting it.

A feature with a tab of its own keeps its settings there: whether its changes are staged is the
Staged tab's (stagedpage.py), how golem proposes the Proposals tab's (proposalspage.py), and a job's
place in the queue is on its Job pane (projectpage.py).
"""

from __future__ import annotations

from html import escape

from .pages import _hidden, _pause, select_form, setting_row, settings_card
from .store import CHANGES_AT_ONCE, Project


def page(project: Project, tags: list[str], modes: list[tuple[str, str]] = ()) -> str:
    back = f"/p/{project.slug}/settings"
    return runs(project, modes, back) + widget(project, back) + tag(project, tags, back) + names(project) + delete(project)


def runs(project: Project, modes: list[tuple[str, str]], back: str) -> str:
    """Its default mode (what its requests run in unless they ask for another; only the Architect
    sets it), how many changes golem works on at once (turns.py), and pausing it."""
    slug = project.slug
    rows = ""
    if modes:
        rows += setting_row("Default mode", select_form("mode", project.mode, tuple(k for k, _ in modes), "golem's default", dict(modes),
                                                        action="setting", slug=slug, back=back), "What its requests run in unless they ask for another.")  # fmt: skip
    options = "".join(f"<option{' selected' if n == project.parallel_jobs else ''}>{n}</option>" for n in CHANGES_AT_ONCE)
    rows += setting_row(
        "Changes at once",
        f"<form method=post action=/act class=inline>{_hidden(action='setting', slug=slug, name='parallel_jobs', back=back)}"
        f"<select name=value aria-label='Changes at once' onchange='this.form.submit()'>{options}</select></form>",
        "Parallel workers, in Settings, caps the total across projects.",
    )
    rows += setting_row("Work on it", _pause(project, back), "Paused: nothing of it starts until it's resumed." if project.paused else "")
    how = (
        "<p>Its default mode is what its requests run in unless they ask for another (Settings → Modes says what each is), "
        "from the next request.</p><p>Each change golem works on at the same time gets its own branch and checkout; they "
        "overlap at planning, review and docs, take turns at building, and catch up with what shipped before they do. They "
        "ship together: one that's done waits for the others still being worked on, so one PR, CI run and deploy ships them "
        "all, up to this many at a time.</p>"
    )
    return settings_card("How it runs", rows, how, id="runs")


def widget(project: Project, back: str) -> str:
    """Whether its pages must load golem's widget, which golem's lint checks before every push (lint.py)."""
    on = project.widget
    toggle = (
        f"<form method=post action=/act class=inline>{_hidden(action='setting', slug=project.slug, name='widget', value='off' if on else 'on', back=back)}"
        f"<button>{'On' if on else 'Off'}</button></form>"
    )
    rows = setting_row("Lint: widget on every page", toggle, "Turn off for a project with no pages, like an API.")
    how = (
        "<p>golem's widget is the panel on its site, for you alone: <b>Ask</b> points at things on the page and asks for a change; "
        "<b>Staged</b> switches the site between its staged changes and the live site, to promote or drop each; <b>Trials</b> "
        "switches between a trial's arms, to pick one. Workers are told to keep it on every page, and golem's lint checks that "
        "it is, in code, before every push: a page without it gets a fix before it ships.</p>"
    )
    return settings_card("golem's widget and lint", rows, how, id="widget")


def tag(project: Project, tags: list[str], back: str) -> str:
    pick = select_form("tag", project.tag, tuple(tags), "none", action="setting", slug=project.slug, back=back)
    return settings_card("Tag", setting_row("Tag", pick + "<a href=/settings/tags>The tags ›</a>", "What sort of project it is, on the projects page."), id="tag")


def names(project: Project) -> str:
    slug = project.slug
    rows = setting_row("Name", _control(slug, "rename", "New name", project.name, "Rename"))
    rows += setting_row("Address", _control(slug, "project-slug", "new-address", project.slug, "Move"), "A new address and repo; golem moves the code.")
    return settings_card("Name and address", rows, id="names")


def delete(project: Project) -> str:
    slug = project.slug
    return (
        "<section class='card settings group' id=delete><h2>Delete</h2><p class=sub>The site and its data, the checkout, every job "
        "and its logs, and the conversation. The repo stays on GitHub.</p>"
        + _control(slug, "project-delete", f"Type {slug} to confirm", "", "Delete for good", danger=True)
        + "</section>"
    )


def _control(slug: str, action: str, placeholder: str, value: str, label: str, danger: bool = False) -> str:
    return (
        f"<form method=post action=/act class=row-form>{_hidden(action=action, slug=slug, back=f'/p/{slug}/settings')}"
        f"<input name=value placeholder='{escape(placeholder)}' value='{escape(value)}' required aria-label='{escape(label)}'>"
        f"<button{' class=danger' if danger else ''}>{escape(label)}</button></form>"
    )
