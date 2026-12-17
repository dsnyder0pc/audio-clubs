

  const listAnd = arr => arr.length < 2 ? arr.join('') : `${arr.slice(0, -1).join(', ')} and ${arr.at(-1)}`;
  // Email and phone as links only where they work, as in the Members app (DESIGN.md D34): a Call link
  // on a computer opens a "Pick an app" box that goes nowhere, and most tablets can't call.
  const telLink = ph => DEVICE === 'phone' ? `<a class="plain num" href="tel:${esc(ph.replace(/[^0-9+]/g, ''))}">${esc(ph)}</a>` : `<span class="num copyable">${esc(ph)}</span>`;
  const mailLink = em => DEVICE !== 'computer' ? `<a class="plain" href="mailto:${esc(em)}">${esc(em)}</a>` : `<span class="copyable">${esc(em)}</span>`;

  /* ---------- Small helpers ---------- */
  const toTop = () => { const m = $('#main'), behavior = calm() ? 'auto' : 'smooth'; if (m.scrollHeight > m.clientHeight) m.scrollTo({ top: 0, behavior }); window.scrollTo({ top: 0, behavior }); };
  let toastTimer;
  // Opened from the installed Members app's Profile button (it adds ?from=members-app). Remembered for this tab.
  try {
    if (new URLSearchParams(location.search).get('from') === 'members-app') {
      sessionStorage.setItem('azav-from-members-app', '1');
      // Take it out of the address, so "Open in Chrome" opens plain /sc/ and Chrome's tab doesn't think it's in the app.
      history.replaceState(null, '', location.pathname + location.hash);
    }
    fromMembersApp = sessionStorage.getItem('azav-from-members-app') === '1';
  } catch (e) {}
  showInstall();  // now that this app knows whether it came from the Members app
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
  const onSignedOut = () => showSignIn();  // used by api() in common/app.js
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
