"""The New project page: the Architect names a project and says what it's for, and its first job starts.

They pick its name and address (filled in from the name until they change it), what it's for,
which workflow for new projects it starts with (the fallback picked), its kit (Auto: its plan
step chooses), the mode (when golem has modes.py), and its tag. golem only writes its summary
and the first job's title (bot.new_project). A second form takes on a repo in the org that
golem didn't make (bot.adopt): it's checked over first, and if something's in the way, nothing
is made and the page says what.

What's filled in comes back with what's wrong with it, so nothing the Architect wrote is lost.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import attachments
from .render import Markup, macros, static

T = macros("newproject.html")

@dataclass
class Choices:
    workflows: list[tuple[str, str, str]]  # (key, name, what it's for): for new projects
    fallback: str  # the workflow picked unless the Architect picks another
    modes: list[tuple[str, str]]  # (key, name): golem's modes (modes.py)
    tags: list[str]
    org: str
    kits: list[tuple[str, str, str]] = field(default_factory=list)  # (key, name, what it's for): golem's kits (kits.py)


@dataclass
class Filled:
    """A form as it was sent, and what's wrong with it, by field ("" for the form as a whole)."""

    values: dict[str, str] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)

    def get(self, name: str, default: str = "") -> str:
        return self.values.get(name, default)


def page(choices: Choices, new: Filled | None = None, adopting: Filled | None = None) -> Markup:
    new, adopting = new or Filled(), adopting or Filled()
    return new_form(choices, new) + adopt_form(choices, adopting) + SLUG_SCRIPT


def new_form(c: Choices, f: Filled) -> Markup:
    """What it's called, what it's for (with any files: attachments.py), and what it starts with (its
    fields: the template's field, modes and tag_field)."""
    return T.new_form(c, f, attachments.field())


def adopt_form(c: Choices, f: Filled) -> Markup:
    """A repo in the org golem didn't make, folded until something's been sent."""
    return T.adopt_form(c, f)


# The address follows the name until it's changed by hand (static/newproject.js).
SLUG_SCRIPT = T.slug_script(static("newproject.js"))
