# D6. Steering Committee members check themselves in

- **Status:** decided (dsnyder, 2026-12-08) and built.

## What holds

- **Check myself in:** anyone with an SC role checks themselves in with one tap, from a full-size button at the top of the SC app's Welcome tab, which gives way to "You checked in at 6:52 PM". It isn't repeated in Settings. A self check-in never welcomes anyone (D19).
- **Undoing a check-in:** choosing a name at the door checks the person in at once, so the search reads "No card? Find them by name to check them in", and the result offers **Undo this check-in** (no question, right after). Each row of the night's list has **Undo**, which asks first, since it may be someone else's check-in. Only today's check-ins can be undone: an earlier day's list is the record of who came. The row goes, and the audit log keeps the check-in and a `door-checkin-undo` entry.
- **A card just scanned** is ignored for 5 seconds when the camera restarts ("That card was just scanned. Show the next card."). After that, scanning it again shows when that person already checked in.
- **The list's heading** reads "Checked in this morning" (or afternoon, or tonight) from the check-ins' own times in Arizona, and "today" when they span more than one part of the day.

## Why

- **Self check-in** ("We trust them"): the greeter is busy checking everyone else in and is the one most likely to be missed. Attendance should count the people running the meeting.
- **Undo** (dsnyder, 2026-12-15): at the door, choosing a name checks someone in, unlike the Membership tab, where it opens their record. The owner checked a member in by mistake that way.
- **Heading from the check-ins' times:** following the clock made a 10:33 AM check-in read "this afternoon" after noon.

## Where it applies

`checkin_me` (any role in `SC_ROLES`, audited as `door-checkin-self`) and `checkin_undo` in `server/club/sc_views/door.py`; `sc/me` and `sc/checkins` report the caller's own check-in time; `sc/js/door.js`; `CheckMyselfInTests` and `DoorTests` in `server/club/tests/test_door.py`.
