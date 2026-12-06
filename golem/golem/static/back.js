(() => {
  const place = () => {
    const q = new URLSearchParams(location.search); ['msg', 'part', 'parts'].forEach(k => q.delete(k));
    return {path: location.pathname, search: q.toString() ? '?' + q : '', name: document.documentElement.dataset.name || ''};
  };
  const group = path => (path.match(/^\\/p\\/[^/]+\\/jobs\\/\\d+$/) ? path.replace(/\\d+$/, '') : path);
  const same = (a, b) => a && b && group(a.path) === group(b.path);
  function walk() {
    const up = document.querySelector('header.top a.up'), here = place();
    let trail = [];
    try { trail = JSON.parse(sessionStorage.getItem('golem-trail') || '[]'); } catch (e) {}
    if (!up) trail = [here];
    else if (same(trail[trail.length - 1], here)) trail[trail.length - 1] = here;
    else if (same(trail[trail.length - 2], here)) { trail.pop(); trail[trail.length - 1] = here; }
    else trail.push(here);
    trail = trail.slice(-30);
    try { sessionStorage.setItem('golem-trail', JSON.stringify(trail)); } catch (e) {}
    const back = trail[trail.length - 2];
    if (up && back) { up.href = back.path + back.search; up.textContent = '‹ ' + back.name; }
  }
  walk();
  addEventListener('pageshow', e => { if (e.persisted) walk(); });
})();
