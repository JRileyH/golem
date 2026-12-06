"""A job's activity: its messages oldest first, the Architect's on the right, on its pane
(projectpage.py); and text as HTML with its links. (A project's settings are projectsettings.py.)
"""

from __future__ import annotations

import re

from .render import Markup, macros
from .store import Said
from .talk import STATUS

URL_RE = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]]")

T = macros("conversation.html")


def thread(said: list[Said], empty: str) -> Markup:
    """Messages oldest first, the Architect's on the right; the page's script dates them on the viewer's clock."""
    items = [
        {"who": m.who, "notify": m.notify, "news": m.channel == STATUS, "id": m.id, "image": m.image,
         "text": linked(m.text) if m.text else "", "at": m.at}
        for m in said
    ]  # fmt: skip
    return T.thread(items, empty)


def linked(text: str) -> Markup:
    """Text as HTML with its line breaks, and its web addresses as links."""
    pieces, last = [], 0
    for match in URL_RE.finditer(text):
        pieces.append((text[last : match.start()].split("\n"), match.group(0)))
        last = match.end()
    pieces.append((text[last:].split("\n"), ""))
    return T.linked(pieces)
