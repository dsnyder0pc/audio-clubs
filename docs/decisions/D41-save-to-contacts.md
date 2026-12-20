# D41. Saving a fellow member to my contacts

- **Status:** built (owner, 2026-12-20); on the test site. Works on an Android phone (Pixel, Chrome). On iPhone the card comes through, but without the picture when that member is already in the iPhone's contacts (below).

## What holds

- **A button on a member's full card**, in the member panel (D32) whether opened from the Members tab or a scanned card: "Save Bob to my contacts" on a phone or tablet, "Download Bob's contact card" on a computer. It downloads a contact file (vCard 3.0) that the phone's Contacts app opens.
- **Only when they share an email address or phone number with you**, with the whole club or with you personally (D33). Someone who shares neither has no button, and the server gives no file for them, so a name and a face never leave the app on their own. It isn't shown in the Profile preview.
- **What the file holds:** the name, the portrait (as a JPEG) if there is one, the club's name as the organization, and only the email address and phone number that member sees on the card. Never a city, address, drive time, interests, My system, days free, notes or the club card code.
- **Who gets one:** a welcomed member in good standing, for a member the Members tab shows them (D19). Anyone else, a made-up id, or a member who shares nothing gets the same plain 404. Each file is in the audit log as `contact-save`, saying what it held ("phone, picture").
- **Consent is part of sharing:** a line under the sharing switches on Profile says "Members you share your email address or phone number with can save it, with your name and picture, to their own contacts." The one-member switches in the member panel say the same. There is no separate switch.
- **A saved contact is the other member's copy.** It isn't updated or taken back if the member later stops sharing or leaves the club.

## Why

- **The owner asked** for a way to put a fellow member in the phone's contacts, with the name, the picture and what they share.
- **Nothing for someone who shares nothing** (owner): without an email or phone there's nothing to contact them by, and a name and face alone shouldn't leave the app.
- **One line instead of a switch** (owner): sharing an email or phone already says other members may use it.

## Where it applies

`server/club/member_views/contact_card.py` (`/api/member/<id>/contact.vcf`); the `.fc-save` button in `finderCard`, `members/js/member-card.js`; the help lines in `#share-card` and `#met-give` in `members/index.html`. Tests: `ContactCardTests` in `server/club/tests/test_contact_card.py`, and the endpoint in `HostileInputTests`. On a tester's iPhone (Safari, 2026-12-20), Safari showed Create New Contact with the name, email and phone, but no picture. A test page found why: the same portrait came through once the name, email and phone were swapped for made-up ones, and four ways of writing the picture all worked. The tester already had that member in his contacts, and iOS keeps the existing contact's picture (none) when a card matches one. A member he doesn't already have should come through with the picture. Not yet tried: a member who isn't already in the iPhone's contacts, and the Home Screen app.
