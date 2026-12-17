# D28. Scanning another member's club card

- **Status:** built (owner asked, 2026-12-15); on the test site.

## What holds

- **Met someone?** on the Meetings tab: at a gathering, a welcomed member scans a fellow member's club card and sees exactly the card the Members tab would show them (name, portrait, interests, a rounded drive time and whatever that member shares), in the member panel (D32). They can keep a note only they can see, which saves as they type (D14). Everyone they scan becomes one of their people, starred on the Members tab at once (D33).
- **Privacy:** only welcomed members can scan. A new member's card shows "A new member!" and no name until they're welcomed (D19). A card that's lapsed, off the roster or unknown shows the same "This card doesn't show anyone", so a scan never reveals who has lapsed. Someone who lapses drops out (kept in case they renew). Nobody, officers included, can read another member's notes; erasing a duplicate record deletes notes by or about it. Every scan goes in the audit log (D21) as a view; notes never do.
- **Guessing:** a card code is 8 characters from 32, guessable only by brute force. After 12 cards that don't show anyone in an hour, scanning stops for that member for the hour.
- **Devices:** the scan button shows only with a touch screen. On a computer the card says to open the Members app on a phone or tablet and go to its Meetings tab.

## Why

- **The same card as the Members tab:** scanning shows no more than the member could already see (CLAUDE.md, privacy rules).
- **One message for every card that shows no one:** different messages would tell a scanner who has lapsed.
- **No list on Meetings** (owner, 2026-12-16): the star and the Only your people filter on the Members tab cover it, so its endpoint (`/api/met`) was removed too.

## Open

- **Scanning on a computer:** the Members app offers it only with a touch screen. A laptop webcam reads club cards well: the owner checked themselves in on a laptop with the SC app's door scanner (2026-12-16). So the Members app could offer scanning wherever it finds a camera. For the owner to decide.

## Where it applies

`Met` (migration `0018`); `met_scan`, `met_note`, `met_forget` and `SCAN_MISSES_PER_HOUR` in `server/club/member_views/card_scan.py`; `_member_card` in `members.py`; `#met-card`, `#met-scrim` and the scanning code in `members/js/card-scan.js` (adapted from the SC door's scanner); `MetTests` in `server/club/tests/test_sharing.py`.
