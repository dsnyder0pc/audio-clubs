# D2. Deliverable: three responsive web apps, not app-store apps

- **Status:** decided (dsnyder, 2026-12-05). This reflects the planned production stack in `ops/README.md`.
- **Decision:** the Members, Steering Committee and Communications apps are web apps served from the club's domain. They're mobile-first, work on Android and iOS phones and tablets, and adapt to desktop browsers. Members can add them to their Home Screen. **Nothing is published to the Google Play Store or Apple's App Store.**
- **Why:** no store fees (the $99/yr Apple Developer fee was already rejected for Apple Wallet), no store review delays, one codebase, and no store accounts required of members.
- **Known limits on iOS:** there's no install prompt, so show members "Share, then Add to Home Screen" with a picture. Push notifications work only after the app is added to the Home Screen (iOS 16.4 or later), so use email for anything that must reach the member. Sign-in storage is separate from Safari (see D1).
