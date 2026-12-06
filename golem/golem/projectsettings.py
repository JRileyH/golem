"""A project's Settings tab (docs/ux/pages/project-settings.md): what's about the whole project, in
groups of setting rows (docs/ux decisions U23, U42). Work: its default mode, how many changes
at once, and pausing it. Widget: whether lint requires the widget on its pages. Its
tag. Its name and address. Deleting it.

A feature with a tab of its own keeps its settings there: whether its changes are staged is the
Staged tab's (stagedpage.py), how golem proposes the Proposals tab's (proposalspage.py), and a job's
place in the queue is on its Job pane (projectpage.py).
"""

from __future__ import annotations

from .pages import _hidden, _pause, select_form, setting_row, settings_card
from .render import Markup, macros
from .store import CHANGES_AT_ONCE, Project

T = macros("projectsettings.html")


def page(project: Project, tags: list[str], modes: list[tuple[str, str]] = ()) -> Markup:
    back = f"/p/{project.slug}/settings"
    return runs(project, modes, back) + widget(project, back) + tag(project, tags, back) + names(project) + delete(project)


def runs(project: Project, modes: list[tuple[str, str]], back: str) -> Markup:
    """Its default mode (what its requests run in unless they ask for another; only the Architect
    sets it), how many changes golem works on at once (turns.py), and pausing it."""
    slug = project.slug
    rows = Markup()
    if modes:
        rows += setting_row("Default mode", select_form("mode", project.mode, tuple(k for k, _ in modes), "golem's default", dict(modes),
                                                        action="setting", slug=slug, back=back))  # fmt: skip
    hidden = _hidden(action="setting", slug=slug, name="parallel_jobs", back=back)
    rows += setting_row("Changes at once", T.changes_at_once(hidden, CHANGES_AT_ONCE, project.parallel_jobs))
    rows += setting_row("Work on it", _pause(project, back), "Paused: nothing new starts." if project.paused else "")
    return settings_card("Work", rows, id="runs")


def widget(project: Project, back: str) -> Markup:
    """Whether its pages must load golem's widget, which golem's lint checks before every push (lint.py)."""
    on = project.widget
    toggle = T.widget(_hidden(action="setting", slug=project.slug, name="widget", value="off" if on else "on", back=back), on)
    rows = setting_row("Widget on every page", toggle, "Turn off for a project with no pages, like an API.")
    return settings_card("Widget", rows, id="widget")


def tag(project: Project, tags: list[str], back: str) -> Markup:
    pick = select_form("tag", project.tag, tuple(tags), "none", action="setting", slug=project.slug, back=back)
    return settings_card("Tag", setting_row("Tag", T.tag(pick)), id="tag")


def names(project: Project) -> Markup:
    slug = project.slug
    rows = setting_row("Name", _control(slug, "rename", "New name", project.name, "Rename"))
    rows += setting_row("Address", _control(slug, "project-slug", "new-address", project.slug, "Move"), "Renames the repo too.")
    return settings_card("Name and address", rows, id="names")


def delete(project: Project) -> Markup:
    slug = project.slug
    return T.delete(_control(slug, "project-delete", f"Type {slug} to confirm", "", "Delete for good", danger=True))


def _control(slug: str, action: str, placeholder: str, value: str, label: str, danger: bool = False) -> Markup:
    return T.control(_hidden(action=action, slug=slug, back=f"/p/{slug}/settings"), placeholder, value, label, danger)
