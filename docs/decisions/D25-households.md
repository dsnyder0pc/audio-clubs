# D25. Households: the leader adds their family

- **Status:** decided and built (dsnyder, 2026-12-13); on the test site.

## What holds

- **One membership, one vote:** a membership covers a member's spouse, partner or family at home. Each person still has their own record (name, email to sign in, optional phone, interests, club card, Profile) and appears on the Members tab under their own name. Anyone at the same address may instead join and pay on their own, with their own vote.
- **Only the leader adds people**, from **Your household** on Profile (name and email, phone optional), up to 6 besides the leader, while the leader's membership is current, due soon, in grace or awaiting the welcome call (a lapsed leader renews first). The new person gets a 7-day sign-in code and link. An email already on file is refused ("Ask a club officer"), so a leader can't pull in an existing member. The leader can remove someone, who is emailed; their record stays, so they can join on their own later.
- **The joiner is never told who lives where.** The Join page never matches addresses or says a member lives at one. It only says: "Someone at home is already a member? Ask them to add you from their Profile. There are no extra dues."
- **Officers catch mix-ups:** the welcome call list flags a new member who shares a home address with an existing member ("Same home address as ..."), for officers only. If they meant to join that household, an officer moves them in and refunds their dues. Officers can also make another person the leader (when a leader moves or dies). When an officer takes someone out, no email goes out (the officer tells them).
- **Membership follows the leader:** no dues for household members; renewals and reminders go to the leader only (`reminders.send_due` skips the rest). At the door a household member is never offered a renewal, and cash or check is refused on their record, to go on the leader's. A Lifetime leader's family are current members, never Lifetime themselves, and an officer can't move Lifetime to a new leader (the SC decides that).
- **The vote is worked out, not stored:** a person votes if they're a dues-paying or Lifetime member in good standing, and not a household member or an Industry member (D36).
- **A household lives at its leader's addresses** (owner, 2026-12-16): a household member's addresses and map point always match the leader's. A change by the leader, or by an officer on the leader's record, reaches the whole household at once. A household member sees their addresses on Profile but can't change them, and neither can an officer on their record. `Person.save` enforces it, so every path agrees. Someone who really lives elsewhere joins on their own.
- **One inbox, two people** (owner, 2026-12-13): a household member may use the leader's email. Their own `Person.email` is empty and mail goes to `Person.inbox`. An email address still belongs to exactly one membership, so Join, PayPal, the door, the spreadsheet import and the tools all find the leader; two independent memberships on one address aren't supported.
  - A code or link they asked for proves only that someone read the inbox, which both do, so the app asks "Who's using the app?" before signing in (`pick`, 10 minutes). An officer's link names its person and signs them straight in.
  - Fingerprint or face is stored under the person's name, so a shared tablet tells them apart. The newsletter goes once to the shared inbox.
  - A sharer can get their own address from Profile (confirmed by code). Until they do, officers can't take them out of the household or make them its leader, or they couldn't sign in.
  - The spreadsheet import makes a second person with the same email on the same tab a household member who shares it, and reports any dues they paid themselves.

## Why

- **No address matching at Join:** it would let anyone check whether a member lives at any address.
- **No bylaw change:** the bylaws have no household class, and nothing in them forbids one (owner, 2026-12-13). Only what the bylaws actually conflict with goes to a ballot (CLAUDE.md, "The bylaws").
- **The vote isn't a stored flag:** a stored flag could drift. Add a column only if the SC wants manual exceptions.
- **Addresses follow the leader:** before 2026-12-16 each household member held a copy, which went stale when the leader moved.
- **One email, one membership:** for people who share an inbox, "lots of things on the internet are broken" in 2027 (owner).

## Later

- A self-request flow (a joiner asks a member, who accepts on Profile). If built, it must answer the same way whether or not the email is a member's, and it needs the leader's OK, never just a notice, or anyone could claim free membership.

## Where it applies

`Person.household_of`, `Person.inbox` and `Person.save`; `rules.leader`, `rules.status`, `rules.summary` and `rules.votes`; `household_add`, `household_remove` and `household_json` in `server/club/member_views/households.py`; `person_household` and `_household` in `server/club/sc_views/membership.py`, `_same_home` in `welcome_calls.py`; `_signed_in_from_inbox` and `pick` in `server/club/auth_views.py`; `reminders.send_due`; Your household in `members/js/profile.js`; the SC record's Household card in `sc/js/membership.js`; `HouseholdTests`, `SharedEmailTests` and `HouseholdAddressTests` in `server/club/tests/test_households.py`.
