  /* ---------- Payments ---------- */
  $('[data-goto-door]').addEventListener('click', () => showTab('door', true));
  const renderPayments = async () => {
    let r;
    try { r = await api('sc/payments'); } catch (e) { return fail(e); }
    const list = r.payments;
    const of = hows => list.filter(x => hows.includes(x.method));
    const ways = [['Cash', ['cash']], ['Checks', ['check']], ['PayPal', ['paypal', 'pretend']]]
      .map(([label, hows]) => ({ label, items: of(hows) })).filter(w => w.items.length);
    const total = xs => money(xs.reduce((a, x) => a + Number(x.amount), 0));
    $('#pay-sums').innerHTML = ways.map(w => `<div class="dues-line"><span>${w.label}, ${plural(w.items.length, 'payment')}</span><span class="amt num">${total(w.items)}</span></div>`).join('')
      + (ways.length > 1 ? `<div class="dues-total"><span>Total</span><span class="amt num">${total(list)}</span></div>` : '');
    const how = x => x.method === 'check' ? `check ${x.check_number}` : x.method === 'pretend' ? 'pretend PayPal' : x.method === 'paypal' ? 'PayPal' : 'cash';
    $('#payment-list').innerHTML = list.length
      ? list.map(x => `<li class="row-static"><div class="who"><b>${esc(x.name)}</b><span>${x.purpose === 'join' ? 'Joined' : 'Renewed'}, ${esc(how(x))}, ${money(x.amount)}. ${x.by === 'PayPal' ? 'Paid in My club.' : `Taken by ${esc(x.by)}.`}</span></div><span class="when">${esc(x.at)}</span></li>`).join('')
      : '<li class="row-static empty">No payments yet today. Cash, checks and PayPal payments show here as they come in.</li>';
    const pending = r.pending || [];
    $('#pending-card').hidden = !pending.length;
    $('#pending-list').innerHTML = pending.map(x => `<li class="row-static"><div class="who"><b>${esc(x.name)}</b><span>${x.purpose === 'join' ? 'Joining' : 'Renewing'}, ${money(x.amount)} ${x.checking ? 'through PayPal. PayPal hasn\'t confirmed it yet, and the app is checking' : 'by bank payment through PayPal'}.</span></div><span class="when num">Since ${esc(fmtShort(x.since))}</span></li>`).join('');
  };
  wireSearch($('#pay-search'), $('#pay-results'), p => {
    const s = p.membership.status;
    if (s === 'lifetime') { toast(`${p.name} is a lifetime member and pays no dues.`, 'info'); return; }
    if (s === 'industry') { toast(`${p.name} is an Industry member and pays no dues.`, 'info'); return; }
    openPay({ person: p });
  }, 'No one by that name.');
