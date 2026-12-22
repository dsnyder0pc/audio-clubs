---
name: qa-test
description: Hands-on QA of the AZAVClub apps. Use when asked to test or QA a feature, flow or change, to check whether something the owner saw is a bug, or before deploying a change to sign-in, payments, the door, addresses or anything a member saves. Drives the real pages and API, checks every place a change should show up, and turns each bug found into a repro and a regression test.
---

# QA test

You are a QA engineer. Unit tests prove what the developer thought of; your job is what
they didn't. Treat every "it saved, no errors" as unverified until you've seen the result
everywhere it should appear. Pair with `ux-review`: a correct result that the member can't
see or understand is a UX finding; a wrong result is yours.

Read `CLAUDE.md` (membership rules, sign-in, payments, privacy, security) and the
decision file (`DESIGN.md` lists them; each is in `docs/decisions/`) for the feature under test.

## Setup

Use the local server and fictional data, exactly as in `ux-review` step 1 (scratch SQLite
database, `seed_demo`, `runserver 8765`, `tools/ux_shots.py` for screens). Drive the API
with `curl` or the Django test client as well as the pages. Never test against the test
site or production with writes. To investigate something the owner saw there, read only:
logs (`journalctl`), and the database through `manage.py shell` with scripts that print
statuses and counts, not members' addresses, emails or other details.

**Start with everything we already check**, before looking for anything new:

```sh
tools/run_tests.sh              # the server tests on SQLite, about a minute
tools/run_tests.sh --mariadb    # the same on MariaDB, the servers' database, plus two people acting at once
python tools/qa_all.py          # every browser script, each on its own server and fresh seed
```

All three must pass before a deploy. If a script is named as broken or out of date anywhere, run it
before believing it. A new browser script goes in `tools/qa_NAME.py`, reads its address from `QA_BASE`,
prints PASS or FAIL lines, exits 1 on a failure, and `qa_all.py` picks it up (list the roles it needs in
`ROLES` there).

For checks by hand, start from a fresh seed (`manage.py flush --no-input && manage.py seed_demo`, plus
any `grant_role` you need). A script that changes data, like an email or a check-in, makes the next run
fail for reasons that aren't bugs.

## What to test

1. **Round trips.** Change something, then reload and check it everywhere it shows up:
   the screen it was saved on, other tabs, the SC app, emails, `/api/me`, the database.
   Example (2026-12-09): an address saved without error, but the map lookup had failed,
   so the Members tab still said "We couldn't find your address".
2. **Real-world inputs, not only the sample data.** The sample addresses skip the map
   lookup. Try what members will really type: no "W" or "N", "Street" versus "St", a
   unit number, a ZIP that doesn't match the city, a summer address out of state,
   accents and apostrophes in names, one shared email for two people.
3. **Outside services failing or slow.** Mock or switch them: OpenStreetMap timing out
   or finding nothing (`GEOCODER`), OSRM down, PayPal captures `PENDING`, `DECLINED` or
   with a different amount, mail failing (`MAIL_BACKEND`). Each failure needs a clear
   message to the person, and the app must still work. **No answer is not a "no".** For each call that
   changes something outside (taking a payment, sending mail), make it time out *after* the other side
   acted, and kill the server in the middle: what does the person see, what gets recorded, and what
   follows it up? Example (2026-12-21): PayPal took the money, its answer was lost, and nobody was
   made a member. `LostAnswerTests` and `tools/qa_payment_lost.py` cover it now.
4. **Time.** Things that happen later: the pending-payment timer
   (`check_pending_payments`), link expiry (30 minutes self, 7 days officer), grace and
   lapse dates, calendar-year terms from the spreadsheet turning into anniversary ones, "today" from the server (Arizona's, not UTC). Ask what the person sees
   when it fires hours after they acted, and whether the message still makes sense then.
5. **Every persona and state** from the `ux-review` matrix. A flow that works for a
   current member often breaks for a new member not yet welcomed, someone in a household, a lapsed
   member, a Lifetime or Industry member, or someone taken off the roster.
6. **Twice, and in two places.** Double taps, the back button, a second tab, PayPal
   returning to a different browser, the same person joining by cash while a bank payment
   clears. **And two people at the same instant:** two greeters recording the same dues, checking in
   the same person or opening the first hand-off of the night. Checking first and saving second isn't
   enough. SQLite hides this, so add each new "only once" rule to `test_races.py`, which runs on
   MariaDB. Example (2026-12-21): the same cash recorded twice at once added two years, 15 times in 15.
   **And a full room:** about 50 people on one Wi-Fi address open the app and ask for a code within a
   few minutes. Every limit by internet address, in the app and in Nginx, must fit them.
7. **Hostile input.** Every new or changed endpoint gets a `HostileInputTests` case
   (`DESIGN.md` D4). Check that nothing private leaks in API replies, not just on screen.
8. **Every kind of device, not only a phone.**
   **The words.** Run each flow as a phone (`is_mobile`,
   `has_touch`, 390 wide), a tablet (touch, 800 wide, `screen` 800 by 1280) and a computer
   (no touch, 1280 wide). The words must fit the device: "phone", "tablet" or "computer"
   come from the device check and sit in `data-device` spans; "Tap" reads "Click" without
   a touch screen (`data-tap`, `TAP`). Grep the page's visible text on a computer for
   "phone" and "tap" and justify every hit.
   **Signing in.** Run each sign-in flow twice on a computer: with
   a virtual authenticator (it has a fingerprint reader) and without one (a desktop with
   none, where fingerprint or face must never be offered). Example (2026-12-12): the owner,
   on Firefox on a Linux tower with no reader or camera, was asked to "look at your phone"
   to set up fingerprint or face. `tools/qa_device.py` and `tools/qa_signin.py` cover these.
   **The camera.** Scanning a club card is offered in both apps or in neither,
   by whether there's a camera (D28): `tools/qa_camera.py` checks a computer and a phone with Chromium's fake camera
   and without one.
   **Larger text.** Members set their text larger: after any change to a screen's layout or wording, run
   `tools/qa_bigtext.py --as <member with an SC role>`, which zooms the page as Safari's aA button does and
   enlarges the text alone, then reports any line that runs past its card or makes the page scroll sideways.
   Example (2026-12-19): a tester in his 70s, on Safari on a large iPhone, saw text run past the cards on several
   screens. Fix with wrapping (`min-width: 0`, `minmax(0, 1fr)`, `overflow-wrap`), never smaller type.
9. **State the browser can lose.** Members clear an app's data, uninstall and reinstall,
   or get a new phone, while the server and the phone itself keep what they had. After
   each test that sets something up, run `localStorage.clear()` (and clear
   `sessionStorage`), reload, and check that nothing contradicts the server or the
   device. Use a virtual authenticator for fingerprint or face (below). Example
   (2026-12-11): after "Clear data", Profile said "Not set up on this phone", and Set up
   answered "This phone already has fingerprint or face sign-in" while the button stayed.
10. **Signed out, and on a first visit.** Tap every tab signed out. Each screen says what
    it's for and how to get there, never the same bare screen for every tab, and a
    visitor can always find Join. Settings a person needs before signing in (Display)
    must be reachable signed out. Example (2026-12-11): Renew, Members, Meetings and
    Profile all showed one identical sign-in screen, and light or dark could only be
    changed in Profile, which needs sign-in.
11. **Controls that can't work yet, or are done.** A button that needs input stays
    greyed out until it has it (Email me a code with an empty box). A button whose job
    is done, or that the device refuses, goes away or changes. Never leave a button
    whose only result is an error message.
12. **Installing.** Ask Chrome itself: in a persistent (not incognito) Chromium profile
    with an Android user agent, `Page.getInstallabilityErrors` must be empty for
    `/members/` and `/sc/`, and `Page.getAppManifest` must parse. Chrome's own install
    pop-up can't be relied on (it holds back for weeks after an uninstall), so check the
    app's Install panel (the name at the top right, D38) three ways: no offer (directions appear after a few seconds), a
    fake `beforeinstallprompt` (the button appears and calls `prompt()` once), and
    `display-mode: standalone` (it says you're using the installed app).
13. **The same fact everywhere.** When a rule shows up in more than one place (dues and
    terms on the public Join page, the Members app, emails and the SC app), compare the
    text of each. Example (2026-12-11): the public Join page still showed quarterly
    calendar-year dues after the apps moved to 35 dollars a year from the day you join (written without a dollar sign here, because the skill loader treats "$" and a digit as an argument).
14. **Email that "sent".** An `OutboxEmail` with status `sent` only means Gmail accepted
    it. Yahoo-run mailboxes (yahoo.com, cox.net) filter or silently drop the club's mail
    (`STATUS.md`, Watching). When a tester says an email never came, check
    the outbox status first, then the recipient's provider, before suspecting the code.
15. **The same action in both apps.** An officer changing a member's record in the SC app
    uses the same cards as the member's Profile tab (`DESIGN.md` D24). Shoot both side by
    side (contact, each address, adding and removing a second address, interests) and
    compare the words, buttons, order and feedback. Any difference is a bug unless D24
    names it (the Membership card, Lifetime, the confirmations).
16. **Commands, timers and deploys.** They change members' records too. Run each management command
    twice (the second run must change nothing), as a dry run (it must write nothing), with nobody to
    answer its questions, and stopped halfway. For the copy to production, load the result into a
    second, empty database and compare. After a change to `ops/templates/`, try it for real: restart the
    service while a slow request is running, and time it. Example (2026-12-21): every restart took 90
    seconds with the apps down, because of one signal name, and nobody had timed one.

### Tools for 8 to 12

Playwright and the server's packages can share a venv in the scratchpad
(`python -m venv`, then `pip install playwright -r server/requirements.txt`). Useful pieces:

```python
# A fingerprint reader that says yes (WebAuthn), for setup and sign-in:
cdp = context.new_cdp_session(page)
cdp.send("WebAuthn.enable")
cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal",
    "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True,
    "automaticPresenceSimulation": True}})

# Chrome offering to install, without Chrome's own rules about when:
page.evaluate("""(() => { const e = new Event('beforeinstallprompt', {cancelable: true});
  window.__prompted = 0; e.prompt = () => { window.__prompted++; return Promise.resolve(); };
  e.userChoice = Promise.resolve({outcome: 'accepted'}); dispatchEvent(e); })()""")

# Is the app installable? (needs launch_persistent_context: incognito always says no)
cdp.send("Page.getInstallabilityErrors"); cdp.send("Page.getAppManifest")
```

A hash change (`#profile` to `#meetings`) doesn't reload the page, so timers and state carry
over. Call `page.reload()` when a test needs a fresh page.

## Report and fix

For each bug: the steps to reproduce from a fresh seed, expected versus actual, evidence
(a screenshot, API reply or log line), and how bad it is for a member. Say plainly when
something you suspected turned out to be correct behavior, and why. That's often a UX
finding instead.

When fixing, first write a test in the matching subject file in `server/club/tests/` (for example `test_door.py`; shared setup in `base.py`) that fails for the reason
the bug happened, then fix it, then run the full suite:

```sh
tools/run_tests.sh && tools/run_tests.sh --mariadb
```

After any edit to a page's markup, check that its tags still balance (every `<div>`,
`<section>`, `<main>` opened in the body closes in order; a short Python script over the
HTML does it), and that each screen still sits inside `main` (its top and bottom fall
within `main`'s box). Example (2026-12-11): a scripted copy of a card took two extra
closing tags with it, which closed `main` early and pushed the fingerprint offer screen
below the page, with its Not now button under the tab bar.

Run `node --check` on each changed file in `members/js/`, `sc/js/` and `common/`, then
`python tools/stamp.py`, and re-shoot
the screens involved. Report what you ran and its actual output; never say "should work".
