  /* ---------- Proof-of-concept tools ---------- */
  const renderPretend = () => {
    const on = !!ME && ME.roles.includes('admin') && ME.paypal === 'pretend';
    $('#pretend-on').hidden = !on;
    $('#pretend-switch').setAttribute('aria-checked', String(on));
  };
  $('#pretend-off').addEventListener('click', async () => {
    const b = $('#pretend-off');
    b.disabled = true;
    try {
      const r = await api('sc/poc/pretend-pay', { on: false });
      ME.paypal = r.paypal;
      renderPretend();
      toast("Pretend payments are off. New payments use PayPal's sandbox again.");
    } catch (e) { fail(e); }
    finally { b.disabled = false; }
  });
  $('#pretend-switch').addEventListener('change', async () => {
    const sw = $('#pretend-switch'), on = sw.getAttribute('aria-checked') === 'true';
    try {
      const r = await api('sc/poc/pretend-pay', { on });
      ME.paypal = r.paypal;
      renderPretend();
      toast(on ? 'Pretend payments on. New joins and renewals skip PayPal.' : "Back to PayPal's sandbox for new payments.");
    } catch (e) { sw.setAttribute('aria-checked', String(!on)); fail(e); }
  });
  $('#outbox-open').addEventListener('click', async () => {
    try {
      const r = await api('sc/poc/outbox');
      $('#outbox-note').textContent = r.backend === 'outbox'
        ? "Email isn't connected yet, so the app keeps each message here instead of sending it. Codes and links in them work."
        : 'Email is connected through Gmail. Message bodies are not kept here, only what was sent and whether it worked.';
      $('#outbox-list').innerHTML = r.emails.map(m => `<li class="row-static" style="display:block"><div class="who"><b>${esc(m.subject)}</b><span>To ${esc(m.to)}, ${esc(m.at)}. ${m.status === 'failed' ? `Failed: ${esc(m.error)}` : ''}</span></div>${m.body ? `<div class="mail-body">${esc(m.body)}</div>` : ''}</li>`).join('') || '<li class="row-static empty">No emails yet.</li>';
      openSheet('outbox-scrim');
    } catch (e) { fail(e); }
  });
  // The audit log, with filters picked the way the Members tab picks them (DESIGN.md D21).
  const AUDIT_SHOW = [['changes', 'Changes', 'change', 'changes'], ['views', 'Views', 'view', 'views'], ['checkins', 'Check-ins', 'check-in', 'check-ins'], ['roles', 'Role changes', 'role change', 'role changes']];
  let auditShow = 'changes';
  // Two filters on a member (owner, 2026-12-18): everything one member did, first, and everything
  // done to or seen of one member's record. Each is {id, name} or null.
  const auditWho = { by: null, to: null };
  let auditPeople = { by: [], to: [] };  // whom each can pick: people already in the log, by name
  const WHO = {
    by: { title: 'Done by a member', help: 'Everything one member did in either app, or someone signed in as them.', only: n => `Only what ${n} did.` },
    to: { title: 'Done to a member', help: "Everything done to one member's record, or seen of it.", only: n => `Only what was done to ${n}'s record.` },
  };
  const auditFilterLabel = () => {
    const open = $('#audit-filter-btn').getAttribute('aria-expanded') === 'true';
    const on = [auditShow, auditWho.by, auditWho.to].filter(Boolean).length;
    $('#audit-filter-btn').textContent = open ? 'Close filters' : on ? `Filters (${on} on)` : 'Filters';
  };
  // Each member filter: a name to type, with matches below, or the member picked and a way to clear it.
  const drawWho = k => {
    const w = WHO[k], picked = auditWho[k];
    $(`[data-audit-who="${k}"]`).innerHTML = `<div class="section-title"><h3>${w.title}</h3><p class="muted">${w.help}</p></div>` + (picked
      ? `<p>${esc(w.only(picked.name))}</p><button class="btn btn-secondary" type="button" data-who-clear="${k}">Clear this filter</button>`
      : `<div class="field"><label for="audit-${k}-q">Type their name</label><input class="input" id="audit-${k}-q" data-who-q="${k}" autocomplete="off"></div><ul class="rows" data-who-results="${k}"></ul>`);
  };
  const loadAudit = async () => {
    const q = [auditShow && 'only=' + auditShow, auditWho.by && 'by=' + auditWho.by.id, auditWho.to && 'to=' + auditWho.to.id].filter(Boolean).join('&');
    const r = await api('sc/audit' + (q ? '?' + q : ''));
    auditPeople = { by: r.people_by || [], to: r.people_to || [] };
    // Above the list, so it shows with the filters closed: whose entries these are.
    const by = auditWho.by && auditWho.by.name, to = auditWho.to && auditWho.to.name;
    $('#audit-person').hidden = !(by || to);
    $('#audit-person-text').textContent = by && to ? `Only what ${by} did to ${to}'s record, or saw of it.` : by ? WHO.by.only(by) : to ? WHO.to.only(to) : '';
    $('[data-audit-tap]').textContent = TAP;
    $('[data-audit-pills]').innerHTML = AUDIT_SHOW.map(([k, label]) =>
      `<button type="button" class="pill" data-show="${k}" aria-pressed="${k === auditShow}"><span class="tick" aria-hidden="true"><svg><use href="#i-check"/></svg></span>${label}</button>`).join('');
    drawWho('by'); drawWho('to');
    $('#audit-chain').className = 'notice' + (r.chain_ok ? ' on' : '');
    $('#audit-chain').innerHTML = `<svg aria-hidden="true"><use href="#i-shield"/></svg><span>${r.count} entries in the whole log. ${r.chain_ok ? 'The chain checks out: no entry has been changed or removed.' : `The chain is broken at entry ${r.broken_at}. Something was changed.`}</span>`;
    const [, , one, many] = AUDIT_SHOW.find(x => x[0] === auditShow) || [, , 'entry', 'entries'];
    const word = n => n === 1 ? one : many;
    $('#audit-count').textContent = !r.matched ? '' : r.matched > r.entries.length
      ? `The latest ${r.entries.length} of ${r.matched} ${word(r.matched)}, newest first.` : `${r.matched} ${word(r.matched)}, newest first.`;
    $('#audit-list').innerHTML = r.entries.length ? r.entries.map(e => `<li class="row-static"><div class="who"><b>${esc(e.text)}</b><span>${esc(e.at)}${e.detail ? `. ${esc(e.detail)}` : ''}. From ${esc(e.ip || 'unknown')}.</span></div></li>`).join('')
      : `<li class="row-static empty">${by || to ? `No ${auditShow ? many : 'entries'} match these filters yet.` : auditShow === 'roles' ? 'No roles have been given or ended yet.' : auditShow ? `No ${many} recorded yet.` : 'Nothing recorded yet.'}</li>`;
    auditFilterLabel();
  };
  $('[data-audit-pills]').addEventListener('click', async e => {
    const b = e.target.closest('[data-show]');
    if (!b) return;
    auditShow = auditShow === b.dataset.show ? '' : b.dataset.show;
    try { await loadAudit(); } catch (err) { fail(err); }
  });
  // Typing a name matches people already in the log, on this device: nothing is asked of the
  // server, so typing adds no entries. Matches each word to the start of a name, as the Membership search does.
  $('#audit-filter').addEventListener('input', e => {
    const k = e.target.dataset.whoQ;
    if (!k) return;
    const words = e.target.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const list = $(`[data-who-results="${k}"]`);
    if (!words.length) { list.innerHTML = ''; return; }
    const found = auditPeople[k].filter(p => words.every(w => p.name.toLowerCase().split(/\s+/).some(n => n.startsWith(w)))).slice(0, 8);
    list.innerHTML = found.length ? found.map(p => `<li><button class="row-btn" type="button" data-who-pick="${k}" data-id="${p.id}" data-name="${esc(p.name)}"><div class="who"><b>${esc(p.name)}</b></div></button></li>`).join('')
      : `<li class="row-static empty">No one by that name in the log.</li>`;
  });
  $('#audit-filter').addEventListener('click', async e => {
    const pick = e.target.closest('[data-who-pick]'), clear = e.target.closest('[data-who-clear]');
    if (!pick && !clear) return;
    const k = (pick || clear).dataset.whoPick || clear.dataset.whoClear;
    // Picking someone shows everything they did, views included; Changes alone would hide what they looked at.
    if (pick) { auditWho[k] = { id: Number(pick.dataset.id), name: pick.dataset.name }; auditShow = ''; } else auditWho[k] = null;
    try {
      await loadAudit();
      if (pick) {
        // Picked: close the filters so the list shows straight away; the line above it says what's on.
        $('#audit-filter-btn').setAttribute('aria-expanded', 'false'); $('#audit-filter').hidden = true;
        auditFilterLabel();
        $('#audit-scrim .sheet').scrollTop = 0;
        $('[data-audit-everyone]').focus({ preventScroll: true });
      } else {
        const box = $(`[data-who-q="${k}"]`);
        if (box) box.focus({ preventScroll: true });
      }
    } catch (err) { fail(err); }
  });
  // On a phone the keyboard covers the lower half: bring the name box to the top of the panel,
  // so its matches show above the keyboard. Gently, and not at all with reduced motion.
  $('#audit-filter').addEventListener('focusin', e => {
    if (e.target.dataset.whoQ) e.target.closest('.field').scrollIntoView({ block: 'start', behavior: calm() ? 'auto' : 'smooth' });
  });
  $('[data-audit-everyone]').addEventListener('click', async () => {
    auditWho.by = auditWho.to = null;
    try { await loadAudit(); $('#audit-filter-btn').focus({ preventScroll: true }); } catch (err) { fail(err); }
  });
  $('#audit-filter-btn').addEventListener('click', () => {
    const open = $('#audit-filter-btn').getAttribute('aria-expanded') !== 'true';
    $('#audit-filter-btn').setAttribute('aria-expanded', String(open));
    $('#audit-filter').hidden = !open;
    auditFilterLabel();
  });
  // The website's ZIP takes a few seconds to put together before the download starts.
  $('[data-takeout-site]').addEventListener('click', () => toast('Putting the website together. The download starts in a few seconds.'));
  $('[data-audit]').addEventListener('click', async () => {
    auditShow = 'changes'; auditWho.by = auditWho.to = null;
    $('#audit-filter-btn').setAttribute('aria-expanded', 'false'); $('#audit-filter').hidden = true;
    try { await loadAudit(); openSheet('audit-scrim'); } catch (e) { fail(e); }
  });

  /* ---------- Render the current tab ---------- */
  function render() {
    if (current === 'door') { renderResult(); loadCheckins(); loadHandoffs(); if (seesCalls()) renderQueue(); }
    if (current === 'members') { renderMembers(); renderMapChecks(); }
    if (current === 'payments') { renderPayments(); loadHandoffs(); }
    if (current === 'newsletter') renderNewsletter();
  }
