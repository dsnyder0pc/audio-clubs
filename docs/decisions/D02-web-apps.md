# D2. Three responsive web apps, not app-store apps

- **Status:** decided (dsnyder, 2026-12-05). The production stack is in `ops/README.md`.

## What holds

- **Web apps from the club's domain:** the Members, Steering Committee and Communications apps are mobile-first, work on Android and iOS phones and tablets, and adapt to computer browsers. Members can add them to the Home Screen. **Nothing is published to the Google Play Store or Apple's App Store.**
- **Known limits on iPhone:** there's no install prompt, so members are shown "Share, then Add to Home Screen". Push notifications work only after the app is on the Home Screen (iOS 16.4 or later), so anything that must reach a member goes by email. Sign-in storage is separate from Safari (D1).

## Why

- No store fees (the $99 a year Apple Developer fee was already turned down for Apple Wallet, D22), no store review delays, one codebase, and no store accounts needed by members.

## Where it applies

Both apps' `manifest.webmanifest` and the Install card in `common/app.js`.
