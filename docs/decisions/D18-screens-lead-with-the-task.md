# D18. Each screen leads with what its person came to do

- **Status:** decided through the ux-reviews of 2026-12-09 (owner asked for all findings fixed), across the Members and SC apps.
- **Principle:** the thing the person came for, or anything they must fix, comes first. Anything they can't act on goes below it or goes away. The `ux-review` skill checks this on every screen and persona.
- **Members app:**
  - Renew puts the price, the auto-renew switch and the button right under the member's status; the photo and the list of benefits come after. A member whose bank payment is still clearing sees that message first and no sales pitch.
  - "Renewal due in 22 days", never "Renews in", because nothing renews by itself yet: auto-renew records the choice but isn't built (D11). Once it is, "Renews in" can return for members with it on. A lapsed member's date row reads "Ended", one in grace "Was due".
  - My Card has a Renew button when renewal is due, in grace or lapsed.
  - Join has a "Ready to join? Start here" button under its opening lines, for someone who has already decided, as well as Continue at the end.
  - A short message (toast) belongs to the screen it was shown on and clears when the member moves to another tab.
  - On the test site, the "Proof of concept" card on Profile says the members are real and only testers get email; with sample data, that the names are made up.
- **SC app:**
  - The Roles card in Settings starts with "Give someone a role", then lists each role holder once with all their roles; End role is on the person's record (D7).
  - A member's record shows the status once, as the badge, and a row with the date that matters for it (Renewal date, Member through, Ended, Paid).
  - At the door, a member who is due but still current gets **Next person** as the main button and Renew as the second; members in grace or lapsed get **Renew now** first.
  - "Member through" can't be set for someone waiting for their welcome call; the edit form says the call starts their year.
- **Where it applies:** `members/index.html`, `sc/index.html`; checked by the `ux-review` and `qa-test` skills, `tools/qa_sc_review.py` and `tools/qa_profile_autosave.py`.
