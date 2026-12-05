# Design decisions

This file records design decisions for the AZAVClub apps, for any human or AI agent working in this repo. Each entry gives its status, who decided it and when, the reason, and where it applies in the code. `CLAUDE.md` holds the broader project context: audience, prototype layout, style rules and the planned production stack.

## D1. Sign-in: the email carries a 6-digit code, and the code is the main way in

- **Status:** decided, **NOT IMPLEMENTED.** On purpose, the prototype (`index.html`) still shows link-only sign-in on the `#link` and `#signin` screens. Don't change the prototype for this unless the owner asks. Build the code flow from the start when real sign-in is built for the Members app (planned for December 2026).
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
