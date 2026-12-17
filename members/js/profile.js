  /* ---------- PROFILE ---------- */
  const profile = {
    contact: { name: 'Robert Hennessey', nickname: 'Bob', email: 'bob.hennessey@example.com', phone: '(623) 555-0182' },
    addresses: [
      { tag: 'Winter home in Arizona', icon: 'i-home', line1: '8742 W Calle Lejos', line2: '', city: 'Peoria', state: 'AZ', zip: '85383' },
      { tag: 'Summer address', icon: 'i-pine', season: 'Summer Away', line1: '1180 N Lakeshore Dr', line2: 'Unit 4', city: 'Bayfield', state: 'WI', zip: '54814' }
    ]
  };
  const editing = { contact: false, addr: [false, false], confirmRemove: false };
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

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
  let dirty = false;  // a change not yet saved (saving starts by itself; see saveProfile)
  const markDirty = () => saveSoon();

  const field = (id, label, val, attrs = '', optional = false) =>
    `<div class="field"><label for="${id}">${label}${optional ? ' <span class="optional">(optional)</span>' : ''}</label><input class="input" id="${id}" value="${esc(val)}" ${attrs}></div>`;

  const renderContact = () => {
    const c = profile.contact, el = $('#contact-card');
    if (!editing.contact) {
      el.innerHTML = `
        <div class="card-head"><h3>Contact info</h3><button class="btn btn-ghost" type="button" data-act="edit-contact"><svg aria-hidden="true"><use href="#i-pen"/></svg>Edit</button></div>
        <div class="kv">
          <div class="row"><span class="k">Full name</span><span class="v">${esc(c.name)}</span></div>
          <div class="row"><span class="k">Nickname</span><span class="v">${esc(c.nickname) || '<span class="muted">None</span>'}</span></div>
          <div class="row"><span class="k">Email address</span><span class="v"><span class="num">${esc(c.email)}</span>${sharedWith() ? `<br><span class="muted">You share it with ${esc(sharedWith())}.</span>` : ''}</span></div>
          <div class="row"><span class="k">Phone number</span><span class="v num">${esc(c.phone) || '<span class="muted">None</span>'}</span></div>
        </div>${pendingEmailBox()}`;
    } else {
      el.innerHTML = `
        <div class="card-head"><h3>Edit contact info</h3></div>
        <div class="stack">
          ${field('pc-name', 'Full name', c.name, 'autocomplete="name"')}
          ${field('pc-nick', 'Nickname', c.nickname, 'autocomplete="nickname"', true)}
          ${field('pc-email', 'Email address', c.email, 'type="email" inputmode="email" autocomplete="email"')}
          ${sharedWith() ? `<p class="muted">You share this address with ${esc(sharedWith())}. To use one of your own, type it here.</p>` : ''}
          ${field('pc-phone', 'Phone number', c.phone, 'type="tel" inputmode="tel" autocomplete="tel"')}
          <div class="btn-row">
            <button class="btn btn-primary" type="button" data-act="done-contact">Done</button>
            <button class="btn btn-secondary" type="button" data-act="cancel-contact">Cancel</button>
          </div>
        </div>`;
      $('#pc-name').focus();
    }
  };

  // A new email address waits for the code we sent to it (DESIGN.md D14), right here on the card.
  const pendingEmailBox = () => {
    const to = ME && ME.email_pending;
    if (!to) return '';
    return `
      <div class="stack" style="margin-top:16px" data-email-pending>
        <div class="notice"><svg aria-hidden="true"><use href="#i-mail"/></svg><span>To finish changing your email address, type the 6-digit code we sent to <b>${esc(to)}</b>. Until then, the club keeps using ${esc(ME.email)}.</span></div>
        ${field('pc-code', 'Code from the email', '', 'inputmode="numeric" autocomplete="one-time-code" maxlength="7"')}
        <div class="btn-row">
          <button class="btn btn-primary" type="button" data-act="email-confirm">Use my new address</button>
          <button class="btn btn-secondary" type="button" data-act="email-resend">Send the code again</button>
          <button class="btn btn-secondary" type="button" data-act="email-cancel">Keep my old address</button>
        </div>
      </div>`;
  };
  const addrText = a => `${esc(a.line1)}${a.line2 ? ', ' + esc(a.line2) : ''}<br>${esc(a.city)}, ${esc(a.state)} ${esc(a.zip)}`;
  const seasonOptions = (sel) => [
    ['Summer Away', 'Winter AZ / Summer Away', 'Here October to April, away May to September'],
    ['Winter Away', 'Summer AZ / Winter Away', 'Away during the cooler months'],
    ['Occasional', 'Occasional / year-round', 'Cabin, family home or business address']
  ].map(([v, t, s]) => `<button type="button" class="seg-option" role="radio" aria-checked="${v === sel}" data-season="${v}"><span class="dot"></span><span><b>${t}</b><span class="sub">${s}</span></span></button>`).join('');

  // Which address is the Arizona home the drive times start from (as on the server, server/club/geo.py).
  const azIndex = () => profile.addresses.findIndex(a => ['AZ', 'ARIZONA', ''].includes(String(a.state || '').trim().toUpperCase()) && (a.line1 || a.zip));
  // Said on the address itself, so a member who saves one we can't find hears about it here.
  const HOME_NOTE = {
    'not-found': `Your address is saved. Our map service didn't recognize it, so a club officer will place it on the map for you soon, and then drive times to other members will work. If the house number or street is wrong, please correct it here.`,
    'unchecked': `We couldn't reach the map service to look up this address. We'll try again soon.`
  };
  /* ---------- Your household (DESIGN.md D25) ----------
     The leader adds and removes the people at home; each gets their own card and Profile. */
  const hh = { adding: false, confirm: null, share: false };
  // A household member who uses their leader's email address: the leader's first name.
  const sharedWith = () => ME && ME.shares_email && ME.household && ME.household.leader ? ME.household.leader.first : '';
  const renderHousehold = () => {
    const el = $('#household-card'), h = ME && ME.household;
    el.hidden = !h || (!h.leader && !h.members.length && !h.can_add);
    if (el.hidden) return;
    if (h.leader) {
      const L = h.leader;
      el.innerHTML = `<div class="card-head"><h3>Your household</h3></div>
        ${L.portrait ? `<div class="hh-who"><button type="button" class="face" data-face="${esc(L.portrait)}" data-face-name="${esc(L.name)}" aria-label="Show ${esc(L.first)}'s portrait larger">${faceImg(L.portrait)}</button><p><b>${esc(L.name)}</b></p></div>` : ''}
        <p>Your membership comes with ${esc(h.leader.name)}'s. ${esc(h.leader.first)} renews for your household and holds its one vote. If you'd like your own membership and vote, ask ${esc(h.leader.first)} to remove you, then join on the Join tab.</p>`;
      return;
    }
    const rows = h.members.map(m => `
      <div class="addr-card">
        <div class="hh-who">${m.portrait ? `<button type="button" class="face" data-face="${esc(m.portrait)}" data-face-name="${esc(m.name)}" aria-label="Show ${esc(m.name.split(' ')[0])}'s portrait larger">${faceImg(m.portrait)}</button>` : ''}<p class="addr-text"><b>${esc(m.name)}</b><br>${m.shares_email ? 'Uses your email address' : `<span class="num">${esc(m.email)}</span>`}</p></div>
        ${hh.confirm === m.id ? `
          <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Remove ${esc(m.name)} from your household? Their membership ends, and we'll let them know by email.</span></div>
          <div class="btn-row">
            <button class="btn btn-danger" type="button" data-act="hh-remove-yes" data-id="${m.id}">Yes, remove them</button>
            <button class="btn btn-secondary" type="button" data-act="hh-remove-no">Keep them</button>
          </div>` : `<div class="btn-row"><button class="btn btn-secondary" type="button" data-act="hh-remove" data-id="${m.id}">Remove from household</button></div>`}
      </div>`).join('');
    const form = hh.adding ? `
      <div class="addr-card stack">
        ${field('hh-name', 'Full name', '', 'autocomplete="off"')}
        <div class="toggle-row" data-act="hh-share">
          <div class="txt" id="hh-share-lbl"><b>Uses my email address</b><span>For someone who reads email in the same inbox as you. When either of you signs in, the app asks who's using it.</span></div>
          <button type="button" class="switch" role="switch" aria-checked="${hh.share}" aria-labelledby="hh-share-lbl" id="hh-share"><span class="state on" aria-hidden="true">ON</span><span class="state off" aria-hidden="true">OFF</span></button>
        </div>
        <div class="stack" id="hh-email-wrap"${hh.share ? ' hidden' : ''}>
          ${field('hh-email', 'Their email address', '', 'type="email" inputmode="email" autocomplete="off"')}
          <p class="muted">It's how they sign in. We'll send them a code to get started.</p>
        </div>
        ${field('hh-phone', 'Phone number', '', 'type="tel" inputmode="tel" autocomplete="off"', true)}
        <p class="error" role="alert" id="hh-err" hidden></p>
        <div class="btn-row">
          <button class="btn btn-primary" type="button" data-act="hh-add-done">Add them</button>
          <button class="btn btn-secondary" type="button" data-act="hh-add-cancel">Cancel</button>
        </div>
      </div>` : h.can_add && h.members.length < h.max
        ? '<button class="btn btn-secondary" type="button" data-act="hh-add"><svg aria-hidden="true"><use href="#i-plus"/></svg>Add someone at home</button>'
        : h.can_add ? '' : '<p class="muted">Once your membership is current, you can add the people at home here.</p>';
    el.innerHTML = `<div class="card-head"><h3>Your household</h3></div>
      <div class="stack">
        <p class="muted">One membership covers your spouse, partner or family at home. Each person gets their own club card and Profile, and can use your email address or their own. There are no extra dues, and you keep the household's one vote.</p>
        ${rows}${form}
      </div>`;
    if (hh.adding) $('#hh-name').focus();
  };
  $('#household-card').addEventListener('click', async e => {
    const b = e.target.closest('[data-act]');
    if (!b) return;
    const act = b.dataset.act;
    if (act === 'hh-share') {  // flip in place: redrawing would lose what's been typed
      hh.share = !hh.share;
      $('#hh-share').setAttribute('aria-checked', String(hh.share));
      $('#hh-email-wrap').hidden = hh.share;
      return;
    }
    if (act === 'hh-add') { hh.adding = true; hh.confirm = null; hh.share = false; }
    if (act === 'hh-add-cancel') hh.adding = false;
    if (act === 'hh-remove') hh.confirm = Number(b.dataset.id);
    if (act === 'hh-remove-no') hh.confirm = null;
    if (act === 'hh-add-done') {
      b.disabled = true;
      try {
        const r = await api('household/add', { name: $('#hh-name').value, email: hh.share ? '' : $('#hh-email').value, shared: hh.share, phone: $('#hh-phone').value });
        ME.household = r.household; hh.adding = false;
        toast(!r.emailed ? `Added ${r.name}. Our email didn't go out, so they can sign in with ${r.shared ? 'your' : 'their'} email address on the Sign in screen.`
          : r.shared ? `Added. We sent ${r.name} a sign-in code at your email address.` : `Added. We emailed ${r.name} a code to sign in.`);
      } catch (err) {
        b.disabled = false;
        $('#hh-err').textContent = err.message; $('#hh-err').hidden = false;
        return;  // keep what was typed, with the reason under it
      }
    }
    if (act === 'hh-remove-yes') {
      try { const r = await api('household/remove', { id: Number(b.dataset.id) }); ME.household = r.household; hh.confirm = null; toast('Removed. We let them know by email.'); }
      catch (err) { toast(err.message); }
    }
    renderHousehold();
  });

  const renderAddresses = () => {
    if (profile.addresses[0]) profile.addresses[0].tag = primaryTag(profile.addresses[1] && profile.addresses[1].season);
    const el = $('#address-card');
    const parts = [`<div class="card-head"><h3>Addresses</h3></div><div class="stack">`];
    // A household lives at its leader's addresses (DESIGN.md D25): a household member sees them
    // with no way to change them, and the leader is told that a change reaches everyone.
    const lead = ME && ME.household && ME.household.leader;
    if (lead) {
      parts.push(`<p class="muted">Your household shares ${esc(lead.first)}'s addresses. To change them, ask ${esc(lead.first)} to update their Profile.</p>`);
      profile.addresses.forEach(a => parts.push(`
          <div class="addr-card">
            <span class="addr-tag"><svg aria-hidden="true"><use href="#${a.icon}"/></svg>${esc(a.tag)}</span>
            <p class="addr-text">${addrText(a)}</p>
          </div>`));
      if (!profile.addresses.length) parts.push(`<p class="muted">${esc(lead.first)} hasn't added an address yet.</p>`);
      parts.push('</div>');
      el.innerHTML = parts.join('');
      return;
    }
    if (ME && ME.household && ME.household.members && ME.household.members.length && profile.addresses.length) {
      parts.push(`<p class="muted">Your household shares these addresses, so a change here changes theirs too.</p>`);
    }
    profile.addresses.forEach((a, i) => {
      if (!editing.addr[i]) {
        parts.push(`
          <div class="addr-card">
            <span class="addr-tag"><svg aria-hidden="true"><use href="#${a.icon}"/></svg>${esc(a.tag)}</span>
            <p class="addr-text">${addrText(a)}</p>
            ${ME && HOME_NOTE[ME.home] && i === azIndex() && !dirty ? `<div class="notice" data-home-note><svg aria-hidden="true"><use href="#i-info"/></svg><span>${HOME_NOTE[ME.home]}</span></div>` : ''}
            ${i === 1 && editing.confirmRemove ? `
              <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Remove this second address? Your Arizona address stays.</span></div>
              <div class="btn-row">
                <button class="btn btn-danger" type="button" data-act="remove-yes">Yes, remove it</button>
                <button class="btn btn-secondary" type="button" data-act="remove-no">Keep it</button>
              </div>` : `
              <div class="btn-row">
                <button class="btn btn-secondary" type="button" data-act="edit-addr" data-i="${i}"><svg aria-hidden="true"><use href="#i-pen"/></svg>Edit address</button>
                ${i === 1 ? '<button class="btn btn-danger" type="button" data-act="remove-addr">Remove second address</button>' : ''}
              </div>`}
          </div>`);
      } else {
        parts.push(`
          <div class="addr-card">
            <span class="addr-tag"><svg aria-hidden="true"><use href="#${a.icon}"/></svg>${esc(a.tag)}</span>
            ${i === 1 ? `<div class="field"><span class="label" id="pa-season-lbl">When do you use this address?</span><div class="seg-stack" role="radiogroup" aria-labelledby="pa-season-lbl" data-season-group="p">${seasonOptions(a.season)}</div></div>` : ''}
            ${field(`pa${i}-l1`, 'Street address', a.line1, 'autocomplete="address-line1"')}
            ${field(`pa${i}-l2`, 'Apt, suite or unit', a.line2, 'autocomplete="address-line2"', true)}
            ${field(`pa${i}-city`, 'City', a.city, 'autocomplete="address-level2"')}
            ${field(`pa${i}-state`, 'State', a.state, 'autocomplete="address-level1"')}
            ${field(`pa${i}-zip`, 'ZIP code', a.zip, 'inputmode="numeric" autocomplete="postal-code"')}
            <div class="btn-row">
              <button class="btn btn-primary" type="button" data-act="done-addr" data-i="${i}">Done</button>
              <button class="btn btn-secondary" type="button" data-act="cancel-addr" data-i="${i}">Cancel</button>
            </div>
          </div>`);
      }
    });
    if (!profile.addresses.length) {
      parts.push(`<p class="muted">The club doesn't have your address yet.</p><button class="btn btn-secondary" type="button" data-act="add-home"><svg aria-hidden="true"><use href="#i-plus"/></svg>Add your address</button>`);
    } else if (profile.addresses.length < 2) {
      parts.push(`<button class="btn btn-secondary" type="button" data-act="add-addr"><svg aria-hidden="true"><use href="#i-plus"/></svg>Add a second / snowbird address</button>`);
    }
    parts.push('</div>');
    el.innerHTML = parts.join('');
    const grp = $('[data-season-group="p"]', el);
    if (grp) wireSeason(grp, s => { grp.dataset.picked = s; });
  };

  $('#contact-card').addEventListener('click', async e => {
    const act = e.target.closest('[data-act]')?.dataset.act;
    if (!act) return;
    if (act === 'email-confirm' || act === 'email-resend' || act === 'email-cancel') {
      const b = e.target.closest('button');
      b.disabled = true;
      try {
        const to = ME.email_pending;
        const r = act === 'email-confirm' ? await api('profile/email/confirm', { code: $('#pc-code').value })
          : act === 'email-cancel' ? await api('profile/email/cancel', {})
          : await api('profile', { email: to });
        ME = r.person;
        profile.contact.email = ME.email;
        renderContact();
        toast(act === 'email-confirm' ? `Done. The club will use ${ME.email} for you from now on.`
          : act === 'email-cancel' ? `Kept ${ME.email}. The code we sent won't work now.`
          : `We sent a new code to ${to}.`);
        if (act === 'email-resend') $('#pc-code')?.focus();
      } catch (err) { toast(err.message); b.disabled = false; }
      return;
    }
    if (act === 'edit-contact') editing.contact = true;
    if (act === 'cancel-contact') editing.contact = false;
    if (act === 'done-contact' && !phoneOk($('#pc-phone').value)) {
      // Said beside the box, and the card stays open with what was typed (ux-review rule 3).
      const box = $('#pc-phone');
      box.setAttribute('aria-invalid', 'true');
      let msg = $('#pc-phone-err');
      if (!msg) { box.insertAdjacentHTML('afterend', '<p class="error" id="pc-phone-err" role="alert"></p>'); msg = $('#pc-phone-err'); }
      msg.textContent = PHONE_PROBLEM;
      box.focus();
      return;
    }
    if (act === 'done-contact') {
      Object.assign(profile.contact, { name: $('#pc-name').value.trim(), nickname: $('#pc-nick').value.trim(), email: $('#pc-email').value.trim(), phone: $('#pc-phone').value.trim() });
      editing.contact = false; saveNow('Saved.');
      $('#profile-title').textContent = `Hello, ${profile.contact.nickname || profile.contact.name.split(' ')[0]}`;
    }
    renderContact();
  });

  $('#address-card').addEventListener('click', e => {
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    const act = btn.dataset.act, i = Number(btn.dataset.i);
    if (act === 'edit-addr') { editing.addr[i] = true; editing.confirmRemove = false; }
    if (act === 'cancel-addr') {
      editing.addr[i] = false;
      if (profile.addresses[i]._new) { profile.addresses.splice(i, 1); }
    }
    if (act === 'done-addr') {
      const a = profile.addresses[i];
      Object.assign(a, { line1: $(`#pa${i}-l1`).value.trim(), line2: $(`#pa${i}-l2`).value.trim(), city: $(`#pa${i}-city`).value.trim(), state: $(`#pa${i}-state`).value.trim().toUpperCase(), zip: $(`#pa${i}-zip`).value.trim() });
      if (i === 1) {
        const picked = $('[data-season-group="p"] [aria-checked="true"]')?.dataset.season || a.season;
        a.season = picked; a.tag = seasonTag(picked);
      }
      if (!a.line1 || !a.city) { toast('Your address isn\'t saved yet. Please add at least a street and city.'); return; }
      delete a._new; editing.addr[i] = false; saveNow('address');
    }
    if (act === 'remove-addr') editing.confirmRemove = true;
    if (act === 'remove-no') editing.confirmRemove = false;
    if (act === 'remove-yes') { profile.addresses.splice(1, 1); editing.addr[1] = false; editing.confirmRemove = false; saveNow('Second address removed.'); }
    if (act === 'add-home') {
      profile.addresses.push({ tag: 'Home in Arizona', icon: 'i-home', line1: '', line2: '', city: '', state: 'AZ', zip: '', _new: true });
      editing.addr[0] = true;
    }
    if (act === 'add-addr') {
      profile.addresses.push({ tag: 'Summer address', icon: 'i-pine', season: 'Summer Away', line1: '', line2: '', city: '', state: '', zip: '', _new: true });
      editing.addr[1] = true;
    }
    renderAddresses();
    if (act === 'edit-addr' || act === 'add-addr' || act === 'add-home') $(`#pa${act === 'add-addr' ? 1 : act === 'add-home' ? 0 : i}-l1`)?.focus();
  });

  const note = $('#p-note');
  const countNote = () => $('#p-note-count').textContent = `${note.value.length} / 500 characters`;
  // The note saves when the member leaves the box, or with its own button, which shows only
  // while there's something to save. Never on each keystroke: a save mid-sentence is no help.
  const noteChanged = () => note.value !== ((ME && ME.system_note) || '');
  note.addEventListener('input', () => { countNote(); $('#p-note-save').hidden = !noteChanged(); });
  note.addEventListener('change', () => { if (noteChanged()) saveNow(); });
  $('#p-note-save').addEventListener('click', () => saveNow('Saved.'));

  /* (sign-in lives in the LIVE section below) */
