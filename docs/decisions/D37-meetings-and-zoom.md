# D37. Club meetings and the Zoom call on the Meetings tab

- **Status:** built (owner, 2026-12-16); on the test site. The Zoom button opened Zoom on the owner's Android phone, Android tablet and Windows laptop. Untested on iPhone.

## What holds

- **A "Club meetings" card** on the Meetings tab, below the door notice, so the club card and its code still come first at the door. It shows the next meeting (`NEXT_MEETING`, the same sentence visitors see) and the club's Zoom call (`ZOOM_CHAT`, such as "Every Friday, 7:00 to 8:30 PM Arizona time") with a **Join the Zoom call** button. It holds the place until the Communications app owns meetings (owner).
- **The link is for welcomed members only:** `ZOOM_CHAT_URL`, with its password, lives only in the server's settings (it must start with `https://`), never in the repo or an email. `/api/me` gives it only to welcomed members in good standing (`rules.named`). A new member not yet welcomed reads "Once the club has welcomed you, the link appears here"; a lapsed member, "Renew your membership to join the Zoom call", linking to the Renew tab. The Join page mentions the call without a link, Welcome aboard says the link comes once they're welcomed, and the newsletter email names it with no link.
- **Coming back to the app:** an installed app can stay open for days, so after five minutes or more away it asks the server again and shows a change in membership or the Zoom link (such as a welcome call) without a reload.
- **Opening Zoom:** an ordinary https link. With the Zoom app installed it opens the app; otherwise Zoom's page offers the app or the browser.
- **"Zoom call", not "Zoom chat",** in visible copy (D38). The settings keep their names.

## Why

- **A meetings card** (a tester asked): the weekly Friday call wasn't in the app, and the next meeting showed only to visitors and new members, never to members once signed in.
- **Welcomed members only** (owner): an officer admits people from the waiting room by sight, so a newcomer the club hasn't met would be left waiting, which is a poor first experience.

## Where it applies

`ZOOM_CHAT`, `ZOOM_CHAT_URL` and `NEXT_MEETING` in `server/azav/settings.py`; `me` in `server/club/auth_views.py`; `newsletter.letter`; `#meet-card` in `members/index.html` and `paintMeetings` in `members/js/server.js`. Test: `test_the_zoom_link_goes_only_to_welcomed_members_in_good_standing` in `server/club/tests/test_membership.py`.
