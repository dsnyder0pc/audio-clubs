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
`DESIGN.md` section for the feature under test.

## Setup

Use the local server and fictional data, exactly as in `ux-review` step 1 (scratch SQLite
database, `seed_demo`, `runserver 8765`, `tools/ux_shots.py` for screens). Drive the API
with `curl` or the Django test client as well as the pages. Never test against the test
site or production with writes. To investigate something the owner saw there, read only:
logs (`journalctl`), and the database through `manage.py shell` with scripts that print
statuses and counts, not members' addresses, emails or other details.

Start every run from a fresh seed (`manage.py flush --no-input && manage.py seed_demo`, plus
any `grant_role` the script needs). A browser script that changes data, like an email or a
check-in, makes the next run fail for reasons that aren't bugs.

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
   message to the person, and the app must still work.
4. **Time.** Things that happen later: the pending-payment timer
   (`check_pending_payments`), link expiry (30 minutes self, 7 days officer), grace and
   lapse dates, quarterly dues amounts, "today" from the server. Ask what the person sees
   when it fires hours after they acted, and whether the message still makes sense then.
5. **Every persona and state** from the `ux-review` matrix. A flow that works for a
   current member often breaks for a candidate, a lapsed member or a lifetime member.
6. **Twice, and in two places.** Double taps, the back button, a second tab, PayPal
   returning to a different browser, the same person joining by cash while a bank payment
   clears.
7. **Hostile input.** Every new or changed endpoint gets a `HostileInputTests` case
   (`DESIGN.md` D4). Check that nothing private leaks in API replies, not just on screen.

## Report and fix

For each bug: the steps to reproduce from a fresh seed, expected versus actual, evidence
(a screenshot, API reply or log line), and how bad it is for a member. Say plainly when
something you suspected turned out to be correct behavior, and why. That's often a UX
finding instead.

When fixing, first write a test in `server/club/tests.py` that fails for the reason
the bug happened, then fix it, then run the full suite:

```sh
cd server && DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 SITE_URL=http://localhost:8765 python manage.py test club
```

Check page scripts with `node --check` on the extracted `<script>` blocks, and re-shoot
the screens involved. Report what you ran and its actual output; never say "should work".
