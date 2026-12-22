# D15. Loading the membership spreadsheet

- **Status:** decided (dsnyder, 2026-12-09) and built; real members are loaded on the test site, and the first production load waits for cutover.

## What holds

- **`manage.py import_roster SHEET`** loads the club's membership workbook. It only shows what it would do until run with `--apply`, and can be run again with each newer copy of the sheet.
  - The roster is everyone on the year tabs from 2026 on. Earlier tabs give "member since" and, for anyone unpaid this year, the last year they paid.
  - Dues on a 2026 or earlier tab are calendar-year dues, ending December 31. Dues on a 2027 tab or later run twelve months from the day received (the transition clause).
  - **The first renewal of an imported calendar-year term starts the day the member pays**, early or in grace, and that day becomes their anniversary (`rules.calendar_term`). Renew and Profile say so (`membership.calendar`). Later renewals keep the date.
  - **Everyone on the sheet counts as already welcomed** (owner, 2026-12-09): welcome calls are for people who join in the app. The import records each as welcomed, dated their first dues or January 1 of their first year, whichever is earlier. Someone who joined in the app and is still waiting stays waiting.
  - "Perpetual" or "Lifetime" in a tab's SC column makes a Lifetime member. The SC column never assigns roles; officers do that in the SC app (D7).
  - People are matched by email, the "Update Email" column, or the name imported last time. Nobody is deleted, a term is only extended, and Lifetime is never removed.
  - Name, email, phone and Arizona address follow the sheet until the member changes them in the app: `Person.sheet_row` keeps what the sheet said last time, and a field that differs from it was changed in the app, so it's kept and reported.
  - One payment per person and tab (`Payment.source`, such as `sheet:2026`), corrected if the sheet changes. A payment with no date isn't recorded.
  - Anything unclear goes in the report for the officers, never guessed: no email, no payment on any tab, no payment date, odd methods or amounts, and 2026 rows paid before the fourth quarter of 2025 (some may be carried over from 2025, unpaid).
- **Real members on the test site, under the live app's protections:**
  - The same code: sign-in, who-sees-what rules and the audit log.
  - Made-up accounts are removed before loading, and roles go only to the people who'll hold them in production.
  - `MAIL_ONLY_TO` lists the testers; mail to anyone else is held, never sent, and SC sign-in links to non-testers are refused (`mail.allowed`). `name+tag@` counts as `name@`, so testers can make extra accounts.
  - `import_roster` refuses the test site unless `MAIL_ONLY_TO` is set and `--allow-test-site` is given. Spreadsheets are git-ignored, and each `--apply` adds a `roster-import` audit entry.
  - New features are built and checked with made-up members on the developer's computer. QA on the test site reads counts and statuses, never members' details.
- **Moving to production** (owner, 2026-12-09): production gets each real member's name, nickname, email, phone, addresses, interests and sharing choices from the test site, then terms and payments only from the latest spreadsheet. Check-ins, payments, renewals, roles and test accounts from testing are left behind, so testers can try the door, cash, checks and renewing freely. The owner picked interests by hand for a few members for the demo; before cutover they ask each one and clear any picks the member doesn't want.
  - **The copy tool** (built 2026-12-21): `manage.py export_members` on the test site, piped into `manage.py import_members` on production, which only shows what it would do until `--apply` (steps in `ops/README.md`). Besides the fields above it takes "My system", "can get texts", the home's map point (with any an officer placed by hand), households, `sheet_row`, portraits, and an email address or phone number one member shares with another alone (D33), when both of them move (owner, 2026-12-21). Members' private notes and card scans stay behind. Running it again adds only people who aren't there yet, so sharing a member has since stopped never comes back.
  - Lifetime, Industry, membership dates and "member since" come from the workbook, not the copy (except "member since" for a household member added in the app, whom the workbook doesn't know).
  - Someone taken off the roster on the test site isn't copied, so production doesn't know they were removed and the workbook brings them back if it still lists them. The export lists them.
- **Which records are test accounts** (owner, 2026-12-16): each record made on the test site carries a mark (`Person.test_account`), listed and set with `manage.py test_accounts`. Spreadsheet members always move. Joining through the app on the test site marks a test, since no real money moves there. A household member added by a spreadsheet member counts as real unless it looks made up (a `+tag` address, a domain like example.com, a name like "Test"), which flags it for the owner. Anything else waits for the owner's `--test` or `--keep`, and the copy tool asks about each one that waits (real, test, or stop) and remembers the answer. With no one at a terminal to ask, it refuses.

## Why

- **Loaded, not signed up:** the SC proposal promises current members are loaded for them, with no signup form, and that anniversaries come from the date each paid.
- **Repeatable:** the sheet keeps changing until launch, so loading it again must never undo what members have since done in the app.
- **Real members on the test site early** (owner, revised 2026-12-09): the data is no more at risk there than in production, and testing with it finds problems sooner. The SC proposal says so.
- **Testers may join with any address,** not only a `+tag` one, so a mark on each record is the only reliable way to tell test accounts apart.

## Where it applies

`server/club/roster.py`; `server/club/members_copy.py`; `server/club/management/commands/import_roster.py`, `test_accounts.py`, `export_members.py` and `import_members.py`; `rules.calendar_term` and `renewal_term`; `mail.allowed`; `membership.calendar` in `members/js/status.js`; `RosterImportTests` in `server/club/tests/test_roster_import.py` `TestAccountTests` in `test_membership.py` and `MembersCopyTests` in `test_members_copy.py`.
