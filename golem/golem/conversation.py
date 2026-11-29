"""A job's activity, and a project's settings page, phone first.

A job's activity is its messages oldest first, the Architect's on the right (thread), on its
pane (projectpage.py). A project's settings page has its default mode, pausing, changes at once,
staging, golem's widget and its tag; the jobs' places in the queue and stopping them; its jobs;
renaming, moving and deleting. golem's proposals, and how it proposes, are the project's
Proposals tab (proposalspage.py).
"""

from __future__ import annotations

import re
from html import escape

from . import plan
from .pages import LaneData, _hidden, _pause, job_controls, select_form
from .store import CHANGES_AT_ONCE, Job, Project, Said
from .talk import STATUS

URL_RE = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]]")


def settings_page(project: Project, lane: LaneData, jobs: list[Job], tags: list[str], more: list[LaneData] = (),
                  modes: list[tuple[str, str]] = ()) -> str:  # fmt: skip
    controls = "".join(job_controls(x) for x in (lane, *more))
    return settings_html(project, tags, modes) + controls + jobs_html(jobs) + _danger(project)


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


def settings_html(project: Project, tags: list[str], modes: list[tuple[str, str]] = ()) -> str:
    """How golem works on it, and its tag. Its default mode is the mode its requests run in unless
    they ask for another: only the Architect sets it."""
    slug, back = project.slug, f"/p/{project.slug}/settings"
    mode = select_form("mode", project.mode, tuple(k for k, _ in modes), "golem's default", dict(modes), action="setting", slug=slug, back=back) if modes else ""
    return (
        "<section class='card settings'><h2>How golem works on it</h2>"
        "<p class=sub>Its default mode is what its requests run in unless they ask for another (Settings → Modes says "
        "what each is), from the next request.</p>"
        + (f"<div class=row-form><span>Default mode</span>{mode}</div>" if mode else "")
        + f"<div class=row-form>{_pause(project, back)}</div></section>"
        + changes_card(project, back)
        + staging_card(project, back)
        + widget_card(project, back)
        + "<section class='card settings'><h2>Tag</h2><p class=sub>What sort of project it is, on the projects page. "
        "<a href=/settings#tags>The tags</a></p><div class=row-form>"
        + select_form("tag", project.tag, tuple(tags), "none", action="setting", slug=slug, back=back)
        + "</div></section>"
    )


def changes_card(project: Project, back: str) -> str:
    """How many changes golem works on here at once (turns.py)."""
    options = "".join(f"<option{' selected' if n == project.parallel_jobs else ''}>{n}</option>" for n in CHANGES_AT_ONCE)
    return (
        "<section class='card settings' id=changes><h2>Changes at once</h2><p class=sub>How many changes golem works "
        "on here at the same time. Each gets its own branch and checkout; they overlap at planning, review and docs, "
        "take turns at building, and catch up with what shipped before they do. They ship together: one that's done waits "
        "for the others still being worked on, so one PR, CI run and deploy ships them all, up to this many at a time. "
        "Parallel workers, in Settings, caps the total across projects.</p>"
        f"<form method=post action=/act class=row-form>{_hidden(action='setting', slug=project.slug, name='parallel_jobs', back=back)}"
        f"<label for=changes-at-once>At once</label><select id=changes-at-once name=value onchange='this.form.submit()'>{options}</select>"
        "</form></section>"
    )


def staging_card(project: Project, back: str) -> str:
    """Whether its changes are staged for the Architect to promote, or go straight to live (staged.py)."""
    yolo = project.yolo
    toggle = (
        f"<form method=post action=/act class=inline>{_hidden(action='setting', slug=project.slug, name='yolo', value='off' if yolo else 'on', back=back)}"
        f"<button>{'YOLO: on' if yolo else 'YOLO: off'}</button></form>"
    )
    return (
        "<section class='card settings' id=staging><h2>Staged changes</h2><p class=sub>Each change is built as a preview at the live "
        "site's address, for you only, on a copy of its data: golem's widget switches the site between it and the live site, and "
        "you promote it to go live or drop it. Anything else going live first rebuilds it on top, so what you promote is what you "
        "saw. YOLO skips that: changes go straight to the live site. A request can say either way for itself.</p>"
        f"<div class=row-form>{toggle}</div></section>"
    )


def widget_card(project: Project, back: str) -> str:
    """Whether its pages load golem's widget, which golem's lint checks before every push (lint.py)."""
    on = project.widget
    toggle = (
        f"<form method=post action=/act class=inline>{_hidden(action='setting', slug=project.slug, name='widget', value='off' if on else 'on', back=back)}"
        f"<button>{'Widget: on' if on else 'Widget: off'}</button></form>"
    )
    return (
        "<section class='card settings' id=widget><h2>golem's widget</h2><p class=sub>Every page of it loads golem's widget, "
        "the panel where you see a trial's previews on the site itself and pick one. Workers are told to keep it on every "
        "page, and golem's lint checks that it is, in code, before every push: a page without it gets a fix before it ships. "
        f"Turn it off for a project with no pages, like an API.</p><div class=row-form>{toggle}</div></section>"
    )


def _danger(project: Project) -> str:
    slug = project.slug
    return (
        "<section class='card settings'><h2>Name and address</h2>"
        + _control(slug, "rename", "New name", project.name, "Rename")
        + _control(slug, "project-slug", "new-address", project.slug, "Move", note="A new address and repo; golem moves the code.")
        + "</section><section class='card settings'><h2>Delete</h2>"
        + _control(slug, "project-delete", f"Type {slug} to confirm", "", "Delete for good", danger=True,
                   note="The site and its data, the checkout, every job and its logs, and the conversation. "
                   "The repo stays on GitHub.")  # fmt: skip
        + "</section>"
    )


def jobs_html(jobs: list[Job]) -> str:
    if not jobs:
        return ""
    rows = "".join(f"<li><a href='/p/{escape(j.slug)}/jobs/{j.id}'>#{j.id}</a> {escape(_job_words(j))}</li>" for j in jobs[:20])
    return f"<section class='card jobs'><h2>Jobs ({len(jobs)})</h2><ol>{rows}</ol></section>"


def _control(slug: str, action: str, placeholder: str, value: str, label: str, danger: bool = False, note: str = "") -> str:
    return (
        f"<form method=post action=/act class=row-form>{_hidden(action=action, slug=slug, back=f'/p/{slug}/settings')}"
        f"<input name=value placeholder='{escape(placeholder)}' value='{escape(value)}' required aria-label='{escape(label)}'>"
        f"<button{' class=danger' if danger else ''}>{escape(label)}</button>"
        + (f"<p class=hint>{escape(note)}</p>" if note else "")
        + "</form>"
    )


def _job_words(job: Job) -> str:
    what = plan.what(job)
    state = {"done": "done", "killed": "stopped", "failed": "failed"}.get(job.state, job.state)
    return f"{what}, {state}: {plan.title(job)}"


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
