  /* ---------- Fingerprint or face (passkeys) ---------- */
  const canPasskey = !!(window.PublicKeyCredential && navigator.credentials && window.isSecureContext);
  // canBio: the device itself has a fingerprint reader, face unlock or the like (a "platform
  // authenticator"). A desktop with neither, like Firefox on a Linux tower, says no, so the app
  // doesn't offer something that can't work there (owner, 2026-12-12). A device that has used it
  // before (passkeyRemembered) still sees the sign-in button.
  let canBio = false;
  const bioReady = (canPasskey && PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable
    ? PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable().catch(() => false)
    : Promise.resolve(false)).then(v => { canBio = !!v; return canBio; });
  const b64u = {
    dec: s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4)), c => c.charCodeAt(0)).buffer,
    enc: buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  };
  const PK_KEY = 'azav-passkey';  // which of my passkeys lives on this phone
  const hasPasskeyHere = () => {
    let id = null; try { id = localStorage.getItem(PK_KEY); } catch (e) {}
    // 'here': the phone said it already holds one of this member's passkeys, but not which (its
    // storage was cleared). The next fingerprint or face sign-in stores the real one.
    if (id === 'here') return !!(ME && ME.passkeys.length);
    return !!(ME && id && ME.passkeys.some(k => k.credential === id));
  };
  // Signed out, the server's list isn't known: this device has signed in with fingerprint or face before
  // (or set it up) if it remembers one. Sign out keeps it; only Remove in Profile clears it.
  const passkeyRemembered = () => { try { return !!localStorage.getItem(PK_KEY); } catch (e) { return false; } };
  const deviceName = () => {
    const u = navigator.userAgent;
    return /iPhone/.test(u) ? 'iPhone' : /iPad/.test(u) ? 'iPad' : /Android/.test(u) ? 'Android phone' : /Mac/.test(u) ? 'Mac' : /Windows/.test(u) ? 'Windows computer' : 'This device';
  };
  const passkeyError = e => e && e.name === 'NotAllowedError'
    ? 'That was cancelled. You can try again, or use an emailed code.'
    : e && e.name === 'InvalidStateError' ? `This ${DEVICE} already has fingerprint or face sign-in for the club.`
    : (e && e.message) || `Fingerprint or face sign-in didn't work on this ${DEVICE}.`;
  const setUpPasskey = async then => {
    try {
      const o = await api('passkey/register/options', {});
      const cred = await navigator.credentials.create({ publicKey: {
        ...o, challenge: b64u.dec(o.challenge), user: { ...o.user, id: b64u.dec(o.user.id) },
        excludeCredentials: (o.excludeCredentials || []).map(c => ({ ...c, id: b64u.dec(c.id) }))
      } });
      const r = cred.response;
      const res = await api('passkey/register/verify', { device: deviceName(), credential: {
        id: cred.id, rawId: b64u.enc(cred.rawId), type: cred.type, authenticatorAttachment: cred.authenticatorAttachment,
        clientExtensionResults: cred.getClientExtensionResults(),
        response: { clientDataJSON: b64u.enc(r.clientDataJSON), attestationObject: b64u.enc(r.attestationObject), transports: r.getTransports ? r.getTransports() : [] }
      } });
      try { localStorage.setItem(PK_KEY, res.credential); } catch (e) {}
      await refreshMe();
      $('#join-passkey').hidden = true;
      toast('All set. Next time, sign in with your fingerprint or face.');
      if (then) then();
    } catch (e) {
      if (e && e.name === 'InvalidStateError') {
        // The phone already holds a passkey the club knows about (we listed them all as excluded).
        // It's set up; remember that here so the app stops offering it (owner, 2026-12-11).
        try { localStorage.setItem(PK_KEY, 'here'); } catch (err) {}
        $('#join-passkey').hidden = true;
        renderSecurity();
        toast(`This ${DEVICE} already has fingerprint or face sign-in for the club, so you're all set.`);
        if (then) then();
        return;
      }
      toast(passkeyError(e), 'info');
    }
  };
  const passkeySignIn = async () => {
    if (!canPasskey) { toast("This browser can't use fingerprint or face sign-in. Use an emailed code instead.", 'info'); return; }
    bioError('');
    try {
      const o = await api('passkey/login/options', {});
      const cred = await navigator.credentials.get({ publicKey: {
        ...o, challenge: b64u.dec(o.challenge), allowCredentials: (o.allowCredentials || []).map(c => ({ ...c, id: b64u.dec(c.id) }))
      } });
      const r = cred.response;
      await api('passkey/login/verify', { credential: {
        id: cred.id, rawId: b64u.enc(cred.rawId), type: cred.type, authenticatorAttachment: cred.authenticatorAttachment,
        clientExtensionResults: cred.getClientExtensionResults(),
        response: { clientDataJSON: b64u.enc(r.clientDataJSON), authenticatorData: b64u.enc(r.authenticatorData),
                    signature: b64u.enc(r.signature), userHandle: r.userHandle ? b64u.enc(r.userHandle) : null }
      } });
      try { localStorage.setItem(PK_KEY, cred.id); } catch (e) {}
      await afterSignIn(auth.after, true);
    } catch (e) {
      // Cancelled looks the same as "this device doesn't have it" (never set up here, or removed in
      // Google Passwords or iCloud Keychain). Said on the screen, not in a toast that vanishes before it's read.
      bioError(e && e.name === 'NotAllowedError'
        ? (passkeyRemembered()
          ? `That didn't work. Try again, or use an emailed code. If fingerprint or face was removed from this ${DEVICE}, sign in with a code, remove it under Phones and computers in Profile, and set it up again.`
          : `Fingerprint or face isn't set up for the club on this ${DEVICE} yet. Use an emailed code instead. Once you're signed in, the app offers to set it up.`)
        : passkeyError(e));
    }
  };

  /* ---------- After any sign-in ---------- */
  // A code or link from an inbox two people share: they say who they are (DESIGN.md D25).
  // Resolves to the sign-in reply, or null if the choice timed out (back to Sign in).
  const whoPick = r => new Promise(resolve => {
    const scrim = $('#who-scrim'), err = $('#who-err');
    err.hidden = true;
    $('#who-list').innerHTML = r.pick.map(x => `<button class="btn btn-secondary" type="button" data-who="${x.id}">I'm ${esc(x.name)}</button>`).join('');
    scrim.hidden = false;
    $('#who-list button').focus();
    $('#who-list').onclick = async e => {
      const b = e.target.closest('[data-who]');
      if (!b) return;
      $$('#who-list button').forEach(x => x.disabled = true);
      try {
        const done = await api('auth/pick', { id: Number(b.dataset.who) });
        scrim.hidden = true; resolve(done);
      } catch (ex) {
        $$('#who-list button').forEach(x => x.disabled = false);
        err.textContent = ex.message; err.hidden = false;
        if (ex.data && ex.data.expired) setTimeout(() => { scrim.hidden = true; renderEmailCard(null); showTab('signin', true); resolve(null); }, 4000);
      }
    };
  });
  const afterSignIn = async (next, viaPasskey) => {
    renderEmailCard(null);
    $('#si-paid').hidden = true;
    await refreshMe();
    const target = next === 'sc' ? 'sc' : (next && views.includes(next) ? next : (auth.after || 'profile'));
    const go = () => {
      if (target === 'sc' || NEXT === '/sc/') { location.href = '/sc/'; return; }
      showTab(target, true);
      toast(`You're signed in, ${ME.first}.`);
    };
    await bioReady;
    if (!viaPasskey && canBio && !hasPasskeyHere()) { passkeyThen = go; showTab('passkey', true); }
    else go();
  };
  let passkeyThen = null;
  $('#passkey-yes').addEventListener('click', () => setUpPasskey(() => passkeyThen ? passkeyThen() : showTab('profile', true)));
  $('#passkey-no').addEventListener('click', () => passkeyThen ? passkeyThen() : showTab('profile', true));
  $$('[data-passkey-setup]').forEach(b => b.addEventListener('click', () => setUpPasskey()));
  const bioError = msg => { const n = $('#signin-bio-err'); n.querySelector('span').textContent = msg; n.hidden = !msg; };
  // Fingerprint first where it's been set up on this device; otherwise the emailed code first.
  function orderSignIn() {
    const here = passkeyRemembered(), wrap = $('#signin-bio-wrap'), or = $('#signin-or'), card = $('#email-link-card');
    const btn = $('#signin-bio');
    // No reader and never used here: no fingerprint button at all, only the emailed code.
    const show = canPasskey && (canBio || here);
    wrap.hidden = or.hidden = !show;
    btn.classList.toggle('btn-primary', here); btn.classList.toggle('btn-secondary', !here);
    $('#signin-bio-note').hidden = here;
    bioError('');
    if (here) { card.before(wrap); wrap.after(or); } else { wrap.before(card); card.after(or); }
  }
  $('#signin-bio').addEventListener('click', passkeySignIn);
  $('#signin-bio').hidden = !canPasskey;
  bioReady.then(() => { orderSignIn(); if (ME) renderSecurity(); if (ME && $('#join-passkey')) $('#join-passkey').hidden = !canBio || hasPasskeyHere(); });

  /* ---------- Email: a 6-digit code (the main way in) and a link ---------- */
  // The two email buttons stay greyed out until the box holds something that looks like an address (owner, 2026-12-11).
  const looksLikeEmail = v => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(v).trim());
  let sentTo = null, haveCode = false;  // haveCode: typing a code from an email already received (welcome, officer)
  const renderEmailCard = (to = sentTo, error = '', have = false) => {
    sentTo = to; haveCode = have;
    const el = $('#email-link-card');
    if (!to) {
      el.innerHTML = `
        <div class="section-title"><h3>Email me a sign-in code</h3><p class="muted">For a new ${DEVICE}, or if fingerprint or face isn't set up yet.</p></div>
        <div class="field"><label for="si-email">Email address</label><input class="input" id="si-email" type="email" inputmode="email" autocomplete="email" value="${esc((ME && ME.email) || '')}"></div>
        <p class="error" id="si-email-err" ${error ? '' : 'hidden'}>${esc(error || 'Please enter the email address the club has for you.')}</p>
        <button class="btn btn-primary" type="button" data-si="send" ${looksLikeEmail((ME && ME.email) || '') ? '' : 'disabled'}><svg aria-hidden="true"><use href="#i-mail"/></svg>Email me a code</button>
        <button class="btn btn-secondary" type="button" data-si="have" ${looksLikeEmail((ME && ME.email) || '') ? '' : 'disabled'}>I already have a code</button>
        <p class="muted">Your welcome email, and any email from a club officer, has a code in it. Enter your email address above, then ${TAP.toLowerCase()} <b>I already have a code</b>.</p>`;
    } else {
      el.innerHTML = `
        <div class="section-title"><h3>${have ? 'Type your code' : 'Check your email'}</h3></div>
        <p>${have ? `Type the 6-digit code from the club's email to <b class="num">${esc(to)}</b>.`
                  : `We sent a 6-digit code to <b class="num">${esc(to)}</b>. Type it here. It works once, for 30 minutes.`}</p>
        <div class="field"><label for="si-code">Sign-in code</label><input class="input num" id="si-code" inputmode="numeric" autocomplete="one-time-code" maxlength="7" style="font-size:26px;letter-spacing:.2em" aria-describedby="si-code-err"></div>
        <p class="error" id="si-code-err" ${error ? '' : 'hidden'}>${esc(error)}</p>
        <div class="btn-row">
          <button class="btn btn-primary" type="button" data-si="code">Sign in</button>
        </div>
        <p class="muted">The email also has a link. Tapping it works too, but on an iPhone it may open Safari instead of the club app, so the code is easier.</p>
        <p class="muted">Can't find it? Look in your spam or junk folder. It comes from the Arizona Audio/Video Club.</p>
        <div class="btn-row">
          <button class="btn btn-secondary" type="button" data-si="again">${have ? 'Email me a new code' : 'Send a new code'}</button>
          <button class="btn btn-secondary" type="button" data-si="other">Use a different email</button>
        </div>`;
    }
  };
  const sendCode = async email => {
    try {
      await api('auth/email', { email, next: auth.after });
      renderEmailCard(email);
      $('#si-code').focus();
    } catch (e) {
      if (sentTo) { toast(e.message, 'info'); } else renderEmailCard(null, e.message);
    }
  };
  const syncEmailButtons = () => {
    const box = $('#si-email'); if (!box) return;
    const ok = looksLikeEmail(box.value);
    $$('#email-link-card [data-si="send"], #email-link-card [data-si="have"]').forEach(b => { b.disabled = !ok; });
    if (ok) { $('#si-email-err').hidden = true; box.removeAttribute('aria-invalid'); }
  };
  $('#email-link-card').addEventListener('input', e => { if (e.target.id === 'si-email') syncEmailButtons(); });
  $('#email-link-card').addEventListener('click', async e => {
    const act = e.target.closest('[data-si]')?.dataset.si;
    if (!act) return;
    if (act === 'send' || act === 'have') {
      const v = $('#si-email').value.trim();
      const ok = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v);
      $('#si-email').setAttribute('aria-invalid', String(!ok)); $('#si-email-err').hidden = ok;
      if (!ok) { $('#si-email').focus(); return; }
      if (act === 'have') { renderEmailCard(v, '', true); $('#si-code').focus(); return; }
      e.target.closest('button').disabled = true;
      await sendCode(v);
    }
    if (act === 'code') {
      const code = $('#si-code').value.replace(/\D/g, '');
      let r;
      try { r = await api('auth/code', { email: sentTo, code }); }
      catch (err) {
        const box = $('#si-code-err'); box.textContent = err.message; box.hidden = false;
        $('#si-code').setAttribute('aria-invalid', 'true'); $('#si-code').focus();
        return;
      }
      if (r.pick) r = await whoPick(r);
      if (r) await afterSignIn(r.next);
    }
    if (act === 'again') { await sendCode(sentTo); toast(haveCode ? 'Sent. Use the code in the new email.' : 'Sent. Use the newest code. The earlier one no longer works.'); }
    if (act === 'other') { renderEmailCard(null); $('#si-email').select(); }
  });
  $('#email-link-card').addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    const btn = $('#email-link-card [data-si="code"]') || $('#email-link-card [data-si="send"]');
    if (btn) { e.preventDefault(); btn.click(); }
  });
  $('#email-link-card').addEventListener('input', e => {
    if (e.target.id === 'si-code' && e.target.value.replace(/\D/g, '').length === 6) $('#email-link-card [data-si="code"]').click();
  });

  /* ---------- A link from an email: #link:<token>. Tap to confirm. ---------- */
  let linkToken = null, linkNext = '';
  const openLink = async token => {
    linkToken = token;
    history.replaceState(null, '', location.pathname + location.search + '#link');
    $('#link-bad').hidden = true; $('#link-new').hidden = true; $('#link-actions').hidden = false;
    $('.who-card', $('#view-link')).hidden = false;
    try {
      const r = await api('auth/link/' + encodeURIComponent(token));
      linkNext = r.purpose;
      $('#link-title').textContent = r.returning ? `Welcome back, ${r.first}` : `Welcome, ${r.first}`;
      $('#link-name').textContent = r.name;
      $('#link-email').textContent = r.email;
      const until = new Date(r.expires);
      $('#link-why').textContent = r.kind === 'officer'
        ? `${r.issued_by} sent you this link so you can ${r.purpose === 'renew' ? 'renew your membership' : 'sign in to the club app'}.`
        : `${TAP} the button below to finish signing in on this ${DEVICE}.`;
      $('#link-expiry').textContent = `This link works once, until ${until.toLocaleString('en-US', { weekday: 'long', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}. If you're not ${r.first}, simply close this page.`;
    } catch (e) {
      $('#link-title').textContent = 'This link has stopped working';
      $('#link-why').textContent = '';
      $('#link-expiry').textContent = '';
      $('.who-card', $('#view-link')).hidden = true;
      $('#link-actions').hidden = true;
      $('#link-bad-text').textContent = `${e.message} Sign-in links work once, so this is normal if you've already used it. You can get a new code by email.`;
      $('#link-bad').hidden = false; $('#link-new').hidden = false;
    }
    auth.signedIn = false;
    showTab('link', true);
  };
  $('#link-signin').addEventListener('click', async () => {
    const b = $('#link-signin');
    b.disabled = true;
    try {
      const r = await api(`auth/link/${encodeURIComponent(linkToken)}/confirm`, {});
      linkToken = null;
      const done = r.pick ? await whoPick(r) : r;
      if (done) await afterSignIn(done.next || linkNext);
    } catch (e) { toast(e.message, 'info'); }
    finally { b.disabled = false; }
  });
  $('#link-new').addEventListener('click', () => { auth.after = 'profile'; renderEmailCard(null); showTab('signin', true); });
  $$('[data-signin-renew]').forEach(a => a.addEventListener('click', e => { e.preventDefault(); auth.after = 'renew'; renderEmailCard(null); $('#si-email').value = $('#j-email').value; syncEmailButtons(); showTab('signin', true); }));

  /* ---------- My Profile: signing in ---------- */
  let removingKey = null;  // the device whose Remove is waiting for "Yes, remove it"
  const renderSecurity = () => {
    const el = $('#security-card');
    if (!ME) { el.innerHTML = ''; return; }
    const here = hasPasskeyHere();
    let mineId = null; try { mineId = localStorage.getItem(PK_KEY); } catch (e) {}
    // Every phone or computer with fingerprint or face sign-in, each with Remove: for one that's
    // gone, or whose sign-in was deleted on the device itself (owner, 2026-12-11).
    const day = iso => fmtLong(isoDate(iso));
    const devices = ME.passkeys.map(k => {
      const thisOne = k.credential === mineId || (mineId === 'here' && ME.passkeys.length === 1);
      const when = `Set up ${day(k.created)}.` + (k.last_used ? ` Last used ${day(k.last_used)}.` : '');
      const body = removingKey === k.id ? `
          <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Remove fingerprint or face sign-in for ${thisOne ? `this ${DEVICE}` : `this ${esc(k.device || 'device')}`}? It will stop working there, and you can still sign in with an emailed code. The device may still list the club in its saved passwords, and you can delete it there.${thisOne ? '' : ' Removing it doesn\'t sign that device out. Sign out everywhere else, below, does.'}</span></div>
          <div class="btn-row">
            <button class="btn btn-danger" type="button" data-sec="remove-yes" data-key="${k.id}">Yes, remove it</button>
            <button class="btn btn-secondary" type="button" data-sec="remove-no">Keep it</button>
          </div>` : `
          <button class="btn btn-secondary" type="button" data-sec="remove" data-key="${k.id}">Remove</button>`;
      return `<li class="device-row stack"><div><b>${esc(k.device || 'A phone or computer')}</b>${thisOne ? ` <span class="badge ok"><span class="led"></span>This ${DEVICE}</span>` : ''}<p class="muted">${when}</p></div>${body}</li>`;
    });
    el.innerHTML = `
      <div class="section-title"><h3>Signing in</h3><p class="muted">You never need a password for the club.</p></div>
      <div class="kv"><div class="row"><span class="k">Fingerprint or face sign-in</span>
        <span class="v">${here ? `<span class="badge ok"><span class="led"></span>On for this ${DEVICE}</span>` : `<span class="badge muted"><span class="led"></span>Not set up on this ${DEVICE}</span>`}</span></div></div>
      ${!here && !canBio ? `<p class="muted">This ${DEVICE} doesn't have a fingerprint reader or face sign-in the club can use, so sign in here with an emailed code.</p>` : ''}
      ${devices.length ? `<div class="stack"><h4>Phones and computers set up</h4><ul class="device-list">${devices.join('')}</ul></div>` : ''}
      <div class="btn-row">
        ${!here && canBio ? '<button class="btn btn-primary" type="button" data-sec="on"><svg aria-hidden="true"><use href="#i-finger"/></svg>Set up fingerprint or face</button>' : ''}
        <button class="btn btn-secondary" type="button" data-sec="out">Sign out</button>
      </div>
      <div class="stack"><h4>Signed in somewhere else?</h4>
        <p class="muted">If you signed in on a computer at a library or a friend's house and didn't sign out there, this signs you out on every phone and computer except this ${DEVICE}.</p>
        <div class="btn-row"><button class="btn btn-secondary" type="button" data-sec="out-others">Sign out everywhere else</button></div>
      </div>`;
  };
  $('#security-card').addEventListener('click', async e => {
    const btn = e.target.closest('[data-sec]');
    const act = btn?.dataset.sec;
    if (act === 'remove') { removingKey = Number(btn.dataset.key); renderSecurity(); return; }
    if (act === 'remove-no') { removingKey = null; renderSecurity(); return; }
    if (act === 'remove-yes') {
      const id = Number(btn.dataset.key); btn.disabled = true;
      const k = ME.passkeys.find(x => x.id === id);
      let mine = null; try { mine = localStorage.getItem(PK_KEY); } catch (err) {}
      try {
        await api(`passkey/${id}/delete`, {});
        if (k && (k.credential === mine || (mine === 'here' && ME.passkeys.length === 1))) { try { localStorage.removeItem(PK_KEY); } catch (err) {} }
        removingKey = null;
        await refreshMe();
        toast(`Removed ${k && k.device ? k.device : 'that device'}. You can set up fingerprint or face again any time.`);
      } catch (err) { btn.disabled = false; toast(err.message, 'info'); }
      return;
    }
    if (act === 'out-others') {
      btn.disabled = true;
      try {
        await api('auth/signout-others', {});
        toast(`Signed out everywhere else. This ${DEVICE} stays signed in.`);
      } catch (err) { toast(err.message, 'info'); }
      btn.disabled = false;
      return;
    }
    if (act === 'on') setUpPasskey();
    if (act === 'out') {
      try { await api('auth/signout', {}); } catch (err) {}
      ME = null; applyMe();
      auth.after = 'profile'; renderEmailCard(null); showTab('signin', true);
    }
  });

  /* ---------- Routes that aren't plain tabs ---------- */
  const route = () => {
    const h = decodeURIComponent(location.hash.slice(1));
    if (h.startsWith('link:')) return openLink(h.slice(5));
    if (h === 'link' && !linkToken) return showTab(auth.signedIn ? 'profile' : 'signin');
    if ((h === 'join-done' || h === 'renew-done') && !auth.signedIn) {
      clearDraft();
      // Paid, but in a different browser or app from the one that started (PayPal can switch).
      // The payment is safe on the server; signing in here takes the code from the email.
      $('#si-paid-text').textContent = h === 'join-done'
        ? "Thank you, your payment went through. Check your email: the welcome message has a link that signs you in. Or type your email below for a new code."
        : 'Thank you, your renewal went through. Sign in to see your new renewal date.';
      $('#si-paid').hidden = false;
      history.replaceState(null, '', '#signin');
      auth.after = h === 'join-done' ? 'meetings' : 'renew';
      return showTab('signin', true);
    }
    if (h === 'join-done') { clearDraft(); history.replaceState(null, '', '#join'); showTab('join', false, true); return showJoinDone(); }
    if (h === 'renew-done') { history.replaceState(null, '', '#renew'); return paid('renew'); }
    if (h === 'join-cancelled') {
      history.replaceState(null, '', '#join'); showTab('join'); goStep(3);
      return toast(restoreDraft() ? 'Payment cancelled. Nothing was charged. Your details are still here.' : 'Payment cancelled. Nothing was charged.', 'info');
    }
    if (h === 'pay-problem') {
      history.replaceState(null, '', '#join');
      if (auth.signedIn) showTab('renew');
      else { showTab('join'); goStep(3); restoreDraft(); }
      return toast("PayPal didn't finish the payment. Please try again, or ask any club officer for help.", 'info');
    }
    if (h === 'join-pending') { clearDraft(); history.replaceState(null, '', '#join'); showTab('join', false, true); return goStep(5); }
    if (h === 'join-checking' || h === 'renew-checking') {
      const ctx = h.split('-')[0];
      history.replaceState(null, '', '#' + ctx);
      return watchPayment(ctx);
    }
    if (h === 'renew-pending') { history.replaceState(null, '', '#renew'); return showTab(auth.signedIn ? 'renew' : 'signin'); }
    showTab(h || (auth.signedIn ? 'meetings' : 'join'));
  };
  const boot = async () => {
    try { await refreshMe(); }
    catch (e) { toast(e.message, 'info'); }
    if (NEXT === '/sc/' && !location.hash) { auth.after = 'sc'; location.hash = auth.signedIn ? '' : 'signin'; if (auth.signedIn) { location.href = '/sc/'; return; } }
    route();
  };

  /* ---------- Init ---------- */
  renderEmailCard();
  renderPills('join');
  renderPills('profile');
  renderPills('finder');
  renderDistPills();
  renderPills('days', DAYS);
  renderPills('times', TIMES);
  renderContact();
  renderAddresses();
  renderSharePreview();
  renderFinder();
  renderNearby('join');
  countNote();

  // Members app: never on the way in (joining, signing in), mid-payment or with an editor open.
  const APP_BUSY = () => {
    const v = ($$('.view').find(el => !el.hidden) || {}).id || '';
    if (!['view-members', 'view-meetings', 'view-renew', 'view-profile'].includes(v)) return true;
    if ($$('.pp-panel').some(el => !el.hidden)) return true;
    return editing.contact || editing.addr.some(Boolean);
  };
