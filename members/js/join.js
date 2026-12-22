  /* ---------- JOIN WIZARD ---------- */
  const stepNames = { 1: 'Welcome', 2: 'Your details', 3: 'Dues & payment', 4: 'All set', 5: 'Payment on its way', 6: 'Checking your payment' };
  let step = 1;
  const goStep = n => {
    step = n;
    $$('#view-join [data-step]').forEach(s => s.hidden = Number(s.dataset.step) !== n);
    $('#join-progress').hidden = n >= 4;
    $('#step-label').textContent = `Step ${Math.min(n, 3)} of 3`;
    $('#step-name').textContent = stepNames[n];
    $$('#join-progress .progress-track span').forEach((s, i) => { s.classList.toggle('on', i < n); s.classList.toggle('current', i === n - 1); });
    toTop('smooth');
    if (n === 3) showPayButtons('join');
    const h = $(`#view-join [data-step="${n}"] h1`);
    if (h) { h.setAttribute('tabindex', '-1'); h.focus({ preventScroll: true }); }
  };
  // The same checks the server makes (member_views.address_missing): only what's certainly wrong.
  // pre: '' for the Arizona home (#j-a1, #j-city ...), 'b' for the second address (#j-b1, #j-bcity ...).
  const addrId = (pre, f) => `#j-${f === '1' ? (pre || 'a') : pre}${f}`;
  const addrMissing = (pre) => {
    const v = f => $(addrId(pre, f)).value.trim();
    if (!v('1')) return ['1', 'Please enter the street address.'];
    if (!/\d/.test(v('1')) && !/\bbox\b/i.test(v('1'))) return ['1', 'Please include the house number, like 1234 W Main St.'];
    if (!v('city')) return ['city', 'Please enter the city.'];
    if (!v('state')) return ['state', 'Please enter the state, like AZ.'];
    if (!/^\d{5}(-?\d{4})?$/.test(v('zip').replace(/\s/g, ''))) return ['zip', 'Please enter a 5-digit ZIP code.'];
    return null;
  };
  const showAddrErr = (pre, miss) => {
    const box = $(pre ? '#j-baddr-err' : '#j-addr-err');
    ['1', 'city', 'state', 'zip'].forEach(f => $(addrId(pre, f)).setAttribute('aria-invalid', String(!!miss && miss[0] === f)));
    box.textContent = miss ? miss[1] : ''; box.hidden = !miss;
    return !miss;
  };
  let mapOkFor = '';  // the address the joiner said is right although the map didn't find it
  const addrKey = () => ['a1', 'city', 'state', 'zip'].map(f => $(`#j-${f}`).value.trim().toLowerCase()).join('|');
  const checkOnMap = async () => {
    const note = $('#j-map-note');
    if (mapOkFor === addrKey()) return true;
    let r;
    try { r = await api('address-check', { line1: $('#j-a1').value, city: $('#j-city').value, state: $('#j-state').value, zip: $('#j-zip').value }); }
    catch (e) { return true; }  // can't check now: don't hold them up
    if (r.found !== false) { note.hidden = true; return true; }
    mapOkFor = addrKey();
    note.querySelector('span').textContent = `We couldn't find this address on the map. Please check the street and ZIP code. If it's right, ${TAP.toLowerCase()} Continue again.`;
    note.hidden = false;
    note.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    return false;
  };
  // Already on file, or an earlier payment still open: say so here, before the dues.
  let takenEmail = '';  // the last address the server said is on file, so it isn't asked (and counted) twice
  const emailNow = () => $('#j-email').value.trim().toLowerCase();
  const canJoin = async () => {
    if (takenEmail && takenEmail === emailNow()) { showTaken(true); return false; }
    try { await api('join', { ...joinData(), check: true }); return true; }
    catch (e) {
      if (!e.status || e.status >= 500) return true;  // can't check now: paying checks again
      payError('join', e);
      return false;
    }
  };
  // As they leave the email box, before they type an address. It only shows the message: they're already
  // on their way to the next box, so the cursor and the page stay put. Anything else waits for Continue.
  $('#j-email').addEventListener('change', async () => {
    const asked = emailNow();
    if (!EMAIL_OK.test(asked) || asked === takenEmail) return;
    try { await api('join', { email: asked, check: 'email' }); }
    catch (e) { if (e.data && e.data.exists && asked === emailNow()) showTaken(false); }
  });
  $('#j-email').addEventListener('input', () => {
    const same = !!takenEmail && takenEmail === emailNow();
    $('#j-email-taken').hidden = !same; $('#j-email').setAttribute('aria-invalid', String(same));
  });
  // A changed address: the map's note was about the old one.
  ['#j-a1', '#j-city', '#j-state', '#j-zip'].forEach(id => $(id).addEventListener('input', () => { $('#j-map-note').hidden = true; }));
  // A US number with its area code, or none: the same rule as the server (club/phones.py).
  const phoneOk = v => {
    const t = String(v || '').normalize('NFKC').replace(/[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff\u00a0]/g, ' ').trim();
    if (!t) return true;
    if (/[^\d\s().+-]/.test(t)) return false;
    let d = t.replace(/\D/g, '');
    if (d.length === 11 && d[0] === '1') d = d.slice(1);
    return d.length === 10 && !(t[0] === '+' && !t.slice(1).trim().startsWith('1'));
  };
  const PHONE_PROBLEM = 'Please enter a US phone number with its area code, like 602-555-0123. Leave out any extension or note.';
  const EMAIL_OK = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  const validateStep2 = () => {
    const name = $('#j-name'), email = $('#j-email'), phone = $('#j-phone');
    const nameOk = name.value.trim().split(/\s+/).length >= 2;
    const emailOk = EMAIL_OK.test(email.value.trim());
    name.setAttribute('aria-invalid', String(!nameOk)); $('#j-name-err').hidden = nameOk;
    email.setAttribute('aria-invalid', String(!emailOk)); $('#j-email-err').hidden = emailOk; $('#j-email-taken').hidden = true;
    const noPhone = !phone.value.trim(), phOk = !noPhone && phoneOk(phone.value);
    if (!phOk) $('#j-phone-err').textContent = noPhone ? 'Please enter your phone number.' : PHONE_PROBLEM;
    phone.setAttribute('aria-invalid', String(!phOk)); $('#j-phone-err').hidden = phOk;
    if (!nameOk) { name.focus(); return false; }
    if (!emailOk) { email.focus(); return false; }
    if (!phOk) { phone.focus(); return false; }
    const home = addrMissing(''), away = isOn('#j-snow') ? addrMissing('b') : null;
    showAddrErr('', home); showAddrErr('b', away);
    if (home) { $(addrId('', home[0])).focus(); return false; }
    if (away) { $(addrId('b', away[0])).focus(); return false; }
    return true;
  };
  const fillSummary = () => {
    const full = $('#j-name').value.trim(), nick = $('#j-nick').value.trim();
    const parts = full.split(/\s+/);
    $('[data-join-name]').textContent = nick ? `${parts[0]} “${nick}” ${parts.slice(1).join(' ')}` : full;
    $('[data-join-first]').textContent = nick || parts[0];
    $('[data-join-email]').textContent = $('#j-email').value.trim();
    renderCounts();
  };

  // Before joining, people see how many members share each interest, never who they are.
  // Sample counts. Anything under 3 shows as "a few" so nobody can be singled out.
  let NEARBY_BY_INTEREST = {}, NEARBY_TOTAL = 0;  // from /api/interest-counts: counts only, never names
  const renderCounts = () => {
    const picked = INTERESTS.filter(n => pillSel.join.has(n));
    const list = $('[data-interest-counts]');
    list.hidden = picked.length === 0;
    list.innerHTML = picked.map(n => {
      const c = NEARBY_BY_INTEREST[n] || 0;
      const label = !c ? 'None yet' : c === 'few' || c < 3 ? '1 or 2 members' : `${c} members`;
      return `<li><span>${esc(n)}</span><span class="n">${label}</span></li>`;
    }).join('');
    $('[data-counts-foot]').innerHTML = `The club has <span class="num">${NEARBY_TOTAL}</span> members.`;
  };
  $$('#view-join [data-next]').forEach(b => b.addEventListener('click', async () => {
    if (step === 2) {
      if (!validateStep2()) return;
      b.disabled = true;
      const go = await canJoin() && await checkOnMap();
      b.disabled = false;
      if (!go) return;
      fillSummary();
    }
    goStep(step + 1);
  }));
  $$('#view-join [data-back]').forEach(b => b.addEventListener('click', () => goStep(step - 1)));

  const jSnow = $('#j-snow');
  jSnow.addEventListener('switch', e => {
    $('#j-second').hidden = !e.detail;
    if (e.detail) {
      // Bring the new form's top ("When do you use this address?") up under the header, smoothly.
      const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
      requestAnimationFrame(() => $('#j-second').scrollIntoView({ block: 'start', behavior: calm ? 'auto' : 'smooth' }));
    }
    const s = $('[data-season-group="j"] [aria-checked="true"]').dataset.season;
    $('[data-primary-tag]').textContent = primaryTag(e.detail ? s : null);
  });
  wireSeason($('[data-season-group="j"]'), s => {
    $('[data-season-tag]').textContent = seasonTag(s);
    $('[data-primary-tag]').textContent = primaryTag(s);
  });

  /* ---------- PayPal sheet ---------- */
  let ppContext = 'join', ppCheckout = null;
  const openPP = (ctx, checkout) => {
    ppContext = ctx; ppCheckout = checkout;
    const auto = autoState[ctx];
    $('#pp-billing').textContent = auto ? 'Yearly, auto-renew' : 'One-time, 1 year';
    $('#pp-next').textContent = auto ? (ctx === 'join' ? fmtShort(addYear(TODAY)) : fmtShort(newTerm()[1])) : 'None. We\'ll email a reminder.';
    $('#pp-scrim').hidden = false;
    $('#pp-confirm').focus();
  };
  const closePP = () => { $('#pp-scrim').hidden = true; };
  $$('[data-paypal]').forEach(b => b.addEventListener('click', () => startPay(b.dataset.paypal, b)));
  $('#pp-cancel').addEventListener('click', closePP);
  $('#pp-scrim').addEventListener('click', e => { if (e.target.id === 'pp-scrim') closePP(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#pp-scrim').hidden) closePP(); });
  $('#pp-confirm').addEventListener('click', async () => {
    const b = $('#pp-confirm');
    b.disabled = true;
    try {
      await api('pay/pretend/' + ppCheckout, {});
      closePP();
      await paid(ppContext);
    } catch (e) { toast(e.message, 'info'); }
    finally { b.disabled = false; }
  });
