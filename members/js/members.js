  /* ---------- MEMBERS NEAR YOU (sample members, all fictional) ---------- */
  // From /api/finder: approved members only, with each member's own sharing choices (DESIGN.md D13).
  let NEARBY_MEMBERS = [];
  const MISSING_HOME = {
    'no-address': `Add your Arizona address on the Profile tab to see members near you. Only drive times are ever shown, never your address.`,
    'not-found': `Our map service didn't recognize your Arizona address. A club officer will place it on the map for you soon, and then you'll see members near you. Other members never see your address.`,
    'unchecked': `We couldn't reach the map service just now to look up your address. We'll try again soon, so please check back later.`
  };
  const isOn = sel => $(sel).getAttribute('aria-checked') === 'true';
  // Distance: one choice or none (any distance). Starts at under 45 minutes each visit.
  const DISTANCES = [30, 45, 60];
  let maxMins = 45;
  const renderDistPills = () => {
    $('[data-dist-pills]').innerHTML = DISTANCES.map(d =>
      `<button type="button" class="pill" data-dist="${d}" aria-pressed="${d === maxMins}"><span class="tick" aria-hidden="true"><svg><use href="#i-check"/></svg></span>Under ${d} minutes</button>`).join('');
  };
  $('[data-dist-pills]').addEventListener('click', e => {
    const b = e.target.closest('[data-dist]');
    if (!b) return;
    const d = Number(b.dataset.dist);
    maxMins = maxMins === d ? null : d;
    $$('[data-dist]').forEach(x => x.setAttribute('aria-pressed', String(Number(x.dataset.dist) === maxMins)));
    renderFinder();
  });
  // Order: nearest first (the server's order), by last name (a former President, 2026-12-20) or by
  // first name, the name club members mostly know each other by (owner, 2026-12-20).
  // Kept on this device, since someone who prefers names wants them every visit.
  const SORT_KEY = 'azav-members-sort';
  let sortBy = 'near';
  try { const s = localStorage.getItem(SORT_KEY); if (s === 'name' || s === 'first') sortBy = s; } catch (e) {}
  // The last word of the name, passing over Jr., Sr., II and the like: "Walt Brenner Jr." files under B.
  const lastName = m => {
    const w = m.name.trim().split(/\s+/);
    while (w.length > 1 && /^(jr|sr|ii|iii|iv)\.?,?$/i.test(w[w.length - 1])) w.pop();
    return w[w.length - 1];
  };
  const byName = (a, b) => lastName(a).localeCompare(lastName(b), undefined, {sensitivity: 'base'})
    || a.name.localeCompare(b.name, undefined, {sensitivity: 'base'});
  const byFirst = (a, b) => a.first.localeCompare(b.first, undefined, {sensitivity: 'base'}) || byName(a, b);
  const ordered = list => sortBy === 'name' ? [...list].sort(byName) : sortBy === 'first' ? [...list].sort(byFirst) : list;
  const orderWords = () => ({name: 'by last name', first: 'by first name'})[sortBy] || 'nearest first';
  const renderSortPills = () => {
    $$('[data-sort]').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.sort === sortBy)));
    $('[data-mf-order]').textContent = `Club members, ${orderWords()}.`;
  };
  $('[data-sort-pills]').addEventListener('click', e => {
    const b = e.target.closest('[data-sort]');
    if (!b || b.dataset.sort === sortBy) return;
    sortBy = b.dataset.sort;
    try { localStorage.setItem(SORT_KEY, sortBy); } catch (e) {}
    renderSortPills();
    renderFinder();
  });
  renderSortPills();
  // Each word typed must start a word of the member's name, or their nickname: "mi" finds Mike Brandt
  // and Jim Mitchell, "mike b" only Mike Brandt.
  const nameWords = m => `${m.name} ${m.first}`.toLowerCase().split(/[\s.'-]+/).filter(Boolean);
  const nameMatch = (m, q) => q.every(w => nameWords(m).some(n => n.startsWith(w)));
  const renderFinder = () => {
    const q = $('#mf-search').value.trim().toLowerCase().split(/[\s.'-]+/).filter(Boolean);
    if (q.length) {
      const found = ordered(NEARBY_MEMBERS.filter(m => nameMatch(m, q)));
      filterLabel();
      $('#mf-list').innerHTML = found.map(m => `<li class="card">${finderCard(m, pillSel.profile, true)}</li>`).join('');
      $('#mf-count').textContent = !found.length ? 'No one by that name.'
        : `${plural(found.length, 'member')} by that name, ${orderWords()}, at any distance. ${tapWord()} a member to see more.`;
      return;
    }
    // Every filter applies together: Only your people narrows what the others show (owner, 2026-12-16).
    const mineOnly = isOn('#mf-mine');
    const want = pillSel.finder;
    const within = NEARBY_MEMBERS.filter(m => !mineOnly || m.id).filter(m => maxMins == null || (m.mins != null && m.mins <= maxMins));
    const matches = within.filter(m => !want.size || m.interests.some(i => want.has(i)));
    const shown = ordered(matches.filter(m => !isOn('#mf-az') || !m.away));
    const away = matches.length - shown.length;
    const highlight = want.size ? want : pillSel.profile;
    const where = maxMins ? ` within ${maxMins} minutes` : '';
    filterLabel();
    $('#mf-list').innerHTML = shown.map(m => `<li class="card">${finderCard(m, highlight, true)}</li>`).join('');
    $('#mf-count').textContent = !$('#mf-missing').hidden ? ''
      : !NEARBY_MEMBERS.length ? 'No other members are listed yet.'
      : mineOnly && !NEARBY_MEMBERS.some(m => m.id) ? "None of your people yet. Scan a member's card, keep a note on someone or share your email address or phone number with them, and they'll show here."
      : !shown.length ? `Nobody${mineOnly ? ' of your people' : ''}${where} matches yet. Try a longer drive or fewer interests in Filters.`
      : `${mineOnly ? `${shown.length} of your people` : plural(shown.length, 'member')}${where}.${away ? ` ${plural(away, 'more member')} ${away === 1 ? 'is' : 'are'} away for the season.` : ''} ${want.size ? 'The interests you picked' : 'Interests you share'} are highlighted. ${tapWord()} a member to see more.`;
  };
  pillHooks.finder = renderFinder;
  $('#mf-list').addEventListener('click', e => {
    const b = e.target.closest('[data-pid]');
    const m = b && NEARBY_MEMBERS.find(x => String(x.pid) === b.dataset.pid);
    if (m) metOpen(m, false);
  });
  const filterLabel = () => {
    const n = (isOn('#mf-mine') ? 1 : 0) + pillSel.finder.size + (maxMins ? 1 : 0) + (isOn('#mf-az') ? 1 : 0);
    const open = $('#mf-filter-btn').getAttribute('aria-expanded') === 'true';
    $('#mf-filter-btn').textContent = open ? 'Close filters' : n ? `Filters (${n} on)` : 'Filters';
  };
  $('#mf-filter-btn').addEventListener('click', () => {
    const open = $('#mf-filter-btn').getAttribute('aria-expanded') !== 'true';
    $('#mf-filter-btn').setAttribute('aria-expanded', String(open));
    $('#mf-filter').hidden = !open;
    filterLabel();
  });
  // "A member in Peoria enjoys ...": cities and interests only, from /api/nearby (DESIGN.md D13).
  const renderNearby = async where => {
    let r;
    try { r = await api('nearby'); } catch (e) { return; }
    const people = '<svg style="width:22px;height:22px"><use href="#i-people"/></svg>';
    $(`[data-nearby="${where}"]`).innerHTML = r.examples.map(e =>
      `<li><div class="avatar" aria-hidden="true">${people}</div><div class="who"><span>A member in ${esc(e.city)} enjoys</span><b>${esc(listJoin(e.interests))}</b></div></li>`).join('');
    const more = r.total - r.examples.length;
    $(`[data-nearby-foot="${where}"]`).innerHTML = !r.examples.length ? ''
      : more > 0 ? `Plus <span class="num">${more}</span> more ${more === 1 ? 'member' : 'members'} across ${esc(r.region)}.` : '';
  };
  // Why there are no drive times, at the top of the tab, with a way to fix it.
  const showMissing = why => {
    $('#mf-missing').hidden = !why;
    $('[data-mf-missing]').textContent = MISSING_HOME[why] || '';
    $('[data-goto-address]').hidden = why === 'unchecked';
    $('[data-goto-address]').textContent = why === 'no-address' ? 'Add my address' : 'Check my address';
  };
  // A new member the club hasn't welcomed yet sees unnamed counts by interest, never names (D19).
  const renderMembersTab = async () => {
    const candidate = membership.welcomed === false && ['current', 'soon', 'grace'].includes(membership.kind);
    $('#mf-candidate').hidden = !candidate;
    $('#mf-finder').hidden = candidate;
    $('#mf-lapsed').hidden = true;
    if (!candidate) {
      let r = { members: [] };
      try { r = await api('finder'); } catch (e) {
        if (e.data && e.data.why === 'lapsed') {
          $('#mf-finder').hidden = true; showMissing(null);
          $('[data-mf-lapsed]').textContent = e.message;
          $('#mf-lapsed').hidden = false;
          return;
        }
      }
      NEARBY_MEMBERS = r.members || [];
      showMissing(r.missing);
      // No map point yet: no list, so no filter or "others see you" either, only the message above.
      $('#mf-finder').hidden = !!r.missing;
      return renderFinder();
    }
    let r = {};
    try { r = await api('nearby'); } catch (e) {}
    const d = r.drive || {};
    showMissing(d.missing);
    const mine = INTERESTS.filter(n => (ME.interests || []).includes(n));
    $('[data-mf-counts-lead]').hidden = !!d.missing;
    $('[data-mf-counts]').innerHTML = d.missing ? '' : mine.map(n => {
      const c = (d.counts || {})[n] || 0;
      // 1 or 2 is never told apart, here or in the total below, so no one member can be singled out.
      const label = c === 0 ? 'None yet' : c === 'few' ? '1 or 2 members' : `${c} members`;
      return `<li><span>${esc(n)}</span><span class="n">${label}</span></li>`;
    }).join('');
    $('[data-mf-counts-foot]').innerHTML = d.missing ? 'Once we can find your address, you\'ll see here how many members nearby share your interests.'
      : (mine.length ? '' : 'Pick your interests on the Profile tab to see counts here. ')
        + (d.total === 'few' ? '1 or 2 members live' : !d.total ? 'No members live yet' : `<span class="num">${d.total}</span> members live`)
        + ` within about ${d.minutes || 30} minutes of you.`;
  };
  $('#mf-az').addEventListener('switch', renderFinder);
  $('#mf-mine').addEventListener('switch', renderFinder);
  let mfTimer;
  $('#mf-search').addEventListener('input', () => { clearTimeout(mfTimer); mfTimer = setTimeout(renderFinder, 200); });
