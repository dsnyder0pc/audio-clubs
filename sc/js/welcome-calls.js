  /* ---------- Welcome calls ---------- */
  let queue = [], callFor = null, approveFor = null;
  const renderQueue = async () => {
    let r;
    try { r = await api('sc/candidates'); } catch (e) { return fail(e); }
    queue = r.candidates;
    $('#queue').innerHTML = queue.length ? queue.map(p => {
      const contact = [p.phone && telLink(p.phone), mailLink(p.email)].filter(Boolean).join('<br>');
      const w = p.waiting_days;
      return `<article class="card stack" aria-labelledby="q-${p.id}">
        <div class="stack" style="gap:4px"><h3 id="q-${p.id}">${esc(p.name)}</h3><p class="muted">Paid ${fmtLong(p.paid_on)}${p.paid_how ? `, ${esc(p.paid_how.toLowerCase())}` : ''}. ${w === 0 ? 'Today.' : w === 1 ? 'Waiting 1 day.' : `Waiting ${w} days.`}</p></div>
        ${p.interests.length ? `<div class="chips" style="margin-top:0">${p.interests.map(i => `<span class="chip">${esc(i)}</span>`).join('')}</div>` : ''}
        <p>${contact}</p>
        ${(p.same_home || []).length ? `<div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Same home address as ${esc(listAnd(p.same_home))}. Ask whether they meant to join that household instead. If so, an officer can move them in from their record and refund their dues. They were never told this.</span></div>` : ''}
        ${p.calls.length ? `<ul class="calls">${p.calls.map(c => `<li class="num">${fmtShort(c.at)}: ${esc(c.outcome)}, ${esc(c.by)}${c.note ? `. ${esc(c.note)}` : ''}</li>`).join('')}</ul>` : ''}
        ${p.self ? '<p class="muted">This is you. Another welcome caller or officer will call you.</p>'
          : `<button class="btn btn-primary" type="button" data-q="call" data-id="${p.id}">Log a call</button>`}
      </article>`;
    }).join('') : '<div class="card"><p class="empty">No one is waiting for a welcome call. When someone joins in the Members app, they show here.</p></div>';
    $('#approved-card').hidden = !r.approved_today.length;
    $('#approved-list').innerHTML = r.approved_today.map(p => `<li class="row-static">${face(p)}<div class="who"><b>${esc(p.name)}</b><span>${esc(statusLine(p.membership))}</span></div></li>`).join('');
  };
  $('#queue').addEventListener('click', e => {
    const b = e.target.closest('[data-q]');
    if (!b) return;
    const p = queue.find(x => String(x.id) === b.dataset.id);
    if (b.dataset.q === 'call') {
      callFor = p;
      $('#call-title').textContent = 'Call with ' + p.name;
      radio($('#call-outcome'), null);  // nothing picked: a voicemail must never be saved as a talk
      $('#call-note').value = '';
      $('#call-welcome-what').textContent = `Saving this welcomes ${p.first || p.name.split(' ')[0]}: from now on they can see other members' names, and they'll get an email saying so.`;
      callSheetState();
      openSheet('call-scrim');
    }
  });
  $('#call-skip').addEventListener('click', () => {
    const p = callFor;
    closeSheets();
    approveFor = p;
    $('#approve-title').textContent = `Mark ${p.name} as welcomed without a call?`;
    $('#approve-text').textContent = `Use this only when a Steering Committee member has already welcomed them in person. From now on they can see other members' names, and they'll get an email saying so.`;
    openSheet('approve-scrim', '#approve-ok');
  });
  const callSheetState = () => {
    const o = picked($('#call-outcome')), talked = !!o && o.dataset.outcome === 'Talked with them';
    $('#call-welcome-what').hidden = !talked;
    $('#call-pick').hidden = !!o;
    $('#call-ok').disabled = !o;
    $('#call-ok').textContent = talked ? 'Save and welcome them' : 'Save';
  };
  $('#call-outcome').addEventListener('change', callSheetState);
  $('#call-ok').addEventListener('click', async () => {
    const o = picked($('#call-outcome'));
    if (!o) return;
    try {
      const r = await api('sc/call', { person_id: callFor.id, outcome: o.dataset.outcome, note: $('#call-note').value.trim() });
      closeSheets();
      toast(r.welcomed ? `Call saved. ${callFor.name} is welcomed, and an email is on its way.` : 'Call saved.');
      render();
    } catch (e) { fail(e); render(); }
  });
  $('#approve-ok').addEventListener('click', async () => {
    try {
      const r = await api('sc/approve', { person_id: approveFor.id });
      closeSheets();
      toast(`${r.person.name} is welcomed. An email is on its way.`);
      render();
    } catch (e) { fail(e); }
  });
