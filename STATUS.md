# Status: open work, open questions and the test site's state

This file is the project's working memory, for any person or AI agent picking up the work. `CLAUDE.md` gives the rules and the layout, and `DESIGN.md` lists each decision (full text in `docs/decisions/`). This file holds what's in progress, what's waiting on someone, and how the test site is set right now. Keep it current with every change that opens or closes an item, and delete finished items: git keeps the history.

Last updated: 2026-12-17: the public site built by the server (D39).

## Feature hold until the Steering Committee weighs in (owner, 2026-12-16)

The President asked that plans go to the whole Steering Committee as a proposal, with time for feedback, before the club commits to more. So, until the SC has reviewed the apps:

- **No new member-facing features.** Fixes, launch needs (the Dec 31 milestone, door check-in for Jan 27, the newsletter by Jan 14) and work the owner asks for to prepare the proposal are fine.
- **Ideas wait in this file**, under "Deferred on purpose", for the SC to weigh.
- **Member portraits (D27) are on hold as a feature.** Some SC members may see a photo as an imposition. Ask no one directly for a selfie until the SC decides. Profile's card for a member without one ("Would you like a drawn portrait?") stays, and says pictures are appreciated but entirely optional (owner, 2026-12-16). Portraits already made stay, except where the member asks otherwise; one was taken down at its member's wish (2026-12-16).
- The proposal for the SC splits what the apps need for launch from what is up to the SC (pictures, sharing contact details with one member, the Members tab's interests and drive times, the Zoom card). It's a private document of the owner's, not in the repo.

Lift the hold only when the owner says the SC has given its feedback.

## The test site right now

The proof of concept runs on the owner's personal server, with real members loaded from the membership spreadsheet (`DESIGN.md` D15).

- **Pretend payments is on**, by the owner's choice, so SC testers can renew without typing a sandbox test card. Turn it off only when the owner says. When it goes off, the private tester guide needs its test card steps back.
- **Who gets email.** `MAIL_ONLY_TO` in the server's settings file lists nineteen testers. Since 2026-12-17 (owner, so testers can add their households) one person's mail (sign-in codes, links, household invitations) also reaches every record that existed that day (`MAIL_ALSO_RECORDS_UP_TO`) and any household member a tester adds (`MAIL_ALSO_HOUSEHOLDS=1`); the newsletter and renewal reminders still reach only `MAIL_ONLY_TO`. New joiners who aren't testers are still held. Add one by name with `ops/testers.sh "First Last"`, or someone with no club record yet with `ops/testers.sh --email ADDRESS` (it backs up the file and restarts the service); `ops/testers.sh --list` shows who they are. Everyone else's mail stays in the outbox.
- **The hand-off reminder timer (D29) is installed** (2026-12-15, by hand from `ops/templates/handoffs.*`), each morning at 7:00 Arizona time. It emails only SC members, and on the test site only testers.
- **The renewal reminder timer is not installed** (`ops/templates/reminders.*`; the test server wasn't built with `provision.sh`, so it's installed by hand). Nothing goes out automatically. Three testers got their 30-day reminder by hand on 2026-12-11. Their 7-day reminders come due on 2026-12-24, but only if the timer is installed or someone runs the command. Ask the owner before installing it or running `renewal_reminders` without `--only`, because it emails real members.
- **The public site's mock-up** leads with the Budget Hi-Fi Showcase on Jan 27, 2027, copied from azavclub.com on 2026-12-15 (its "today" is Dec 15).

Rules for working on the test site: read only counts and statuses, never members' details. Never run `seed_demo` there. Never change the older `azavclub` database on that server.

## Proposed: azavclub.com moves off GoDaddy in January (owner, 2026-12-17)

The owner hopes to move azavclub.com from GoDaddy to the club's droplet before the Jan 27 meeting, **only if the SC agrees unanimously**, at its Jan 7 meeting (SC meetings are on the first Thursday of each month). Until it does, the April plan in `CLAUDE.md` stands; change the roadmap there once the SC agrees.

- **The dates:** the SC votes Jan 7. The Newsletter editor plans a big announcement of the new website and the app in the Jan 14 issue, and the Jan 27 meeting sets aside time to demo both and answer questions (owner, 2026-12-17). **The move is the weekend of Jan 9 and 10** (owner, 2026-12-17), right after the vote, so the site is live when the announcement reaches members and the Jan 14 email's links already use azavclub.com, with more than two weeks of use before the demo. Lower the DNS TTL to 300 seconds on Jan 8. The announcement is written before the vote, so its wording must hold either way ("launches this month"). Everything the move needs is ready for the SC to try before Jan 7, so the vote is on something they've seen.
- **Trying production before the move** (owner, 2026-12-17): build it at azavclub.com on the droplet and try it from the owner's computer and laptop with an `/etc/hosts` entry. Two catches. Fingerprint and face sign-in and the app's secure cookies need a real certificate, and certbot's usual check can't reach the droplet while DNS points at GoDaddy: get the first certificate for `azavclub.com` and `www` with a DNS check instead (`certbot certonly --manual --preferred-challenges dns`, adding the TXT records it asks for at GoDaddy, which doesn't touch the live site), then switch to normal renewal after the move. And phones and tablets can't use a hosts file, so the Android checks happen on staging, which keeps its own subdomain and A record.
- **Staging is the place to try changes before production** (owner, 2026-12-17), as already planned: its own subdomain on the same droplet, with its own database, settings, service, test Gmail and PayPal sandbox (`ops/README.md`, "The plan"). The test site moves there with its data, and the copy on the owner's personal server is retired two weeks later. Decided (owner, 2026-12-17): staging goes back to invented members. The test site has real members on purpose: testers who see familiar names, faces and real drive times take to the app and want more, and that has worked. Once production runs on real members, that job is done. The order matters: production gets its members copied from staging first (the copy tool, punch list), then staging's real members are erased and `seed_demo` fills it, keeping the testers' own accounts; then the `CLAUDE.md` rules about the test site's real members change to match. Whether `deploy.sh` and `server/deploy.sh` should ask before deploying to production is decided when production exists (owner, 2026-12-17).
- **The announcement draft waits** until less than a week before Jan 7 (owner, 2026-12-17), when things are more settled.
- **If the SC says no on Jan 7:** production goes live on its own subdomain instead (the earlier plan), and the April move stands.
- **The Jan 27 demo:** live on production, from the owner's own account (owner, 2026-12-17). Guests are rare, and lists show names, faces and interests, which members already share at meetings; email and phone show only in a member's panel, and only where that member shared them. For anything a real account can't show, the owner makes a few temporary accounts and removes them after the meeting: list them with `manage.py test_accounts` and erase them (D26), so they don't stay in members' lists or the member count.
- **What it changes:** production could launch straight at azavclub.com, without its own subdomain. Members would install the app once, at its final address, with no redirects and no reinstall later (D5). The Feb 28 subdomain milestone and the April cutover become this one move. Until the move, staging still needs its subdomain.
- **Members' announcement:** if production goes live Dec 31 on a subdomain, members who install it then must reinstall after the move. The alternative is for only the SC to use production until the move, with the announcement after it. The owner decides.
- **The public site is built by the server now** (2026-12-17, D39, `APPS.md`): pages from the database, rebuilt just after midnight and whenever content changes, with the Steering Committee from the SC app's roles and dues from `DUES`. The mock-up's pages and `tools/mock_site.py` are gone from the repo, so real names and events no longer live there. Its content is in `assets/site-content/content.json` (git-ignored), loaded with `load_site_content` from the owner's archive of the old site (12 newsletters including December, 13 reviews, 15 events); checked locally on a phone and a computer. **On the test site since 2026-12-17** (migration `0028`): its Nginx serves `/` from `media/site/` first and `/files/` from `media/files/` (backup of the old file in `/etc/nginx/`, dated that day); `WWW_ROOT` is in its settings file; `poppler-utils` is installed; the content is loaded; the site timer runs just after midnight; the newsletter job may write the site (a drop-in, `ProtectHome=read-only`, since the test site's web folder is in a home folder); and the old mock-up pages were removed from its web folder (a copy is in a tar file in the owner's home folder there). The club's Webmaster holds that role there now (owner, 2026-12-17: the Webmaster writes the reviews or oversees others'), and the reviews page credits whoever holds it. Waiting on the owner to look at it on the Pixel, the tablet and the computer. Still to do before the move: the five undecided pages (`ops/README.md`, the cutover checklist; GoDaddy's `/music` may become the live music page), earlier years' events, reviews and newsletters, and `SITE_LIVE=1` on production.
- **Rollback:** keep GoDaddy's website plan paid for about two weeks after the move. Until it's cancelled, moving back means pointing the `@` and `www` A records back at GoDaddy.
- **Editing after the move:** the Webmaster's next update is the February event, which goes on the site after Jan 27. Decided (owner, 2026-12-17): our own editing screens, not Wagtail (`DESIGN.md` D39), at `/edit/`, with "Put it on the website" as the deliberate step to go public. Fallback if it isn't ready: the Webmaster sends a Word document, and the owner and an agent post it by hand. **On hold until testers' feedback settles** (owner, 2026-12-17): fixes from the wider testing come first, and `/edit/` isn't needed until after the January launch. Content goes on the site with `load_site_content` until then.

## Launch punch list (2026-12-15)

The owner's own actions from this list are also in `TODO.md`, their short daily checklist; keep both current. Everything between today and members using production on the club's droplet: the Members app live by Dec 31, and the SC app ready for door check-in at the Jan 27 meeting. Tick items off by deleting them. Details for the move are in `ops/README.md` ("The club's droplet" and "Before production").

**Waiting on the club or the owner (these gate the rest):**

- [ ] The club's DigitalOcean account, under the club's Gmail address, with the owner's card until the SC agrees unanimously on the cutover date (then the Treasurer or the President switches it to the club's card). Two-factor sign-in a second officer can reach, and a second officer on the team. Aim for about Dec 20.
- [ ] The owner's access to the club's Gmail, PayPal and GoDaddy accounts, later in December (asked of the Treasurer on 2026-12-15).
- Decided 2026-12-15: azavclub.com stays registered at GoDaddy, with its DNS there. At cutover the club cancels the website plan only, never the domain (`ops/README.md`, the cutover checklist).
- [ ] The staging subdomain of azavclub.com and its A record at GoDaddy. Production needs a subdomain only if the SC doesn't agree to the January move.
- [ ] The club's Google Cloud project, published "In production", and a Gmail API token for azavclub@gmail.com. The Google Wallet issuer and service account can be made at the same time, for later (D22).
- [ ] PayPal: the club adds the owner as a limited-role user on its Business account; live REST credentials; return and webhook addresses at azavclub.com (at the production subdomain only if the January move isn't approved).
- [ ] the club's latest dues workbook, to load with `import_roster`.

**Decisions for the SC:**

- [ ] The dues amount (`DUES`): $35 today; $40 or $45 discussed.
- [ ] Whether the app becomes the only way to renew from Jan 1.
- [ ] Whether a grace-period member gets in at the door more than once.
- [ ] Whether officers may erase a real member's details on request (D26), and whether the removal reasons' wording suits them.
- [ ] Splitting the bylaw ballot, and whether to open the newsletter to non-members.
- [ ] Zeffy instead of PayPal for the next year (no fees), raised by testers.

**To build or fix before launch:**

- [ ] **Sharing with one member, Your people, texting and "Usually free" (D33, D34):** on the test site since 2026-12-16 (migration `0024` cleared one member's days and times picked with the old switch off, and one "Usually busy" entry). Waiting on the owner to try it on the Pixel, the tablet and the computer, then to turn on "can get texts" for members they already text with (SC app, the member's Contact card, Site admin only). The owner may drop Your people from My Card later, since the Members tab filter covers it; testers' views first. Browser check: `tools/qa_share.py`.
- [ ] **Phone numbers one way, and lists in My system (D35, D31):** on the test site since 2026-12-16. Migration `0025` turned all 42 numbers there into 602-555-0123 (none were international). Waiting on the owner to look at a few members' numbers and at a tester's system list.
- [ ] **How many members, and Industry members (D36):** on the test site since 2026-12-16. The SC app's Members tab opens with the total and its breakdown; Industry and Household filters; an Industry switch on each record. No one is marked Industry on the test site yet. Waiting on the owner and the SC to try it, and to mark the club's Industry members.
- [ ] **Club meetings and the Zoom call (D37, now on the Meetings tab):** on the test site since 2026-12-16. The owner opened Zoom with it on an Android phone, an Android tablet and a Windows laptop (2026-12-16); a neighbor may try it this weekend. The star's lowered chevron in short rows is on the test site too; the owner is still thinking about it.

- [x] **Tab names, one Welcome tab, and the logo's panel (D38):** on the test site since 2026-12-16 (no migration); the owner tried the logo's panel that evening and it works. My Card is Meetings, Zoom chat is Zoom call, the SC app's Members is Membership, Door and Welcome calls are one Welcome tab, and the logo opens a panel to go to the website or an app. Waiting on the owner to try it on the Pixel, the tablet and the computer. The tester guide's button names need updating to match (My Card, Door, Members in the SC app, Zoom chat).
- [ ] **On the test site since 2026-12-16, for the owner to try:** Your people left the Meetings tab (the star and filter on the Members tab cover it), and an installed app opened as a page no longer asks to be installed (D38). Each installed app has to open once in its own window after the update before the note takes hold.
- [ ] **The page split (maintainability, step 2 of 4):** on the test site since 2026-12-16. Each app's CSS and JS moved out of `index.html` into `app.css` and `js/`, unchanged and in the same order, linked with hashes by `tools/stamp.py`. 103 of 104 screenshots matched before and after pixel for pixel (the other was font timing); every QA script and test passes. Waiting on the owner to use both apps as usual on the Pixel, the tablet and the computer. Then (2026-12-16) what both apps did the same way moved to `common/` (`app.css`, `app.js`, `boot.js`): about 85% of the CSS and the shared helpers, Display, the Install card, the server call and the self-update. Every element's computed style and every screen's text matched the version before, on 80 screens. Still separate on purpose: toasts, date formatting and the portrait viewer, which differ slightly between the apps. Step 3 began the same day: the 245 server tests moved from one 3,500-line `tests.py` into 14 files by subject in `server/club/tests/`, code unchanged, the same tests by name. The views followed: `server/club/member_views/` (profile, payments, members, card_scan, households) and `server/club/sc_views/` (one file per SC tab, plus audit, roles, poc and common), code unchanged; each folder's `__init__.py` exports every name the old file had, so imports and `urls.py` didn't change. That finishes step 3. Step 4 (2026-12-16) rewrote all 38 decision files to what holds today, in the format DESIGN.md describes, with stale names and claims corrected against the code. That finishes the maintainability work. Keep each decision file current when its decision changes, rather than adding dated revisions.
- [ ] **On the test site since 2026-12-17, for the owner to try:** the cards to switch apps are gone from Profile and SC Settings (D38; the President likes the logo); household members testers add now get their email (above); and **take-out** (D40): SC Settings has "Take the club's records with you", the membership spreadsheet for officers and the website (a ZIP of about 100 MB) for officers and the Webmaster. The test server's app now sees only the web folder from the home folders, read-only (a systemd drop-in), so take-out and the site build can read `site.css` and the pictures. The tester guide needs updating: no switch cards, and households work.
- [ ] **The tool that copies members from staging to production:** names, contact details, addresses, interests and sharing choices only, never test accounts, payments or terms (`ops/README.md`, step 6). Not built. Test accounts are tracked now: `manage.py test_accounts` lists what stays and what to check.
- [ ] **Least-privilege database logins:** the app's login gets INSERT and SELECT only on the audit table; a separate login runs migrations (D21).
- [ ] **Off-site copies of the nightly backups** (the club's Google Drive), and a restore test before the first real payment.
- [ ] **Pin the Python packages** in a lock file, so production gets the tested versions.
- [ ] **Keeping only what the law needs** (owner, 2026-12-15; the club is an Arizona nonprofit corporation, A.R.S. 10-11601): a nightly job erases a former member's contact details, addresses, map point, picture, interests and card-scan notes a year after their membership ends (or a year after they're taken off the roster, or at once on request), keeping the name, membership dates and payments; payments go after 7 years (IRS), access log entries and check-ins after 3 years, sign-in records after 90 days. Extends the duplicate-record erase (D26); needs a DESIGN.md entry. Details in `PRIVACY-DRAFT.md`, question 1.
- [ ] **A plain privacy page** in the Members app. Drafted in `PRIVACY-DRAFT.md` (2026-12-15) for the owner and the SC to review; its open questions are at the end. Build the page once the text is agreed.
- [ ] The SC record lists the renewal reminders sent (item 4 below). Useful, not blocking.
- [ ] **Installing after opening an email link** (found 2026-12-16): a tester opened the Members app from a link in the Gmail app on an Android tablet and got no install offer. Chrome reports both apps installable, so the cause is Gmail's built-in browser view, which can't install and has no "Install app" in its menu, and most members will arrive this way. The Install card's directions ("Tap its menu (⋮ ...), then Install app") are wrong there. Fix: when the page was opened from inside an app (on Android, `document.referrer` starts with `android-app://`, such as Gmail's), the Install card says to tap ⋮ and choose Open in Chrome, then install. Sign-in carries over, since that view shares Chrome's cookies. Confirm on the tester's tablet. **iPhone and iPad are untested:** the owner has no Apple devices. Links in Gmail, Outlook and Apple Mail open in an in-app view there too, and installing needs Safari's Share button and "Add to Home Screen"; the referrer trick may not work, so the iPhone wording may have to cover both cases. Needs a tester with an iPhone or iPad.

**The move (`ops/README.md`):**

- [ ] Provision the droplet (Reserved IP, weekly backups, swap, OSRM with the Arizona map).
- [ ] Staging: rehearse, then move the test site from the blog server with its data. Update the PayPal sandbox's addresses. Testers sign in once by email code and set up fingerprint or face again.
- [ ] The blog server answers its old address with a 301 to staging for two weeks, then is retired.
- [ ] Production, built fresh: `RP_ID=azavclub.com`, the club's Gmail, live PayPal, `DUES`, `NEXT_MEETING`, `NEWSLETTER_START`, `RENEWAL_REMINDERS=off`, and the 16 MB portrait upload rule in Nginx.
- [ ] Copy members over, load the dues workbook (report first, then `--apply`), and grant officers their roles.
- [ ] Nightly backups and timers (reminders, hand-offs, newsletter, pending payments), then remove `RENEWAL_REMINDERS=off` when the SC is ready.
- [ ] Portraits: copy the approved ones to production (they live outside the database, under `MEDIA_ROOT`).

**Trying it before members do:**

- [ ] A new member tester's feedback on joining and households, and the card scan test with their card.
- [ ] A full `qa-test` and `ux-review` pass on staging, on Android phone and tablet and a computer.
- [ ] One real renewal through live PayPal on production, by the owner.
- [ ] A fresh Yahoo and Cox delivery check from production (item 8 below).
- [ ] The SC tries production, then the announcement to members.

**After launch, on purpose:** auto-renew (D11, during 2027), Google Wallet (D22, with the live site), app health monitoring (D9), refunds (D8), the Communications app (Feb 28) and the April cutover to azavclub.com.

## Next, in order

1. **Install the renewal reminder timer** when the owner says.
2. **Auto-renew** (D11): no longer due Dec 31 (owner, 2026-12-15). There's a year to build, test and deploy it; nothing built so far stands in the way (checked, D11). A sandbox plan exists (`manage.py paypal_plan`, `PAYPAL_PLAN_ID`). Still to build: the subscribe button, verified webhooks, cancelling from Profile, the 2-week notice email, tests and a sandbox trial, then set `AUTO_RENEW_READY` to true in `members/index.html`. Ask PayPal whether subscription payments cost the same as one-time ones.
3. **A maintenance guide for the next maintainers:** plain, agent-neutral steps for the jobs that go wrong (club Gmail disconnected, an email never arrived, site down, certificate renewal, a payment stuck pending, restoring a backup). Rule throughout: read and report freely, ask before changing production.


**Where the apps stand (owner, 2026-12-16):** the Members app is feature-complete, unless tester feedback brings great ideas. The SC app still needs tools for each role beyond the Newsletter editor's: each officer and SC member probably has tasks the app can or should automate, a long tail to take in time. The most needed:

- **Newsletter editor and Webmaster:** critical.
- **Secretary:** upload SC meeting minutes for approval, then file them in the club's permanent record.
- **Treasurer and President:** reports that cover their roles' work.

Later, already recorded: app health monitoring (D9), refunds (D8), the Communications app (roadmap in `CLAUDE.md`).

## Open questions

- **Undecided in D11:** a last reminder at 60 days; whether reminder emails carry their own sign-in code; what auto-renew members get instead of reminders.
- **Households:** built (DESIGN.md D25) and on the test site for the owner to try. Household members can share the leader's email address. No bylaw change is needed (D25). A tester is trying it as a new member; expect a batch of tweaks from her feedback.

## Watching

- **Yahoo and Cox mail.** On 2026-12-11 a cox.net member never got the app's emails, though Gmail accepted them; Cox showed nothing to mark as not spam. A Yahoo mailbox put them in Spam with links disabled until one "Not spam", and then delivered them all. The test mailbox is now trained, so redo the test on a fresh Yahoo mailbox (never click "Not spam" while testing). Production sends from the club's own Gmail address, which members already know, with links on an azavclub.com subdomain, which may fix it. If it doesn't, send from the club's domain through Postmark or SES (one setting; `server/club/mail.py`). Meanwhile, Cox users need the club's address in their contacts. Since 2026-12-13 no subject carries a sign-in code ("Your AZAVClub sign-in code"), in case the number looked like spam; whether that helps Cox is untested.
- **Tablet tab bar cut-off.** Fixed on 2026-12-08 (`--app-h`); it was intermittent, so keep asking. If it comes back, log `innerHeight`, `visualViewport.height` and `100dvh` when it happens.

## Deferred on purpose

- **A tester's ideas for the Communications app (2026-12-16):** upcoming US audio shows on the Events page, and a reading list of links to good articles, so visitors see a serious club. Both editor-curated, links only, and public. The weekly Zoom call is on the public site (from `ZOOM_CHAT`), without the link.
- **Gear for sale and members' deal tips: not pursued (owner, 2026-12-16)** unless the SC decides they're essential. Both bring upkeep and liability for the club. The bylaws already put members' classified ads in the newsletter.

- **Wider tablet layouts** (D20). The owner hopes for wider layouts on landscape tablets and computers later (2026-12-16); one reason is that a full 500-character "My system" fills a phone's member panel and pushes Email, Call and the member's note far down. Tabled until then.
- **The video walkthrough script.** The owner records a tour of both apps and drafts a script only when they ask, from fresh local screenshots, never real members' data.
- **Google Wallet** (D22; Apple Wallet is on hold): built with the live site at azavclub.com, when the owner makes the club's Google Cloud project for the Gmail API.
- **Club chat, Q1 or Q2 2027 (owner, 2026-12-15), not for the Dec 31 launch.** Discord is the lead option; alternatives to weigh first: a Discourse forum with DiscourseConnect, which signs members in with their club account so there is no new password; Groups.io, which works by email; a Facebook group, which many members may already use but has no API for adding members; WhatsApp or Signal groups, ruled out because they show members' phone numbers. Ask the SC and testers what they already use before building. The Discord design (a tester's wish, 2026-12-15: "a chat feature along the lines of a Facebook group"). The club already has a Discord server; its invite link goes in the server settings, never the repo. Proposed, not decided: first a Members app card that opens the invite, for welcomed members only (Discord shows names, D19). Later, a member links their club account to Discord from Profile (Discord's own sign-in, scopes `identify` and `guilds.join`). A club bot then adds them to the server, gives a Member role while their membership is current (removed when it lapses, kept for lifetime members), and, if they switch it on, sets their club name as their server nickname. A bot can't set another person's avatar, so the card would offer the club portrait to save and set by hand. The owner created and runs the Discord server, so they can make the Discord application and bot. As of 2026-12-15 it has 12 people, mostly current members including SC members, plus a few past members, joined through several invite links. The newest invite link is the lasting one (owner, 2026-12-15); set it never to expire, and keep it in the server settings, never in the repo. So it isn't members-only: a past member would keep seeing whatever is open to everyone there, which is why a club-name nickname stays opt-in and a Member role (removed on lapse) should gate the members' channels.
