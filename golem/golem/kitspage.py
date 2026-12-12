"""golem Settings' Kits tab and each kit's page (docs/ux/pages/kits.md): the kits a new project can
be built on, golem's own and the ones the Architect installed (kits.py), and installing one from a
git repo at a tag. A kit's page says what it's for, where it came from, the versions it pins, its
generators, its changelog and the projects on it; an installed one no project is on can go.
"""

from __future__ import annotations

from . import kits
from .pages import _hidden, action_form, setting_row, settings_card
from .render import Markup, macros

T = macros("kitspage.html")
BACK = "/settings/kits"


def tab(found: list[kits.Kit], on: dict[str, list[str]], signed_in: bool, problem: str = "") -> Markup:
    items = [{"key": k.key, "name": k.name, "version": k.version, "about": k.about, "installed": bool(k.source), "projects": len(on.get(k.key, []))}
             for k in found]  # fmt: skip
    install = T.install(_hidden(action="kit-install", back=BACK)) if signed_in else ""
    return T.tab(items, problem) + install


def page(kit: kits.Kit, on: list[tuple[str, str]], signed_in: bool) -> Markup:
    source = (f"Installed from {kit.source.get('repo', '')} at {kit.source.get('tag', '')}, commit {kit.source.get('commit', '')[:7]}"
              if kit.source else "golem's own: it comes with golem, and its new versions with golem's")  # fmt: skip
    remove = ""
    if kit.source and signed_in and not on:
        remove = action_form("kit-remove", "Remove", value=kit.key, back=BACK, confirm=f"Remove the {kit.name} kit?", danger=True)
    head = T.head(kit.name, kit.label, kit.about, kit.for_, source, remove)
    projects = settings_card("Projects on it", setting_row("Built on it", T.projects(on)))
    pins = Markup().join(setting_row(name, T.version(version)) for name, version in sorted(kit.pins.items()))
    versions = settings_card("Versions it pins", pins or setting_row("Packages", "None: its stack is the project's own"))
    made = Markup().join(setting_row(g.name, g.about) for g in kit.generators.values())
    gens = settings_card("Generators", made) if made else Markup()
    log = (kit.folder / "CHANGELOG.md").read_text() if (kit.folder / "CHANGELOG.md").is_file() else ""
    latest = kits.section(kit, kit.version)
    changes = settings_card("Changelog", T.changelog(latest, log)) if log else Markup()
    return head + projects + versions + gens + changes

