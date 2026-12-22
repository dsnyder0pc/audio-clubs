# D35. Phone numbers are written one way

- **Status:** built (owner, 2026-12-16); on the test site.

## What holds

- **Every number is stored as 602-555-0123,** however it's typed: with or without a leading 1, brackets, dots or spaces, full-width digits from some keyboards, or pasted with invisible marks.
- **Only US numbers with an area code** are taken. International numbers are refused, and so are numbers with too few or too many digits, extensions and notes like "(cell)". Join, Profile, the household form and the SC app say so beside the box: "Please enter a US phone number with its area code, like 602-555-0123. Leave out any extension or note."
- **Joining in the app needs a phone number** (owner, 2026-12-21). The box says why: "So we can call to welcome you. Other members won't see it unless you choose to share it." It stays optional on Profile, for household members, and for someone who joins with cash or a check at a meeting, where a greeter welcomes them. Many members from the spreadsheet have none, and nothing asks them for one.
- **`Person.save` tidies whatever it's given,** so the spreadsheet import writes the same form; a number from the sheet that can't be tidied is kept as it was. Migration `0025` converted the numbers on file and the spreadsheet's remembered copy, so a later import doesn't see a change that isn't one.

## Why

- **Needed to join:** the welcome email promises a call within a week, and other members' names stay hidden until that call or a first check-in (D19). Without a number, someone who joins in summer could wait months.
- **One form:** numbers showed as typed or as imported, 16025550147, (480) 555-0168 and 623-555-0135 side by side.
- **US only** (owner): calling international numbers can be expensive.

## Where it applies

`server/club/phones.py` (`tidy`, `tidy_or_keep`); `Person.save`; `_clean_profile` and `profile_save` in `server/club/member_views/profile.py`, `join` in `payments.py`, `household_add` in `households.py`; `person_edit` in `server/club/sc_views/membership.py`; `_phone` in `roster.py`; `phoneOk` in `members/js/join.js` and `profile.js`; `PhoneNumberTests` in `server/club/tests/test_sharing.py`.
