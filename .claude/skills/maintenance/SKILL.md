---
name: maintenance
description: Quarterly maintenance of the AZAVClub apps (January, April, July, October), or whenever a security alert or a Dependabot pull request arrives. Use when asked to maintain, patch, update dependencies, upgrade Python or Django, handle a CVE or a deprecation, or check what's out of date. Runs tools/maint_report.py, then walks through the decisions it can't make: upgrades, deprecated calls, outside services' changes, and the server.
---

# Maintenance

The apps must keep getting security fixes after launch, whoever maintains them. Most of the
watching is automatic; the decisions aren't. Read `ops/README.md`, "Keeping it maintained", for
what runs by itself. This skill is the quarterly part.

## Rules

- **Nothing changes on a server without the owner** (`CLAUDE.md`). The report and every check
  here are read-only; upgrades ship like any change: local checks, the test site (staging after
  the move), the owner tries it, then production.
- **What was tested is what runs.** `server/requirements.txt` pins every package to an exact
  version and checksum, generated from the ranges in `server/requirements.in`. Every change to
  what runs on a server goes one path: the server tests (GitHub's Checks run them on each pull
  request), the `qa-test` skill's browser scripts on a computer, the test site, the owner tries
  it, then production. An urgent security fix goes the same path, faster (within a day), and
  never skips a step. Dependabot only opens pull requests; nothing merges or deploys by itself.
- **One upgrade at a time** where you can, so a problem points at its cause.
- Write what you did and decided in `STATUS.md`, and anything waiting on the owner in `TODO.md`.

## 1. The report

```
pip install pip-audit pip-tools  # once
python tools/maint_report.py --deprecations --host HOST --url https://SITE
```

It lists, under "Needs action", "Plan for" and "Fine": known vulnerabilities in the pinned
packages (pip-audit), what the refresh would bring in within our ranges, new major versions our
ranges hold back, whether each server runs exactly the pinned packages, Python, Django and Ubuntu end-of-life dates, deprecation
warnings our code triggers, newer releases of the QR libraries in `vendor/`, a server's waiting
updates and reboot, and the certificate. Run it against each server (staging and production).

Also look at GitHub: the last few runs of the Checks workflow, open Dependabot pull requests, and
the repository's security alerts.

## 2. Act on it

- **The refresh, every quarter:** take the newest releases within our ranges, for every package
  and the ones they pull in:

  ```
  cd server && pip-compile --upgrade --generate-hashes --strip-extras requirements.in
  pip install --require-hashes -r requirements.txt   # your own venv, to test what you pinned
  git diff requirements.txt                          # read what moved; skim changelogs of the big ones
  ```

  Then step 4 in full. A quarter's minor and patch releases are small enough to try together;
  if something breaks, `pip-compile --upgrade-package NAME` takes them one at a time.
- **A known vulnerability** (pip-audit, a Dependabot alert or pull request): fix it now, even
  outside the quarter. A Dependabot security pull request already changes the pin, and the Checks
  run its tests; otherwise `pip-compile --upgrade-package NAME --generate-hashes --strip-extras
  requirements.in`. If our range blocks the fix, widen it in `requirements.in` (read the
  changelog's breaking changes first). If the fix needs a newer Python, change
  `ops/python-version` (below). Then step 4, the same day if it can be.
- **A patch release of Python** (3.14.10 to 3.14.11): change `ops/python-version`, run
  `ops/provision.sh` on each server (it builds the new Python: about 30 minutes on a 1 GB
  server), then deploy; `server/deploy.sh` builds a fresh venv and keeps the old one beside it.
- **A Python or Django release ending within a year:** plan the move for a quiet month. Django
  stays on long-term-support releases (5.2 now, until April 2028; the next is 6.2). Read the
  release notes' "Backwards incompatible changes" and "Features removed", fix every deprecation
  warning first (`--deprecations`), then upgrade and run everything in step 3.
- **A new major version of a package** (webauthn 3, say): read its changelog. Upgrade if it
  fixes something we need or the old line stops getting fixes; otherwise note it and move on.
  Sign-in (`webauthn`) changes need `tools/qa_signin.py` on a real phone as well as the tests.
- **Ubuntu:** a release ending within a year means building a new server and moving to it
  (`ops/README.md`), never upgrading in place. Reboots: pick a quiet hour with the owner.

## 3. What the report can't check

Read each one's changelog or announcements page for anything since the last quarter that
retires something we use. Search the code for what each service is called with.

| Service | We use | Where |
| --- | --- | --- |
| PayPal REST | Orders v2 (create, capture, look up), Billing plans v1 (auto-renew, D11); no webhooks: a timer follows pending payments up | `server/club/paypal.py` |
| Gmail API | `users.messages.send` with the `gmail.send` scope, an OAuth refresh token | `server/club/mail.py`, `server/tools/gmail_token.py` |
| OpenStreetMap Nominatim | `/search`, within its usage policy (one request a second, a real User-Agent) | `server/club/geo.py` |
| US Census geocoder | `locations/address` | `server/club/geo.py` |
| OSRM | the `table` service, in a container pinned by digest | `ops/templates/osrm.service`, `ops/build-map.sh` |
| Browsers | WebAuthn, the camera, installing (manifest, `beforeinstallprompt`), Wake Lock | `members/`, `sc/`, `common/` |
| Google Fonts | Newsreader and Source Sans 3 | each app's `index.html`, `server/club/website.py` |

Also: the Gmail token still works (an email arrives), PayPal's sandbox and live credentials
haven't expired, and the browsers' release notes for Chrome on Android don't retire anything above.

## 4. Before calling it done

```
cd server && DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 SITE_URL=http://localhost:8765 python manage.py test club
```

Then the `qa-test` skill's scripts, and the `pen-test` skill's automated checks (its step 1).
After an upgrade of Django, Pillow, webauthn or Python, run the whole pen test. Deploy to the
test site or staging and give the owner a short list of what to try. Record the date of this
maintenance in `STATUS.md` so the next one knows where to start.
