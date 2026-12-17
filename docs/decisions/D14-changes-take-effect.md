# D14. Changes take effect when the member makes them

- **Status:** decided (dsnyder, 2026-12-09) for all three apps; built in the Members app's Profile and the SC app's member record. Follow it on every new screen.

## What holds

- **A change applies as soon as it's made,** with no extra step to save it. One action makes one change: **Done** on a card saves that card, a pill or switch applies at once, and leaving a text box saves what was typed. A change is never lost because the person went to another tab, closed the app or didn't scroll down.
- **No page-level Save button** gathering changes from several cards; each card or field saves itself. An open form for one task (logging a welcome call, recording a payment) may end with one **Save** beside **Cancel**, kept with the form, because that tap is the action. An officer changing a member's record uses the same cards as the member's own Profile (D24).
- **Say it worked, where it happened:** a short "Saved." or the change visibly in place. If it failed, say why on that card, keep what was typed, and leave the card open.
- **Leaving with a form open** finishes it as if **Done** were tapped. If it can't be saved (a required field is empty), it stays open and says it isn't saved yet.
- Quick runs of taps may be gathered into one save after a moment, but are saved before the person leaves the screen or the app. A save never redraws a card the person is still typing in.
- **Ask first only when it's risky:** a change that's hard to undo or affects someone else asks first, in plain words saying what will happen, in the app's own panel (never the browser's `confirm()`): ending a role ("Their access ends straight away"), deleting a record, removing an address, refunding a payment. Everyday changes to one's own details never ask.
- **Changing your own email is the one everyday change that waits:** the new address takes effect only when the member types the 6-digit code sent to it, right on the contact card. Until then the old address keeps working, and afterwards it gets a notice. The confirming code can never sign anyone in (`SIGN_IN_KINDS`). The card's other changes save at once.

## Why

- **Saving at once** (2026-12-09): a member tapped **Done** after changing their address, took it as saved, and went to the Members tab. The change needed a second **Save changes** button at the bottom of a long page, which they never saw on a phone, so it was silently lost. Many members won't scroll to look for a second button.
- **Email waits for a code:** a typo would send every later sign-in code to nowhere. The code can't sign anyone in because whoever owns a mistyped address receives it.

## Where it applies

`saveProfile`, `saveSoon`, `saveNow` and `leaveProfile` in `members/js/profile.js`, `profile-live.js` and `core.js`; `openMember` and `sheetGuard` in `sc/js/membership.js` and `core.js`; `profile_save`, `email_confirm` and `email_cancel` in `server/club/member_views/profile.py`; `EmailChangeTests` in `server/club/tests/test_signin.py`; `tools/qa_profile_autosave.py` and the `ux-review` skill.
