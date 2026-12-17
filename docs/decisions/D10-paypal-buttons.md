# D10. Members pay on our page with PayPal's own buttons, by PayPal or by card

- **Status:** decided (dsnyder, 2026-12-08) and implemented in the proof of concept.
- **Decision:** Join and Renew show PayPal's own two buttons, "Pay with PayPal" and "Debit or Credit Card". The card button opens PayPal's card form right on our page, so a member with no PayPal account can pay on a phone.
  - Our server still creates every order (`paypal.create_button_order`) and captures it (`/api/pay/capture`), so the amount can't be changed in the browser, and bank payments that PayPal holds follow D8.
  - The order carries the member's email, name and ZIP, so PayPal can fill in its card form ahead of time.
  - PayPal's script loads only when someone reaches a payment step. If it doesn't load, the old button that goes to PayPal's own site is still there, and that flow (`/api/pay/return`) still works.
  - Pretend payments (the test tool) don't use PayPal's buttons.
- **Why:** on a phone, PayPal's own checkout page offered only "sign in to PayPal", with no way to pay by card. Tested on the owner's Android phone in the sandbox: the card form opened on our page, and a test Visa paid at once with no code or extra checks.
- **Security:** the Members app's pages allow PayPal's script, frames and API calls (`paypal.com`, `paypalobjects.com`), and nothing else new. The SC app and the public pages keep the strict policy. Card details go to PayPal inside its own frames and never reach our server. The public client ID is sent to the page by `/api/me`; the secret stays on the server.
- **Auto-renew:** see D11.
- **Where it applies:** `showPayButtons` in `members/index.html`; `_start`, `_settle` and `pay_capture` in `server/club/member_views.py`; `create_button_order` in `server/club/paypal.py`; the `/members/` rule in `ops/templates/nginx-https.conf`; `PayButtonsTests` and `HostileInputTests.test_capture_needs_the_matching_order`.
