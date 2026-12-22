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

On each server, also (read-only, except the restart, which needs the owner's OK):

- `journalctl -u 'azavclub-*' --since -90d | grep -iE "timed out|killed|failed|SIGKILL|harakiri"`. Anything
  that failed to stop, was killed or gave up is a finding, even if everything works now.
- **Time a restart** at a quiet hour: `time sudo systemctl restart azavclub-SITE`. A second or two is right.
  Until 2026-12-21 each one took 90 seconds, in plain sight in that log.
- `systemctl list-timers 'azavclub-*'`: every timer the site should have is there and ran when it should.
- The nightly check has something to say: run it with `--dry-run` (`ops/README.md`).
- **A restore test:** last night's backup into a scratch database on a computer or staging, then
  `manage.py data_check`. A backup nobody has restored isn't a backup yet.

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
- **A known vulnerability** (pip-audit, the nightly check's email, a Dependabot alert or pull request): fix it now, even
  outside the quarter. A Dependabot security pull request already changes the pin, and the Checks
  run its tests; otherwise `pip-compile --upgrade-package NAME --generate-hashes --strip-extras
  requirements.in`. If our range blocks the fix, widen it in `requirements.in` (read the
  changelog's breaking changes first). With no fix out yet, find out whether the apps use the part it affects
  (`git grep`), write that in `STATUS.md`, and wait: the nightly check emails when a fix comes. If the fix needs a newer Python, change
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

**What we wrote down is still true.** Notes go stale faster than code:

- For each claim in `STATUS.md` that something is broken, waiting or out of date, run it or look. Example
  (2026-12-21): a script listed as out of date had been fixed, and passed.
- Run every command the four skills and `ops/README.md` give, as written, where that's safe (not the ones
  that change a server). Fix any that fail, and any screen, button or file they name that's gone.
- `server/club/urls.py` against `test_security.py`'s lists, and `ops/templates/` against what each
  server really has (`diff`, with the placeholders filled in).

## 4. Before calling it done

```
tools/run_tests.sh && tools/run_tests.sh --mariadb && python tools/qa_all.py
```

Then the `pen-test` skill's automated checks (its step 1).
After an upgrade of Django, Pillow, webauthn or Python, run the whole pen test. Deploy to the
test site or staging and give the owner a short list of what to try. Record the date of this
maintenance in `STATUS.md` so the next one knows where to start.
