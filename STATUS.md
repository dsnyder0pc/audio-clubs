# Status: open work, open questions and the test site's state

This file is the project's working memory, for any person or AI agent picking up the work. `CLAUDE.md` gives the rules and the layout, and `DESIGN.md` records each decision. This file holds what's in progress, what's waiting on someone, and how the test site is set right now. Keep it current with every change that opens or closes an item, and delete finished items: git keeps the history.

Last updated: 2026-12-16: the feature hold.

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
- **Only testers get email.** `MAIL_ONLY_TO` in the server's settings file lists nineteen testers. Add one by name with `ops/testers.sh "First Last"`, or someone with no club record yet with `ops/testers.sh --email ADDRESS` (it backs up the file and restarts the service); `ops/testers.sh --list` shows who they are. Everyone else's mail stays in the outbox.
- **The hand-off reminder timer (D29) is installed** (2026-12-15, by hand from `ops/templates/handoffs.*`), each morning at 7:00 Arizona time. It emails only SC members, and on the test site only testers.
- **The renewal reminder timer is not installed** (`ops/templates/reminders.*`; the test server wasn't built with `provision.sh`, so it's installed by hand). Nothing goes out automatically. Three testers got their 30-day reminder by hand on 2026-12-11. Their 7-day reminders come due on 2026-12-24, but only if the timer is installed or someone runs the command. Ask the owner before installing it or running `renewal_reminders` without `--only`, because it emails real members.
- **D19 is live** (2026-12-15, `436408a`): new members are members from payment, and see names after a welcome call or a greeter's check-in. The A6 switch is gone; migration 0020 found nobody waiting.
- **The public site's mock-up** leads with the Budget Hi-Fi Showcase on Jan 27, 2027, copied from azavclub.com on 2026-12-15 (its "today" is Dec 15).

Rules for working on the test site: read only counts and statuses, never members' details. Never run `seed_demo` there. Never change the older `azavclub` database on that server.

## Launch punch list (2026-12-15)

The owner's own actions from this list are also in `TODO.md`, their short daily checklist; keep both current. Everything between today and members using production on the club's droplet: the Members app live by Dec 31, and the SC app ready for door check-in at the Jan 27 meeting. Tick items off by deleting them. Details for the move are in `ops/README.md` ("The club's droplet" and "Before production").

**Waiting on the club or the owner (these gate the rest):**

- [ ] The club's DigitalOcean account, under the club's Gmail address, with the owner's card until the SC agrees unanimously on the cutover date (then the Treasurer or the President switches it to the club's card). Two-factor sign-in a second officer can reach, and a second officer on the team. Aim for about Dec 20.
- [ ] The owner's access to the club's Gmail, PayPal and GoDaddy accounts, later in December (asked of the Treasurer on 2026-12-15).
- Decided 2026-12-15: azavclub.com stays registered at GoDaddy, with its DNS there. At cutover the club cancels the website plan only, never the domain (`ops/README.md`, the cutover checklist).
- [ ] The staging and production subdomains of azavclub.com, and their A records at GoDaddy.
- [ ] The club's Google Cloud project, published "In production", and a Gmail API token for azavclub@gmail.com. The Google Wallet issuer and service account can be made at the same time, for later (D22).
- [ ] PayPal: the club adds the owner as a limited-role user on its Business account; live REST credentials; return and webhook addresses at the production subdomain.
- [ ] the club's latest dues workbook, to load with `import_roster`.

**Decisions for the SC:**

- [ ] The dues amount (`DUES`).
- [ ] Whether the app becomes the only way to renew from Jan 1.
- [ ] Whether a grace-period member gets in at the door more than once.
- [ ] Whether officers may erase a real member's details on request (D26).

**To build or fix before launch:**

- [ ] **Sharing with one member, Your people, texting and "Usually free" (D33, D34):** on the test site since 2026-12-16 (migration `0024` cleared one member's days and times picked with the old switch off, and one "Usually busy" entry). Waiting on the owner to try it on the Pixel, the tablet and the computer, then to turn on "can get texts" for members they already text with (SC app, the member's Contact card, Site admin only). The owner may drop Your people from My Card later, since the Members tab filter covers it; testers' views first. Browser check: `tools/qa_share.py`.
- [ ] **Phone numbers one way, and lists in My system (D35, D31):** on the test site since 2026-12-16. Migration `0025` turned all 42 numbers there into 602-555-0123 (none were international). Waiting on the owner to look at a few members' numbers and at a tester's system list.
- [ ] **How many members, and Industry members (D36):** on the test site since 2026-12-16. The SC app's Members tab opens with the total and its breakdown; Industry and Household filters; an Industry switch on each record. No one is marked Industry on the test site yet. Waiting on the owner and the SC to try it, and to mark the club's Industry members.
- [ ] **Club meetings on My Card and the Zoom chat (D37):** on the test site since 2026-12-16. The owner opened Zoom with it on an Android phone, an Android tablet and a Windows laptop (2026-12-16); a neighbor may try it this weekend. The star's lowered chevron in short rows is on the test site too; the owner is still thinking about it.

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

1. **Whatever the SC decides at the 12-12 demo:** the dues amount, whether the app becomes the only way to renew from Jan 1, and anything the testers ran into.
2. **Install the renewal reminder timer** when the owner says.
3. **Auto-renew** (D11): no longer due Dec 31 (owner, 2026-12-15). There's a year to build, test and deploy it; nothing built so far stands in the way (checked, D11). A sandbox plan exists (`manage.py paypal_plan`, `PAYPAL_PLAN_ID`). Still to build: the subscribe button, verified webhooks, cancelling from Profile, the 2-week notice email, tests and a sandbox trial, then set `AUTO_RENEW_READY` to true in `members/index.html`. Ask PayPal whether subscription payments cost the same as one-time ones.
4. **The SC member record lists the renewal reminders sent** (stage and date, from `RenewalReminder`), so whoever follows up knows before calling.
6. **A maintenance guide for the next maintainers:** plain, agent-neutral steps for the jobs that go wrong (club Gmail disconnected, an email never arrived, site down, certificate renewal, a payment stuck pending, restoring a backup). Rule throughout: read and report freely, ask before changing production.
7. **Member portraits** (DESIGN.md D27): on the test site since 2026-12-15 (Pillow, migration `0017`, the pages, and a 16 MB upload rule for `/api/sc/person/<id>/portrait` added by hand to the test site's Nginx, old config kept as `/etc/nginx/azavclub.bak-20261215`). Next the owner, as Secretary, adds the three approved portraits from each member's record in the SC app. Selfies go to whoever holds the role in `PORTRAIT_ROLE` (Secretary for now), read from the database. Members without a portrait keep the initials circle they had before.
8. **Before launch:** a fresh Yahoo and Cox delivery check from production (see "Watching").

Later, already recorded: app health monitoring (D9), refunds (D8), the Communications app (roadmap in `CLAUDE.md`).

## Open questions

- **For the SC:** the dues amount ($35 today; $40 or $45 discussed); whether the app becomes the only renewal path from Jan 1; splitting the bylaw ballot; whether a grace-period member gets in at the door more than once. And whether to open the newsletter to non-members.
- **Raised by testers:** Zeffy instead of PayPal for the next year (no fees). Not built; it's an SC question.
- **Undecided in D11:** a last reminder at 60 days; whether reminder emails carry their own sign-in code; what auto-renew members get instead of reminders.
- **Taking people off the roster** (DESIGN.md D26): built, for the owner to try. Open: whether officers may also erase the details of a real member who asks to be forgotten (today only a test or duplicate record is erased), and whether the reasons' wording suits the SC.
- **Households:** built (DESIGN.md D25) and on the test site for the owner to try. Household members can share the leader's email address. No bylaw change is needed (D25). A tester is trying it as a new member; expect a batch of tweaks from her feedback.

## Watching

- **Yahoo and Cox mail.** On 2026-12-11 a cox.net member never got the app's emails, though Gmail accepted them; Cox showed nothing to mark as not spam. A Yahoo mailbox put them in Spam with links disabled until one "Not spam", and then delivered them all. The test mailbox is now trained, so redo the test on a fresh Yahoo mailbox (never click "Not spam" while testing). Production sends from the club's own Gmail address, which members already know, with links on an azavclub.com subdomain, which may fix it. If it doesn't, send from the club's domain through Postmark or SES (one setting; `server/club/mail.py`). Meanwhile, Cox users need the club's address in their contacts. Since 2026-12-13 no subject carries a sign-in code ("Your AZAVClub sign-in code"), in case the number looked like spam; whether that helps Cox is untested.
- **Tablet tab bar cut-off.** Fixed on 2026-12-08 (`--app-h`); it was intermittent, so keep asking. If it comes back, log `innerHeight`, `visualViewport.height` and `100dvh` when it happens.

## Deferred on purpose

- **A tester's ideas for the Communications app (2026-12-16):** upcoming US audio shows on the Events page, and a reading list of links to good articles, so visitors see a serious club. Both editor-curated, links only, and public. The weekly Zoom chat on the public site is already in the mock-up (`tools/mock_site.py`), without the link.
- **Gear for sale and members' deal tips: not pursued (owner, 2026-12-16)** unless the SC decides they're essential. Both bring upkeep and liability for the club. The bylaws already put members' classified ads in the newsletter.

- **Wider tablet layouts** (D20). The owner hopes for wider layouts on landscape tablets and computers later (2026-12-16); one reason is that a full 500-character "My system" fills a phone's member panel and pushes Email, Call and the member's note far down. Tabled until then.
- **The video walkthrough script.** The owner records a tour of both apps and drafts a script only when they ask, from fresh local screenshots, never real members' data.
- **Google Wallet** (D22): built with the live site at azavclub.com, when the owner makes the club's Google Cloud project for the Gmail API.
- **Apple Wallet** (`CLAUDE.md`, wallet passes).
- **Club chat, Q1 or Q2 2027 (owner, 2026-12-15), not for the Dec 31 launch.** Discord is the lead option; alternatives to weigh first: a Discourse forum with DiscourseConnect, which signs members in with their club account so there is no new password; Groups.io, which works by email; a Facebook group, which many members may already use but has no API for adding members; WhatsApp or Signal groups, ruled out because they show members' phone numbers. Ask the SC and testers what they already use before building. The Discord design (a tester's wish, 2026-12-15: "a chat feature along the lines of a Facebook group"). The club already has a Discord server; its invite link goes in the server settings, never the repo. Proposed, not decided: first a Members app card that opens the invite, for welcomed members only (Discord shows names, D19). Later, a member links their club account to Discord from Profile (Discord's own sign-in, scopes `identify` and `guilds.join`). A club bot then adds them to the server, gives a Member role while their membership is current (removed when it lapses, kept for lifetime members), and, if they switch it on, sets their club name as their server nickname. A bot can't set another person's avatar, so the card would offer the club portrait to save and set by hand. The owner created and runs the Discord server, so they can make the Discord application and bot. As of 2026-12-15 it has 12 people, mostly current members including SC members, plus a few past members, joined through several invite links. The newest invite link is the lasting one (owner, 2026-12-15); set it never to expire, and keep it in the server settings, never in the repo. So it isn't members-only: a past member would keep seeing whatever is open to everyone there, which is why a club-name nickname stays opt-in and a Member role (removed on lapse) should gate the members' channels.
