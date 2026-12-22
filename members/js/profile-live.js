  /* ---------- My profile ---------- */
  /* Each change saves as soon as it's made (owner, 2026-12-09): a member pressed Done on an
     address and never saw the separate Save button at the bottom of the page. Taps on pills and
     switches wait a moment so a quick run of taps is one save. Saves never overlap, and a save
     never redraws a card the member is still editing or the note they're typing. */
  let saveTimer = null, saving = null, saveAgain = null;
  const saveSoon = () => { dirty = true; clearTimeout(saveTimer); saveTimer = setTimeout(() => saveProfile(), 800); };
  const saveNow = say => { dirty = true; clearTimeout(saveTimer); return saveProfile(say); };
  const flushSave = () => { if (dirty || noteChanged()) saveNow(); };
  document.addEventListener('visibilitychange', () => { if (document.hidden && ME) flushSave(); });
  // Leaving Profile with a card still open keeps what was typed, as if Done were tapped. If it
  // can't be saved yet (no street, say), the card stays open and the toast says why.
  const leaveProfile = () => {
    $$('#contact-card [data-act="done-contact"], #address-card [data-act="done-addr"]').forEach(b => b.click());
    if (ME) flushSave();
  };
  // A save sends only what changed here since the server's last copy (ME); the server keeps the rest.
  // So a name an officer corrected meanwhile isn't put back by this member saving their note (owner,
  // 2026-12-20, found while testing changes that show without a refresh).
  const addrFields = ({ line1, line2, city, state, zip, season }) => ({ line1, line2, city, state, zip, season });
  const changedOnly = all => {
    const sh = ME.sharing || {};
    const was = { name: ME.name, nickname: ME.nickname, email: ME.email, phone: ME.phone,
                  addresses: (ME.addresses || []).map(addrFields), interests: ME.interests || [], system_note: ME.system_note || '',
                  sharing: { email: !!sh.email, phone: !!sh.phone, days: sh.days || [], times: sh.times || [] }, texts: !!ME.texts };
    return Object.fromEntries(Object.entries(all).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(was[k])));
  };
  const saveProfile = async say => {
    if (saving) { saveAgain = say || saveAgain || ''; return saving; }
    saving = sendProfile(say);
    try { await saving; } finally { saving = null; }
    if (saveAgain !== null) { const again = saveAgain; saveAgain = null; return saveProfile(again || undefined); }
  };
  const sendProfile = async say => {
    try {
      const r = await api('profile', changedOnly({
        ...profile.contact, addresses: profile.addresses.map(addrFields),
        interests: [...pillSel.profile], system_note: note.value,
        sharing: { email: isOn('#s-email'), phone: isOn('#s-phone'), days: [...pillSel.days], times: [...pillSel.times] },
        texts: isOn('#s-texts')
      }));
      const askedNew = r.person.email_pending && r.person.email_pending !== (ME && ME.email_pending);
      ME = r.person;
      // Refused wording (DESIGN.md D31): the rest saved; what was typed stays in the box to fix.
      const problems = r.problems || {};
      [['system_note', '#p-note-err']].forEach(([k, sel]) => {
        $(sel).textContent = problems[k] || ''; $(sel).hidden = !problems[k];
      });
      const refused = problems.system_note;
      dirty = false;
      if (!editing.contact) profile.contact = { name: ME.name, nickname: ME.nickname, email: ME.email, phone: ME.phone };
      if (!editing.addr.some(Boolean)) profile.addresses = (ME.addresses || []).map((a, i) => ({ ...a, icon: i ? 'i-pine' : 'i-home', tag: i ? seasonTag(a.season) : 'Home in Arizona' }));
      showNames();
      if (!editing.contact) renderContact();
      if (!editing.addr.some(Boolean)) renderAddresses();
      renderSharePreview(); renderStatus();
      $('#p-note-save').hidden = !noteChanged();
      if (say === 'address') say = ME.home === 'not-found' ? 'Address saved. We\'ll put it on the map for you soon.' : 'Address saved.';
      if (askedNew) { say = `Saved. Check ${ME.email_pending} for a 6-digit code to finish changing your email address.`; requestAnimationFrame(() => $('#pc-code')?.focus()); }
      if (refused) toast(refused, 'info');  // not a check mark: it wasn't saved
      else if (say) toast(say);
    } catch (e) {
      // Reopen a card whose details the server refused, with what the member typed still in it.
      if (e.data && ['name', 'email', 'phone'].includes(e.data.field)) { editing.contact = true; renderContact(); }
      toast(e.message, 'info');
    }
  };
