(() => {
  const main = document.getElementById('lanes');
  const sheet = document.getElementById('sheet');
  const sheetBody = sheet.querySelector('.sheet-body');
  // Being typed in: a field with focus, or one holding what was typed and not sent, its value not the
  // one the page drew (docs/ux decision U30). A part being typed in isn't swapped, so nothing's lost.
  const typing = (root) => {
    const at = document.activeElement;
    if (root.contains(at) && ['TEXTAREA','INPUT','SELECT'].includes(at.tagName)) return true;
    const fields = root.querySelectorAll('textarea, input:not([type=hidden]):not([type=checkbox]):not([type=radio]):not([type=submit]):not([type=button])');
    if ([...fields].some(f => f.value !== f.defaultValue)) return true;
    return [...root.querySelectorAll('select:not([onchange])')].some(s => {  // drawn with none marked, its first is its own
      const drawn = [...s.options].findIndex(o => o.defaultSelected);
      return s.selectedIndex !== (drawn < 0 ? 0 : drawn);
    });
  };
    function clocks(root) {
    root.querySelectorAll('[data-at]').forEach(el => {
      const at = new Date(el.dataset.at), now = new Date();
      if (isNaN(at)) return;
      const opts = {hour: 'numeric', minute: '2-digit'};
      if (at - now > 18 * 3600e3) opts.weekday = 'short';
      const clock = at.toLocaleTimeString([], opts);
      if (!el.title) el.title = el.textContent;
      el.textContent = (at > now ? '~' : '') + clock;
    });
  }
  function keepOpen(root, fn) {
    const open = new Set([...root.querySelectorAll('details[data-key]')].filter(d => d.open).map(d => d.dataset.key));
    const closed = new Set([...root.querySelectorAll('details[data-key]')].filter(d => !d.open).map(d => d.dataset.key));
    const logs = {}; root.querySelectorAll('.log').forEach(l => { logs[l.closest('details').dataset.key] = l.scrollHeight - l.scrollTop - l.clientHeight < 20; });
    fn();
    root.querySelectorAll('details[data-key]').forEach(d => {
      if (open.has(d.dataset.key)) d.open = true;
      if (closed.has(d.dataset.key)) d.open = false;
    });
    root.querySelectorAll('.log').forEach(l => { if (logs[l.closest('details').dataset.key] !== false) l.scrollTop = l.scrollHeight; });
  }
  // A page in parts (pages.region) refreshes each on its own, in one request: a part being typed
  // in is left alone, and one that hasn't changed isn't touched. Any other page, all of main.
  async function refreshParts(parts) {
    const names = parts.filter(p => !typing(p)).map(p => p.dataset.part);
    if (!names.length) return;
    const q = new URLSearchParams(location.search); q.set('parts', names.join(','));
    try {
      const r = await fetch(location.pathname + '?' + q, {cache: 'no-store'});
      if (!r.ok) return;
      const got = await r.json();
      for (const p of parts) {
        const html = got[p.dataset.part];
        if (html === undefined || html === p._was || typing(p)) continue;
        keepOpen(p, () => { p.innerHTML = html; }); p._was = html;
        clocks(p); dates(p);
      }
    } catch (e) {}
  }
  let refresh = async function () {
    if (document.hidden) return;
    const parts = [...main.querySelectorAll('[data-part]')];
    if (parts.length) await refreshParts(parts);
    else if (!typing(main)) {
      try {
        const r = await fetch(location.pathname + '?part=lanes', {cache: 'no-store'});
        if (r.ok) { const html = await r.text(); keepOpen(main, () => { main.innerHTML = html; }); clocks(main); }
      } catch (e) {}
    }
    if (sheet.open && sheet.dataset.href && sheetBody.querySelector('[data-live]') && !typing(sheet)) openSheet(sheet.dataset.href, true);
  };
  async function openSheet(href, again) {
    try {
      const r = await fetch(href + (href.includes('?') ? '&' : '?') + 'part=sheet', {cache: 'no-store'});
      if (!r.ok) return;
      const html = await r.text();
      keepOpen(sheetBody, () => { sheetBody.innerHTML = html; });
      clocks(sheetBody);
      // its controls come back here, to the page under it, with it open again
      sheetBody.querySelectorAll('input[name=back]').forEach(i => { i.value = location.pathname + location.search + '#' + href; });
    } catch (e) { return; }
    sheet.dataset.href = href;
    if (!again) {
      if (!sheet.open) sheet.showModal();
      sheetBody.querySelectorAll('.log').forEach(l => l.scrollTop = l.scrollHeight);
      history.replaceState(null, '', location.pathname + location.search + '#' + href);
    }
  }
  document.addEventListener('click', e => {
    const a = e.target.closest('a[data-sheet]');
    if (!a || e.metaKey || e.ctrlKey) return;
    e.preventDefault();
    openSheet(a.getAttribute('href'));
  });
  sheet.querySelector('.close').addEventListener('click', () => sheet.close());
  sheet.addEventListener('click', e => { if (e.target === sheet) sheet.close(); });
  sheet.addEventListener('close', () => { delete sheet.dataset.href; history.replaceState(null, '', location.pathname + location.search); });
  function dates(root) {
    let last = '';
    root.querySelectorAll('.messages time[data-ts]').forEach(el => {
      const at = new Date(el.dataset.ts);
      if (isNaN(at)) return;
      el.textContent = at.toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
      const day = at.toDateString(), today = new Date().toDateString(), yesterday = new Date(Date.now() - 864e5).toDateString();
      if (day !== last) el.closest('li').dataset.day = day === today ? 'Today' : day === yesterday ? 'Yesterday'
        : at.toLocaleDateString([], {weekday: 'short', month: 'short', day: 'numeric'});
      last = day;
    });
  }
  // The Request box's options (projectpage.ask_form): their summary names any not left as they are,
  // and a trial ships its pick, so Ship is set aside while Compare with is set. On the document, so
  // it holds whatever the refresh swaps.
  document.addEventListener('change', e => {
    const form = e.target.closest('form.ask-form');
    if (!form) return;
    const ship = form.querySelector('select[name=release]'), compare = form.querySelector('select[name=compare]');
    if (ship) ship.disabled = !!(compare && compare.value);
    const changed = [...form.querySelectorAll('.option-grid select')].filter(s => !s.disabled && s.value !== s.dataset.default);
    form.querySelector('.ask-options .picked').textContent = changed.map(s => s.selectedOptions[0].textContent.replace(/:.*/, '')).join(', ');
  });
  // A box to send something from (form[data-send]) grows with what's typed, sends on Cmd+Enter, and
  // says it's sending. On the document, not on each box, so it holds for a box a refresh drew (U31).
  const sender = el => el && el.closest && el.closest('form[data-send]');
  document.addEventListener('input', e => {
    const box = e.target;
    if (box.tagName === 'TEXTAREA' && sender(box)) { box.style.height = 'auto'; box.style.height = box.scrollHeight + 2 + 'px'; }
  });
  document.addEventListener('keydown', e => {
    const form = e.target.tagName === 'TEXTAREA' && sender(e.target);
    if (form && e.key === 'Enter' && (e.metaKey || e.ctrlKey)) form.requestSubmit();
  });
  // Files picked for a request (attachments.field): their names beside the button, and held to golem's
  // limits here, so a request isn't sent only to come back refused.
  document.addEventListener('change', e => {
    const input = e.target;
    if (!input.matches || !input.matches('input[type=file][data-max-files]')) return;
    const files = [...input.files], mb = n => Math.round(n / 1048576);
    const total = files.reduce((n, f) => n + f.size, 0), each = +input.dataset.maxFile;
    let wrong = '';
    if (files.length > +input.dataset.maxFiles) wrong = `Attach ${input.dataset.maxFiles} files at most.`;
    else if (files.some(f => f.size > each)) wrong = `Each file can be ${mb(each)} MB at most.`;
    else if (total > +input.dataset.maxTotal) wrong = `The files can be ${mb(+input.dataset.maxTotal)} MB at most, together.`;
    input.setCustomValidity(wrong);
    if (wrong) input.reportValidity();
    const names = input.closest('.attach').querySelector('.attach-names');
    names.textContent = files.length > 2 ? `${files.length} files` : files.map(f => f.name).join(', ');
  });
  document.addEventListener('submit', e => {
    const form = sender(e.target);
    if (!form) return;
    const button = e.submitter || form.querySelector('button.primary');
    setTimeout(() => { form.querySelectorAll('button').forEach(b => b.disabled = true); if (button) button.textContent = 'Sending…'; });
  });
  const oldRefresh = refresh;
  refresh = async () => { await oldRefresh(); dates(main); };
  clocks(document.body); dates(main);
  main.querySelectorAll('.log').forEach(l => l.scrollTop = l.scrollHeight);
  // The server says the moment anything changed (/events, events.py) and the page refreshes then. Its
  // timer is for what changes with nothing written: every 10 seconds while it shows something live
  // ([data-live]) or has no stream to listen on, else every minute. A hidden page lets its stream go
  // (a browser keeps few open to one site) and catches up when it's back.
  let seen = document.documentElement.dataset.version, stream = null, last = Date.now(), busy = false, again = false;
  function update() {  // one refresh at a time, a second apart at least: asked meanwhile, one more after
    if (busy) { again = true; return; }
    busy = true;
    (async () => {
      try {
        do {
          again = false; last = Date.now();
          await refresh();
          if (again) await new Promise(r => setTimeout(r, Math.max(0, 1000 - (Date.now() - last))));
        } while (again);
      } finally { busy = false; }
    })();
  }
  function listen() {  // also opens it again once the browser gives up on it (golem restarting, too many open)
    if (!seen || document.hidden || (stream && stream.readyState !== EventSource.CLOSED)) return;
    stream = new EventSource('/events');
    stream.onmessage = e => { if (e.data !== seen) { seen = e.data; update(); } };
  }
  const due = () => {
    const live = main.querySelector('[data-live]') || (sheet.open && sheetBody.querySelector('[data-live]'));
    const heard = stream && stream.readyState === EventSource.OPEN;
    return Date.now() - last >= (live || !heard ? 10000 : 60000) - 500;
  };
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { if (stream) stream.close(); stream = null; return; }
    listen();  // its first message says whether anything changed meanwhile
    if (due()) update();
  });
  setInterval(() => { if (!document.hidden) { listen(); if (due()) update(); } }, 5000);
  listen();
  const flash = document.querySelector('.flash');
  if (flash) { setTimeout(() => flash.style.opacity = 0, 5000); setTimeout(() => flash.remove(), 5500); }
  if (location.search.includes('msg=')) {
    const q = new URLSearchParams(location.search); q.delete('msg');
    history.replaceState(null, '', location.pathname + (q.toString() ? '?' + q : '') + location.hash);
  }
  if (location.hash.startsWith('#/')) {
    const href = location.hash.slice(1);
    const node = main.querySelector(`a[href="${CSS.escape(href)}"]`);
    if (node) node.closest('.card')?.scrollIntoView();
    openSheet(href);
  }
})();
