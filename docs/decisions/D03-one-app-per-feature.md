# D3. Each feature belongs to exactly one app, chosen by its subject

- **Status:** decided (dsnyder, 2026-12-07). Supersedes an idea from earlier the same day to put officer check-in and approvals inside the Members app.
- **Decision:** every feature lives in one of the three apps, and which one is always obvious from its subject:
  - **Members:** me and my own membership. Sign-in, join, renew and pay, my club card, my profile and privacy choices, and finding other members.
  - **Steering Committee (SC):** running the club, including anything that acts on other people's records. Roles, door check-in, approving new members, renewal follow-up, sending sign-in links, cash and check payments, reports, minutes and finance.
  - **Communications:** telling people about the club. The public site, the next meeting, newsletter archive, event writeups and leadership list, and the screens for editing them.
- **Never put SC or officer functions in the Members app**, not even temporarily or behind a role, and never put Communications functions in the other two. If a function is needed before its app is ready, ship a smaller version of the right app.
- **Roles connect the apps.** They're assigned in the SC app. In a few cases a role unlocks something in another app, but only something that belongs to that app's subject. For example, a newsletter editor can upload to the archive in the Communications app.
- **Why:** SC members and officers are members too. Keeping the Members app to one subject gives everyone, officers included, a simple, predictable experience, and it keeps the apps from growing into a tangle of unrelated features.
- **Where it applies:** the prototype's officer "Send a sign-in link" screen (`#officer`) was removed from the Members app for this reason. It belongs in an SC app prototype. The schedule consequence (a minimal SC app by Dec 31, 2026) is in `CLAUDE.md`, "Roadmap".
