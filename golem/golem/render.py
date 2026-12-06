"""The web app's HTML comes from Jinja templates in templates/, escaped by default: a value put into a
page is escaped unless it's already HTML (Markup, which is what a template or a macro gives back).
So a forgotten escape is a safe one, and the only way to put raw HTML in a page is `Markup(...)` or
`|safe`, both easy to find. templates/README.md has the house rules for writing them.

Each page module has a template of its own, a file of macros: `macros("insightspage.html").headline(...)`
calls one, and gives back Markup. A Python function keeps the logic (what to show), its macro the
markup (how it looks). `render(name, **context)` renders a whole template.

Line breaks in a template, with the indentation after them, are left out of its HTML (Spaceless),
so a template can be laid out to read while the page comes out as tight as it always did. Inside
`{{ }}`, `{% %}` and `{# #}` nothing changes. To keep a space across a line break in text, end the
line with one.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from jinja2 import BaseLoader, Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup, escape

__all__ = ["Markup", "escape", "macros", "render", "static"]

HERE = Path(__file__).parent
TEMPLATES = HERE / "templates"
STATIC = HERE / "static"
TAGS = re.compile(r"({%.*?%}|{{.*?}}|{#.*?#})", re.S)
BREAK = re.compile(r"\n[ \t]*")


class Spaceless(BaseLoader):
    """A template's source with its line breaks (and the indentation after each) taken out of the
    text between Jinja's tags, never inside them."""

    def __init__(self, inner: BaseLoader):
        self.inner = inner

    def get_source(self, environment, template):
        source, filename, uptodate = self.inner.get_source(environment, template)
        parts = TAGS.split(source)
        return "".join(p if i % 2 else BREAK.sub("", p) for i, p in enumerate(parts)), filename, uptodate

    def list_templates(self):
        return self.inner.list_templates()


ENV = Environment(
    loader=Spaceless(FileSystemLoader(TEMPLATES)),
    autoescape=True,
    undefined=StrictUndefined,
    keep_trailing_newline=False,
)


def render(template: str, /, **context) -> Markup:
    """A whole template, as HTML."""
    return Markup(ENV.get_template(template).render(**context))


@cache
def macros(name: str):
    """A template's macros, to call from Python: macros("pages.html").badge(word, tone)."""
    return ENV.get_template(name).module


@cache
def static(name: str) -> Markup:
    """A file in static/ (the app's CSS and scripts), to put in a page as it is."""
    return Markup((STATIC / name).read_text())
