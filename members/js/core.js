  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  // Each panel's content scrolls inside its card (DESIGN.md D23).
  $$('.sheet').forEach(sh => { const w = document.createElement('div'); w.className = 'sheet-scroll'; while (sh.firstChild) w.appendChild(sh.firstChild); sh.appendChild(w); });

  /* ---------- Theme: "Match my device" (phone, tablet or computer) by default, or a member's own choice ---------- */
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
  const applyRoom = () => {
    const room = pref === 'auto' ? deviceRoom() : pref;
    root.dataset.room = room;
    $('meta[name="theme-color"]').content = room === 'light' ? '#F6F2EB' : '#121417';
    $$('.display-choice [data-pref]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.pref === pref)));
  };
  // The Display card lives in My Profile. Visitors and signed-out members can't reach Profile,
  // so Join and Sign in carry a copy at the bottom (owner, 2026-12-11). All copies stay in step.
  $$('[data-display-slot]').forEach((slot, i) => {
    const c = $('#display-card').cloneNode(true);
    c.removeAttribute('id');
    c.querySelector('#display-title').id = 'display-title-' + i;
    c.querySelector('.display-choice').setAttribute('aria-labelledby', 'display-title-' + i);
    slot.replaceWith(c);
  });
  $$('.display-choice [data-pref]').forEach(b => b.addEventListener('click', () => {
    pref = b.dataset.pref;
    try { pref === 'auto' ? localStorage.removeItem('azav-display') : localStorage.setItem('azav-display', pref); } catch (e) {}
    applyRoom();
  }));
  darkQuery.addEventListener('change', applyRoom);
  const hostWatch = new MutationObserver(applyRoom);
  hostWatch.observe(root, { attributes: true, attributeFilter: ['data-theme'] });
  applyRoom();
  /* ---------- Install card: shown only when Chrome says this app can be installed ---------- */
  const standalone = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  const installedHere = () => { try { return localStorage.getItem(window.azavInstalledKey) === '1'; } catch (e) { return false; } };
  const showInstall = () => {
    const can = !!window.azavInstall && !standalone();
    // No offer from Chrome a few seconds after loading (Chrome holds it back after an uninstall,
    // or another browser): say where the browser's own Install is instead. iPhones have their own tip.
    const manual = !can && installWaited && !installAsked && !standalone() && !installedHere() && !/iPhone|iPad|iPod/.test(navigator.userAgent);
    document.querySelectorAll('[data-install-card]').forEach(c => {
      c.hidden = !can && !manual;
      c.querySelector('[data-install]').hidden = !can;
      const m = c.querySelector('[data-install-manual]');
      m.hidden = !manual;
      m.textContent = matchMedia('(pointer: coarse)').matches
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
  /* ---------- Image fallback ---------- */
  $$('.photo img').forEach(img => {
    const fail = () => img.parentElement.classList.add('noimg');
    if (img.complete && img.naturalWidth === 0) fail();
    img.addEventListener('error', fail);
  });

  /* ---------- Scrolling: the window on phones, the framed column on wider screens ---------- */
  const toTop = behavior => { const m = $('#main'); if (m.scrollHeight > m.clientHeight) m.scrollTo({ top: 0, behavior }); window.scrollTo({ top: 0, behavior }); };

  /* ---------- Toast ---------- */
  let toastTimer;
  // kind 'info' for anything that didn't work, so a failure never shows a check mark.
  const toast = (msg, kind) => {
    $('#toast-msg').textContent = msg;
    $('#toast use').setAttribute('href', kind === 'info' ? '#i-info' : '#i-check');
    $('#toast').hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => $('#toast').hidden = true, 2800);
    toastAt = Date.now();
  };
  let toastAt = 0;

  /* ---------- Tabs ---------- */
  const views = ['join', 'renew', 'members', 'meetings', 'profile', 'link', 'passkey', 'signin'];
  const needsSignIn = ['renew', 'members', 'meetings', 'profile'];
  const tabOf = { link: null, passkey: null };
  const auth = { signedIn: true, hasPasskey: false, after: 'renew' };
  // afterJoin: the Join tab's own "Welcome aboard" and "on its way" screens, shown just after paying.
  const showTab = (name, focus, afterJoin) => {
    // My Card became Meetings (owner, 2026-12-16). Old links and scanned card codes (/c/TOKEN) still say #card.
    if (name === 'card') name = 'meetings';
    if (!views.includes(name)) name = 'join';
    if (name === 'join' && auth.signedIn && !afterJoin) {
      // Signed in already (an old link, a bookmark): show their card, not a form to join again.
      name = 'meetings';
      toast(`You're signed in as ${ME.first}, so you're already in. Here's your club card.`);
    }
    if (needsSignIn.includes(name) && !auth.signedIn) { auth.after = name; name = 'signin'; }
    if (name === 'signin' && auth.signedIn) name = auth.after;
    if (name === 'signin') {
      // Say what signing in is for, so each tab doesn't look like the same screen (owner, 2026-12-11).
      const why = { renew: 'Sign in to renew your membership.', members: 'Sign in to see members near you.',
                    meetings: 'Sign in to show your club card and see club meetings.', profile: 'Sign in to see and change your profile.' }[auth.after];
      $('#signin-sub').textContent = (why || 'Welcome back.') + " There's no password to remember.";
      $('#signin-join').hidden = !why;
      orderSignIn();
    }
    if (name !== 'profile' && !$('#view-profile').hidden) leaveProfile();
    document.dispatchEvent(new CustomEvent('view', { detail: name }));
    views.forEach(v => $('#view-' + v).hidden = v !== name);
    const tab = name === 'signin' ? (tabOf[auth.after] === undefined ? auth.after : tabOf[auth.after]) : (tabOf[name] === undefined ? name : tabOf[name]);
    $$('.tab').forEach(t => t.dataset.tab === tab ? t.setAttribute('aria-current', 'page') : t.removeAttribute('aria-current'));
    if (location.hash !== '#' + name) history.replaceState(null, '', '#' + name);
    toTop();
    if (focus) $('#view-' + name + ' h1').setAttribute('tabindex', '-1'), $('#view-' + name + ' h1').focus({ preventScroll: true });
  };
  $$('.tab').forEach(t => t.addEventListener('click', () => showTab(t.dataset.tab, true)));
  $$('[data-goto]').forEach(b => b.addEventListener('click', () => showTab(b.dataset.goto, true)));
  // A message belongs to the screen it was shown on: moving on clears it, unless the move just made it.
  window.addEventListener('hashchange', () => { if (Date.now() - toastAt > 400) $('#toast').hidden = true; route(); });

  /* ---------- Switches ---------- */
  const setSwitch = (sw, on) => {
    sw.setAttribute('aria-checked', String(on));
    sw.dispatchEvent(new CustomEvent('switch', { detail: on }));
  };
  const flip = sw => setSwitch(sw, sw.getAttribute('aria-checked') !== 'true');
  $$('.switch').forEach(sw => sw.addEventListener('click', e => { e.stopPropagation(); flip(sw); }));
  $$('[data-toggle-row]').forEach(row => row.addEventListener('click', () => flip($('.switch', row))));

  /* ---------- Membership year (anniversary renewals) ----------
     "Today" is the server's date, so every screen agrees with the server. */
  let TODAY = new Date();  // replaced by the server's date at start-up
  const SOON_DAYS = 60, GRACE_DAYS = 60;
  const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
  const addYear = d => new Date(d.getFullYear() + 1, d.getMonth(), d.getDate());
  const daysFrom = d => Math.round((d - TODAY) / 864e5);
  const fmtLong = d => d.toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
  const fmtShort = d => d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const fmtMD = d => d.toLocaleDateString('en-US', { month: 'long', day: 'numeric' });
  // With the year: "a reminder in December" read as this December when it meant next year's (2026-12-12).
  const monthName = d => d.toLocaleDateString('en-US', { month: 'long', year: 'numeric' });
  const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
  const membership = { end: null, renewed: false, kind: 'none' };  // filled from /api/me
  const statusOf = () => {
    if (!membership.end) return 'lapsed';
    const d = daysFrom(membership.end);
    if (d > SOON_DAYS) return 'current';
    if (d >= 0) return 'soon';
    if (d >= -GRACE_DAYS) return 'grace';
    return 'lapsed';
  };
  // Renewing before the date, or within the grace period, keeps the member's date. After that, the new year starts today.
  // A calendar-year membership from the old spreadsheet starts its first anniversary year the day they pay.
  const newTerm = () => { const start = statusOf() === 'lapsed' || membership.calendar ? TODAY : membership.end; return [start, addYear(start)]; };

  /* ---------- Auto-renew notes ---------- */
  // Auto-renew isn't built yet (DESIGN.md D11), so the switch stays hidden and every payment is a single year.
  // Set AUTO_RENEW_READY to true when PayPal subscriptions work; the switch and its notes come back.
  const AUTO_RENEW_READY = false;
  // Dues come from the server (the DUES setting), never typed into the page.
  let duesAmount = '';  // set by refreshMe from the server's answer
  const dues = () => duesAmount ? `$${Number(duesAmount).toFixed(2)}` : '';
  const autoText = {
    join: {
      on: () => `<svg aria-hidden="true"><use href="#i-renew"/></svg><span><b>Auto-renew is on.</b> PayPal will charge ${dues()} once a year, and we'll email you 2 weeks before. You can turn it off anytime.</span>`,
      off: () => `<svg aria-hidden="true"><use href="#i-mail"/></svg><span>This is a one-time payment for one year. About a month before your year ends, we'll email you a reminder to renew.</span>`
    },
    renew: {
      on: () => `<svg aria-hidden="true"><use href="#i-renew"/></svg><span><b>Auto-renew is on.</b> PayPal will charge ${dues()} each <span class="num">${fmtMD(newTerm()[1])}</span>, and we'll email you 2 weeks before. You can turn it off anytime.</span>`,
      off: () => `<svg aria-hidden="true"><use href="#i-mail"/></svg><span>This is a one-time payment for one year. We'll email you a reminder in ${monthName(addDays(newTerm()[1], -30))} to renew.</span>`
    }
  };
  $$('[data-auto-ready]').forEach(el => { el.hidden = !AUTO_RENEW_READY; });
  const autoState = { join: AUTO_RENEW_READY, renew: AUTO_RENEW_READY };
  const repaintAuto = {};
  $$('[data-autorenew]').forEach(sw => {
    const k = sw.dataset.autorenew;
    const note = $(`[data-autorenew-note="${k}"]`);
    const paint = on => { on = on && AUTO_RENEW_READY; autoState[k] = on; const t = autoText[k][on ? 'on' : 'off']; note.innerHTML = typeof t === 'function' ? t() : t; note.classList.toggle('on', on); };
    repaintAuto[k] = () => paint(autoState[k]);
    sw.addEventListener('switch', e => paint(e.detail));
    paint(AUTO_RENEW_READY);
  });

  /* ---------- Interest pills ---------- */
  const INTERESTS = ['DIY Audio', 'Vintage Gear', 'Vinyl Collecting', 'CD/SACD Collecting', 'Lossless Streaming', 'Room Acoustics & DSP', 'Home Cinema / Atmos', 'Headphones', 'Tube Amplification', 'Live Music'];
  const pillSel = {
    join: new Set(),
    profile: new Set(),
    finder: new Set(),
    days: new Set(),
    times: new Set()
  };
  const DAYS = ['Weekdays', 'Weekends'];
  const TIMES = ['Mornings', 'Afternoons', 'Evenings'];
  const pillHooks = {};
  const renderPills = (key, options = INTERESTS) => {
    const wrap = $(`[data-pills="${key}"]`);
    wrap.innerHTML = '';
    options.forEach(name => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'pill';
      b.setAttribute('aria-pressed', String(pillSel[key].has(name)));
      b.innerHTML = `<span class="tick" aria-hidden="true"><svg><use href="#i-check"/></svg></span>${name.replace('&', '&amp;')}`;
      b.addEventListener('click', () => {
        pillSel[key].has(name) ? pillSel[key].delete(name) : pillSel[key].add(name);
        b.setAttribute('aria-pressed', String(pillSel[key].has(name)));
        countPills(key);
        if (['profile', 'days', 'times'].includes(key)) markDirty();
        if (pillHooks[key]) pillHooks[key]();
      });
      wrap.appendChild(b);
    });
    countPills(key);
  };
  const countPills = key => {
    const n = pillSel[key].size;
    const out = $(`[data-pill-count="${key}"]`);
    if (!out) return;
    out.textContent = n ? `${n} selected` : 'None selected yet. That\'s fine too.';
  };

  /* ---------- Season selectors ---------- */
  const primaryTag = s => ({ 'Summer Away': 'Winter home in Arizona', 'Winter Away': 'Summer home in Arizona' })[s] || 'Home in Arizona';
  const seasonTag = s => ({ 'Summer Away': 'Summer address', 'Winter Away': 'Winter address', 'Occasional': 'Second address' })[s] || 'Second address';
  const wireSeason = (group, onPick) => {
    $$('.seg-option', group).forEach(opt => opt.addEventListener('click', () => {
      $$('.seg-option', group).forEach(o => o.setAttribute('aria-checked', String(o === opt)));
      onPick(opt.dataset.season);
    }));
  };
