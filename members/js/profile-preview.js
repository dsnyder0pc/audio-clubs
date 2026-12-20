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
  // Members email a selfie to whoever holds the PORTRAIT_ROLE role (the Secretary for now), who sends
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
    card.innerHTML = `<div class="section-title"><h3>Would you like a drawn portrait?</h3><p class="muted">A portrait beside your name helps members put a face to it. Portraits are appreciated, but entirely optional. ${esc(c.first)} turns a selfie into a drawing in the club's style, with nothing from the room behind you.</p></div>
      <p>Stand three or four feet back from a window (north-facing, if possible) that doesn't get direct sun, facing it. ${deviceKind() === 'computer' ? "A computer's camera is too low and too wide for this, so use a phone or tablet. Hold it" : `Hold your ${deviceKind()}`} at arm's length, straight in front of your eyes, and zoom in until your head is about half the width of the screen.</p>
      <a class="btn btn-primary" href="${mailto}"><svg aria-hidden="true"><use href="#i-mail"/></svg>Email your selfie to ${esc(c.first)}</a>
      <p>Or write to ${esc(c.first)} at <span class="num email">${esc(c.email)}</span>. ${esc(c.first)} will send you the drawing to approve before anyone sees it.</p>`;
  };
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
