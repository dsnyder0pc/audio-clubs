# D40. Take-out: the club can always take its records elsewhere

- **Status:** built (owner, 2026-12-17). A promise to the President, needed for the SC's approval: should the person who built the apps become unavailable, the club can take all of its data to another service.

## What holds

- **A card in SC Settings, "Take the club's records with you"**, with two downloads. Each download is written to the audit log (D21).
- **The membership spreadsheet, for officers only** (President, Vice President, Treasurer, Secretary): an Excel file with a Read me sheet, then Members (contact details, status, membership dates, household, both addresses, interests, My system, first payment, welcome date, roles, and being off the roster), Payments, Roles, Check-ins and Welcome calls. Test accounts are left out. Never cached by the browser.
- **Left out of the spreadsheet on purpose:** sign-in records, fingerprint or face keys, club card codes, map points, and the notes one member keeps about another, which are private to that member (D28). Portraits are pictures and stay on the server.
- **The website, for officers and the Webmaster:** a ZIP laid out as the site is served (every page, review, newsletter, cover and event picture, `site.css`, `switch.js` and the pictures the pages use), so any web host can serve it as it is, plus `content.json` (every event, drafts included and marked, each review and newsletter with its file) and a `README.txt` saying what's where.
- **How the ZIP downloads:** the app builds it in a few seconds into `media/takeout/`, then hands the download to Nginx through an internal location, so a slow connection isn't cut off by uWSGI's 30-second limit. Each file is removed after an hour.

## Why

- **The promise:** the club must never depend on one volunteer to get at its own records.
- **Excel:** the officers already keep the membership spreadsheet in Excel, and any other service can import it.
- **The site as served:** someone rebuilding the website can put it up anywhere at once, then rework it from `content.json` at their own pace.

## Where it applies

`server/club/takeout.py`; `server/club/sc_views/takeout.py`; `takeout_members` and `takeout_site` in `CAN` (`server/club/util.py`); the take-out card in `sc/index.html`; the `/takeout-files/` location in `ops/templates/nginx-https.conf`; `TakeoutTests` in `server/club/tests/test_takeout.py`.
