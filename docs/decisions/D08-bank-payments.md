# D8. Bank payments wait at PayPal; a payment that clears late is another year

- **Status:** decided (dsnyder, 2026-12-08) and built, except refunds.

## What holds

- **Nothing happens until a bank payment clears.** A payment from a bank account through PayPal (an eCheck) is held for 3 to 5 business days, and nobody joins or renews on it until then.
  - The member sees "Your payment is on its way" and gets an email saying so. Joining or renewing again is refused with the same explanation.
  - `check_pending_payments` runs every 5 minutes, and asks about bank payments every 3 hours in Arizona daytime. When a payment clears, it finishes the join or renewal, dated the day the member paid, and sends the usual welcome email or receipt. If the bank refuses it, the member is emailed that nothing was charged, with a "Try again" button.
  - The SC Payments tab lists payments still waiting at PayPal.
- **When PayPal doesn't answer** (2026-12-21): a timeout or a restart can leave us not knowing whether the money was taken. The checkout is marked before we ask (`capture_started`), so it's never forgotten.
  - The member sees "We're checking on your payment" and "Please don't pay again". The page asks every few seconds and moves on by itself. The timer asks too, so closing the page is fine, and the member is emailed either way.
  - Asking never takes money. If PayPal has it, the join or renewal finishes. If PayPal says it was never taken, and two minutes have passed, the member is told nothing was charged and can try again.
  - Until it's settled, a second payment is refused, at the door too. The nightly check tells the Site admin about one still open after an hour.
- **The door knows:** a member whose bank payment is clearing is let in as "Payment on its way", with nothing to collect, and the SC app refuses cash or a check for them, or a cash join with the same email as a pending join.
- **The same dues twice in a day asks first:** a second cash or check payment for a member on the same day shows who recorded the first and when, and records another year only on "Record another year".
- **A late payment after paying another way** counts as one more year on the record. It never re-runs joining.

## Why

- **Waiting:** telling someone "Nothing was charged, please try again" while PayPal holds their money invites a second payment, and nothing would ever have finished the first.
- **The door check** (qa-test 2026-12-09): the door used to say "Renew to come in", and the greeter could take cash, so the member paid twice.
- **The same-day check:** two people at the door, or a retry on bad Wi-Fi, could record the same dues twice.
- **Never re-running joining:** it would undo their welcome.

## Later

- **A refund for an unwanted extra year:** only the Treasurer would start it (one officer with the duty), from the SC Payments tab: PayPal's refund API for PayPal payments, cash or a check back by hand, then the year taken off and logged. Until then the extra year stands.

## Where it applies

`Checkout.pending_since`, `capture_started`, `paypal_capture_id` and `failed`; `pay_return`, `pay_check`, `resolve`, `check_unsure`, `check_pending` and `complete` in `server/club/member_views/payments.py`; `_bank_pending` in `server/club/sc_views/door.py`; `paypal.capture`, `paypal.look_up` and `paypal.check_capture`; `watchPayment` in `members/js/server.js`; `ops/templates/pending.service` and `pending.timer`; `tools/qa_payment_lost.py`; `PendingPaymentTests` and `LostAnswerTests` in `server/club/tests/test_payments.py` and `DoorPaymentGuardTests` in `test_door.py`.
