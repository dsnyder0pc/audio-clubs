# D4. Security: every request is treated as hostile

- **Status:** decided (dsnyder, 2026-12-08) and built. Audited that day against the OWASP Top 10, with a fuzzer sending about 16,000 malformed requests to every endpoint: no crashes and no way in.
- **Last pen test:** 2026-12-21, the `pen-test` skill's full run (the one before: 2026-12-18; findings and what's left in `STATUS.md`). Run it again before production and about monthly.

## What holds

Never assume a request came from our own pages. Anyone can send anything to any endpoint, so the server checks everything itself:

- **Input:** request bodies must be JSON objects (`util.body()` turns anything else into `{}`); record ids go through `util.as_id()`; every choice is checked against a fixed list (interests, days, times, payment method, call outcome, sign-in landing page); free text is trimmed and length-capped. Unexpected input gets a polite 4xx, never a 500.
- **Queries:** Django's ORM only. No raw SQL, `.extra()` or cursors.
- **Output:** pages insert anything a person typed with `textContent` or the `esc()` helper, never as markup. A Content-Security-Policy (`ops/templates/nginx-https.conf`) allows script files only from our own site, though it still allows inline scripts (`'unsafe-inline'`), so it's a second line of defense, not a full one; and the QR libraries are in `vendor/`, not loaded from a CDN. The one exception is PayPal on the Members app (D10): its script and frames from `paypal.com` and `paypalobjects.com`, nothing else.
- **CSRF on every POST, and roles checked on the server** (`@needs(area)` in `server/club/util.py`). Hiding tabs a role can't use is only convenience.
- **Payments** complete only when PayPal reports COMPLETED, in USD, for the expected amount. If PayPal never answers, the app asks it what happened until it knows, and takes no second payment meanwhile (D8).
- **Nobody acts on their own record** where it gives them something: not their own role (D7), welcome call, or dues (D7).
- **An email address is a key.** Whoever controls it can sign in. When an officer changes a member's, the old address is told and its unused codes and links stop working. A Site admin's can't be changed in the app at all.
- **Two requests at the same moment** take turns (`util.taking_turns`, row locks), so the same dues, join or check-in is recorded once. `test_races.py` tries it on MariaDB.
- **Abuse limits:** Nginx rate limits on sign-in, payment and API calls, plus per-address, per-IP and site-wide daily caps on sign-in emails and wrong codes (`server/azav/settings.py`). Limits by internet address leave room for a full meeting on one Wi-Fi (120 sign-in emails an hour); guessing is held back per member instead. The Join form says an address is on file only 10 times an hour to one internet address, then answers no one from there for an hour, so no one can run a list through it. Daily limits per member on anything that emails an address they typed (household adds, email changes) and on home-address moves, which would otherwise let someone narrow down where a member lives from drive times (`DailyLimitTests`). The emailed link keeps working when codes pause, so a member is never locked out.
- **Errors** never echo internal details to the browser; details go to the server log.
- **The service** runs sandboxed under systemd (`ops/templates/app.service`) and can't write its own code.
- **Every new endpoint** follows these rules and gets a case in `HostileInputTests` (odd bodies, odd field values, CSRF, role checks). `test_every_route.py` walks `urls.py` itself, so a route no one listed is still checked signed out, without a role and without CSRF.
- **Files we build from members' words** (emails, the public site, the take-out spreadsheet) escape them for that format: in a spreadsheet, text that starts with `=` stays text.
- **Before each production deploy,** rerun `pip-audit --require-hashes --disable-pip -r server/requirements.txt` (the pinned packages, which are what the servers run).

## Against the OWASP Top 10 (2025), as of 2026-12-18

1. **Broken access control:** roles checked on the server for every SC route; members reach only their own records (notes, households, devices); `test_every_route.py` checks every route signed out and without a role. Pen-tested.
2. **Security misconfiguration:** debug off, no admin site, no directory listings, error pages say nothing, security headers and a CSP on every page, TLS 1.2 and up, the service sandboxed. Gap: the CSP still allows inline scripts.
3. **Software supply chain:** every Python package pinned to an exact version and checksum (`server/requirements.txt`, generated from `requirements.in`), installed with `--require-hashes` everywhere; `pip-audit` on those pins weekly and before deploys; Dependabot security pull requests; the QR libraries kept in `vendor/` rather than a CDN; the OSRM container pinned by digest. Nothing merges or deploys by itself.
4. **Cryptographic failures:** HTTPS only (HSTS); no passwords; sign-in tokens stored only as hashes and codes as HMACs; cookies `Secure` and `HttpOnly`; secrets only in `/etc/azavclub/`; fingerprint or face by `py_webauthn`, no crypto of our own.
5. **Injection:** the ORM only; text escaped for each place it goes (pages, the public site, emails, spreadsheets); email addresses checked before they reach a header. Pen-tested with booby-trapped data on every screen.
6. **Insecure design:** the privacy rules (D13, D19, D33) are enforced by the server; daily limits on anything that emails a typed address or moves a home's map point; payments granted only on PayPal's word for the right amount.
7. **Authentication failures:** codes and links single-use, short-lived and limited per address, per IP and per day; a new session id at each sign-in; Sign out ends the session on the server, and Sign out everywhere else (D1) ends the rest. Long sessions are a deliberate choice for this audience (D1).
8. **Software and data integrity:** the audit log is hash-chained (D21); the apps update only from their own site, by file hash (D30); deploys copy from the repo, never edited on the server. No webhooks to trust.
9. **Security logging and alerting:** the audit log records who saw or changed what (D21), and the server logs errors. A nightly check (`manage.py health_check`, owner, 2026-12-18) emails the Site admin, and anyone in `ALERT_EMAIL`, only when something needs a look: a broken audit chain, club email down or failing, signs of code guessing or of someone checking who's a member, a payment PayPal hasn't answered about, a bank payment held too long, a known security hole in an installed package (every night once there's a fix, once if there isn't), a failed job, a run of server errors, a nearly full disk or a certificate not renewing. If it can't send, the job itself fails.
10. **Mishandling of exceptional conditions:** odd input gets a polite 4xx, never a 500 (fuzzed, `HostileInputTests`); when a map lookup, OSRM, PayPal or mail fails, the person is told and nothing is granted or lost. A lost answer about a payment was the exception until 2026-12-21: the money could be taken with no membership made. It's now looked up until it's settled (D8). A restart lets requests in progress finish.

## Open

- **Least-privilege database login:** the app's login still has full rights. In production it gets only INSERT and SELECT on the audit table (D21; `ops/README.md`).

## Where it applies

`server/club/util.py` (`body`, `as_id`, `needs`); `ops/templates/nginx-https.conf` and `app.service`; `vendor/`; `HostileInputTests`, `OddValues`, `AbuseLimitTests`, `AccountTakeoverTests` and `SharedAddressLimitTests` in `server/club/tests/test_security.py`; `test_races.py`; `server/club/tests/test_every_route.py`; the `pen-test` skill.
