  /* ---------- Scanning another member's card (DESIGN.md D28) ----------
     The camera reads the code on their club card (the Meetings tab), and the server shows what the Members tab would
     show this member, never more. Notes are this member's own and save as they type (D14). */
  const MET = { open: null, stream: null, raf: 0, busy: false, last: 0, detector: null, canvas: null, saveTimer: 0, saving: null };
  let jsqrLoading = null;
  const loadJsQR = () => jsqrLoading || (jsqrLoading = new Promise((ok, no) => {
    const el = document.createElement('script');
    el.src = '../vendor/jsQR-1.4.0.js';
    el.onload = ok; el.onerror = () => { jsqrLoading = null; no(new Error('jsqr')); };
    document.head.appendChild(el);
  }));
  const metMsg = (text, bad) => { const m = $('#met-msg'); m.textContent = text || ''; m.hidden = !text; m.classList.toggle('bad', !!bad); };
  // A phone or tablet can scan; a computer can't (D28).
  const metCanScan = () => matchMedia('(pointer: coarse)').matches;
  const paintMetIntro = () => {
    const scan = metCanScan();
    $('#met-scan-btn').hidden = !scan;
    $('#met-intro').textContent = scan
      ? "Scan another member's club card to see their name and interests, and keep a note that only you can see. Everyone you scan gets a star on the Members tab."
      : "At a gathering, open Meetings on your phone or tablet and scan another member's card. Everyone you scan gets a star on the Members tab.";
  };

  const metDecode = async video => {
    if (MET.detector) { const c = await MET.detector.detect(video); return c.length ? c[0].rawValue : null; }
    const w = video.videoWidth, h = video.videoHeight;
    if (!w || !h) return null;
    const k = Math.min(1, 720 / Math.max(w, h)), cw = Math.round(w * k), ch = Math.round(h * k);
    const c = MET.canvas || (MET.canvas = document.createElement('canvas'));
    if (c.width !== cw) c.width = cw;
    if (c.height !== ch) c.height = ch;
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(video, 0, 0, cw, ch);
    const hit = window.jsQR(ctx.getImageData(0, 0, cw, ch).data, cw, ch, { inversionAttempts: 'dontInvert' });
    return hit ? hit.data : null;
  };
  const metTick = () => {
    if (!MET.stream) return;
    MET.raf = requestAnimationFrame(metTick);
    const now = performance.now(), video = $('#met-video');
    if (MET.busy || now - MET.last < 120 || video.readyState < 2) return;
    MET.last = now; MET.busy = true;
    metDecode(video).then(code => { MET.busy = false; if (code && MET.stream) metFound(code); }).catch(() => { MET.busy = false; });
  };
  const metStop = () => {
    cancelAnimationFrame(MET.raf);
    if (MET.stream) MET.stream.getTracks().forEach(t => t.stop());
    MET.stream = null;
    $('#met-video').srcObject = null;
  };
  const metNoCamera = text => { metStop(); $('#met-camera').hidden = true; metMsg(text, true); $('#met-again').hidden = false; $('#met-again').lastChild.textContent = 'Try again'; };
  const metStart = async () => {
    metMsg('');
    $('#met-result').hidden = true; $('#met-forget-box').hidden = true;
    $('#met-camera').hidden = false; $('#met-again').hidden = true;
    $('#met-title').hidden = false;
    $('#met-scrim .sheet').setAttribute('aria-label', "Scan a member's card");
    if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia)
      return metNoCamera("This browser can't use the camera here. You can find members by name on the Members tab.");
    try {
      if (!MET.detector && 'BarcodeDetector' in window) {
        try { const f = await window.BarcodeDetector.getSupportedFormats(); if (f.includes('qr_code')) MET.detector = new window.BarcodeDetector({ formats: ['qr_code'] }); } catch (e) {}
      }
      const lib = MET.detector ? null : loadJsQR();
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      if (lib) await lib;
      if ($('#met-scrim').hidden) { stream.getTracks().forEach(t => t.stop()); return; }
      MET.stream = stream;
      const video = $('#met-video');
      video.srcObject = stream;
      // Chrome on Android can interrupt the first play() while the stream settles (see the SC app's door).
      try { await video.play(); } catch (e) { if (!e || e.name !== 'AbortError') throw e; setTimeout(() => { if (MET.stream === stream && video.paused) video.play().catch(() => {}); }, 300); }
      metTick();
    } catch (e) {
      const n = e && e.name;
      metNoCamera(n === 'NotAllowedError' ? "The camera is turned off for the club app. Allow it in your browser's settings for this site, then try again."
        : n === 'NotFoundError' || n === 'OverconstrainedError' ? "This device's camera isn't available. You can find members by name on the Members tab."
        : e && e.message === 'jsqr' ? "The code reader didn't load. Check your connection and try again."
        : "The camera didn't start. Try again.");
    }
  };
  const metShow = (m, again, fromScan = true) => {
    MET.open = m;
    $('#met-camera').hidden = true;
    $('#met-title').hidden = true;  // the card below names them
    $('#met-scrim .sheet').setAttribute('aria-label', m.name);
    $('#met-person').innerHTML = finderCard(m, pillSel.profile);
    $('#met-note').value = m.note || '';
    $('#met-note-help').textContent = 'Only you can see it. It saves as you type.';
    metGivePaint(m);
    metWhen(m);
    $('#met-result').hidden = false;
    $('#met-forget-ask').hidden = true; $('#met-forget').hidden = false;
    $('#met-again').hidden = !fromScan || !metCanScan();
    $('#met-again').lastChild.textContent = 'Scan another card';
    metMsg(again ? `${m.first} is already on your list.` : '');
    // Always start at their face and name, however long the card (ux-review 2026-12-16).
    requestAnimationFrame(() => { const sc = $('#met-scrim .sheet-scroll'); if (sc) sc.scrollTop = 0; });
  };
  // When this member first met them, or started a note on them; nothing if neither yet.
  const metWhen = m => {
    $('#met-when').textContent = !m.id ? '' : m.scanned !== false
      ? `You first met ${m.first} on ${fmtLong(isoDate(m.first_met))}.`
      : m.note ? `You started this note on ${fmtLong(isoDate(m.first_met))}.`
      : `One of your people since ${fmtLong(isoDate(m.first_met))}.`;
    $('#met-forget').textContent = `Take ${m.first} off your list`;
    $('#met-forget-box').hidden = !m.id;
  };
  // Keep the Members tab in step after a scan, a note or a share, or taking someone off.
  const metSync = (pid, met) => {
    const f = NEARBY_MEMBERS.find(x => x.pid === pid);
    if (f && met) Object.assign(f, met);
    else if (f) metUnlist(f);
    // The row's star and "Your note" line change too, so redraw the list whatever the filters
    // (owner, 2026-12-16: a star appeared only after leaving the tab and coming back).
    if (f) renderFinder();
  };
  const metUnlist = m => { delete m.id; delete m.scanned; delete m.first_met; m.note = ''; m.give_email = m.give_phone = false; };
  // After a change to their row: keep every copy in step, and redraw the card if the star came or went.
  const metApply = (m, met) => {
    const had = !!m.id;
    if (met) Object.assign(m, met); else metUnlist(m);
    metSync(m.pid, met);
    if (MET.open === m) { metWhen(m); if (had !== !!m.id) $('#met-person').innerHTML = finderCard(m, pillSel.profile); }
  };
  // Share with this one member what you don't share with everyone (D33). A switch shows only for
  // what you don't already share with the whole club, and the phone one only with a number on file.
  const metGivePaint = m => {
    const sh = (ME && ME.sharing) || {};
    const showE = !sh.email, showP = !!(ME && ME.phone) && !sh.phone;
    $('#met-give').hidden = !showE && !showP;
    $('#met-give-email-row').hidden = !showE;
    $('#met-give-phone-row').hidden = !showP;
    // A switch that's missing because everyone already sees it is said so (ux-review 2026-12-16).
    const all = [sh.email && 'email address', sh.phone && ME && ME.phone && 'phone number'].filter(Boolean);
    $('#met-give-note').textContent = all.length ? `Every member already sees your ${listJoin(all)}. You can change that on Profile.` : '';
    $('#met-give-note').hidden = !all.length;
    $('#met-give-email-lbl b').textContent = `Let ${m.first} see my email address`;
    $('#met-give-phone-lbl b').textContent = `Let ${m.first} see my phone number`;
    // Set directly, not with setSwitch, which would send the change back to the server.
    $('#met-give-email').setAttribute('aria-checked', String(!!m.give_email));
    $('#met-give-phone').setAttribute('aria-checked', String(!!m.give_phone));
  };
  [['email', 'email address'], ['phone', 'phone number']].forEach(([k, words]) => $(`#met-give-${k}`).addEventListener('switch', async e => {
    const m = MET.open, on = e.detail;
    if (!m) return;
    try {
      const r = await api(`met/person/${m.pid}/share`, { [k]: on });
      metApply(m, r.met);
      toast(on ? `${m.first} can see your ${words} now.` : `${m.first} can't see your ${words} now.`);
    } catch (err) {
      $(`#met-give-${k}`).setAttribute('aria-checked', String(!on));
      toast(err.message, 'info');
    }
  }));
  const metFound = async code => {
    metStop();
    try {
      const r = await api('met/scan', { code });
      if (r.met) {
        metSync(r.met.pid, r.met);  // their star on the Members tab, at once
        return metShow(r.met, r.again);
      }
      $('#met-camera').hidden = true;
      $('#met-again').hidden = false;
      $('#met-again').lastChild.textContent = 'Scan another card';
      metMsg(r.self ? "That's your own card. Scan another member's card."
        : r.new ? "A new member! Their name shows here once the club has welcomed them. Say hello."
        : "This card doesn't show anyone. It may not be a current member's card.");
    } catch (e) {
      metNoCamera(e.message);
    }
  };
  // Notes save a moment after typing stops, and right away when the panel closes or the app is put away.
  const metSave = () => {
    clearTimeout(MET.saveTimer);
    const m = MET.open, note = $('#met-note').value;
    if (!m || note === (m.note || '')) return MET.saving;
    const sent = note;
    // By member, so a note works whether or not they've met in person (D32).
    MET.saving = api(`met/person/${m.pid}/note`, { note: sent }).then(r => {
      metApply(m, r.met);
      if (MET.open === m && $('#met-note').value === sent) $('#met-note-help').textContent = 'Saved. Only you can see it.';
    }).catch(e => { if (MET.open === m) $('#met-note-help').textContent = `Not saved yet. ${e.message}`; });
    return MET.saving;
  };
  $('#met-note').addEventListener('input', () => { clearTimeout(MET.saveTimer); MET.saveTimer = setTimeout(metSave, 700); });
  $('#met-note').addEventListener('blur', metSave);
  const metOpen = (m, fromScan = true) => {
    $('#met-scrim').hidden = false;
    // Focus Done for keyboards, without scrolling the panel down to it.
    if (m) { metShow(m, false, fromScan); $('#met-close').focus({ preventScroll: true }); } else { metStart(); $('#met-close').focus({ preventScroll: true }); }
  };
  const metClose = () => {
    metSave();
    metStop();
    MET.open = null;
    $('#met-scrim').hidden = true;
  };
  $('#met-scan-btn').addEventListener('click', () => metOpen(null));
  $('#met-again').addEventListener('click', () => { metSave(); MET.open = null; metStart(); });
  $('#met-close').addEventListener('click', metClose);
  $('#met-scrim').addEventListener('click', e => { if (e.target.id === 'met-scrim') metClose(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#met-scrim').hidden && $('#face-scrim').hidden) metClose(); });
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden' && !$('#met-scrim').hidden) { metSave(); metStop(); } });
  $('#met-forget').addEventListener('click', () => {
    const m = MET.open, sh = (ME && ME.sharing) || {};
    // Only what they see because of this row: what's shared with everyone stays shared (D33).
    const gone = [m.give_email && !sh.email && 'email address', m.give_phone && !sh.phone && 'phone number'].filter(Boolean);
    const see = gone.length ? `${m.first} won't see your ${listJoin(gone)} any more.` : '';
    $('#met-forget-q').textContent = `Take ${m.first} off your list? ` + (m.note && see ? `Your note goes, and ${see}` : m.note ? 'Your note about them goes too.' : see);
    $('#met-forget').hidden = true; $('#met-forget-ask').hidden = false;
  });
  $('#met-forget-no').addEventListener('click', () => { $('#met-forget-ask').hidden = true; $('#met-forget').hidden = false; });
  $('#met-forget-yes').addEventListener('click', async () => {
    const m = MET.open;
    clearTimeout(MET.saveTimer);
    try { await api(`met/${m.id}/forget`, {}); }
    catch (e) { $('#met-forget-q').textContent = e.message; return; }
    metSync(m.pid, null);
    MET.open = null;
    metClose();
    toast(`${m.first} is off your list.`);
  });
