/* The club's logo and name, top left, open a panel to go to the website or one of the apps
   (owner, 2026-12-16: people tapped them expecting a way "home", and nothing happened).
   Shared by the public site, the Members app and the SC app. The page marks its logo with
   data-switch="site", "members" or "sc", for where it is. The Steering Committee choice shows
   only on a device where someone with an SC role has signed in (localStorage azav-sc, set by the
   apps); the SC app's own server still checks roles. Uses the page's own colour tokens.
   Without this script the logo is a plain link to the website. Pages load it stamped with its
   hash (tools/stamp.py for the apps, tools/mock_site.py for the website): run both after changing it. */
(function () {
  var brand = document.querySelector('[data-switch]');
  if (!brand || typeof HTMLDialogElement !== 'function') return;
  var here = brand.getAttribute('data-switch');
  var standalone = matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  var LOGO = '/assets/azav-logo-96.png';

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
    var opts = [
      { id: 'site', href: '/', name: 'Club website', what: 'Meetings, events and newsletters, open to everyone.', icon: LOGO },
      { id: 'members', href: '/members/', name: 'Members app', what: 'Your membership, meetings and fellow members.', icon: '/assets/azav-icon-192.png' }
    ];
    if (sc) opts.push({ id: 'sc', href: here === 'members' && standalone ? '/sc/?from=members-app' : '/sc/',
                        name: 'Steering Committee app', what: 'Running the club, by role.', icon: '/assets/azav-sc-icon-192.png' });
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
  });
  brand.setAttribute('aria-haspopup', 'dialog');
  brand.addEventListener('click', function (e) {
    e.preventDefault();
    fill();
    d.showModal();
  });
})();
