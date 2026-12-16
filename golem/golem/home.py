"""golem Settings (docs/ux/pages/golem-settings.md), the web app's top-level section for golem
itself, in three tabs (docs/ux decision U40). General: this device (signing in, notifications),
work (pausing all of it, how many workers run at once) and golem itself (its version, upgrading).
Modes: the one requests run in by default, and every mode, each with a page of its own: what it's
made of. Tags: the sorts of project there are. Agents: the keys the Architect's own agent sessions use
golem with (agents.py). (Now and Projects are now.py's.)
"""

from __future__ import annotations

from datetime import UTC, datetime

from . import agents, github, modes, pwa
from .config import size
from .pages import _hidden, action_form, region, select_form, setting_row, settings_card, signin_card
from .deployer_client import KEEP_MAX, KEEP_MIN
from .render import Markup, macros
from .store import MAX_WORKERS, AgentKey, Tag
from .watch import span
from .upgrade import SHOWN, Upgrades

T = macros("home.html")
# Less memory than this each and a worker's checks may not fit: job 68's single run, alone, was
# killed at 1.5 GB (Claude Code, a type check and a browser), and fit once they ran lighter (F5).
TIGHT = 2 * 2**30
# c1-c8, named for the mineral pigments they're the colors of: blue, orange, teal-green, yellow, pink, green, purple, red
COLORS = ("lapis", "rust", "verdigris", "ochre", "madder", "moss", "amethyst", "cinnabar")
HARNESS = {"claude": "Claude Code", "opencode": "OpenCode"}
MIN_PASSWORD = 12  # characters, for a password set from Settings


# --- General ---------------------------------------------------------------------------


def general(signed_in: bool, work: Markup | str, version: Markup | str, github: Markup | str = "", images: Markup | str = "") -> Markup:
    """The General tab: this device, the password, GitHub, images, then what refreshes on its own (`work`,
    `version`: their parts, so a refresh never touches the notifications row and its buttons, the
    GitHub card's form, or the Images card's select)."""
    if not signed_in:
        return signin_card("/settings")
    device = setting_row("Signed in", T.sign_out(), "On this device.") + pwa.panel()
    password = settings_card("Password", T.password(MIN_PASSWORD), id="password")
    return settings_card("This device", device, id="device") + password + github + images + region("work", work) + region("golem", version)


def github_card(status: dict, create_url: str, manifest: str, has_token: bool) -> Markup:
    """The box's GitHub App (github.py): connecting one, then what it lacks, and disconnecting it.
    `create_url` and `manifest` are where and what Connect GitHub posts to GitHub."""
    back = "/settings#github"
    if status.get("error"):
        return settings_card("GitHub", setting_row("GitHub App", "", f"Couldn't ask the deployer: {status['error']}"), id="github")
    if not status.get("enabled", True):
        return settings_card("GitHub", setting_row("GitHub App", "", "Off: this golem runs without GitHub."), id="github")
    org = str(status.get("org", ""))
    if not status.get("connected"):
        until = "Using GOLEM_GITHUB_TOKEN until then." if has_token else "Nothing can be built or shipped until it is."
        rows = setting_row("GitHub App", T.github_connect(create_url, manifest), f"Not connected. {until}")
        return settings_card("GitHub", rows, id="github")
    name, url = str(status.get("name", "")), str(status.get("url", ""))
    link = T.github_link(url) if url.startswith("https://github.com/") else ""
    wrong = github.problems(status)
    if not status.get("installed"):
        rows = setting_row("GitHub App", link, f"{name}: made, not installed on {org} yet.")
        install = T.github_install(str(status.get("install_url", "")), org, action_form("github-check", "Check again", back=back))
        rows += setting_row("Install", install, "Choose All repositories.")
    else:
        rows = setting_row("GitHub App", link, f"{name}: connected, and installed on {org}." if not wrong else f"{name}: installed on {org}.")
        if wrong:
            rows += setting_row("To fix", action_form("github-check", "Check again", back=back), " ".join(wrong))
    rows += setting_row(
        "Disconnect",
        action_form("github-disconnect", "Disconnect", back=back, danger=True,
                    confirm="Disconnect GitHub? golem forgets the App's key, and can't reach its repos until one is connected again."),  # fmt: skip
        "The App stays on GitHub until you delete it there.",
    )
    return settings_card("GitHub", rows, id="github")


def images_card(usage: dict) -> Markup:
    """How many of each project's releases have their images kept on the box, and about what the
    kept images weigh (the deployer's /images; `usage` has `error` when it couldn't be asked)."""
    label = "Images kept per project"
    if usage.get("error"):
        return settings_card("Images", setting_row(label, "", f"Couldn't ask the deployer: {usage['error']}"), id="images")
    if not usage.get("enabled", True):
        return settings_card("Images", setting_row(label, "", "Off: this golem runs without a deployer."), id="images")
    keep, low, high = int(usage.get("keep", 3)), int(usage.get("min", KEEP_MIN)), int(usage.get("max", KEEP_MAX))
    pick = T.pick(_hidden(action="images-keep", back="/settings#images"), "images-keep", label, range(low, high + 1), keep)
    kept = "The live release only." if keep == 1 else f"The latest {keep} releases, the live one included."
    holding = [p for p in usage.get("projects") or [] if p.get("images")]
    if holding:
        count = sum(int(p["images"]) for p in holding)
        weigh = f"About {size(int(usage.get('bytes', 0)))}: {count} image{'s' if count != 1 else ''} of {len(holding)} project{'s' if len(holding) != 1 else ''}."
    else:
        weigh = "No project's image is on this box yet."
    rows = setting_row(label, pick, kept) + setting_row("Disk they use", "", weigh)
    return settings_card("Images", rows, id="images")


def work_card(paused: bool, workers: int, memory: int | None, kills: int | None = None, host: int | None = None) -> Markup:
    """All work, paused or not, and how many agent steps run at once across projects, with what
    that leaves each of golem's memory, and how many processes its memory cap has killed. When
    either's a worry, what the box has (`host` bytes) for a bigger cap."""
    state = "Paused: nothing new starts." if paused else "Running."
    rows = setting_row("All work", action_form("resume-all" if paused else "pause-all", "Resume all" if paused else "Pause all", back="/settings"), state)
    pick = T.pick(_hidden(action="workers", back="/settings#work"), "workers", "Parallel workers", range(1, MAX_WORKERS + 1), workers)
    tight = memory is not None and memory // workers < TIGHT
    said = f"About {size(memory // workers)} of memory each: tight for a build and a browser." if tight else "Agent steps at once, across projects."
    if kills:  # each one a run (or what it ran) that died with the cap full (harness.OOM)
        cap = f" ({size(memory)})" if memory else ""
        said += f" The memory cap{cap} has killed {kills} process{'es' if kills != 1 else ''} since golem started."
    if tight or kills:
        box = f" This box has {size(host)} in all." if host else ""
        said += f"{box} Raise GOLEM_MEM_LIMIT in golem's .env (then docker compose up -d), or run fewer."
    rows += setting_row("Parallel workers", pick, said)
    return settings_card("Work", rows, id="work")


def version_card(upgrades: Upgrades) -> Markup:
    """golem's own version: what's running, what's new on GitHub, and upgrading to it."""
    back, v, state = "/settings", upgrades.version(), upgrades.state
    check = action_form("check-version", "Check now", back=back)
    auto = action_form("auto-upgrade", "On" if upgrades.auto else "Off", value="off" if upgrades.auto else "on", back=back)
    if v is None:
        return settings_card("golem", setting_row("Version", check, "Not checked for a new version yet."), id="golem")
    if not v.get("enabled"):
        return settings_card("golem", setting_row("Version", "", upgrades.blocked(v)), id="golem")
    on, behind = str(v.get("running") or v.get("checkout") or ""), v.get("behind", 0)
    branch = str(v.get("branch") or "main")  # the channel the box follows: stable, edge, or a golem dev's main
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
    new = T.version_new(v.get("commits", [])[:SHOWN], behind - SHOWN) if behind else ""
    return settings_card("golem", rows, id="golem", after=new)


# --- Modes -------------------------------------------------------------------------------


def modes_tab(found: dict[str, modes.Mode], default_mode: str, signed_in: bool) -> Markup:
    """golem's modes (modes.py), each a row to its page, and the one requests run in by default."""
    own = found.get(modes.DEFAULT)
    default = default_mode if default_mode in found else modes.DEFAULT
    rows = Markup()
    if signed_in and own:
        others = tuple(k for k in found if k != modes.DEFAULT)
        rows += setting_row(
            "Requests run in",
            select_form("mode", default_mode if default_mode in others else "", others, f"{own.name} (golem's own)",
                        {k: found[k].name for k in others}, action="default-mode", back="/settings/modes"),  # fmt: skip
        )
    items = [{"key": m.key, "name": m.name, "default": m.key == default, "harness": HARNESS.get(m.harness, m.harness), "about": _first(m.about)}
             for m in found.values()]  # fmt: skip
    return settings_card("Modes", rows, id="modes", after=T.modes_tab(items))


def mode_page(m: modes.Mode, default: bool, used_by: list[tuple[str, str]], signed_in: bool) -> Markup:
    """One mode (docs/ux decision U41): what it's for, and what it's made of: its harness, the model
    and effort for each step, its prompt set and the workflows it runs in place of golem's. Then
    making it golem's default, and the projects whose default it is. Read-only while modes are files."""
    make = action_form("default-mode", "Make default", value="" if m.key == modes.DEFAULT else m.key, back=f"/settings/modes/{m.key}") if signed_in and not default else ""
    head = T.mode_head(m.name, default, m.about, make)
    harness = settings_card("Harness", setting_row("Runs on", HARNESS.get(m.harness, m.harness)))
    steps = Markup().join(
        setting_row("Every other step" if k == "*" else k.replace("stage:", "stage: "), T.mode_model(c.model, c.effort))
        for k, c in m.models.steps.items()
    )
    models = settings_card(f"Models: {m.models.name}", steps)
    p = m.prompts
    parts = [(stage, part, text) for stage, texts in p.parts.items() for part, text in texts.items()]
    prompts = settings_card(f"Prompts: {p.name}", T.mode_prompts(not p.parts and not p.instructions, p.about, p.instructions, parts))
    flows = Markup().join(setting_row(a, b) for a, b in m.workflows.items()) or T.mode_workflows_own()
    workflows = settings_card("Workflows", flows)
    used = settings_card(
        "Used by",
        setting_row("golem's default", "Yes" if default else "No")
        + setting_row("The default for", T.mode_users(used_by)),
    )
    return head + harness + models + prompts + workflows + used


def _first(text: str) -> str:
    """A text's first sentence."""
    head = text.split(". ")[0].strip()
    return head if head.endswith(".") else head + "."


# --- Tags --------------------------------------------------------------------------------


def tags_card(tags: list[Tag], counts: dict[str, int], signed_in: bool) -> Markup:
    """The sorts of project there are, each in its color on the projects page. One grid holds
    every tag's row, so a long name doesn't push its controls out of line with the others'."""
    back = "/settings/tags"
    rows = [
        {"name": t.name, "color": t.color, "n": counts.get(t.name, 0), "confirm": f"Delete the {t.name} tag?",
         "color_hidden": _hidden(action="tag-color", name=t.name, back=back), "rename_hidden": _hidden(action="tag-rename", name=t.name, back=back),
         "delete_hidden": _hidden(action="tag-delete", name=t.name, back=back)}
        for t in tags
    ]  # fmt: skip
    return T.tags_card(rows, COLORS, signed_in, _hidden(action="tag-add", back=back))


# --- Agents ----------------------------------------------------------------------------


def agents_tab(keys: Markup | str, endpoint: str, signed_in: bool, made: tuple[AgentKey, str] | None = None) -> Markup:
    """The Agents tab: `keys` (agent_keys, its part that refreshes on its own), and above them a key just
    `made`, shown this once with the command that adds golem to Claude Code. That card is no part, so a
    refresh never takes it away while the Architect is copying it."""
    if not signed_in:
        return signin_card("/settings/agents")
    new = T.agent_key_made(made[0].name, made[1], f'claude mcp add --transport http golem {endpoint} --header "Authorization: Bearer {made[1]}"') if made else ""
    return new + region("keys", keys)


def agent_keys(keys: list[AgentKey], endpoint: str, said: str = "", now: datetime | None = None) -> Markup:
    """A key for each of the Architect's agent sessions that uses golem through its MCP server at `endpoint`
    (agents.py, mcp.py), what each may do, and a form to make another; `said`: what was wrong with the
    one they tried to make."""
    now = now or datetime.now(UTC)
    back = "/settings/agents"
    rows = [
        {"name": k.name, "hint": k.hint, "level": T.agent_level(_hidden(action="agent-key-level", value_id=k.id, back=back), k.name, agents.LEVELS, k.level),
         "used": f"Used {span(now - datetime.fromisoformat(k.used_at))} ago" if k.used_at else "Not used yet",
         "delete": action_form("agent-key-delete", "Delete", value=str(k.id), back=back, danger=True,
                               confirm=f"Delete the {k.name} key? Agents using it can't any more.")}
        for k in keys
    ]  # fmt: skip
    return T.agent_keys(rows, endpoint, agents.LEVELS, said)
