/* golem's widget: shown only where the Architect is signed in to golem (golem/widget.py). */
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
