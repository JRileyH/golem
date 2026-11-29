"""A job's activity: its messages oldest first, the Architect's on the right, on its pane
(projectpage.py); and text as HTML with its links. (A project's settings are projectsettings.py.)
"""

from __future__ import annotations

import re
from html import escape

from .store import Said
from .talk import STATUS

URL_RE = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]]")


def thread(said: list[Said], empty: str) -> str:
    """Messages oldest first, the Architect's on the right; the page's script dates them on the viewer's clock."""
    if not said:
        return f"<section class=talk><p class=empty>{escape(empty)}</p></section>"
    items = []
    for m in said:
        classes = f"m {m.who}{' notify' if m.notify else ''}{' news' if m.channel == STATUS else ''}"
        image = f"<a href='{escape(m.image)}' target=_blank rel=noopener><img src='{escape(m.image)}' alt='' loading=lazy></a>" if m.image else ""
        text = f"<p>{_linked(m.text)}</p>" if m.text else ""
        items.append(
            f"<li class='{classes}' id=m{m.id}><div class=bubble>{image}{text}</div>"
            f"<time data-ts='{escape(m.at)}'>{escape(m.at[11:16])}</time></li>"
        )
    return f"<section class=talk><ol class=messages>{''.join(items)}</ol></section>"


def _linked(text: str) -> str:
    """Text as HTML with its line breaks, and its web addresses as links."""
    out, last = [], 0
    for match in URL_RE.finditer(text):
        out.append(escape(text[last : match.start()]))
        url = match.group(0)
        out.append(f"<a href='{escape(url)}' target=_blank rel=noopener>{escape(url)}</a>")
        last = match.end()
    out.append(escape(text[last:]))
    return "".join(out).replace("\n", "<br>")
