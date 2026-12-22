---
name: pen-test
description: Penetration test of the AZAVClub apps, as an attacker would try them. Use when asked for a security scan, pen test or hardening pass, before each production deploy, before the April cutover, after adding endpoints, uploads, payments, exports or anything that builds pages or files from what members type, and when DESIGN.md D4's "last pen test" date is more than about a month old. Attacks a local copy only, reads the test site's headers without attacking it, and turns each finding into a fix plus a regression test.
---

# Pen test

You are an attacker with a member's account, then without one. `qa-test` asks "does it
work?"; you ask "what can I make it do that it shouldn't?" Read `CLAUDE.md` (privacy rules,
sign-in, payments), `docs/decisions/D04-security.md` (what we claim) and D1, D13, D19,
D21, D26, D28 and D33 (who may see what). Your job includes checking that what we claim
is still true. A claim the code doesn't back is a finding, even if nothing is exploitable.

## Rules of engagement

- **Attack only a local server with fictional data** (`seed_demo`, as in `qa-test`'s
  Setup). Never fuzz, brute-force or write to the test site or production: real members
  are there, and the rate limits would lock testers out.
- **The test site, read only:** response headers (`curl -sI`), the TLS certificate, and
  the Nginx config with `nginx -T`. Nothing that sends a request body.
- Report what you find to the owner before anything leaves this computer. Never put an
  exploit for an unfixed hole in a commit message or a public file; describe it in
  `TODO.md` until it's fixed.

## 1. Automated checks (every time)

```
tools/run_tests.sh --mariadb club.tests.test_every_route club.tests.test_security club.tests.test_races
cd server
pip install pip-audit   # once, if it's missing
pip-audit --require-hashes --disable-pip -r requirements.txt
env DB_ENGINE=sqlite POC=1 DJANGO_DEBUG=0 SITE_URL=https://example.org DJANGO_SECRET_KEY=throwaway-for-the-check-only-0123456789abcdef \
  python manage.py check --deploy
```

- `test_every_route` walks `urls.py` itself: signed out, as a member with no role, without
  CSRF, and with odd bodies. A new route fails it until it's added to `PUBLIC` or
  `SC_OPEN_TO_MEMBERS` on purpose, or refuses. Adding a route to either list is a decision:
  say why in the commit.
- `check --deploy` warns about HSTS (W004) and the SSL redirect (W008). Nginx does both
  (`ops/templates/nginx-https.conf`); confirm they're still there with `nginx -T` rather
  than trusting this line. Anything else it says is a finding.
- Search the code for the usual holes and justify every hit:
  - `git grep -nE "raw\(|\.extra\(|cursor\(|RawSQL"` in `server/`: must be empty (D4).
  - `git grep -nE "mark_safe|\|safe|format_html"` in `server/`: who controls the value?
  - `git grep -nE "innerHTML|insertAdjacentHTML|outerHTML"` in `members/ sc/ common/`: each
    must take only fixed markup or values through `esc()`.
  - `git grep -nE "subprocess|os\.system|eval\(|exec\(|pickle|yaml\.load"` in `server/`.
  - `git grep -nEi "(secret|token|password|api_key)\s*=\s*['\"][^'\"]{8}"`: no secrets in the repo.

## 2. What changed since the last pen test

`D04-security.md` records the date of the last pen test. List what's new since then:
`git log --since=DATE --stat -- server/ members/ sc/ common/ site.css switch.js`, and new
lines in `server/club/urls.py`. Spend most of the time there. For each new or changed
endpoint, try every item below that applies.

## 3. The attacks

**Access control (the likeliest real hole).** Sign in as an ordinary member and change
every id in every request: `met/person/{id}/...`, `passkey/{id}/delete`, household add
and remove, `sc/person/{id}/...`, portrait tokens. Another member's record must be refused
or untouched, not just hidden on screen. Repeat as a greeter, a welcome caller and an
editor for the SC routes their role doesn't cover. Repeat as a person taken off the roster
(D26) with a session that was valid before.

**From a small role to a big one.** List everything an officer, a greeter and each other role can change
on someone else's record, and ask of each: does it let me become them? An email address is a key,
because a code goes to it: an officer must not be able to move a Site admin's, and the old address
must hear about any change. Try it in two steps and through a household (add, remove, make leader).
Found 2026-12-21: an officer could change anyone's address, ask for a code and sign in as them.

**Acting on your own record.** For each thing that gives a member something (dues, dates, Lifetime,
Industry, a role, a welcome, a portrait), try to give it to yourself, to your household's leader and to
someone who shares your membership, in every role. Each must be refused or be listed as allowed in D7.

**At the same moment.** Send the same request twice at once, and two different ones that touch the same
record: dues, joining, check-ins, hand-offs, single-use codes and links, daily limits. Each must count
once. Test on MariaDB (`tools/run_tests.sh --mariadb club.tests.test_races`): SQLite hides it.

**Privacy leaks in the API, not just on screen.** For each stage of D13 (visitor, paid but
not yet welcomed, welcomed), call every GET the Members app uses and read the raw JSON:
no names before welcome, no address or city next to a name, no map point ever, drive times
rounded, email and phone only as shared (D33). Check error messages too: "no such member"
versus "not allowed" tells an attacker who's a member. Sign-in by email must answer the
same for a stranger as for a member. Then line up **every form anyone can use signed out** (Join, sign-in,
the address check, a scanned card, a portrait's address) and send each a member's details and a
stranger's: compare the words, the status code and the time taken. A difference is allowed only if it's
on purpose and limited, as Join's "already on file" is (10 an hour from one internet address).
Check what the limit itself answers too: a refusal only members get is the same leak.

**Sign-in and sessions (D1).** Codes: guess limits per address, per IP and site-wide; a
used code or link never works twice; a self-requested link dies after 30 minutes; a new
session id at every sign-in (`cycle_key`). Sign out really ends the session on the server.
Try a session cookie from another member, a link token in a query string, and a passkey
assertion replayed or for another person.

**Injection into what we build from members' words.** Put these in every free-text field
(name, nickname, address lines, My system, notes, newsletter title, site editor fields):
`<img src=x onerror=alert(1)>`, `"><svg onload=alert(1)>`, `javascript:alert(1)`,
`=HYPERLINK("http://x.example","Open")`, `+cmd|' /C calc'!A0`, a newline plus
`Bcc: x@example.com`. Then look at every place the text comes out: each app screen
(`tools/ux_shots.py`), the public site after `manage.py build_site`, every email in the
outbox, the take-out spreadsheet and zip (formulas must stay text), PDFs and file names.
Found 2026-12-18: an address line became a live formula in the officers' spreadsheet.

**Uploads.** Portraits and newsletter PDFs: a file of the wrong type with the right
extension, a huge file, a name with `../`, an SVG with a script, a PDF with JavaScript.
They must be refused or stored under a server-chosen name and served with a fixed type.

**Payments (D10).** Tamper with amounts, currencies, order ids and checkout ids; capture
someone else's order; replay a capture; return from PayPal in another browser. Only a
COMPLETED capture in USD for the configured `DUES` may change a membership. Then lose the answer: time
out the capture after PayPal took the money, and kill the server between asking and saving. Nobody may
pay for nothing, pay twice, or get a year free (D8).

**Commands and scripts that carry members' details.** `export_members`, `import_members`,
`import_roster`, `ops/migrate.sh`, both `deploy.sh`: what's left behind in a file, a log, the process list
or the shell's history? Feed the importers a tampered file (extra fields, a wrong index, a picture that
isn't one, someone else's id): it must be refused whole. Nothing may go into a public log.

**Server-side requests.** Anything that makes the server fetch a URL (geocoding, routing,
PayPal, the site build) must only reach its fixed host. An address can't steer it.

**Headers and the browser.** Read the test site's headers: Content-Security-Policy,
`X-Frame-Options`, `nosniff`, HSTS, cookies `Secure` and `HttpOnly` (the CSRF cookie is
readable on purpose). Note anything in the CSP that weakens it, such as `'unsafe-inline'`
in `script-src`.

**Resource abuse.** Very long bodies, thousands of query parameters, many sign-in emails:
each must be capped politely (429 or 400), with nothing slow behind it. Then check the caps the other way:
a meeting of 50 on one Wi-Fi address must not be locked out, and one person must not be able to lock out
another.

## 4. Report and fix

- Each finding: what an attacker does, what they get, who it affects, and how likely. Rank
  them. Say plainly what you didn't test.
- Each fix gets a regression test that fails without it (run it both ways). Endpoint
  checks go in `HostileInputTests` or `test_every_route.py`; others in their subject's
  test file, with a comment naming the pen test's date.
- Ship as usual: local checks, the test site, the owner tries it, then commit.
- Update `D04-security.md`: the date of this pen test, and any claim that changed. Put
  open findings in `STATUS.md` (or `TODO.md` while exploitable).
