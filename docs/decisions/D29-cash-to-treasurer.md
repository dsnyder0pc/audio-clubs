# D29. Getting cash and checks to the Treasurer

- **Status:** built (asked for by the President, specified by the owner, 2026-12-15).
- **Why:** members often hand dues to an officer at a meeting. Recording it in the SC app shows who paid, how and when; what was missing was making sure the money reaches the Treasurer for deposit.
- **How it works:**
  - When anyone but the Treasurer records cash or a check, it joins their open **hand-off**: everything they've collected and not yet given the Treasurer. The payment panel asks "When will you give it to the Treasurer?"; the day is optional.
  - The Treasurer gets an email at once, with the day if there is one, and another whenever the day is set or changed.
  - The first day is free to set; after that it can change twice (`MAX_CHANGES`). Every change counts, not only changes after the day passes, so a hand-off can't be put off by moving the day before it arrives.
  - Each morning at 7:00 Arizona time (`manage.py handoff_reminders`, the `handoffs` timer): on the planned day both the collector and the Treasurer get a reminder; after it, or from the morning after recording if no day was ever set, both get one every day.
  - The Treasurer marks a hand-off **Received and deposited** on the Payments tab (with a confirmation). The reminders stop and the collector gets a thank-you email. The Treasurer's own collections need no hand-off.
  - The collector's **Dues for the Treasurer** card is on the Payments tab, or on the Door tab for someone without Payments (a greeter).
- **Where it applies:** `Handoff` and `Payment.handoff` (migration `0019`); `server/club/handoffs.py`; `handoff_list`, `handoff_day`, `handoff_received` and the end of `payment` in `server/club/sc_views.py`; `HandoffTests`; `ops/templates/handoffs.*`; the hand-off code in `sc/index.html`.
