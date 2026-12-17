  /* ---------- MY CLUB CARD ---------- */
  // In the live app the code holds a random token that only the club's server can look up.
  // It carries no name, address or member number.
  let CARD_CODE = '';
  // Draw a QR code as SVG from the library's module grid. qrcodejs 1.0.0 skips its own
  // canvas-to-image step on any browser whose user agent says "Android 10" or later
  // (its version check only reads one digit), so we only use it to compute the pattern.
  const qrSVG = text => {
    const q = new window.QRCode(document.createElement('div'), { text, width: 64, height: 64, correctLevel: window.QRCode.CorrectLevel.M });
    const m = q._oQRCode, n = m.getModuleCount();
    let d = '';
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (m.isDark(r, c)) d += `M${c} ${r}h1v1h-1z`;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${n} ${n}" shape-rendering="crispEdges" aria-hidden="true"><rect width="${n}" height="${n}" fill="#ffffff"/><path d="${d}" fill="#111111"/></svg>`;
  };
  const makeQR = (box, size) => {
    if (!CARD_CODE || box.dataset.done === CARD_CODE) return;
    box.dataset.done = CARD_CODE;
    box.innerHTML = '';
    // Without the code library there's no code to show. Say so, rather than draw one that won't scan.
    if (window.QRCode) {
      box.innerHTML = qrSVG(CARD_CODE);
    } else {
      box.dataset.done = '';
      box.innerHTML = `<p class="qr-missing">Your code didn't load. Check your connection, then close the club app and open it again. At the door, the greeter can also find you by name.</p>`;
    }
  };
  const renderQR = () => makeQR($('#qr'), 220);

  // Full-screen code: black on white, as large as the screen allows
  const openFull = () => {
    makeQR($('#qr-full-code'), 600);
    $('#qr-full').hidden = false;
    $('#qr-full').focus();
  };
  const closeFull = () => { $('#qr-full').hidden = true; $('#qr-open').focus(); };
  $('#qr-open').addEventListener('click', openFull);
  $('#qr-full').addEventListener('click', closeFull);
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#qr-full').hidden) closeFull(); });

  // Keep the screen on while the card is showing, so it doesn't dim while you wait at the door.
  let wakeLock = null, onCard = false;
  const lockScreen = async () => {
    if (!('wakeLock' in navigator) || !onCard || document.visibilityState !== 'visible' || wakeLock) return;
    try {
      wakeLock = await navigator.wakeLock.request('screen');
      wakeLock.addEventListener('release', () => { wakeLock = null; });
    } catch (e) { wakeLock = null; }
  };
  const unlockScreen = () => { if (wakeLock) { wakeLock.release().catch(() => {}); wakeLock = null; } };
  document.addEventListener('visibilitychange', lockScreen);
  $('#wake-note').textContent = 'wakeLock' in navigator ? 'Your screen stays on while this card is open. ' : '';

  // Add to Google Wallet / Apple Wallet. Each phone sees only the button it can use.
  const ua = navigator.userAgent;
  const platform = /Android/i.test(ua) ? 'google' : /iPhone|iPad|iPod/i.test(ua) ? 'apple' : null;
  // Apple Wallet is on hold (it needs a $99/year Apple Developer account). iPhones get a Home Screen tip instead.
  // A computer has no wallet app: no card at all, rather than a button that can't work (owner, 2026-12-12).
  // Google Wallet is hidden until the club has a Google Wallet issuer account and the server makes real
  // passes (owner, 2026-12-15). Set this true then, and drop the stand-in panel's "Prototype" wording.
  const GOOGLE_WALLET_READY = false;
  if (!platform || (platform === 'google' && !GOOGLE_WALLET_READY)) $('#wallet-card').remove();
  if (platform === 'apple') {
    $('#wallet-card').innerHTML = '<div class="section-title"><h3>Open your card with one tap</h3><p class="muted">In Safari, tap the Share button, then Add to Home Screen. Your club card is then one tap away at the door.</p></div>';
  }
  const WALLET = {
    google: { name: 'Google Wallet', note: 'Google Wallet shows the code at full brightness, works without a signal, and also puts the card on a Wear OS watch paired with this phone. When you renew, the card updates by itself.' }
  };
  let walletPick = 'google';
  const passStatus = () => {
    if (membership.kind === 'lifetime') return 'Lifetime member';
    if (membership.kind === 'industry') return 'Industry member';
    const s = statusOf(), end = fmtShort(membership.end);
    if (membership.renewed || s === 'current') return `Current through ${end}`;
    if (s === 'soon') return `Renewal due ${end}`;
    return s === 'grace' ? `Renewal overdue since ${end}` : `Lapsed ${end}`;
  };
  const closeWallet = () => { $('#wallet-scrim').hidden = true; };
  $$('[data-wallet]').forEach(b => b.addEventListener('click', () => {
    walletPick = b.dataset.wallet;
    const w = WALLET[walletPick];
    $$('[data-wallet-name]').forEach(el => el.textContent = w.name);
    $('[data-wallet-note]').textContent = w.note;
    $('[data-pass-status]').textContent = passStatus();
    makeQR($('#pass-qr'), 300);
    $('#wallet-scrim').hidden = false;
    $('#wallet-ok').focus();
  }));
  $('#wallet-cancel').addEventListener('click', closeWallet);
  $('#wallet-scrim').addEventListener('click', e => { if (e.target.id === 'wallet-scrim') closeWallet(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !$('#wallet-scrim').hidden) closeWallet(); });
  $('#wallet-ok').addEventListener('click', () => {
    closeWallet();
    const b = $(`[data-wallet="${walletPick}"]`);
    b.disabled = true;
    b.innerHTML = `<svg aria-hidden="true"><use href="#i-check"/></svg> Saved in ${WALLET[walletPick].name}`;
    toast(`Your club card is in ${WALLET[walletPick].name}.`);
  });


  document.addEventListener('view', e => {
    onCard = e.detail === 'meetings';
    if (onCard) { renderQR(); lockScreen(); } else unlockScreen();
    if (e.detail === 'members') renderMembersTab();
    if (e.detail === 'profile') renderSharePreview();
  });
