# D36. How many members the club has, and Industry members

- **Status:** built (owner, 2026-12-16); on the test site. The SC hasn't seen it yet.

## What holds

- **One total:** the SC app's Membership tab opens with one sentence under the heading ("56 members: 54 paying dues, 1 Lifetime and 1 household member."), with the explanation of what's counted below the list.
  - Each person is counted once. **Paying dues** is everyone whose own dues are paid and not lapsed: current, renewal due and the 60-day grace period (named in the explanation when anyone is in it). Household members count under **Household** whatever their leader is.
  - Lapsed, never paid and off the roster aren't counted, and neither are the test site's test accounts (`test_account`; the explanation says how many were left out). The newsletter editor's screen says how many recipients are test accounts, so the numbers agree.
  - The total counts everyone, whatever the name search says.
- **Filters:** Current, Renewal due, Grace period, Lifetime, Industry, Household and Lapsed, plus Not paid and Off the roster when anyone is in them. Each person is in exactly one, so the first six add up to the total. A household member in good standing is under Household; a lapsed one under Lapsed.
- **Industry members** (bylaws, Chapter 4: "bestowed by the Steering Committee" on people or organizations devoted to high-end audio or video): a switch on the record's Membership card, beside Lifetime, with a confirmation.
  - Like Lifetime: no dues, never expire, no renewal reminders, and a household they lead is current. Unlike Lifetime: no vote (worked out, D25). They get the newsletter, as the bylaws say.
  - Never both Lifetime and Industry: turning one on turns the other off, and the confirmation says so (owner, 2026-12-16). If the spreadsheet says both, Lifetime wins.
  - "Industry" in the spreadsheet's SC column marks one on import, and a later import never takes it away.
  - A term paid before someone became Lifetime or Industry stays on file, so switching it off restores it, but it's never shown: their record reads "Never expires", and so does their household's.

## Why

- **One total:** "How many members do we have?" is the question the President is asked most, and one reason for this project. With counts by status only, officers added them by hand and could arrive at different numbers.
- **One sentence, not a card of totals** (ux-review 2026-12-16): the card pushed **Find a member** off the first screen on a phone.
- **Never both:** Lifetime and Industry are separate classes in the bylaws.
- **Only the flag is stored:** the vote is worked out, so it can't drift (D25).

## Where it applies

`Person.industry` (migration `0027`); `status`, `MEMBER` and `member_totals` in `server/club/rules.py`; `people` and `person_edit` in `server/club/sc_views/membership.py`; renewing in `server/club/member_views/payments.py`; `newsletter.RECIPIENTS`; `reminders.py`; `roster.py`; the totals, filters and `#e-ind` switch in `sc/js/membership.js`; the Industry status wording in the Members app. Tests: `MemberCountTests` in `server/club/tests/test_membership.py`, and `test_industry_in_the_sc_column_makes_an_industry_member` in `test_roster_import.py`.
