# D29. Getting cash and checks to the Treasurer

- **Status:** built (asked for by the President, specified by the owner, 2026-12-15); on the test site.

## What holds

- **A hand-off:** when anyone but the Treasurer records cash or a check, it joins their open hand-off, everything they've collected and not yet given the Treasurer. The payment panel asks "When will you give it to the Treasurer?"; the day is optional. The Treasurer's own collections need no hand-off.
- **The Treasurer is emailed at once,** saying who took whose dues, with the day if there is one, and again whenever the day is set or changed. That's all: at most one email per payment and three about the day (the first day and two changes). No daily reminders go to the Treasurer (the Treasurer, 2026-12-20).
- **The day:** the first is free to set; after that it can change twice (`MAX_CHANGES`), and every change counts.
- **Reminders** each morning at 7:00 Arizona time, to the collector only: one on the planned day, and one every day after it, or from the morning after recording if no day was set.
- **Received and deposited:** the Treasurer marks a hand-off on the Payments tab (asked first). Reminders stop and the collector gets a thank-you email.
- **Where the collector sees it:** the **Dues for the Treasurer** card is on the Payments tab, or on the Welcome tab for someone without Payments (a greeter).

## Why

- **Getting the money to the bank:** members often hand dues to an officer at a meeting. Recording it showed who paid, how and when; what was missing was making sure the money reaches the Treasurer for deposit.
- **Every change counts:** so a hand-off can't be put off by moving the day before it arrives.
- **Reminders go only to the collector** (asked for by the Treasurer, 2026-12-20): the Treasurer didn't want daily emails because someone else hadn't set a day, and, as the owner put it, there's nothing the Treasurer can do about them. The Treasurer still sees each waiting hand-off, and whether it's late, on the Payments tab.

## Where it applies

`Handoff` and `Payment.handoff` (migration `0019`; `0030` drops the Treasurer's reminder date); `server/club/handoffs.py`; `handoff_list`, `handoff_day`, `handoff_received` and the end of `payment` in `server/club/sc_views/payments.py`; `manage.py handoff_reminders` and `ops/templates/handoffs.timer`; `sc/js/handoffs.js`; `HandoffTests` in `server/club/tests/test_payments.py`.
