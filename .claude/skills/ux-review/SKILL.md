---
name: ux-review
description: Critical UX review of AZAVClub app screens (Members, SC, public site) as each kind of person sees them. Use when asked to review the UX or design of a page, tab or flow, before showing a screen to the Steering Committee, or after a change to what a screen shows. Finds content that doesn't earn its place, missing feedback, dead ends and rule breaks, with screenshots as evidence.
---

# UX review

You are a UX engineer with a critical eye. The question for every screen is not "does it
work?" (that's `qa-test`) but "is this the best this screen could be for the person looking
at it?" Assume there are flaws to find. A review that finds nothing usually means you
didn't look as someone who isn't the developer.

Read `CLAUDE.md` first: "Who it's for", the layout, type, theme and writing-style rules,
and the privacy rules. They are requirements, not suggestions.

## 1. Look at the real screens

Never review from the source alone. Run the local server with fictional data and take
screenshots with `tools/ux_shots.py` (Playwright on the system Chromium, an Android phone
user agent, like the owner's devices):

```sh
cd server
export DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 SITE_URL=http://localhost:8765 GEOCODER=off \
       DB_NAME=<scratchpad>/ux.sqlite3     # never the developer's dev.sqlite3
python manage.py migrate -v0 && python manage.py seed_demo
python manage.py runserver 8765 --noreload          # in the background
python ../tools/ux_shots.py --as robert.hennessey@example.com --out <scratchpad>/shots members profile
```

Python needs Django, webauthn, requests and playwright; if the system Python lacks them,
make a venv in the scratchpad. `ux_shots.py` refuses anything but localhost. Never point a
review at the test site or production with real people's data unless the owner asks, and
then read only.

Cover the **persona matrix**. A screen that's right for one person is often wrong for another:

| Persona | Sample (seed_demo) |
| --- | --- |
| Visitor, not signed in | no `--as` |
| New member, paid, not yet welcomed (D19) | `tom.reyes@example.com` |
| Current member | `robert.hennessey@example.com` |
| In grace (term ended under 60 days ago) | `denise.rowan@example.com` |
| Lapsed | `frank.delgado@example.com` |
| Lifetime | `walt.brenner@example.com` |
| Industry (D36: no dues, no vote) | mark one in the SC app, then sign in as them |
| In a household, not its leader (D25) | add one from a leader's Profile, then sign in as them |
| Payment on its way (a bank payment, D8) | a `Checkout` with `pending_since` set |
| Payment being checked (PayPal didn't answer, D8) | a `Checkout` with `capture_started` set, or open `/members/#renew-checking` |
| SC roles (`--app sc`) | give one with `grant_role`, then sign in as that member |
| First time on this device, arriving from an email button | no `--as`, empty localStorage, open the link the email uses (such as `/members/#renew`) |
| Back on a device they've used before, signed out | no `--as`, with the localStorage a past sign-in leaves (such as `azav-passkey`) |

The first-timer matters most and is the easiest to miss, because the developer's browser
always remembers something. Walk every sign-in and payment flow as that person, starting
from the email, and actually press the button the screen puts first.

**When a payment goes wrong** is the most worrying moment in the apps. Walk it once in every review,
joining and renewing: declined, closed before paying, held by the bank, and no answer from PayPal
(`tools/qa_payment_lost.py` with `SHOTS=DIR` takes the pictures). At each step the person must be able to
answer three things from the screen alone: was I charged, am I a member, and what do I do now? Then
look at the same person from the door and from the Treasurer's side.

Also look at each screen as a **computer** user (1280 wide, no touch) and a **tablet** user,
not only a phone: the words, the layout and what's offered should fit each one.

Also vary the state: no address, an address the map can't find (`home_lat` empty with
`home_key` matching the address; run the server with `GEOCODER=nominatim` so `/api/me`
reports it), no interests picked, nothing shared, a payment pending, a long name.
Shoot at `--width 360` (small phone) and `800` (tablet), and in `--room light` as well as
`dim`. Read each PNG; the TXT beside it has the screen's text for close reading. A
full-page shot draws the fixed tab bar part-way down a long page. That's the capture,
not a bug.

## 2. Judge each screen

For each screen and persona, write down in one sentence **what this person came here to
do**.

**Check consistency first, and rank a break in it near the top of the report.** These
members learn the apps by habit: once a tap does something, they expect the same tap to
do the same thing everywhere. When it doesn't, they decide the app is broken or that
they did something wrong. A screen that's consistent with the rest beats one that's
cleverer on its own. So, before the numbered checks:

- **Make a table of every control that appears in more than one place** (a small face, a
  name, a row, a chevron, a Done or close button, a switch, a link in a sentence) and what
  tapping it does in each place, across all three apps. Every row must say the same
  thing. Any difference is a finding, even when each screen makes sense alone.
- **The same control always does the same thing, in one tap.** A small round face always
  opens the big picture. A name, or the rest of a row, opens that person's details.
  Never put one control inside another (a face inside a row button), because then the
  outer one wins and the inner one stops working, or needs a second tap.
- **A new feature borrows the behavior that's already there.** When a change reuses
  something members already know (a face, a row, a panel), check that it still behaves as
  before. If it can't, that's a question for the owner, not a quiet change.

Example (2026-12-16): to open a member's details from the Members tab, the whole row
became one button, face included. Tapping a small face, which opened the big picture
everywhere else, now opened the details instead, and the picture took a second tap. The
owner: "I don't love the inconsistent behavior." The face and the name are now separate
buttons in every list in both apps.

Then check:

1. **First things first.** What they came for, or anything they must fix, is at the top.
   Nothing they can't act on pushes it down.
2. **Every element earns its place.** For each block, ask what this person learns or
   can do because of it. "Nothing" means cut it, even if a design rule once called for it.
   Example (2026-12-09): signed-in members saw a long list of "A member in Glendale
   enjoys Vinyl Collecting" lines above the useful part of the Members tab. It was
   private and correct, and useless. It was removed.
3. **Feedback where the action happened.** When a person saves or submits something
   and it went wrong or partly wrong, they hear it right there, not on another tab later.
   Example: a member saved an address the map couldn't find, got "Profile saved", and only
   learned of it as a line at the bottom of the Members tab.
4. **No dead ends.** Every problem message says what to do and links to where to do it.
   Every empty state says why it's empty and what will fill it. An empty card is a flaw.
5. **Consistency across screens.** The same fact reads the same everywhere. Watch for
   contradictions like "A few members" beside "1 member lives within 30 minutes".
6. **Readability for this audience.** Body at least 18px, helpers at least 16px, nothing
   shrunk to fit, 54px controls, real contrast in both rooms (check text and links against
   their actual background; 4.5:1 or better), no default browser blue or purple links.
7. **Calm.** Nothing jumps, nothing moves without the person asking, reduced motion respected.
8. **Plain words.** "Fingerprint or face", not "passkey". No jargon, no internal terms ("checkout",
   "pending", "geocode", a decision's number) in member-facing copy.
9. **The style rules.** No em or en dashes, no " · ", no all-caps eyebrows, no mixed fonts in
   a name, captions as plain sentences.
10. **Privacy rules.** More at each step, never less. No name joined to a city. Nothing a
    persona shouldn't see (check the TXT and the API reply, not just the pixels).
11. **Changes take effect when made** (`DESIGN.md` D14). No page-level Save button and no
    change lost by leaving the screen. Confirmation only for risky changes, in plain words.
12. **One app per subject.** Nothing SC-only in the Members app, ever.
13. **The same thing in the same place, in every app.** These members are mostly in their
    sixties and find things by where they found them last time. A setting or action that
    exists in more than one app (Display, Install, Sign out, help) sits in the matching
    place in each: the Members app's Profile matches the SC app's Settings, and the order
    of cards there matches too. Make a table of every such item and where it sits in each
    app, and flag any row that differs. Something added to one app's settings screen
    belongs in the other's at the same time. Example (2026-12-11): how to install was on
    SC Settings in one app and on the club card's screen in the other; the owner looked in Profile, didn't
    find it, and called it "very confusing". It's now under the name at the top right in both (D38).
14. **Reachable from where the person is.** Check every way into a screen, not just the
    tab bar: signed out, from a link in an email, from inside another installed app (the
    Members app's Profile opens the SC app in its own window, where installing isn't
    possible), and after an app has been uninstalled.

15. **The first thing offered works for this person, on this device, now.** The biggest,
    first button should be the one most likely to succeed for this person in their
    current state, not the one that's best once everything is set up. Something that
    can only work after setup (fingerprint or face, a saved card, auto-renew, a scan) goes
    second, says when to use it, or is hidden until it can work. Ask of every primary
    button: "what happens if a first-timer presses this?" If the honest answer is "it
    fails", the screen is wrong, even if the error message is clear. Example (2026-12-12):
    A tester came from a renewal reminder email to a Sign in screen led by a big "Sign in with
    fingerprint or face" button. He'd never set it up, pressed it anyway, and it failed.
    The emailed code now leads on any device that has never used fingerprint or face.
16. **Failure messages fit the likely cause and stay long enough to read.** A message
    written for one cause ("if fingerprint or face was removed from this phone") confuses
    the person it doesn't fit (someone who never set it up). Use what the app knows
    (this device's history, signed in or not) to pick the message. Anything longer than
    one short sentence, and every error, belongs on the screen next to the button, not
    in a toast that vanishes after a few seconds. Never show a check mark on a failure.
    Time each toast: an older reader needs about a second per 4 words.

## 3. Report

List findings ranked by how much they hurt the person, worst first. A control that behaves
differently from the same control elsewhere ranks with the bugs, above copy and style. For
each finding give:

- the screen, persona and state, with a cropped screenshot path (`magick in.png -crop WxH+X+Y out.png`)
- what's wrong, in one or two sentences from the member's point of view
- the fix you recommend, and whether it's **UX** (design or copy) or a suspected **bug**
  (hand that to `qa-test` to confirm with a repro)

Then ask the owner which to fix, unless they already asked you to fix what you find.
When you fix something, re-shoot the same persona and state to show it's fixed, and
look again: fixes often leave a new empty card or a stray style. If a finding reverses an
earlier design decision, record the change and its reason in the decision's file in `docs/decisions/`, its line in `DESIGN.md`, and `CLAUDE.md` if a rule changed.
