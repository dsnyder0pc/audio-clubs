# D17. Welcome calls

- **Status:** decided (dsnyder, 2026-12-08 and 2026-12-09) and built. Since D19 (2026-12-15) a welcome call no longer starts a member's year, which starts at payment; it unlocks other members' names.

## What holds

- **Who gets a call:** someone who joins in the app pays, becomes a member at once, and then gets a friendly call from a welcome caller or officer. Members from the club's membership spreadsheet count as already welcomed (D15).
- **Welcome calls** sit on the SC app's Welcome tab, below the door, for welcome callers and officers (D38). They list everyone waiting, oldest first, with interests, phone, email and earlier calls. Each card has one main button, **Log a call**.
- **The call panel** asks how it went (Talked with them, Left a message, No answer; nothing picked at first, so a voicemail is never saved as a talk) with optional notes, seen by welcome callers and officers only. "Talked with them" welcomes the member (D19).
- **Mark as welcomed without a call** is a small link inside the call panel, for someone already welcomed in person, and asks first.
- **No one logs their own welcome call or welcomes themselves.** The server refuses it, and their own card says another caller will call them.
- **A welcome by call or by Mark as welcomed emails the member;** a welcome at a door check-in doesn't. The audit log records who welcomed them.

## Why

- **The easy, obvious path:** the welcome call is how the club meets new people before they see other members' names (D19), so it should be easy, and the shortcut visible but deliberate. The shortcut used to be a full-size button on every card, which made skipping the call look as normal as making it (ux-review 2026-12-09).

## Where it applies

`candidates`, `log_call` and `approve` in `server/club/sc_views/welcome_calls.py`; `rules.welcomed`; the call panel in `sc/index.html` and `sc/js/welcome-calls.js`; `WelcomeTests` and `OwnWelcomeCallTests` in `server/club/tests/test_welcome.py`; `tools/qa_sc_review.py` and `tools/qa_welcome.py`.
