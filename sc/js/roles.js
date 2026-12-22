  /* ---------- Roles: club officers only (DESIGN.md D7) ---------- */
  const ROLE_WHAT = {
    president: 'Every screen. Gives and ends roles.',
    vice_president: 'Every screen. Gives and ends roles.',
    sc_member: 'Door check-in. More as the club adds screens for SC jobs.',
    webmaster: 'Door check-in. Website tools as they are added.',
    treasurer: 'Door check-in, membership, payments and sign-in links. Gives and ends roles.',
    secretary: 'Door check-in, welcome calls, membership and sign-in links. Gives and ends roles.',
    greeter: 'Door check-in: names and status only',
    welcome_caller: 'Door check-in and welcome calls',
    editor: 'Door check-in, and uploads the monthly newsletter, which the app emails to members.',
  };
  let roleFor = null, rolePick = '';
  const loadRoles = async () => {
    if (!ME || !ME.can.roles) return;
    try {
      const r = await api('sc/roles');
      // One row per person, all their roles together; ending a role happens on their record.
      const people = [];
      r.holders.forEach(h => { const x = people.find(q => q.id === h.person_id); x ? x.labels.push(h.label) : people.push({ id: h.person_id, name: h.name, portrait: h.portrait, labels: [h.label] }); });
      $('#role-holders').innerHTML = people.map(q => rowBtn(q, esc(q.labels.join(', ')))).join('');
      $('#role-choice-give').innerHTML = r.roles.map(o => `<button type="button" class="seg-option" role="radio" aria-checked="false" data-give="${esc(o.key)}"><span class="dot"></span><span><b>${esc(o.label)}</b><span class="sub">${esc(ROLE_WHAT[o.key] || '')}</span></span></button>`).join('');
    } catch (e) { fail(e); }
  };
  const closeGive = () => { roleFor = null; rolePick = ''; $('#role-give').hidden = true; $('#role-find').hidden = false; };
  wireSearch($('#role-search'), $('#role-results'), p => {
    roleFor = p; rolePick = '';
    $('#role-for').innerHTML = `Which role for <b>${esc(p.name)}</b>?`;
    $$('#role-choice-give [data-give]').forEach(b => b.setAttribute('aria-checked', 'false'));
    $('#role-give-btn').disabled = true;
    $('#role-give-btn').textContent = 'Give this role';
    $('#role-find').hidden = true; $('#role-give').hidden = false;
  }, 'No one by that name.');
  $('#role-choice-give').addEventListener('click', e => {
    const b = e.target.closest('[data-give]');
    if (!b) return;
    rolePick = b.dataset.give;
    $$('#role-choice-give [data-give]').forEach(x => x.setAttribute('aria-checked', String(x === b)));
    $('#role-give-btn').disabled = false;
    $('#role-give-btn').textContent = `Give ${roleFor.name.split(' ')[0]} the ${ROLE_NAMES[rolePick] || rolePick} role`;
  });
  $('#role-cancel').addEventListener('click', closeGive);
  $('#role-give-btn').addEventListener('click', async () => {
    if (!roleFor || !rolePick) return;
    try {
      await api('sc/role/grant', { person_id: roleFor.id, role: rolePick });
      toast(`${roleFor.name} now has the ${ROLE_NAMES[rolePick] || rolePick} role.`);
      closeGive(); loadRoles();
    } catch (e) { fail(e); }
  });
  $('#role-holders').addEventListener('click', e => { const b = e.target.closest('[data-id]'); if (b) openMember(b.dataset.id); });

  const ROLE_NAMES = { admin: 'Site admin', president: 'President', vice_president: 'Vice President', sc_member: 'Steering Committee member', webmaster: 'Webmaster', treasurer: 'Treasurer', secretary: 'Secretary', greeter: 'Greeter', welcome_caller: 'Welcome caller', editor: 'Newsletter editor' };
  const boot = async () => {
    try { ME = await api('sc/me'); }
    catch (e) { if (e.status !== 401) toast(e.message, 'info'); return showSignIn(); }
    if (!ME.roles.length) return showSignIn(true);
    try { localStorage.setItem('azav-sc', '1'); } catch (e) {}
    DUES = ME.dues;
    document.body.classList.remove('signed-out');
    $('#me-name').textContent = ME.name;
    $('#me-roles').textContent = ME.roles.map(r => ROLE_NAMES[r] || r).join(', ');
    showSelf(ME.checked_in_at);
    if (ME.mail) {
      $('#mail-row').hidden = false;
      $('#mail-state').innerHTML = ME.mail.backend === 'outbox' ? 'Test outbox (not sending yet)'
        : ME.mail.ok ? '<span class="badge ok"><span class="led"></span>Connected</span>'
        : '<span class="badge stop"><span class="led"></span>Club email is disconnected</span>';
    }
    $('#roles-card').hidden = !ME.can.roles;
    $('#audit-card').hidden = !ME.can.audit;
    $('#takeout-members').hidden = !ME.can.takeout_members;
    $('#takeout-site').hidden = !ME.can.takeout_site;
    $('#takeout-card').hidden = !(ME.can.takeout_members || ME.can.takeout_site);
    loadRoles();
    const admin = ME.roles.includes('admin');
    $('#role-card').hidden = !admin;
    $('#poc-card').hidden = !(ME.poc && admin);
    if (ME.real_members) $('#poc-text').textContent = ME.mail_scope === 'members'
      ? "These are the club's real members. The test site emails the members already here and household members you add, but the newsletter and renewal reminders go only to testers. Nothing here carries over to the live app. These tools are for demos."
      : "These are the club's real members. The test site emails only its testers, and nothing here carries over to the live app. These tools are for demos.";
    $('#pretend-row').hidden = ME.paypal_configured !== 'sandbox';
    renderPretend();
    applyRoles();
    showTab(location.hash.slice(1) || 'door');
  };

  // A role given or taken away elsewhere shows without a refresh (owner, 2026-12-20). Each tab already
  // asks for its own lists when opened; this rechecks who the person is and what they may do, on a tab
  // tap or on coming back, if the last look is over 20 seconds old and nothing is being typed.
  let meAt = Date.now(), checking = false;
  const checkRoles = async () => {
    if (!ME || checking || document.hidden || Date.now() - meAt < 20e3) return;
    if (document.activeElement && document.activeElement.matches('input, textarea, select')) return;
    checking = true;
    try {
      const r = await api('sc/me');
      meAt = Date.now();
      if (JSON.stringify([r.roles, r.can]) !== JSON.stringify([ME.roles, ME.can])) await boot();
    } catch (e) { if (e.status === 401) showSignIn(); }
    finally { checking = false; }
  };
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') checkRoles(); });
  $$('.tab').forEach(t => t.addEventListener('click', checkRoles));

  // SC app: the panels, the camera and typed text above cover it.
  const APP_BUSY = () => false;
