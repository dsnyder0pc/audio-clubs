# Design decisions

This file records design decisions for the AZAVClub apps, for any human or AI agent working in this repo. Each entry gives its status, who decided it and when, the reason, and where it applies in the code. `CLAUDE.md` holds the broader project context: audience, prototype layout, style rules and the planned production stack.

## D1. Sign-in: the email carries a 6-digit code, and the code is the main way in

- **Status:** decided, and **implemented in the proof of concept** (Dec 2026, `server/club/auth_views.py` and the `#signin` screen of `members/index.html`). Codes are single use, expire with their link (30 minutes self-requested, 7 days officer-issued), allow 5 wrong tries, and are stored only as an HMAC. The sign-in screen mentions the spam folder. Still to do before launch: sessions last 90 days (`SESSION_COOKIE_AGE`), not the one year decided below, and the emails don't yet carry the club's help phone number.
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

- **Status:** decided (dsnyder, 2026-12-05). This reflects the existing direction in `CLAUDE.md` ("Planned production stack").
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
  - **Output:** pages insert anything a person typed with `textContent` or the `esc()` helper, never as markup. A Content-Security-Policy (`ops/templates/nginx-https.conf`) allows scripts only from our own site, and the QR library is vendored in `vendor/`, not loaded from a CDN.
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
- **Decision:** anyone holding an SC role can check themselves in to a meeting with one tap, from the Door tab or from Settings. "We trust them." Since D7, every SC role can also check others in, so this matters most for anyone whose role is outside the SC.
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
- **Officers edit member records in the Members tab.** Tapping a member opens their record; officers see their addresses and roles there, and can correct name, nickname, email, phone, addresses, member since, member through and lifetime, and give or end roles. The Roles card in Settings stays as an overview. Officers can't edit their own record there: their details are in the Members app, and another officer changes their status or roles. Every edit is logged as `member-edit`, with the fields changed and, for name and status, the old and new values (`person_edit`, `OfficerEditTests`).
- **Officers watch the audit log.** A Settings card shows the four officers "Role changes" (who gave or ended which role for whom, and when) and the full log. Reading it is itself logged. The officers today are John, Paul and David; if one of them sees something odd there, they deal with it. That is the safeguard, rather than requiring two officers to approve.
- **Why:** roles open other people's records, so handing them out belongs with the elected officers. Four people means someone is always available at a meeting or during the January handover.
- **Where it applies:** `CAN["roles"]` and `OFFICERS` in `server/club/util.py`; `roles`, `role_grant` and `role_end` in `server/club/sc_views.py` (`/api/sc/roles`, `/api/sc/role/grant`, `/api/sc/role/end`); the Roles card in `sc/index.html`; `RoleAssignmentTests`. The Vice President role was added for this (migration `0002`) and sees every SC screen, like the President.
