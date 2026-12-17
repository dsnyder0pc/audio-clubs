  /* ---------- Members ---------- */
  // Each person is in one filter (DESIGN.md D36): a household member in good standing is under
  // Household, so Current, Renewal due, Grace period, Lifetime, Industry and Household add up to the total.
  const FILTERS = [['current', 'Current'], ['soon', 'Renewal due'], ['grace', 'Grace period'], ['lifetime', 'Lifetime'], ['industry', 'Industry'], ['household', 'Household'], ['lapsed', 'Lapsed'], ['none', 'Not paid'], ['removed', 'Off the roster']];
  let filter = 'soon', memberSeq = 0;
  const renderMembers = async () => {
    const q = $('#member-search').value.trim(), mine = ++memberSeq;
    let r;
    try { r = await api(`sc/people?status=${filter}&q=${encodeURIComponent(q)}`); } catch (e) { return fail(e); }
    if (mine !== memberSeq) return;
    renderTotals(r.totals);
    const shownFilters = FILTERS.filter(([k]) => (k !== 'none' || r.counts.none) && (k !== 'removed' || r.counts.removed));
    $('#status-pills').innerHTML = shownFilters.map(([k, t]) => `<button class="pill" type="button" data-filter="${k}" aria-pressed="${k === filter && !q}"><span class="tick"><svg aria-hidden="true"><use href="#i-check"/></svg></span>${t}<span class="pill-count num">${r.counts[k] || 0}</span></button>`).join('');
    $('#member-list').innerHTML = r.people.length ? r.people.map(p => rowBtn(p)).join('') : `<li class="row-static empty">${q ? 'No one by that name.' : 'No one right now.'}</li>`;
  };
  // How many members the club has (D36): the question the President is asked most.
  const renderTotals = t => {
    if (!t) return;
    const parts = [[t.paying, 'paying dues'], [t.lifetime, 'Lifetime'], [t.industry, 'Industry'], [t.household, t.household === 1 ? 'household member' : 'household members']]
      .filter(([n]) => n).map(([n, w]) => `${n} ${w}`);
    const list = parts.length > 1 ? parts.slice(0, -1).join(', ') + ' and ' + parts[parts.length - 1] : parts.join('');
    $('#mt-total').textContent = `${t.total === 1 ? '1 member' : `${t.total} members`}${list ? `: ${list}` : ''}.`;
    $('#mt-note').textContent = `Paying dues counts members who are current or due to renew${t.grace ? `, and ${t.grace === 1 ? 'the 1 member' : `the ${t.grace} members`} in the 60-day grace period` : ''}. Household members share a membership and its one vote. Lapsed members aren't counted${t.test ? `, and neither ${t.test === 1 ? 'is the 1 test account' : `are the ${t.test} test accounts`}` : ''}.`;
    $('#mt-note').hidden = false;
  };
  $('#status-pills').addEventListener('click', e => {
    const b = e.target.closest('[data-filter]');
    if (!b) return;
    filter = b.dataset.filter;
    $('#member-search').value = '';
    renderMembers();
  });
  let msTimer;
  $('#member-search').addEventListener('input', () => { clearTimeout(msTimer); msTimer = setTimeout(renderMembers, 250); });
  $('#member-list').addEventListener('click', e => { const b = e.target.closest('[data-id]'); if (b) openMember(b.dataset.id); });

  /* Addresses the map service couldn't place, for officers to place by hand (DESIGN.md D13). */
  const mapsLink = a => 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(a);
  const renderMapChecks = async () => {
    if (!ME || !ME.can.edit) { $('#map-card').hidden = true; return; }
    let r;
    try { r = await api('sc/map-checks'); } catch (e) { return; }
    $('#map-card').hidden = !r.people.length;
    const n = r.people.length;
    $('#map-count').textContent = n === 1 ? 'One member\'s address needs a map point before their drive times work.' : `${n} members' addresses need a map point before their drive times work.`;
    $('#map-list').innerHTML = r.people.map(p => `
      <li class="row-static" data-map="${p.id}" style="display:block">
        <div class="stack" style="gap:10px;padding:12px 0">
          <div class="who"><b>${esc(p.name)}</b><span>${esc(p.address)}${p.status === 'unchecked' ? '. The map service didn\'t answer last time.' : ''}</span></div>
          <a class="btn btn-secondary" href="${esc(mapsLink(p.address))}" target="_blank" rel="noopener">Open in Google Maps</a>
          <div class="field"><label for="mp-${p.id}">Map point for ${esc(p.name.split(' ')[0])}</label>
            <input class="input num" id="mp-${p.id}" inputmode="decimal" autocomplete="off" placeholder="33.6375, -112.2401"></div>
          <p class="error" role="alert" hidden></p>
          <div class="btn-row">
            <button class="btn btn-primary" type="button" data-place="${p.id}">Put on the map</button>
            <button class="btn btn-secondary" type="button" data-again="${p.id}">Look it up again</button>
          </div>
        </div>
      </li>`).join('');
  };
  $('#map-toggle').addEventListener('click', () => {
    const open = $('#map-toggle').getAttribute('aria-expanded') !== 'true';
    $('#map-toggle').setAttribute('aria-expanded', String(open));
    $('#map-toggle').textContent = open ? 'Hide them' : 'Show them';
    $('#map-more').hidden = !open;
  });
  $('#map-list').addEventListener('click', async e => {
    const b = e.target.closest('[data-place],[data-again]');
    if (!b) return;
    const id = b.dataset.place || b.dataset.again, li = b.closest('[data-map]'), errEl = li.querySelector('.error');
    const name = li.querySelector('b').textContent;
    const data = b.dataset.place ? { point: $('#mp-' + id).value } : { again: true };
    b.disabled = true; errEl.hidden = true;
    try {
      const r = await api(`sc/person/${id}/map-point`, data);
      if (r.person.status === 'found') { toast(`${name} is on the map now.`); renderMapChecks(); }
      else { errEl.textContent = 'The map service still doesn\'t recognize this address. Paste a map point instead.'; errEl.hidden = false; }
    } catch (err) { errEl.textContent = err.message; errEl.hidden = false; }
    finally { b.disabled = false; }
  });

  /* ---------- A member's record ----------
     Laid out like the member's own Profile tab in the Members app, card for card, so an officer
     changing a record does what the member does (DESIGN.md D24): Contact info and each address
     have Edit, then Done or Cancel; interests save as they're tapped; Lifetime asks first. Officers
     see the Edit buttons; other SC roles see the same cards to read. Each save is one audit entry. */
  // Keep these in step with the same helpers in members/index.html.
  const addrText = a => `${esc(a.line1)}${a.line2 ? ', ' + esc(a.line2) : ''}<br>${esc(a.city)}, ${esc(a.state)} ${esc(a.zip)}`;
  const primaryTag = s => ({ 'Summer Away': 'Winter home in Arizona', 'Winter Away': 'Summer home in Arizona' })[s] || 'Home in Arizona';
  const seasonTag = s => ({ 'Summer Away': 'Summer address', 'Winter Away': 'Winter address', 'Occasional': 'Second address' })[s] || 'Second address';
  const seasonOptions = (sel) => [
    ['Summer Away', 'Winter AZ / Summer Away', 'Here October to April, away May to September'],
    ['Winter Away', 'Summer AZ / Winter Away', 'Away during the cooler months'],
    ['Occasional', 'Occasional / year-round', 'Cabin, family home or business address']
  ].map(([v, t, s]) => `<button type="button" class="seg-option" role="radio" aria-checked="${v === sel}" data-season="${v}"><span class="dot"></span><span><b>${t}</b><span class="sub">${s}</span></span></button>`).join('');
  const pfield = (id, label, val, attrs = '', optional = false) =>
    `<div class="field"><label for="${id}">${label}${optional ? ' <span class="optional">(optional)</span>' : ''}</label><input class="input" id="${id}" value="${esc(val ?? '')}" ${attrs}></div>`;
  const TAP = DEVICE === 'computer' ? 'Click' : 'Tap';

  const openMember = async id => {
    let p;
    try { p = (await api('sc/person/' + id)).person; } catch (e) { return fail(e); }
    let m = p.membership, ed = p.edit;
    // Someone off the roster (DESIGN.md D26) has a record to read, not to change, until they're put back.
    let canEdit = !!ed && !ed.self && m.status !== 'removed';
    const first = p.name.split(' ')[0];
    const editing = { contact: false, addr: [false, false], mem: false, confirmRemove: false, house: false, houseQ: '', confirmPic: false };
    let addrs = [], intTimer = null, changedAny = false, saving = Promise.resolve(), pick = '';
    const loadAddrs = () => { addrs = ((ed && ed.addresses) || []).map(a => ({ ...a })); };
    loadAddrs();
    const v = id => ($('#' + id) ? $('#' + id).value.trim() : '');
    const kv = rows => `<div class="kv">${rows.map(([k, val]) => `<div class="row"><span class="k">${k}</span><span class="v">${val}</span></div>`).join('')}</div>`;
    const none = '<span class="muted">None</span>';
    const editBtn = act => canEdit ? `<button class="btn btn-ghost" type="button" data-m="${act}"><svg aria-hidden="true"><use href="#i-pen"/></svg>Edit</button>` : '';
    const errBox = '<p class="error" role="alert" data-err hidden></p>';
    const showErr = (card, msg) => { const e = $(`#${card} [data-err]`); if (e) { e.textContent = msg || ''; e.hidden = !msg; } };
    const doneCancel = (done, cancel, i = '') => `<div class="btn-row"><button class="btn btn-primary" type="button" data-m="${done}" data-i="${i}">Done</button><button class="btn btn-secondary" type="button" data-m="${cancel}" data-i="${i}">Cancel</button></div>`;
    // The badge says the status; this row gives the date it turns on (ux-review 2026-12-09).
    const when = () => ({ current: () => m.term_end ? ['Member through', fmtLong(m.term_end)] : null, soon: () => ['Renewal date', fmtLong(m.term_end)],
      grace: () => ['Ended', `${fmtLong(m.term_end)}. Grace period until ${fmtLong(m.grace_end)}.`], lapsed: () => ['Ended', fmtLong(m.term_end)],
      none: () => ['Dues', 'None paid yet'] }[m.status] || (() => null))();

    const cards = {
      head: () => {
        const w = when();
        // Officers see the dates on the Membership card below; everyone else sees them here.
        const rows = canEdit ? [] : [...(w ? [[w[0], esc(w[1])]] : []), ['Member since', esc(p.since || 'New')]];
        const off = m.status === 'removed' ? `<div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Off the roster since ${fmtLong(m.removed_on)}. ${esc(m.reason)}.${m.note ? ` ${esc(m.note)}${/[.!?]$/.test(m.note) ? '' : '.'}` : ''}${m.by ? ` Taken off by ${esc(m.by)}.` : ''}${m.erased ? ' Their details were erased.' : ' They can\'t sign in, and their old club card doesn\'t work.'}</span></div>` : '';
        return `<div>${badge(m)}</div>${p.portrait && !p.can_picture ? face(p, 'face-record') : ''}<h2 id="m-name">${esc(p.name)}</h2>${off}${rows.length && m.status !== 'removed' ? kv(rows) : ''}
          ${ed && ed.self ? `<p class="muted">This is you. Change your own details in the Members app. Another officer changes your roles and status.${p.can_picture ? ' Your portrait is added here, in the Portrait card.' : ''}</p>` : ''}`;
      },
      // Only the portrait role (the Secretary for now) adds the drawing the member approved (DESIGN.md D27),
      // their own included. The server says who that is (can_picture).
      pic: () => p.portrait ? `
        <div class="card-head"><h3>Portrait</h3></div>
        ${face(p, 'face-record')}
        <p class="muted">Members who can see ${esc(first)}'s name see this portrait beside it.</p>
        ${editing.confirmPic ? `
          <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Take down ${esc(first)}'s portrait? It's deleted from the club's server. To put it back, add the portrait again.</span></div>
          <div class="btn-row"><button class="btn btn-danger" type="button" data-m="pic-remove-yes">Yes, take it down</button><button class="btn btn-secondary" type="button" data-m="pic-remove-no">Cancel</button></div>` : `
          <div class="btn-row"><button class="btn btn-secondary" type="button" data-m="pic-add">Replace the portrait</button><button class="btn btn-ghost" type="button" data-m="pic-remove">Take it down</button></div>`}
        ${errBox}` : `
        <div class="card-head"><h3>Portrait</h3></div>
        <p class="muted">No portrait yet. Once ${esc(first)} has approved the drawing, add it here. Use the square drawing in the club's style, not the selfie.</p>
        <button class="btn btn-secondary" type="button" data-m="pic-add">Add a portrait</button>
        ${errBox}`,
      contact: () => { const textsSwitch = ME.roles.includes('admin') && ed && !ed.self && p.phone && m.status !== 'removed'; return !editing.contact ? `
        <div class="card-head"><h3>Contact info</h3>${editBtn('edit-contact')}</div>
        ${kv([['Full name', esc(p.name)], ...(ed ? [['Nickname', esc(ed.nickname || '') || none]] : []),
              ['Email address', `${mailLink(p.email)}${p.shares_email && p.household && p.household.leader ? `<br><span class="muted">${esc(p.household.leader.name)}'s address, which they share</span>` : ''}`],
              ['Phone number', p.phone ? `${telLink(p.phone)}${p.texts && !textsSwitch ? '<br><span class="muted">Can get texts</span>' : ''}` : none]])}
        ${textsSwitch ? `
        <div class="toggle-row">
          <div class="txt" id="e-texts-lbl"><b>Their phone can get texts</b><span>${esc(first)} sets this on their Profile. Turn it on for members who already text with club members, to start them off.</span></div>
          <button class="switch" type="button" role="switch" aria-checked="${!!p.texts}" id="e-texts" aria-labelledby="e-texts-lbl"><span class="state on" aria-hidden="true">ON</span><span class="state off" aria-hidden="true">OFF</span></button>
        </div>${errBox}` : ''}` : `
        <div class="card-head"><h3>Edit contact info</h3></div>
        <div class="stack">
          ${pfield('sc-name', 'Full name', p.name, 'autocomplete="off"')}
          ${pfield('sc-nick', 'Nickname', ed.nickname, 'autocomplete="off"', true)}
          ${pfield('sc-email', 'Email address', p.email, 'type="email" inputmode="email" autocomplete="off"')}
          ${p.shares_email ? `<p class="muted">They share this address with ${esc(p.household && p.household.leader ? p.household.leader.name : 'their household')}. Type one of their own to give them their own.</p>` : ''}
          ${pfield('sc-phone', 'Phone number', p.phone, 'type="tel" inputmode="tel" autocomplete="off"')}
          ${errBox}
          ${doneCancel('done-contact', 'cancel-contact')}
        </div>`; },
      addr: () => {
        const parts = ['<div class="card-head"><h3>Addresses</h3></div><div class="stack">'];
        // A household lives at its leader's addresses (DESIGN.md D25): changed on the leader's record.
        const hhLead = p.household && p.household.leader;
        const canEditHere = canEdit && !hhLead;
        if (hhLead) parts.push(`<p class="muted">${esc(first)} shares ${esc(hhLead.name)}'s addresses. Change them on ${esc(hhLead.name)}'s record.</p>`);
        addrs.forEach((a, i) => {
          const icon = i ? 'i-pine' : 'i-home', tag = i ? seasonTag(a.season) : primaryTag(addrs[1] && addrs[1].season);
          if (!editing.addr[i]) {
            parts.push(`
              <div class="addr-card">
                <span class="addr-tag"><svg aria-hidden="true"><use href="#${icon}"/></svg>${esc(tag)}</span>
                <p class="addr-text">${addrText(a)}</p>
                ${!canEditHere ? '' : i === 1 && editing.confirmRemove ? `
                  <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Remove this second address? Their Arizona address stays.</span></div>
                  <div class="btn-row">
                    <button class="btn btn-danger" type="button" data-m="remove-yes">Yes, remove it</button>
                    <button class="btn btn-secondary" type="button" data-m="remove-no">Keep it</button>
                  </div>` : `
                  <div class="btn-row">
                    <button class="btn btn-secondary" type="button" data-m="edit-addr" data-i="${i}"><svg aria-hidden="true"><use href="#i-pen"/></svg>Edit address</button>
                    ${i === 1 ? '<button class="btn btn-danger" type="button" data-m="remove-addr">Remove second address</button>' : ''}
                  </div>`}
              </div>`);
          } else {
            parts.push(`
              <div class="addr-card">
                <span class="addr-tag"><svg aria-hidden="true"><use href="#${icon}"/></svg>${esc(tag)}</span>
                ${i === 1 ? `<div class="field"><span class="label" id="sa-season-lbl">When do they use this address?</span><div class="seg-stack" role="radiogroup" aria-labelledby="sa-season-lbl" data-season-group>${seasonOptions(a.season)}</div></div>` : ''}
                ${pfield(`sa${i}-l1`, 'Street address', a.line1, 'autocomplete="off"')}
                ${pfield(`sa${i}-l2`, 'Apt, suite or unit', a.line2, 'autocomplete="off"', true)}
                ${pfield(`sa${i}-city`, 'City', a.city, 'autocomplete="off"')}
                ${pfield(`sa${i}-state`, 'State', a.state, 'autocomplete="off"')}
                ${pfield(`sa${i}-zip`, 'ZIP code', a.zip, 'inputmode="numeric" autocomplete="off"')}
                ${doneCancel('done-addr', 'cancel-addr', i)}
              </div>`);
          }
        });
        if (!addrs.length) {
          parts.push(`<p class="muted">The club doesn't have their address yet.</p>${canEditHere ? '<button class="btn btn-secondary" type="button" data-m="add-home"><svg aria-hidden="true"><use href="#i-plus"/></svg>Add their address</button>' : ''}`);
        } else if (addrs.length < 2 && canEditHere) {
          parts.push('<button class="btn btn-secondary" type="button" data-m="add-addr"><svg aria-hidden="true"><use href="#i-plus"/></svg>Add a second / snowbird address</button>');
        }
        parts.push(errBox, '</div>');
        return parts.join('');
      },
      // "My system" is the member's own words (DESIGN.md D31): shown here, changed only on their Profile.
      ints: () => (canEdit ? `
        <div class="section-title"><h3>Areas of interest</h3><p class="muted">${TAP} to turn on or off. Other members see these, and ${esc(first)} can change them on their Profile.</p></div>
        <div class="pills" id="e-ints">${(ed.interest_choices || []).map(i => `<button type="button" class="pill" data-int="${esc(i)}" aria-pressed="${(p.interests || []).includes(i)}"><span class="tick" aria-hidden="true"><svg><use href="#i-check"/></svg></span>${esc(i)}</button>`).join('')}</div>
        ${errBox}` : `
        <div class="section-title"><h3>Areas of interest</h3></div>
        <p>${(p.interests || []).length ? esc(p.interests.join(', ')) : '<span class="muted">None picked yet.</span>'}</p>`) +
        (p.system_note ? `<div class="section-title" style="margin-top:16px"><h3>Their system</h3><p class="muted">In ${esc(first)}'s own words, from their Profile. Other members see it too.</p></div>
        <div class="sys-text">${sysHTML(p.system_note)}</div>` : ''),
      mem: () => {
        const w = when();
        // Lifetime and Industry never expire (D36); an old paid term stays on file but isn't shown.
        const through = ed.lifetime || ed.industry ? 'Never expires' : ed.term_end ? fmtLong(ed.term_end) : 'Not set';
        const life = `
          <div class="toggle-row">
            <div class="txt" id="e-life-lbl"><b>Lifetime member</b><span>Granted by a two-thirds vote of the Steering Committee. No dues, never expires.</span></div>
            <button class="switch" type="button" role="switch" aria-checked="${ed.lifetime}" id="e-life" aria-labelledby="e-life-lbl"><span class="state on" aria-hidden="true">ON</span><span class="state off" aria-hidden="true">OFF</span></button>
          </div>
          <div class="toggle-row">
            <div class="txt" id="e-ind-lbl"><b>Industry member</b><span>Bestowed by the Steering Committee on people or organizations devoted to high-end audio or video. No dues and no vote. Never expires.</span></div>
            <button class="switch" type="button" role="switch" aria-checked="${!!ed.industry}" id="e-ind" aria-labelledby="e-ind-lbl"><span class="state on" aria-hidden="true">ON</span><span class="state off" aria-hidden="true">OFF</span></button>
          </div>`;
        return !editing.mem ? `
          <div class="card-head"><h3>Membership</h3>${editBtn('edit-mem')}</div>
          ${kv([...(w && !['Member through', 'Renewal date'].includes(w[0]) ? [[w[0], esc(w[1])]] : []), ['Member since', esc(ed.since || 'New')], ['Member through', esc(p.household && p.household.leader ? `${m.term_end ? fmtLong(m.term_end) : m.status === 'current' ? 'Never expires' : 'Not set'}, with ${p.household.leader.name}'s` : through)], ['Votes', m.votes ? 'Yes' : 'No'], ...(m.welcomed === false ? [['Welcomed', 'Not yet. They see no other members\' names until a welcome call or their first check-in.']] : [])])}
          ${life}${errBox}` : `
          <div class="card-head"><h3>Edit membership</h3></div>
          <div class="stack">
            ${pfield('sc-since', 'Member since (year)', ed.since, 'inputmode="numeric" maxlength="4"')}
            ${pfield('sc-through', 'Member through', ed.term_end, 'type="date"')}
            ${errBox}
            ${doneCancel('done-mem', 'cancel-mem')}
          </div>${life}`;
      },
      // Households (DESIGN.md D25): a member's membership can come with a leader's.
      house: () => {
        const hhRow = (x, note = '') => `<li class="row-static">${face(x)}<div class="who"><button class="linkish" type="button" data-open="${x.id}">${esc(x.name)}</button>${note ? `<span>${note}</span>` : ''}</div></li>`;
        const h = p.household || {}, L = h.leader;
        const pickUI = editing.house ? `
          <div class="field"><label for="hh-q">Whose household? Type their name</label><input class="input" id="hh-q" autocomplete="off" value="${esc(editing.houseQ || '')}"></div>
          <ul class="rows" id="hh-results"></ul>
          <button class="btn btn-secondary" type="button" data-m="house-cancel">Cancel</button>` : '';
        const body = L
          ? `${L.portrait ? `<ul class="rows">${hhRow(L, 'Household leader')}</ul>` : ''}<p>Part of <button class="linkish" type="button" data-open="${L.id}">${esc(L.name)}</button>'s household. ${esc(first)}'s membership comes with ${esc(L.name.split(' ')[0])}'s, with no dues of their own and no vote.</p>
             ${canEdit ? `<button class="btn btn-secondary" type="button" data-m="house-lead">Make ${esc(first)} the household leader</button>
               <button class="btn btn-secondary" type="button" data-m="house-out">Take ${esc(first)} out of the household</button>` : ''}`
          : (h.members || []).length
          ? `<p>Leads a household. Their membership covers:</p><ul class="rows">${(h.members || []).map(x => hhRow(x)).join('')}</ul>`
          : `<p class="muted">Not part of a household.</p>${canEdit && !editing.house ? '<button class="btn btn-secondary" type="button" data-m="house-add">Add to a member\'s household</button>' : ''}`;
        return `<div class="section-title"><h3>Household</h3></div>${body}${pickUI}${errBox}`;
      },
      acts: () => {
        // Renewing is open within RENEW_WINDOW_DAYS of the date (D11), in grace, or lapsed. A sign-in link
        // is always offered too: someone due may only need to get into the app (owner, 2026-12-15).
        const daysLeft = m.term_end ? Math.round((isoDate(m.term_end) - isoDate(ME.today)) / 864e5) : null;
        const due = ['grace', 'lapsed'].includes(m.status) || (m.status === 'soon' && daysLeft !== null && daysLeft <= (ME.renew_window ?? 45));
        const payable = !['lifetime', 'industry', 'removed'].includes(m.status) && ME.can.door;
        const links = ME.can.links && m.status !== 'removed';
        // The main button is what this member's status calls for: a renewal for someone due, in grace or lapsed.
        const main = !due ? '' : links ? 'link' : payable ? 'pay' : '';
        // Right under the name: an officer opening a member who is due usually came to send the renewal.
        return `
          <div class="btn-row">
            ${links && due ? `<button class="btn ${main === 'link' ? 'btn-primary' : 'btn-secondary'}" type="button" data-m="link" data-purpose="renew"><svg aria-hidden="true"><use href="#i-mail"/></svg>Email a renewal link</button>` : ''}
            ${links ? `<button class="btn btn-secondary" type="button" data-m="link" data-purpose=""><svg aria-hidden="true"><use href="#i-mail"/></svg>Email a sign-in link</button>` : ''}
            ${payable ? `<button class="btn ${main === 'pay' ? 'btn-primary' : 'btn-secondary'}" type="button" data-m="pay">Record cash or check</button>` : ''}
          </div>`;
      },
      actions: () => {
        const roles = ed ? `
          <div class="stack" style="gap:8px">
            <h3>Roles</h3>
            ${ed.roles.length ? `<ul class="rows">${ed.roles.map(r => `<li class="row-static role-row"><div class="who"><b>${esc(r.label)}</b></div>${canEdit && !r.fixed ? `<button class="btn btn-secondary" type="button" data-m="end" data-id="${r.id}" data-what="${esc(r.label)}">End role</button>` : ''}</li>`).join('')}</ul>` : '<p class="muted">No Steering Committee role.</p>'}
            ${canEdit ? '<button class="btn btn-secondary" type="button" data-m="give">Give a role</button>' : ''}
          </div>` : '';
        // Off the roster (D26): last before Close, away from the everyday buttons.
        const officer = ed && !ed.self;
        const roster = !officer ? '' : m.status !== 'removed' ? '<button class="btn btn-secondary" type="button" data-m="remove">Remove from the roster</button>'
          : m.erased ? '' : '<button class="btn btn-secondary" type="button" data-m="restore">Put back on the roster</button>';
        return `
          ${roles}
          ${roster}
          <button class="btn btn-secondary" type="button" data-m="close">Close</button>
          <p class="muted">Opening this record was noted in the audit log${canEdit ? ', and so is every change' : ''}.</p>`;
      }
    };
    const draw = (...names) => names.forEach(n => {
      const el = $('#mc-' + n);
      if (!el) return;
      el.innerHTML = cards[n]();
      const grp = n === 'addr' && $('[data-season-group]', el);
      if (grp) $$('.seg-option', grp).forEach(o => o.addEventListener('click', () => $$('.seg-option', grp).forEach(x => x.setAttribute('aria-checked', String(x === o)))));
    });
    // After a save, redraw what isn't open for editing, so nothing being typed is lost.
    const redraw = () => draw(...['head', 'acts', 'pic', 'house', 'actions', !editing.contact && 'contact', !editing.addr.some(Boolean) && 'addr', !editing.mem && 'mem'].filter(Boolean));
    const view = () => {
      $('#member-body').innerHTML = `
        <div class="stack" id="mc-head"></div>
        <div id="mc-acts"></div>
        <div class="card" id="mc-contact"></div>
        ${ed ? '<div class="card" id="mc-addr"></div>' : ''}
        ${p.can_picture ? '<div class="card stack" id="mc-pic"></div>' : ''}
        <div class="card stack" id="mc-ints"></div>
        ${canEdit ? '<div class="card" id="mc-mem"></div>' : ''}
        <div class="card stack" id="mc-house"></div>
        <div class="stack" id="mc-actions"></div>`;
      draw('head', 'acts', 'pic', 'contact', 'addr', 'ints', 'mem', 'house', 'actions');
    };
    const give = () => {
      $('#member-body').innerHTML = `
        <h2 id="m-name">Which role for ${esc(p.name)}?</h2>
        <div class="seg-stack" role="radiogroup" aria-labelledby="m-name">${Object.keys(ROLE_WHAT).map(k => `<button type="button" class="seg-option" role="radio" aria-checked="false" data-pick="${k}"><span class="dot"></span><span><b>${esc(ROLE_NAMES[k])}</b><span class="sub">${esc(ROLE_WHAT[k])}</span></span></button>`).join('')}</div>
        <button class="btn btn-primary" type="button" data-m="grant" disabled>Give this role</button>
        <button class="btn btn-secondary" type="button" data-m="back">Back</button>`;
    };

    // Taking someone off the roster asks why, in this panel (D26). Nothing is sent to them.
    let reason = '';
    const REASON_WHAT = {
      moved: 'They moved away from the area.',
      died: 'They passed away. Nobody is emailed.',
      left: 'They no longer wish to be a member.',
      sc: 'By a decision of the Steering Committee.',
      duplicate: 'Added by mistake, or twice. Their details are erased, and this can\'t be undone.',
      other: 'Please say why in the note below.'
    };
    const removeView = () => {
      const blocked = ed.admin ? `${first} has the Site admin role, which only the server can end.`
        : ed.leads ? `${first} leads a household. Make someone else in it the leader first (open their record, then Household), or take its members out.` : '';
      $('#member-body').innerHTML = blocked ? `
        <h2 id="m-name">Remove ${esc(p.name)} from the roster?</h2>
        <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>${esc(blocked)}</span></div>
        <button class="btn btn-secondary" type="button" data-m="back">Back</button>` : `
        <h2 id="m-name">Remove ${esc(p.name)} from the roster?</h2>
        <p>${esc(first)} will be gone from every list, signed out, and their club card will stop working. Their roles end. Their payments stay in the club's records. The app doesn't email them, so let them know yourself if that's right.</p>
        <div class="field"><span class="label" id="rm-why">Why are they leaving?</span>
          <div class="seg-stack" role="radiogroup" aria-labelledby="rm-why">${ed.reasons.map(r => `<button type="button" class="seg-option" role="radio" aria-checked="${r.key === reason}" data-reason="${r.key}"><span class="dot"></span><span><b>${esc(r.label)}</b><span class="sub">${esc(REASON_WHAT[r.key] || '')}</span></span></button>`).join('')}</div></div>
        <div class="field"><label for="rm-note">A note for the other officers <span class="optional" id="rm-opt">(optional)</span></label><input class="input" id="rm-note" maxlength="200" autocomplete="off"></div>
        <p class="error" role="alert" data-err hidden></p>
        <button class="btn btn-danger" type="button" data-m="remove-go" disabled>Remove from the roster</button>
        <button class="btn btn-secondary" type="button" data-m="back">Back</button>`;
    };
    const removeGo = async b => {
      const err = $('#member-body [data-err]');
      b.disabled = true;
      try {
        const r = await api(`sc/person/${p.id}/remove`, { reason, note: v('rm-note') });
        const name = p.name;
        p = r.person; m = p.membership; ed = p.edit; canEdit = false; changedAny = true;
        if (m.erased) { toast(`${name}'s record is removed and its details erased.`); closeSheets(); return; }
        toast(`${name} is off the roster.`); view(); top();
      } catch (e) { err.textContent = e.message; err.hidden = false; b.disabled = false; }
    };
    const restore = async () => {
      if (!await ask(`Put ${p.name} back on the roster?`, `Their membership is as it was before. They can sign in again with an emailed code, and the app shows their new club card; the old one won't work. Roles they had don't come back.`, 'Put them back')) return;
      try {
        const r = await api(`sc/person/${p.id}/restore`, {});
        p = r.person; m = p.membership; ed = p.edit; canEdit = !!ed && !ed.self; changedAny = true;
        loadAddrs(); toast(`${p.name} is back on the roster.`); view(); top();
      } catch (e) { fail(e); }
    };

    // One save at a time, in order. The reply is the whole record, so the cards redraw from it.
    const send = (card, data) => (saving = saving.then(async () => {
      try {
        const r = await api(`sc/person/${p.id}/edit`, data);
        p = r.person; m = p.membership; ed = p.edit;
        showErr(card, '');
        if (r.changed) changedAny = true;
        return r;
      } catch (err) { showErr(card, err.message); return null; }
    }));
    const cleanAddr = ({ line1, line2, city, state, zip, season }) => ({ line1, line2, city, state, zip, season: season || '' });
    const doneContact = async () => {
      const d = { name: v('sc-name'), nickname: v('sc-nick'), email: v('sc-email'), phone: v('sc-phone') };
      if (d.email !== p.email && !await ask(`Change ${first}'s email address?`,
          `Sign-in codes and club email will go to ${d.email} from now on, instead of ${p.email}.`, 'Change it')) {
        $('#sc-email').value = p.email; d.email = p.email;
      }
      if (!await send('mc-contact', d)) return false;  // the card stays open, with the reason
      editing.contact = false; redraw(); toast('Saved.');
      return true;
    };
    const doneAddr = async i => {
      const a = { ...addrs[i], line1: v(`sa${i}-l1`), line2: v(`sa${i}-l2`), city: v(`sa${i}-city`), state: v(`sa${i}-state`).toUpperCase(), zip: v(`sa${i}-zip`) };
      if (i === 1) a.season = $('#mc-addr [data-season-group] [aria-checked="true"]')?.dataset.season || a.season;
      if (!a.line1 || !a.city) { showErr('mc-addr', 'This address isn\'t saved yet. Please add at least a street and city.'); return false; }
      const next = addrs.map((x, j) => cleanAddr(j === i ? a : x)).filter(x => x.line1 || x.city);
      if (!await send('mc-addr', { addresses: next })) return false;
      editing.addr[i] = false; loadAddrs(); redraw(); toast('Address saved.');
      return true;
    };
    const doneMem = async () => {
      const d = { since: v('sc-since') };
      if ($('#sc-through') && v('sc-through') !== (ed.term_end || '')) {
        const t = v('sc-through');
        if (await ask(t ? `Change ${first}'s membership to run through ${fmtLong(t)}?` : `Clear the date ${first}'s membership runs through?`,
            'This changes their status and when renewal reminders go out.', 'Change it')) d.term_end = t;
        else $('#sc-through').value = ed.term_end || '';
      }
      if (!await send('mc-mem', d)) return false;
      editing.mem = false; redraw(); toast('Saved.');
      return true;
    };
    const saveInts = () => { clearTimeout(intTimer); intTimer = null;
      return send('mc-ints', { interests: $$('#e-ints [data-int]').filter(b => b.getAttribute('aria-pressed') === 'true').map(b => b.dataset.int) }); };
    const industry = async sw => {
      const on = sw.getAttribute('aria-checked') !== 'true';
      if (!await ask(on ? `Make ${p.name} an Industry member?` : `End ${p.name}'s Industry membership?`,
          on ? 'Only once the Steering Committee has decided to. They will pay no dues and have no vote, and their membership will never expire.' + (ed.lifetime ? ' This ends their lifetime membership.' : '')
             : 'Their membership will follow the Member through date again, and renewal reminders will start again.',
          on ? 'Yes, make them an Industry member' : 'End Industry membership')) return;
      if (await send('mc-mem', { industry: on })) redraw();  // the reply also turns Lifetime off (D36)
    };
    const lifetime = async sw => {
      const on = sw.getAttribute('aria-checked') !== 'true';
      if (!await ask(on ? `Make ${p.name} a lifetime member?` : `End ${p.name}'s lifetime membership?`,
          on ? 'Only after a two-thirds vote of the Steering Committee. They will pay no dues, and their membership will never expire.' + (ed.industry ? ' This ends their Industry membership.' : '')
             : 'Their membership will follow the Member through date again, and renewal reminders will start again.',
          on ? 'Yes, make them a lifetime member' : 'End lifetime membership')) return;
      if (await send('mc-mem', { lifetime: on })) redraw();  // the reply also turns Industry off (D36)
    };
    // Closing with a card open finishes it as if Done were tapped, as leaving Profile does. If it
    // can't be saved (or asks a question), the panel stays open.
    const houseSend = data => (saving = saving.then(async () => {
      try {
        const r = await api(`sc/person/${p.id}/household`, data);
        p = r.person; m = p.membership; ed = p.edit; changedAny = true; redraw(); draw('mem');
        return r;
      } catch (err) { showErr('mc-house', err.message); return null; }
    }));
    let hhTimer = null;
    // A property, not addEventListener: each record opened replaces it rather than adding another.
    $('#member-body').oninput = e => {
      if (e.target.id !== 'hh-q') return;
      editing.houseQ = e.target.value;
      clearTimeout(hhTimer);
      hhTimer = setTimeout(async () => {
        const q = e.target.value.trim();
        if (q.length < 2) { $('#hh-results').innerHTML = ''; return; }
        try {
          const r = await api('sc/people?q=' + encodeURIComponent(q));
          const list = r.people.filter(x => x.id !== p.id && x.membership.status !== 'removed').slice(0, 8);
          $('#hh-results').innerHTML = list.length ? list.map(x => `<li><button class="row-btn" type="button" data-m="house-pick" data-id="${x.id}" data-name="${esc(x.name)}"><div class="who"><b>${esc(x.name)}</b></div></button></li>`).join('')
            : '<li class="row-static empty">No member by that name.</li>';
        } catch (err) { showErr('mc-house', err.message); }
      }, 300);
    };
    const finish = () => saving.then(() => { if (changedAny && current === 'members') { renderMembers(); renderMapChecks(); } });
    const openCards = () => editing.contact || editing.mem || editing.addr.some(Boolean);
    let closing = false;
    const finishOpen = async () => {
      let ok = true;
      if (editing.contact) ok = await doneContact() && ok;
      for (const i of [0, 1]) if (editing.addr[i]) ok = await doneAddr(i) && ok;
      if (editing.mem) ok = await doneMem() && ok;
      return ok;
    };
    sheetGuard = () => {
      if (intTimer) saveInts();
      if (!openCards()) { finish(); return true; }
      if (!closing) { closing = true; finishOpen().then(ok => { closing = false; if (ok) closeSheets(); }); }
      return false;
    };

    $('#member-body').onclick = async e => {
      const open = e.target.closest('[data-open]');
      if (open) { if (sheetGuard && sheetGuard() === false) return; return openMember(open.dataset.open); }
      const int = e.target.closest('[data-int]');
      if (int) { int.setAttribute('aria-pressed', String(int.getAttribute('aria-pressed') !== 'true')); clearTimeout(intTimer); intTimer = setTimeout(saveInts, 800); return; }
      if (e.target.closest('#e-life')) { e.stopPropagation(); return lifetime($('#e-life')); }
      if (e.target.closest('#e-ind')) { e.stopPropagation(); return industry($('#e-ind')); }
      // "Can get texts" (DESIGN.md D34): the Site admin only, to start members off.
      if (e.target.closest('#e-texts')) {
        e.stopPropagation();
        const on = $('#e-texts').getAttribute('aria-checked') !== 'true';
        if (await send('mc-contact', { texts: on })) { redraw(); toast(on ? `${first}'s phone can get texts.` : `Texts are off for ${first}.`); }
        return;
      }
      const why = e.target.closest('[data-reason]');
      if (why) {
        reason = why.dataset.reason;
        $$('#member-body [data-reason]').forEach(x => x.setAttribute('aria-checked', String(x === why)));
        $('#rm-opt').hidden = reason === 'other';
        const g = $('#member-body [data-m=remove-go]');
        g.disabled = false;
        g.textContent = reason === 'duplicate' ? 'Remove and erase this record' : `Remove ${first} from the roster`;
        return;
      }
      const choice = e.target.closest('[data-pick]');
      if (choice) {
        pick = choice.dataset.pick;
        $$('#member-body [data-pick]').forEach(x => x.setAttribute('aria-checked', String(x === choice)));
        const g = $('#member-body [data-m=grant]');
        g.disabled = false; g.textContent = `Give ${first} the ${ROLE_NAMES[pick]} role`;
        return;
      }
      const b = e.target.closest('[data-m]');
      if (!b) return;
      const act = b.dataset.m, i = Number(b.dataset.i);
      if (act === 'close') closeSheets();
      if (act === 'pic-add') {
        const input = $('#pic-file');
        input.value = '';
        input.onchange = async () => {
          const f = input.files[0];
          if (!f) return;
          const had = !!p.portrait;
          b.disabled = true; b.textContent = 'Adding the portrait, please wait';
          const fd = new FormData();
          fd.append('file', f);
          try {
            const r = await fetch(`/api/sc/person/${p.id}/portrait`, { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrfToken() }, body: fd });
            let j = {};
            try { j = await r.json(); } catch (e2) {}
            if (r.status === 413) throw new Error('That file is too large. Please choose a smaller picture.');
            if (!r.ok) throw new Error(j.error || "The portrait didn't upload. Please try again.");
            p = j.person; changedAny = true; draw('head', 'pic');
            toast(had ? 'Portrait replaced.' : 'Portrait added.');
          } catch (err) {
            draw('pic');
            showErr('mc-pic', err.message === 'Failed to fetch' ? "We couldn't reach the club's server. Check the connection and try again." : err.message);
          }
        };
        input.click();
      }
      if (act === 'pic-remove') { editing.confirmPic = true; draw('pic'); }
      if (act === 'pic-remove-no') { editing.confirmPic = false; draw('pic'); }
      if (act === 'pic-remove-yes') {
        try { p = (await api(`sc/person/${p.id}/portrait/remove`, {})).person; changedAny = true; editing.confirmPic = false; draw('head', 'pic'); toast('Portrait taken down.'); }
        catch (err) { showErr('mc-pic', err.message); }
      }
      if (act === 'pay') { closeSheets(); openPay({ person: p }); }
      if (act === 'edit-contact') { editing.contact = true; draw('contact'); $('#sc-name').focus(); }
      if (act === 'cancel-contact') { editing.contact = false; draw('contact'); }
      if (act === 'done-contact') doneContact();
      if (act === 'edit-mem') { editing.mem = true; draw('mem'); $('#sc-since').focus(); }
      if (act === 'cancel-mem') { editing.mem = false; draw('mem'); }
      if (act === 'done-mem') doneMem();
      if (act === 'edit-addr') { editing.addr[i] = true; editing.confirmRemove = false; draw('addr'); $(`#sa${i}-l1`).focus(); }
      if (act === 'cancel-addr') { editing.addr[i] = false; if (addrs[i]._new) addrs.splice(i, 1); draw('addr'); }
      if (act === 'done-addr') doneAddr(i);
      if (act === 'add-home') { addrs.push({ line1: '', line2: '', city: '', state: 'AZ', zip: '', season: '', _new: true }); editing.addr[0] = true; draw('addr'); $('#sa0-l1').focus(); }
      if (act === 'add-addr') { addrs.push({ line1: '', line2: '', city: '', state: '', zip: '', season: 'Summer Away', _new: true }); editing.addr[1] = true; draw('addr'); $('#sa1-l1').focus(); }
      if (act === 'remove-addr') { editing.confirmRemove = true; draw('addr'); }
      if (act === 'remove-no') { editing.confirmRemove = false; draw('addr'); }
      if (act === 'remove-yes' && await send('mc-addr', { addresses: [cleanAddr(addrs[0])] })) {
        editing.confirmRemove = false; editing.addr[1] = false; loadAddrs(); redraw(); toast('Second address removed.');
      }
      if (act === 'house-add') { editing.house = true; draw('house'); $('#hh-q').focus(); }
      if (act === 'house-cancel') { editing.house = false; draw('house'); }
      if (act === 'house-pick') {
        const L = { id: Number(b.dataset.id), name: b.dataset.name };
        if (await ask(`Add ${p.name} to ${L.name}'s household?`, `${first}'s membership will come with ${L.name.split(' ')[0]}'s: no dues of their own, no renewal reminders and no vote. If ${first} paid dues of their own, refund them separately.`, 'Add them')) {
          const r = await houseSend({ leader_id: L.id });
          if (r) { editing.house = false; toast(`${p.name} is now part of ${L.name}'s household.`); }
        }
        draw('house');
      }
      if (act === 'house-out' && await ask(`Take ${p.name} out of ${p.household.leader.name}'s household?`, `${first} won't be a member until they join on their own. They aren't told by email; let them know yourself.`, 'Take them out')) {
        if (await houseSend({ leader_id: null })) toast(`${p.name} is no longer part of a household.`);
      }
      if (act === 'house-lead' && await ask(`Make ${p.name} the household leader?`, `The household's membership, renewals and vote move to ${first}, and ${p.household.leader.name} becomes part of ${first}'s household.`, 'Make them the leader')) {
        if (await houseSend({ make_leader: true })) toast(`${p.name} now leads the household.`);
      }
      if (act === 'give') { pick = ''; give(); top(); }
      if (act === 'remove') { reason = ''; removeView(); top(); }
      if (act === 'remove-go' && reason) removeGo(b);
      if (act === 'restore') restore();
      if (act === 'back') { view(); top(); }
      if (act === 'link') {
        b.disabled = true;
        try {
          const r = await api('sc/send-link', { person_id: p.id, purpose: b.dataset.purpose || '' });
          closeSheets();
          toast(`Emailed to ${r.sent_to}. The code and link work once, for ${r.days} days.`);
        } catch (err) { toast(err.message); b.disabled = false; }
      }
      if (act === 'grant' && pick) {
        try { await api('sc/role/grant', { person_id: p.id, role: pick }); toast(`${p.name} now has the ${ROLE_NAMES[pick]} role.`); loadRoles(); openMember(p.id); }
        catch (err) { fail(err); }
      }
      if (act === 'end' && await ask(`End ${p.name}'s ${b.dataset.what} role?`, `Their access to the screens for that role ends straight away. Another officer can give it back later.`, 'End the role')) {
        try { await api('sc/role/end', { id: Number(b.dataset.id) }); toast('Role ended.'); loadRoles(); openMember(p.id); }
        catch (err) { fail(err); }
      }
    };
    const top = () => { const s = $('#member-body').closest('.sheet-scroll'); if (s) s.scrollTop = 0; };
    view();
    if ($('#member-scrim').hidden) openSheet('member-scrim', '#member-body [data-m]'); else top();
  };
