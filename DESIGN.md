# Design decisions

One line or two per decision: what holds today. The full record of each one (why, who decided and when, the details, and where it lives in the code) is in its own file in `docs/decisions/`. Read that file before changing anything a decision covers, and update it, and this line, when the decision changes. A new decision gets the next number, a file and a line here. Each file says what holds today, in sections: **What holds**, **Why** (the reasons that stop someone undoing it), then as needed **Not chosen**, **Open** or **Later**, and **Where it applies**. When a decision changes, rewrite it to the new state rather than adding a dated revision below; the old wording stays in git (`git log -p docs/decisions/D13-*.md`). `CLAUDE.md` has the rules every change follows.

| # | Decision | Today |
| --- | --- | --- |
| [D1](docs/decisions/D01-sign-in.md) | Sign-in by an emailed 6-digit code, with a link and fingerprint or face as extras | Built. No passwords. Self-requested links last 30 minutes, officer-sent ones 7 days; links are tap-to-confirm. |
| [D2](docs/decisions/D02-web-apps.md) | Three web apps, not app-store apps | Decided. Installable from the browser; nothing in the app stores. |
| [D3](docs/decisions/D03-one-app-per-feature.md) | Each feature belongs to one app, by its subject | Decided. Members: my membership. SC: running the club. Communications: telling people about the club. |
| [D4](docs/decisions/D04-security.md) | Every request is treated as hostile | Built. The server checks everything; each new endpoint gets a `HostileInputTests` case. |
| [D5](docs/decisions/D05-paths.md) | One domain, a path per app | Built. `/` public site, `/members/`, `/sc/`, `/api/`. Old links are forwarded. |
| [D6](docs/decisions/D06-sc-self-check-in.md) | SC members check themselves in | Built. Check myself in at the top of the SC app's Welcome tab. |
| [D7](docs/decisions/D07-roles.md) | Only officers assign roles, never their own | Built. Roles card in SC Settings; every SC role can check people in. Nobody records their own dues. |
| [D8](docs/decisions/D08-bank-payments.md) | Bank payments wait at PayPal | Built, except refunds. No membership until the payment clears; a late clear counts as another year; if PayPal doesn't answer, the app keeps asking and takes no second payment. |
| [D9](docs/decisions/D09-app-health.md) | App health monitoring | Proposed, not started. |
| [D10](docs/decisions/D10-paypal-buttons.md) | Pay on our page with PayPal's own buttons | Built. PayPal or a card with no account; the server creates and captures orders. |
| [D11](docs/decisions/D11-auto-renew.md) | Auto-renew only for PayPal-account payers | Decided, not built (hidden by `AUTO_RENEW_READY`); due within 2027. Everyone else gets email reminders. |
| [D12](docs/decisions/D12-address-typos.md) | Catch typos in home addresses | Partly built inside D13. No postal mail, so an address is for records and drive times. |
| [D13](docs/decisions/D13-members-near-you.md) | Members near you: more at each step, never less | Built. Never a name joined to a city; drive times rounded up to 5 minutes; map points stay on the server. |
| [D14](docs/decisions/D14-changes-take-effect.md) | Changes take effect when made | Built. No page Save button; confirm only risky changes, in the app's own panel. |
| [D15](docs/decisions/D15-spreadsheet-import.md) | Loading the membership spreadsheet | Built (`import_roster`, dry run until `--apply`). Real members are on the test site; production loads them at cutover. |
| [D16](docs/decisions/D16-newsletter.md) | The monthly newsletter | Built. The editor uploads a PDF on the SC Newsletter tab; every paid member gets a link on the 14th. |
| [D17](docs/decisions/D17-welcome-calls.md) | Welcome calls | Built. A call welcomes a new member, which unlocks other members' names (D19); the year starts at payment. |
| [D18](docs/decisions/D18-screens-lead-with-the-task.md) | Each screen leads with its person's task | Rule for every screen. No made-up people, counts or events. |
| [D19](docs/decisions/D19-names-after-welcome.md) | Names unlock after a welcome call or first check-in | Built. A joiner is a full member from payment. |
| [D20](docs/decisions/D20-tablets.md) | Tablets keep one column | Decided, until the SC weighs in. Wider layouts are tabled. |
| [D21](docs/decisions/D21-audit-log.md) | Audit log and least privilege | Log and hash chain built; database permissions still to do before production. |
| [D22](docs/decisions/D22-wallet-passes.md) | Wallet passes for the club card | Google Wallet waits for the live site, its button hidden until then; Apple Wallet on hold; installing is in the panel under the app's name (D38). |
| [D23](docs/decisions/D23-panels.md) | Panels are whole cards | Built. Every edge on screen, at most 560px, content scrolls inside. |
| [D24](docs/decisions/D24-officer-edits.md) | Officers edit a record the way the member does | Built. The SC record mirrors Profile, card for card. |
| [D25](docs/decisions/D25-households.md) | Households: the leader adds their family | Built. One membership, one vote, own records; a joiner is never told who lives at an address. |
| [D26](docs/decisions/D26-off-the-roster.md) | Taking someone off the roster | Built. Reason wording and erasing a real member's details are still open. |
| [D27](docs/decisions/D27-portraits.md) | Member portraits follow the name | Built. A face counts as a name; tapping a small face shows the whole picture. |
| [D28](docs/decisions/D28-card-scanning.md) | Scanning another member's card | Built. Shows only what the Members tab would; notes are private. |
| [D29](docs/decisions/D29-cash-to-treasurer.md) | Getting cash and checks to the Treasurer | Built. The Treasurer is emailed when dues are taken and when the day is set or changed; the collector gets daily reminders until it's marked received. |
| [D30](docs/decisions/D30-self-updating.md) | The apps update themselves | Built. |
| [D31](docs/decisions/D31-my-system.md) | "My system" is shared, and checked first | Built. 500 characters; profanity, contact details and links refused. |
| [D32](docs/decisions/D32-member-panel.md) | A tap on a member opens their panel | Built. Private notes on any member shown. |
| [D33](docs/decisions/D33-sharing-with-one-member.md) | Sharing email or phone with one member | Built. Your people are starred on the Members tab, with an Only your people filter. |
| [D34](docs/decisions/D34-texting-and-free-times.md) | Texting, calling by device, "Usually free" | Built. |
| [D35](docs/decisions/D35-phone-numbers.md) | Phone numbers written one way | Built. US numbers only, stored as 602-555-0123. |
| [D36](docs/decisions/D36-member-count-and-industry.md) | Member count, and Industry members | Built. The SC Membership tab opens with the total; Industry members have no vote. |
| [D37](docs/decisions/D37-meetings-and-zoom.md) | Club meetings and the Zoom call | Built. On the Meetings tab; the link only for welcomed members in good standing. |
| [D38](docs/decisions/D38-tabs-and-logo.md) | Tab names, one Welcome tab, the logo's panel | Built. Meetings, Membership, Welcome; the logo goes to the website or an app; the apps are called My club and Running the club on screen, and that name, top right, opens the one place to install. |
| [D39](docs/decisions/D39-editing-the-website.md) | Editing the website | Site builder built; editing screens not yet. Our own screens at `/edit/` with Trix, not Wagtail; the Webmaster and a live music editor by role; an Editor-in-chief approves, schedules or sends back every change, and members may contribute. |
| [D40](docs/decisions/D40-takeout.md) | Take-out: the club can always take its records elsewhere | Built. Officers download the membership spreadsheet; officers and the Webmaster download the website. |
| [D41](docs/decisions/D41-save-to-contacts.md) | Saving a fellow member to my contacts | Built. A contact file with the name, picture and only what they share with you; nothing for someone who shares no email or phone. |
| [D42](docs/decisions/D42-members-contribute.md) | Members write for the website | Proposed, nothing built. Any welcomed member suggests an edit or a column; the Webmaster approves, schedules or sends it back; some pages are for members only. |
