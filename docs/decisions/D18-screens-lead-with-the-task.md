# D18. Each screen leads with what its person came to do

- **Status:** decided through the ux-reviews of 2026-12-09 (owner asked for all findings fixed), across the Members and SC apps. The `ux-review` skill checks it on every screen and persona.

## What holds

- **The principle:** what the person came for, or anything they must fix, comes first. Anything they can't act on goes below it or goes away.
- **Members app:**
  - Renew puts the price and the button right under the member's status; the photo and benefits come after. A member whose bank payment is clearing sees that first, with no sales pitch.
  - "Renewal due in 22 days", never "Renews in", because nothing renews by itself until auto-renew is built (D11). A lapsed member's date row reads "Ended", one in grace "Was due".
  - The Meetings tab has a Renew now button when renewal is due, in grace or lapsed.
  - Join has a "Ready to join? Start here" button under its opening lines, as well as Continue at the end.
  - A short message (toast) belongs to the screen it appeared on and clears when the member moves to another tab.
  - On the test site, the "Proof of concept" card on Profile says the members are real and only testers get email; with sample data, that the names are made up.
- **SC app:**
  - The Roles card starts with "Give someone a role", then lists each role holder once; End role is on the record (D7).
  - A member's record shows the status once, as the badge, with a row for the date that matters for it (Renewal date, Member through, Ended, Paid).
  - At the door, a member who is due but still current gets **Next person** as the main button and Renew second; members in grace or lapsed get Renew first.

## Where it applies

Every screen of both apps; the `ux-review` and `qa-test` skills, `tools/qa_sc_review.py` and `tools/qa_profile_autosave.py`.
