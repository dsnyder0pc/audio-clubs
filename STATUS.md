# Status: open work, open questions and the test site's state

This file is the project's working memory, for any person or AI agent picking up the work. `CLAUDE.md` gives the rules and the layout, and `DESIGN.md` records each decision. This file holds what's in progress, what's waiting on someone, and how the test site is set right now. Keep it current with every change that opens or closes an item, and delete finished items: git keeps the history.

Last updated: 2026-12-12, the day of the Steering Committee demo at the end-of-year party.

## The test site right now

The proof of concept runs on the owner's personal server, with real members loaded from the membership spreadsheet (`DESIGN.md` D15).

- **Pretend payments is on**, by the owner's choice, so SC testers can renew without typing a sandbox test card. Turn it off only when the owner says. When it goes off, the private tester guide needs its test card steps back.
- **Only testers get email.** `MAIL_ONLY_TO` in the server's settings file lists eight testers. Add a tester there and restart the service. Everyone else's mail stays in the outbox.
- **The renewal reminder timer is not installed** (`ops/templates/reminders.*`; the test server wasn't built with `provision.sh`, so it's installed by hand). Nothing goes out automatically. Three testers got their 30-day reminder by hand on 2026-12-11. Their 7-day reminders come due on 2026-12-24, but only if the timer is installed or someone runs the command. Ask the owner before installing it or running `renewal_reminders` without `--only`, because it emails real members.
- **The A6 welcome-call switch is on**, with a note that it shows how things work "if members pass" A6. See D19 for the change the owner now favours.
- **The public site's mock-up** still leads with the 12-12 party under "Coming up", on purpose for the demo. See "Next" below.

Rules for working on the test site: read only counts and statuses, never members' details. Never run `seed_demo` there. Never change the older `azavclub` database on that server.

## Next, in order

1. **Whatever the SC decides at the 12-12 demo:** the dues amount, whether the app becomes the only way to renew from Jan 1, and anything the testers ran into.
2. **Public site, on or after 2026-12-13:** set `TODAY` in `tools/mock_site.py` to the 13th or later, so the Jan 27 meeting leads. Drop the brass "Coming up:" banner, which repeats the "Coming up" card. Rebuild and deploy.
3. **Install the reminder timer** when the owner says.
4. **Auto-renew** (D11), the key selling point, due by Dec 31. A sandbox plan exists (`manage.py paypal_plan`, `PAYPAL_PLAN_ID`). Still to build: the subscribe button, verified webhooks, cancelling from Profile, the 2-week notice email, tests and a sandbox trial. Then set `AUTO_RENEW_READY` to true in `members/index.html`. Ask PayPal whether subscription payments cost the same as one-time ones; if they cost more, the SC approves the cost or the club keeps reminders.
5. **The app picks up a new version by itself.** An open tab or installed app keeps old code after a deploy (seen 2026-12-12). It should check for a newer page when it comes back into view or at sign-out, and reload at a quiet moment.
6. **Don't offer Renew to a member already paid well ahead.** A record current to Dec 2028 still showed a Renew button.
7. **The SC member record lists the renewal reminders sent** (stage and date, from `RenewalReminder`), so whoever follows up knows before calling.
8. **D19, names after a welcome or first check-in**, once the owner has agreed it with John and the SC.
9. **A maintenance guide for the next maintainers:** plain, agent-neutral steps for the jobs that go wrong (club Gmail disconnected, an email never arrived, site down, certificate renewal, a payment stuck pending, restoring a backup). Rule throughout: read and report freely, ask before changing production.
10. **Member portraits** (DESIGN.md D27): on the test site since 2026-12-15 (Pillow, migration `0017`, the pages, and a 16 MB upload rule for `/api/sc/person/<id>/portrait` added by hand to the test site's Nginx, old config kept as `/etc/nginx/azavclub.bak-20261215`). Next the owner, as Secretary, adds the three approved portraits from each member's record in the SC app. Selfies go to whoever holds the role in `PORTRAIT_ROLE` (Secretary for now), read from the database. Members without a portrait keep the initials circle they had before.
11. **Before launch:** a fresh Yahoo and Cox delivery check from production (see "Watching").

Later, already recorded: app health monitoring (D9), refunds (D8), the Communications app (roadmap in `CLAUDE.md`).

## Open questions

- **For the SC:** the dues amount ($35 today; $40 or $45 discussed); whether the app becomes the only renewal path from Jan 1; splitting the bylaw ballot; D19 instead of A6. Also John's mission comment (serve members, keeping social club status) and whether a grace-period member gets in at the door more than once. And whether to open the newsletter to non-members.
- **Raised by testers:** Zeffy instead of PayPal for the next year (no fees). Not built; it's an SC question.
- **Undecided in D11:** a last reminder at 60 days; whether reminder emails carry their own sign-in code; what auto-renew members get instead of reminders.
- **Taking people off the roster** (DESIGN.md D26): built, for the owner to try. Open: whether officers may also erase the details of a real member who asks to be forgotten (today only a test or duplicate record is erased), and whether the reasons' wording suits the SC.
- **Households:** built (DESIGN.md D25) and on the test site for the owner to try. Household members can share the leader's email address. No bylaw change is needed (D25). Deb is trying it as a new member; expect a batch of tweaks from her feedback.

## Watching

- **Yahoo and Cox mail.** On 2026-12-11 a cox.net member never got the app's emails, though Gmail accepted them; Cox showed nothing to mark as not spam. A Yahoo mailbox put them in Spam with links disabled until one "Not spam", and then delivered them all. The test mailbox is now trained, so redo the test on a fresh Yahoo mailbox (never click "Not spam" while testing). Production sends from the club's own Gmail address, which members already know, with links on an azavclub.com subdomain, which may fix it. If it doesn't, send from the club's domain through Postmark or SES (one setting; `server/club/mail.py`). Meanwhile, Cox users need the club's address in their contacts. Since 2026-12-13 no subject carries a sign-in code ("Your AZAVClub sign-in code"), in case the number looked like spam; whether that helps Cox is untested.
- **Tablet tab bar cut-off.** Fixed on 2026-12-08 (`--app-h`); it was intermittent, so keep asking. If it comes back, log `innerHeight`, `visualViewport.height` and `100dvh` when it happens.

## Deferred on purpose

- **Wider tablet layouts** (D20).
- **The video walkthrough script.** The owner records a tour of both apps and drafts a script only when they ask, from fresh local screenshots, never real members' data.
- **Apple Wallet** (`CLAUDE.md`, wallet passes).
