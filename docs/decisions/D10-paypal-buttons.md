# D10. Members pay on our page with PayPal's own buttons, by PayPal or by card

- **Status:** decided (dsnyder, 2026-12-08) and built.

## What holds

- **Two PayPal buttons** on Join and Renew: "Pay with PayPal" and "Debit or Credit Card". The card button opens PayPal's card form on our page, so a member with no PayPal account can pay on a phone.
- **Our server creates and captures every order** (`paypal.create_button_order`, `/api/pay/capture`), so the amount can't be changed in the browser. Bank payments PayPal holds follow D8.
- **The order carries the member's email, name and ZIP,** so PayPal can fill in its card form ahead of time.
- **PayPal's script loads only at a payment step.** If it doesn't load, the older button that goes to PayPal's own site still works (`/api/pay/return`). Pretend payments (the test tool) don't use PayPal's buttons.
- **Security:** the Members app's pages allow PayPal's script, frames and API calls (`paypal.com`, `paypalobjects.com`) and nothing else new; the SC app and the public pages keep the strict policy (D4). Card details go to PayPal inside its own frames and never reach our server. The public client ID comes to the page from `/api/me`; the secret stays on the server.
- **Auto-renew:** D11.

## Why

- **The card button on our page:** on a phone, PayPal's own checkout page offered only "sign in to PayPal", with no way to pay by card. Tested on the owner's Android phone in the sandbox: the card form opened on our page, and a test Visa paid at once with no code or extra checks.

## Where it applies

`showPayButtons` in `members/js/join.js` and `server.js`; `_start`, `_settle` and `pay_capture` in `server/club/member_views/payments.py`; `create_button_order` in `server/club/paypal.py`; the `/members/` rule in `ops/templates/nginx-https.conf`; `PayButtonsTests` in `server/club/tests/test_payments.py` and `HostileInputTests.test_capture_needs_the_matching_order`.
