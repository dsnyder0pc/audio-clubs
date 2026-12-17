# D29. Getting cash and checks to the Treasurer

- **Status:** built (asked for by the President, specified by the owner, 2026-12-15); on the test site.

## What holds

- **A hand-off:** when anyone but the Treasurer records cash or a check, it joins their open hand-off, everything they've collected and not yet given the Treasurer. The payment panel asks "When will you give it to the Treasurer?"; the day is optional. The Treasurer's own collections need no hand-off.
- **The Treasurer is emailed at once,** with the day if there is one, and again whenever the day is set or changed.
- **The day:** the first is free to set; after that it can change twice (`MAX_CHANGES`), and every change counts.
- **Reminders** each morning at 7:00 Arizona time: on the planned day both the collector and the Treasurer get one; after it, or from the morning after recording if no day was set, both get one every day.
- **Received and deposited:** the Treasurer marks a hand-off on the Payments tab (asked first). Reminders stop and the collector gets a thank-you email.
- **Where the collector sees it:** the **Dues for the Treasurer** card is on the Payments tab, or on the Welcome tab for someone without Payments (a greeter).

## Why

- **Getting the money to the bank:** members often hand dues to an officer at a meeting. Recording it showed who paid, how and when; what was missing was making sure the money reaches the Treasurer for deposit.
- **Every change counts:** so a hand-off can't be put off by moving the day before it arrives.

## Where it applies

`Handoff` and `Payment.handoff` (migration `0019`); `server/club/handoffs.py`; `handoff_list`, `handoff_day`, `handoff_received` and the end of `payment` in `server/club/sc_views/payments.py`; `manage.py handoff_reminders` and `ops/templates/handoffs.timer`; `sc/js/handoffs.js`; `HandoffTests` in `server/club/tests/test_payments.py`.
