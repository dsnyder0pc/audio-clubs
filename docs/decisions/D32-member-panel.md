# D32. A tap on a member opens their panel

- **Status:** built (owner, 2026-12-16); on the test site.

## What holds

- **The Members tab list:** each row shows the face, name, drive time and interests (shared ones highlighted), with an arrow; the line above says "Tap a member to see more" ("Click" without a touch screen). A member you've written a note on shows its first line under the drive time ("Your note: ...", up to two lines). The face opens the whole portrait (D27); the name and everything to its right open the panel, as a second button beside it.
- **The panel** is the same one a scanned card opens (D28): the full card (face; name; drive time; interests; "My system", set in Newsreader on a soft brass panel as the member's own words; "Usually free"; Email and Call if shared), then the viewer's private note and when it started, then sharing with this member (D33). "Scan another card" shows only after a scan. The panel always opens at the member's face and name, however long the card. The Profile preview sets "My system" the same way.
- **Notes on anyone** the Members tab shows, scanned or not. A note makes them one of your people, starred on the Members tab (D33). The panel says "You started this note on ..." for someone never scanned and "You first met ... on ..." after a scan; scanning someone with a note makes it a meeting dated that day. Clearing the note on someone never scanned takes them off your people again. Notes stay private to their writer (D28): the Members tab carries only the viewer's own.

## Why

- **One tap away** (owner): with "My system" (D31), contact buttons and availability on every card, the Members tab got long, so the personal part sits in a panel, like the portrait pop-up.
- **A note's first line in the list** (ux-review 2026-12-16): so a member can find who they meant to talk to.
- **Opening at the face and name** (ux-review 2026-12-16): on a phone the panel used to open scrolled down to Done.

## Where it applies

`Met.scanned` (migration `0021`); `met_note_for` (`/api/met/person/<id>/note`) in `server/club/member_views/card_scan.py`; `pid` in `_member_card`, the viewer's own notes in `finder`, and `scanned` in `_met_json`, in `members.py`. Pages: `finderCard` in `members/js/member-card.js`; the list in `members.js`; `metShow`, `metWhen`, `metSync` and `metSave` in `card-scan.js`. Tests: `MemberPanelNoteTests` in `server/club/tests/test_sharing.py`, and the endpoint in `HostileInputTests`.
