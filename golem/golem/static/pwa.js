
(() => {
  if (!('serviceWorker' in navigator)) return;
  navigator.serviceWorker.register('/sw.js');
  const panel = document.getElementById('notify');
  if (!panel) return;
  const say = text => { panel.querySelector('.state').textContent = text; };
  const show = on => panel.querySelectorAll('[data-on]').forEach(b => b.hidden = (b.dataset.on === '1') !== on);
  const post = (path, body) => fetch(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  if (!('PushManager' in window) || !('Notification' in window)) {
    say(/iPhone|iPad/.test(navigator.userAgent)
      ? 'On iPhone: tap Share, then Add to Home Screen, then open golem from there and turn them on.'
      : 'This browser can’t get notifications.');
    show(null); return;
  }
  const key = b64 => { const s = atob((b64 + '='.repeat((4 - b64.length % 4) % 4)).replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(s, c => c.charCodeAt(0)); };
  async function current() { const reg = await navigator.serviceWorker.ready; return reg.pushManager.getSubscription(); }
  current().then(sub => { show(!!sub); say(sub ? 'On for this device.' : 'Off for this device.'); });
  panel.querySelector('[data-act=on]').addEventListener('click', async () => {
    try {
      if (await Notification.requestPermission() !== 'granted') { say('Notifications are blocked: allow them in the settings for golem.'); return; }
      const reg = await navigator.serviceWorker.ready;
      const {key: publicKey} = await (await fetch('/push/key')).json();
      const sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: key(publicKey)});
      const r = await post('/push/subscribe', {...sub.toJSON(), label: navigator.userAgent});
      if (!r.ok) throw new Error(await r.text());
      show(true); say('On for this device.');
    } catch (err) { say('Couldn’t turn them on: ' + err.message); }
  });
  panel.querySelector('[data-act=test]').addEventListener('click', async () => {
    const r = await post('/push/test', {}); say(r.ok ? 'Sent a test. It should arrive in a moment.' : 'Couldn’t send a test.');
  });
  panel.querySelector('[data-act=off]').addEventListener('click', async () => {
    const sub = await current();
    if (sub) { await post('/push/unsubscribe', {endpoint: sub.endpoint}); await sub.unsubscribe(); }
    show(false); say('Off for this device.');
  });
})();
