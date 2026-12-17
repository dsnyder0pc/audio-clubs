  /* =====================================================================
     LIVE: the club's server. Sign-in, payments and my record come from /api.
     ===================================================================== */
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
    if (!r.ok) throw Object.assign(new Error(j.error || 'Something went wrong. Please try again.'), { status: r.status, data: j });
    return j;
  };
  const isoDate = s => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d); };
  let ME = null, SITE = {};
  /* Club meetings on the Meetings tab, and the Zoom call (DESIGN.md D37). The server sends the Zoom link only
     to welcomed members in good standing: someone lets people in by sight, so a newcomer the club
     hasn't met yet would be left in the waiting room. */
  const paintMeetings = () => {
    const when = SITE.zoom_chat || '', url = SITE.zoom_chat_url || '';
    $$('[data-zoom-chat]').forEach(el => { el.textContent = when ? `Members also meet on Zoom. ${when}.` : ''; el.hidden = !when; });
    const w = $('[data-zoom-welcome]');
    if (w) { w.hidden = !when; w.querySelector('p').textContent = `${when}. Once the club has welcomed you, you'll find the link on the Meetings tab.`; }
    $('#meet-next').hidden = !SITE.next_meeting;
    $('#meet-zoom').hidden = !when;
    $('#meet-zoom-when').textContent = when ? when + '.' : '';
    const b = $('#meet-zoom-btn'), note = $('#meet-zoom-note');
    b.hidden = !url;
    if (url) b.href = url; else b.removeAttribute('href');
    const st = ME && ME.membership ? ME.membership.status : '';
    note.hidden = !!url || !when;
    note.innerHTML = !ME ? 'Members find the link here once they sign in.'
      : !['current', 'soon', 'grace', 'lifetime', 'industry'].includes(st) ? '<a href="#renew">Renew your membership</a> to join the Zoom call.'
      : 'Once the club has welcomed you, the link appears here. A club member lets people in, and by then they will know you.';
    $('#meet-card').hidden = !SITE.next_meeting && !when;
  };
  const NEXT = new URLSearchParams(location.search).get('next');  // e.g. /sc/ after signing in for the SC app

  const applyMe = () => {
    const p = ME;
    auth.signedIn = !!p;
    // The logo's panel (switch.js) offers the Steering Committee app only to someone with a role.
    try { p && (p.roles || []).length ? localStorage.setItem('azav-sc', '1') : localStorage.removeItem('azav-sc'); } catch (e) {}
    $('.tab[data-tab="join"]').hidden = !!p;  // a signed-in member has nothing to join
    // The next meeting is a server setting (NEXT_MEETING), never made up in the page.
    $$('[data-next-meeting]').forEach(el => { el.textContent = SITE.next_meeting || (el.tagName === 'P' ? '' : 'Every monthly gathering is open to you.'); if (el.tagName === 'P') el.hidden = !SITE.next_meeting; });
    paintMeetings();
    $('[data-ask-club]').innerHTML = SITE.club_email
      ? `<span>Questions? <a href="mailto:${esc(SITE.club_email)}">Email the club</a>.</span>` : 'Questions? Any club officer can help.';
    if (!p) { CARD_CODE = ''; return; }
    const m = p.membership;
    membership.kind = m.status;
    membership.welcomed = m.welcomed;
    membership.end = m.term_end ? isoDate(m.term_end) : null;
    membership.calendar = !!m.calendar_term;
    membership.leader = m.household_leader || null;  // a household member: their membership comes with this person's
    membership.auto = !!p.auto_renew;
    membership.renewed = false;
    profile.contact = { name: p.name, nickname: p.nickname, email: p.email, phone: p.phone };
    profile.addresses = (p.addresses || []).map((a, i) => ({ ...a, icon: i ? 'i-pine' : 'i-home', tag: i ? seasonTag(a.season) : 'Home in Arizona' }));
    pillSel.profile = new Set(p.interests || []);
    note.value = p.system_note || '';
    const sh = p.sharing || {};
    setSwitch($('#s-email'), !!sh.email); setSwitch($('#s-phone'), !!sh.phone); setSwitch($('#s-texts'), !!p.texts);
    pillSel.days = new Set(sh.days || []);
    pillSel.times = new Set(sh.times || []);
    showNames();
    $$('[data-me-since]').forEach(el => el.textContent = m.member_since || TODAY.getFullYear());
    $$('[data-me-sinceline]').forEach(el => el.textContent = `A member since ${m.member_since || TODAY.getFullYear()}`);
    $('[data-since-label]').textContent = 'Member since';
    // Names, and the card scanner that shows them, are for welcomed members only (CLAUDE.md privacy rules, D19).
    const approved = ['current', 'soon', 'grace', 'lifetime', 'industry'].includes(m.status) && m.welcomed !== false;
    $('#met-card').hidden = !approved;
    if (approved) paintMetIntro();
    $('[data-share-who]').textContent = m.status === 'lapsed'
      ? `While your membership has lapsed, other members don't see you. Once you renew, they see your name${p.portrait ? ' and portrait' : ''}, the interests you picked above, and a rounded drive time such as \"under 25 minutes.\" Your address is never shown to anyone outside the Steering Committee.`
      : `Other members always see your name${p.portrait ? ' and portrait' : ''}, the interests you picked above, and a rounded drive time such as "under 25 minutes." Your address is never shown to anyone outside the Steering Committee.`;
    $('#profile-title').textContent = `Hello, ${p.first}`;
    CARD_CODE = p.card_url;
    const sc = (p.roles || []).length > 0;
    $('#sc-card').hidden = !sc;
    // From inside the installed Members app, /sc/ opens in the app's own window, which can't install
    // another app. Tell the SC app, so its Install card can say how to get to Chrome (owner, 2026-12-11).
    $('#sc-open').href = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true ? '/sc/?from=members-app' : '/sc/';
    renderPills('profile'); renderPills('days', DAYS); renderPills('times', TIMES);
    dirty = false; $('#p-note-save').hidden = true;
    renderContact(); renderAddresses(); renderHousehold(); renderPicture(); countNote(); renderSharePreview(); renderStatus(); renderSecurity();
  };
  const showNames = () => {
    const p = ME;
    const full = p.nickname ? `${p.name.split(' ')[0]} “${p.nickname}” ${p.name.split(' ').slice(1).join(' ')}` : p.name;
    $$('[data-me-fullname]').forEach(el => el.textContent = full);
    $$('[data-me-cardname]').forEach(el => el.textContent = `${p.first} ${p.name.split(' ').slice(1).join(' ')}`);
    $('#profile-title').textContent = `Hello, ${p.first}`;
  };
  // Back to the app after a while (an installed app can stay open for days): if the membership or
  // the Zoom link changed meanwhile, such as a welcome call or a renewal at the door, show it now.
  let meAt = Date.now();
  document.addEventListener('visibilitychange', async () => {
    if (document.visibilityState !== 'visible' || !ME || Date.now() - meAt < 5 * 60e3) return;
    meAt = Date.now();
    try {
      const r = await api('me');
      if (!r.person || r.person.id !== ME.id) return;
      if (JSON.stringify(r.person.membership) + r.zoom_chat_url !== JSON.stringify(ME.membership) + (SITE.zoom_chat_url || '')) await refreshMe();
    } catch (e) { /* offline: try again next time */ }
  });
  const refreshMe = async () => {
    meAt = Date.now();
    const r = await api('me');
    SITE = r; TODAY = isoDate(r.today); ME = r.person;
    duesAmount = r.dues || '';
    $$('[data-dues]').forEach(el => { el.textContent = dues(); });
    applyMe();
    Object.values(repaintAuto).forEach(f => f());
    return r;
  };

  /* ---------- Paying: PayPal (sandbox or live), or the pretend sheet ---------- */
  const joinData = () => {
    const addrs = [{ line1: $('#j-a1').value, line2: $('#j-a2').value, city: $('#j-city').value, state: $('#j-state').value, zip: $('#j-zip').value }];
    if (isOn('#j-snow')) addrs.push({ season: $('[data-season-group="j"] [aria-checked="true"]').dataset.season, line1: $('#j-b1').value, line2: $('#j-b2').value, city: $('#j-bcity').value, state: $('#j-bstate').value, zip: $('#j-bzip').value });
    return { name: $('#j-name').value, nickname: $('#j-nick').value, email: $('#j-email').value, phone: $('#j-phone').value,
             addresses: addrs, interests: [...pillSel.join], auto_renew: autoState.join };
  };
  const startPay = async (ctx, btn) => {
    btn.disabled = true;
    try {
      const r = ctx === 'join' ? await api('join', joinData()) : await api('renew', { auto_renew: autoState.renew });
      if (r.redirect) {  // to PayPal; it comes back to /api/pay/return
        if (ctx === 'join') saveDraft();
        location.href = r.redirect; return;
      }
      openPP(ctx, r.checkout);
    } catch (e) { payError(ctx, e); }
    finally { btn.disabled = false; }
  };
  const payError = (ctx, e) => {
    if (ctx === 'join' && e.data && e.data.exists) {
      goStep(2);
      $('#j-email').setAttribute('aria-invalid', 'true'); $('#j-email-taken').hidden = false; $('#j-email').focus();
    } else if (e.status === 401) { auth.after = ctx; showTab('signin', true); }
    else toast(e.message);
  };

  /* ---------- PayPal's own buttons on our page: a PayPal account, or a card with no account ----------
     Loaded only when someone reaches a payment step. Our server creates and captures every order, so
     the amount can't be changed here. If PayPal's script doesn't load, the button that goes to PayPal's
     site stays as the way to pay. */
  let ppSdk = null;
  const loadPayPal = () => ppSdk || (ppSdk = new Promise((resolve, reject) => {
    const el = document.createElement('script');
    el.src = 'https://www.paypal.com/sdk/js?client-id=' + encodeURIComponent(SITE.paypal_client_id)
      + '&currency=USD&intent=capture&components=buttons&enable-funding=card&disable-funding=paylater,venmo,credit';
    el.onload = () => window.paypal ? resolve(window.paypal) : reject(new Error('PayPal did not load'));
    el.onerror = () => reject(new Error('PayPal did not load'));
    setTimeout(() => reject(new Error('PayPal is slow to load')), 15000);
    document.head.appendChild(el);
  }));
  const ppDrawn = {}, ppQuiet = new Set();
  const showPayButtons = async ctx => {
    if (!SITE.paypal_client_id || SITE.paypal === 'pretend' || ppDrawn[ctx]) return;
    ppDrawn[ctx] = true;
    let pp;
    try { pp = await loadPayPal(); } catch (e) { ppDrawn[ctx] = false; return; }
    const panel = $(`[data-pp-panel="${ctx}"]`);
    let checkout = null;
    const opts = source => ({
      fundingSource: source,
      style: { layout: 'vertical', shape: 'rect', height: 54, color: source === pp.FUNDING.CARD ? 'black' : 'gold', label: 'pay' },
      createOrder: async () => {
        try {
          const how = source === pp.FUNDING.CARD ? 'card' : 'paypal';  // a card can't auto-renew (DESIGN.md D11)
          const r = ctx === 'join' ? await api('join', { ...joinData(), buttons: true, source: how })
                                   : await api('renew', { auto_renew: autoState.renew, buttons: true, source: how });
          checkout = r.checkout;
          if (ctx === 'join') saveDraft();
          return r.order_id;
        } catch (e) { ppQuiet.add(ctx); payError(ctx, e); throw e; }
      },
      onApprove: async data => {
        try {
          const r = await api('pay/capture', { checkout, order_id: data.orderID });
          await refreshMe();
          location.hash = r.next;  // join-done, renew-done, join-pending, renew-pending or pay-problem
        } catch (e) { toast(e.message); }
      },
      onCancel: () => toast('Payment cancelled. Nothing was charged.'),
      onError: () => { if (!ppQuiet.delete(ctx)) toast("PayPal couldn't finish that. Please try again, or ask any club officer for help."); }
    });
    panel.hidden = false;  // PayPal sizes its buttons to the space they're drawn in
    let drawn = 0;
    for (const source of [pp.FUNDING.PAYPAL, pp.FUNDING.CARD]) {
      const b = pp.Buttons(opts(source));
      if (!b.isEligible()) continue;
      const slot = document.createElement('div');
      panel.appendChild(slot);
      try { await b.render(slot); drawn++; } catch (e) { slot.remove(); }
    }
    if (!drawn) { panel.hidden = true; return; }
    $(`[data-paypal="${ctx}"]`).hidden = true;
    $(`[data-secure-note="${ctx}"]`).innerHTML = '<svg aria-hidden="true"><use href="#i-lock"/></svg>Pay with your PayPal account, or with a debit or credit card. No PayPal account needed for a card. Card details go to PayPal, never to the club.';
  };
  // Only when there's something to pay: PayPal's buttons can't size themselves inside a hidden section.
  document.addEventListener('view', e => { if (e.detail === 'renew' && auth.signedIn && !$('#renew-pay').hidden) showPayButtons('renew'); });
  /* A join form survives the trip to PayPal: if the member comes back without paying, it's filled in again.
     Kept only in this browser tab (sessionStorage), for two hours, and cleared once they've paid. */
  const DRAFT = 'azav-join-draft';
  const saveDraft = () => { try { sessionStorage.setItem(DRAFT, JSON.stringify({ at: Date.now(), d: joinData() })); } catch (e) {} };
  const clearDraft = () => { try { sessionStorage.removeItem(DRAFT); } catch (e) {} };
  const restoreDraft = () => {
    let saved = null;
    try { saved = JSON.parse(sessionStorage.getItem(DRAFT) || 'null'); } catch (e) {}
    if (!saved || Date.now() - saved.at > 2 * 3600e3) { clearDraft(); return false; }
    const d = saved.d, [home, away] = d.addresses || [];
    const put = (id, v) => { $(id).value = v || ''; };
    put('#j-name', d.name); put('#j-nick', d.nickname); put('#j-email', d.email); put('#j-phone', d.phone);
    if (home) { put('#j-a1', home.line1); put('#j-a2', home.line2); put('#j-city', home.city); put('#j-state', home.state); put('#j-zip', home.zip); }
    if (away) {
      setSwitch($('#j-snow'), true);
      const seg = $(`[data-season-group="j"] [data-season="${CSS.escape(away.season || '')}"]`);
      if (seg) seg.click();
      put('#j-b1', away.line1); put('#j-b2', away.line2); put('#j-bcity', away.city); put('#j-bstate', away.state); put('#j-bzip', away.zip);
    }
    pillSel.join = new Set(d.interests || []);
    renderPills('join');
    setSwitch($('[data-autorenew="join"]'), d.auto_renew !== false);
    return true;
  };
  const paid = async ctx => {
    await refreshMe();
    if (ctx === 'join') {
      showTab('join', false, true);
      showJoinDone();
    } else {
      membership.renewed = !['lifetime', 'industry'].includes(membership.kind);
      renderStatus();
      showTab('renew', true);
      toast(`Thanks, ${ME.first}. You're current through ${fmtShort(membership.end)}.`);
    }
  };
  const showJoinDone = () => {
    if (!ME) { goStep(1); return; }
    $('[data-join-first]').textContent = ME.first;
    $('[data-join-email]').textContent = ME.email;
    $('[data-join-today]').textContent = `Today, ${fmtShort(TODAY)}`;
    $$('[data-welcome-step]').forEach(el => el.hidden = ME.membership.welcomed !== false);
    if (membership.end) $('[data-join-end]').textContent = fmtLong(membership.end);
    pillSel.join = new Set(ME.interests);
    $('#join-passkey').hidden = !canBio || hasPasskeyHere();
    loadCounts();
    goStep(4);
  };
  const loadCounts = async () => {
    try { const r = await api('interest-counts'); NEARBY_BY_INTEREST = r.counts; NEARBY_TOTAL = r.total; renderCounts(); } catch (e) {}
  };
