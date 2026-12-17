  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  // Each panel's content scrolls inside its card (DESIGN.md D23).
  $$('.sheet').forEach(sh => { const w = document.createElement('div'); w.className = 'sheet-scroll'; while (sh.firstChild) w.appendChild(sh.firstChild); sh.appendChild(w); });
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // "My system" in the member's own words (DESIGN.md D31), with the simple formatting members type
  // (owner, 2026-12-16): lines starting with *, - or a bullet make a list, "1." a numbered list,
  // **two stars** bold and *one star* or _underscores_ italics. Escaped first, so it can only ever
  // produce these few tags. The same function is in the other app.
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
  const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- Theme: the same choice as the Members app (same key) ---------- */
  const root = document.documentElement;
  const darkQuery = matchMedia('(prefers-color-scheme: dark)');
  let pref = 'auto';
  // Say phone, tablet or computer as the Members app does (pointer type, then screen size); "device" until then.
  const listAnd = arr => arr.length < 2 ? arr.join('') : `${arr.slice(0, -1).join(', ')} and ${arr.at(-1)}`;
  const DEVICE = !matchMedia('(pointer: coarse)').matches ? 'computer' : Math.min(screen.width, screen.height) >= 600 ? 'tablet' : 'phone';
  // Email and phone as links only where they work, as in the Members app (DESIGN.md D34): a Call link
  // on a computer opens a "Pick an app" box that goes nowhere, and most tablets can't call.
  const telLink = ph => DEVICE === 'phone' ? `<a class="plain num" href="tel:${esc(ph.replace(/[^0-9+]/g, ''))}">${esc(ph)}</a>` : `<span class="num copyable">${esc(ph)}</span>`;
  const mailLink = em => DEVICE !== 'computer' ? `<a class="plain" href="mailto:${esc(em)}">${esc(em)}</a>` : `<span class="copyable">${esc(em)}</span>`;
  document.querySelectorAll('[data-device]').forEach(s => { s.textContent = DEVICE; });
  try { const s = localStorage.getItem('azav-display'); if (s === 'dim' || s === 'light') pref = s; } catch (e) {}
  const deviceRoom = () => {
    const host = root.dataset.theme;
    if (host === 'light') return 'light';
    if (host === 'dark') return 'dim';
    return darkQuery.matches ? 'dim' : 'light';
  };
  const applyRoom = () => {
    const room = pref === 'auto' ? deviceRoom() : pref;
    root.dataset.room = room;
    $('meta[name="theme-color"]').content = room === 'light' ? '#F6F2EB' : '#121417';
    $$('#display-choice [data-pref]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.pref === pref)));
  };
  $$('#display-choice [data-pref]').forEach(b => b.addEventListener('click', () => {
    pref = b.dataset.pref;
    try { pref === 'auto' ? localStorage.removeItem('azav-display') : localStorage.setItem('azav-display', pref); } catch (e) {}
    applyRoom();
  }));
  darkQuery.addEventListener('change', applyRoom);
  new MutationObserver(applyRoom).observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  applyRoom();

  /* ---------- Small helpers ---------- */
  const toTop = () => { const m = $('#main'), behavior = calm() ? 'auto' : 'smooth'; if (m.scrollHeight > m.clientHeight) m.scrollTo({ top: 0, behavior }); window.scrollTo({ top: 0, behavior }); };
  let toastTimer;
  /* ---------- Install card: shown only when Chrome says this app can be installed ---------- */
  const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const installedHere = () => { try { return localStorage.getItem(window.azavInstalledKey) === '1'; } catch (e) { return false; } };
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
  // Opened from the installed Members app's Profile button (it adds ?from=members-app). Remembered for this tab.
  let fromMembersApp = false;
  try {
    if (new URLSearchParams(location.search).get('from') === 'members-app') {
      sessionStorage.setItem('azav-from-members-app', '1');
      // Take it out of the address, so "Open in Chrome" opens plain /sc/ and Chrome's tab doesn't think it's in the app.
      history.replaceState(null, '', location.pathname + location.hash);
    }
    fromMembersApp = sessionStorage.getItem('azav-from-members-app') === '1';
  } catch (e) {}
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
  const toast = msg => {
    $('#toast-msg').textContent = msg;
    $('#toast').hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $('#toast').hidden = true, 4500);
  };
  const radio = (group, el) => $$('[role="radio"]', group).forEach(b => b.setAttribute('aria-checked', String(b === el)));
  const picked = group => $('[aria-checked="true"]', group);
  $$('.seg-stack[role="radiogroup"]').forEach(g => $$('[role="radio"]', g).forEach(b => b.addEventListener('click', () => { radio(g, b); g.dispatchEvent(new Event('change')); })));
  $$('.switch').forEach(sw => sw.addEventListener('click', e => { e.stopPropagation(); sw.setAttribute('aria-checked', String(sw.getAttribute('aria-checked') !== 'true')); sw.dispatchEvent(new Event('change')); }));
  $$('[data-toggle-row]').forEach(row => row.addEventListener('click', () => $('.switch', row).click()));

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
    catch (e) { throw Object.assign(new Error("We couldn't reach the club's server. Check the connection and try again."), { status: 0 }); }
    let j = {};
    try { j = await r.json(); } catch (e) {}
    if (r.status === 401) { showSignIn(); }
    if (!r.ok) throw Object.assign(new Error(j.error || 'Something went wrong. Please try again.'), { status: r.status, data: j });
    return j;
  };
  const fail = e => toast(e.message);

  /* ---------- Sheets ---------- */
  let lastFocus = null;
  const openSheet = (id, focusSel) => {
    lastFocus = document.activeElement;
    $('#toast').hidden = true;
    $('#' + id).hidden = false;
    const f = focusSel ? $(focusSel) : $('#' + id + ' button, #' + id + ' input');
    if (f) f.focus({ preventScroll: true });
  };
  let sheetGuard = null;  // set while a form saves as it goes; returns false to keep the panel open
  const closeSheets = () => {
    if (sheetGuard && sheetGuard() === false) return;
    sheetGuard = null;
    $$('.scrim').forEach(s => s.hidden = true);
    if (lastFocus && document.contains(lastFocus)) lastFocus.focus({ preventScroll: true });
  };
  // Ask before a risky change, in the app's own words and type. Resolves true or false.
  let askDone = null;
  const ask = (title, text, okLabel) => new Promise(resolve => {
    $('#ask-title').textContent = title; $('#ask-text').textContent = text; $('#ask-ok').textContent = okLabel;
    const back = document.activeElement;
    askDone = v => { $('#ask-scrim').hidden = true; askDone = null; if (back && document.contains(back)) back.focus({ preventScroll: true }); resolve(v); };
    $('#toast').hidden = true;
    $('#ask-scrim').hidden = false;
    $('#ask-no').focus({ preventScroll: true });
  });
  $('#ask-ok').addEventListener('click', () => askDone && askDone(true));
  $('#ask-no').addEventListener('click', () => askDone && askDone(false));
  $('#ask-scrim').addEventListener('click', e => { if (e.target.id === 'ask-scrim' && askDone) askDone(false); });
  $$('.scrim:not(#ask-scrim):not(#face-scrim)').forEach(s => s.addEventListener('click', e => { if (e.target === s) closeSheets(); }));
  $$('[data-close]').forEach(b => b.addEventListener('click', closeSheets));
  // The whole picture, opened from a round one (DESIGN.md D27). It sits above any open panel, such as a
  // member's record, and closing it goes back to that panel.
  let faceFrom = null;
  const closeFace = () => { $('#face-scrim').hidden = true; $('#face-img').removeAttribute('src'); if (faceFrom && document.contains(faceFrom)) faceFrom.focus({ preventScroll: true }); faceFrom = null; };
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-face]');
    if (!b) return;
    faceFrom = b;
    $('#face-img').src = `/api/portrait/${encodeURIComponent(b.dataset.face)}/l`;
    $('#face-img').alt = `Portrait of ${b.dataset.faceName}`;
    $('#face-title').textContent = b.dataset.faceName;
    $('#face-scrim').hidden = false;
    $('#face-close').focus({ preventScroll: true });
  });
  $('#face-close').addEventListener('click', closeFace);
  $('#face-scrim').addEventListener('click', e => { if (e.target.id === 'face-scrim') closeFace(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { if (!$('#face-scrim').hidden) closeFace(); else if (askDone) askDone(false); else closeSheets(); } });

  /* ---------- Dates and statuses (the server decides; this only words it) ---------- */
  const isoDate = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
  const fmtLong = s => isoDate(s).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
  const fmtShort = s => isoDate(s).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  let ME = null, DUES = '35.00';
  const money = v => '$' + Number(v).toFixed(2);
  const BADGE = {
    current: ['ok', 'Current'], soon: ['wait', 'Renewal due'], grace: ['stop', 'Grace period'], lapsed: ['stop', 'Lapsed'],
    lifetime: ['ok', 'Lifetime'], industry: ['ok', 'Industry'], none: ['muted', 'Not paid'], removed: ['muted', 'Off the roster']
  };
  const badge = m => { const [c, t] = BADGE[m.status] || BADGE.none; return `<span class="badge ${c}"><span class="led"></span>${t}</span>`; };
  // "Member through ..." needs an end date. The family of a Lifetime member is current with none
  // (DESIGN.md D25), and formatting the missing date broke the Members list and the door (2026-12-15).
  const throughText = m => m.term_end ? `Member through ${fmtLong(m.term_end)}`
    : m.household_leader ? `Part of ${m.household_leader.name}'s household, whose membership never expires` : 'Member';
  const statusLine = m => {
    switch (m.status) {
      case 'lifetime': return `Lifetime member since ${m.member_since}`;
      case 'industry': return m.member_since ? `Industry member since ${m.member_since}` : 'Industry member';
      case 'current': return throughText(m) + (m.welcomed === false ? '. New, not welcomed yet' : '');
      case 'soon': return `Renewal due ${fmtLong(m.term_end)}`;
      case 'grace': return `Ended ${fmtLong(m.term_end)}. Grace period until ${fmtLong(m.grace_end)}.`;
      case 'lapsed': return `Ended ${fmtLong(m.term_end)}`;
      case 'removed': return `Off the roster since ${fmtLong(m.removed_on)}. ${m.reason}.`;
      default: return 'No dues paid yet';
    }
  };

  /* ---------- Tabs and roles ---------- */
  const TABS = ['door', 'members', 'payments', 'newsletter', 'settings'];
  const ROLE_PREVIEW = {
    greeter: ['door', 'settings'], caller: ['door', 'settings'],
    treasurer: ['door', 'members', 'payments', 'settings'], all: TABS
  };
  let preview = 'all', current = 'door';
  // Welcome calls sit on the Welcome tab, below the door, for welcome callers and officers.
  const seesCalls = () => !!(ME && ME.can.welcome && (preview === 'all' || preview === 'caller'));
  const allowedTabs = () => {
    if (!ME) return [];
    const mine = TABS.filter(t => t === 'settings' || ME.can[t]);
    return mine.filter(t => ROLE_PREVIEW[preview].includes(t));
  };
  // At most five tabs fit at 360px with readable labels. Past five, the first four stay and a More
  // tab lists the rest. Needing it usually means one person holds too many roles.
  const TAB_NAMES = { door: 'Welcome', members: 'Membership', payments: 'Payments', newsletter: 'Newsletter', settings: 'Settings' };
  const barTabs = () => { const a = allowedTabs(); return a.length > 5 ? { bar: [...a.slice(0, 4), 'more'], extra: a.slice(4) } : { bar: a, extra: [] }; };
  const showTab = (name, focus) => {
    if (!ME) return showSignIn();
    if (name === 'welcome') name = 'door';  // the Welcome calls tab joined the door (owner, 2026-12-16)
    const allowed = allowedTabs(), { extra } = barTabs();
    if (!allowed.includes(name) && !(name === 'more' && extra.length)) name = allowed[0];
    if (name !== 'door') stopScan();
    current = name;
    $$('.view').forEach(v => v.hidden = v.id !== 'view-' + name);
    const lit = extra.includes(name) ? 'more' : name;
    $$('.tab').forEach(t => t.dataset.tab === lit ? t.setAttribute('aria-current', 'page') : t.removeAttribute('aria-current'));
    if (location.hash !== '#' + name) history.replaceState(null, '', '#' + name);
    render();
    toTop();
    if (focus) { const h = $('#view-' + name + ' h1'); h.setAttribute('tabindex', '-1'); h.focus({ preventScroll: true }); }
    wake();
  };
  const applyRoles = () => {
    const { bar, extra } = barTabs();
    $$('.tab').forEach(t => t.hidden = !bar.includes(t.dataset.tab));
    $('.tabbar').style.setProperty('--tabs', bar.length);
    $('#more-list').innerHTML = extra.map(t => `<li><button class="row-btn" type="button" data-goto="${t}"><div class="who"><b>${TAB_NAMES[t]}</b></div><svg aria-hidden="true"><use href="#i-arrow-r"/></svg></button></li>`).join('');
    $$('#role-choice [data-role]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.role === preview)));
    $('#calls-section').hidden = !seesCalls();
  };
  $$('.tab').forEach(t => t.addEventListener('click', () => showTab(t.dataset.tab, true)));
  $('#more-list').addEventListener('click', e => { const b = e.target.closest('[data-goto]'); if (b) showTab(b.dataset.goto, true); });
  window.addEventListener('hashchange', () => ME && showTab(location.hash.slice(1)));
  $('#role-choice').addEventListener('change', () => {
    preview = picked($('#role-choice')).dataset.role;
    applyRoles();
    const names = { greeter: 'a greeter', caller: 'a welcome caller', treasurer: 'the Treasurer', all: 'every screen your roles allow' };
    toast(`Showing what ${names[preview]} sees.`);
  });

  function showSignIn(noRole) {
    ME = null;
    try { localStorage.removeItem('azav-sc'); } catch (e) {}  // the logo's panel (switch.js)
    stopScan();
    document.body.classList.add('signed-out');
    $$('.view').forEach(v => v.hidden = v.id !== 'view-signin');
    $('#signin-actions').hidden = !!noRole;
    $('#norole-actions').hidden = !noRole;
    $('#signin-why').textContent = noRole
      ? "You're signed in, but your account doesn't have a Steering Committee role. Club officers give roles, so ask one if you need one. Everything about your own membership is in the Members app."
      : 'Sign in with the same email, or fingerprint or face, that you use in the Members app.';
  }
  $$('[data-signout]').forEach(b => b.addEventListener('click', async () => {
    try { await api('auth/signout', {}); } catch (e) {}
    showSignIn();
  }));

  /* ---------- Keep the screen on during door duty ---------- */
  let lock = null;
  const wake = async () => {
    try {
      if (current === 'door' && document.visibilityState === 'visible' && 'wakeLock' in navigator && !lock) {
        lock = await navigator.wakeLock.request('screen');
        lock.addEventListener('release', () => lock = null);
      } else if (current !== 'door' && lock) { lock.release(); }
    } catch (e) { lock = null; }
  };
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') wake(); else stopScan(); });
