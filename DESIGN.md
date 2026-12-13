# Design decisions

This file records design decisions for the AZAVClub apps, for any human or AI agent working in this repo. Each entry gives its status, who decided it and when, the reason, and where it applies in the code. `CLAUDE.md` holds the broader project context: audience, prototype layout, style rules and the planned production stack.

## D1. Sign-in: the email carries a 6-digit code, and the code is the main way in

- **Status:** decided, and **implemented in the proof of concept** (Dec 2026, `server/club/auth_views.py` and the `#signin` screen of `members/index.html`). Codes are single use, expire with their link (30 minutes self-requested, 7 days officer-issued), allow 5 wrong tries, and are stored only as an HMAC. The sign-in screen mentions the spam folder. A code that arrived without asking (the welcome email, an officer's email) is typed in through **I already have a code**, which doesn't send a new code and so doesn't cancel the one in hand. One email's code and link are a single pass: using either uses both. Allowing up to three uses, for members signing in on a laptop, tablet and phone, was considered and turned down (dsnyder, 2026-12-08): people with several devices can ask for a new code on each, and a single use means a forwarded or screenshotted email can't be reused. Still to do before launch: sessions last 90 days (`SESSION_COOKIE_AGE`), not the one year decided below, and the emails don't yet carry the club's help phone number.
- **Decision (dsnyder, 2026-12-05):** sign-in stays passwordless. Every sign-in email contains both:
  1. a **6-digit code** that the member types into the app they're already using. This is the main path.
  2. a **link** as a shortcut, tap-to-confirm as described in `CLAUDE.md` ("Sign-in design").
- **Why the code is required, not optional (iOS):** a web app added to the iPhone Home Screen keeps its cookies and storage separate from Safari. Tapping a sign-in link in Mail opens **Safari**, so the member ends up signed in to Safari while the Home Screen app they actually use stays signed out. This confuses members and they give up. Typing a code into the Home Screen app avoids the problem completely.
- **The code also fixes:**
  - reading email on one device (a desktop, say) and signing in on another (a phone);
  - email security scanners that open one-time links before the member does. The tap-to-confirm page covers this for links, and the code doesn't have the problem at all.
- **Code rules (proposed, adjust when building):** single use; expires on the same schedule as the matching link (30 minutes self-requested, 7 days officer-issued, per `CLAUDE.md`); tied to the email address and sign-in request that issued it; a small number of wrong tries before it's invalidated; rate-limited along with the "email me a link" endpoint in Nginx.
- **Related decisions (dsnyder, 2026-12-05):**
  - **Long sessions:** stay signed in for one year on each device, renewed each time the member uses the app. Most members should rarely see the sign-in screen.
  - **Fingerprint or face (passkeys) is offered after the first sign-in but never required for members.** On Android, passkeys sync through the member's Google account, and some members won't want that. Email codes must always work as a complete sign-in path. Officers still must use passkeys (`CLAUDE.md`).
  - **The sign-in screen tells members to check their spam folder.** Each sign-in email includes the club's help phone number.
- **Success measure for testing (March to April 2027):** the testing group includes typical members, not only the builders. Track the share of people who sign in **without help**. If a noticeable share needs a phone call, revisit this design before cutover.
- **Rejected alternative:** reusable passwords. Members who forget them reset through email anyway, so email remains the real key. Passwords would add reuse risk, hashed-password storage and lockout support calls, and no security gain.

## D2. Deliverable: three responsive web apps, not app-store apps

- **Status:** decided (dsnyder, 2026-12-05). This reflects the planned production stack in `ops/README.md`.
- **Decision:** the Members, Steering Committee and Communications apps are web apps served from the club's domain. They're mobile-first, work on Android and iOS phones and tablets, and adapt to desktop browsers. Members can add them to their Home Screen. **Nothing is published to the Google Play Store or Apple's App Store.**
- **Why:** no store fees (the $99/yr Apple Developer fee was already rejected for Apple Wallet), no store review delays, one codebase, and no store accounts required of members.
- **Known limits on iOS:** there's no install prompt, so show members "Share, then Add to Home Screen" with a picture. Push notifications work only after the app is added to the Home Screen (iOS 16.4 or later), so use email for anything that must reach the member. Sign-in storage is separate from Safari (see D1).

## D3. Each feature belongs to exactly one app, chosen by its subject

- **Status:** decided (dsnyder, 2026-12-07). Supersedes an idea from earlier the same day to put officer check-in and approvals inside the Members app.
- **Decision:** every feature lives in one of the three apps, and which one is always obvious from its subject:
  - **Members:** me and my own membership. Sign-in, join, renew and pay, my club card, my profile and privacy choices, and finding other members.
  - **Steering Committee (SC):** running the club, including anything that acts on other people's records. Roles, door check-in, approving new members, renewal follow-up, sending sign-in links, cash and check payments, reports, minutes and finance.
  - **Communications:** telling people about the club. The public site, the next meeting, newsletter archive, event writeups and leadership list, and the screens for editing them.
- **Never put SC or officer functions in the Members app**, not even temporarily or behind a role, and never put Communications functions in the other two. If a function is needed before its app is ready, ship a smaller version of the right app.
- **Roles connect the apps.** They're assigned in the SC app. In a few cases a role unlocks something in another app, but only something that belongs to that app's subject. For example, a newsletter editor can upload to the archive in the Communications app.
- **Why:** SC members and officers are members too. Keeping the Members app to one subject gives everyone, officers included, a simple, predictable experience, and it keeps the apps from growing into a tangle of unrelated features.
- **Where it applies:** the prototype's officer "Send a sign-in link" screen (`#officer`) was removed from the Members app for this reason. It belongs in an SC app prototype. The schedule consequence (a minimal SC app by Dec 31, 2026) is in `CLAUDE.md`, "Roadmap".

## D4. Security: every request is treated as hostile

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
- **Where it applies:** any new endpoint must follow these rules and add a case to `HostileInputTests` in `server/club/tests.py` (odd bodies, odd field values, CSRF, role checks). Rerun a dependency check (`pip-audit -r server/requirements.txt`) before each deploy to production.
- **Still open before real member data:** the database login has full rights. In production it must get only INSERT and SELECT on the audit table (see `CLAUDE.md`, "Audit log").

## D5. Each app has its own path on one domain

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept.
- **Decision:** the three apps share one domain and each gets its own path:

  | Path | App |
  | --- | --- |
  | `/` and the other public pages | Communications: the public site |
  | `/members/` | Members app |
  | `/sc/` | SC app |
  | `/api/` | the shared backend |

- **Why:**
  - The home page can be plain static content that search engines index well, instead of an app.
  - Each installed app covers only its own path, so Android always knows which app opens a link. With the Members app at `/`, its scope covered `/sc/` too.
  - One domain keeps one sign-in and one passkey domain (`azavclub.com`) for all three, and the address shows which app you're in (D3).
- **Until the April 2027 cutover:** azavclub.com stays on GoDaddy, so the apps launch on a subdomain of azavclub.com with the same paths. At cutover the subdomain 301s path for path to azavclub.com. Installed apps are tied to their address, so members reinstall once then; passkeys carry over because the RP ID is already `azavclub.com`. Sign-in links in old emails stop working after the move, but they expire within 7 days anyway.
- **Old links:** the placeholder page at `/` forwards app hashes (`#link:`, `#card`, `#join` and so on) and `?next=` to `/members/`, and Nginx sends `/c/TOKEN` card codes to `/members/#card`, so codes already printed or saved keep working.
- **Where it applies:** `members/index.html` and `members/manifest.webmanifest` (scope `/members/`); `settings.MEMBERS_URL` and `MEMBERS_PATH` for every link and redirect the server makes; `deploy.sh`; `ops/templates/nginx-https.conf`; `MembersPathTests` in `server/club/tests.py`. Keep `/privacy.html` at the root: Google's OAuth consent screen has that address on file.

## D6. Steering Committee members check themselves in

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept.
- **Decision:** anyone holding an SC role can check themselves in to a meeting with one tap, from a full-size **Check myself in** button at the top of the Door tab, which gives way to "You checked in at 6:52 PM" (Settings no longer repeats it, ux-review 2026-12-09). "We trust them." Since D7, every SC role can also check others in, so this matters most for anyone whose role is outside the SC.
- **Why:** the greeter is busy checking everyone else in and is the person most likely to be missed, and welcome callers have no Door tab at all. Attendance reports should count the people running the meeting.
- **Where it applies:** `checkin_me` in `server/club/sc_views.py` (`/api/sc/checkin-me`, any role in `SC_ROLES`, audited as `door-checkin-self`); `sc/me` and `sc/checkins` report the caller's own check-in time; `CheckMyselfInTests`.
- **Related door rule:** when the camera restarts after a scan, the card just read is ignored for 5 seconds ("That card was just scanned. Show the next card."). After that, scanning it again shows when that person already checked in, which is fine.

## D7. Only club officers assign roles, and never their own

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept.
- **Decision:** the four officers (President, Vice President, Treasurer, Secretary) give and end SC roles from a Roles card in SC Settings. Anyone else, greeters and welcome callers included, cannot see it.
  - No one can give themselves a role or end one of their own; another officer has to. This stops anyone from raising their own access, and it means the last officer can't remove themselves by mistake.
  - Ending a role takes effect at once, not at midnight.
  - Every grant and end is written to the audit log (`role-grant`, `role-end`), so the quarterly review sees them.
  - The prototype's admin role can't be given or ended here; only the server's `grant_role` command does that.
- **Any officer can give any SC role to any member.** The SC roles are President, Vice President, Treasurer, Secretary, Steering Committee member, Webmaster, Newsletter editor, Greeter and Welcome caller. Every SC role can work the door (all SC members can be greeters). Over time each SC job gets its own screens, for that job only: the webmaster and the newsletter editor use the SC app but can't assign roles.
- **Officers edit member records in the Members tab.** Tapping a member opens their record; officers see their addresses and roles there, and can correct name, nickname, email, phone, addresses, member since, member through and lifetime, and give or end roles. The Roles card in Settings stays as an overview: "Give someone a role" first, then one row per person with all their roles, which opens their record. End role is only on the record (ux-review 2026-12-09), so the list isn't a column of risky buttons. No one logs their own welcome call or approves themselves (`OwnWelcomeCallTests`). Officers can't edit their own record there: their details are in the Members app, and another officer changes their status or roles. Every edit is logged as `member-edit`, with the fields changed and, for name and status, the old and new values (`person_edit`, `OfficerEditTests`). Officers can also pick a member's interests, from the fixed list only (dsnyder, 2026-12-13): a pre-set interest gives nothing private away, and a member can change or clear them on their Profile. Officers never change what a member shares (email, phone, availability). Changes are logged as "interests: added ..., removed ...".
- **Officers watch the audit log.** A Settings card shows the four officers "Role changes" (who gave or ended which role for whom, and when) and the full log. Reading it is itself logged. The officers today are John, Paul and David; if one of them sees something odd there, they deal with it. That is the safeguard, rather than requiring two officers to approve.
- **Why:** roles open other people's records, so handing them out belongs with the elected officers. Four people means someone is always available at a meeting or during the January handover.
- **Where it applies:** `CAN["roles"]` and `OFFICERS` in `server/club/util.py`; `roles`, `role_grant` and `role_end` in `server/club/sc_views.py` (`/api/sc/roles`, `/api/sc/role/grant`, `/api/sc/role/end`); the Roles card in `sc/index.html`; `RoleAssignmentTests`. The Vice President role was added for this (migration `0002`) and sees every SC screen, like the President.

## D8. Bank payments wait at PayPal; a payment that clears late is another year

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept, except refunds.
- **Decision:** a payment from a bank account through PayPal (an eCheck) is held for 3 to 5 business days. Until it clears, nobody becomes a member or renews on it.
  - The member sees "Your payment is on its way" and gets an email saying so. Joining or renewing again is refused with the same explanation, so nobody pays twice by accident.
  - `check_pending_payments` runs four times a day in Arizona daytime. When a payment clears it finishes the join or renewal, dated the day the member paid, and sends the usual welcome email or receipt. If the bank refuses it, the member gets an email saying nothing was charged, with a "Try again" button.
  - The SC Payments tab lists payments still waiting at PayPal.
  - **The door knows (qa-test 2026-12-09).** A member whose bank payment is still clearing is let in at the door as "Payment on its way", with nothing to collect, and the SC app refuses cash or a check for them, or a cash join with the same email as a joiner's pending payment. Before this, the door said "Renew to come in" and the greeter could take cash, so the member paid twice.
  - **The same dues twice in a day asks first.** Recording a second cash or check payment for a member on the same day (two people at the door, or a retry on bad Wi-Fi) shows who recorded the first and when, and records another year only on "Record another year" (`DoorPaymentGuardTests`).
  - If the member paid again some other way meanwhile (cash at the door, say), the late payment counts as one more year on their record. It never re-runs joining, which would undo a welcome-call approval.
- **Planned:** a refund for that second payment, for a member who didn't want the extra year. Only the Treasurer would start it (one officer with the duty, so there is no confusion), from the SC Payments tab (PayPal's refund API for PayPal payments, cash or check back by hand), take the year off and log it. The extra year is the default until then. One case gets no extra year today: a candidate still waiting for the welcome call, whose year hasn't started (`rules.apply_renewal` changes nothing for them). That payment is recorded but grants nothing, so it needs the refund, or a second year added at approval.
- **Why:** telling someone "Nothing was charged, please try again" while PayPal holds their money invites a second payment, and nothing would ever have finished the first.
- **Where it applies:** `Checkout.pending_since`, `paypal_capture_id` and `failed`; `pay_return`, `check_pending` and `complete` in `server/club/member_views.py`; `paypal.capture` and `paypal.check_capture`; `ops/templates/pending.service` and `pending.timer`; `PendingPaymentTests`.

## D9. App health: real user monitoring, built in (planned)

- **Status:** proposed to John, not built or started as of 2026-12-09.
- **Idea:** see where members get stuck or the apps fail, without a third-party service such as Sentry. The apps send small reports to a beacon endpoint, kept in one table.
  - **Errors:** script errors and failed API calls, with the screen and the browser.
  - **Funnels:** how far people get through joining, renewing, signing in and the door, and where they stop.
  - **Struggle signals:** repeated taps on the same thing, the same form error again and again, long stalls on one step, PayPal cancels, the camera refused at the door, and the frame taller than the window (the tablet cut-off).
  - **Server checks, nightly:** sign-in links nobody used, and payments started but never finished.
- **Where people see it:** an "App health" screen in the SC app for the Webmaster role, and a short daily email digest. Reports are kept 90 days.
- **Suggested order:** (1) errors, failed API calls and the server checks; (2) funnels and the health screen; (3) struggle signals and the digest.
- **Open question:** whether a report is tied to the signed-in member (so an officer can call Bob when he's stuck) or stays anonymous. Tying it needs the SC's agreement and a line on the privacy page; until then, anonymous.
- **Rules:** the beacon is a new endpoint, so D4 applies in full: size and rate limits, no free text from the page stored as markup, and a `HostileInputTests` case. It must never slow or break the page it reports on.

## D10. Members pay on our page with PayPal's own buttons, by PayPal or by card

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept.
- **Decision:** Join and Renew show PayPal's own two buttons, "Pay with PayPal" and "Debit or Credit Card". The card button opens PayPal's card form right on our page, so a member with no PayPal account can pay on a phone.
  - Our server still creates every order (`paypal.create_button_order`) and captures it (`/api/pay/capture`), so the amount can't be changed in the browser, and bank payments that PayPal holds follow D8.
  - The order carries the member's email, name and ZIP, so PayPal can fill in its card form ahead of time.
  - PayPal's script loads only when someone reaches a payment step. If it doesn't load, the old button that goes to PayPal's own site is still there, and that flow (`/api/pay/return`) still works.
  - Pretend payments (the test tool) don't use PayPal's buttons.
- **Why:** on a phone, PayPal's own checkout page offered only "sign in to PayPal", with no way to pay by card. Tested on the owner's Android phone in the sandbox: the card form opened on our page, and a test Visa paid at once with no code or extra checks.
- **Security:** the Members app's pages allow PayPal's script, frames and API calls (`paypal.com`, `paypalobjects.com`), and nothing else new. The SC app and the public pages keep the strict policy. Card details go to PayPal inside its own frames and never reach our server. The public client ID is sent to the page by `/api/me`; the secret stays on the server.
- **Auto-renew:** see D11.
- **Where it applies:** `showPayButtons` in `members/index.html`; `_start`, `_settle` and `pay_capture` in `server/club/member_views.py`; `create_button_order` in `server/club/paypal.py`; the `/members/` rule in `ops/templates/nginx-https.conf`; `PayButtonsTests` and `HostileInputTests.test_capture_needs_the_matching_order`.

## D11. Auto-renew only for members who pay with a PayPal account; everyone else gets email reminders

- **Status:** decided (dsnyder, 2026-12-08). Not built yet: today the auto-renew switch only records the choice.
- **Decision:**
  - A member who signs in to PayPal to pay gets auto-renew **on by default**, through a yearly PayPal plan, and can turn it off.
  - A member who pays by card without a PayPal account can't turn auto-renew on, for now. The page tells the server which button was used (`source: card`), and the server then records auto-renew as off (`_auto_renew` in `server/club/member_views.py`). The page should say so plainly next to the card button, rather than show a switch that does nothing.
  - The club never stores card numbers, so it stays out of PCI compliance. PayPal's own card vault (PayPal keeps the card, the club keeps only a token) is the only way card payers could ever auto-renew; it's tabled, not planned.
- **Renewal reminders** (from the SC proposal): emails 30 days before a member's date, 7 days before, and on the day, plus one 30 days after it passes. Each one takes the member to the Members app's Renew tab. Undecided: a last reminder at 60 days, when the grace period ends; whether each email carries a sign-in code; and what auto-renew members get instead (suggested: one notice before PayPal charges them; the Join page now promises one 2 weeks before).
  - **Built 2026-12-11** (`server/club/reminders.py`, `manage.py renewal_reminders`, a timer each morning at 9:30 Arizona time). The days come from `REMINDER_DAYS` (default `-30,-7,0,30`). Each goes out once per member and year (`RenewalReminder`), so a renewal starts the next year's set fresh. After a missed run only the latest one due goes out, counting the real days left, and two are never sent less than 3 days apart. None go to lifetime members, candidates, members past the grace period or anyone whose bank payment PayPal is still holding. A calendar-year member from the sheet is told the day they pay becomes their anniversary (transition clause). Every email also mentions cash or check at a meeting. The test site holds them for anyone not in `MAIL_ONLY_TO`; production starts with `RENEWAL_REMINDERS=off` until the dues records are loaded. Until auto-renew is built, members with the switch on get them too, since nothing charges them yet.
- **Why:** PayPal's yearly plans need a PayPal account, and a yearly reminder costs a card payer about a minute.
- **PayPal's docs, checked 2026-12-09** (Subscriptions API v1, webhooks, JS SDK):
  - Subscriptions work in the sandbox and live. A Business account must be "enabled to accept PayPal Subscriptions"; check the club's live account.
  - A subscription can start on a chosen future date (`start_time`), and a setup fee is charged at sign-up, so "pay today, then yearly from your renewal date" fits.
  - Card subscriptions without a PayPal account exist only through the API with the card number in the request (US and Australia, non-3DS cards, Advanced Checkout sign-up). That would put card numbers through our server, which this decision rules out, and the subscribe button in the docs offers PayPal only. So card payers keep email reminders.
  - Webhooks to handle: `PAYMENT.SALE.COMPLETED` (a yearly payment), `BILLING.SUBSCRIPTION.PAYMENT.FAILED`, `.CANCELLED`, `.SUSPENDED`, `.ACTIVATED`, `.EXPIRED`. Verify each with PayPal's verify-signature API. PayPal retries a failed delivery for 3 days. The merchant cancels with `POST /v1/billing/subscriptions/{id}/cancel`.
  - Our page loads PayPal's v5 script with `intent=capture`; subscriptions need `intent=subscription&vault=true`, so the subscribe button needs its own script load (or the v6 SDK). Confirm in the sandbox.
- **Fees (PayPal's US fee page, updated November 4, 2026):** a PayPal Checkout payment is 3.49% plus $0.49, about $1.71 on $35 dues; bank-funded (eCheck) payments use the same rate. The page lists no separate rate for subscription payments, but it doesn't say so outright either. Its "Recurring Billing" ($10 a month) and "Recurring Payment Tool" ($30 a month) are optional older services that the Subscriptions API doesn't appear to need. Confirm with PayPal before the SC approves. **If auto-renew costs more than one-time payments, the SC reviews and approves the expense; if it's too high, the club falls back to reminder emails near each member's date (owner, 2026-12-09).** PayPal's charity rate (1.99% plus $0.49) doesn't apply: the club hopes to file as a 501(c)(7) social club, not a charity, and hasn't filed yet (owner, 2026-12-09).
- **Cancelling:** members can cancel a PayPal subscription from their own PayPal account (owner, who has several, 2026-12-09), as well as from Profile in the Members app.
- **Target (owner, 2026-12-09):** auto-renew working before the end of December.

## D12. Catch typos in home addresses (partly superseded by D13)

- **Status:** idea (dsnyder, 2026-12-08). Revised 2026-12-09: the club sends nothing by postal mail, so an address is for the club's records and drive times only. The lookup half of this is built as part of D13 (Nominatim, with unit numbers stripped and a second, free-form try; an address the map can't place is kept and flagged for an officer). The Census geocoder refused requests from the test server. Offering a corrected spelling is not built.
- **Idea:** when a member types a home address on Join or My Profile, check it and offer a correction ("Did you mean 8742 W Calle Lejos, Peoria AZ 85383?"), never silently change it. The member's own text wins if they say so.
- **Free options to check:** the USPS's address API (free with a USPS developer account; check its limits and terms) and the US Census Bureau's geocoder (free, no account; matches an address to a known street and returns coordinates). The Census one could also give the coordinates the nearby-member finder needs for drive times (A7), so one lookup would serve both.
- **Rules:** an address goes only to that service, over HTTPS, and nothing is kept there. Note it on the privacy page. A lookup that fails or is slow never blocks joining.

## D13. "Members near you": more at each step, never less

- **Status:** decided (dsnyder, 2026-12-08), for SC feedback. Built, with drive times, on the test site. The named finder for members is still subject to the A7 vote.
- **Principle:** each step toward membership shows more than the one before, never less. Paying dues or being approved must never take something away.
- **Revised (dsnyder, 2026-12-09):** the unnamed city examples are for visitors only, on the public Join page. Signed in as a candidate or member, a long list of "A member in Glendale enjoys ..." lines told the member nothing they could act on and pushed what mattered to the bottom. "More, never less" is about what a member can learn about fellow members, and the counts and named finder give more than the examples did. The Members tab now opens with anything the member needs to fix (an address the map can't find), then the counts or the finder.
- **What to protect:** a member's **name joined to where they live**. A name plus a town is easy to look up in public property records, and the SC proposal promised members a drive time, not a location. An unnamed line like "A member in Peoria enjoys Vinyl Collecting" is equally safe whoever reads it, so everyone sees it.

  | Who | Sees |
  | --- | --- |
  | Visitor | Unnamed examples by city ("A member in Peoria enjoys ..."), up to 5, plus a count for the wider area (`CLUB_REGION`). |
  | Candidate (paid, before the welcome call) | How many approved members within 30 minutes of their Arizona home share each interest they picked. No names (A6). |
  | Approved member | The named finder: every approved member at any distance, nearest first (John, 2026-12-12: members willing to make a long drive should be able to find each other), with name, interests, a drive time rounded up to 5 minutes (to the half hour past 60, owner 2026-12-13: "Under 2½ hours away") and whatever each member chose to share. The page's Filters start at under 45 minutes, with under 30 and under 60 as the other choices; tapping the chosen one again shows any distance. Members with no map point come last, without a drive time. Never a city: a city says little (parts of Peoria are over 30 minutes from each other) and gives away more than a drive time. |

- **Rules:** a city is named only where 3 or more approved members live; others aren't shown at all. Each example names one interest, and only one that 3 or more members share, with no repeated city and interest pair. Why (dsnyder, 2026-12-08): with a pair of interests, or a rare one, an example could be matched to a named member with the same interests, revealing that member's city. Hiding the examples from approved members wouldn't help, because anyone can sign out and see the public page. No name, street, ZIP or contact detail is ever in the examples. The choice is the same all day, so the page doesn't change on every visit. A possible later addition, for the SC: a "show my city" sharing choice, off by default like email and phone.
- **Location of a visitor:** not guessed. IP location is often wrong at city level (phones on cellular data, snowbirds away), so the visitor examples cover the club's whole area rather than claiming "near you".
- **Where it applies:** `nearby` in `server/club/member_views.py` (`/api/nearby`; candidates also get their drive-time counts from it), `renderNearby` on Join in `members/index.html`, `NearbyTests` and `HostileInputTests.test_nearby_is_read_only_and_ignores_odd_queries`. The sample members get made-up cities from `seed_demo`.
- **How drive times work:**
  1. When a member saves an Arizona address (joining, on My Profile, or an officer's edit), the server sends that address, and nothing else (no name, email or member number), to OpenStreetMap's free Nominatim service, which returns map coordinates. Only a match to the house or its street counts; a match only to the ZIP code or town is treated as "not found". The member is told on My Profile, on the address itself and when saving, and at the top of the Members tab with a link back to the address (`geo.home_status`, `home` in `/api/me`). A lookup that times out is "unchecked", not "not found", and `geocode_members` tries again. Before the lookup, unit parts ("Apt 2", "Unit 14B") and periods are left out of the street, and if the structured search misses, the address is tried as one line of text; that took John's sheet from 44 to 53 of 61 Arizona addresses (2026-12-09).
  2. **An address the map can't place is always kept (owner, 2026-12-09).** The member is told politely that it's saved and a club officer will put it on the map soon. Officers see "Addresses to put on the map" at the top of the SC Members tab, collapsed to one line: they correct a typo with Edit, tap "Look it up again", or paste a map point copied from Google Maps (`sc/map-checks`, `sc/person/<id>/map-point`). A point placed by hand (`home_manual`) must be in Arizona, is never replaced by a later lookup, and is dropped when the member's address changes. Each placement is in the audit log. The US Census Bureau's geocoder was the first choice, but it refuses DigitalOcean servers. ZIP code centers were tried and rejected: the middle of 85383 is 18 minutes' drive from a real house in it.
  3. The coordinates are stored on the member's record next to the address, with the same protection (database, encrypted backups). They are never sent to a browser or to anyone else.
  4. Drive times are worked out on our own server by OSRM, a free routing engine, with the Arizona road map from OpenStreetMap (`ops/build-map.sh`, `ops/templates/osrm.service`). No outside service learns which members live near each other, or who looked. OSRM's own car profile drives at 80% of the posted limit, which made a 2 h 16 min freeway drive to Tucson come out as 2 h 52 min, so our profile (`ops/osrm-car.lua`) uses the full posted limit on freeways and highways and keeps 80% on city streets (owner, 2026-12-13: Arizona freeways run at the limit outside a few weekday rush-hour spots, and members visit mostly on weekends).
  5. Only rounded drive times ("Under 25 minutes away") and unnamed counts leave the server. Counts of 1 or 2, including the total within 30 minutes, show as "1 or 2 members", so a count can never single out one member (2026-12-09: an exact "1 member lives near you" beside "a few share Home Cinema" did). The rounding happens on the server, never in the page, so exact times can't be used to work out where someone lives. Blurring each home's map point was considered and dropped (dsnyder, 2026-12-08): server-side rounding does the job without the extra code.
  6. If the routing engine is down, straight-line estimates stand in so the screens still work.
- **What an outside service sees:** Nominatim sees one address per lookup, from our server, with no name attached; a lookup happens only when an address is new or changed. Its usage policy limits us to one lookup a second. Every call to an outside service goes through `util.pace`, which spaces calls across all of the site's processes (Nominatim and Census 1.1 s and 1 s, Gmail and PayPal 0.5 s), so a bulk run can't get us banned; `PaceTests` checks each outside call is paced. Google's Geocoding API was considered again on 2026-12-09 and not used: its terms limit keeping its coordinates and using them with non-Google maps, and our drive times run on OpenStreetMap roads. The Census Bureau finds 58 of 61 but still rejects our server. Officers placing the rest by hand is simpler.
- **The Members tab (ux-review 2026-12-09):** the list comes first, with "6 members nearby" above it; the interest filter and the "Only members in Arizona now" switch sit behind a **Narrow by interest** button. A member with no address, or one not yet on the map, sees only the message about it and its button, since no list, filter or "others see you here" applies to them.
- **Credit:** the Members tab says "Drive times use map data from OpenStreetMap contributors", as OpenStreetMap's license requires.
- **Where it applies:** `server/club/geo.py`; `nearby` and `finder` in `server/club/member_views.py`; `geocode_members`; `DriveTimeTests`.

## D14. Changes take effect when the member makes them

- **Status:** decided (dsnyder, 2026-12-09), for all three apps. Implemented on My Profile in the Members app.
- **Principle:** a change applies as soon as the person makes it, with no extra step to "save" it. One action makes one change: tapping **Done** on a card saves that card, tapping a pill or a switch applies it, and leaving a text box saves what was typed in it. A change is never lost because the person went to another tab, closed the app or didn't scroll down.
- **Why:** a member tapped **Done** after changing their address, reasonably took it as saved, and went to the Members tab. The change only took effect with a second **Save changes** button at the bottom of a long page, which they never saw on a phone, so it was silently lost. Our members expect a change to stick when they make it, and many won't scroll to look for a second button.
- **Ask first only when it's risky:** a change that is hard to undo or affects someone else asks for confirmation first, in plain words that say what will happen, such as ending a member's role ("Their access ends straight away"), deleting a record, removing an address or refunding a payment. Everyday changes to one's own details, choices and settings never ask.
- **Changing your own email address** is the one everyday change that waits (2026-12-09). A typo would send every later sign-in code to nowhere, so the new address takes effect only when the member types the 6-digit code sent to it, right on the contact card. Until then the old address keeps working, and once it changes the old address gets a notice. The confirming code can never sign anyone in (`SIGN_IN_KINDS`), because whoever owns a mistyped address receives it. The member's other changes on the card save straight away. Where: `profile_save`, `email_confirm` and `email_cancel` in `server/club/member_views.py`, `EmailChangeTests`.
- **Rules for screens:**
  - No page-level **Save** button that gathers changes from several cards. Each card or field saves itself.
  - An open form for one task (logging a welcome call, recording a payment) may end with one **Save** next to **Cancel**, because that tap is the action. Keep the button with the form, never far below it. An officer changing a member's record uses the same cards as the member's own Profile instead (D24).
  - Say it worked, where it happened: a short "Saved." message, or the change visibly in place. If it didn't work, say why on that card, keep what the person typed, and leave the card open to fix.
  - Leaving a screen with a form still open finishes it as if **Done** were tapped. If it can't be saved (a required field is empty), keep it open and say it isn't saved yet.
  - Quick runs of taps may be gathered into one save after a moment, but must be saved before the person leaves the screen or the app.
  - A save never redraws a card the person is still typing in.
- **Where it applies:** `saveProfile`, `saveSoon`, `saveNow` and `leaveProfile` in `members/index.html`, and `openMember` and `sheetGuard` in `sc/index.html`; checked by `tools/qa_profile_autosave.py` and the `ux-review` skill. Follow it for every new screen in the Members, SC and Communications apps.

## D15. Loading the membership spreadsheet

- **Status:** decided (dsnyder, 2026-12-09) and implemented; the first real load waits for production.
- **Decision:** `manage.py import_roster SHEET` loads John's membership workbook. It only shows what it would do until run with `--apply`, and it can be run again with each newer copy of the sheet:
  - The roster is everyone on the year tabs from 2026 on. Earlier tabs give the first year someone appears ("member since") and, for anyone unpaid this year, the last year they paid.
  - Dues for 2026 or earlier are calendar-year dues: the term ends December 31. Dues on a 2027 tab or later run twelve months from the day received (the transition clause in the SC proposal).
  - **The first renewal of an imported calendar-year term starts the day the member pays**, early or in the grace period, and that day becomes their anniversary (`rules.calendar_term`). Renew and Profile say so. Every renewal after that keeps the date, as for anyone else.
  - **Everyone on the sheet counts as already welcomed (owner, 2026-12-09):** the welcome call (A6) is only for people who join in the app. The import records each of them as approved, dated their first dues on the roster tabs or January 1 of their first year on any tab, whichever is earlier. Someone who joined in the app and is still waiting for their call is left waiting.
  - "Perpetual" or "Lifetime" in the tab's SC column makes a lifetime member. The SC column never assigns roles: officers do that in the SC app (D7).
  - People are matched by email, the "Update Email" column, or the name imported last time. Nobody is deleted, a term is only extended and lifetime is never removed.
  - Name, email, phone and Arizona address follow the sheet until the member changes them in the app. `Person.sheet_row` keeps what the sheet said last time; a field that differs from it was changed in the app and is kept, and the report says so.
  - One payment per person and tab (`Payment.source`, such as `sheet:2026`), corrected if the sheet changes. A payment with no date isn't recorded.
  - Anything unclear goes in the report to check with John, not guessed: no email, no payment on any tab, no payment date, odd payment methods or amounts, and 2026 rows paid before the fourth quarter of 2025 (some match the 2025 tab exactly and may be carried over, unpaid).
- **Why:** the SC proposal promises that current members are loaded for them, with no signup form, and that anniversaries come from the date each member paid. John's sheet changes between now and launch, so loading it must be repeatable without undoing what members have since done in the app.
- **Privacy (revised 2026-12-09):** real members are loaded into the test site early, under the same protections as the live app, so the SC finds problems before members are invited. The owner's reasoning: the data is no more at risk there than it will be in production, and testing with it now finds problems sooner. The SC proposal says so. The safeguards:
  - The test site runs the same code: sign-in, who-sees-what rules and the audit log.
  - Made-up test accounts are removed before loading, and roles go only to the people who will hold them in production.
  - `MAIL_ONLY_TO` lists the testers; mail to anyone else is held, never sent, and SC sign-in links to non-testers are refused (`mail.allowed`). `name+tag@` counts as `name@`, so testers can make extra accounts.
  - `import_roster` refuses the test site unless `MAIL_ONLY_TO` is set and `--allow-test-site` is given. Spreadsheets are git-ignored, and each `--apply` adds a "roster-import" entry to the audit log.
  - New features are still built and checked with made-up members on the developer's computer. QA on the test site reads counts and statuses, never members' details.
- **Moving to production (owner, 2026-12-09):** names, contact details, interests and sharing choices from the test site are kept; everything about dues is not. Production gets each real member's name, nickname, email, phone, addresses, interests and sharing choices from the test site, then its terms and payments only from John and Paul's latest sheet. Check-ins, payments, renewals, roles and `+tag` test accounts made during testing are left behind, so testers may try the door, cash and checks, and renewing freely. The owner picks interests by hand for a few members to make the demo realistic; before cutover they ask each of them, and clear any picks a member doesn't want carried over. The copy tool isn't built yet (`ops/README.md`, production step).
- **Where it applies:** `server/club/roster.py`, `server/club/management/commands/import_roster.py`, `rules.calendar_term` and `renewal_term`, `membership.calendar` in `members/index.html`, `RosterImportTests`.

## D16. Sending the monthly newsletter

- **Status:** decided (dsnyder with John, 2026-12-09) and implemented.
- **Decision:** the newsletter editor uploads each month's PDF on the SC app's **Newsletter** tab, which only the Newsletter editor role sees (not officers, not admin). The app emails every paid-up member a link to it on the 14th at 9:00 am Arizona time (`NEWSLETTER_DAY`, `NEWSLETTER_HOUR`).
  - **Who gets it:** current, renewal due, in the 60-day grace period, lifetime, and new members awaiting their welcome call. Not lapsed members. There's no opt-out: the newsletter is the club's main way of keeping members up to date.
  - **A link, not an attachment:** a 5 to 10 MB PDF attached to every email is heavy and may bounce. Each email has a "Read the January newsletter" button. The PDF's name has a random part, so an issue can't be found before it's sent; Nginx serves it at `/newsletters/`, marked noindex.
  - **The editor's screen:** this month's issue first (upload by the date to go out then). Next month's card appears only once this month's is uploaded or sent, so a PDF can't land in the wrong month (ux-review 2026-12-09). A late issue says so: "This issue is late. Upload it now, and it goes to 58 members on ..." After upload: the file's own name (so the editor can check it's the right one), when it goes and to how many members ("Going out within 15 minutes" once it's due), Open the PDF, Email me a test copy, Replace the PDF (the old link stops working), Send it now (asks first, goes within 15 minutes) and Remove it (asks first). Below, the last 12 sent issues with counts.
  - **Late:** an issue uploaded after its day goes out the next morning at 9, so the editor has the evening to fix a wrong file. An issue still waiting from an earlier month (uploaded late on the 31st) stays on the editor's screen until it goes; a month that's over can't be started late.
  - **Corrections keep the link (owner, 2026-12-09):** replacing a PDF, before or after sending, keeps the same link, so everyone who opens the email gets the latest copy. The three most recent sent issues have "Replace with a corrected copy"; a fix isn't emailed again, and the audit log notes it. Nginx sends the PDFs with `Cache-Control: no-cache`. Once an issue is going out, it can be replaced but not removed.
  - **The club's email down:** three failures in a row (six after some copies went through) mean Gmail itself is down, since Gmail accepts mail to addresses that don't exist (those bounce later to the club's inbox). The send stops without marking anyone, the editor's screen says "Not sent yet. The club's email isn't working", and the next run of the timer tries again.
  - **Reminders:** if nothing is uploaded, the editor is emailed on the 11th and 12th at 9 (`NEWSLETTER_REMIND_DAYS`; the last says the officers are being told), the officers on the 12th, and both on the 14th that it didn't go out. Every email ends with a next step: the editor's a button to the Newsletter tab; the officers' a suggestion to call or text, and how to give the editor role to someone else. If no one holds the editor role, the officers are told from the first reminder. Reminders run only from `NEWSLETTER_START` (such as `2027-01`), set on production only, so the test site and staging never nag the real editor.
  - **Sending:** `manage.py newsletter_tick` on a systemd timer every 15 minutes. Each member's copy is recorded (`NewsletterSend`), so a send interrupted part-way never emails anyone twice. Calls to Gmail are paced (`util.pace`). On the test site, members who aren't testers have their copy held, never sent, as for all mail (D15). If any copy can't be delivered, the officers get the names and email addresses to check; the editor's screen shows only the count.
  - **The member's email:** "The January issue of the club newsletter is here", an "Open the newsletter" button, the `NEXT_MEETING` line when set, and "It opens as a PDF on your phone or computer."
- **Why:** John and the owner want the editor to stop sending from his own Gmail, with the club's list always current. This is "telling people about the club", which belongs to the Communications app (D3), but that app is live only from late February; sending must work from January. The public archive of past issues stays a Communications job and can use these uploads.
- **The public archive (Communications app):** an issue is listed once its send time has passed, never before; the emailed link doesn't depend on the archive. Issues stay public, as on GoDaddy today, until the SC decides otherwise (owner, 2026-12-09). The SC will discuss another club's approach: the public sees part of the current issue (summaries of club news and activities) and the archive is for signed-in members only. That would need a public excerpt for each issue (a short summary Jim writes, or a separate PDF) alongside the full one. Also open: letting Jim replace a sent issue to fix a typo without emailing it again (recorded in the audit log), loading the old GoDaddy issues as sent but never emailed, and making each cover image from the PDF's first page at upload.
- **Later:** a newsletter-only list for non-members, if the SC approves: its own table (email, and a first name at most), a confirmation email, and a one-tap unsubscribe link in each issue that deletes the row.
- **Where it applies:** `server/club/newsletter.py`, the `newsletter_*` views in `server/club/sc_views.py`, `newsletter_tick`, `ops/templates/newsletter.*` and the `/newsletters/` and upload locations in `ops/templates/nginx-https.conf`, the Newsletter tab in `sc/index.html`, `NewsletterTests`.

## D17. Welcome calls and approval (A6)

- **Status:** decided (dsnyder, 2026-12-08 and 2026-12-09) and built; switched on by config once members pass amendment A6 in the February ballot. The owner now favours replacing A6 with the informal welcome of D19 (2026-12-12), pending John and the SC. On the test site it's on, with a note saying it shows how it will work "if members pass" A6 (the note is shown only on the test site).
- **Decision:** someone who joins in the app pays, then waits for a friendly call from a welcome caller or officer. Their 12 months start the day they're approved, not the day they paid.
  - The Welcome tab lists everyone waiting, oldest first, with their interests, phone, email and any earlier calls. Each card has one main button, **Log a call**.
  - The call panel asks how it went (talked, left a message, no answer; nothing picked at first, so a voicemail is never saved as a talk) with optional notes. After "Talked with them" the same panel offers **Approve them now**, on by default, and says when their year will run.
  - **Approve without a call** is a small link inside the call panel, for someone already welcomed in person; its confirmation says so (ux-review 2026-12-09). It used to be a full-size button on every card, which made skipping the call look as normal as making it.
  - **No one logs their own welcome call or approves themselves (2026-12-09).** The server refuses it, and their own card says another caller will call them (`OwnWelcomeCallTests`).
  - Approval emails the new member, and the audit log records who approved them.
- **Members from John's sheet count as already welcomed (owner, 2026-12-09).** Only people who join in the app get the call (D15).
- **Why:** the welcome call is how the club meets new people before they see other members' names (D13), so it should be the easy, obvious path, and the shortcut should be visible but deliberate.
- **Where it applies:** `rules.apply_join_payment`, `rules.approve` and `rules.a6_on`; `candidates`, `log_call` and `approve` in `server/club/sc_views.py`; the Welcome tab and call panel in `sc/index.html`; `tools/qa_sc_review.py`.

## D18. Each screen leads with what its person came to do

- **Status:** decided through the ux-reviews of 2026-12-09 (owner asked for all findings fixed), across the Members and SC apps.
- **Principle:** the thing the person came for, or anything they must fix, comes first. Anything they can't act on goes below it or goes away. The `ux-review` skill checks this on every screen and persona.
- **Members app:**
  - Renew puts the price, the auto-renew switch and the button right under the member's status; the photo and the list of benefits come after. A member whose bank payment is still clearing sees that message first and no sales pitch.
  - "Renewal due in 22 days", never "Renews in", because nothing renews by itself yet: auto-renew records the choice but isn't built (D11). Once it is, "Renews in" can return for members with it on. A lapsed member's date row reads "Ended", one in grace "Was due".
  - My Card has a Renew button when renewal is due, in grace or lapsed.
  - Join has a "Ready to join? Start here" button under its opening lines, for someone who has already decided, as well as Continue at the end.
  - A short message (toast) belongs to the screen it was shown on and clears when the member moves to another tab.
  - On the test site, the "Proof of concept" card on Profile says the members are real and only testers get email; with sample data, that the names are made up.
- **SC app:**
  - The Roles card in Settings starts with "Give someone a role", then lists each role holder once with all their roles; End role is on the person's record (D7).
  - A member's record shows the status once, as the badge, and a row with the date that matters for it (Renewal date, Member through, Ended, Paid).
  - At the door, a member who is due but still current gets **Next person** as the main button and Renew as the second; members in grace or lapsed get **Renew now** first.
  - "Member through" can't be set for someone waiting for their welcome call; the edit form says the call starts their year.
- **Where it applies:** `members/index.html`, `sc/index.html`; checked by the `ux-review` and `qa-test` skills, `tools/qa_sc_review.py` and `tools/qa_profile_autosave.py`.

## D19. Names unlock after a welcome call or the first meeting check-in (proposed)

- **Status:** proposed (dsnyder, 2026-12-12), after John's markup of the bylaw draft. Not built. It waits until the owner has agreed it with John and the SC.
- **Proposal:**
  - Drop or defer amendment A6. A new member is a full member from the day they pay: the vote, the door, the newsletter and their 12 months all start then (`rules.apply_join_payment` with A6 off).
  - The welcome call stays, as informal club practice rather than a bylaw. The SC app keeps the Welcome tab and "Talked with them" (D17).
  - Other members' names (the named finder, and any email or phone they share) stay hidden until the new member has been welcomed. Until then they see what candidates see now: counts and drive times, no names (D13).
  - "Welcomed" is set by whichever comes first: a welcome call logged as "Talked with them", or the member's first check-in at a meeting. Owner: "At that moment, we'll know that an SC member has locked eyes on them."
  - Nothing unlocks after a set number of days (owner, 2026-12-12). A member who can't get to a meeting waits for a call, which gives the welcome caller a reason to make it.
- **Why:** John found A6 too complex for a club that has never needed it, and asked who would train callers and make the calls. The owner agrees the formal stage can go, but wants each new member welcomed personally, and the member directory protected, before they see other members' names. Seeing names is a privacy rule, so it belongs in the privacy rules of the SC proposal, not in the bylaws.
- **How it would be built:** a separate `welcomed` flag on the member, apart from `awaiting_welcome` and the term dates, set by `log_call` and by the first door check-in. The member finder checks `welcomed` instead of candidate status. Members from the spreadsheet count as welcomed (D15). Tests for both unlock paths, and that only a call or check-in recorded by someone else counts (D6, D17).

## D20. Tablets keep the single column for now

- **Status:** decided (dsnyder, 2026-12-08), until the SC has given feedback on the proof of concept.
- **Decision:** both apps keep the single column, at most 600px wide, on tablets in both orientations. No wider columns, side navigation or two-pane landscape layouts without the owner asking.
- **If the SC asks for more:** the Members app stays one column, perhaps slightly wider with larger type on tablets. The SC app's Door tab (and perhaps Members and Welcome) could go two-pane in landscape after launch. That changes the single-column rule in `CLAUDE.md`, so record it here first.

## D21. Audit log of member-data access, and least privilege

- **Status:** required, because the SC proposal promises it. The log and its hash-chain check are built in the proof of concept, and officers read it in SC Settings; the production database permissions are still to do (`ops/README.md`, Before production).
- **The audit log:**
  - Record every view of member information, by anyone in any role: who, what record or list, when, and from where: approximate location (city and region, derived from the IP address and stored at the time of access, since geolocation data changes), the IP address itself, app, device or browser, and the passkey or sign-in session used. Officers see the location first; the IP is there for incidents.
  - Append-only. The app's database user gets INSERT and SELECT on the audit table, never UPDATE or DELETE.
  - Hash-chain each entry to the previous one, so any later tampering is detectable. Copy the log off the droplet nightly with the backups.
  - Give officers a simple quarterly review screen in the SC app. The log records from the Members app's first day; the first review is due about three months after launch.
  - **Filters (dsnyder, 2026-12-13):** SC Settings has one **Open the audit log** button. The log opens on **Changes**, with a **Filters** button that works like the Members tab's (one choice or none, and tapping the picked one again shows everything): **Changes**, **Views**, **Check-ins** and **Role changes**. Changes is everything that isn't a view or a check-in, so a new kind of entry is never hidden. Filtering happens on the server, so "the latest 100" means the latest 100 of that kind. Each entry reads as a sentence ("Linda Park opened Robert Hennessey's record"). Where: `audit_log`, `AUDIT_VIEWS`, `AUDIT_CHECKINS` and `_audit_text` in `server/club/sc_views.py`; `loadAudit` in `sc/index.html`. Add a new viewing action to `AUDIT_VIEWS`.
- **Least privilege by role:** greeter (names and status only), welcome caller, Treasurer, Secretary and so on. Full records only for roles that need them. Remove access the day a term ends.

## D22. Wallet passes for the club card

- **Status:** Google Wallet planned, Apple Wallet on hold (2026-12-04).
- The My Card wallet card shows only on Android (2026-12-12). iPhones get the Home Screen tip; computers get neither.
- Google Wallet: a Generic pass saved through a signed "Save to Google Wallet" JWT link. Needs a free Google Wallet API issuer account, a service account, and Google's approval for publishing access. Update the pass object through the API when membership status changes.
- Apple Wallet: **on hold** (2026-12-04) for cost reasons; the $99/yr Apple Developer fee isn't justified yet. iPhone users get an "Add to Home Screen" tip on My Card instead. If it's revived: a `.pkpass` signed with a Pass Type ID certificate (Apple Developer Program, $99/yr), served as `application/vnd.apple.pkpass`. Implement the pass web service and push updates over APNs so the status refreshes after renewal.
- The barcode holds the same opaque card token as the in-app QR. Keep it stable per member and revocable, because wallets cache it.
- Use Google's official "Add to Google Wallet" badge.
- Wake lock (`navigator.wakeLock`) keeps the screen on while My Card is open. Web apps cannot set brightness; the wallet apps do.

## D23. Panels are whole cards

- **Status:** decided (dsnyder, 2026-12-13) and implemented in both apps.
- **Decision:** a panel that opens over a screen (a member's record, Give a role, Record cash or check, the PayPal sheet, confirmations) is a card with all four corners rounded and every edge on screen: 12px from the phone's edges, centred on a tablet or computer, at most 560px wide. Long content scrolls inside the card. No grab handle, since nothing is dragged.
- **Why:** the earlier bottom sheet ran off the bottom of the screen with an open edge. The owner read it as cut off, on phone and computer, and members would too. A whole card matches every other card in the apps.
- **Where it applies:** `.scrim` and `.sheet` in `members/index.html` and `sc/index.html` (keep the two the same).

## D24. An officer changes a member's record the way the member does

- **Status:** decided (dsnyder, 2026-12-13) and implemented in the SC app.
- **Decision:** a member's record in the SC app is laid out like that member's Profile tab in the Members app, card for card, with no separate edit screen. **Contact info** and **Membership** have **Edit**, then **Done** or **Cancel**. Each address has **Edit address**, and there are **Remove second address** (asked inline) and **Add a second / snowbird address** (with the season choice). Interests save silently a moment after they're tapped. The feedback matches Profile: "Saved." for contact, "Address saved." for an address, nothing for interests. The officer-only parts are a Membership card (member since, member through, with Edit) and the **Lifetime** switch. Changing the email address, Member through, or Lifetime asks first. The renewal and cash or check buttons sit right under the name, since an officer opening someone who is due usually came for that; Roles and Close are at the bottom. Closing the panel with a card open finishes it as if Done were tapped; if it can't be saved, or asks a question, the panel stays open. Someone viewing their own record sees the same cards without Edit.
- **Why:** the owner (2026-12-13): the same action by a different person should feel identical in both apps. The earlier "Edit details and status" screen was a long form with its own save behavior and a "Saved." popup on every tap, unlike Profile.
- **Audit:** each Done, address, interest change or switch is one `member-edit` entry, listing only what really changed (`person_edit` compares like with like). Saving returns the whole record, so the panel redraws without opening the record again, which would add a `member-view` entry.
- **Keep in step:** the address helpers (`addrText`, `primaryTag`, `seasonTag`, `seasonOptions`) are copied in `members/index.html` and `sc/index.html`. A change to the Profile cards needs the same change in `openMember`, and the `qa-test` skill compares the two.
- **Where it applies:** `openMember` in `sc/index.html`; `person` and `person_edit` (`_record`) in `server/club/sc_views.py`; `OfficerEditTests`.

## D25. Households: the leader adds their family

- **Status:** decided and built (dsnyder, 2026-12-13); on the test site for the owner to try.
- **Decision:** one membership covers a member's spouse, partner or family at home, with one vote. Each person in a household still has their own record: name, email (to sign in), optional phone, interests, a club card and a Profile, and they appear on the Members tab under their own name. Anyone at the same address may instead join and pay on their own, with their own vote.
- **How someone joins a household:** only the household leader adds them, from a **Your household** card on their Profile in the Members app (name and email, phone optional). The new person gets an email to sign in. The leader can remove someone, and that person is told by email; their record stays, so they can join on their own later. Officers see households in the SC app and can make another person the leader (when a leader moves or dies).
- **The joiner is never told who lives where.** The Join page never matches addresses and never says a member already lives at an address, because that would let anyone check whether a member lives at any address. It only says: "Someone at home is already a member? Ask them to add you from their Profile. There are no extra dues." A self-request flow (a joiner asks a member, who accepts on Profile) was discussed and left for later; if built, it must answer the same way whether or not the email is a member's, and it needs the leader's OK, never just a notice, or anyone could claim free membership.
- **Officers catch mix-ups:** the SC app's welcome call list flags a new member who shares a home address with an existing member ("Same home address as ..."), visible only to officers. The welcome caller can ask whether they meant to join that household; if so, an officer moves them in and refunds their dues.
- **Membership and votes:** a household member's membership follows the leader's: no dues, renewal and reminders go to the leader only. The vote is worked out, not stored: a person votes if they are a dues-paying or Lifetime member in good standing, and not a household member or an Industry member (the bylaws give Industry members no vote). A stored flag could drift; add a column only if the SC wants manual exceptions.
- **Bylaws:** the bylaws have no household class (Participating members apply "including the proper dues" and carry "a single vote"; the newsletter goes to Participating and Industry members). Nothing in them forbids household membership, so it needs no bylaw change (owner, 2026-12-13). The general rule: every design decision must stay within the bylaws, but only changes the bylaws actually conflict with go to a ballot, such as anniversary terms (the bylaws in force say calendar year). Codifying less keeps the club free to adjust details without a membership vote.
- **One inbox, two people** (owner, 2026-12-13): a household member may use the leader's email address. They have no address of their own on file (`Person.email` is empty; mail goes to `Person.inbox`). An email address still belongs to exactly one membership, so Join, PayPal, the door, the spreadsheet import and the tools find the leader, and two independent memberships on one address are not supported ("lots of things on the internet are broken" for people who share one in 2027). A code or link the person asked for proves only that they read the inbox, which both do, so the app asks "Who's using the app?" before signing anyone in (`auth_views._signed_in_from_inbox`, `pick`, 10 minutes); an officer's link names its person and signs them straight in. The newsletter goes once to the shared inbox. Fingerprint or face is stored under the person's name, so a shared tablet tells them apart. A sharer can get their own address from Profile (confirmed by code, like any change). Officers can't take a sharer out of a household, or make them its leader, until they have their own address, or they couldn't sign in. The spreadsheet import makes a second person with the same email on the same tab a household member who shares it, and reports any dues they paid of their own.
- **Details settled while building:** a household has up to 6 people besides the leader. A leader can add people while their membership is current, due soon, in grace or awaiting the welcome call; a lapsed leader renews first. The new person gets the leader's addresses and map point, and a 7-day sign-in code and link. An email already on file is refused ("Ask a club officer"), so a leader can't pull an existing member in. A Lifetime leader's family are current members, never Lifetime themselves (Lifetime is granted to one person), and an officer can't move Lifetime to a new leader (the SC decides that). At the door, a household member is never offered a renewal. Cash or check is refused on a household member's record, to go on the leader's. When an officer takes someone out of a household, no email goes out (the officer tells them); when the leader does, the person is emailed.
- **Where it applies:** `Person.household_of`, `rules.leader`, `rules.status`, `rules.summary` and `rules.votes`; `member_views.household_add`, `household_remove` and `household_json`; `sc_views.person_household`, `_household` and `_same_home`; renewal reminders skip household members (`reminders.send_due`); the Members app's `renderHousehold` and `renderHouseholdStatus`; the SC record's Household card (`house` in `openMember`); the welcome list flag; tests in `HouseholdTests`.
