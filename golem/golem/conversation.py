"""Conversations, and a project's settings, phone first.

A conversation is messages oldest first, the Architect's on the right (thread): golem's own (the
inbox, where new ideas are written, with its golem-wide news), a project's history (what was
said before jobs had their own activity), and each job's activity on its pane
(projectpage.py). golem's proposals for a project are here too, each to thumbs up or down
(proposals.py). A project's settings page has what the !commands do: its default mode,
pausing, renaming, moving and deleting; how often golem proposes things, and which kinds; the
jobs' places in the queue and stopping them; and its jobs.
"""

from __future__ import annotations

import re
from html import escape

from . import plan, proposals
from .pages import LaneData, _hidden, _pause, job_controls, select_form
from .proposals import LENSES, WAITING, kinds
from .store import CHANGES_AT_ONCE, EVERY, Job, Project, Proposal, Said
from .talk import STATUS

URL_RE = re.compile(r"https?://[^\s<>\"']+[^\s<>\"'.,;:!?)\]]")


def settings_page(project: Project, lane: LaneData, jobs: list[Job], tags: list[str], decided: list[Proposal] = (),
                  more: list[LaneData] = (), modes: list[tuple[str, str]] = (), unstaged: str = "") -> str:  # fmt: skip
    """`unstaged`: why its changes can't be staged, if they can't (staged.why_not)."""
    controls = "".join(job_controls(x) for x in (lane, *more))
    return settings_html(project, tags, modes, unstaged) + proposals_settings(project, decided, modes) + controls + jobs_html(jobs) + _danger(project)


def proposals_card(waiting: list[Proposal], back: str) -> str:
    """golem's proposals awaiting the Architect, oldest first, each with a thumbs up (build it) or down and room for why."""
    if not waiting:
        return ""
    items = "".join(
        f"<li class=proposal><h4>{escape(p.title)}</h4>{_proposal(p)}"
        f"<form method=post action=/act>{_hidden(action='proposal', proposal=p.id, back=back)}"
        f"<input name=reason placeholder='Why? (optional)' aria-label='Why, for {escape(p.title)}' maxlength=1000>"
        "<div class=row-form><button name=value value=accept class=primary>👍 Build it</button>"
        "<button name=value value=reject>👎 Not this</button>"
        "<button name=value value=dismiss class='quiet dismiss' title='Off your list with no feedback: golem may suggest it again'>Dismiss</button></div></form></li>"
        for p in reversed(waiting)
    )
    return (
        "<section class='card proposals'><h2>golem proposes</h2><p class=sub>A thumbs up builds it. "
        "Saying why, either way, steers what golem proposes next. Dismiss takes one off your list and tells golem nothing."
        f"</p><ol>{items}</ol></section>"
    )


def _proposal(p: Proposal) -> str:
    """A proposal's card, to take in at a glance: its kind and size, what it gets the Architect, what changes,
    what golem saw and what it costs, with the worker's plan folded away. One from before cards
    has only its body."""
    c = proposals.card(p)
    if not c:
        return f"<p class=muted>{escape(p.lens)}</p><p>{_linked(p.body)}</p>"
    chips = "".join(f"<span class=chip>{escape(x)}</span>" for x in (p.lens, c.get("size")) if x)
    changes = "".join(f"<li>{_linked(x)}</li>" for x in c.get("changes") or [])
    facts = "".join(f"<p class=fact><b>{k}</b> {_linked(c[f])}</p>" for k, f in (("Seen", "saw"), ("Trade-off", "tradeoff")) if c.get(f))
    folded = f"<details class=plan><summary>How it'd be built</summary><p>{_linked(c['plan'])}</p></details>" if c.get("plan") else ""
    return (
        f"<p class=chips>{chips}</p>" + (f"<p class=gain>{_linked(c['gain'])}</p>" if c.get("gain") else "")
        + (f"<ul class=changes>{changes}</ul>" if changes else "") + facts + folded
    )  # fmt: skip


def proposals_settings(project: Project, decided: list[Proposal], modes: list[tuple[str, str]] = ()) -> str:
    """How often golem looks for improvements to propose, how many may wait on the Architect, the mode they
    run in (its default mode unless the Architect says), and what the Architect made of the latest."""
    slug, back = project.slug, f"/p/{project.slug}/settings"
    names = dict(modes)
    own = f"Its default ({names[project.mode]})" if project.mode in names else "Its default mode"
    mode = select_form("proposals_mode", project.proposals_mode if project.proposals_mode in names else "", tuple(names), own, names,
                       action="setting", slug=slug, back=back) if names else ""  # fmt: skip
    every = select_form("proposals", "" if project.proposals == "off" else project.proposals, EVERY[1:], "off",
                        action="setting", slug=slug, back=back)  # fmt: skip
    most = (
        f"<form method=post action=/act class=inline>{_hidden(action='setting', name='proposals_max', slug=slug, back=back)}"
        "<select name=value aria-label='proposals waiting' onchange='this.form.submit()'>"
        + "".join(f"<option{' selected' if n == project.proposals_max else ''}>{n}</option>" for n in WAITING)
        + "</select></form>"
    )
    on = kinds(project)
    boxes = "".join(
        f"<li><form method=post action=/act>{_hidden(action='proposal-kind', name=x.name, slug=slug, back=back)}"
        f"<label><input type=checkbox name=value value=on{' checked' if x in on else ''} onchange='this.form.submit()'>"
        f"<b>{escape(x.name.capitalize())}</b></label><span class=sub>{escape(x.focus)}</span></form></li>"
        for x in LENSES
    )
    rows = "".join(
        f"<li>{'👍' if p.state == 'accepted' else '👎'} {escape(p.title)}"
        + (f" <a href='/jobs/{p.built_by}'>#{p.built_by}</a>" if p.built_by else "")
        + (f"<span class=sub>“{escape(p.reason)}”</span>" if p.reason else "")
        + "</li>"
        for p in decided
    )
    return (
        "<section class='card settings'><h2>Proposals</h2><p class=sub>When there's nothing else to do, golem looks "
        "it over for one kind of improvement at a time (features, security, polish…) and proposes the best it finds "
        "for you to thumbs up or down, each also an issue on its repo as a record. One each time, so they come as a "
        "steady trickle: while as many wait on you as you allow, golem skips its turn, and the next comes the turn "
        f"after you decide on one.</p><div class=row-form><span>How often</span>{every}"
        f"<span>At most waiting on you</span>{most}" + (f"<span>Mode</span>{mode}" if mode else "") + "</div>"
        "<p class=sub>What it looks for, one kind each time, in this order. Each kind's line is what golem "
        f"asks the worker to look at; untick the ones this project doesn't need.</p><ul class=lenses>{boxes}</ul>"
        + (f"<p class=sub>What you said lately:</p><ol class=links-list>{rows}</ol>" if rows else "")
        + "</section>"
    )


def thread(said: list[Said], empty: str, earlier: str = "") -> str:
    """Messages oldest first, the Architect's on the right; the page's script dates them on the viewer's clock.
    Only the latest are shown; `earlier`, when there are more, is the address that shows more of them."""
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
    more = f"<a class=earlier href='{escape(earlier)}' data-earlier>Show earlier messages</a>" if earlier else ""
    return f"<section class=talk>{more}<ol class=messages>{''.join(items)}</ol></section>"


def settings_html(project: Project, tags: list[str], modes: list[tuple[str, str]] = (), unstaged: str = "") -> str:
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
        + staging_card(project, back, unstaged)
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


def staging_card(project: Project, back: str, unstaged: str = "") -> str:
    """Whether its changes are staged for the Architect to promote, or go straight to live (staged.py),
    and if they can't be staged, why, with the change that fixes it when there is one."""
    yolo = project.yolo
    toggle = (
        f"<form method=post action=/act class=inline>{_hidden(action='setting', slug=project.slug, name='yolo', value='off' if yolo else 'on', back=back)}"
        f"<button>{'YOLO: on' if yolo else 'YOLO: off'}</button></form>"
    )
    if unstaged:
        fix = ""
        if "CI" in unstaged:
            fix = (f"<form method=post action=/act class=inline>{_hidden(action='staging-setup', slug=project.slug, back=back)}"
                   "<button class=primary>Set up previews</button></form>")  # fmt: skip
        toggle = f"<p class=warn>Its changes can't be staged yet, so they go straight to live: {escape(unstaged)}.</p>{fix}{toggle}"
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
