  /* ---------- One member, as another member sees them ----------
     Used by Club members (the Members tab), the sharing preview in My Profile, and a scanned card. */
  // Past an hour, whole hours read more easily than "Under 135 minutes".
  // Past an hour, up to the next half hour (owner, 2026-12-13): 2 h 16 min reads "Under 2½ hours away".
  const driveText = mins => {
    if (mins <= 60) return `Under ${Math.ceil(mins / 5) * 5} minutes away`;
    const halves = Math.ceil(mins / 30), whole = Math.floor(halves / 2);
    return `Under ${halves % 2 ? `${whole}½` : whole} hours away`;
  };
  const listJoin = arr => arr.length < 2 ? arr.join('') : `${arr.slice(0, -1).join(', ')} and ${arr.at(-1)}`;
  // A member's portrait (DESIGN.md D27). The server sends a portrait only to people who may see
  // that member's name. `large` gives the button that opens the whole picture.
  const faceSrc = (token, size = 's') => `/api/portrait/${encodeURIComponent(token)}/${size}`;
  const faceImg = (token, size = 's') => `<img src="${faceSrc(token, size)}" alt="" width="64" height="64" decoding="async" data-face-img>`;
  // compact: a row on the Members tab, which opens the full card in the member panel (D32).
  const tapWord = () => matchMedia('(pointer: coarse)').matches ? 'Tap' : 'Click';
  // What kind of device this is, for words and for what a phone number can do here (D34).
  const deviceKind = () => !matchMedia('(pointer: coarse)').matches ? 'computer' : Math.min(screen.width, screen.height) >= 600 ? 'tablet' : 'phone';
  const STAR = '<svg class="fc-star" role="img" aria-label="One of your people"><use href="#i-star"/></svg>';
  const finderCard = (m, highlight = new Set(), compact = false) => {
    const mine = !!m.id && !m.preview;  // one of this member's people (D33)
    const initials = m.name.split(/\s+/).filter(w => /^[A-Z]/.test(w)).map(w => w[0]).slice(0, 2).join('');
    if (compact) {
      // Two parts side by side (owner, 2026-12-16): a small face always opens the big picture,
      // as everywhere else; the name and the rest open the member's panel. Initials have no
      // picture behind them, so they're plain.
      const face = m.portrait
        ? `<button type="button" class="face" data-face="${esc(m.portrait)}" data-face-name="${esc(m.name)}" aria-label="Show ${esc(m.first)}'s portrait larger">${faceImg(m.portrait)}</button>`
        : `<span class="avatar" aria-hidden="true">${esc(initials)}</span>`;
      const chips = m.interests.map(i => `<span class="chip${highlight.has(i) ? ' match' : ''}">${esc(i)}</span>`).join('');
      const drive = m.mins != null ? driveText(m.mins) : 'Drive time not known yet';
      // The star sits inside the button that opens the panel, so a tap on it does what a tap on the name does.
      return `<div class="finder-row finder-card${mine ? ' starred' : ''}">${face}
        <button type="button" class="fc-open" data-pid="${Number(m.pid)}">${mine ? STAR : ''}
          <span class="fc-text"><b class="fc-name">${esc(m.name)}</b><span class="fc-sub num">${m.away ? `${esc(m.away)}. ${drive} when home.` : drive}</span>${m.note ? `<span class="fc-mynote">Your note: ${esc(m.note.split('\n')[0])}</span>` : ''}${chips ? `<span class="chips">${chips}</span>` : ''}</span>
          <svg class="chev" aria-hidden="true"><use href="#i-arrow-r"/></svg>
        </button>
      </div>`;
    }
    const face = m.portrait
      ? `<button type="button" class="face" data-face="${esc(m.portrait)}" data-face-name="${esc(m.name)}" aria-label="Show ${esc(m.first)}'s portrait larger">${faceImg(m.portrait)}</button>`
      : `<div class="avatar" aria-hidden="true">${esc(initials)}</div>`;
    const chips = m.interests.map(i => `<span class="chip${highlight.has(i) ? ' match' : ''}">${esc(i)}</span>`).join('');
    const drive = m.mins != null ? driveText(m.mins) : m.preview ? 'Your drive time, rounded up to 5 minutes' : 'Drive time not known yet';
    const sub = m.away ? `${esc(m.away)}. ${drive} when home.` : drive;
    // Buttons only where they work (D34): Call and Text on a phone. On a tablet or computer the number
    // is shown to copy, and on a computer the email address too, since a link there may open nothing.
    const dev = deviceKind(), digits = m.phone ? m.phone.replace(/[^0-9+]/g, '') : '';
    const buttons = [], lines = [];
    if (m.email && dev !== 'computer') buttons.push(`<a class="btn btn-secondary" href="mailto:${esc(m.email)}"><svg aria-hidden="true"><use href="#i-mail"/></svg> Email ${esc(m.first)}</a>`);
    else if (m.email) lines.push(`<p class="fc-contact"><span>Email:</span> <b>${esc(m.email)}</b></p>`);
    if (m.phone && dev === 'phone') {
      buttons.push(`<a class="btn btn-secondary" href="tel:${esc(digits)}"><svg aria-hidden="true"><use href="#i-phone"/></svg> Call ${esc(m.first)}</a>`);
      if (m.texts) buttons.push(`<a class="btn btn-secondary" href="sms:${esc(digits)}"><svg aria-hidden="true"><use href="#i-chat"/></svg> Text ${esc(m.first)}</a>`);
    } else if (m.phone) {
      lines.push(`<p class="fc-contact"><span>Phone:</span> <b class="num">${esc(m.phone)}</b>${m.texts ? '<span>. Texts are welcome.</span>' : ''}</p>`);
    }
    const what = { email: 'an email address', phone: 'a phone number' };
    const personal = (m.personal || []).filter(k => what[k]);
    const contact = buttons.length || lines.length
      ? `${buttons.length ? `<div class="btn-row">${buttons.join('')}</div>` : ''}${lines.join('')}${personal.length ? `<p class="fc-personal">${esc(m.first)} shared ${listJoin(personal.map(k => what[k])).replace(' and a', ' and')} with you personally.</p>` : ''}`
      : `<p class="fc-line">${esc(m.first)} hasn't shared an email or phone number. Say hello at the next gathering.</p>`;
    // Save them to this device's contacts (D41): only when they share an email or phone with this
    // member, never a name and face alone, and not in the Profile preview. The server checks the same.
    const save = (m.email || m.phone) && m.pid && !m.preview
      ? `<a class="btn btn-secondary fc-save" href="/api/member/${Number(m.pid)}/contact.vcf" download><svg aria-hidden="true"><use href="#i-profile"/></svg> ${dev === 'computer' ? `Download ${esc(m.first)}'s contact card` : `Save ${esc(m.first)} to my contacts`}</a>`
      : '';
    return `<div class="finder-card${mine ? ' starred' : ''}">${mine ? STAR : ''}
      <div class="fc-head">${face}<div><b class="fc-name">${esc(m.name)}</b><span class="fc-sub num">${sub}</span></div></div>
      ${chips ? `<div class="chips">${chips}</div>` : ''}
      ${m.system ? `<div class="fc-system">${sysHTML(m.system)}</div>` : ''}
      ${m.avail ? `<p class="fc-line">Usually free: ${esc(m.avail)}.</p>` : ''}
      ${contact}
      ${save}
    </div>`;
  };
