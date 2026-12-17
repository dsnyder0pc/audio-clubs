# D3. Each feature belongs to exactly one app, chosen by its subject

- **Status:** decided (dsnyder, 2026-12-07).

## What holds

- **Every feature lives in one of three apps,** and which one is always obvious from its subject:
  - **Members:** me and my own membership. Sign-in, join, renew and pay, my club card, my profile and privacy choices, and finding other members.
  - **Steering Committee (SC):** running the club, including anything that acts on other people's records. Roles, door check-in, welcome calls, renewal follow-up, sending sign-in links, cash and check payments, reports, minutes and finance.
  - **Communications:** telling people about the club. The public site, the next meeting, the newsletter archive, event write-ups, the leadership list, and the screens for editing them.
- **Never put SC or officer functions in the Members app,** not even temporarily or behind a role, and never put Communications functions in the other two. If a function is needed before its app is ready, ship a smaller version of the right app.
- **Roles connect the apps.** They're assigned in the SC app (D7). A role can unlock something in another app only if it belongs to that app's subject: a newsletter editor could upload to the Communications app's archive. A role never adds SC screens to the Members app.

## Why

- **SC members and officers are members too.** Keeping the Members app to one subject gives everyone, officers included, a simple, predictable experience, and keeps the apps from growing into a tangle of unrelated features.
- **Replaced an earlier idea** (the same day) of putting officer check-in and approvals inside the Members app. The prototype's officer "Send a sign-in link" screen left the Members app for this reason, which is why a minimal SC app had to be ready by Dec 31, 2026 (CLAUDE.md, "Roadmap").

## Where it applies

Every feature; CLAUDE.md ("Three apps, one rule") and `APPS.md` list what belongs where.
