# D31. "My system" is shared, and checked first

- **Status:** built (owner, 2026-12-16); on the test site.

## What holds

- **Shared like a name:** the "My system" box on Profile (what a member listens on, or is working on) is shown with the member's name to welcomed members, on the Members tab and in the member panel (D32), and read-only to the SC on the member's record. It follows every rule for names (D13, D19): never to visitors or to new members before their welcome, never next to a city. Writing there is agreeing to share it, like picking an interest, and the box says so ("Other members see this with your name. Leave it blank to keep it to yourself.").
- **Checked first:** the text is refused if it holds profanity or slurs, an email address or phone number (those are shared only with their own switches), or a web link. A refused text is never changed quietly: the server keeps the saved text and says why, the message shows under the box and in a pop-up, what the member typed stays to fix, and the rest of the profile still saves (D14). Control and invisible characters are removed, and blank lines are limited to one in a row.
- **The word list** is stored as SHA-256 hashes, so the public repo doesn't spell out slurs; `server/club/wording.py` says how to add one. Each form of a word is listed on its own.
- **Formatting:** lines starting with `*`, `-` or a bullet show as a list, `1.` as a numbered list, `**two stars**` as bold and `*one star*` or `_underscores_` as italics, wherever it's shown (`sysHTML`). The text is stored as typed and escaped before formatting, so only those few tags can come out. There's no formatting tip on Profile.
- **Up to 500 characters** (`SYSTEM_MAX`, migration `0026`).
- **Officers can't edit or clear another member's text.**

## Why

- **Each word form listed separately:** stripping endings would refuse innocent words that start with a short bad one. Names like Dick and phrases like "cum laude" are left alone on purpose.
- **Officers don't edit it:** the checks keep out what the club wouldn't show, and anything else is the member's own.
- **Formatting** (owner, 2026-12-16): a tester typed their system as lines starting with `*`, and the stars showed. Members discover the formatting themselves (owner).
- **500 characters** (owner, 2026-12-16, raised from 280): so a full list of gear fits.

## Where it applies

`server/club/wording.py` (`tidy`, `problem`); `profile_save` and `SYSTEM_MAX` in `server/club/member_views/profile.py`; `system` in `_member_card` (`members.py`); `system_note` in `full` (`server/club/sc_views/common.py`); `sysHTML` in `common/app.js`. Pages: `.fc-system` in `members/js/member-card.js`; `#p-note-help`, `#p-note-err` and `sendProfile` in `members/js/profile-live.js` and `members/index.html`; the SC record in `sc/js/membership.js`. Tests: `SystemNoteTests` in `server/club/tests/test_sharing.py`, and `system_note` in `HostileInputTests`.
