# D22. Wallet passes for the club card

- **Status:** Google Wallet planned for when the live site is built at azavclub.com (owner, 2026-12-15): the owner sets up the club's Google Cloud project then for the Gmail API anyway, and makes the Wallet issuer and service account at the same time. Until then the Google Wallet button is hidden (owner, 2026-12-15: about a quarter of the membership is testing, and the stand-in wasn't real); the stand-in panel stays in the code behind `GOOGLE_WALLET_READY` in `members/index.html`. Apple Wallet on hold (2026-12-04).
- The My Card wallet card shows only on Android (2026-12-12). iPhones get the Home Screen tip; computers get neither.
- Google Wallet: a Generic pass saved through a signed "Save to Google Wallet" JWT link. Needs a free Google Wallet API issuer account, a service account, and Google's approval for publishing access. Update the pass object through the API when membership status changes.
- Apple Wallet: **on hold** (2026-12-04) for cost reasons; the $99/yr Apple Developer fee isn't justified yet. iPhone users get an "Add to Home Screen" tip on My Card instead. If it's revived: a `.pkpass` signed with a Pass Type ID certificate (Apple Developer Program, $99/yr), served as `application/vnd.apple.pkpass`. Implement the pass web service and push updates over APNs so the status refreshes after renewal.
- The barcode holds the same opaque card token as the in-app QR. Keep it stable per member and revocable, because wallets cache it.
- Use Google's official "Add to Google Wallet" badge.
- Wake lock (`navigator.wakeLock`) keeps the screen on while My Card is open. Web apps cannot set brightness; the wallet apps do.
