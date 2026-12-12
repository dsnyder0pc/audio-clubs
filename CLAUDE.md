# AZAVClub Members App

A members web app for the Arizona Audio/Video Club (AZAVClub). Members use it to join, renew dues and keep their profile current. It runs as a proof of concept with a real backend (see "Current state"). Each app has its own path: the public site at `/`, Members at `/members/`, SC at `/sc/` (`DESIGN.md` D5).

## Working on this project

This file is for any coding agent or person, not only Claude Code; `AGENTS.md` points here. `DESIGN.md` records each decision, and `STATUS.md` holds open work, open questions and the test site's current state.

- **Keep the context in the repo.** A decision, a plan or a finding that the next person needs goes into `CLAUDE.md`, `DESIGN.md`, `STATUS.md`, `ops/README.md` or a skill, not into an agent's private memory. An outside review before launch reads only what's here. Keep out of the repo what the public repo can't hold (Repository rules below): secrets, members' details, the owner's personal domain and private links.
- **Write tool-neutral.** Docs and the skills in `.claude/skills/` give plain steps and commands any agent can follow. Where a step needs a tool only one agent has, say what it does so another agent can do it its own way.
- **Ship by trying it live first.** Pass the local checks (tests, the `qa-test` skill), deploy to the test site, and say what to try. The owner tries it on their own devices, then says when to commit and push. Their devices have found real problems local checks missed.
- **Devices.** The owner tests on Android (a Pixel phone and an Android tablet, in Chrome) and a Linux computer, with no iPhone, iPad or Safari. In headless browser tests, set an Android user agent for phones (a desktop user agent once hid an Android-only QR bug). Say plainly when something meant for iPhone is untested, and ask an SC member with one to try it.
- **Read before you describe.** Before summarizing or quoting a document (the bylaws, the SC proposal, an email), read it, or say plainly that you haven't.
- **Club documents outside the repo.** The SC proposal ("Building Member Engagement") is a shared document, edited only as suggestions the owner accepts. The current bylaws are the February 2026 revision, a Word file from John; older copies in circulation are the 2024 text.

## Who it's for

Most members are older men, many with less-than-perfect eyesight, and many split the year between Arizona and a summer home ("snowbirds"). Readability and calm, predictable behavior come before density or cleverness.

- **Never shrink fonts to make something fit.** Rework the layout instead (move it, wrap it, or remove it).
- Nothing should jump or move unexpectedly. If something must scroll, scroll it deliberately and gently, and respect `prefers-reduced-motion`.
- Use plain, friendly language. Say "fingerprint or face", not "passkey" or "WebAuthn".

## Three apps, one rule (revised 2026-12-07)

See `DESIGN.md` D3. SC members and officers are members too, and everyone should have a good experience in every app. Each feature belongs to exactly one app, chosen by its subject. **Never put SC or officer functions in the Members app, not even temporarily, and never put Communications functions in either of the other two.** Which app to use for what must always be obvious.

| App | Subject | Who uses it |
| --- | --- | --- |
| **Members** (this repo's prototype) | Me and my own membership | Every member, officers included, as members |
| **Steering Committee (SC)** | Running the club, including acting on other people's records | SC members and officers, by role |
| **Communications** | Telling people about the club | The public and members read it; editors by role |

- **Members app:** sign-in (including landing on a link an officer sent), join, renew and pay, auto-renew, the club card and its QR code, scanning another member's card and keeping private notes, my profile, my privacy and sharing choices, my interests and availability, the nearby-member finder, and display settings. Nothing else.
- **SC app:** roles and permissions (assigning members to SC positions, officer roles, greeter, welcome caller, editors), door check-in (QR scanning, name search, guests' first visits), the candidate welcome queue and approvals, renewal follow-up, sending sign-in links to members, cash and check payments, attendance and membership reports, minutes, budget and finance, vendors, club equipment and its custodians, behind-the-scenes event planning, the no-endorsement acknowledgment, the quarterly audit log review, and sending the monthly newsletter to members (the editor's Newsletter tab; revised 2026-12-09, `DESIGN.md` D16).
- **Communications app:** the public site that replaces GoDaddy, plus the editing screens for its content.
  - the next meeting (when, where, topic, Zoom link) at the top of the home page
  - join information that Google can find, linking to the Members app
  - the newsletter archive and event writeups, uploaded as PDFs by year
  - leadership: current SC members and roles, generated from the roles in the SC app
  - later: event announcements, industry news and the no-endorsement line on dealer content
  - It does not change how the newsletter is written or edited; the editor owns that.
  - **Sending the newsletter to members is an SC job (owner, 2026-12-09)**, because it must work from January, before this app exists: the editor uploads each month's PDF on the SC app's Newsletter tab and the app emails members a link on a schedule (`DESIGN.md` D16). The public archive of past issues stays here and can be built from those uploads. If the SC opens the newsletter to non-members (undecided as of 2026-12-08; the owner suggested the sign-up might sit in the Members app), it needs a confirmation email and a one-tap unsubscribe link in every issue, and subscribers live in their own table, apart from members. A non-member subscriber is kept only as a name and email, and only while subscribed. Every paid member gets the newsletter by email, with no opt-out (owner, 2026-12-09): it's the club's main way of keeping members up to date, and anyone who doesn't want it shouldn't join. The club sends nothing by postal mail, and no screen may promise to; a member's address is for the club's records and drive times.
- **Roles connect the apps.** They're assigned in the SC app. In a few cases a role unlocks something in another app, but only something that belongs to that app's subject: a newsletter editor gets the SC app's Newsletter tab, and later the archive in the Communications app. A role never adds SC screens to the Members app.
- All three share one sign-in, the same account and the same fingerprint or face. They may share a server and database.

## Roadmap (revised 2026-12-07)

The owner pays for hosting until GoDaddy is cancelled, so the April cutover date matters: don't let it drift into the second half of 2027.

| By | Milestone |
| --- | --- |
| Dec 31, 2026 | **Members app live**, and with it a **minimal SC app**: roles, sending sign-in links, cash and check entry, member status lists (current, due, in grace, lapsed, lifetime), and door check-in in time for the Jan 27 general meeting |
| Feb 22, 2027 | Bylaw ballot closes. Candidate approvals must be in the SC app before A6 takes effect |
| Feb 28, 2027 | **Communications app live on a subdomain** for member feedback |
| March 2027 | Feedback, fixes and SC acceptance of all three |
| April 2027 | Cut over: cancel GoDaddy, serve the Communications app at azavclub.com, 301-redirect the subdomain to it |

- **Why the SC app can't wait.** January is renewal season. From Jan 1 the Treasurer needs to enter checks and officers need to send sign-in links, so a minimal SC app ships with the Members app. Keep it small; grow it after launch.
- **Bylaw dependency (revised 2026-12-09).** The apps use anniversary terms from the start; calendar-year terms at the quarterly dues (the current rules: $35 in Q1, $25 in Q2, $15 in Q3, $35 in Q4 covering the next year) won't be built. How that fits the bylaws in effect is the owner's to settle with the SC and the club. One approach: until the apps are approved, members who want calendar-year renewal keep using the old PayPal link, cash and check, and the app is offered as an option. If the SC demo on Saturday, Dec 12 goes well, the app may be approved as the only way to renew from Jan 1. Each payment's exact date is recorded either way, because the transition clause makes that date the anniversary. The candidate stage (A6) still switches on by config once the ballot passes; if the SC splits the ballot and defers A6, joiners keep becoming members on payment.
- **Membership rules agreed with John (2026-12-07).** Follow them in both apps. A8 puts the guest rule in the bylaws; the household rule is practice, not an amendment.
  - Guests: someone who has never been a member gets one free visit. After that they join. A lapsed member renews at the door. There are no guest fees. The app decides at the door, so the greeter never has to.
  - Households: one membership covers a member's spouse, partner or family at home, with one vote.
  - Lifetime members (added in the Feb 2026 bylaws, granted by a 2/3 SC vote) pay no dues and never expire.
- The current bylaws are the February 2026 revision. Elections are held in December and the handover is Jan 1, so this ballot leaves election timing alone. Moving elections to early November (so a new team has two months to train and plan) is undecided and would be a later amendment; anniversary renewals make it possible.
- The nearby-member finder comes after amendment A7 passes and the drive-time map is set up.
- PayPal, cash and check renewals stay open throughout. SC members try each app on staging before members use it.
- **Cutover checklist:**
  - Today's newsletter and writeup PDFs are hosted on GoDaddy's file server (`img1.wsimg.com`) and die with the account. Download and rehost them all before cancelling.
  - Keep the current page paths (`/join`, `/calendar`, `/upcoming-events`, `/past-events`, `/steering-committee`, `/2026-newsletters`, `/2026-event-reviews` and so on) or 301 them, so search results and bookmarks keep working.
  - Pages still to decide: `/gallery`, `/music`, `/for-sale`, `/community-1`, `/archives-2020-2021`.
  - Keep the domain registered, check for GoDaddy mailboxes or forwarding, and get the itemized bill.
- Badges aren't decided. John prefers printing badges for all members once a year and laying them out at the door. The owner is testing a label printer at their own cost, and it's adopted only if a badge prints within seconds of a scan. Setup-crew sign-ups are deferred until there's a reason. Proposed but not decided: splitting the bylaw ballot so anniversary renewals (A3 to A5, transition clause), and cleanups (A9, A10) go first, with A6, A7, A8 and A1 later.

## Current state: the proof of concept (Dec 2026)

A working proof of concept with a real backend, built to show the Steering Committee how joining, renewing, sign-in and door check-in will really work. It runs as a test site on the owner's personal server, with fictional members plus a few testers, real email and the PayPal sandbox.

- **Members app:** `members/index.html`, served at `/members/`. Vanilla HTML, CSS and JS with no build step. It talks to the backend's JSON API at `/api/`. Server links and redirects use `settings.MEMBERS_URL` and `MEMBERS_PATH`; never hard-code `/`.
  - Hash routing: `#join`, `#renew`, `#members`, `#card`, `#profile`, plus the sign-in screens `#link`, `#passkey` and `#signin`. Everything except `#join` and the sign-in screens requires sign-in.
  - A sign-in link arrives as `/members/#link:TOKEN` (in the fragment, so it never reaches server logs). Tapping **Sign in** uses it.
  - After paying at PayPal, `#join-done` and `#renew-done` finish the flow. If PayPal returns to a different browser, the member sees a "payment went through, check your email" notice instead. If they come back without paying (cancelled or refused), the join form is filled in again from a copy kept in that browser tab (`sessionStorage`, two hours, cleared once they've paid).
  - Screens lead with the action (ux-review 2026-12-09): Renew puts the price and button right under the member's status, with the photo and benefits below; Members shows the list first, with the interest filter behind "Narrow by interest", and only the address message when there's no map point; My Card has a Renew button when renewal is due, in grace or lapsed. Statuses say "Renewal due in", never "Renews in", until auto-renew is built (`DESIGN.md` D11). A toast clears when the member moves to another tab.
  - "Today" comes from the server. The **Proof of concept** card on My Profile explains the test site.
  - Never hard-code made-up people, counts or events in member-facing screens (2026-12-09: My Card showed every member the same fictional "Denise Rowan", and Join advertised a shootout on the day of the SC demo). The next meeting comes from the `NEXT_MEETING` setting and the "Email the club" link from `CLUB_EMAIL` (default: `MAIL_FROM` unless it's no-reply); with either unset, the screen leaves it out. Scanning another member's card isn't built yet: My Card says it's coming, to approved members only.
- **Public site placeholder:** `index.html` at `/` is a mock-up of the future Communications app (next meeting first, join, newsletters, leadership), marked as samples. It also forwards old app links (`/#link:...`, `/#card`, `/?next=...`) to `/members/`, and Nginx sends card codes (`/c/TOKEN`) to `/members/#card`.
  - It has pages at the current GoDaddy paths: `/calendar`, `/join`, `/upcoming-events`, `/past-events`, `/2026-event-reviews`, `/2026-newsletters` and `/steering-committee` (Nginx adds the trailing slash). They're built by `tools/mock_site.py` with the shared `site.css`: edit the script, then run it, never the generated pages. Each page has the same Dim Room and Light Gallery palettes as the apps, with a Display choice in the footer that shares `azav-display` with the Members app. The Join page shows anniversary dues ($35 a year from the day you join) and points members away from Arizona to the Members app, not to a mailing address.
  - Newsletters and reviews open the PDFs where they still live on GoDaddy. Only small cover images, made once from each PDF's first page, are copied (`assets/newsletters/`, `assets/reviews/`, git-ignored).
- **SC app:** `sc/index.html`. Door check-in (camera QR scanning with BarcodeDetector or the vendored `vendor/jsQR-1.4.0.js`, name search, guests), welcome calls and approvals, member status lists, cash and checks, the newsletter editor's Newsletter tab, and settings. It signs in through the Members app (`/members/?next=/sc/`) and shows each role only its tabs; the server enforces the same.
  - Door details: after a scan, "Scan the next card" ignores the card just read for 5 seconds, because it's usually still in front of the camera. Any SC member can **Check myself in** with a button at the top of the Door tab (`sc/checkin-me`); it isn't repeated in Settings, and every SC role can check others in. Scanning and name search come before anything else on Door. A welcome caller logs the call first; after "Talked with them" the same panel approves. Approving without a call is a small link inside that panel, for someone already welcomed in person. No one logs their own welcome call or approves themselves (the server refuses it). Risky changes (ending a role) ask in the app's own panel, never the browser's `confirm()`. `tools/qa_sc_review.py` checks these.
  - **Roles:** club officers (President, Vice President, Treasurer, Secretary) give any SC role to any member from a Roles card in SC Settings, which lists each role holder once with all their roles; tapping a person opens their record, where End role lives (`DESIGN.md` D7). No one changes their own roles. Other SC jobs (SC member, webmaster, newsletter editor, greeter, welcome caller) work the door and get their own screens over time. Officers read the audit log, including "Role changes", from Settings. The prototype's admin role is granted only on the server with `grant_role`.
  - **Testers:** a private claude.ai page, "Try joining the AZAVClub test site", walks SC members through joining on their phone and paying with PayPal's card button and a sandbox test card (4012 0000 7777 7777; the sandbox declined the much-used 4005 5192 0000 0004 on 2026-12-11, so it's only the second choice; 4012 8888 8888 1881 is always declined in our sandbox). Sandbox logins, if ever needed, live only there, never in the repo. While A6 is on, the owner approves testers in the SC app after they pay.
  - Test tools for the admin role: sample cards to scan, the A6 welcome-call switch, a **Pretend payments** switch (demo fallback when the sandbox or Wi-Fi misbehaves), the email outbox and the audit log with its hash-chain check.
- **Backend:** `server/`, Django 5.2 with `py_webauthn`, MariaDB in production and SQLite for tests. Settings come only from the environment (`server/azav/settings.py`).
  - Email: `MAIL_BACKEND=outbox` keeps messages in the database; `gmail` sends through the Gmail API (`server/club/mail.py`, token from `server/tools/gmail_token.py`).
  - PayPal: `PAYPAL_MODE=pretend`, `sandbox` or `live` (Orders v2, `server/club/paypal.py`). Join and Renew show PayPal's own buttons, PayPal or a card with no account, with orders created and captured by our server (`DESIGN.md` D10). The older redirect to PayPal's site, captured on return, is the fallback if PayPal's script doesn't load.
  - Bank payments: PayPal holds a payment from a bank account (an eCheck) for 3 to 5 business days. The checkout is then pending: the member sees "your payment is on its way" and gets an email, joining or renewing again is refused, and the SC Payments tab lists it. At the door they're let in as "Payment on its way", and cash or a check for them is refused. A second cash or check payment for the same member on the same day asks first ("Record another year"), since two people at the door can both take it. `check_pending_payments` (a systemd timer, four times a day) finishes it when it clears, dated the day the member paid, or emails the member if it fails.
  - Emails are written once with `mail.Letter` and sent as plain text plus HTML in the app's look (multipart/alternative).
  - Membership rules (anniversary terms, 60-day grace, A6 candidates, door decisions) live in `server/club/rules.py`.
  - Drive times (`DESIGN.md` D13): `server/club/geo.py` turns a member's Arizona address into map coordinates with OpenStreetMap's Nominatim (address only, no name) and asks our own OSRM routing engine for drive times. OSRM runs in its official container (`ops/templates/osrm.service`, podman) with the Arizona map built by `ops/build-map.sh` on a machine with a few GB of memory. Coordinates never leave the server; only rounded drive times and counts do.
  - `POC=1` turns on the test tools. Management commands: `seed_demo`, `check_pending_payments`, `grant_role` (the server-side way to give a role, and the only way to give admin), `signin_link` (a one-time code and link without email), `geocode_members` (look up map points for new or changed addresses; `--missing` retries those not found, and points officers placed by hand are kept), `newsletter_tick` (newsletter reminders and scheduled sends; a systemd timer every 15 minutes), `renewal_reminders` (renewal reminder emails 30 and 7 days before a member's date, on the day and 30 days after; a systemd timer each morning; `RENEWAL_REMINDERS=off` stops them; `DESIGN.md` D11), `import_roster` (load or update members from John's membership spreadsheet, who count as already welcomed; a dry run unless `--apply`; on the test site only with `MAIL_ONLY_TO` set and `--allow-test-site`; `DESIGN.md` D15) and `data_check` (row counts and the audit chain, used by restore tests).
  - Tests: `cd server && DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 SITE_URL=http://localhost:8765 python manage.py test club`. Add a test with any change to sign-in, payments or the door.
- **Reviewing and testing:** the project skills `ux-review` (does each screen serve the person looking at it?) and `qa-test` (does it really work, everywhere it shows up?) live in `.claude/skills/`. Both look at real screens with `tools/ux_shots.py`, which signs in as a sample member on the local server (now serving `/members/` too) and saves phone-sized screenshots.
- **Security:** see `DESIGN.md` D4. Treat every request as hostile, and add a `HostileInputTests` case for any new endpoint.
- **Installing:** each app has a web app manifest (`members/manifest.webmanifest` at `/members/` and `sc/manifest.webmanifest` at `/sc/`; the public site has none), so Chrome offers "Install app" and it opens full screen. Nginx serves `.webmanifest` as `application/manifest+json`. Chrome's own install pop-up is unreliable (it holds off for weeks after an uninstall or a dismissal), so each app catches Chrome's install offer (`beforeinstallprompt`, in the page head) and shows its own "Install" card: in the Members app on Profile (above Display), My Card and the Welcome aboard screen; in the SC app on Settings (above Display) and at the bottom of Door. Keep the settings-screen copies in matching places in both apps. With Chrome's offer the card has an Install button; without one, after a few seconds it says where the browser's own Install is; opened from inside the installed Members app (`/sc/?from=members-app`) it says to use Open in Chrome; in an installed app it never shows.
- **Deploying:** `server/deploy.sh` (code, requirements, migrations, restart) and `deploy.sh` (pages and the assets they use; it refuses the never-publish placeholder). Both take the target from the environment, so no server names are in the repo.
- **Servers, backups and moves:** `ops/README.md` is the runbook (provisioning, nightly encrypted backups, restore tests, one move straight to a droplet in the club's own DigitalOcean account, where the proof of concept becomes staging and production starts with only members' names, contact details, interests and sharing choices from it, plus dues records from the latest sheet, and retiring the copy on the owner's server; no interim droplet, decided 2026-12-09). `ops/setup-prompts.md` holds the prompts for setting up Google Cloud and PayPal with an assistant. Keep both current when the app changes.
- **The owner's personal server** hosts other sites and an older `azavclub` database. Never change its existing schemas; the test site uses only `azavclub_poc`. Server-specific settings go in git-ignored `ops/*.local` files, and the owner's personal domain stays out of the repo.
- **Real members on the test site (2026-12-09):** loaded from John's spreadsheet under the same protections as production (`DESIGN.md` D15). The test site emails only the testers listed in `MAIL_ONLY_TO`; add an SC tester there and restart. No made-up accounts or test roles there; the made-up sample members (`@example.com`) are for local work only.
- The sample members are fictional, with `@example.com` addresses. The earlier claude.ai artifact copy now shows only a "moved" notice pointing to the test site.

### Privacy rules the screens must follow (agreed with the Steering Committee draft)
- **More at each step, never less** (`DESIGN.md` D13). Unnamed examples by city ("A member in Sun City West enjoys ...") are shown to visitors on the public Join page only, from `/api/nearby`; signed-in members found them useless (2026-12-09). Name a city only if 3 or more members live there. Never show a member's name next to a city.
- **Visitors (public Join page):** no names at all. Up to five unnamed examples by city, plus a count for the wider area.
- **Candidates (paid, awaiting the welcome call):** no names. Counts by interest and, once the drive-time map exists, drive times from their address. Their 12 months start on approval, not payment.
- **Approved members:** name, picked interests and a drive time rounded up to 5 minutes ("Under 25 minutes away"). Email, phone and availability are separate opt-ins, all off by default. Never show an address or city.
- **Club card QR:** holds an opaque token only, never a name, number or address. Scanning another member's card shows what that member already shares; the scanner's notes are private to them.

### Layout rules
- Mobile-first, single column only.
- On wide screens, the app sits in a centered, framed column at most 600px wide. From 640px up, the frame has a fixed height, `main` is the scroller and the tab bar sits at the bottom of the frame. On phones the window scrolls and the tab bar is `position: fixed`.
- The frame's height comes from `--app-h`, which a small script sets from `window.innerHeight` and resets on resize, rotation and the keyboard closing. Android Chrome sometimes keeps a stale `100dvh`, which pushed the tab bar off the bottom on a tablet.
- A 68px bottom tab bar with five tabs (Join, Renew, Members, My Card, Profile). Once a member is signed in, Join is hidden and the other four share the bar; a signed-in visit to `#join` shows My Card instead, except for the "Welcome aboard" and "on its way" screens just after paying. Each tab has an icon and a 14px bold label. Keep labels to one short word or two so five fit at 360px. The SC app shows each person only their roles' tabs; past five, the first four stay and a **More** tab lists the rest (owner, 2026-12-09). Needing More usually means one person holds too many roles.
- **Changes take effect when they're made** (`DESIGN.md` D14), in all three apps. No page-level Save button: Done on a card, a tap on a pill or switch, or leaving a text box applies the change. Ask for confirmation only when a change is risky or hard to undo (ending a role, deleting a record). Never lose a change when someone leaves the screen. Check My Profile with `tools/qa_profile_autosave.py`.
- `overflow-anchor: none` on `html`, `body` and `main` prevents scroll jumps when content expands. Keep it.
- `[hidden] { display: none !important }` is global, because flex rules would otherwise override `hidden`.

### Type and sizing
- Exactly two fonts: **Newsreader** for headings and **Source Sans 3** for everything else, loaded from Google Fonts. Use tabular numerals (`.num`) for figures and dates.
- Body and input text at least 18px, helper text at least 16px, line-height 1.55.
- Inputs and buttons are 54px tall, and switches are large and tactile (`role="switch"`).
- **No mixed fonts or styles inside a name.** "AZAVClub" and "Arizona Audio/Video Club" are each set in one font, one style and one weight.

### Theme
- Two palettes, selected by a `data-room` attribute on `<html>`:
  - `dim`: "Dimmed Listening Room", charcoal with a brass accent.
  - `light`: a warm gallery look.
- Keep `data-room` separate from `data-theme`, which the claude.ai artifact viewer sets.
- The display preference (`auto`, `dim` or `light`) is stored in localStorage under `azav-display`. `auto` follows the device or viewer setting, and its label reads "Match my phone", "tablet" or "computer" from the device check (a coarse pointer, then screen size).
- Never assume a phone in copy (owner, 2026-12-11). Words that depend on the device go in a `data-device` span, which says "device" until the script fills in phone, tablet or computer.
- The choice lives in a **Display** card in My Profile, not in the header. A header switch clipped the club name on phones.
- Key dim tokens:
  - surfaces: `--surface #121417`, `--card #1A1D22`
  - accent (brass): `--accent #D4A359`
  - red from the logo: `--red #D9786C`, used sparingly
  - text: `--text #F3EFE8`, muted text `#C2BBB0`
- Photos use 16:9 cards.

### Writing style: avoid "AI slop" tells
The owner will say openly that Claude Code helped build this, but the site must not read as machine-made.
- No em dashes or en dashes in visible copy. Use a period, a comma or "to" for ranges.
- No " · " separators, no bold-label-plus-dot captions, no all-caps or letter-spaced eyebrow labels.
- Captions are plain sentences.
- No mixed fonts inside a word or name (see above).

## Sign-in design (no reusable passwords)

Passwords are hard for this audience to remember and type, so the app has none.

**See `DESIGN.md` D1 before building sign-in.** Every sign-in email also carries a 6-digit code, and the code is the main path. On iPhone, an email link opens Safari, not the Home Screen app. The prototype doesn't show the code yet, on purpose.
- **Officer-issued magic links:** the Secretary, Treasurer or other designated officers send a member a single-use link to renew or join.
  - Delivery is by email, or as a code to scan in person at a meeting.
  - Officer links expire after 7 days. Self-requested links expire after 30 minutes.
  - Links are tap-to-confirm, so email security scanners that "click" links don't use them up.
- **Fingerprint or face (passkeys / WebAuthn):** offered after the first link sign-in, and used for everyday sign-in.
  - Offered only where the device has a reader or face unlock (`isUserVerifyingPlatformAuthenticatorAvailable`), never on a desktop without one (2026-12-12). The Sign in screen puts the emailed code first on any device that hasn't used fingerprint or face before (`azav-passkey` in localStorage), and shows the fingerprint button only where it can work.
  - Officers must use passkeys.
  - Use the `py_webauthn` library. Never write custom crypto.
- **Email-link fallback:** for a new phone, or for members who haven't set up fingerprint or face.
- **Passkey domain:** set the WebAuthn RP ID to the registrable domain `azavclub.com`, even if the app runs on a subdomain. Changing it later invalidates every member's passkey. Decide it before anyone enrolls.
- Households are one membership with one vote (see Roadmap). Still open: how two people who share one email each sign in.

## Planned production stack

- **Server:** a DigitalOcean droplet running Nginx, uWSGI (Python) and MariaDB, matching the owner's existing "blog" server. Certificates from Certbot.
  - Size (decided 2026-12-04): Ubuntu 24.04 LTS, 1 vCPU, 2 GB RAM, 30 GB NVMe, about $0.028/hr ($20.45/month). Memory matters more than CPU at this scale. Resize up if needed; CPU and RAM can grow later, but the disk can't shrink.
  - Fitting in 2 GB: run OSRM with `osrm-routed --mmap`, so the Arizona map is read from disk rather than held in RAM. Keep the MariaDB buffer pool small (about 256 MB). Add a 2 GB swap file as a safety net. Production and staging share the box.
  - Backups: DO weekly droplet backups, keeping 4 weeks, at $0.04/GiB-month of retained data (about $1 to $2/month at under 10 GB used). Nightly encrypted `mysqldump`s are only a few MB each, so they can go to the club's Google Drive at no cost. Restore-test both.
- **Framework:** Django, for its migrations, sessions and CSRF protection. The proof of concept is built on it (see "Current state").
- **DNS:** until the April cutover, the apps run on a subdomain of azavclub.com with the same paths (`/members/`, `/sc/`, `/api/`); see `DESIGN.md` D5. The domain is registered at GoDaddy, and the subdomain is either delegated to DigitalOcean DNS with NS records or pointed at the droplet with a single A record.
- **Hardening:**
  - SSH keys only, `ufw`, unattended upgrades.
  - MariaDB listens on localhost only, and uWSGI talks to Nginx over a unix socket.
  - The app runs under its own systemd service and user.
  - Nginx rate-limits the "email me a link" endpoint.
  - Encrypted nightly `mysqldump` backups stored off the droplet, with regular restore tests.
- **Staging:** a second site on the same droplet with its own database, the PayPal sandbox and a test mailbox. Use it before any real member data goes in.
- **Payments: the club's existing PayPal Business account.**
  - A REST app with separate sandbox and live credentials.
  - A yearly subscription plan for auto-renew, on by default with an honest opt-out. A one-time payment for members who opt out.
  - Dues aren't decided. They are $35 today. The SC discussed $40 or $45 the week of 2026-11-30 without deciding. Take the amount from config, never hard-code it. The prototype uses $35.00 until the SC approves a change.
  - Webhooks, with their signatures verified, update memberships.
  - Store only PayPal's IDs, never card data.
  - The club owns the credentials. Add developers as limited-role users instead of sharing the main login.
- **Email: the club's Gmail account through the Gmail API** (HTTPS, `gmail.send` scope only). DigitalOcean blocks SMTP ports.
  - Publish the Google Cloud app as "In production"; tokens for apps left in "Testing" expire every 7 days.
  - A Gmail password change revokes the token. The SC app should show a clear "Club email is disconnected" state.
  - Put sending behind one small interface, so switching to Postmark or SES is only a config change.

- **Audit log of member-data access (a promise in the SC proposal, so it's required):**
  - Record every view of member information, by anyone in any role: who, what record or list, when, and from where: approximate location (city and region, derived from the IP address and stored at the time of access, since geolocation data changes), the IP address itself, app, device or browser, and the passkey or sign-in session used. Officers see the location first; the IP is there for incidents.
  - Append-only. The app's database user gets INSERT and SELECT on the audit table, never UPDATE or DELETE.
  - Hash-chain each entry to the previous one, so any later tampering is detectable. Copy the log off the droplet nightly with the backups.
  - Give officers a simple quarterly review screen in the SC app. The log records from the Members app's first day; the first review is due about three months after launch.
- **Least privilege by role:** greeter (names and status only), welcome caller, Treasurer, Secretary and so on. Full records only for roles that need them. Remove access the day a term ends.

- **Wallet passes (club card):**
  - The My Card wallet card shows only on Android (2026-12-12). iPhones get the Home Screen tip; computers get neither.
  - Google Wallet: a Generic pass saved through a signed "Save to Google Wallet" JWT link. Needs a free Google Wallet API issuer account, a service account, and Google's approval for publishing access. Update the pass object through the API when membership status changes.
  - Apple Wallet: **on hold** (2026-12-04) for cost reasons; the $99/yr Apple Developer fee isn't justified yet. iPhone users get an "Add to Home Screen" tip on My Card instead. If it's revived: a `.pkpass` signed with a Pass Type ID certificate (Apple Developer Program, $99/yr), served as `application/vnd.apple.pkpass`. Implement the pass web service and push updates over APNs so the status refreshes after renewal.
  - The barcode holds the same opaque card token as the in-app QR. Keep it stable per member and revocable, because wallets cache it.
  - Use Google's official "Add to Google Wallet" badge.
  - Wake lock (`navigator.wakeLock`) keeps the screen on while My Card is open. Web apps cannot set brightness; the wallet apps do.

## Repository rules

This repository is intended to be **public**.
- **Code only.** Secrets, site config (real Nginx and uWSGI files, env files) and site assets live outside the repo: on the server under `/etc/azavclub/`, or in a separate private repo.
- `assets/` is git-ignored. Copy it between machines by hand. It contains:
  - the club logo and its original source file
  - the app icons the manifests use: `azav-icon-192.png` (the 512px logo resized), and `azav-icon-maskable-192.png` and `-512.png` (the logo at 400px centered on a 512px `#18191D` square, so Android's round crop doesn't cut it)
  - the SC app's icons, `azav-sc-icon-192.png`, `azav-sc-icon-maskable-192.png` and `-512.png`: the logo cut to its circle, at 360px on a 512px brass (`#D4A359`) square, so the two installed apps are easy to tell apart
  - the owner's AXPONA 2026 photos
  - `newsletters/` and `reviews/`: cover images of the 2026 newsletters and event reviews for the public-site mock-up, made from the first page of each PDF on GoDaddy (`pdftoppm -f 1 -l 1 -scale-to-x 480`)
  - `home-theater-center.jpg`, the owner's own center speaker, cropped from their "Temporary Home Theater" album so the TV screen (a concert video) is out of frame. Used on Renew.
  - `home-cinema-placeholder.webp`, a frame from a commercial film. **It must never be published.** No longer used by the prototype; it can be deleted.
- Never commit real member data. Sample data stays fictional.
- Licensed under MIT (see `LICENSE`).
