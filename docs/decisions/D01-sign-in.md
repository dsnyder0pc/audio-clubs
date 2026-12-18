# D1. Sign-in: the email carries a 6-digit code, and the code is the main way in

- **Status:** decided (dsnyder, 2026-12-05) and built.

## What holds

- **No passwords.** Every sign-in email carries a **6-digit code**, typed into the app the member is already using (the main way in), and a **link** as a shortcut, tap-to-confirm (CLAUDE.md, "Sign-in").
- **Code rules:** single use, and one email's code and link are a single pass: using either uses both. A code expires with its link (30 minutes self-requested, 7 days when an officer sends it), allows 5 wrong tries, is tied to the address and request that issued it, and is stored only as an HMAC. Requests are rate-limited (D4).
- **I already have a code:** a code that arrived without asking (the welcome email, an officer's email) is typed in there, which doesn't send a new code and so doesn't cancel the one in hand.
- **The sign-in screen mentions the spam or junk folder.**
- **Fingerprint or face** is offered after the first sign-in, only where the device has a reader or face unlock, and never required: email codes always work as a complete way in. Officers sign in the same ways as members; fingerprint or face is simply the most convenient (owner, 2026-12-15).
- **Long sessions** (owner, 2026-12-16): a member stays signed in on each device until 244 days (about 8 months) pass without using the app. Every use, even just opening it, starts the count again, so someone who uses the app now and then is never signed out, and a snowbird away all summer comes back still signed in.
- **Sign out everywhere else** (owner, 2026-12-18): Profile's Signing in card ends every session but the one in hand, for a library or a friend's computer left signed in. It's separate from removing fingerprint or face from a device, which doesn't sign that device out (and says so). Each member has a `session_epoch`; the button adds one, and a session made under an older number stops working.
- **One place for your own sign-ins** (owner, 2026-12-18): signing out other devices and fingerprint or face are managed only on the Members app's Profile, since they're about the member (D3). The apps share one sign-in, so this covers all of them. Every other app, the SC app now and the Communications app later, keeps just Sign out and a sentence pointing to Profile, rather than a copy of these controls.

## Why

- **The code is required, not optional (iPhone):** a web app on the iPhone Home Screen keeps its storage separate from Safari. A link tapped in Mail opens Safari, so the member is signed in there while the Home Screen app stays signed out, and they give up. A typed code avoids it.
- **The code also handles** reading email on one device and signing in on another, and email scanners that open links before the member does.
- **Single use** (dsnyder, 2026-12-08): a forwarded or screenshotted email can't be reused. Members with several devices ask for a code on each.
- **Fingerprint or face is optional:** on Android, passkeys sync through the member's Google account, and some members won't want that.

## Not chosen

- **Passwords:** members who forget them reset by email anyway, so email stays the real key. Passwords would add reuse risk, password storage and lockout calls, with no security gain.
- **Codes usable three times** (for a laptop, tablet and phone): turned down for the reason above.
- **A help phone number in sign-in emails:** the club has never had a support number and isn't staffed to offer one (owner, 2026-12-16). Members who are stuck ask an officer.

## Open

- **Testing measure (March to April 2027):** the testers include typical members, not only builders. Track the share who sign in without help; if a noticeable share needs a phone call, revisit this design before cutover.

## Where it applies

`server/club/auth_views.py`; the sign-in screen in `members/js/signin.js`; `SESSION_COOKIE_AGE` and `SESSION_SAVE_EVERY_REQUEST` in `server/azav/settings.py`; `SignInTests` (including `test_staying_signed_in_counts_from_the_last_use`), `PasskeyListTests` and `WelcomeCodeTests` in `server/club/tests/test_signin.py`, and `AbuseLimitTests` in `test_security.py`.
