# D26. Taking someone off the roster

- **Status:** built (dsnyder asked, 2026-12-13); on the test site. Open: the wording of the reasons, and whether an officer can erase a real member's details.

## What holds

- **Remove from the roster**, last on a member's SC record before Close: the officer picks a reason (moved away, passed away, asked to leave the club, removed by the Steering Committee, a test or duplicate record, or another reason, which needs a note) and may add a note for the other officers. The app never emails the person; the officer tells them if that's right.
- **Never a real delete:** the row stays, with `removed_on`, `removed_reason`, `removed_note` and `removed_by`, and its status is `removed`. That keeps it out of everything that lists members by status: the Members tab and counts, the newsletter, the finder, nearby counts and the public Join page.
- **What removal does at once:** signs them out everywhere (`current_person` skips them), deletes their fingerprint or face sign-ins, voids unused codes and links, gives them a new card token so the old QR code finds no one, ends their roles (each logged as `role-end`), turns off auto-renew and takes them out of any household. They're left out of the door search, welcome calls, renewal reminders and map checks.
- **They can't simply come back online:** asking for a sign-in code gets an email saying the membership has ended and an officer can help; the Join page says the same for their address; a greeter entering them as someone new is told to ask an officer. A later spreadsheet import never puts them back; it lists them as skipped.
- **A test or duplicate record is also erased:** name ("Removed record"), email, phone, addresses, interests, sharing and map point are cleared, freeing the email for a real join. It can't be put back and isn't listed under "Off the roster". The audit entry keeps the old name ("was ..."), so the log still reads sensibly.
- **Refused:** removing yourself, the Site admin, a household leader whose household still has members (make someone else the leader first), and anyone with a bank payment still clearing at PayPal.
- **Put back on the roster** (asked first): membership dates are as before, roles don't come back, the old card stays dead and the app shows the new one. Logged as `member-restore`.

## Why

- **Never a real delete:** payments (`on_delete=PROTECT`) and the audit log (append-only and hash-chained, D21) point at the record.
- **The app only records a removal:** removing a member for cause follows whatever process the bylaws set.

## Where it applies

`Person.removed_*` (migration `0016`); `rules.status` and `rules.summary`; `person_remove` and `person_restore` in `server/club/sc_views/membership.py`; the "Off the roster" filter and `removeView` in `sc/js/membership.js`; `RosterRemovalTests` in `server/club/tests/test_sc.py`.
