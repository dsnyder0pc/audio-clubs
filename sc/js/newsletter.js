  /* ---------- Newsletter: the editor uploads the month's PDF (DESIGN.md D16) ---------- */
  let NL = null, nlMonth = '', nlAsk = '';
  // "57 members, 1 of them a test account": the Membership tab's count leaves test accounts out (D36).
  const nlWho = () => `${NL.recipients} members` + (NL.test_recipients ? `, ${NL.test_recipients} of them ${NL.test_recipients === 1 ? 'a test account' : 'test accounts'}` : '');
  const nlIssueCard = o => {
    const i = o.issue;
    if (!i) return `
      <div class="card stack" data-nl="${o.month}">
        <h2 style="font-size:24px">${esc(o.name)} issue</h2>
        ${o.late ? `<div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>This issue is late. Upload it now, and it goes to ${nlWho()} on ${esc(o.scheduled)}.</span></div>`
          : `<p>${!o.early ? `Upload it by ${esc(o.scheduled)}, and it goes to ${nlWho()} then.` : `Ready early? Upload it now, and it goes to members on ${esc(o.scheduled)}.`}</p>`}
        <p class="error" role="alert" hidden></p>
        <button class="btn ${!o.early ? 'btn-primary' : 'btn-secondary'}" type="button" data-nl-act="pick">Choose the PDF</button>
      </div>`;
    const ask = nlAsk && nlMonth === o.month ? nlAsk : '';
    return `
      <div class="card stack" data-nl="${o.month}">
        <h2 style="font-size:24px">${esc(o.name)} issue</h2>
        ${i.problem ? `<div class="notice" role="status"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Not sent yet. ${esc(i.problem)} You don't need to do anything.</span></div>`
          : `<div class="notice on" role="status"><svg aria-hidden="true"><use href="#i-check"/></svg><span>${i.sending ? `Going out to ${nlWho()} within 15 minutes.` : `Goes to ${nlWho()} on ${esc(i.send_at)}.`}</span></div>`}
        <p class="muted">${i.file_name ? `<b class="file-name">${esc(i.file_name)}</b>, uploaded` : 'Uploaded'} ${esc(i.uploaded)}${i.uploaded_by ? ` by ${esc(i.uploaded_by)}` : ''}.</p>
        <a class="btn btn-secondary" href="${esc(i.url)}" target="_blank" rel="noopener">Open the PDF</a>
        <p class="error" role="alert" hidden></p>
        ${ask === 'send' ? `
          <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Send the ${esc(o.name)} newsletter to ${nlWho()} now? It goes out within 15 minutes and can't be taken back.</span></div>
          <div class="btn-row"><button class="btn btn-primary" type="button" data-nl-act="send-yes">Yes, send it now</button><button class="btn btn-secondary" type="button" data-nl-act="no">Cancel</button></div>`
        : ask === 'remove' ? `
          <div class="notice"><svg aria-hidden="true"><use href="#i-info"/></svg><span>Remove this PDF? Nothing goes to members until you upload another.</span></div>
          <div class="btn-row"><button class="btn btn-danger" type="button" data-nl-act="remove-yes">Yes, remove it</button><button class="btn btn-secondary" type="button" data-nl-act="no">Keep it</button></div>`
        : `
          <button class="btn btn-secondary" type="button" data-nl-act="test"><svg aria-hidden="true"><use href="#i-mail"/></svg>Email me a test copy</button>
          <button class="btn btn-secondary" type="button" data-nl-act="pick">Replace the PDF</button>
          ${i.sending ? '' : '<button class="btn btn-secondary" type="button" data-nl-act="send">Send it now</button>'}
          ${i.sending ? '' : '<button class="btn btn-danger" type="button" data-nl-act="remove">Remove it</button>'}`}
      </div>`;
  };
  const renderNewsletter = async () => {
    try { NL = await api('sc/newsletter'); } catch (e) { return fail(e); }
    $('#nl-test-site').hidden = !NL.test_site;
    // Every uploaded issue still to go, then one upload card: next month's waits until this
    // month's issue is in, so a PDF can't land in the wrong month.
    let empty = false;
    const shown = NL.open.filter(o => o.issue || (!empty && (empty = true)));
    $('#nl-open').innerHTML = shown.map(o => nlIssueCard(o)).join('');
    $('#nl-past-card').hidden = !NL.sent.length;
    $('#nl-past').innerHTML = NL.sent.map((i, k) => {
      const c = i.counts || {}, extra = [c.held ? `${c.held} held on the test site` : '', c.failed ? `${c.failed} couldn't be delivered, and the officers have the names` : ''].filter(Boolean).join(', ');
      // The latest issues can be replaced with a corrected copy at the same link (owner, 2026-12-09).
      return `<li class="row-static" data-nl="${i.month}" data-sent style="display:block"><div class="stack" style="gap:10px;padding:12px 0">
        <div class="who"><b><a class="plain" href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.name)}</a></b><span>Sent ${esc(i.sent)} to ${c.sent || 0} ${c.sent === 1 ? 'member' : 'members'}${extra ? `. ${esc(extra)}` : ''}.</span></div>
        ${k < 3 ? `<p class="error" role="alert" hidden></p><button class="btn btn-secondary" type="button" data-nl-act="pick">Replace with a corrected copy</button>` : ''}
      </div></li>`;
    }).join('');
  };
  const nlError = (month, msg) => { const e = $(`[data-nl="${month}"] .error`); if (e) { e.textContent = msg; e.hidden = !msg; } };
  $('#nl-past').addEventListener('click', e => {
    const b = e.target.closest('[data-nl-act=pick]');
    if (b) { nlMonth = b.closest('[data-nl]').dataset.nl; $('#nl-file').value = ''; $('#nl-file').click(); }
  });
  $('#nl-open').addEventListener('click', async e => {
    const b = e.target.closest('[data-nl-act]');
    if (!b) return;
    const month = b.closest('[data-nl]').dataset.nl, act = b.dataset.nlAct;
    nlError(month, '');
    if (act === 'pick') { nlMonth = month; $('#nl-file').value = ''; $('#nl-file').click(); return; }
    if (act === 'send' || act === 'remove') { nlMonth = month; nlAsk = act; return renderNewsletter(); }
    if (act === 'no') { nlAsk = ''; return renderNewsletter(); }
    b.disabled = true;
    try {
      if (act === 'test') { const r = await api('sc/newsletter/test', { month }); toast(`A test copy is on its way to ${r.to}.`); }
      if (act === 'send-yes') { await api('sc/newsletter/send-now', { month }); toast('It goes to members within 15 minutes.'); }
      if (act === 'remove-yes') { await api('sc/newsletter/remove', { month }); toast('Removed.'); }
      nlAsk = '';
      if (act !== 'test') renderNewsletter();
    } catch (err) { nlError(month, err.message); }
    finally { b.disabled = false; }
  });
  $('#nl-file').addEventListener('change', async () => {
    const f = $('#nl-file').files[0], month = nlMonth;
    if (!f) return;
    const card = $(`[data-nl="${month}"]`), pick = card && card.querySelector('[data-nl-act="pick"]'), wasSent = !!(card && card.dataset.sent !== undefined);
    if (pick) { pick.disabled = true; pick.textContent = 'Uploading, please wait'; }
    const fd = new FormData();
    fd.append('month', month); fd.append('file', f);
    try {
      const r = await fetch('/api/sc/newsletter/upload', { method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrfToken() }, body: fd });
      let j = {};
      try { j = await r.json(); } catch (e) {}
      if (r.status === 413) throw new Error('That file is too large. Please save a smaller PDF.');
      if (!r.ok) throw new Error(j.error || 'The upload didn\'t work. Please try again.');
      toast(wasSent ? 'Replaced. Anyone who opens the newsletter link now gets this copy.' : `Uploaded. It goes to members on ${j.issue.send_at}.`);
      await renderNewsletter();
    } catch (err) {
      await renderNewsletter();
      nlError(month, err.message === 'Failed to fetch' ? "We couldn't reach the club's server. Check the connection and try again." : err.message);
    }
  });
