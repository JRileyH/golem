"""golem Settings (docs/ux/pages/golem-settings.md), the web app's top-level section for golem
itself, in three tabs (docs/ux decision U40). General: this device (signing in, notifications),
work (pausing all of it, how many workers run at once) and golem itself (its version, upgrading).
Modes: the one requests run in by default, and every mode, each with a page of its own: what it's
made of. Tags: the sorts of project there are. (Now and Projects are now.py's.)
"""

from __future__ import annotations

import json
from html import escape

from . import modes, pwa
from .pages import _hidden, action_form, region, select_form, setting_row, settings_card, signin_card
from .store import MAX_WORKERS, Tag
from .upgrade import SHOWN, Upgrades

TIGHT = 700 * 2**20  # less memory than this each and a worker's build and browser may not fit
# c1-c8, named for the mineral pigments they're the colors of: blue, orange, teal-green, yellow, pink, green, purple, red
COLORS = ("lapis", "rust", "verdigris", "ochre", "madder", "moss", "amethyst", "cinnabar")
HARNESS = {"claude": "Claude Code", "opencode": "OpenCode"}


# --- General ---------------------------------------------------------------------------


def general(signed_in: bool, work: str, version: str) -> str:
    """The General tab: this device, then what refreshes on its own (`work`, `version`: their
    parts, so a refresh never touches the notifications row and its buttons)."""
    if not signed_in:
        return signin_card("/settings")
    device = setting_row(
        "Signed in",
        "<form method=post action=/logout class=inline><input type=hidden name=back value=/settings><button>Sign out</button></form>",
        "On this device. Sign out to stop it changing things.",
    ) + pwa.panel()
    return settings_card("This device", device, id="device") + region("work", work) + region("golem", version)


def work_card(paused: bool, workers: int, memory: int | None) -> str:
    """All work, paused or not, and how many agent steps run at once across projects, with what
    that leaves each of golem's memory."""
    state = "Paused: nothing new starts until it's resumed." if paused else "Running: golem takes the next job when one finishes."
    rows = setting_row("All work", action_form("resume-all" if paused else "pause-all", "Resume all" if paused else "Pause all", back="/settings"), state)
    options = "".join(f"<option{' selected' if n == workers else ''}>{n}</option>" for n in range(1, MAX_WORKERS + 1))
    pick = (
        f"<form method=post action=/act class=inline>{_hidden(action='workers', back='/settings#work')}"
        f"<select id=workers name=value aria-label='Parallel workers' onchange='this.form.submit()'>{options}</select></form>"
    )
    if memory is None:
        room, tight = "golem has no memory cap here: its workers share all of this machine's memory.", ""
    else:
        each = memory // workers
        room = f"golem's memory cap is {_size(memory)}, shared by golem and every worker" + (f": about {_size(each)} each at {workers}." if workers > 1 else ".")
        tight = (
            "That's tight for a build and a browser each: raise GOLEM_MEM_LIMIT in golem's .env (then docker compose up -d), or run fewer."
            if each < TIGHT
            else ""
        )
    rows += setting_row("Parallel workers", pick, tight or "How many agent steps run at once, across projects.")
    how = (
        "<p>Each project's own steps still go one at a time. Each worker is a Claude Code process with its builds, dev servers "
        f"and a browser, and more at once use your Claude plan faster. {escape(room)}</p>"
    )
    return settings_card("Work", rows, how, id="work")


def _size(n: int) -> str:
    return f"{n / 2**30:.1f} GB".replace(".0 GB", " GB") if n >= 2**30 else f"{n // 2**20} MB"


def version_card(upgrades: Upgrades) -> str:
    """golem's own version: what's running, what's new on GitHub, and upgrading to it."""
    back, v, state = "/settings", upgrades.version(), upgrades.state
    check = action_form("check-version", "Check now", back=back)
    auto = action_form("auto-upgrade", "On" if upgrades.auto else "Off", value="off" if upgrades.auto else "on", back=back)
    if v is None:
        return settings_card("golem", setting_row("Version", check, "Not checked for a new version yet."), id="golem")
    if not v.get("enabled"):
        return settings_card("golem", setting_row("Version", "", upgrades.blocked(v)), id="golem")
    on, behind = str(v.get("running") or v.get("checkout") or ""), v.get("behind", 0)
    branch = escape(str(v.get("branch") or "main"))  # the channel the box follows: stable, edge, or a golem dev's main
    when = f" Checked {str(v.get('checked', ''))[:16].replace('T', ' ')} UTC." if v.get("checked") else ""
    running = f"Running {on[:7]} on {branch}"
    said = f"{running}; GitHub's {branch} has {behind} new commit{'s' if behind != 1 else ''}.{when}" if behind else f"{running}, up to date.{when}"
    rows = setting_row("Version", check, said)
    notes = []
    if blocked := upgrades.blocked(v):
        notes.append(blocked)
    last = v.get("upgrade") or {}
    if last.get("state") in ("failed", "rolled back") and last.get("from") == on:  # once golem's moved on (by hand), it's history
        notes.append(f"Last upgrade, to {str(last.get('to', ''))[:7]}: {last['state']}. {last.get('detail', '')}".strip())
    if state == "pending":
        notes.append("Upgrading once the running steps finish.")
    elif state == "started":
        notes.append("Upgrading: rebuilding and restarting, back in a few minutes.")
    if behind and not blocked and not state:
        rows += setting_row("Upgrade", action_form("upgrade", "Upgrade now", back=back, confirm="Upgrade golem now? It restarts once nothing is running."),
                            " ".join(notes))  # fmt: skip
    elif notes:
        rows += setting_row("Upgrade", "", " ".join(notes))
    rows += setting_row("Upgrade automatically", auto, "Once the running steps finish.")
    new = ""
    if behind:
        new = "<ul class=links-list>" + "".join(
            f"<li><code>{escape(c['sha'][:7])}</code> {escape(c['subject'])}</li>" for c in v.get("commits", [])[:SHOWN]
        ) + (f"<li class=sub>and {behind - SHOWN} more</li>" if behind > SHOWN else "") + "</ul>"
    return settings_card("golem", rows, id="golem", after=f"<details class=how open><summary>What’s new</summary>{new}</details>" if new else "")


# --- Modes -------------------------------------------------------------------------------


def modes_tab(found: dict[str, modes.Mode], default_mode: str, signed_in: bool) -> str:
    """golem's modes (modes.py), each a row to its page, and the one requests run in by default."""
    own = found.get(modes.DEFAULT)
    default = default_mode if default_mode in found else modes.DEFAULT
    rows = ""
    if signed_in and own:
        others = tuple(k for k in found if k != modes.DEFAULT)
        rows += setting_row(
            "Requests run in",
            select_form("mode", default_mode if default_mode in others else "", others, f"{own.name} (golem's own)",
                        {k: found[k].name for k in others}, action="default-mode", back="/settings/modes"),  # fmt: skip
            "Unless a request or its project says another.",
        )
    items = "".join(
        f"<li><a href='/settings/modes/{escape(m.key)}'><b>{escape(m.name)}</b></a>{' <span class=badge>default</span>' if m.key == default else ''}"
        f"<span class=sub>{HARNESS.get(m.harness, m.harness)} · {escape(_first(m.about))}</span></li>"
        for m in found.values()
    )
    how = (
        "<p>How golem works: who does the agent steps, on which models, with which texts. A request runs in the mode it asks "
        "for, else its project's default, else golem's. Each mode is files in golem's repo (<code>modes/</code>), and a job "
        "keeps the mode it started in.</p>"
    )
    return settings_card("Modes", rows, how, id="modes", after=f"<ul class='links-list modes'>{items}</ul>")


def mode_page(m: modes.Mode, default: bool, used_by: list[tuple[str, str]], signed_in: bool) -> str:
    """One mode (docs/ux decision U41): what it's for, and what it's made of: its harness, the model
    and effort for each step, its prompt set and the workflows it runs in place of golem's. Then
    making it golem's default, and the projects whose default it is. Read-only while modes are files."""
    make = action_form("default-mode", "Make default", value="" if m.key == modes.DEFAULT else m.key, back=f"/settings/modes/{m.key}") if signed_in and not default else ""
    head = (
        f"<section class='card mode'><div class=card-head><h2>{escape(m.name)}</h2>{'<span class=badge>default</span>' if default else ''}</div>"
        f"<p>{escape(m.about)}</p>" + (f"<div class=row-form>{make}</div>" if make else "") + "</section>"
    )
    harness = settings_card("Harness", setting_row("Runs on", escape(HARNESS.get(m.harness, m.harness))))
    steps = "".join(
        setting_row("Every other step" if k == "*" else k.replace("stage:", "stage: "), f"<code>{escape(c.model)}{escape(' · ' + c.effort) if c.effort else ''}</code>")
        for k, c in m.models.steps.items()
    )
    models = settings_card(f"Models: {m.models.name}", steps)
    p = m.prompts
    if not p.parts and not p.instructions:
        prompts = settings_card(f"Prompts: {p.name}", "<p class=sub>golem's own texts, nothing changed.</p>")
    else:
        told = f"<details><summary>Told to every agent step</summary><pre class=problem>{escape(p.instructions)}</pre></details>" if p.instructions else ""
        parts = "".join(
            f"<details><summary>{escape(stage)}: {escape(part)}</summary><pre class=problem>{escape(text)}</pre></details>"
            for stage, texts in p.parts.items()
            for part, text in texts.items()
        )
        prompts = settings_card(f"Prompts: {p.name}", f"<p class=sub>{escape(p.about)}</p>{told}{parts}")
    flows = "".join(setting_row(a, escape(b)) for a, b in m.workflows.items()) or "<p class=sub>golem's own.</p>"
    workflows = settings_card("Workflows", flows)
    users = ", ".join(f"<a href='/p/{escape(slug)}/settings'>{escape(name)}</a>" for slug, name in used_by)
    used = settings_card(
        "Used by",
        setting_row("golem's default", "Yes" if default else "No", "Requests that don't ask for a mode, on projects without one of their own.")
        + setting_row("The default for", users or "<span class=muted>No project</span>"),
    )
    return head + harness + models + prompts + workflows + used


def _first(text: str) -> str:
    """A text's first sentence."""
    head = text.split(". ")[0].strip()
    return head if head.endswith(".") else head + "."


# --- Tags --------------------------------------------------------------------------------


def tags_card(tags: list[Tag], counts: dict[str, int], signed_in: bool) -> str:
    """The sorts of project there are, each in its color on the projects page. One grid holds
    every tag's row, so a long name doesn't push its controls out of line with the others'."""
    back = "/settings/tags"
    rows = []
    for t in tags:
        n = counts.get(t.name, 0)
        row = f"<b><span class=swatch></span>{escape(t.name)}</b><span class=uses>{n} project{'' if n == 1 else 's'}</span>"
        if signed_in:
            colors = "".join(f"<option value={i}{' selected' if i == t.color else ''}>{c}</option>" for i, c in enumerate(COLORS, 1))
            row += (
                f"<form method=post action=/act>{_hidden(action='tag-color', name=t.name, back=back)}"
                f"<select name=value aria-label='Color of {escape(t.name)}' onchange='this.form.submit()'>{colors}</select></form>"
                f"<form method=post action=/act class=rename>{_hidden(action='tag-rename', name=t.name, back=back)}"
                f"<input name=value value='{escape(t.name)}' required maxlength=20 aria-label='New name for {escape(t.name)}'>"
                "<button>Rename</button></form>"
                f"<form method=post action=/act onsubmit='return confirm({escape(json.dumps(f'Delete the {t.name} tag?'))})'>"
                f"{_hidden(action='tag-delete', name=t.name, back=back)}<button class=danger>Delete</button></form>"
            )
        rows.append(f"<div class='tag c{t.color}'>{row}</div>")
    add = (
        f"<form method=post action=/act class=row-form>{_hidden(action='tag-add', back=back)}"
        "<input name=value placeholder='A new tag, like Dev Tool' required maxlength=20 aria-label='New tag'>"
        "<button>Add tag</button></form>"
        if signed_in
        else "<p class=hint>Sign in to change them.</p>"
    )
    return (
        "<section class='card settings' id=tags><h2>Tags</h2><p class=sub>The big-picture sorts of project, each in its "
        "color on the projects page. golem gives each new idea one of these, or none, and adds one only for a broad sort "
        "of project none of them covers. A topic or genre isn't a tag.</p>"
        + (f"<div class='tag-list{'' if signed_in else ' readonly'}'>{''.join(rows)}</div>" if rows else "<p class=empty>No tags.</p>")
        + add
        + "</section>"
    )
