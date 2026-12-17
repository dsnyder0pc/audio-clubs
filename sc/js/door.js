  /* ---------- Search by name (door role: names and status only) ---------- */
  // A member's portrait (DESIGN.md D27): the server sends one only with a name the viewer may see.
  // Tapping a small face always shows the whole picture, as in the Members app (owner,
  // 2026-12-16); in a list, the name beside it opens the member's record.
  const face = (p, cls = '', open = true) => {
    if (!p.portrait) return `<div class="avatar" aria-hidden="true">${esc(p.name[0])}</div>`;
    const img = `<img src="/api/portrait/${encodeURIComponent(p.portrait)}/s" alt="" width="64" height="64" decoding="async" data-face-img>`;
    return open
      ? `<button type="button" class="face ${cls}" data-face="${esc(p.portrait)}" data-face-name="${esc(p.name)}" aria-label="Show ${esc(p.name.split(' ')[0])}'s portrait larger">${img}</button>`
      : `<div class="face ${cls}" aria-hidden="true">${img}</div>`;
  };
  // A picture that can't load leaves a plain circle, so the rows stay lined up.
  document.addEventListener('error', e => { const t = e.target; if (t instanceof HTMLImageElement && t.hasAttribute('data-face-img')) t.remove(); }, true);
  const rowBtn = (p, extra = '') => `<li class="row-split">${face(p)}<button class="row-btn" type="button" data-id="${p.id}"><div class="who"><b>${esc(p.name)}</b><span>${extra || esc(statusLine(p.membership))}</span></div><svg aria-hidden="true"><use href="#i-arrow-r"/></svg></button></li>`;
  const wireSearch = (input, list, onPick, empty) => {
    let seq = 0, found = [];
    const run = async () => {
      const q = input.value.trim(), mine = ++seq;
      if (!q) { list.innerHTML = ''; return; }
      try {
        const r = await api('sc/search?q=' + encodeURIComponent(q));
        if (mine !== seq) return;
        found = r.people;
        list.innerHTML = found.length ? found.map(p => rowBtn(p)).join('') : `<li class="row-static empty">${empty}</li>`;
      } catch (e) { fail(e); }
    };
    let timer;
    input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 250); });
    list.addEventListener('click', e => {
      const b = e.target.closest('[data-id]');
      if (!b) return;
      const p = found.find(x => String(x.id) === b.dataset.id);
      input.value = ''; list.innerHTML = '';
      onPick(p);
    });
  };

  /* ---------- Door: the app decides, so the greeter never has to ---------- */
  let shown = null, fromCamera = false;
  const verdictText = (m, v) => {
    switch (m.status) {
      case 'current': return ['Welcome in', `${throughText(m)}.`];
      case 'lifetime': return ['Welcome in', `Lifetime member since ${m.member_since}.`];
      case 'industry': return ['Welcome in', m.member_since ? `Industry member since ${m.member_since}.` : 'Industry member.'];
      case 'soon': return ['Welcome in', `Their renewal is due ${fmtLong(m.term_end)}. They can renew ${dayPart()}, or later in the Members app.`];
      case 'grace': return ['Welcome in, renewal due', `Their membership ended ${fmtLong(m.term_end)}. They're in the 60-day grace period, so they can come in, and ${dayPart()} is a good time to renew.`];
      case 'none': return ['Dues not paid', `There's no payment on file for them yet. They can pay ${dayPart()}: ${money(DUES)} by cash or check.`];
      default: return ['Renew to come in', `Their membership ended ${fmtLong(m.term_end)}. Members who have lapsed renew at the door: ${money(DUES)} by cash, check or PayPal.`];
    }
  };
  // "this morning", "this afternoon" or "tonight", by the clock in Arizona (no daylight saving),
  // so the door screen reads right at a Saturday morning event as well as an evening meeting.
  // Given an hour (0 to 23, Arizona time), the part of the day it falls in; with none, the part it is now.
  const dayPart = (h = +new Intl.DateTimeFormat('en-US', { timeZone: 'America/Phoenix', hour: 'numeric', hourCycle: 'h23' }).format(new Date())) =>
    h >= 17 || h < 4 ? 'tonight' : h < 12 ? 'this morning' : 'this afternoon';
  // The check-ins' own time of day: "this morning" only if every one was in the morning, otherwise "today".
  // Never the clock now: a 10:33 check-in still read "this afternoon" at 2 PM (owner, 2026-12-15).
  const checkinPart = list => {
    const parts = new Set(list.map(c => dayPart(c.hour)));
    return parts.size === 1 ? [...parts][0] : 'today';
  };
  const showDayPart = () => {
    const w = dayPart();
    $$('[data-daypart]').forEach(el => { el.textContent = w; });
    $$('[data-daypart-own]').forEach(el => { el.textContent = w === 'tonight' ? "Tonight's" : w === 'this morning' ? "This morning's" : "This afternoon's"; });
  };
  showDayPart();
  setInterval(showDayPart, 60000);
  const nextBtn = primary => `<button class="btn ${primary ? 'btn-primary' : 'btn-secondary'}" type="button" data-act="next">${fromCamera ? '<svg aria-hidden="true"><use href="#i-scan"/></svg>Scan the next card' : 'Next person'}</button>`;

  let doorCamera = TOUCH;  // a camera to scan with, until onCamera answers (below)
  const renderResult = () => {
    const r = shown, box = $('#result');
    if (!r) { box.hidden = true; $('#scan-card').hidden = !doorCamera; return; }
    let tone, top = '', name, verdict, line, note = '', acts = '', renewFirst = false, pic = '';
    if (r.kind === 'member') {
      const p = r.data.person, v = r.data.verdict;
      tone = v.tone; top = badge(p.membership); name = p.name; pic = p.portrait ? face(p, 'face-door') : '';
      if (v.pending) top = '<span class="badge wait"><span class="led"></span>Payment on its way</span>';
      [verdict, line] = v.pending ? ['Welcome in', `Their payment by bank through PayPal is still clearing, so there's nothing to collect. It finishes by itself.`] : verdictText(p.membership, v);
      if (r.data.checked_in_at) note = r.data.already ? `Already checked in at ${r.data.checked_in_at}.` : `Checked in at ${r.data.checked_in_at}.`;
      // Their first meeting since joining: the greeter's hello is their welcome (D19).
      if (r.data.welcomed_now) line = `A new member the club hasn't welcomed yet. Please say hello and welcome them. From now on they can see other members' names.`;
      renewFirst = v.renew === 'primary';
      const payable = !['lifetime', 'industry'].includes(p.membership.status);
      if (v.renew && payable) acts += `<button class="btn ${renewFirst ? 'btn-primary' : 'btn-secondary'}" type="button" data-act="renew">Renew now: ${money(DUES)}</button>`;
    } else if (r.kind === 'unknown') {
      tone = 'stop'; name = 'Card not recognized'; verdict = 'Find them by name';
      line = 'This may be an old card that was replaced. Search for their name below. They can show the new card from the Meetings tab in the Members app.';
    } else if (r.kind === 'guest') {
      tone = 'ok'; top = '<span class="badge wait"><span class="led"></span>Guest</span>'; name = r.name;
      verdict = 'Welcome in, first visit is free';
      line = 'This visit is noted. Next time they come, they join.';
      note = r.already ? `Already checked in at ${r.already}.` : `Checked in at ${r.at}.`;
      acts += `<button class="btn btn-secondary" type="button" data-act="join">Join now instead: ${money(DUES)}</button>`;
    } else if (r.kind === 'guest-again') {
      tone = 'stop'; top = '<span class="badge muted"><span class="led"></span>Visited before</span>'; name = r.name;
      verdict = 'Ready to join';
      line = `They used their free visit on ${fmtLong(r.first_visit)}. After the first visit, guests join: ${money(DUES)} for a year.`;
      acts += `<button class="btn btn-primary" type="button" data-act="join">Join now: ${money(DUES)}</button>`;
      renewFirst = true;
    } else if (r.kind === 'speaker') {
      tone = 'ok'; top = '<span class="badge muted"><span class="led"></span>Invited</span>'; name = r.name;
      verdict = 'Welcome in';
      line = "Invited speakers and hosts aren't guests, so no free visit is used. They don't vote.";
      note = r.already ? `Already checked in at ${r.already}.` : `Checked in at ${r.at}.`;
    }
    const cid = r.kind === 'member' ? r.data.checkin_id : r.checkin_id;
    if (cid) acts += `<button class="btn btn-secondary" type="button" data-act="undo" data-id="${cid}">Undo this check-in</button>`;
    box.className = 'card result ' + tone;
    // With a face, the status badge and name sit beside it, so "Next person" stays in view (ux-review 2026-12-15).
    box.innerHTML = `<div class="stack">${pic ? `<div class="result-who">${pic}<div class="stack-sm">${top ? `<div>${top}</div>` : ''}<p class="result-name">${esc(name)}</p></div></div>` : `${top ? `<div>${top}</div>` : ''}<p class="result-name">${esc(name)}</p>`}<p class="verdict">${esc(verdict)}</p><p>${esc(line)}</p>${note ? `<p class="muted">${esc(note)}</p>` : ''}<div class="btn-row">${acts}${nextBtn(!renewFirst)}</div></div>`;
    box.hidden = false;
    $('#scan-card').hidden = true;  // the result's own button scans the next card, so don't offer a second one
  };
  const showResult = r => {
    shown = r;
    renderResult();
    loadCheckins();
    toTop();
    $('#result').setAttribute('tabindex', '-1');
    $('#result').focus({ preventScroll: true });
  };
  const checkIn = async (payload, camera) => {
    fromCamera = !!camera;
    try {
      const r = await api('sc/checkin', payload);
      showResult(r.unknown ? { kind: 'unknown' } : { kind: 'member', data: r });
    } catch (e) { fail(e); }
  };

  $('#result').addEventListener('click', e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    if (b.dataset.act === 'next') {
      shown = null; renderResult();
      if (fromCamera) startScan(); else $('#door-search').focus();
    } else if (b.dataset.act === 'undo') {
      undoCheckin(b.dataset.id, shown.kind === 'member' ? shown.data.person.name : shown.name, false);
    } else if (b.dataset.act === 'renew') {
      openPay({ person: shown.data.person, then: r => showResult({ kind: 'member', data: r.checkin }) });
    } else if (b.dataset.act === 'join') {
      openPay({ join: { name: shown.name, email: shown.email || '' }, then: r => showResult({ kind: 'member', data: r.checkin }) });
    }
  });

  // Any SC member can check themselves in (the server allows every SC role).
  const showSelf = at => {
    if (ME) ME.checked_in_at = at || null;
    const done = !!(ME && ME.checked_in_at);
    $('#self-line').hidden = !ME;
    $('#self-line-text').textContent = done ? `You checked in at ${ME.checked_in_at}.` : 'Working the door? Check yourself in too.';
    $('#self-line-btn').hidden = done;
  };
  $$('[data-self-checkin]').forEach(b => b.addEventListener('click', async () => {
    try {
      const r = await api('sc/checkin-me', {});
      showSelf(r.checked_in_at);
      if (current === 'door') { fromCamera = false; showResult({ kind: 'member', data: r }); }
      else toast(r.checked_in_at ? `You're checked in, at ${r.checked_in_at}.` : verdictText(r.person.membership, r.verdict)[1]);
    } catch (e) { fail(e); }
  }));

  const loadCheckins = async () => {
    try {
      const r = await api('sc/checkins');
      showSelf(r.mine);
      const n = r.checkins.length, when = checkinPart(r.checkins);
      $('#checkin-when').textContent = when;
      $('#door-count').textContent = n ? `${n} checked in ${when}.` : `No one has checked in ${dayPart()} yet.`;
      $('#checkin-card').hidden = !n;
      $('#checkin-list').innerHTML = r.checkins.length
        ? r.checkins.map(c => `<li class="row-static">${face(c)}<div class="who"><b>${esc(c.name)}</b><span><span class="num">${esc(c.at)}</span>${c.tag ? `. ${esc(c.tag)}` : ''}</span></div><button class="btn btn-ghost row-undo" type="button" data-undo="${c.id}" data-name="${esc(c.name)}" data-at="${esc(c.at)}" aria-label="Undo the check-in of ${esc(c.name)}">Undo</button></li>`).join('')
        : '<li class="row-static empty">No one yet.</li>';
    } catch (e) {}
  };

  // Undo a check-in made by mistake (owner, 2026-12-15). Right after it, from the result, no question is
  // asked; from today's list, which may be someone else's check-in from earlier, it asks first.
  const undoCheckin = async (id, name, fromList, at) => {
    if (fromList && !await ask('Undo this check-in?', `${name} comes off today's list${at ? ` (checked in at ${at})` : ''}. You can check them in again any time.`, 'Undo the check-in')) return;
    try {
      await api(`sc/checkin/${id}/undo`, {});
      if (shown && (shown.kind === 'member' ? shown.data.checkin_id : shown.checkin_id) == id) { shown = null; renderResult(); }
      loadCheckins();
      toast(`${name} is no longer checked in.`);
    } catch (e) { fail(e); }
  };
  $('#checkin-list').addEventListener('click', e => {
    const b = e.target.closest('[data-undo]');
    if (b) undoCheckin(b.dataset.undo, b.dataset.name, true, b.dataset.at);
  });

  wireSearch($('#door-search'), $('#door-results'), p => checkIn({ person_id: p.id }, false), 'No one by that name. If they are new, use Check in someone new.');

  /* ---------- Door: reading the card's code ----------
     The code holds only an opaque token (".../c/K7QD-2M9X"), never a name. The server looks it up. */
  const SCAN_HINT = 'The member shows the code on the Meetings tab of their Members app. Hold it inside the frame.';
  const SAME_CARD = 'That card was just scanned. Show the next card.';
  const onCode = text => {
    scan.lastCode = text;
    stopScan();
    if (navigator.vibrate) navigator.vibrate(60);
    checkIn({ code: text }, true);
  };
  const scan = { stream: null, raf: 0, detector: null, busy: false, last: 0, canvas: null, lastCode: '', lastAt: 0 };
  const scanError = msg => { const e = $('#scan-error'); e.textContent = msg; e.hidden = !msg; };
  const scanUI = on => { $('#scanner').hidden = !on; $('#scan-start').hidden = on; $('#scan-stop').hidden = !on; };
  const decode = async video => {
    if (scan.detector) {
      const codes = await scan.detector.detect(video);
      return codes.length ? codes[0].rawValue : null;
    }
    const w = video.videoWidth, h = video.videoHeight;
    if (!w || !h) return null;
    const k = Math.min(1, 720 / Math.max(w, h));
    const cw = Math.round(w * k), ch = Math.round(h * k);
    const c = scan.canvas || (scan.canvas = document.createElement('canvas'));
    if (c.width !== cw) c.width = cw;
    if (c.height !== ch) c.height = ch;
    const ctx = c.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(video, 0, 0, cw, ch);
    const hit = window.jsQR(ctx.getImageData(0, 0, cw, ch).data, cw, ch, { inversionAttempts: 'dontInvert' });
    return hit ? hit.data : null;
  };
  const tick = () => {
    if (!scan.stream) return;
    scan.raf = requestAnimationFrame(tick);
    const now = performance.now(), video = $('#video');
    if (scan.busy || now - scan.last < 120 || video.readyState < 2) return;
    scan.last = now; scan.busy = true;
    decode(video).then(t => {
      scan.busy = false;
      if (!scan.stream) return;
      // The card just scanned is often still in front of the camera when the greeter taps
      // "Scan the next card". Ignore it for 5 seconds; after that it shows "Already checked in".
      // (Not "until it leaves the frame": the reader misses single frames, which looks the same.)
      if (t && t === scan.lastCode && now - scan.lastAt < 5000) { $('#scan-hint').textContent = SAME_CARD; return; }
      if (t) onCode(t);
    }).catch(() => { scan.busy = false; });
  };
  async function startScan() {
    scanError('');
    scan.lastAt = performance.now();  // the 5-second hold on the last card counts from the restart
    $('#scan-hint').textContent = SCAN_HINT;
    if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      scanError("This browser can't use the camera here. Find them by name instead.");
      return;
    }
    $('#scan-start').disabled = true;
    try {
      if (!scan.detector && 'BarcodeDetector' in window) {
        try { const f = await window.BarcodeDetector.getSupportedFormats(); if (f.includes('qr_code')) scan.detector = new window.BarcodeDetector({ formats: ['qr_code'] }); } catch (e) {}
      }
      const lib = scan.detector ? null : loadJsQR();
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } }, audio: false });
      if (lib) await lib;
      if (current !== 'door') { stream.getTracks().forEach(t => t.stop()); return; }
      scan.stream = stream;
      const video = $('#video');
      scanUI(true);  // show the frame before the stream arrives: a hidden video's first play() is often interrupted
      video.srcObject = stream;
      try { await video.play(); }
      catch (e) {
        // Chrome on Android can interrupt the first play() (AbortError) while the stream settles, and the
        // camera then looked like it quit, so the greeter had to tap twice. The muted autoplay video
        // starts by itself; nudge it once more, and only give up on a real error.
        if (!e || e.name !== 'AbortError') throw e;
        setTimeout(() => { if (scan.stream === stream && video.paused) video.play().catch(() => {}); }, 300);
      }
      tick();
    } catch (e) {
      stopScan();
      const n = e && e.name;
      scanError(n === 'NotAllowedError' ? 'The camera is turned off for this site. Allow it in your browser settings, or find them by name.'
        : n === 'NotFoundError' || n === 'OverconstrainedError' ? `This ${DEVICE}'s camera isn't available. Find them by name instead.`
        : e && e.message === 'jsqr' ? "The code reader didn't load. Check the connection, or find them by name."
        : "The camera didn't start. Try again, or find them by name.");
    } finally {
      $('#scan-start').disabled = false;
    }
  }
  function stopScan() {
    cancelAnimationFrame(scan.raf);
    if (scan.stream) scan.stream.getTracks().forEach(t => t.stop());
    scan.stream = null;
    const v = $('#video'); if (v) v.srcObject = null;
    scanUI(false);
  }
  $('#scan-start').addEventListener('click', () => { shown = null; renderResult(); startScan(); });
  // No camera, no scan card: the name search below it does the job. The same answer as the Members app (D28).
  onCamera(has => { doorCamera = has; if (!has && scan.stream) stopScan(); if (!shown) $('#scan-card').hidden = !has; });
  $('#scan-stop').addEventListener('click', stopScan);

  /* ---------- Someone new ---------- */
  $('#guest-open').addEventListener('click', () => {
    $('#guest-form').reset();
    radio($('#guest-kind'), $('#guest-kind [data-kind="visitor"]'));
    $('#g-name').removeAttribute('aria-invalid'); $('#g-name-err').hidden = true;
    openSheet('guest-scrim', '#g-name');
  });
  $('#guest-form').addEventListener('submit', async e => {
    e.preventDefault();
    const name = $('#g-name').value.trim();
    const email = $('#g-email').value.trim();
    if (!name) { $('#g-name').setAttribute('aria-invalid', 'true'); $('#g-name-err').hidden = false; $('#g-name').focus(); return; }
    const kind = picked($('#guest-kind')).dataset.kind;
    try {
      const r = await api('sc/guest', { name, email, kind });
      closeSheets();
      fromCamera = false;
      if (r.member) showResult({ kind: 'member', data: r.member });
      else showResult({ ...r, kind: r.kind === 'speaker' ? 'speaker' : r.kind === 'guest-again' ? 'guest-again' : 'guest', email: r.email || email });
    } catch (err) { toast(err.message); }
  });
