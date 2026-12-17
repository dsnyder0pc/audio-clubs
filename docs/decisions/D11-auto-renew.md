# D11. Auto-renew only for members who pay with a PayPal account; everyone else gets email reminders

- **Status:** decided (dsnyder, 2026-12-08). Reminders and the renewal window are built. Auto-renew isn't: its switch is hidden (`AUTO_RENEW_READY` in `members/js/core.js`), so every payment is a single year. It's no longer due Dec 31 (owner, 2026-12-15); there's a year to build it, as long as nothing built meanwhile makes it harder to turn on.

## What holds

- **Auto-renew, once built:** a member who signs in to PayPal to pay gets it on by default, through a yearly PayPal plan, and can turn it off on Profile or in their own PayPal account. A member who pays by card without a PayPal account can't turn it on: the page sends `source: card` and the server records auto-renew as off (`_auto_renew`). The page should say so plainly beside the card button rather than show a switch that does nothing.
- **The club never stores card numbers**, so it stays out of PCI compliance. PayPal's own card vault (PayPal keeps the card, the club a token) is the only way card payers could ever auto-renew; it's tabled.
- **Keep auto-renew easy to add:** each payment is its own `Payment` row with its exact date and `term_end_after`, so a yearly PayPal charge is one more row. `Person.auto_renew` and `Checkout.auto_renew` exist; a subscription id is one new field; a member who paid once can move to a plan starting on their renewal date (`start_time`). Never assume a payment came from a person at a screen.
- **Renewal reminders** (from the SC proposal) go by email on the days in `REMINDER_DAYS` (default 30 and 7 days before, on the day, and 30 days after), each linking to the Members app's Renew tab and mentioning cash or check at a meeting.
  - Each goes once per member and year (`RenewalReminder`), so a renewal starts the next year fresh. After a missed run only the latest one due goes out, and two are never sent less than 3 days apart.
  - None go to Lifetime or Industry members, household members, members past the grace period, or anyone whose bank payment PayPal is still holding. Until auto-renew is built, members with the switch on get them too.
  - A calendar-year member from the old spreadsheet is told the day they pay becomes their anniversary (the transition clause).
  - A timer runs `manage.py renewal_reminders` each morning at 9:30 Arizona time (`ops/templates/reminders.timer`). The test site holds mail for anyone not in `MAIL_ONLY_TO`; production starts with `RENEWAL_REMINDERS=off` until the dues records are loaded.
- **Renewing opens 45 days ahead** (`RENEW_WINDOW_DAYS`, owner 2026-12-15). Before that the Members app shows "You're paid up" and the day renewing opens, with no Renew or PayPal buttons, and the server refuses an early renewal (`why: paid-ahead`). Officers can record cash or a check at any time.
- **If auto-renew costs more than one-time payments,** the SC reviews and approves the expense; if it's too high, the club keeps reminder emails (owner, 2026-12-09).

## Why

- **PayPal account only:** PayPal's yearly plans need a PayPal account, and a yearly reminder costs a card payer about a minute. Card subscriptions without an account exist only through the API with the card number in our request, which would put card numbers through our server.
- **The 45-day window:** older members who can't remember whether they renewed would otherwise pay a second year.

## Open

- A last reminder at 60 days, when grace ends; whether each email carries a sign-in code; what auto-renew members get instead (suggested: one notice before PayPal charges; the Join page already promises one 2 weeks before).
- **Fees:** PayPal's US fee page (updated November 4, 2026) lists 3.49% plus $0.49 for a Checkout payment, about $1.71 on $35, the same for bank-funded payments, and no separate subscription rate, without saying so outright. Its "Recurring Billing" and "Recurring Payment Tool" are older optional services the Subscriptions API doesn't seem to need. Confirm with PayPal before the SC approves. The charity rate doesn't apply: the club hopes to file as a 501(c)(7) social club, not a charity, and hasn't filed yet.

## Notes for building it (PayPal's docs, checked 2026-12-09)

- The club's live Business account must be "enabled to accept PayPal Subscriptions"; check it.
- A subscription can start on a chosen date (`start_time`), with a setup fee charged at sign-up, so "pay today, then yearly from your renewal date" fits.
- Webhooks: `PAYMENT.SALE.COMPLETED`, and `BILLING.SUBSCRIPTION.PAYMENT.FAILED`, `.CANCELLED`, `.SUSPENDED`, `.ACTIVATED`, `.EXPIRED`. Verify each with the verify-signature API; PayPal retries a failed delivery for 3 days. Cancel with `POST /v1/billing/subscriptions/{id}/cancel`.
- Our page loads PayPal's v5 script with `intent=capture`; subscriptions need `intent=subscription&vault=true`, so the subscribe button needs its own script load (or the v6 SDK). Confirm in the sandbox.

## Where it applies

`_auto_renew` and renewing in `server/club/member_views/payments.py`; `server/club/reminders.py` and `manage.py renewal_reminders`; `ops/templates/reminders.service` and `reminders.timer`; `REMINDER_DAYS`, `RENEW_WINDOW_DAYS` and `RENEWAL_REMINDERS` in `server/azav/settings.py`; `RenewalReminderTests` in `server/club/tests/test_mail.py`.
