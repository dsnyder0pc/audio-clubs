# D7. Only club officers assign roles, and never their own

- **Status:** decided (dsnyder, 2026-12-08) and built.

## What holds

- **The four officers** (President, Vice President, Treasurer, Secretary) give and end SC roles, from the Roles card in SC Settings and on a member's record. No one else sees the card.
- **The SC roles:** President, Vice President, Treasurer, Secretary, Steering Committee member, Webmaster, Newsletter editor, Greeter and Welcome caller. Any officer can give any of them to any member. Every SC role can work the door. Each SC job gets its own screens for that job only; the Webmaster and the Newsletter editor use the SC app but can't assign roles. The Vice President sees every SC screen, like the President.
- **Never your own:** no one gives themselves a role or ends one of their own; another officer has to. No one logs their own welcome call or welcomes themselves either.
- **Never your own dues** (owner, 2026-12-21): no one records their own cash or check, or their household leader's (it's their own membership), whatever their role. Someone else has to. Nor can they change their household leader's dates, Lifetime or Industry. PayPal is open to everyone.
- **Ending a role takes effect at once.** Every grant and end is in the audit log (`role-grant`, `role-end`).
- **The Site admin role** (the test site's) can't be given or ended in the app; only the server's `grant_role` command does that.
- **The Roles card** is an overview: "Give someone a role" first, then one row per person with all their roles, which opens their record. End role is only on the record, so the list isn't a column of risky buttons.
- **Officers edit member records** on the Membership tab (D24): name, nickname, email, phone, addresses, member since, member through, Lifetime, roles, and interests from the fixed list. They never change what a member shares (email, phone, availability), except that the Site admin may switch on "can get texts" (D34). They can't edit their own record there: their details are in the Members app, and another officer changes their status or roles. When the email address changes, the old address gets a message saying so, and its unused codes and links stop working. A Site admin's email address can't be changed in the app (pen test, 2026-12-21). Every edit is a `member-edit` audit entry with the fields changed, and old and new values for name and status; interests read "interests: added ..., removed ...".
- **Officers watch the audit log** (D21): the Settings card's Role changes filter shows who gave or ended which role for whom, and when. Reading the log is itself logged.

## Why

- **Officers only:** roles open other people's records, so handing them out belongs with the elected officers. Four of them means someone is always available at a meeting or during the January handover.
- **Never your own:** no one can raise their own access, and the last officer can't remove themselves by mistake.
- **Watching instead of two approvals:** an officer who sees something odd in the log deals with it. That's the safeguard, rather than requiring two officers to approve each change.
- **Officers may pick interests** (dsnyder, 2026-12-13): a pre-set interest gives nothing private away, and the member can change or clear it on Profile.

## Where it applies

`CAN["roles"]` and `OFFICERS` in `server/club/util.py`; `roles`, `role_grant` and `role_end` in `server/club/sc_views/roles.py`; `person_edit` in `membership.py`; the Roles card in `sc/js/roles.js` and `settings.js`; `RoleAssignmentTests` and `OfficerEditTests` in `server/club/tests/test_sc.py`, `OwnWelcomeCallTests` in `test_welcome.py`, `OwnDuesTests` in `test_payments.py`, `AccountTakeoverTests` in `test_security.py`. The Vice President role came with migration `0002`.
