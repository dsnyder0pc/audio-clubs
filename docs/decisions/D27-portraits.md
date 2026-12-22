# D27. Member portraits follow the name

- **Status:** decided and built (dsnyder, 2026-12-15); on the test site. The portraits made so far are kept outside the repo.

## What holds

- **What they are:** a drawn portrait of each member, made from a selfie with the owner's Gemini image skill, all in one style: head and shoulders on the club's charcoal, with record grooves and brass level-meter bars. The drawing leaves out the room, other people and anything personal, and turns brand logos on clothing into plain ones. Only the image goes to Gemini, never a name.
- **A face counts as a name.** A portrait shows wherever the member's name shows, to the same people, and nowhere else:
  - Members app: welcomed members see it beside each name in the finder and larger in the member's panel (a lapsed member sees neither). Never on the public site or the Join page, never to new members not yet welcomed (D19), never in counts or unnamed examples, and never next to a city (D13).
  - The member's own portrait on Profile and beside their name on the Meetings tab's club card, where it never covers, crowds or shrinks the QR code.
  - SC app: wherever a name shows, including the member's record and the Welcome tab's door check-in.
  - A member taken off the roster (D26) disappears with their name. Erasing a test or duplicate record deletes its portrait. At the move to production, portraits go with their members (D15).
- **Consent, in person:** sending a selfie for the app is consent to use the portrait wherever the club uses the member's name. The owner sends each member the finished drawing and uses it only once they approve it. The person in the picture approves it, so a household leader can't send one for their spouse. Members can't hide their portrait, as they can't hide their name. To change or remove one, a member asks the webmaster or the Secretary.
- **Only the portrait role adds or takes down portraits:** the role named in `PORTRAIT_ROLE` (default `secretary`), no other officer or SC member whatever their permissions, and never members themselves. The Members app's one upload is a selfie, which only goes to the role holder (below). Its holder adds their own portrait too, an exception to D24. The role must be one that can open members' records. One role only, never a chain of fallbacks. The server decides (`portraits.keeper`, `can_picture` on the record).
- **Getting one (Profile, for a member with no portrait):** the card says portraits are appreciated but entirely optional, then: stand three or four feet back from a window that doesn't get direct sun, facing it; hold the phone or tablet at arm's length in front of your eyes and zoom until your head is about half the screen's width; email the picture to the role holder, who sends the drawing to approve before anyone sees it. On a phone or tablet with a camera, **Take a selfie** opens the device's own camera, asked for the front one (some phones may ignore that). The member sees the picture, then chooses Send, Take another or Never mind. Nothing leaves the phone until Send (owner, 2026-12-21). A computer gets the email address instead. If no one holds the role, the card isn't shown; if several do, the longest-serving one is.
- **What happens to a selfie sent in the app:** the page makes it small, the server checks it, removes anything hidden in it (such as where it was taken) and emails it to the role holder, with the member's address to reply to. The server doesn't store it, but the club's Gmail keeps a copy in Sent, like any mail, until someone deletes it. Up to 5 a day for each member. Profile then says it's on its way for 30 days, or until the portrait is added. The audit log records that one was sent, never the picture.
- **Storage:** member data, never a site asset, so never through `deploy.sh` or `assets/`. The role holder adds the approved drawing, never the selfie, on the member's record in the SC app. The server re-encodes it (removing metadata), keeps the original outside the web root for printing badges, and makes WebP sizes of about 256px and 1024px. Each file has a random name, is served only through the API to people allowed to see that name, and is backed up with the database. Adding, replacing or removing one is a `member-edit` entry in the audit log.
- **The word is "portrait"** in both apps: headings, buttons, messages and screen-reader labels. "Picture" stays only for the image file being uploaded.
- **On screen:**
  - A round thumbnail of at least 64px beside each name in a list, cropped to the face: `.face img` zooms 1.25 times about a point a third of the way down. The full square shows only in the large view. In the light theme the portrait keeps its dark background, like a framed print.
  - **Tapping a small face always shows the whole portrait, in one tap**, in both apps. Where a row opens something, the face is its own button beside the row's button. Initials with no portrait behind them aren't a button. A member without a portrait gets a quiet placeholder of the same size, so rows line up. A tappable face in a list is 56px.
  - Where a face above the name would push a screen's purpose out of view, it sits beside the name: on the club card (80px, so the name and status stay above the tab bar) and in the door result (96px, beside the status badge, so "Next person" stays in view).
  - Household lists show faces. On an SC record, the Portrait card comes after Addresses and before Areas of interest, as on Profile (D24).

## Why

- **"Portrait", not "photo"** (owner, 2026-12-16): it tells members to expect a drawing.
- **1.25 zoom** (owner, 2026-12-15, on real portraits): 1.45 cut off the top of the head and the ears. 1.25 keeps the whole head while the face is still recognizable at 64px.
- **A face is its own button** (owner, 2026-12-16): "Clicking on a small avatar should always show the Big one." Inside the row it opened the record, so the portrait took two taps.
- **The role holder's email is shown to members:** members need somewhere to send a selfie. Taking the role means agreeing to that, and the SC should know it before giving the role.
- **No card when no one holds the role:** the screen never promises what nobody will do.

## Later

- Members changing their own portrait, if the club grows to hundreds of members.
- Printed badges in full colour for clear badge holders. Printing badges for other people is running the club, so it belongs in the SC app (D3).

## Where it applies

`Person.portrait` (migration `0017`); `server/club/portraits.py` (`store`, `remove`, `may_see`, `keeper`, `contact`); `portrait` in `server/club/member_views/members.py` (`/api/portrait/<token>/<s|l>`, which answers 404 alike for a missing portrait and one the viewer may not see); `person_portrait` and `person_portrait_remove` in `server/club/sc_views/membership.py`; `portrait` in `finder`, `brief`, `person_json`, `household_json`, `roles` and `checkins`; `portrait_contact` in `/api/me`; `selfie` in `server/club/member_views/selfie.py` (`/api/selfie`) and `tools/qa_selfie.py`; the Nginx rule allowing those two uploads to be 16 MB (`ops/templates/nginx-https.conf`). Pages: `members/js/members.js`, `member-card.js` and `profile-preview.js`; `sc/js/door.js`, `membership.js` and `roles.js`. Tests: `PortraitTests` (`server/club/tests/test_portraits.py`) and the two endpoints in `HostileInputTests`. Files live in `MEDIA_ROOT/portraits` (folder 0700, files 0600, never served by Nginx), which `backup.sh` copies with the rest of `media`.
