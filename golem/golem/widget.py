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
  (/act). The script and the panel speak by postMessage, each checking the other's origin. The
  panel only ever tells the script to resize it, reload the page, go, start or stop pointing, or
  outline an element it pointed at: it hands the app's page nothing of golem's. The script tells
  the panel only about the page (its address, title and window) and the elements the Architect
  picks on it, and the panel only shows those, for them to send with a request or not: nothing
  the page says reaches golem without their click.
- It has tabs, so it can do more without taking more room: Ask, to ask for a change to what's on
  the page, pointing at the elements it's about (pointing.py: the job's agents get the page and
  each element, its selector, text, attributes, look and HTML), or, on a staged change's preview,
  a change to that change; Staged, to see each staged change's preview at the site's own address
  and promote or drop it (staged.py); and Trials, to see a trial's arms the same way and pick one
  (trials.py). Staged and Trials switch what the site shows by the project's cookie, so one
  preview shows at a time.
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
TABS = (("ask", "Ask"), ("staged", "Staged"), ("trials", "Trials"))  # (key, name): what the panel can do, a tab each
SHOWN = ("ready", "changing", "promoting")  # a staged change whose preview is up to look at (changing: the one before the change)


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


def showing(viewing: str, staged_jobs: list[Job], arms: list[Job]) -> str:
    """What the site shows a browser whose cookie says `viewing`, as a job's agents read it
    (pointing.Pointed.showing): "" for the live site, or a preview that's gone."""
    for job in staged_jobs:
        if viewing and staged.variant(job) == viewing:
            return f"the preview of staged change #{job.id} ({plan.title(job)}), which isn't live yet"
    for job in arms:
        if viewing and trials.variant(job) == viewing:
            return f"arm {trials.arm_name(job)} of trial {job.trial} ({plan.title(job)}), which isn't live"
    return ""


def page(parent: str, cookie_domain: str, secure: bool, project: Project | None, signed_in: bool,
         trial: Trial | None, sides: list[Side], viewing: str, flash: str, site: str, items: list[Item] = (),
         asked: int = 0) -> str:  # fmt: skip
    """The panel's inside. `parent`: the origin of the site it's on, the only one it speaks to;
    `viewing`: the variant that site's cookie says this browser sees ("" for the live site);
    `items`: the project's staged changes; `asked`: the job a request from the Ask tab just started."""
    config = {"parent": parent, "domain": cookie_domain, "secure": secure, "signedIn": signed_in,
              "cookie": trials.cookie(project.slug) if project else "", "stale": False, "acted": bool(flash),
              "asked": bool(asked), "draft": f"golem-ask-{site}"}  # fmt: skip
    if not signed_in:
        body = ""
    elif project is None:
        body = "<p class=empty>This isn't one of golem's projects.</p>"
    else:
        up = {trials.variant(s.job) for s in sides if s.preview == "up" and s.job.state in ACTIVE} if trial and not trial.pick else set()
        shown = {staged.variant(i.job) for i in items if i.where in SHOWN}
        config["stale"] = bool(viewing) and viewing not in up | shown  # its preview is gone: the live site again
        now = "" if config["stale"] else viewing
        counts = {"ask": 0, "staged": len(items), "trials": 1 if trial else 0}
        first = next((key for key, _ in TABS if counts[key]), TABS[0][0])  # what's waiting, else Ask (unless they were elsewhere: PANEL_JS)
        tabs = "".join(
            f"<button role=tab data-tab={key} aria-selected={'true' if key == first else 'false'}>{escape(name)}"
            + (f" <span class=count>{counts[key]}</span>" if counts[key] else "") + "</button>"
            for key, name in TABS
        )  # fmt: skip
        body = (
            f"<nav class=tabs role=tablist>{tabs}</nav>"
            + (f"<p class=flash>{escape(flash)}" + (f" <a href='/p/{escape(project.slug)}/jobs/{asked}' target=_blank rel=noopener>Open ↗</a>" if asked else "") + "</p>" if flash else "")
            + f"<section data-panel=ask role=tabpanel>{_ask(project, site, showing(now, [i.job for i in items], [s.job for s in sides]), _shown(items, now))}</section>"
            + f"<section data-panel=staged role=tabpanel>{_staged(project, items, now, shown, site)}</section>"
            + f"<section data-panel=trials role=tabpanel>{_trials(project, trial, sides, now, up, site)}</section>"
        )
    return (
        "<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width, initial-scale=1'>"
        f"<title>golem</title><style>{TOKENS}{STYLE}</style><body>{body}"
        f"<script>const GOLEM = {json.dumps(config)};{PANEL_JS}</script></body></html>"
    )


def _shown(items: list[Item], viewing: str) -> Job | None:
    """The staged change whose preview the site shows this browser, if it's ready to change."""
    return next((i.job for i in items if i.ready and viewing and staged.variant(i.job) == viewing), None)


def _ask(project: Project, site: str, shows: str, changing: Job | None = None) -> str:
    """A request about what's on the page, pointing at what it's about: the panel's script fills in
    the page and what's picked (PANEL_JS), and sends them only with the request. On a staged
    change's preview, ready to look at (`changing`), it can be a change to that change instead
    (Scheduler.change): built again on its branch, its preview comes back to look at."""
    ships = ("YOLO is on here: it goes straight to the live site." if project.yolo
             else "It's staged: its preview shows up under Staged, to promote.")  # fmt: skip
    seeing = (f"<p class=sub>You're looking at {escape(shows)}. This asks for a new change to the live site, built without it.</p>"
              if shows else "")  # fmt: skip
    buttons = "<button class=primary>Ask golem</button>"
    if changing is not None:
        seeing = (f"<p class=sub>You're looking at {escape(shows)}. <b>Change this one</b> builds it again with what you say, for you to "
                  "look at before you promote it; <b>New change</b> asks for one of its own, built without it.</p>")  # fmt: skip
        buttons = f"<button class=primary name=change value={changing.id}>Change this one</button><button>New change</button>"
    return (
        f"<form method=post action='/widget/{escape(site)}/ask' class=ask>"
        "<input type=hidden name=pointed>"
        "<textarea name=text rows=3 required maxlength=8000 placeholder='What should change? Point at things to show what you mean…' "
        "aria-label='What you would like changed'></textarea>"
        f"<div class=row><button type=button data-pick aria-pressed=false>Point at something</button>{buttons}</div>"
        "<ol class=picked aria-label='What you pointed at'></ol>"
        f"<p class=sub data-where>On this page.</p>{seeing}<p class=sub>{ships}</p></form>"
    )


WHERE = {"building": "being built", "changing": "being changed as you asked", "ready": "ready to look at", "rebuilding": "being built again on top of what went live",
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
            f"<li><b>{escape(plan.title(job))}</b> <a href='/p/{escape(job.slug)}/jobs/{job.id}' target=_blank rel=noopener title='Open in golem'>#{job.id} ↗</a>"
            f"<span class=sub>{escape(' · '.join(notes))}</span><div class=row>{acts}</div></li>"
        )
    return (
        f"<div class=views role=group aria-label='What this site shows you'>{buttons}</div><ul class=arms>{''.join(rows)}</ul>"
        "<p class=sub>Each is the live site with that one change on top, on its own copy of the live data, until you promote or "
        "drop it. Promoting one rebuilds the others on top of it. To change one, show it and say what to change under Ask. "
        f"<a href='/p/{escape(project.slug)}/staged' target=_blank rel=noopener>On golem ↗</a></p>"
    )


def _trials(project: Project, trial: Trial | None, sides: list[Side], viewing: str, up: set[str], site: str) -> str:
    """The project's trial waiting on the Architect: which arm the site shows, each arm in a line,
    and the pick. Nothing waiting: says so."""
    if trial is None:
        return f"<p class=empty>No trial waiting on {escape(project.name)}. <a href='/p/{escape(project.slug)}/trials' target=_blank rel=noopener>Trials ↗</a></p>"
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
        f"<h1>Trial {trial.id}: {escape(trials.title(trial))} <a href='{trials.address(trial.slug, trial.id)}' target=_blank rel=noopener title='Open in golem'>↗</a></h1>"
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
.ask textarea { width:100%; box-sizing:border-box; font:inherit; padding:.35rem; border-radius:var(--radius); border:1px solid var(--line); background:var(--bg); color:var(--ink); resize:vertical; }
button[aria-pressed=true] { background:var(--accent); color:var(--accent-ink); border-color:var(--accent); }
.picked { margin:.4rem 0 0; padding:0 0 0 1.2rem; } .picked:empty { display:none; }
.picked li { padding:.15rem 0; } .picked .what { display:flex; gap:.3rem; align-items:baseline; }
.picked .what span { flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.picked code { display:block; color:var(--muted); font-size:.72rem; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.picked button { padding:0 .35rem; font-size:.75rem; line-height:1.4; }
.count { display:inline-block; min-width:1.1em; padding:0 .3em; border-radius:999px; background:var(--accent); color:var(--accent-ink); font-size:.7rem; }
"""

# The panel's own script: its size, its tabs, switching which preview the site shows (by the
# project's cookie on the whole domain, as golem's pages set it), and the Ask tab. It says only
# size, reload, hide, pick and outline; what the page says back it only shows, until a click sends it.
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
  const first = tabs.find((t) => t.getAttribute("aria-selected") === "true") || tabs[0];
  if (tabs.length) show(tabs.some((t) => t.dataset.tab === last) ? last : first.dataset.tab);
  const size = () => tell({golem: "size", height: document.documentElement.scrollHeight});
  new ResizeObserver(size).observe(document.body);
  size();

  // Ask: what's on the page, and what the Architect points at there (the page's word: shown, sent only with their request).
  const form = document.querySelector("form.ask");
  if (!form) return;
  const text = form.querySelector("textarea"), pick = form.querySelector("[data-pick]"), list = form.querySelector(".picked");
  const where = form.querySelector("[data-where]"), MAX = 5;
  let page = null, elements = [], pointing = false;
  const str = (v, n) => (typeof v === "string" ? v.slice(0, n) : "");
  const save = () => { try { sessionStorage.setItem(GOLEM.draft, JSON.stringify({text: text.value, elements})); } catch (e) {} };
  const setPointing = (on) => {
    pointing = on;
    pick.setAttribute("aria-pressed", String(on));
    pick.textContent = on ? "Click it on the page · Esc stops" : elements.length ? "Point at another" : "Point at something";
    pick.disabled = !on && elements.length >= MAX;
  };
  const render = () => {
    list.replaceChildren(...elements.map((el, i) => {
      const li = document.createElement("li"), what = document.createElement("div"), name = document.createElement("span");
      const code = document.createElement("code"), drop = document.createElement("button");
      what.className = "what";
      name.textContent = el.text ? `${el.tag} “${el.text.slice(0, 60)}”` : el.tag;
      code.textContent = el.selector;
      drop.type = "button"; drop.textContent = "×"; drop.title = "Leave this out"; drop.setAttribute("aria-label", "Leave this out");
      drop.addEventListener("click", () => { elements.splice(i, 1); tell({golem: "outline", selector: ""}); save(); render(); });
      li.addEventListener("mouseenter", () => tell({golem: "outline", selector: el.selector}));
      li.addEventListener("mouseleave", () => tell({golem: "outline", selector: ""}));
      what.append(name, drop);
      li.append(what, code);
      return li;
    }));
    setPointing(pointing);
  };
  const clean = (el) => (el && typeof el === "object" && typeof el.selector === "string" && el.selector ? {
    selector: str(el.selector, 400), tag: str(el.tag, 40), text: str(el.text, 300), html: str(el.html, 1500), box: str(el.box, 40),
    attrs: el.attrs && typeof el.attrs === "object" ? el.attrs : {}, style: el.style && typeof el.style === "object" ? el.style : {},
  } : null);
  const setPage = (p) => {
    if (!p || typeof p !== "object" || typeof p.url !== "string") return;
    page = {url: str(p.url, 1000), title: str(p.title, 200), width: p.width, height: p.height, dark: p.dark === true};
    let at = page.url;
    try { const u = new URL(page.url); at = u.pathname + u.search; } catch (e) {}
    where.textContent = at === "/" ? "On the home page." : `On ${at}`;
  };
  addEventListener("message", (e) => {
    if (e.source !== parent || e.origin !== GOLEM.parent || !e.data || typeof e.data !== "object") return;
    if (e.data.golem === "page") setPage(e.data.page);
    else if (e.data.golem === "picking") setPointing(e.data.on === true);
    else if (e.data.golem === "picked") {
      setPage(e.data.page);
      const el = clean(e.data.element);
      if (el && elements.length < MAX && !elements.some((x) => x.selector === el.selector)) elements.push(el);
      setPointing(false); save(); render(); text.focus();
    }
  });
  pick.addEventListener("click", () => { setPointing(!pointing); tell({golem: "pick", on: pointing}); });
  addEventListener("keydown", (e) => { if (e.key === "Escape" && pointing) { setPointing(false); tell({golem: "pick", on: false}); } });
  text.addEventListener("input", save);
  form.addEventListener("submit", () => {
    form.querySelector("[name=pointed]").value = JSON.stringify({page, elements});
    if (pointing) tell({golem: "pick", on: false});
  });
  if (GOLEM.asked) { try { sessionStorage.removeItem(GOLEM.draft); } catch (e) {} }
  else {
    try { const d = JSON.parse(sessionStorage.getItem(GOLEM.draft) || "null"); if (d) { text.value = str(d.text, 8000); elements = (d.elements || []).map(clean).filter(Boolean).slice(0, MAX); } } catch (e) {}
  }
  render();
  tell({golem: "ready"});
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
    .box { position:fixed; z-index:2147482999; pointer-events:none; box-sizing:border-box; border:2px solid #d8684b;
      background:rgba(216,104,75,.14); border-radius:3px; }
    .box span { position:absolute; left:-2px; bottom:100%; max-width:60vw; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
      padding:3px 6px; border-radius:3px 3px 3px 0; background:#d8684b; color:#fff; font:600 11px/1.2 system-ui, sans-serif; }
    .box.low span { bottom:auto; top:100%; border-radius:0 3px 3px 3px; }
  </style>
  <div class=panel role=dialog aria-label=golem>
    <div class=bar title="Drag to move"><span class=grip aria-hidden=true>⋮⋮</span><span class=name>golem</span>
      <button class=tuck title="Tuck it away" aria-label="Tuck golem away">–</button></div>
    <iframe title=golem></iframe>
  </div>
  <button class=tab aria-label="Open golem">golem</button>
  <div class=box hidden><span></span></div>`;
  const panel = root.querySelector(".panel"), bar = root.querySelector(".bar"), frame = root.querySelector("iframe"), tab = root.querySelector(".tab");
  const box = root.querySelector(".box"), label = box.querySelector("span");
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

  // Pointing (the panel's Ask tab): the element under the pointer is outlined; a click picks it,
  // instead of doing what it would on the page, and the panel's told what it is. Esc stops.
  const send = (m) => { if (frame.contentWindow) frame.contentWindow.postMessage(m, GOLEM); };  // to golem's panel, and no one else
  const ours = (el) => el === host || host.contains(el);
  const where = () => ({ url: location.href, title: document.title, width: innerWidth, height: innerHeight,
    dark: !!(window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches) });
  const esc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s.replace(/[^\w-]/g, "\\$&"));
  const selector = (el) => {
    const parts = [];
    for (let n = el; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) {
      if (n.id && document.querySelectorAll(`#${esc(n.id)}`).length === 1) { parts.unshift(`#${esc(n.id)}`); break; }
      let part = n.tagName.toLowerCase();
      part += [...n.classList].filter((c) => /^[A-Za-z_][\w-]{0,48}$/.test(c)).slice(0, 2).map((c) => `.${esc(c)}`).join("");
      const same = n.parentElement ? [...n.parentElement.children].filter((c) => c.tagName === n.tagName) : [];
      if (same.length > 1) part += `:nth-of-type(${same.indexOf(n) + 1})`;
      parts.unshift(part);
      if (n === document.body) break;
    }
    return parts.join(" > ");
  };
  const KEEP = /^(id|class|role|name|type|href|src|alt|title|placeholder|for|aria-[\w-]+|data-(testid|test|cy|qa|id))$/;
  const describe = (el) => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el), attrs = {};
    for (const a of el.attributes) if (KEEP.test(a.name) && Object.keys(attrs).length < 12) attrs[a.name] = a.value.slice(0, 200);
    const bg = cs.backgroundImage && cs.backgroundImage !== "none" ? `${cs.backgroundColor} ${cs.backgroundImage}` : cs.backgroundColor;
    return {
      selector: selector(el), tag: el.tagName.toLowerCase(), attrs,
      text: (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 300),
      html: el.outerHTML.slice(0, 1500),
      style: { color: cs.color, background: bg.slice(0, 120), font: `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`.slice(0, 120),
        display: cs.display },
      box: `${Math.round(r.left + scrollX)},${Math.round(r.top + scrollY)} ${Math.round(r.width)}×${Math.round(r.height)}`,
    };
  };
  let pointing = false, under = null, outlined = null;
  const outline = (el) => {
    under = el;
    if (!el || !el.isConnected) { box.hidden = true; return; }
    const r = el.getBoundingClientRect();
    Object.assign(box.style, { left: `${r.left}px`, top: `${r.top}px`, width: `${Math.max(r.width, 2)}px`, height: `${Math.max(r.height, 2)}px` });
    box.classList.toggle("low", r.top < 22);
    label.textContent = selector(el).split(" > ").pop();
    box.hidden = false;
  };
  const block = (e) => { if (!ours(e.target)) { e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); } };
  const hover = (e) => outline(ours(e.target) ? null : e.target);
  const choose = (e) => {
    if (ours(e.target)) return;
    block(e);
    const el = e.target;
    stop();
    send({ golem: "picked", element: describe(el), page: where() });
    outline(el);
    setTimeout(() => { if (!pointing && under === el) outline(outlined); }, 900);
  };
  const key = (e) => { if (e.key === "Escape") { block(e); stop(); send({ golem: "picking", on: false }); } };
  const again = () => outline(under);
  const BLOCKED = ["pointerdown", "pointerup", "mousedown", "mouseup", "dblclick", "contextmenu", "auxclick"];
  const cursor = document.createElement("style");
  cursor.textContent = "*, *::before, *::after { cursor: crosshair !important; }";
  const start = () => {
    if (pointing) return;
    pointing = true;
    BLOCKED.forEach((t) => addEventListener(t, block, true));
    addEventListener("click", choose, true);
    addEventListener("mouseover", hover, true);
    addEventListener("keydown", key, true);
    (document.head || document.documentElement).appendChild(cursor);
  };
  const stop = () => {
    if (!pointing) return;
    pointing = false;
    BLOCKED.forEach((t) => removeEventListener(t, block, true));
    removeEventListener("click", choose, true);
    removeEventListener("mouseover", hover, true);
    removeEventListener("keydown", key, true);
    cursor.remove();
    outline(null);
  };
  addEventListener("scroll", again, true);
  addEventListener("resize", again);
  let seen = location.href;
  setInterval(() => { if (location.href !== seen) { seen = location.href; send({ golem: "page", page: where() }); } }, 1000);

  // The panel says only these. Anything else, or from anyone else, is ignored.
  addEventListener("message", (e) => {
    if (e.origin !== GOLEM || e.source !== frame.contentWindow || !e.data || typeof e.data !== "object") return;
    if (e.data.golem === "size") { frame.style.height = `${Math.min(Math.max(Number(e.data.height) || 0, 48), innerHeight * 0.7)}px`; place(); }
    else if (e.data.golem === "reload") location.reload();
    else if (e.data.golem === "hide") { stop(); host.remove(); }
    else if (e.data.golem === "ready") send({ golem: "page", page: where() });
    else if (e.data.golem === "pick") { if (e.data.on === true) start(); else stop(); }
    else if (e.data.golem === "outline" && !pointing) {
      let el = null;
      try { el = typeof e.data.selector === "string" && e.data.selector ? document.querySelector(e.data.selector) : null; } catch (err) {}
      outlined = el && !ours(el) ? el : null;
      outline(outlined);
    }
  });
  const mount = () => { document.body.appendChild(host); place(); };
  if (document.body) mount(); else addEventListener("DOMContentLoaded", mount);
})();
"""
