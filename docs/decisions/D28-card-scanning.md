# D28. Scanning another member's club card

- **Status:** built (owner asked, 2026-12-15); on the test site.

## What holds

- **Met someone?** on the Meetings tab: at a gathering, a welcomed member scans a fellow member's club card and sees exactly the card the Members tab would show them (name, portrait, interests, a rounded drive time and whatever that member shares), in the member panel (D32). They can keep a note only they can see, which saves as they type (D14). Everyone they scan becomes one of their people, starred on the Members tab at once (D33).
- **Privacy:** only welcomed members can scan. A new member's card shows "A new member!" and no name until they're welcomed (D19). A card that's lapsed, off the roster or unknown shows the same "This card doesn't show anyone", so a scan never reveals who has lapsed. Someone who lapses drops out (kept in case they renew). Nobody, officers included, can read another member's notes; erasing a duplicate record deletes notes by or about it. Every scan goes in the audit log (D21) as a view; notes never do.
- **Guessing:** a card code is 8 characters from 32, guessable only by brute force. After 12 cards that don't show anyone in an hour, scanning stops for that member for the hour.
- **Devices: wherever there's a camera, in both apps or in neither** (owner, 2026-12-16). One shared check (`onCamera` in `common/app.js`) asks the browser for a camera, without a permission prompt, and both the SC app's door and Met someone? follow its answer: a laptop with a webcam scans in both, a computer without one in neither. Without a camera, Met someone? says to open the Members app on a phone or tablet and go to its Meetings tab, and the SC door shows only its name search. Plugging in or removing a camera updates both. Camera messages name the device ("This computer's camera isn't available").

## Why

- **The same card as the Members tab:** scanning shows no more than the member could already see (CLAUDE.md, privacy rules).
- **One message for every card that shows no one:** different messages would tell a scanner who has lapsed.
- **Both apps or neither** (owner, 2026-12-16): consistency across the apps, wherever possible. The owner scanned themselves in at the SC door on a laptop, so the Members app scans on a laptop too.
- **No list on Meetings** (owner, 2026-12-16): the star and the Only your people filter on the Members tab cover it, so its endpoint (`/api/met`) was removed too.

## Where it applies

`Met` (migration `0018`); `met_scan`, `met_note`, `met_forget` and `SCAN_MISSES_PER_HOUR` in `server/club/member_views/card_scan.py`; `_member_card` in `members.py`; `#met-card`, `#met-scrim` and the scanning code in `members/js/card-scan.js` (adapted from the SC door's scanner); `MetTests` in `server/club/tests/test_sharing.py`; `tools/qa_camera.py`.
