# Prompts for setting up outside accounts

Some setup happens in other companies' web consoles: Google Cloud for email, PayPal for payments. These are prompts to give an assistant that can see or drive a browser (Claude Desktop, for example). They keep the assistant to the job, keep secrets out of its messages, and leave passwords and sign-ins to you.

Each one ends by handing back to whoever is running the server, who adds the values to `/etc/azavclub/SITE.env`. Paste values into a file on your computer and send them to the server with `ssh SERVER 'sudo tee -a /etc/azavclub/SITE.env >/dev/null' < FILE`. Don't paste them into a chat.

Lessons from the first run (2026-12-08):
- Google won't publish an OAuth app to production without a home page URL and a privacy policy URL on a domain listed under Authorized domains.
- Google marks gmail.send "Approval required" and shows a verification request. An unverified app with this one scope works for its own account: the sign-in shows an "unverified app" warning, and you click Advanced, then Go to the app. Don't submit for verification.
- Save each secret as a plain `NAME=value` line, so the file can go straight to the server.

## 1. PayPal sandbox (test payments)

```text
I'm setting up PayPal's developer sandbox so a small web app can take test payments with play money. Please walk me through it in the browser, or drive the browser if you can.

Site: https://developer.paypal.com. I'll log in myself with my own PayPal account. Don't type passwords or complete login or security prompts; stop and let me do those.

Stay in SANDBOX the whole time. Before every step, check the Sandbox/Live toggle says Sandbox. Never create, open or change anything under Live, and don't change any account, profile, wallet or payment settings.

Steps:
1. Open Apps & Credentials (Sandbox). Create an app named "AZAVClub PoC", type Merchant, using the default sandbox business account. If an app by that name exists, use it.
2. Show me where its Client ID and Secret are. I'll copy them myself. Don't repeat the secret in your messages, save it, or put it in any file.
3. In the app's features, check that it can accept payments (the "Accept payments" or Checkout feature). Don't turn on anything else. Report what's on.
4. Open Testing Tools > Sandbox Accounts. List the sandbox accounts by type (Personal or Business) and email. For the Personal (buyer) account, show me where its password is (View/Edit account). I'll note it myself; don't repeat it.
5. Don't set up webhooks yet.

When done, tell me in a few lines: the app's name, that the client ID and secret exist, which features are on, and the buyer and business sandbox emails. Then stop.
```

Afterward, make a file with these three lines (values from step 2) and send it to the server as above:

```text
PAYPAL_MODE=sandbox
PAYPAL_CLIENT_ID=...
PAYPAL_SECRET=...
```

Then remove the old `PAYPAL_MODE=pretend` line and restart the site. To pay during a demo, use the sandbox **Personal** account's email and password at PayPal's sandbox checkout.

Test payments on a computer. On a phone, the sandbox's login emails a 6-digit code to the test buyer, which nobody can read, and guessing locks the account. At checkout, pick the account's card, not its bank: a bank payment is held for days like a real eCheck (see `DESIGN.md` D8).

### 1b. Short test buyers for demos

PayPal's ready-made test buyer has a long email and a random password, which nobody can type on a phone. This makes short ones. Use it in the same assistant session as step 1, with developer.paypal.com open.

```text
In the PayPal developer dashboard (Sandbox only, never Live), I need two extra sandbox buyer accounts that are easy to type on a phone, for a live demo.

1. Go to Testing Tools > Sandbox Accounts and click Create account. Choose the custom or advanced option if there is one, so I can pick the email and password.
2. Create a Personal account, country United States, with email azavbuyer1@example.com. If PayPal says that address is taken, try azavbuyer2@example.com, then azavbuyer3@example.com and so on, and tell me which one worked.
3. When it asks for a password, stop and let me type it. Don't type, read back or save passwords.
4. Give it a PayPal balance of 1000 (play money). Leave the bank and card choices at their defaults.
5. Repeat for a second buyer with the next free number.
6. Don't change the existing sandbox accounts, the AZAVClub PoC app, or anything under Live.

When done, list the two new buyer emails and confirm each has a balance. Then stop.
```

Then, on each phone that will be used in a demo:
1. Open sandbox.paypal.com in the phone's own browser (Chrome on Android, Safari on iPhone) and log in as one of the short buyers. Let the phone's password manager save it.
2. Do one sandbox payment the same way you'll demo it (from the installed app if you installed it). On an iPhone, a Home Screen app keeps its own cookies apart from Safari, so it may ask you to log in to PayPal again there; let the password manager fill it in.

## 2. The club's Gmail sending account (production)

Run this signed in as the club's Google account. It needs the production site's home page and a privacy page on the production domain first; fill in the two URLs.

```text
I'm setting up a Google Cloud OAuth client so the Arizona Audio/Video Club's web app can send email (sign-in codes, receipts, welcome notes) through the Gmail API. Please walk me through it in the browser, or drive the browser if you can. I'm signed in to Google as AZAVClub@gmail.com. Use only that account. Don't type passwords or complete sign-in or security prompts; stop and let me do those.

In the Google Cloud console (console.cloud.google.com):
1. Create a project named "AZAVClub apps" (or use it if it exists). No billing.
2. APIs & Services > Library: enable the Gmail API. Nothing else.
3. Google Auth Platform (also called "OAuth consent screen"):
   - Branding: app name "AZAVClub". Support and developer contact email: AZAVClub@gmail.com. Application home page: HOME_PAGE_URL. Privacy policy link: PRIVACY_URL. Authorized domain: the domain of those two URLs. Leave the logo and terms of service empty unless Google refuses without them; if so, stop and tell me.
   - Audience: External. Then Publish app so the status is In production. Google will say the app needs verification. Don't submit for verification, and don't fill in the justification or demo video.
   - Data access: add only https://www.googleapis.com/auth/gmail.send ("Send email on your behalf").
4. Clients: create an OAuth client, type Desktop app, named "AZAVClub token script". No redirect URIs.
5. Show me where the Client ID and Client secret are, or let me download the JSON. I'll copy them myself. Don't repeat the secret in your messages or save it anywhere.

Don't create service accounts or API keys, enable other APIs, add billing, or change account security settings. If a page looks different from these steps, tell me what you see and ask before guessing.

When done, confirm: Gmail API enabled; app In production with only gmail.send; a Desktop app client exists. Then stop. I'll run a token script on another computer.
```

Then, on a computer, run `server/tools/gmail_token.py CLIENT_ID CLIENT_SECRET --paste` (see its help), sign in as the club's account, and send the four lines it prints to the server.

## 3. The club's PayPal Business account (live payments)

Run this with whoever holds the club's PayPal Business login (the Treasurer or account owner), signed in themselves. This takes real money, so read each screen before confirming.

```text
I'm connecting the Arizona Audio/Video Club's PayPal Business account to the club's own web app, so members can pay dues online. Please walk me through it in the browser, or drive the browser if you can. The account holder will log in; don't type passwords or complete login or security prompts.

Site: https://developer.paypal.com, logged in with the club's PayPal Business account.

Steps:
1. Apps & Credentials: switch the toggle to Live. Create an app named "AZAVClub", type Merchant. If one exists, use it.
2. Show us where its Client ID and Secret are. We'll copy them ourselves. Don't repeat the secret in your messages or save it anywhere.
3. In the app's features, make sure it can accept payments (PayPal checkout) and that Subscriptions is on (for auto-renew). PayPal turns on many other features by default. List them all, and offer to turn off the ones the club doesn't use, especially Payouts (which sends money out of the account). Change nothing until we say which.
4. Don't set up webhooks yet, unless we give you an address for them.
5. Don't change the business profile, bank accounts, payout settings, users or permissions.

If PayPal asks for business verification or anything about money movement, stop and tell us what it says.

When done, tell us: the app name, that live credentials exist, and which features are on. Then stop.
```

Afterward, send these lines to the production server (not the proof of concept):

```text
PAYPAL_MODE=live
PAYPAL_CLIENT_ID=...
PAYPAL_SECRET=...
```

Developers should be added to the club's PayPal account as limited-role users by the account holder, not given the main login.
