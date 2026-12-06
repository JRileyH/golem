(() => {
  const slugify = (t) => { let s = t.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 31).replace(/-+$/, ''); return s.length < 2 ? (s ? s + 'app' : '') : s; };
  document.addEventListener('input', e => {
    const slug = document.getElementById('new-slug');
    if (!slug) return;
    if (e.target === slug) slug.dataset.edited = slug.value ? '1' : '';
    else if (e.target.id === 'new-name' && !slug.dataset.edited) slug.value = slugify(e.target.value);
  });
})();
