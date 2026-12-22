# D33. Sharing your email or phone with one member

- **Status:** built (owner, 2026-12-16); on the test site.

## What holds

- **On the member panel** (D32), under the note, up to two switches: "Let Bob see my email address" and "Let Bob see my phone number", each with "Other members still won't see it." A switch shows only for what you don't already share with the whole club, and the phone one only if you have a number on file, so a member may see both, one or none. When one is missing because everyone already sees it, a line says so ("Every member already sees your phone number. You can change that on Profile."). Each takes effect at once (D14) with a short message. It's the same panel whether opened from the Members tab or a scanned card.
- **Your people:** sharing with someone makes them one of your people, like a note or a scan (D32). Each gets a brass star in the top right corner of their card on the Members tab and in the panel. The star is part of the row's button, so tapping it opens the panel like tapping the name. **Only your people**, at the top of Filters on the Members tab, narrows the list to them; the other filters still apply, and Find a member still searches everyone. That's how a member reviews or takes back what they've shared. There's no list of grants on Profile.
- **Taking someone off your list** takes back what you shared, and the question says so, naming only what they see because of it ("Take Bob off your list? Bob won't see your phone number any more.").
- **Club-wide sharing is separate:** turning it on and off again never touches one-member sharing; the people you shared with still see it.
- **What the other member sees:** the usual Email, Call or Text buttons, and below them one quiet line, in italics at 16px, only for what came to them personally ("Bob shared a phone number with you personally", or "an email address", or "an email address and phone number"). No email or other notice is sent. The wording avoids "his" or "her". The Profile preview's caption reads "This is how members you haven't shared with personally see you."
- **Who can share:** only welcomed, current members, with each other (the people the Members tab shows, D19). Every change is in the audit log as `met-share` ("phone on", "email off"), never with the note.
- **Leaving the club:** a lapsed member's rows, notes and stars are kept but unused both ways, and come back if they renew, however long after. Someone taken off the roster is the same, since the SC can put a record back. Erasing a record (a duplicate today, a future "forget me") deletes their rows and everyone's rows about them, as for notes (D28). Rows link record to record, never names, so an erased record that comes back is new, with nothing carried over.

## Why

- **One at a time** (owner): many members won't share their email or phone with all 55 or more members, but would happily give it to someone they've just met.
- **The same panel everywhere:** the owner wants these cards consistent wherever they open.
- **The star is part of the row's button** (ux-review 2026-12-16): a star that looked tappable and did nothing broke "same tap, same result".
- **Reviewing grants is possible, not prominent** (owner): the star and filter cover it without a separate list.
- **Keeping a lapsed member's rows:** they're cheap, and a returning member can manage them.
- **No Your people list on Meetings** (owner, 2026-12-16): the star and the Only your people filter cover it.

## Where it applies

`Met.share_email` and `Met.share_phone` (migration `0024`); `met_share_for` (`/api/met/person/<id>/share`) and `_drop_if_empty` in `server/club/member_views/card_scan.py`; `_grants_to`, `_member_card` (`personal`, `give_*`) and `_met_json` in `members.py`. Pages: `#met-give`, `metGivePaint` and `metApply` in `members/js/card-scan.js`; `.fc-star` and `.fc-personal` in `member-card.js`; `#mf-mine` in `members.js`. Tests: At the move to production, sharing between two real members is copied (D15). `ShareWithOneMemberTests` in `server/club/tests/test_sharing.py`, and the endpoint in `HostileInputTests`.
