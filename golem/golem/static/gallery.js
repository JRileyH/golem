document.querySelectorAll('.filters button').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('.filters button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.card').forEach(c => { c.hidden = !!b.dataset.tag && c.dataset.tag !== b.dataset.tag; });
}));
