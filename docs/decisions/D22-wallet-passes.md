# D22. Wallet passes for the club card

- **Status:** Google Wallet planned for when the live site is built at azavclub.com; Apple Wallet on hold (2026-12-04). Neither is offered today.

## What holds

- **The wallet card on the Meetings tab** shows only on a phone that can use it. Google Wallet's button is hidden until real passes exist (`GOOGLE_WALLET_READY`); its stand-in panel stays in the code. Computers get no card. How to put the app on the Home Screen is in the panel under the app's name at the top right (D38), not on this tab.
- **Wake lock** (`navigator.wakeLock`) keeps the screen on while the club card is open. Web apps can't set brightness; the wallet apps can.
- **When built, Google Wallet:** a Generic pass saved through a signed "Save to Google Wallet" JWT link, with Google's official "Add to Google Wallet" badge. It needs a free Google Wallet API issuer account, a service account and Google's approval for publishing. The pass is updated through the API when membership status changes. The owner sets up the issuer and service account when the live site is built, with the club's Google Cloud project, which the Gmail API needs anyway.
- **The barcode** holds the same opaque card token as the in-app QR code. Keep it stable per member and revocable, because wallets cache it.

## Why

- **Google Wallet hidden** (owner, 2026-12-15): about a quarter of the membership is testing, and the stand-in wasn't real.
- **No card on a computer** (owner, 2026-12-12): a computer has no wallet app, so no button that can't work.
- **Apple Wallet on hold:** the $99 a year Apple Developer fee isn't justified yet.

## Later

- **Apple Wallet, if revived:** a `.pkpass` signed with a Pass Type ID certificate (Apple Developer Program), served as `application/vnd.apple.pkpass`, with the pass web service and push updates over APNs so the status refreshes after renewal.

## Where it applies

`#wallet-card`, `GOOGLE_WALLET_READY` and the wake lock in `members/js/meetings.js`.
