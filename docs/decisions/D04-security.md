# D4. Security: every request is treated as hostile

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept. Audited the same day against the OWASP Top 10, with a fuzzer sending about 16,000 malformed requests to every endpoint: no crashes and no way in.
- **Decision:** never assume a request came from our own pages. Anyone can send anything to any endpoint, so the server checks everything itself:
  - **Input:** request bodies must be JSON objects (`util.body()` turns anything else into `{}`); record ids go through `util.as_id()`; every choice is checked against a fixed list (interests, days, times, payment method, call outcome, sign-in landing page); free text is trimmed and length-capped. Unexpected input gets a polite 4xx, never a 500.
  - **Queries:** Django's ORM only. No raw SQL, `.extra()` or cursors.
  - **Output:** pages insert anything a person typed with `textContent` or the `esc()` helper, never as markup. A Content-Security-Policy (`ops/templates/nginx-https.conf`) allows scripts only from our own site, and the QR library is vendored in `vendor/`, not loaded from a CDN. The one exception is PayPal on the Members app's pages (D10): its script and frames from `paypal.com` and `paypalobjects.com`, and nothing else.
  - **CSRF on every POST and role checks on the server** (`@needs(area)` in `server/club/util.py`). The pages hide tabs a role can't use, but that is only convenience.
  - **Payments** complete only when PayPal reports COMPLETED, in USD, for the expected amount.
  - **Abuse limits:** Nginx rate limits on sign-in, payment and API calls, plus per-address, per-IP and site-wide daily caps on sign-in emails and wrong codes (`server/azav/settings.py`). The emailed link keeps working when codes pause, so a member is never locked out.
  - **Errors** never echo internal details to the browser; details go to the server log.
  - **The service** runs sandboxed under systemd (`ops/templates/app.service`) and can't write its own code.
- **Where it applies:** any new endpoint must follow these rules and add a case to `HostileInputTests` in `server/club/tests/test_security.py` (odd bodies, odd field values, CSRF, role checks). Rerun a dependency check (`pip-audit -r server/requirements.txt`) before each deploy to production.
- **Still open before real member data:** the database login has full rights. In production it must get only INSERT and SELECT on the audit table (see `CLAUDE.md`, "Audit log").
