/* Shared by the Members app and the SC app, loaded before each app's own js/core.js. Plain
   scripts in one scope, like the apps' own files. What differs between the apps stays in their
   files; a change here changes both, so try both. */
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  // Each panel's content scrolls inside its card (DESIGN.md D23).
  $$('.sheet').forEach(sh => { const w = document.createElement('div'); w.className = 'sheet-scroll'; while (sh.firstChild) w.appendChild(sh.firstChild); sh.appendChild(w); });
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const plural = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;
  const isoDate = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };

  /* ---------- Phone, tablet or computer (pointer type, then screen size), and "tap" only where people tap ---------- */
  const TOUCH = matchMedia('(pointer: coarse)').matches;
  const DEVICE = !TOUCH ? 'computer' : Math.min(screen.width, screen.height) >= 600 ? 'tablet' : 'phone';
  const TAP = TOUCH ? 'Tap' : 'Click';
  document.querySelectorAll('[data-tap]').forEach(s => { s.textContent = TAP; });  // "Click" on a computer
  document.querySelectorAll('[data-device]').forEach(s => { s.textContent = DEVICE; });  // the Display card, and any other device words

  /* ---------- A camera to scan club cards with (DESIGN.md D28) ----------
     Both apps ask this one question, so scanning is offered in both or in neither (owner, 2026-12-16): the SC
     app's door and the Members app's Met someone?. Chrome lists the cameras without asking permission (only
     their names wait for it). Where the browser can't list devices, assume a camera; the scan says so if it
     won't start. fn runs with the answer now, and again when a camera is plugged in or taken out. */
  const hasCamera = async () => {
    const md = navigator.mediaDevices;
    if (!window.isSecureContext || !md || !md.getUserMedia) return false;
    if (!md.enumerateDevices) return true;
    try { return (await md.enumerateDevices()).some(d => d.kind === 'videoinput'); } catch (e) { return true; }
  };
  const onCamera = fn => {
    hasCamera().then(fn);
    try { navigator.mediaDevices.addEventListener('devicechange', () => hasCamera().then(fn)); } catch (e) { /* no device events */ }
  };

  /* ---------- Display: "Match my device" by default, or the person's own choice, shared by both apps (azav-display) ---------- */
  const root = document.documentElement;
  const darkQuery = matchMedia('(prefers-color-scheme: dark)');
  let pref = 'auto';
  try { const s = localStorage.getItem('azav-display'); if (s === 'dim' || s === 'light') pref = s; } catch (e) {}
  const deviceRoom = () => {
    const host = root.dataset.theme; // set by the claude.ai viewer, if any
    if (host === 'light') return 'light';
    if (host === 'dark') return 'dim';
    return darkQuery.matches ? 'dim' : 'light';
  };
  const DISPLAY_CHOICES = '.display-choice [data-pref], #display-choice [data-pref]';
  const applyRoom = () => {
    const room = pref === 'auto' ? deviceRoom() : pref;
    root.dataset.room = room;
    $('meta[name="theme-color"]').content = room === 'light' ? '#F6F2EB' : '#121417';
    $$(DISPLAY_CHOICES).forEach(b => b.setAttribute('aria-checked', String(b.dataset.pref === pref)));
  };
  // The Members app's Display card lives in My Profile. Visitors and signed-out members can't reach Profile,
  // so Join and Sign in carry a copy at the bottom (owner, 2026-12-11). All copies stay in step. Copied
  // before the buttons are wired, so every copy works.
  $$('[data-display-slot]').forEach((slot, i) => {
    const c = $('#display-card').cloneNode(true);
    c.removeAttribute('id');
    c.querySelector('#display-title').id = 'display-title-' + i;
    c.querySelector('.display-choice').setAttribute('aria-labelledby', 'display-title-' + i);
    slot.replaceWith(c);
  });
  $$(DISPLAY_CHOICES).forEach(b => b.addEventListener('click', () => {
    pref = b.dataset.pref;
    try { pref === 'auto' ? localStorage.removeItem('azav-display') : localStorage.setItem('azav-display', pref); } catch (e) {}
    applyRoom();
  }));
  darkQuery.addEventListener('change', applyRoom);
  new MutationObserver(applyRoom).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  applyRoom();

  /* ---------- Install card: shown only when Chrome says this app can be installed ---------- */
  const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const installedHere = () => { try { return localStorage.getItem(window.azavInstalledKey) === '1'; } catch (e) { return false; } };
  // Set by the SC app when it was opened from inside the installed Members app (?from=members-app).
  let fromMembersApp = false;
  const showInstall = () => {
    const can = !!window.azavInstall && !standalone();
    // No offer from Chrome a few seconds after loading (Chrome holds it back after an uninstall,
    // or another browser): say where the browser's own Install is instead. iPhones have their own tip.
    const inMembersApp = fromMembersApp && !can && !installedHere();
    const manual = inMembersApp || (!can && installWaited && !installAsked && !standalone() && !installedHere()) && !/iPhone|iPad|iPod/.test(navigator.userAgent);
    document.querySelectorAll('[data-install-card]').forEach(c => {
      c.hidden = !can && !manual;
      c.querySelector('[data-install]').hidden = !can;
      const m = c.querySelector('[data-install-manual]');
      m.hidden = !manual;
      m.textContent = inMembersApp
        ? `You opened this from inside the Members app, which can't install a second app. ${DEVICE === 'computer' ? 'Click' : 'Tap'} \u22EE at the top right and choose Open in Chrome. The Install button is there.`
        : matchMedia('(pointer: coarse)').matches
        ? "Your browser isn't offering it here right now. Tap its menu (\u22EE at the top right in Chrome), then Install app or Add to Home screen."
        : "Your browser isn't offering it here right now. In Chrome, use the install icon at the right end of the address bar, or look for Install in the \u22EE menu.";
    });
  };
  let installWaited = false, installAsked = false;  // asked: Chrome's install was shown; wait for a new offer
  setTimeout(() => { installWaited = true; showInstall(); }, 4000);
  document.addEventListener('azav-installable', () => { installAsked = false; showInstall(); });
  addEventListener('appinstalled', () => { window.azavInstall = null; showInstall(); });
  document.querySelectorAll('[data-install]').forEach(b => b.addEventListener('click', async () => {
    const offer = window.azavInstall;
    if (!offer) return showInstall();
    window.azavInstall = null;  // Chrome's offer can be used once
    installAsked = true;
    showInstall();
    offer.prompt();
    try { await offer.userChoice; } catch (e) {}
  }));
  showInstall();

  /* ---------- The club's server ---------- */
  const csrfToken = () => decodeURIComponent((document.cookie.match(/(?:^|; )azav_csrf=([^;]*)/) || [])[1] || '');
  const api = async (path, data) => {
    const opts = { credentials: 'same-origin', headers: {} };
    if (data !== undefined) {
      opts.method = 'POST';
      opts.headers = { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() };
      opts.body = JSON.stringify(data);
    }
    let r;
    try { r = await fetch('/api/' + path, opts); }
    catch (e) { throw Object.assign(new Error("We couldn't reach the club's server. Check your connection and try again."), { status: 0 }); }
    let j = {};
    try { j = await r.json(); } catch (e) {}
    if (r.status === 401 && typeof onSignedOut === 'function') onSignedOut();  // the SC app shows its sign-in screen
    if (!r.ok) throw Object.assign(new Error(j.error || 'Something went wrong. Please try again.'), { status: r.status, data: j });
    return j;
  };

  /* ---------- Addresses, the same on Profile and on a member's record in the SC app (D24) ---------- */
  const addrText = a => `${esc(a.line1)}${a.line2 ? ', ' + esc(a.line2) : ''}<br>${esc(a.city)}, ${esc(a.state)} ${esc(a.zip)}`;
  const primaryTag = s => ({ 'Summer Away': 'Winter home in Arizona', 'Winter Away': 'Summer home in Arizona' })[s] || 'Home in Arizona';
  const seasonTag = s => ({ 'Summer Away': 'Summer address', 'Winter Away': 'Winter address', 'Occasional': 'Second address' })[s] || 'Second address';
  const seasonOptions = (sel) => [
    ['Summer Away', 'Winter AZ / Summer Away', 'Here October to April, away May to September'],
    ['Winter Away', 'Summer AZ / Winter Away', 'Away during the cooler months'],
    ['Occasional', 'Occasional / year-round', 'Cabin, family home or business address']
  ].map(([v, t, s]) => `<button type="button" class="seg-option" role="radio" aria-checked="${v === sel}" data-season="${v}"><span class="dot"></span><span><b>${t}</b><span class="sub">${s}</span></span></button>`).join('');

  // jsQR reads a club card's code where the browser can't, loaded only when a camera starts.
  let jsqrLoading = null;
  const loadJsQR = () => jsqrLoading || (jsqrLoading = new Promise((ok, no) => {
    const el = document.createElement('script');
    el.src = '../vendor/jsQR-1.4.0.js';
    el.onload = ok; el.onerror = () => { jsqrLoading = null; no(new Error('jsqr')); };
    document.head.appendChild(el);
  }));

  // "My system" in the member's own words (DESIGN.md D31), with the simple formatting members type
  // (owner, 2026-12-16): lines starting with *, - or a bullet make a list, "1." a numbered list,
  // **two stars** bold and *one star* or _underscores_ italics. Escaped first, so it can only ever
  // produce these few tags.
  const sysHTML = raw => {
    const inline = t => t
      .replace(/\*\*(?=\S)(.+?)(?<=\S)\*\*/g, '<strong>$1</strong>')
      .replace(/(^|[\s(])([*_])(?=\S)([^*_]+?)(?<=\S)\2(?=$|[\s).,!?:;])/g, '$1<em>$3</em>');
    const out = [];
    let list = null, para = [];
    const endPara = () => { if (para.length) out.push(`<p>${para.join('<br>')}</p>`); para = []; };
    const endList = () => { if (list) out.push(`<${list.kind}>${list.items.map(i => `<li>${i}</li>`).join('')}</${list.kind}>`); list = null; };
    for (const line of esc(raw).split('\n')) {
      const t = line.trim();
      const ol = /^\d{1,2}[.)]\s+(.+)$/.exec(t);
      const ul = /^\*[^*]+\*$/.test(t) ? null : /^(?:[-\u2022\u2013]\s+|\*(?!\*)\s*)(.+)$/.exec(t);
      const kind = ol ? 'ol' : ul ? 'ul' : null;
      if (kind) {
        endPara();
        if (!list || list.kind !== kind) { endList(); list = { kind, items: [] }; }
        list.items.push(inline((ol || ul)[1]));
      } else if (!t) { endList(); endPara(); }
      else { endList(); para.push(inline(t.replace(/^#{1,6}\s+(.+)$/, '**$1**'))); }
    }
    endList(); endPara();
    return out.join('');
  };
