# D24. An officer changes a member's record the way the member does

- **Status:** decided (dsnyder, 2026-12-13) and built in the SC app.

## What holds

- **The record is laid out like the member's Profile,** card for card, with no separate edit screen. **Contact info** and **Membership** have **Edit**, then **Done** or **Cancel**. Each address has **Edit address**, with **Remove second address** (asked inline) and **Add a second / snowbird address** (with the season choice). Interests save quietly a moment after they're tapped. Feedback matches Profile: "Saved." for contact, "Address saved." for an address, nothing for interests.
- **Officer-only parts:** the Membership card (member since, member through) and the **Lifetime** and **Industry** switches (D36). Changing the email, Member through, Lifetime or Industry asks first.
- **Order:** the renewal and cash or check buttons sit right under the name, since an officer opening someone who is due usually came for that; Portrait comes after Addresses (D27); Roles and Close are at the bottom.
- **Closing with a card open** finishes it as if Done were tapped; if it can't be saved, or asks a question, the panel stays open (D14).
- **Your own record** shows the same cards without Edit.
- **Audit:** each Done, address, interest change or switch is one `member-edit` entry listing only what really changed. Saving returns the whole record, so the panel redraws without opening it again, which would add a `member-view` entry.
- **Keep in step:** a change to the Profile cards needs the same change on the SC record (`sc/js/membership.js`); the `qa-test` skill compares the two. The address helpers (`addrText`, `primaryTag`, `seasonTag`, `seasonOptions`) are shared in `common/app.js`.

## Why

- **The same action should feel identical** whoever does it, in either app (owner, 2026-12-13). The earlier "Edit details and status" screen was a long form with its own save behavior and a "Saved." popup on every tap, unlike Profile.

## Where it applies

`person`, `person_edit` and `_record` in `server/club/sc_views/membership.py`; `openMember` in `sc/js/membership.js`; `OfficerEditTests` in `server/club/tests/test_sc.py`.
