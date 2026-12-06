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
