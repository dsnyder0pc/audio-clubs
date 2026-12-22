  /* ---------- Membership status: the same answer on Renew and My Profile ---------- */
  // Renew's benefits, from real data: the club's member count and the member's own interests.
  // (They once said "27 members" and "vintage-restoration know-how" to everyone: mock-up text.)
  const renderRenewBenefits = async () => {
    const mine = (ME && ME.interests) || [];
    $('[data-renew-share]').textContent = mine.length
      ? `Your know-how in ${mine[0]} helps newer members.`
      : `Whatever you're into, your know-how helps newer members.`;
    try {
      const r = await api('interest-counts');
      if (r.total >= 3) $('[data-renew-peers]').innerHTML = `The club has <span class="num">${r.total}</span> members to listen, compare and learn with.`;
    } catch (e) {}
  };
  const renderStatus = () => {
    $('#renew-title').textContent = 'Renew your membership';
    if (ME) renderRenewBenefits();
    if (membership.leader) return renderHouseholdStatus();
    if (['lifetime', 'industry', 'none'].includes(membership.kind)) return renderSpecialStatus();
    if (SITE.pending) return renderPendingStatus();
    $('#renew-pitch').hidden = false;
    $('#renew-pay').hidden = false;
    const s = statusOf(), end = membership.end, d = daysFrom(end);
    const graceEnd = addDays(end, GRACE_DAYS);
    // Paid well ahead: no Renew button anywhere until renewing opens (owner, 2026-12-15). Someone who
    // can't remember whether they renewed shouldn't be able to pay a second year by mistake.
    const win = SITE.renew_window ?? 45;
    const ahead = !membership.renewed && ['current', 'soon'].includes(s) && d > win;
    const opens = addDays(end, -win);
    if (ahead) $('#renew-title').textContent = 'Your membership';
    const [badgeKind, badgeText] = membership.renewed ? ['ok', `Current through ${fmtShort(end)}`] : {
      current: ['ok', `Current through ${fmtShort(end)}`],
      // "Renews in" would promise it happens by itself. Auto-renew records the choice but isn't built (DESIGN.md D11),
      // so everyone sees "Renewal due" until it is; then membership.auto can bring "Renews in" back for them.
      soon: ['wait', `Renewal due in ${plural(d, 'day')}`],
      grace: ['due', `Renewal ${plural(-d, 'day')} overdue`],
      lapsed: ['due', `Lapsed since ${fmtShort(end)}`]
    }[s];
    $$('[data-status-badge]').forEach(el => el.innerHTML = `<span class="badge ${badgeKind}"><span class="led"></span>${badgeText}</span>`);

    // Renew tab
    $('[data-status-date]').textContent = fmtLong(end);
    $('[data-status-date-label]').textContent = s === 'lapsed' ? 'Ended' : s === 'grace' ? 'Was due' : 'Renewal date';
    $('#card-renew').hidden = ahead || membership.renewed || !['soon', 'grace', 'lapsed'].includes(s);
    $('#card-renew').textContent = s === 'lapsed' ? 'Renew my membership' : 'Renew now';
    $('[data-status-when]').textContent = d > 0 ? `${plural(d, 'day')} from today` : d === 0 ? 'Today' : `${plural(-d, 'day')} ago`;
    const note = $('[data-status-note]');
    const noteText = {
      grace: `<svg aria-hidden="true"><use href="#i-info"/></svg><span>Your renewal was due <span class="num">${fmtLong(end)}</span>. You're still a member for now. Renew by <span class="num">${fmtLong(graceEnd)}</span> to keep your <span class="num">${fmtMD(end)}</span> renewal date.</span>`,
      lapsed: `<svg aria-hidden="true"><use href="#i-info"/></svg><span>Your membership lapsed on <span class="num">${fmtLong(end)}</span>. When you renew, your new year starts the day you pay.</span>`
    }[s];
    // From the old spreadsheet: their next year starts the day they pay (the bylaws' transition clause).
    const calNote = `<svg aria-hidden="true"><use href="#i-info"/></svg><span>Dues used to run by the calendar year, so yours ${s === 'grace' ? 'ran' : 'run'} to <span class="num">${fmtLong(end)}</span>. ${s === 'grace' ? `You're still a member until <span class="num">${fmtLong(graceEnd)}</span>. ` : ''}When you renew, your year starts the day you pay and runs 12 months, and that day becomes your renewal date.</span>`;
    const shown = membership.calendar && (s === 'soon' || s === 'grace') ? calNote : noteText;
    note.hidden = membership.renewed || !shown;
    if (shown) note.innerHTML = shown;
    $('[data-new-term]').textContent = newTerm().map(fmtShort).join(' to ');
    $('#renew-pay').hidden = membership.renewed || ahead;
    $('#renew-pitch').hidden = ahead;
    $('#renew-done').hidden = !membership.renewed && !ahead;
    $('#renew-done').innerHTML = membership.renewed
      ? `<svg aria-hidden="true"><use href="#i-check"/></svg><span><b>You're renewed.</b> You're current through <span class="num">${fmtLong(end)}</span>. There's nothing more to do.</span>`
      : `<svg aria-hidden="true"><use href="#i-check"/></svg><span><b>You're paid up.</b> You're current through <span class="num">${fmtLong(end)}</span>, so there's nothing to pay now. Renewing opens on <span class="num">${fmtLong(opens)}</span>, and we'll email you a reminder in ${monthName(addDays(end, -30))}.</span>`;
    repaintAuto.renew();

    // My Profile
    const reminder = monthName(addDays(end, -30));
    $('[data-status-line]').innerHTML = membership.renewed
      ? `Thanks for renewing. You're current through <span class="num">${fmtLong(end)}</span>.`
      : {
        current: `You're current through <span class="num">${fmtLong(end)}</span>. Nothing to do until we send a reminder in ${reminder}.`,
        soon: `Your renewal date is <span class="num">${fmtLong(end)}</span>. Renewing early doesn't shorten your year. Your next year still starts on <span class="num">${fmtMD(end)}</span>.`,
        grace: `Your renewal was due <span class="num">${fmtLong(end)}</span>. You're still a member for now. Renew by <span class="num">${fmtLong(graceEnd)}</span> to keep your <span class="num">${fmtMD(end)}</span> renewal date.`,
        lapsed: `Your membership lapsed on <span class="num">${fmtLong(end)}</span>. Renew any time, and your new year starts the day you renew.`
      }[s];
    if (membership.calendar && !membership.renewed && (s === 'soon' || s === 'grace'))
      $('[data-status-line]').innerHTML = `Dues used to run by the calendar year, so yours ${s === 'grace' ? 'ran' : 'run'} to <span class="num">${fmtLong(end)}</span>. When you renew, your year starts the day you pay.`;
    if (ahead) $('[data-status-line]').innerHTML = `You're current through <span class="num">${fmtLong(end)}</span>. Nothing to do until renewing opens on <span class="num">${fmtLong(opens)}</span>.`;
    $('[data-status-cta]').hidden = membership.renewed || s === 'current' || ahead;
  };
  const renderPendingStatus = () => {
    // A renewal paid from a bank account: PayPal holds it for a few days. Don't ask for another.
    const end = membership.end;
    const line = SITE.pending.checking
      ? `PayPal hasn't told us yet whether your payment of $${Number(SITE.pending.amount).toFixed(2)} went through. We're checking, and we'll email you as soon as we know. Please don't pay again.`
      : `Thank you for renewing. PayPal is still processing your payment of $${Number(SITE.pending.amount).toFixed(2)} from ${fmtLong(isoDate(SITE.pending.since))}. Bank payments usually take 3 to 5 business days. We'll email you when it clears. There's no need to pay again.`;
    $$('[data-status-badge]').forEach(el => el.innerHTML = '<span class="badge wait"><span class="led"></span>' + (SITE.pending.checking ? 'Checking your payment' : 'Payment on its way') + '</span>');
    $('[data-status-date]').textContent = end ? fmtLong(end) : 'None';
    $('[data-status-when]').textContent = '';
    $('[data-status-note]').hidden = true;
    $('#renew-pay').hidden = true;
    $('#renew-pitch').hidden = true;
    $('#renew-done').hidden = false;
    $('#card-renew').hidden = true;
    $('[data-status-date-label]').textContent = 'Renewal date';
    $('#renew-done').innerHTML = `<svg aria-hidden="true"><use href="#i-info"/></svg><span>${esc(line)}</span>`;
    $('[data-status-line]').textContent = line;
    $('[data-status-cta]').hidden = true;
  };
  // A household member has nothing to renew: their leader does (DESIGN.md D25).
  const renderHouseholdStatus = () => {
    const L = membership.leader, s = membership.kind, end = membership.end;
    $('#renew-title').textContent = 'Your membership';
    $('#renew-pitch').hidden = true;
    $('#card-renew').hidden = true;
    const [badgeKind, badgeText] = s === 'lapsed' ? ['due', `Lapsed with ${L.first}'s`] : s === 'grace' ? ['wait', `Comes with ${L.first}'s`] : ['ok', `Comes with ${L.first}'s`];
    $$('[data-status-badge]').forEach(el => el.innerHTML = `<span class="badge ${badgeKind}"><span class="led"></span>${esc(badgeText)}</span>`);
    // A Lifetime or Industry leader's membership never expires, so it has no date (D36).
    const never = !end && s === 'current';
    $('[data-status-date-label]').textContent = s === 'lapsed' ? 'Ended' : 'Renewal date';
    $('[data-status-date]').textContent = never ? 'Never needed' : end ? fmtLong(end) : 'Set by ' + L.first;
    $('[data-status-when]').textContent = never ? '' : `${L.first} renews for your household`;
    const line = {
      lapsed: `${esc(L.name)}'s membership lapsed on <span class="num">${end ? fmtLong(end) : ''}</span>, and yours with it. When ${esc(L.first)} renews, yours comes back.`,
      grace: `Your membership comes with ${esc(L.name)}'s. ${esc(L.first)}'s renewal was due <span class="num">${end ? fmtLong(end) : ''}</span>. When ${esc(L.first)} renews, yours renews too.`,
      soon: `Your membership comes with ${esc(L.name)}'s. ${esc(L.first)}'s renewal is due <span class="num">${end ? fmtLong(end) : ''}</span>. When ${esc(L.first)} renews, yours renews too.`
    }[s] || (never ? `Your membership comes with ${esc(L.name)}'s, which never expires, so there are no dues for you to pay.`
      : `Your membership comes with ${esc(L.name)}'s, so there are no dues for you to pay. ${esc(L.first)} renews for your household.`);
    $('[data-status-note]').hidden = true;
    $('#renew-pay').hidden = true;
    $('#renew-done').hidden = false;
    $('#renew-done').innerHTML = `<svg aria-hidden="true"><use href="#i-people"/></svg><span>${line}</span>`;
    $('[data-status-line]').innerHTML = line;
    $('[data-status-cta]').hidden = true;
  };
  const renderSpecialStatus = () => {
    const k = membership.kind;
    $('#renew-title').textContent = k === 'none' ? 'Renew your membership' : 'Your membership';
    $('#renew-pitch').hidden = k !== 'none';
    $('#card-renew').hidden = true;
    $('[data-status-date-label]').textContent = 'Renewal date';  // lifetime members have nothing to renew
    const [badgeKind, badgeText, line] = {
      lifetime: ['ok', 'Lifetime member', 'You\'re a lifetime member. There are no dues to pay, ever.'],
      industry: ['ok', 'Industry member', 'You\'re an Industry member of the club. There are no dues to pay.'],
      none: ['due', 'Not a member yet', 'Your dues aren\'t paid yet. You can pay on the Join tab.']
    }[k];
    $$('[data-status-badge]').forEach(el => el.innerHTML = `<span class="badge ${badgeKind}"><span class="led"></span>${badgeText}</span>`);
    // A lifetime member never renews: say so, not "None".
    $('[data-status-date]').textContent = { lifetime: 'Never needed', industry: 'Never needed' }[k]
      || (membership.end ? fmtLong(membership.end) : 'Not a member yet');
    $('[data-status-when]').textContent = '';
    $('[data-status-note]').hidden = true;
    $('#renew-pay').hidden = true;
    $('#renew-done').hidden = false;
    $('#renew-done').innerHTML = `<svg aria-hidden="true"><use href="#i-info"/></svg><span>${line}</span>`;
    $('[data-status-line]').textContent = line;
    $('[data-status-cta]').hidden = true;
  };
