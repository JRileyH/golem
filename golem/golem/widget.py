"""golem's widget: a panel on golem's own apps, for the Architect only.

Every golem app loads golem's script (`<script src="https://golem.<domain>/widget.js" defer>`,
skills/new-repo.md). On a browser without golem's cookie `golem-widget` it does nothing, so the
apps' visitors never see it or load more of it. golem sets that cookie for the whole domain when
the Architect signs in (and their Settings turn it on or off on a device). With it, the script
draws a small panel the Architect can drag anywhere and tuck into a tab on the side of the screen,
both remembered on that site. The panel's inside is golem's own page, /widget/<the site>, framed:

- It's golem's: the Architect's sign-in stays on golem's side, and the app's code can't read it
  or press its buttons. Only golem's apps' addresses may frame it (`frame-ancestors`); signed out,
  it tells the script to go, and clears the cookie.
- It acts only on the Architect's clicks inside it, through the same actions golem's pages take
  (/act). The script and the panel speak by postMessage, each checking the other's origin, and
  the panel only ever tells the script to resize it, reload the page or go: what the app's page
  could say to golem is nothing. (When the panel takes the page's word for something, such as an
  element the Architect highlights, it will only ever show it, for them to send or not.)
- It has tabs, so it can do more without taking more room: Staged, to see each staged change's
  preview at the site's own address and promote or drop it (staged.py), and Trials, to see a
  trial's arms the same way and pick one (trials.py). Both switch what the site shows by the
  project's cookie, so one preview shows at a time.
"""

from __future__ import annotations

import json
from html import escape

from . import plan, staged, trials
from .pages import TOKENS, _count, _hidden, _money
from .staged import Item
from .store import ACTIVE, Job, Project, Trial
from .trials import Side

COOKIE = "golem-widget"  # on a browser where the Architect is signed in to golem: the apps load the panel
TABS = (("staged", "Staged"), ("trials", "Trials"))  # (key, name): what the panel can do, a tab each
SHOWN = ("ready", "promoting")  # a staged change whose preview is up to look at


def slug_of(site: str, base_domain: str) -> str:
    """The project a site is (`counter.unlaunched.dev`, a port and all locally), or "" for none."""
    host = site.split(":", 1)[0].lower()
    suffix = f".{base_domain}"
    slug = host[: -len(suffix)] if host.endswith(suffix) else ""
    return slug if slug and "." not in slug else ""


def script(golem: str) -> str:
    """widget.js, for golem at `golem` (its origin)."""
    return SCRIPT.replace("__GOLEM__", json.dumps(golem)[1:-1])


def frame_ancestors(base_domain: str, secure: bool) -> str:
    """Who may frame the panel: golem's apps, and nobody else."""
    return f"frame-ancestors https://*.{base_domain}" if secure else "frame-ancestors http://*.localhost:*"


def page(parent: str, cookie_domain: str, secure: bool, project: Project | None, signed_in: bool,
         trial: Trial | None, sides: list[Side], viewing: str, flash: str, site: str, items: list[Item] = ()) -> str:  # fmt: skip
    """The panel's inside. `parent`: the origin of the site it's on, the only one it speaks to;
    `viewing`: the variant that site's cookie says this browser sees ("" for the live site);
    `items`: the project's staged changes."""
    config = {"parent": parent, "domain": cookie_domain, "secure": secure, "signedIn": signed_in,
              "cookie": trials.cookie(project.slug) if project else "", "stale": False, "acted": bool(flash)}  # fmt: skip
    if not signed_in:
        body = ""
    elif project is None:
        body = "<p class=empty>This isn't one of golem's projects.</p>"
    else:
        up = {trials.variant(s.job) for s in sides if s.preview == "up" and s.job.state in ACTIVE} if trial and not trial.pick else set()
        shown = {staged.variant(i.job) for i in items if i.where in SHOWN}
        config["stale"] = bool(viewing) and viewing not in up | shown  # its preview is gone: the live site again
        now = "" if config["stale"] else viewing
        counts = {"staged": len(items), "trials": 1 if trial else 0}
        tabs = "".join(
            f"<button role=tab data-tab={key} aria-selected={'true' if i == 0 else 'false'}>{escape(name)}"
            + (f" <span class=count>{counts[key]}</span>" if counts[key] else "") + "</button>"
            for i, (key, name) in enumerate(TABS)
        )  # fmt: skip
        body = (
            f"<nav class=tabs role=tablist>{tabs}</nav>"
            + (f"<p class=flash>{escape(flash)}</p>" if flash else "")
            + f"<section data-panel=staged role=tabpanel>{_staged(project, items, now, shown, site)}</section>"
            + f"<section data-panel=trials role=tabpanel>{_trials(project, trial, sides, now, up, site)}</section>"
        )
    return (
        "<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width, initial-scale=1'>"
        f"<title>golem</title><style>{TOKENS}{STYLE}</style><body>{body}"
        f"<script>const GOLEM = {json.dumps(config)};{PANEL_JS}</script></body></html>"
    )


WHERE = {"building": "being built", "ready": "ready to look at", "rebuilding": "being built again on top of what went live",
         "promoting": "going live"}  # fmt: skip


def _staged(project: Project, items: list[Item], viewing: str, shown: set[str], site: str) -> str:
    """The project's staged changes: which the site shows, each change in a line with what's new,
    and promoting or dropping it."""
    if not items:
        way = "YOLO is on here: its changes go straight to the live site." if project.yolo else "Its changes show here as previews to promote."
        return f"<p class=empty>Nothing staged on {escape(project.name)}. {way}</p>"
    views = [("", "Live")] + [(staged.variant(i.job), plan.title(i.job)) for i in items]
    buttons = "".join(
        f"<button class='view{' on' if key == viewing else ''}' data-view='{escape(key)}'"
        + ("" if key == "" or key in shown else " disabled title='No preview up yet'")
        + f">{escape(name)}</button>"
        for key, name in views
    )
    back = f"/widget/{site}"
    rows = []
    for i in items:
        job = i.job
        notes = [WHERE[i.where]]
        if i.unseen and i.rebuilt:
            notes.append("rebuilt since you looked")
        elif i.unseen:
            notes.append("new: you haven't looked yet")
        acts = ""
        if i.ready:
            acts += f"<form method=post action=/act>{_hidden(action='staged-promote', job=job.id, back=back)}<button class=primary>Promote</button></form>"
        if i.where != "promoting":
            confirm = escape(json.dumps(f"Drop {plan.title(job)}? Its PR closes and its preview goes."))
            acts += (f"<form method=post action=/act onsubmit='return confirm({confirm})'>{_hidden(action='staged-drop', job=job.id, back=back)}"
                     "<button>Drop</button></form>")  # fmt: skip
        rows.append(
            f"<li><b>{escape(plan.title(job))}</b> <a href='/jobs/{job.id}' target=_blank rel=noopener title='Open in golem'>#{job.id} ↗</a>"
            f"<span class=sub>{escape(' · '.join(notes))}</span><div class=row>{acts}</div></li>"
        )
    return (
        f"<div class=views role=group aria-label='What this site shows you'>{buttons}</div><ul class=arms>{''.join(rows)}</ul>"
        "<p class=sub>Each is the live site with that one change on top, on its own copy of the live data, until you promote or "
        "drop it. Promoting one rebuilds the others on top of it.</p>"
    )


def _trials(project: Project, trial: Trial | None, sides: list[Side], viewing: str, up: set[str], site: str) -> str:
    """The project's trial waiting on the Architect: which arm the site shows, each arm in a line,
    and the pick. Nothing waiting: says so."""
    if trial is None:
        return f"<p class=empty>No trial waiting on {escape(project.name)}. <a href=/trials target=_blank rel=noopener>Trials ↗</a></p>"
    views = [("", "Live")] + [(trials.variant(s.job), f"{trials.arm_name(s.job)} · {s.mode}") for s in sides]
    buttons = "".join(
        f"<button class='view{' on' if key == viewing else ''}' data-view='{escape(key)}'"
        + ("" if key == "" or key in up else " disabled title='No preview up'")
        + f">{escape(name)}</button>"
        for key, name in views
    )
    rows = "".join(_arm(s) for s in sides)
    choices = "".join(
        f"<button name=value value={s.job.arm} class=primary{'' if s.ready else ' disabled'}>Pick {trials.arm_name(s.job)}</button>"
        for s in sides
        if s.job.state in ACTIVE
    )
    pick = (
        f"<form method=post action=/act class=pick>{_hidden(action='trial-pick', trial=trial.id, back=f'/widget/{site}')}"
        "<textarea name=note rows=2 placeholder='What made the difference…' aria-label='A note on your pick'></textarea>"
        f"<div class=row>{choices}<button name=value value=neither>Neither</button></div></form>"
    )
    return (
        f"<h1>Trial {trial.id}: {escape(trials.title(trial))} <a href='/trials/{trial.id}' target=_blank rel=noopener title='Open in golem'>↗</a></h1>"
        f"<div class=views role=group aria-label='What this site shows you'>{buttons}</div><ul class=arms>{rows}</ul>{pick}"
    )


def _arm(s: Side) -> str:
    job: Job = s.job
    if job.state not in ACTIVE:
        where = {"done": "done", "killed": "stopped", "failed": "failed"}.get(job.state, job.state)
    elif s.ready:
        where = "ready"
    else:
        step = plan.current(s.steps)
        where = f"on {plan.label(step)}" if step else "starting"
    bits = [where]
    if s.cost.runs:
        bits += [_money(s.cost.cost), f"{_count(s.cost.tokens_in + s.cost.tokens_out)} tokens"]
    if s.pr:
        bits.append(f"<a href='{escape(s.pr)}' target=_blank rel=noopener>PR ↗</a>")
    return f"<li><b>{trials.arm_name(job)}</b> {escape(s.mode)} <span class=sub>{' · '.join(b if b.startswith('<a') else escape(b) for b in bits)}</span></li>"


STYLE = """
body { margin:0; padding:.6rem .7rem .7rem; font:13px/1.4 var(--body); background:var(--card); color:var(--ink); }
a { color:var(--accent); text-decoration:none; }
h1 { font:600 .95rem/1.3 var(--display); margin:.2rem 0 .5rem; }
.tabs { display:flex; gap:.2rem; margin:0 0 .5rem; border-bottom:1px solid var(--line); }
.tabs button { border:0; background:none; color:var(--muted); font:600 .8rem var(--body); padding:.3rem .5rem; border-bottom:2px solid transparent; cursor:pointer; }
.tabs button[aria-selected=true] { color:var(--ink); border-bottom-color:var(--accent); }
.flash { background:var(--stone); padding:.35rem .5rem; border-radius:var(--radius); margin:0 0 .5rem; }
.empty { color:var(--muted); margin:.3rem 0; }
.views { display:flex; flex-wrap:wrap; gap:.25rem; margin:0 0 .5rem; }
button { font:600 .8rem var(--body); padding:.35rem .6rem; border-radius:var(--radius); border:1px solid var(--line); background:var(--stone); color:var(--ink); cursor:pointer; }
button:disabled { opacity:.45; cursor:default; }
button.on { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
button.primary { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
.arms { list-style:none; padding:0; margin:0 0 .5rem; } .arms li { padding:.25rem 0; border-top:1px solid var(--line); }
.arms li:first-child { border-top:0; } .sub { display:block; color:var(--muted); font-size:.8rem; }
.pick textarea { width:100%; box-sizing:border-box; font:inherit; padding:.35rem; border-radius:var(--radius); border:1px solid var(--line); background:var(--bg); color:var(--ink); }
.row { display:flex; gap:.3rem; flex-wrap:wrap; margin-top:.35rem; } .row form { margin:0; }
.count { display:inline-block; min-width:1.1em; padding:0 .3em; border-radius:999px; background:var(--accent); color:var(--accent-ink); font-size:.7rem; }
"""

# The panel's own script: its size, its tabs, and switching which arm the site shows, by the
# trial's cookie on the whole domain (as golem's trial page sets it). Says only size, reload or hide.
PANEL_JS = """
(() => {
  const tell = (m) => { if (parent !== window) parent.postMessage(m, GOLEM.parent); };
  const domain = GOLEM.domain ? `; Domain=${GOLEM.domain}` : "";
  const setView = (v) => {
    document.cookie = v ? `${GOLEM.cookie}=${v}${domain}; Path=/; Max-Age=604800; SameSite=Lax${GOLEM.secure ? "; Secure" : ""}`
                        : `${GOLEM.cookie}=${domain}; Path=/; Max-Age=0; SameSite=Lax${GOLEM.secure ? "; Secure" : ""}`;
  };
  if (!GOLEM.signedIn) { tell({golem: "hide"}); return; }
  if (GOLEM.stale) { setView(""); if (GOLEM.acted) tell({golem: "reload"}); }
  document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => { setView(b.dataset.view); tell({golem: "reload"}); }));
  const tabs = [...document.querySelectorAll("[data-tab]")];
  const show = (key) => {
    tabs.forEach((t) => t.setAttribute("aria-selected", String(t.dataset.tab === key)));
    document.querySelectorAll("[data-panel]").forEach((p) => { p.hidden = p.dataset.panel !== key; });
    try { localStorage.setItem("golem-widget-tab", key); } catch (e) {}
  };
  tabs.forEach((t) => t.addEventListener("click", () => show(t.dataset.tab)));
  let last = null;
  try { last = localStorage.getItem("golem-widget-tab"); } catch (e) {}
  if (tabs.length) show(tabs.some((t) => t.dataset.tab === last) ? last : tabs[0].dataset.tab);
  const size = () => tell({golem: "size", height: document.documentElement.scrollHeight});
  new ResizeObserver(size).observe(document.body);
  size();
})();
"""

# widget.js: what golem's apps load. Nothing without golem's cookie; with it, the panel.
SCRIPT = r"""/* golem's widget: shown only where the Architect is signed in to golem (golem/widget.py). */
(() => {
  "use strict";
  if (window.__golemWidget || !/(?:^|;\s*)golem-widget=1(?:;|$)/.test(document.cookie)) return;
  window.__golemWidget = true;
  const GOLEM = "__GOLEM__", KEY = "golem-widget", WIDTH = 340, GAP = 16;
  let state = {};
  try { state = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) {}
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} };

  const host = document.createElement("div");
  host.setAttribute("data-golem-widget", "");
  const root = host.attachShadow({ mode: "closed" });
  root.innerHTML = `<style>
    [hidden] { display:none !important; }
    .panel { position:fixed; z-index:2147483000; width:min(${WIDTH}px, calc(100vw - 16px)); display:flex; flex-direction:column;
      border-radius:6px; overflow:hidden; box-shadow:0 8px 28px rgba(0,0,0,.35), 0 0 0 1px rgba(0,0,0,.25); background:#1e2326; }
    .bar { display:flex; align-items:center; gap:8px; height:28px; padding:0 4px 0 10px; background:#0d1012; color:#e5e8e8;
      box-shadow:inset 0 -2px 0 #d8684b; cursor:grab; user-select:none; touch-action:none; font:600 12px/1 system-ui, sans-serif; }
    .bar:active { cursor:grabbing; } .grip { color:#7f898f; letter-spacing:-2px; } .name { flex:1; }
    button { font:inherit; color:inherit; background:none; border:0; cursor:pointer; }
    .tuck { width:24px; height:22px; border-radius:4px; color:#99a2a7; font-size:16px; line-height:1; }
    .tuck:hover { background:#1e2326; color:#e5e8e8; }
    iframe { display:block; width:100%; height:120px; border:0; background:#1e2326; }
    .tab { position:fixed; z-index:2147483000; writing-mode:vertical-rl; padding:12px 5px; background:#0d1012; color:#e5e8e8;
      font:600 12px/1 system-ui, sans-serif; letter-spacing:.06em; box-shadow:0 4px 14px rgba(0,0,0,.3); }
    .tab.right { right:0; border-radius:6px 0 0 6px; box-shadow:inset 2px 0 0 #d8684b, 0 4px 14px rgba(0,0,0,.3); }
    .tab.left { left:0; border-radius:0 6px 6px 0; box-shadow:inset -2px 0 0 #d8684b, 0 4px 14px rgba(0,0,0,.3); }
  </style>
  <div class=panel role=dialog aria-label=golem>
    <div class=bar title="Drag to move"><span class=grip aria-hidden=true>⋮⋮</span><span class=name>golem</span>
      <button class=tuck title="Tuck it away" aria-label="Tuck golem away">–</button></div>
    <iframe title=golem></iframe>
  </div>
  <button class=tab aria-label="Open golem">golem</button>`;
  const panel = root.querySelector(".panel"), bar = root.querySelector(".bar"), frame = root.querySelector("iframe"), tab = root.querySelector(".tab");
  frame.src = `${GOLEM}/widget/${encodeURIComponent(location.host)}`;

  const place = () => {
    const vw = innerWidth, vh = innerHeight, w = panel.offsetWidth || WIDTH, h = panel.offsetHeight || 150;
    const x = Math.min(Math.max(8, typeof state.x === "number" ? state.x : vw - w - GAP), Math.max(8, vw - w - 8));
    const y = Math.min(Math.max(8, typeof state.y === "number" ? state.y : vh - h - GAP), Math.max(8, vh - 36));
    panel.style.left = `${x}px`;
    panel.style.top = `${y}px`;
    tab.className = `tab ${x + w / 2 > vw / 2 ? "right" : "left"}`;
    tab.style.top = `${Math.min(y, vh - 90)}px`;
    panel.hidden = !!state.tucked;
    tab.hidden = !state.tucked;
  };
  bar.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || e.target.closest("button")) return;
    e.preventDefault();
    const r = panel.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top;
    bar.setPointerCapture(e.pointerId);
    frame.style.pointerEvents = "none";
    const move = (m) => { state.x = m.clientX - dx; state.y = m.clientY - dy; place(); };
    const up = () => { bar.removeEventListener("pointermove", move); bar.removeEventListener("pointerup", up); frame.style.pointerEvents = ""; save(); };
    bar.addEventListener("pointermove", move);
    bar.addEventListener("pointerup", up);
  });
  const tuck = (tucked) => { state.tucked = tucked; save(); place(); };
  root.querySelector(".tuck").addEventListener("click", () => tuck(true));
  tab.addEventListener("click", () => tuck(false));
  addEventListener("resize", place);
  // The panel says only these. Anything else, or from anyone else, is ignored.
  addEventListener("message", (e) => {
    if (e.origin !== GOLEM || e.source !== frame.contentWindow || !e.data || typeof e.data !== "object") return;
    if (e.data.golem === "size") { frame.style.height = `${Math.min(Math.max(Number(e.data.height) || 0, 48), innerHeight * 0.7)}px`; place(); }
    else if (e.data.golem === "reload") location.reload();
    else if (e.data.golem === "hide") host.remove();
  });
  const mount = () => { document.body.appendChild(host); place(); };
  if (document.body) mount(); else addEventListener("DOMContentLoaded", mount);
})();
"""
