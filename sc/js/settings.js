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
  const auditFilterLabel = () => {
    const open = $('#audit-filter-btn').getAttribute('aria-expanded') === 'true';
    $('#audit-filter-btn').textContent = open ? 'Close filters' : auditShow ? 'Filters (1 on)' : 'Filters';
  };
  const loadAudit = async () => {
    const r = await api('sc/audit' + (auditShow ? '?only=' + auditShow : ''));
    $('[data-audit-tap]').textContent = TAP;
    $('[data-audit-pills]').innerHTML = AUDIT_SHOW.map(([k, label]) =>
      `<button type="button" class="pill" data-show="${k}" aria-pressed="${k === auditShow}"><span class="tick" aria-hidden="true"><svg><use href="#i-check"/></svg></span>${label}</button>`).join('');
    $('#audit-chain').className = 'notice' + (r.chain_ok ? ' on' : '');
    $('#audit-chain').innerHTML = `<svg aria-hidden="true"><use href="#i-shield"/></svg><span>${r.count} entries in all. ${r.chain_ok ? 'The chain checks out: no entry has been changed or removed.' : `The chain is broken at entry ${r.broken_at}. Something was changed.`}</span>`;
    const [, , one, many] = AUDIT_SHOW.find(x => x[0] === auditShow) || [, , 'entry', 'entries'];
    const word = n => n === 1 ? one : many;
    $('#audit-count').textContent = !r.matched ? '' : r.matched > r.entries.length
      ? `The latest ${r.entries.length} of ${r.matched} ${word(r.matched)}, newest first.` : `${r.matched} ${word(r.matched)}, newest first.`;
    $('#audit-list').innerHTML = r.entries.length ? r.entries.map(e => `<li class="row-static"><div class="who"><b>${esc(e.text)}</b><span>${esc(e.at)}${e.detail ? `. ${esc(e.detail)}` : ''}. From ${esc(e.ip || 'unknown')}.</span></div></li>`).join('')
      : `<li class="row-static empty">${auditShow === 'roles' ? 'No roles have been given or ended yet.' : auditShow ? `No ${many} recorded yet.` : 'Nothing recorded yet.'}</li>`;
    auditFilterLabel();
  };
  $('[data-audit-pills]').addEventListener('click', async e => {
    const b = e.target.closest('[data-show]');
    if (!b) return;
    auditShow = auditShow === b.dataset.show ? '' : b.dataset.show;
    try { await loadAudit(); } catch (err) { fail(err); }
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
    auditShow = 'changes';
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
