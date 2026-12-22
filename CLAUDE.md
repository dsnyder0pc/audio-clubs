# AZAVClub apps

Web apps for the Arizona Audio/Video Club (AZAVClub): a public site at `/`, the Members app at `/members/` (join, renew, the club card, my profile) and the Steering Committee (SC) app at `/sc/` (door check-in, roles, payments, the newsletter). They run as a proof of concept with a real backend on a test site, with real members, aiming to go live by Dec 31, 2026.

This file is for any coding agent or person, not only Claude Code; `AGENTS.md` points here. Keep it short (under 20 KB: some agents cut longer files off) and put detail in the files it points to:

| File | Holds |
| --- | --- |
| `STATUS.md` | Open work, open questions and the test site's current state. Read it first. |
| `TODO.md` | Git-ignored, on the owner's computer only: their short daily checklist of what's waiting on them. Add to it when work starts waiting on the owner; delete what's done. |
| `DESIGN.md` | One line per decision (D1 to D42) saying what holds today; the full record of each is in `docs/decisions/` |
| `APPS.md` | How each app works today, layout and theme details, roadmap details, assets |
| `ops/README.md` | Servers, deploys, backups, the move to the club's droplet, the production stack, the cutover checklist |
| `ANTIGRAVITY.md` | Notes for Google Antigravity (`agy`) users, and how both agents share the skills |
| `.claude/skills/` | `ux-review` (does each screen serve its person?), `qa-test` (does it really work everywhere?), `pen-test` (what can an attacker make it do?) and `maintenance` (quarterly: security fixes, upgrades, retired features) |

## Never break these

- **The repo is public.** Never commit secrets, settings files, real member data, the owner's personal domain or private links. In notes, comments, tests and commit messages, refer to club people by their role ("the President", "a tester"), never by name; the git-ignored `TODO.md` may use names. Sample data stays fictional (`@example.com`). Secrets and site config live on the server under `/etc/azavclub/`.
- **Members' privacy.** Follow the privacy rules below, the security rules in `DESIGN.md` D4 (treat every request as hostile; add a `HostileInputTests` case for any new endpoint) and the audit log rules in D21.
- **The test site has real members.** Read only counts and statuses there, never members' details. Never run `seed_demo` there. It emails the testers in `MAIL_ONLY_TO`, plus, for one person's mail only (never the newsletter or renewal reminders), the members already there and household members testers add (`MAIL_ALSO_*`, `APPS.md`). It runs on the owner's personal server, which hosts other sites and an older `azavclub` database: never change that server's existing schemas; the test site uses only `azavclub_poc`.
- **Production changes need the owner.** Read and report freely; ask before changing anything on a server, emailing members, or taking money.
- **Ship by trying it live first.** Pass the local checks (tests, the `qa-test` skill), deploy to the test site and say what to try. The owner tries it on their own devices, then says when to commit and push.
- **One feature, one app** (below). Never put SC or officer functions in the Members app.

## Working on this project

- **Keep the context in the repo.** A decision, plan or finding the next person needs goes into these files or a skill, not into an agent's private memory. An outside review before launch reads only what's here.
- **Write tool-neutral.** Docs and skills give plain steps and commands any agent can follow. Where a step needs a tool only one agent has, say what it does.
- **Devices.** The owner tests on Android (a Pixel phone and an Android tablet, in Chrome) and a Linux computer, with no iPhone, iPad or Safari. In headless browser tests, set an Android user agent for phones. Say plainly when something meant for iPhone is untested.
- **The bylaws.** Every design must stay within the bylaws, but only what they actually conflict with goes to a ballot (anniversary terms did; households didn't). Codify as little as possible, so details can change without a membership vote.
- **Read before you describe.** Before summarizing a document (the bylaws, the SC proposal, an email), read it, or say plainly that you haven't.
- **Club documents outside the repo.** The SC proposal ("Building Member Engagement") is a shared document, edited only as suggestions the owner accepts. The current bylaws are the February 2026 revision; older copies in circulation are the 2024 text.

## Who it's for

Most members are older men, many with less-than-perfect eyesight, and many split the year between Arizona and a summer home ("snowbirds"). Readability and calm, predictable behavior come before density or cleverness.

- **Never shrink fonts to make something fit.** Rework the layout instead (move it, wrap it, or remove it).
- Nothing should jump or move unexpectedly. If something must scroll, scroll it gently, and respect `prefers-reduced-motion`.
- Plain, friendly language. Say "fingerprint or face", not "passkey" or "WebAuthn".
- Never assume a phone. Words that depend on the device go in a `data-device` span (phone, tablet or computer), and "Tap" reads "Click" without a touch screen.
- The same thing sits in the same place in every app. Members find things by place.

## Three apps, one rule

Each feature belongs to exactly one app, chosen by its subject (`DESIGN.md` D3). SC members and officers are members too, and use the Members app as members. Which app to use for what must always be obvious. Full lists of what belongs where: `APPS.md`.

| App | Subject | Who uses it |
| --- | --- | --- |
| **Members** | Me and my own membership | Every member, officers included |
| **SC** | Running the club, including acting on other people's records | SC members and officers, by role |
| **Communications** | Telling people about the club (the public site that replaces GoDaddy) | The public and members read it; editors by role |

- Never put SC or officer functions in the Members app, not even temporarily, and never put Communications functions in either of the other two.
- Roles are assigned in the SC app (D7). A role can unlock something in another app only if it belongs to that app's subject. A role never adds SC screens to the Members app.
- All three share one sign-in, one account and the same fingerprint or face.

## Membership rules

Follow them in every app. The rules live in `server/club/rules.py`.

- **Anniversary terms:** a membership runs 12 months from the day it's paid, with a 60-day grace period. Calendar-year terms and quarterly dues won't be built. Each payment's exact date is recorded.
- **Dues** come from config (`DUES`), never hard-coded. $35 today; the SC may change it. Nobody records their own, whatever their role (D7).
- **Guests:** someone who has never been a member gets one free visit, then joins. A lapsed member renews at the door. No guest fees. The app decides at the door, so the greeter never has to.
- **Households:** one membership covers a member's spouse, partner or family at home, with one vote. Only the leader adds them, from Profile; a joiner is never told who lives at an address (D25).
- **Lifetime members** (granted by a 2/3 SC vote) pay no dues, never expire and get no renewal reminders. **Industry members** (bestowed by the SC) are the same but have no vote (D36).
- **New members** (D19): a joiner is a full member from the day they pay. Other members' names unlock once the club has welcomed them: a welcome call logged as "Talked with them", or a greeter checking them in. The welcome call is club practice, not a bylaw.
- Every paid member gets the newsletter by email, with no opt-out. The club sends nothing by postal mail, and no screen may promise to.
- PayPal, cash and check renewals all stay open.

## Privacy rules the screens must follow

- **More at each step, never less** (D13). Each step toward membership shows more about fellow members, never less.
- **Visitors (public Join page):** no names. Up to five unnamed examples by city ("A member in Sun City West enjoys ..."), plus a count for the wider area. A city is named only if 3 or more members live there.
- **New members not yet welcomed (paid, before a welcome call or their first check-in):** no names. Counts by interest and drive times from their address.
- **Welcomed members:** name, portrait (D27: a face counts as a name), picked interests, what they wrote under My system (D31, checked for profanity, contact details and links) and a drive time rounded up to 5 minutes ("Under 25 minutes away"). Email and phone are separate opt-ins, off by default, shared with the whole club or with one member at a time (D33). Days and times free are shared by picking them (D34). Never show an address or city, and never a member's name next to a city.
- **Addresses** go to OpenStreetMap's lookup with no name attached. Map points never leave the server; only rounded drive times and counts do.
- **Club card QR:** an opaque token only, never a name, number or address. Scanning another member's card shows no more than the Members tab would (D28), and a scanner's notes on another member are private to them.

## Screens and style

- **Layout:** mobile-first, one column. On wide screens the app sits in a centered frame at most 600px wide (D20 keeps tablets to one column). A 68px bottom tab bar; labels of one short word or two so five fit at 360px. The SC app shows each person only their roles' tabs, with a More tab past five. Details: `APPS.md`.
- **Changes take effect when they're made** (D14), in all three apps. No page-level Save button. Ask for confirmation only for risky changes, in the app's own panel, never the browser's `confirm()`. Never lose a change when someone leaves the screen.
- **Each screen leads with what its person came to do** (D18). Never hard-code made-up people, counts or events in member-facing screens. Never promise on screen what the app doesn't do yet.
- **Type:** exactly two fonts, **Newsreader** for headings and **Source Sans 3** for everything else. Tabular numerals (`.num`) for figures and dates. Body and input text at least 18px, helper text at least 16px, line-height 1.55. Inputs and buttons 54px tall; switches large (`role="switch"`). No mixed fonts or styles inside a name: "AZAVClub" and "Arizona Audio/Video Club" are each set in one font, style and weight.
- **Theme:** two palettes on `<html data-room>`: `dim` ("Dimmed Listening Room", charcoal with a brass accent `#D4A359`) and `light` (a warm gallery look). The choice (`auto`, `dim`, `light`) is stored in localStorage as `azav-display` and set in a Display card, never in the header. Tokens: `APPS.md`.
- **Keep these CSS guards:** `overflow-anchor: none` on `html`, `body` and `main`, and a global `[hidden] { display: none !important }`.
- **Writing:** the owner says openly that Claude Code helped build this, but the site must not read as machine-made. No em dashes or en dashes in visible copy (use a period, a comma or "to"). No " · " separators, no bold-label-plus-dot captions, no all-caps or letter-spaced labels. Captions are plain sentences.

## Sign-in (no passwords)

Passwords are hard for this audience, so there are none. See `DESIGN.md` D1 before changing sign-in, and add a test with any change to sign-in, payments or the door.

- **The emailed 6-digit code is the main way in.** On iPhone an email link opens Safari, not the Home Screen app, and members don't copy and paste links. Every sign-in email carries a code and a link.
- **Links:** self-requested links expire after 30 minutes; links officers send (by email, or as a code to scan in person at a meeting) expire after 7 days. Links are tap-to-confirm, so email scanners that "click" them don't use them up. A link arrives as `/members/#link:TOKEN`, in the fragment, so it never reaches server logs.
- **Fingerprint or face (passkeys):** offered after the first sign-in, only where the device has a reader or face unlock. The Sign in screen puts the emailed code first on a device that hasn't used fingerprint or face before (`azav-passkey` in localStorage). Officers may sign in any way, like members; fingerprint or face is simply the most convenient (owner, 2026-12-15). Use `py_webauthn`; never write custom crypto.
- **Passkey domain:** the WebAuthn RP ID is the registrable domain `azavclub.com`, even on a subdomain. Changing it later invalidates every member's passkey.

## The code

- **Members app:** `members/`, **SC app:** `sc/`. Each has `index.html` (the markup), `app.css`, and `js/` with one file per subject, loaded in order as plain scripts that share one scope. What both apps do the same way is in `common/`: `app.css` (loaded before each app's own), `app.js` (loaded first: helpers, Display, the Install card, the server call) and `boot.js` (loaded last: picking up a new version, then starting). A change in `common/` changes both apps, so check both. Older notes that say a name is "in `members/index.html`" mean that folder: search for it. **Public site:** static pages the server builds from the database (`server/club/website.py`, `manage.py build_site`; `APPS.md`); `site.css` and `switch.js` stay in the repo root. All vanilla HTML, CSS and JS with no build step, talking to the JSON API at `/api/`.
- **After changing an app's CSS or JS, run `python tools/stamp.py`**: it stamps each link with the file's hash, so browsers fetch the new copy and open apps reload themselves (D30). `deploy.sh` refuses stale stamps. After changing `site.css` or `switch.js`, deploy the server too, so the public pages are rebuilt with the new hashes.
- **Backend:** `server/`, Django 5.2, MariaDB in production and SQLite for tests. The API views are in `server/club/member_views/` and `sc_views/`, one file per subject (search for a view's name to find its file); sign-in is in `auth_views.py`. Settings come only from the environment (`server/azav/settings.py`). Membership rules in `server/club/rules.py`, email in `mail.py` (Gmail API, or `outbox` to keep mail in the database), PayPal in `paypal.py` (`PAYPAL_MODE` pretend, sandbox or live), drive times in `geo.py`. Management commands and details: `APPS.md`.
- **Tests:** `tools/run_tests.sh` (about a minute) and, before a deploy, `tools/run_tests.sh --mariadb`, one file per subject in `server/club/tests/` (one subject: `tools/run_tests.sh club.tests.test_door`). Browser checks: `python tools/qa_all.py` runs every `tools/qa_*.py`, each on its own local server with fresh fictional data; `tools/ux_shots.py` takes screenshots.
- **Deploying:** `server/deploy.sh` (code, requirements, migrations, restart) and `deploy.sh` (pages and assets). Both take the target from the environment, so no server names are in the repo.
- **Server links** use `settings.MEMBERS_URL` and `MEMBERS_PATH`; never hard-code `/`.

## Roadmap

The owner pays for hosting until GoDaddy is cancelled, so don't let the April cutover drift into the second half of 2027.

| By | Milestone |
| --- | --- |
| Dec 31, 2026 | Members app live, with a minimal SC app (roles, sign-in links, cash and check entry, status lists, door check-in for the Jan 27 meeting) |
| Feb 22, 2027 | Bylaw ballot closes |
| Feb 28, 2027 | Communications app live on a subdomain for member feedback |
| March 2027 | Feedback, fixes and SC acceptance of all three |
| April 2027 | Cut over: cancel GoDaddy, serve the Communications app at azavclub.com (checklist in `ops/README.md`) |

The SC tries each app on the test site before members use it. Details, including the bylaw transition and undecided items: `APPS.md` and `STATUS.md`.

## Repository rules

- **Code only.** Real Nginx and uWSGI files, env files and site assets live outside the repo. Server-specific settings go in git-ignored `ops/*.local` files.
- `assets/` is git-ignored and copied by hand (contents in `APPS.md`). Its `home-cinema-placeholder.webp` is a frame from a commercial film and **must never be published**; `deploy.sh` refuses it.
- Licensed under MIT (see `LICENSE`).
