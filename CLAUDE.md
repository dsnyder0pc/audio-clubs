# AZAVClub Members App

A members web app for the Arizona Audio/Video Club (AZAVClub). Members use it to join, renew dues and keep their profile current. It currently exists as a clickable front-end prototype (`index.html`). The next phase is a real backend (see "Planned production stack").

## Who it's for

Most members are older men, many with less-than-perfect eyesight, and many split the year between Arizona and a summer home ("snowbirds"). Readability and calm, predictable behavior come before density or cleverness.

- **Never shrink fonts to make something fit.** Rework the layout instead (move it, wrap it, or remove it).
- Nothing should jump or move unexpectedly. If something must scroll, scroll it deliberately and gently, and respect `prefers-reduced-motion`.
- Use plain, friendly language. Say "fingerprint or face", not "passkey" or "WebAuthn".

## Current state: the prototype

- A single file, `index.html`, written in vanilla HTML, CSS and JS. There's no build step; open it in a browser.
- Hash routing: `#join`, `#renew`, `#profile`, plus the sign-in screens `#link`, `#passkey`, `#signin` and `#officer`. `#renew`, `#profile` and `#officer` require sign-in. The prototype's fake `auth` state redirects to `#signin` when signed out.
- The sample data is realistic but fictional. The signed-in member is "Robert (Bob) Hennessey" with a Peoria, AZ winter address and a summer address elsewhere. The officer roster and link log are made up.
- PayPal and the phone's fingerprint prompt are prototype stand-ins, shown as bottom sheets and clearly labelled as prototypes.
- The **Prototype tour** card at the bottom of My Profile jumps to each sign-in screen.
- A copy is published as a private claude.ai artifact that the owner shares with two club members for review. Republish only `index.html` unless the assets change.

### Layout rules
- Mobile-first, single column only.
- On wide screens, the app sits in a centered, framed column at most 600px wide. From 640px up, the frame has a fixed height, `main` is the scroller and the tab bar sits at the bottom of the frame. On phones the window scrolls and the tab bar is `position: fixed`.
- A 68px bottom tab bar with three tabs (Join Club, Renew, My Profile). Each tab has an icon and a 14px bold label.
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
- The display preference (`auto`, `dim` or `light`) is stored in localStorage under `azav-display`. `auto` follows the phone or viewer setting.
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
- **Officer-issued magic links:** the Secretary, Treasurer or other designated officers send a member a single-use link to renew or join.
  - Delivery is by email, or as a code to scan in person at a meeting.
  - Officer links expire after 7 days. Self-requested links expire after 30 minutes.
  - Links are tap-to-confirm, so email security scanners that "click" links don't use them up.
- **Fingerprint or face (passkeys / WebAuthn):** offered after the first link sign-in, and used for everyday sign-in.
  - Officers must use passkeys.
  - Use the `py_webauthn` library. Never write custom crypto.
- **Email-link fallback:** for a new phone, or for members who haven't set up fingerprint or face.
- **Passkey domain:** set the WebAuthn RP ID to the registrable domain `azavclub.com`, even if the app runs on a subdomain. Changing it later invalidates every member's passkey. Decide it before anyone enrolls.
- Open question: household memberships, where two members share one email.

## Planned production stack

- **Server:** a DigitalOcean droplet running Nginx, uWSGI (Python) and MariaDB, matching the owner's existing "blog" server. Certificates from Certbot.
- **Framework:** leaning toward Django for its migrations, sessions, CSRF protection and admin. Flask is acceptable if it matches the owner's existing stack. Not yet decided.
- **DNS:** a subdomain of azavclub.com. The domain is registered at GoDaddy, and the subdomain is either delegated to DigitalOcean DNS with NS records or pointed at the droplet with a single A record.
- **Hardening:**
  - SSH keys only, `ufw`, unattended upgrades.
  - MariaDB listens on localhost only, and uWSGI talks to Nginx over a unix socket.
  - The app runs under its own systemd service and user.
  - Nginx rate-limits the "email me a link" endpoint.
  - Encrypted nightly `mysqldump` backups stored off the droplet, with regular restore tests.
- **Staging:** a second site on the same droplet with its own database, the PayPal sandbox and a test mailbox. Use it before any real member data goes in.
- **Payments: the club's existing PayPal Business account.**
  - A REST app with separate sandbox and live credentials.
  - A yearly subscription plan ($45) for auto-renew, which is on by default with an honest opt-out. A one-time payment for members who opt out.
  - Webhooks, with their signatures verified, update memberships.
  - Store only PayPal's IDs, never card data.
  - The club owns the credentials. Add developers as limited-role users instead of sharing the main login.
- **Email: the club's Gmail account through the Gmail API** (HTTPS, `gmail.send` scope only). DigitalOcean blocks SMTP ports.
  - Publish the Google Cloud app as "In production"; tokens for apps left in "Testing" expire every 7 days.
  - A Gmail password change revokes the token. The officer screen should show a clear "Club email is disconnected" state.
  - Put sending behind one small interface, so switching to Postmark or SES is only a config change.

## Repository rules

This repository is intended to be **public**.
- **Code only.** Secrets, site config (real Nginx and uWSGI files, env files) and site assets live outside the repo: on the server under `/etc/azavclub/`, or in a separate private repo.
- `assets/` is git-ignored. Copy it between machines by hand. It contains:
  - the club logo and its original source file
  - the owner's AXPONA 2026 photos
  - `home-cinema-placeholder.webp`, a frame from a commercial film. **It must never be published.** Replace it with a real member's home cinema photo.
- Never commit real member data. Sample data stays fictional.
- Add a license before the first public push (MIT suggested).
