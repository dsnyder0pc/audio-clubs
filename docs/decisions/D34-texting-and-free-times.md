# D34. Texting, calling by device, and "Usually free"

- **Status:** built (owner, 2026-12-16); on the test site. Untested on iPhone, where `sms:` and `tel:` should work.

## What holds

- **Can get texts:** "My phone can get texts" on Profile, under the phone sharing switch, shown when there's a phone number. Off by default. Only the Site admin may switch it on for a member, from the Contact card of their SC record, to start off members they already text with; it's logged as `member-edit`, and the member can turn it off. Clearing the phone number turns it off. The phone sharing switch says "So other members can call you, or text you if your phone can get texts."
- **By device:**
  - On a phone: Email and Call buttons, and a **Text** button (`sms:`) only if the member's phone can get texts.
  - On a tablet: the Email button, and the number shown to read or copy ("Phone: (623) 555-0182. Texts are welcome.").
  - On a computer: both the email address and the number shown to read or copy.
  - The SC app follows the same rule on a member's record and in the welcome call list (`telLink`, `mailLink`).
- **Usually free:** picking days or times shares them with welcomed members, like interests and My system; picking none keeps them private. There's no switch and no "Usually busy" box.

## Why

- **Off by default** (owner: "sad as that makes me"): turning it on says two things, that the phone gets texts (many members have landlines) and that they don't mind texts from members they share the number with.
- **No Call link off a phone:** on Windows a Call link opens a "Pick an app" box that goes nowhere (owner, 2026-12-16), and most tablets can't call. Officers mostly use the SC app on a computer.
- **No Email link on a computer:** no page can tell whether a mail program is set up.
- **No "Usually busy":** so nobody has to check free text for unfriendly words (D31). Migration `0024` cleared the one stored busy text, and days and times picked while the old switch was off (never shared).

## Where it applies

`Person.texts` (migration `0024`); `profile_save` and `_clean_sharing` in `server/club/member_views/profile.py`; `person_edit` in `server/club/sc_views/membership.py`; `deviceKind` and the contact lines in `members/js/member-card.js`; `#s-texts` on Profile (`members/js/profile-live.js`); `#e-texts` in `sc/js/membership.js`; `telLink` and `mailLink` in `sc/js/core.js`. Tests: `ShareWithOneMemberTests` and `SystemNoteTests` in `server/club/tests/test_sharing.py`.
