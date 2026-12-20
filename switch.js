/* The club's logo and name, top left, open a panel to go to the website or one of the apps
   (owner, 2026-12-16: people tapped them expecting a way "home", and nothing happened).
   Shared by the public site, the Members app and the SC app. The page marks its logo with
   data-switch="site", "members" or "sc", for where it is. The Steering Committee choice shows
   only on a device where someone with an SC role has signed in (localStorage azav-sc, set by the
   apps); the SC app's own server still checks roles. Uses the page's own colour tokens.
   The name at the top right (data-here: "Club website", "My club", "Running the club") says which
   one this is, and opens a panel about it: how to install the app on this device, or that it's
   installed, and when this copy was updated; on the website, how to bookmark it (owner, 2026-12-20,
   replacing the Install cards on several tabs, DESIGN.md D38).
   Without this script the logo is a plain link to the website and the name stays hidden. Pages load it stamped with its
   hash (tools/stamp.py for the apps, tools/mock_site.py for the website): run both after changing it. */
(function () {
  var brand = document.querySelector('[data-switch]');
  if (!brand || typeof HTMLDialogElement !== 'function') return;
  var here = brand.getAttribute('data-switch');
  var standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  var LOGO = '/assets/azav-logo-96.png';
  var APPS = {
    site: { href: '/', name: 'Club website', what: 'Meetings, events and newsletters, open to everyone.', icon: LOGO },
    members: { href: '/members/', name: 'My club', what: 'Your membership, meetings and fellow members.', icon: '/assets/azav-icon-192.png' },
    sc: { href: '/sc/', name: 'Running the club', what: 'For the Steering Committee, by role.', icon: '/assets/azav-sc-icon-192.png' }
  };

  var css = document.createElement('style');
  css.textContent =
    '.sw-dialog { width: calc(100% - 24px); max-width: 480px; max-height: calc(100% - 24px); margin: auto; padding: 0; border: 1px solid var(--line-strong); border-radius: 24px; background: var(--card); color: var(--text); box-shadow: 0 20px 60px rgba(0,0,0,.45); font: inherit; font-size: 18px; line-height: 1.55; overflow: auto; overscroll-behavior: contain; }' +
    '.sw-dialog::backdrop { background: rgba(0,0,0,.55); }' +
    '.sw-body { padding: 22px 20px 16px; display: flex; flex-direction: column; gap: 12px; }' +
    '.sw-body h2 { margin: 0 0 4px; font-family: "Newsreader", Georgia, serif; font-size: 26px; font-weight: 600; line-height: 1.25; }' +
    '.sw-opt { display: flex; align-items: center; gap: 14px; min-height: 64px; padding: 12px 16px; border: 1px solid var(--line-strong); border-radius: 16px; background: transparent; color: var(--text); text-decoration: none; text-align: left; font: inherit; line-height: 1.4; cursor: pointer; width: 100%; box-sizing: border-box; }' +
    '.sw-opt img { flex: none; width: 44px; height: 44px; border-radius: 50%; }' +
    '.sw-opt b { display: block; font-size: 19px; }' +
    '.sw-opt .sw-what { display: block; color: var(--text-2); font-size: 16px; }' +
    '.sw-opt[aria-current="page"] { border-color: var(--accent); border-width: 2px; }' +
    '.sw-opt:focus-visible, .sw-close:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }' +
    '.here-btn { display: inline-flex; align-items: center; gap: 6px; margin-left: auto; min-height: 54px; max-width: 7.75em; padding: 6px 10px 6px 12px; border: 1px solid var(--line-strong); border-radius: 14px; background: transparent; color: var(--text); font: inherit; font-size: 16px; font-weight: 600; line-height: 1.25; text-align: right; cursor: pointer; -webkit-tap-highlight-color: transparent; }' +
    '.here-btn[hidden] { display: none; }' +
    '.here-btn svg { flex: none; width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }' +
    '.here-btn:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }' +
    '.sw-body p { margin: 0; }' +
    '.sw-body .sw-what, .sw-note { color: var(--text-2); font-size: 16px; }' +
    '.sw-body h3 { margin: 8px 0 0; font-size: 19px; }' +
    '.sw-body ol { margin: 0; padding-left: 26px; display: flex; flex-direction: column; gap: 6px; }' +
    '.sw-install { min-height: 54px; border: 0; border-radius: 14px; background: var(--accent); color: var(--on-accent, #121417); font: inherit; font-weight: 700; cursor: pointer; }' +
    '.sw-install:focus-visible { outline: 3px solid var(--accent); outline-offset: 3px; }' +
    '.sw-close { min-height: 54px; border: 0; border-radius: 14px; background: transparent; color: var(--accent); font: inherit; font-weight: 700; cursor: pointer; }';
  document.head.appendChild(css);

  var d = document.createElement('dialog');
  d.className = 'sw-dialog';
  d.setAttribute('aria-labelledby', 'sw-title');
  document.body.appendChild(d);

  // Built each time it opens: the apps learn about an SC role only after the page has loaded.
  function fill() {
    var sc = here === 'sc';
    try { sc = sc || localStorage.getItem('azav-sc') === '1'; } catch (e) {}
    var opts = [Object.assign({ id: 'site' }, APPS.site), Object.assign({ id: 'members' }, APPS.members)];
    if (sc) opts.push(Object.assign({ id: 'sc' }, APPS.sc, { href: here === 'members' && standalone ? '/sc/?from=members-app' : '/sc/' }));
    d.innerHTML = '<div class="sw-body"><h2 id="sw-title">Where would you like to go?</h2>' +
      opts.map(function (o) {
        var inner = '<img src="' + o.icon + '" alt="" width="44" height="44"><span><b>' + o.name + '</b><span class="sw-what">' +
          (o.id === here ? "You're here." : o.what) + '</span></span>';
        // Where they already are just closes the panel.
        return o.id === here ? '<button type="button" class="sw-opt" aria-current="page" data-sw-close>' + inner + '</button>'
                             : '<a class="sw-opt" href="' + o.href + '">' + inner + '</a>';
      }).join('') +
      '<button type="button" class="sw-close" data-sw-close>Close</button></div>';
    d.querySelectorAll('img').forEach(function (i) {
      i.addEventListener('error', function () { if (i.src.indexOf(LOGO) < 0) i.src = LOGO; }, { once: true });
    });
  }

  d.addEventListener('click', function (e) {
    if (e.target === d || e.target.closest('[data-sw-close]')) d.close();
    if (e.target.closest('[data-sw-install]')) {
      var offer = window.azavInstall;
      window.azavInstall = null;  // Chrome's offer can be used once
      d.close();
      if (offer) offer.prompt();
    }
  });

  /* ---------- The name at the top right: which app this is, and putting it on this device ---------- */
  var ua = navigator.userAgent;
  var ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  var touch = matchMedia('(pointer: coarse)').matches;
  var device = !touch ? 'computer' : Math.min(screen.width, screen.height) >= 600 ? 'tablet' : 'phone';
  var tap = touch ? 'Tap' : 'Click';
  var firefoxDesktop = /Firefox\//.test(ua) && !touch;
  var mac = /Mac/.test(navigator.platform || ua);
  function esc(t) { return String(t).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function stored(store, key) { try { return store.getItem(key) === '1'; } catch (e) { return false; } }

  function installPart(app) {
    var n = '<b>' + esc(app.name) + '</b>';
    if (here === 'site') {
      if (ios) return '<p>To keep it handy, tap the Share button, then <b>Add to Home Screen</b> or <b>Add Bookmark</b>.</p>';
      if (touch) return '<p>To keep it handy, tap <b>\u22EE</b> at the top right, then <b>Add to Home screen</b>, or the star to bookmark it.</p>';
      return '<p>To keep it handy, bookmark it: press <b>' + (mac ? '\u2318+D' : 'Ctrl+D') + '</b>.</p>';
    }
    if (standalone) return "<p>You're using the installed app.</p>";
    if (window.azavInstall) return '<p>Put ' + n + ' on this ' + device + ' with its own icon. It opens full screen, like any other app. No app store needed.</p>' +
      '<button type="button" class="sw-install" data-sw-install>Install ' + esc(app.name) + '</button>';
    if (ios) return '<h3>Put ' + esc(app.name) + ' on your Home Screen</h3><ol>' +
      (/CriOS|EdgiOS|FxiOS/.test(ua)
        ? '<li>Tap the Share button, a square with an arrow pointing up, at the top right beside the address. If you don\'t see it, look in the browser\'s menu.</li>'
        : '<li>In Safari, tap the Share button, a square with an arrow pointing up. It\'s usually in the bar at the bottom of the screen. If you see <b>\u2022\u2022\u2022</b> there instead, tap that first. (The menu beside the address has no Share.)</li>') +
      '<li>Tap <b>Add to Home Screen</b>. If you don\'t see it, tap <b>View More</b> first, then look down the list.</li>' +
      '<li>Leave <b>Open as Web App</b> on, then tap <b>Add</b>.</li></ol>' +
      '<p class="sw-note">The new icon opens ' + esc(app.name) + ' full screen. If it asks you to sign in, use the code we email you.</p>';
    if (stored(localStorage, window.azavInstalledKey)) return '<p>' + n + ' is already installed on this ' + device + '. Open it from its icon.</p>';
    if (here === 'sc' && stored(sessionStorage, 'azav-from-members-app'))
      return '<p>You opened this from inside My club, which can\'t install a second app. ' + tap + ' <b>\u22EE</b> at the top right and choose <b>Open in Chrome</b>. The Install button is there.</p>';
    if (firefoxDesktop) return '<p>Firefox can\'t install apps on a computer. Bookmark this page (<b>' + (mac ? '\u2318+D' : 'Ctrl+D') + '</b>), or open it in Chrome or Edge to install it.</p>';
    if (touch) return '<p>Your browser isn\'t offering to install it right now. Tap its menu (<b>\u22EE</b> at the top right in Chrome), then <b>Install app</b> or <b>Add to Home screen</b>.</p>';
    return '<p>Your browser isn\'t offering to install it right now. In Chrome or Edge, use the install icon at the right end of the address bar, or look for <b>Install</b> in the <b>\u22EE</b> menu.</p>';
  }

  // When this copy of the app was last changed: the page's own date, which changes with every update
  // (D30). It tells the owner at a glance whether a tester has the new version. Not on the website.
  function updatedPart() {
    if (here === 'site') return '';
    var t = new Date(document.lastModified);
    if (isNaN(t) || Date.now() - t < 60e3) return '';  // no date from the server: say nothing
    var o = { month: 'long', day: 'numeric' };
    if (t.getFullYear() !== new Date().getFullYear()) o.year = 'numeric';
    return '<p class="sw-note num">This copy was updated on ' + t.toLocaleDateString('en-US', o) + '.</p>';
  }

  function fillHere() {
    var app = APPS[here];
    d.innerHTML = '<div class="sw-body"><h2 id="sw-title">' + esc(app.name) + '</h2>' +
      '<p class="sw-what">' + esc(app.what) + '</p>' + installPart(app) + updatedPart() +
      '<button type="button" class="sw-close" data-sw-close>Close</button></div>';
  }

  var hereBtn = document.querySelector('[data-here]');
  if (hereBtn && APPS[here]) {
    hereBtn.textContent = APPS[here].name;
    hereBtn.insertAdjacentHTML('beforeend', '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 5l4.5 4.5L11.5 5"/></svg>');
    hereBtn.setAttribute('aria-haspopup', 'dialog');
    hereBtn.hidden = false;
    hereBtn.addEventListener('click', function () { fillHere(); d.showModal(); });
    // Chrome's offer can come a moment after the page loads: show the button as soon as it does.
    document.addEventListener('azav-installable', function () { if (d.open && d.querySelector('h2').textContent === APPS[here].name) fillHere(); });
    addEventListener('appinstalled', function () { window.azavInstall = null; });
  }
  brand.setAttribute('aria-haspopup', 'dialog');
  brand.addEventListener('click', function (e) {
    e.preventDefault();
    fill();
    d.showModal();
  });
})();
