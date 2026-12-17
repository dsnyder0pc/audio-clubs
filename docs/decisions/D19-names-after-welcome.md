# D19. Names unlock after a welcome call or the first meeting check-in

- **Status:** decided (dsnyder, 2026-12-15) and built the same day, replacing the A6 switch. The bylaw set sent to the President on 2026-12-15 drops A6 and starts a new member's term the day their dues are received; the SC proposal keeps the welcome call as club practice.

## What holds

- **A new member is a full member from the day they pay:** the vote, the door, the newsletter and their 12 months all start then (`rules.apply_join_payment`).
- **The welcome call stays,** as club practice, not a bylaw: the SC app's Welcome tab and "Talked with them" (D17).
- **Other members' names stay hidden until the new member is welcomed:** the finder, card scanning, portraits and any email or phone shared. Until then they see counts and drive times, no names (D13).
- **"Welcomed" comes from whichever happens first:** a welcome call logged as "Talked with them", or a greeter checking them in at a meeting (never a self check-in). "Mark as welcomed without a call" is the small exception link. Undoing the check-in that welcomed someone takes the welcome back, unless a welcome call has happened since. A household follows its leader. Members from the spreadsheet count as welcomed (D15).
- **Nothing unlocks after a set number of days** (owner, 2026-12-12). A member who can't get to a meeting waits for a call, which gives the welcome caller a reason to make it.

## Why

- **No formal stage in the bylaws:** the President found A6 too complex for a club that has never needed it, and asked who would train callers and make the calls. Not everything the club does needs to be in the bylaws, and seeing names is a privacy rule, so it belongs in the SC proposal's privacy rules.
- **But a personal welcome first** (owner): "As a club member, I feel safer knowing that new members received at least some contact before being turned loose on the apps and seeing the information I'm sharing. That, and it's a much nicer experience for new folks to receive a personal communication from a club leader."
- **A check-in counts:** "At that moment, we'll know that an SC member has locked eyes on them" (owner).

## Where it applies

`awaiting_welcome` (meaning only "joined in the app, not yet welcomed"), `rules.apply_join_payment`, `rules.welcomed` and `rules.named`; `log_call` in `server/club/sc_views/welcome_calls.py` and `_checkin_json` in `door.py`; migration `0020` (gave anyone still waiting the year their payment bought); `WelcomeTests` in `server/club/tests/test_welcome.py`.
