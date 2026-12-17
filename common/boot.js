/* Shared by both apps and loaded last: picking up a new version by itself (DESIGN.md D30), then
   starting the app. Each app defines its own APP_BUSY and boot(). */
  /* ---------- Picking up a new version by itself (owner, 2026-12-15) ----------
     The page is served "no-cache" with an ETag, so a reload always gets the newest code. Every 20
     minutes while the app is open, and when it comes back into view, ask the server whether the
     page has changed. If it has, reload at a quiet moment: at once while the app is out of sight,
     or after 2 minutes with no taps or typing. Never with a panel open, the cursor in a field, the
     camera on, or something typed and not yet saved. The same code is in both apps. */
  const FRESH = { tag: null, stale: false, checkedAt: 0, usedAt: Date.now(), typed: new Set() };
  const pageTag = async () => {
    const r = await fetch(location.pathname, { method: 'HEAD', cache: 'no-store', credentials: 'same-origin' });
    return r.ok ? (r.headers.get('ETag') || r.headers.get('Last-Modified')) : null;
  };
  const checkFresh = async () => {
    FRESH.checkedAt = Date.now();
    try {
      const tag = await pageTag();
      if (!tag) return;
      if (!FRESH.tag) FRESH.tag = tag;
      else if (tag !== FRESH.tag) FRESH.stale = true;
    } catch (e) { /* offline: try again next time */ }
    if (FRESH.stale) reloadIfQuiet();
  };
  ['pointerdown', 'keydown', 'wheel', 'touchmove'].forEach(t => document.addEventListener(t, () => { FRESH.usedAt = Date.now(); }, { passive: true, capture: true }));
  // Typing that the page hasn't sent anywhere yet: any text field with something in it, still on screen.
  document.addEventListener('input', e => {
    const t = e.target;
    if (t.matches && t.matches('input:not([type=search]):not([type=checkbox]):not([type=radio]), textarea')) FRESH.typed.add(t);
  }, true);
  const busy = () => {
    const a = document.activeElement;
    if (a && a.matches && a.matches('input, textarea, select')) return true;
    if ($$('.scrim, .qr-full').some(el => !el.hidden)) return true;
    if ($$('video').some(v => v.srcObject)) return true;
    FRESH.typed = new Set([...FRESH.typed].filter(t => t.isConnected && t.value && t.offsetParent));
    if (FRESH.typed.size) return true;
    return APP_BUSY();
  };
  const reloadIfQuiet = () => {
    if (!FRESH.stale || busy()) return;
    if (document.visibilityState === 'hidden' || Date.now() - FRESH.usedAt > 2 * 60e3) location.reload();
  };
  setInterval(() => { if (document.visibilityState === 'visible') checkFresh(); }, 20 * 60e3);
  setInterval(reloadIfQuiet, 30e3);
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') reloadIfQuiet();
    else if (Date.now() - FRESH.checkedAt > 60e3) checkFresh();
  });
  checkFresh();
  boot();
