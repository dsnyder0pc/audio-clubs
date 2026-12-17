# D17. Welcome calls and approval (A6)

- **Status:** decided (dsnyder, 2026-12-08 and 2026-12-09) and built. **Superseded in part by D19 (2026-12-15):** A6 is no longer on the ballot, so approval will no longer set the start of a member's year. The Welcome tab, the call panel and the rule that no one logs their own call all stay. On the test site it's on, with a note saying it shows how it will work "if members pass" A6 (the note is shown only on the test site).
- **Decision:** someone who joins in the app pays, then waits for a friendly call from a welcome caller or officer. Their 12 months start the day they're approved, not the day they paid.
  - The Welcome tab lists everyone waiting, oldest first, with their interests, phone, email and any earlier calls. Each card has one main button, **Log a call**.
  - The call panel asks how it went (talked, left a message, no answer; nothing picked at first, so a voicemail is never saved as a talk) with optional notes. After "Talked with them" the same panel offers **Approve them now**, on by default, and says when their year will run.
  - **Approve without a call** is a small link inside the call panel, for someone already welcomed in person; its confirmation says so (ux-review 2026-12-09). It used to be a full-size button on every card, which made skipping the call look as normal as making it.
  - **No one logs their own welcome call or approves themselves (2026-12-09).** The server refuses it, and their own card says another caller will call them (`OwnWelcomeCallTests`).
  - Approval emails the new member, and the audit log records who approved them.
- **Members from the club's membership sheet count as already welcomed (owner, 2026-12-09).** Only people who join in the app get the call (D15).
- **Why:** the welcome call is how the club meets new people before they see other members' names (D13), so it should be the easy, obvious path, and the shortcut should be visible but deliberate.
- **Where it applies:** `rules.apply_join_payment`, `rules.approve` and `rules.a6_on`; `candidates`, `log_call` and `approve` in `server/club/sc_views.py`; the Welcome tab and call panel in `sc/index.html`; `tools/qa_sc_review.py`.
