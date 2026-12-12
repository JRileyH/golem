"""A project's Settings tab (docs/ux/pages/project-settings.md): what's about the whole project, in
groups of setting rows (docs/ux decisions U23, U42). Work: its default mode, how many changes
at once, and pausing it. Its kit: which, at which version, how far off it the project has gone,
and upgrading it. Widget: whether lint requires the widget on its pages. Its tag. Its name and
address. Deleting it.

A feature with a tab of its own keeps its settings there: whether its changes are staged is the
Staged tab's (stagedpage.py), how golem proposes the Proposals tab's (proposalspage.py), and a job's
place in the queue is on its Job pane (projectpage.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import kits
from .pages import _hidden, _pause, select_form, setting_row, settings_card
from .render import Markup, macros
from .store import CHANGES_AT_ONCE, Project

T = macros("projectsettings.html")


@dataclass
class KitStanding:
    """Where a project stands with its kit, from its checkout of main (web.project_settings)."""

    kit: kits.Kit | None  # golem's copy of it; None for a kit golem doesn't have, or none chosen
    custom: float = 0.0  # the custom zone's share of its app code, 0 to 1 (kitrules.off_kit_share)
    extras: list[str] = field(default_factory=list)  # packages it added that the kit doesn't pin or allow
    others: list[kits.Kit] = field(default_factory=list)  # the kits it could switch to: golem's others with a starter


def page(project: Project, tags: list[str], modes: list[tuple[str, str]] = (), standing: KitStanding | None = None) -> Markup:
    back = f"/p/{project.slug}/settings"
    return (runs(project, modes, back) + kit(project, standing or KitStanding(None)) + widget(project, back) + tag(project, tags, back)
            + names(project) + delete(project))  # fmt: skip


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


def kit(project: Project, standing: KitStanding) -> Markup:
    """The kit it's built on (kits.py) and at which version; how far off the kit it has gone; and,
    when golem has a newer minor or major version, starting the job that moves it (kit_upgrade)."""
    found = standing.kit
    if not project.kit:
        return settings_card("Kit", setting_row("Kit", "Not chosen yet", "Its first job's plan step chooses one."), id="kit")
    if project.kit == kits.NONE:
        rows = setting_row("Kit", "None", "Kit-less: its stack is its own, as AGENTS.md says.")
        return settings_card("Kit", rows + switch(project, standing, "Put it on a kit"), id="kit")
    if found is None:
        rows = setting_row("Kit", f"{project.kit} {project.kit_version}", "golem doesn't have this kit any more.")
        return settings_card("Kit", rows + switch(project, standing, "Switch kits"), id="kit")
    rows = setting_row("Kit", f"{found.name} ({project.kit} {project.kit_version or found.version})", found.about)
    if found.starter is not None:
        off = f"{round(100 * standing.custom)}% of its app code is custom"
        extra = f"; packages the kit doesn't have: {', '.join(standing.extras)}" if standing.extras else "; no packages beyond the kit's"
        rows += setting_row("Off the kit", "", off + extra + ".")
    if kits.newer_minor(project.kit_version, found):
        ask = T.upgrade(project.slug, f"Upgrade the kit to {found.label}", f"Upgrade to {found.version}")
        rows += setting_row("Upgrade", ask, "A job moves its code across, as the kit's changelog says, and stages it for you to try first.")
    return settings_card("Kit", rows + switch(project, standing, "Switch kits"), id="kit")


def switch(project: Project, standing: KitStanding, label: str) -> Markup:
    """Rebuilding it on another kit (kit_switch): a request on the project's page."""
    if not standing.others:
        return Markup()
    choices = [(f"Switch the kit to {k.key}", f"{k.name} ({k.key})") for k in standing.others]
    hint = "Rebuilds it on that kit: what it does now is recorded first, for you to check, and it's staged for you to try."
    return setting_row(label, T.switch(project.slug, choices), hint)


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
