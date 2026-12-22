  /* ---------- What other members see (My Profile) ---------- */
  const monthsHere = () => ({ 'Summer Away': 'October to April', 'Winter Away': 'May to September' })[profile.addresses[1] && profile.addresses[1].season] || null;
  const availText = () => {
    const parts = [];
    const d = DAYS.filter(x => pillSel.days.has(x)), t = TIMES.filter(x => pillSel.times.has(x));
    if (d.length) parts.push(listJoin(d));
    if (t.length) parts.push(listJoin(t).toLowerCase());
    let s = parts.join(', ');
    const m = monthsHere();
    if (m) s += `${s ? '. ' : ''}In Arizona ${m}`;
    return s || null;
  };
  const renderSharePreview = () => {
    $('#s-texts-row').hidden = !(profile.contact && profile.contact.phone);
    const m = monthsHere();
    $('#av-months').textContent = m ? `Because you have a summer address, members will also see that you're in Arizona ${m}.` : '';
    const c = profile.contact, parts = c.name.split(/\s+/);
    const first = c.nickname || parts[0];
    $('#share-preview').innerHTML = finderCard({
      name: `${first} ${parts.slice(1).join(' ')}`, first, mins: null, preview: true, portrait: ME && ME.portrait,
      interests: INTERESTS.filter(i => pillSel.profile.has(i)),
      system: (ME && ME.system_note) || '',
      email: isOn('#s-email') ? c.email : null,
      phone: isOn('#s-phone') ? c.phone : null, texts: isOn('#s-texts'),
      avail: availText()
    });
  };
  ['#s-email', '#s-phone', '#s-texts'].forEach(sel => $(sel).addEventListener('switch', () => { renderSharePreview(); markDirty(); }));
  pillHooks.profile = pillHooks.days = pillHooks.times = renderSharePreview;
  $('[data-goto-share]').addEventListener('click', e => {
    e.preventDefault();
    showTab('profile', true);
    requestAnimationFrame(() => $('#share-card').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }));
  });
  $('[data-goto-address]').addEventListener('click', e => {
    e.preventDefault();
    showTab('profile', true);
    requestAnimationFrame(() => $('#address-card').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }));
  });

  /* ---------- YOUR PICTURE (DESIGN.md D27) ---------- */
  // Members send a selfie to whoever holds the PORTRAIT_ROLE role (the Secretary for now), who sends
  // back a drawing to approve. An officer adds it in the SC app. With no one in that role, the card
  // says nothing about getting one, so it never promises what nobody will do.
  const PICTURE_SUBJECT = 'My picture for the club app';
  const renderPicture = () => {
    const p = ME, c = SITE.portrait_contact, card = $('#picture-card');
    const mailto = c ? `mailto:${esc(c.email)}?subject=${encodeURIComponent(PICTURE_SUBJECT)}` : '';
    const cf = $('#card-face');
    cf.innerHTML = p.portrait ? faceImg(p.portrait) : '';
    cf.hidden = !p.portrait;
    if (p.portrait) { cf.dataset.face = p.portrait; cf.dataset.faceName = p.name; cf.setAttribute('aria-label', 'Show your portrait larger'); }
    else delete cf.dataset.face;
    if (p.portrait) {
      const st = p.membership.status;
      const who = p.membership.welcomed === false ? 'Other members will see it beside your name once the club has welcomed you.'
        : ['current', 'soon', 'grace', 'lifetime', 'industry'].includes(st) ? 'Other members see it beside your name, and so does the greeter at the door.'
        : 'Other members will see it beside your name again once you renew.';
      card.innerHTML = `<div class="section-title"><h3>Your portrait</h3></div>
        <div class="picture-row"><button type="button" class="face face-me" data-face="${esc(p.portrait)}" data-face-name="${esc(p.name)}" aria-label="Show your portrait larger">${faceImg(p.portrait)}</button><p>${who}</p></div>
        <p class="muted">${c ? `To change it or take it down, write to ${esc(c.first)} at <a href="${mailto}">${esc(c.email)}</a>.` : 'To change it or take it down, ask any club officer.'}</p>`;
      card.hidden = false;
      return;
    }
    card.hidden = !c;
    if (!c) return;
    const first = esc(c.first), write = `<span class="num email">${esc(c.email)}</span>`;
    if (shot) {
      card.innerHTML = `<div class="section-title"><h3 tabindex="-1">Is this a good one?</h3><p class="muted">Your whole head should show, with your face clear and evenly lit. The room behind you won't be in the drawing.</p></div>
        <img class="selfie" src="${shot.url}" alt="The selfie you just took">
        <p class="error" id="selfie-err" role="alert" hidden></p>
        <button class="btn btn-primary" type="button" data-selfie="send"><svg aria-hidden="true"><use href="#i-mail"/></svg>Send to ${first}</button>
        <button class="btn btn-secondary" type="button" data-selfie="take"><svg aria-hidden="true"><use href="#i-camera"/></svg>Take another</button>
        <button class="btn btn-secondary" type="button" data-selfie="drop">Never mind</button>`;
      return;
    }
    if (SITE.selfie_sent) {
      card.innerHTML = `<div class="section-title"><h3 tabindex="-1">Your selfie is on its way</h3></div>
        <p>You sent it to ${first} on ${fmtLong(isoDate(SITE.selfie_sent))}. ${first} will send you the drawing to approve before anyone sees it.</p>
        <p class="muted">Changed your mind, or have a better picture? Write to ${first} at ${write}.</p>`;
      return;
    }
    const take = selfieCamera && deviceKind() !== 'computer';
    card.innerHTML = `<div class="section-title"><h3 tabindex="-1">Would you like a drawn portrait?</h3><p class="muted">A portrait beside your name helps members put a face to it. Portraits are appreciated, but entirely optional. ${first} turns a selfie into a drawing in the club's style, with nothing from the room behind you.</p></div>
      <p>Stand three or four feet back from a window (north-facing, if possible) that doesn't get direct sun, facing it. ${deviceKind() === 'computer' ? "A computer's camera is too low and too wide for this, so use a phone or tablet. Hold it" : `Hold your ${deviceKind()}`} at arm's length, straight in front of your eyes, and zoom in until your head is about half the width of the screen.</p>
      ${take ? `<button class="btn btn-primary" type="button" data-selfie="take"><svg aria-hidden="true"><use href="#i-camera"/></svg>Take a selfie</button>
      <p class="error" id="selfie-err" role="alert" hidden></p>
      <p>You'll see the picture first, and nothing is sent until you say so. ${first} will send you the drawing to approve before anyone else sees it. Or email a picture you already have to ${first} at <a class="email" href="${mailto}">${esc(c.email)}</a>.</p>`
      : `<a class="btn btn-primary" href="${mailto}"><svg aria-hidden="true"><use href="#i-mail"/></svg>Email your selfie to ${first}</a>
      <p>Or write to ${first} at ${write}. ${first} will send you the drawing to approve before anyone sees it.</p>`}`;
  };

  /* ---------- Taking the selfie here (owner, 2026-12-21) ----------
     The phone's own camera app opens, asked for the front camera. The picture stays on the phone until
     they tap Send. Then the server emails it to the role holder and doesn't store it. */
  let shot = null, selfieCamera = false;  // shot: { blob, url }, waiting to be looked at
  onCamera(yes => { selfieCamera = yes; if (ME && !shot) renderPicture(); });
  const dropShot = () => { if (shot) URL.revokeObjectURL(shot.url); shot = null; };
  // Make it small before showing or sending it: phone photos are 3 to 12 MB, and a meeting's Wi-Fi is slow.
  const shrink = async file => {
    const url = URL.createObjectURL(file);
    try {
      const img = new Image();
      img.src = url; await img.decode();
      const k = Math.min(1, 2048 / Math.max(img.naturalWidth, img.naturalHeight));
      const cv = document.createElement('canvas');
      cv.width = Math.round(img.naturalWidth * k); cv.height = Math.round(img.naturalHeight * k);
      cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
      return await new Promise(done => cv.toBlob(done, 'image/jpeg', 0.9)) || file;
    } finally { URL.revokeObjectURL(url); }
  };
  const selfieErr = text => { const e = $('#selfie-err'); if (e) { e.textContent = text; e.hidden = !text; } };
  const selfieShow = () => {
    renderPicture();
    const h = $('#picture-card h3');
    h.focus({ preventScroll: true });
    $('#picture-card').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  };
  const selfieTake = () => {
    const input = document.createElement('input');
    input.type = 'file'; input.accept = 'image/*'; input.setAttribute('capture', 'user');
    input.onchange = async () => {
      const f = input.files[0];
      if (!f) return;
      try { const blob = await shrink(f); dropShot(); shot = { blob, url: URL.createObjectURL(blob) }; }
      catch (e) { return selfieErr("That picture couldn't be opened. Please take another."); }
      selfieShow();
    };
    input.click();
  };
  const selfieSend = async b => {
    const label = b.innerHTML;
    $$('#picture-card button').forEach(x => { x.disabled = true; });
    b.textContent = 'Sending, please wait'; selfieErr('');
    const fd = new FormData();
    fd.append('file', shot.blob, 'selfie.jpg');
    try {
      const r = await fetch('/api/selfie', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrfToken() }, body: fd });
      let j = {};
      try { j = await r.json(); } catch (e) {}
      if (!r.ok) throw new Error(j.error || "The picture didn't send. Please try again.");
      dropShot(); SITE.selfie_sent = j.sent;
      selfieShow();
      toast('Sent.');
    } catch (e) {
      $$('#picture-card button').forEach(x => { x.disabled = false; });
      b.innerHTML = label;
      selfieErr(e instanceof TypeError ? "We couldn't reach the club's server. Check your connection and try again." : e.message);
    }
  };
  $('#picture-card').addEventListener('click', e => {
    const b = e.target.closest('[data-selfie]');
    if (!b) return;
    if (b.dataset.selfie === 'take') selfieTake();
    if (b.dataset.selfie === 'send') selfieSend(b);
    if (b.dataset.selfie === 'drop') { dropShot(); selfieShow(); }
  });
  // The whole picture, opened from a round one.
  let faceFrom = null;
  const closeFace = () => { $('#face-scrim').hidden = true; $('#face-img').removeAttribute('src'); if (faceFrom) faceFrom.focus(); faceFrom = null; };
  document.addEventListener('click', e => {
    const b = e.target.closest('[data-face]');
    if (!b) return;
    faceFrom = b;
    $('#face-img').src = faceSrc(b.dataset.face, 'l');
    $('#face-img').alt = `Portrait of ${b.dataset.faceName}`;
    $('#face-title').textContent = b.dataset.faceName;
    $('#face-scrim').hidden = false;
    $('#face-close').focus();
  });
  $('#face-close').addEventListener('click', closeFace);
  $('#face-scrim').addEventListener('click', e => { if (e.target.id === 'face-scrim') closeFace(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#face-scrim').hidden) closeFace(); });
  // A picture that can't load (taken down a moment ago, or the connection dropped) leaves a plain
  // circle in its place, so the rows stay lined up.
  document.addEventListener('error', e => {
    const t = e.target;
    if (!(t instanceof HTMLImageElement) || !t.hasAttribute('data-face-img')) return;
    const box = t.closest('.face');
    t.remove();
    if (box && box.tagName === 'BUTTON') box.disabled = true;
  }, true);
