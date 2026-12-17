# D9. App health: real user monitoring, built in (planned)

- **Status:** proposed to the President, not built or started as of 2026-12-09.
- **Idea:** see where members get stuck or the apps fail, without a third-party service such as Sentry. The apps send small reports to a beacon endpoint, kept in one table.
  - **Errors:** script errors and failed API calls, with the screen and the browser.
  - **Funnels:** how far people get through joining, renewing, signing in and the door, and where they stop.
  - **Struggle signals:** repeated taps on the same thing, the same form error again and again, long stalls on one step, PayPal cancels, the camera refused at the door, and the frame taller than the window (the tablet cut-off).
  - **Server checks, nightly:** sign-in links nobody used, and payments started but never finished.
- **Where people see it:** an "App health" screen in the SC app for the Webmaster role, and a short daily email digest. Reports are kept 90 days.
- **Suggested order:** (1) errors, failed API calls and the server checks; (2) funnels and the health screen; (3) struggle signals and the digest.
- **Anonymous (owner, 2026-12-15):** reports never name the member; the name isn't needed to troubleshoot and fix problems. The privacy page says so if D9 is built.
- **Rules:** the beacon is a new endpoint, so D4 applies in full: size and rate limits, no free text from the page stored as markup, and a `HostileInputTests` case. It must never slow or break the page it reports on.
