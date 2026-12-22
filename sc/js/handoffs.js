  /* ---------- Dues on their way to the Treasurer (DESIGN.md D29) ----------
     Anyone but the Treasurer who records cash or a check holds it until they hand it over. They name
     the day; they get email reminders that morning and each day after, until the Treasurer marks it
     received and deposited. The Treasurer is emailed only when dues are taken and when the day is set. */
  let HANDOFF = null;
  const dayISO = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const fmtDay = s => isoDate(s).toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
  const dayRange = () => { const t = isoDate(ME.today); return [dayISO(t), dayISO(new Date(t.getFullYear(), t.getMonth(), t.getDate() + 90))]; };
  const isTreasurer = () => ME.roles.includes('treasurer');
  const tName = () => HANDOFF && HANDOFF.treasurers.length ? HANDOFF.treasurers.map(n => n.split(' ')[0]).join(' and ') : 'the Treasurer';
  const hoItems = h => `<ul class="rows">${h.payments.map(x => `<li class="row-static"><div class="who"><b>${esc(x.name)}</b><span>${money(x.amount)} ${esc(x.how)}, taken ${esc(fmtLong(x.on))}</span></div></li>`).join('')}</ul>`;
  const mineHTML = (h, where) => {
    const T = tName();
    const when = !h.planned_on ? "You haven't set a day yet."
      : h.state === 'today' ? `You planned to give it to ${T} today.`
      : h.state === 'overdue' ? `You planned to give it to ${T} on ${fmtDay(h.planned_on)}.`
      : `You plan to give it to ${T} on ${fmtDay(h.planned_on)}.`;
    const open = h.changes_left === null || h.changes_left > 0;
    const left = h.changes_left === null ? ''
      : h.changes_left === 0 ? `The day has changed ${plural(HANDOFF.max_changes, 'time')}, so it can't change again. Please get it to ${T} as soon as you can.`
      : `You can change the day ${h.changes_left === 1 ? 'once more' : `${h.changes_left} more times`}.`;
    const [min, max] = dayRange();
    return `<div class="section-title"><h3>Dues for the Treasurer</h3><p class="muted">You're holding ${money(h.total)} for ${esc(T)}. You'll get an email reminder on the day you pick, and each day after, until ${esc(T)} marks it received.</p></div>
      ${hoItems(h)}
      <p>${esc(when)}</p>
      ${open ? `<div class="field"><label for="hd-on-${where}">${h.planned_on ? 'A new day' : 'When will you give it?'}</label>
        <input class="input num" id="hd-on-${where}" type="date" min="${min}" max="${max}" data-hd-on></div>
        <button class="btn btn-secondary" type="button" data-hd-set>Set the day</button>` : ''}
      ${left ? `<p class="help">${esc(left)}</p>` : ''}
      <p class="error" role="alert" data-hd-err hidden></p>`;
  };
  const receivingHTML = list => `<div class="section-title"><h3>Dues to receive</h3><p class="muted">Cash and checks other people took for you. Once you have it and it's deposited, mark it received. The daily reminders go to whoever took it, not to you.</p></div>
    ${list.map(h => {
      const when = !h.planned_on ? `${h.collector_first} hasn't set a day yet.`
        : h.state === 'today' ? `${h.collector_first} plans to give it to you today.`
        : h.state === 'overdue' ? `${h.collector_first} planned to give it to you on ${fmtDay(h.planned_on)}.`
        : `${h.collector_first} plans to give it to you on ${fmtDay(h.planned_on)}.`;
      return `<div class="stack handoff-group"><p><b>${esc(h.collector)}</b> has ${money(h.total)}. ${esc(when)}</p>${hoItems(h)}
        <button class="btn btn-secondary" type="button" data-hd-done="${h.id}" data-hd-who="${esc(h.collector_first)}" data-hd-total="${esc(h.total)}">Received and deposited</button></div>`;
    }).join('')}`;
  const paintHandoffs = () => {
    const mine = HANDOFF && HANDOFF.mine;
    $$('[data-handoff-mine]').forEach(card => {
      const where = card.dataset.handoffMine;
      const show = !!mine && (where === 'pay' || !ME.can.payments);
      card.hidden = !show;
      if (show) card.innerHTML = mineHTML(mine, where);
    });
    const rec = HANDOFF && HANDOFF.receiving;
    $('#handoff-receiving').hidden = !(rec && rec.length);
    if (rec && rec.length) $('#handoff-receiving').innerHTML = receivingHTML(rec);
  };
  const loadHandoffs = async () => {
    try { HANDOFF = await api('sc/handoffs'); } catch (e) { HANDOFF = null; }
    paintHandoffs();
  };
  document.addEventListener('click', async e => {
    const set = e.target.closest('[data-hd-set]');
    if (set) {
      const card = set.closest('[data-handoff-mine]'), on = $('[data-hd-on]', card).value, errEl = $('[data-hd-err]', card);
      if (!on) { errEl.textContent = 'Please choose a day first.'; errEl.hidden = false; $('[data-hd-on]', card).focus(); return; }
      set.disabled = true;
      try {
        const r = await api('sc/handoff/day', { on });
        HANDOFF.mine = r.mine;
        paintHandoffs();
        toast(`Saved. ${tName()} will get an email with the day.`);
      } catch (err) { errEl.textContent = err.message; errEl.hidden = false; set.disabled = false; }
      return;
    }
    const done = e.target.closest('[data-hd-done]');
    if (done) {
      const who = done.dataset.hdWho;
      if (!await ask('Received and deposited?', `Mark the ${money(done.dataset.hdTotal)} ${who} took as received and deposited? The reminders to ${who} stop, and ${who} gets a thank-you email.`, 'Yes, it\'s deposited')) return;
      try {
        await api(`sc/handoff/${done.dataset.hdDone}/received`, {});
        toast(`Marked received. Thank you.`);
        loadHandoffs();
      } catch (err) { fail(err); }
    }
  });
  // In the pay panel: ask for the day, unless one's already set for what this person is holding.
  const paintPayHandoff = () => {
    const how = picked($('#pay-how')).dataset.how, cashOrCheck = how === 'cash' || how === 'check';
    const mine = HANDOFF && HANDOFF.mine, ask4 = cashOrCheck && !isTreasurer();
    $('#handoff-field').hidden = !ask4 || !!(mine && mine.planned_on);
    $('#handoff-note').hidden = !ask4 || !(mine && mine.planned_on);
    if (ask4 && mine && mine.planned_on) $('#handoff-note').textContent = `This goes with the ${money(mine.total)} you plan to give ${tName()} on ${fmtDay(mine.planned_on)}. You can change the day on the ${ME.can.payments ? 'Payments' : 'Door'} tab.`;
    $('#handoff-help').textContent = `If you know. You'll get an email reminder that morning. You can add or change the day later on the ${ME.can.payments ? 'Payments' : 'Door'} tab.`;
    const [min, max] = dayRange();
    $('#handoff-on').min = min; $('#handoff-on').max = max;
  };

  /* ---------- Taking a payment ---------- */
  let pay = null;
  const payLabel = () => {
    const how = picked($('#pay-how')).dataset.how;
    $('#check-field').hidden = how !== 'check';
    $('#pay-ok').textContent = how === 'paypal' ? 'Done' : `Record ${money(DUES)} ${how === 'cash' ? 'cash' : 'check'}`;
    paintPayHandoff();
  };
  $('#pay-how').addEventListener('change', payLabel);
  const openPay = opts => {
    // Nobody records their own dues, whatever their role. The server refuses it too.
    if (opts.person && ME && opts.person.id === ME.id) { toast('Someone else on the Steering Committee has to record your own dues.', 'info'); return; }
    pay = opts;
    radio($('#pay-how'), $('#pay-how [data-how="cash"]'));
    $('#check-no').value = ''; $('#pay-err').hidden = true; $('#handoff-on').value = '';
    $('#join-fields').hidden = !opts.join;
    $('#pay-how [data-how="paypal"]').hidden = !!opts.join;
    if (opts.join) {
      $('#pay-title').textContent = 'Join the club';
      $('#pj-name').value = opts.join.name || ''; $('#pj-email').value = opts.join.email || '';
      $('#pay-what').textContent = `${money(DUES)} for a year, starting today.`;
    } else {
      const m = opts.person.membership;
      $('#pay-title').textContent = 'Renew: ' + opts.person.name;
      $('#pay-what').textContent = `${money(DUES)} for a year.` + (m.renewal ? ` New renewal date: ${fmtLong(m.renewal.end)}.` : '');
    }
    payLabel();
    openSheet('pay-scrim', opts.join ? '#pj-email' : null);
  };
  $('#pay-ok').addEventListener('click', async () => {
    const how = picked($('#pay-how')).dataset.how;
    if (how === 'paypal') { closeSheets(); toast('When they finish in My club, scan their card again.', 'info'); return; }
    const no = $('#check-no').value.trim();
    if (how === 'check' && !no) { $('#check-no').setAttribute('aria-invalid', 'true'); $('#check-no').focus(); return; }
    $('#check-no').removeAttribute('aria-invalid');
    const data = { method: how, check_number: no, ...(pay.again ? { again: true } : {}) };
    if (!$('#handoff-field').hidden && $('#handoff-on').value) data.handoff_on = $('#handoff-on').value;
    if (pay.join) data.join = { name: $('#pj-name').value, email: $('#pj-email').value };
    else data.person_id = pay.person.id;
    const b = $('#pay-ok'); b.disabled = true;
    try {
      const r = await api('sc/payment', data);
      const then = pay.then;
      closeSheets();
      toast(`Recorded ${money(DUES)} ${how === 'cash' ? 'cash' : 'check ' + no} for ${r.person.name}.` + (pay.join ? ' A welcome email is on its way.' : ''));
      if (then) then(r);
      if (r.handoff) toast(`Recorded ${money(DUES)} ${how === 'cash' ? 'cash' : 'check ' + no} for ${r.person.name}. ${tName()} will get an email about it.`);
      render();
    } catch (e) {
      // Already paid today: say so, and record a second year only if they really mean it.
      if (e.data && e.data.again && await ask('Already recorded today', e.message, 'Record another year')) {
        pay.again = true; setTimeout(() => $('#pay-ok').click()); return;  // after finally re-enables the button
      }
      $('#pay-err').textContent = e.message; $('#pay-err').hidden = false;
    } finally { b.disabled = false; }
  });
