# Draft: the club app's privacy page

**Status:** the owner's decisions are in (2026-12-15); ready for the SC to review and vote on. Nothing here is on screen yet, and it shouldn't be until the erase work in question 1 is built. Once it's agreed, it becomes a page in the Members app, linked from the Join page and from Profile, and visitors can read it before they join. Questions to settle are at the end. Keep the page true: when the app changes what it keeps or who sees it, change the page the same day.

The text below is what members would read.

---

## Your information and the club app

The Arizona Audio/Video Club is a social club run by volunteers. The club app keeps only what we need to run the club and to help members meet each other. We never sell it, never share it with advertisers, and never use it for anything but the club.

### What we keep

- **Your name**, and a nickname if you give one.
- **Your email address**, so you can sign in and get club email. A phone number, if you give one.
- **Your addresses.** Your Arizona home, and a summer address if you have one.
- **Your interests**, your availability, and a short note about your system, if you add them.
- **Your picture**, if you send one. The club's Secretary turns your selfie into a drawing in the club's style, and sends it to you to approve before anyone sees it.
- **Your membership:** when you joined, each payment (the date, the amount, and cash, check or PayPal), your renewal date, and when you checked in at meetings.
- **Notes you keep** about members you've met, by scanning their club card. Only you can see them.

### What we never keep

- **Card or bank numbers.** PayPal handles every payment. The club gets only PayPal's receipt number.
- **Your fingerprint or face.** They never leave your phone. The club keeps only a code your phone uses to prove it's you.
- **Passwords.** There aren't any.

### What other members see

Once your membership starts, other members see your name, your picture, the interests you picked, and roughly how far away you live, rounded up to 5 minutes ("Under 25 minutes away").

- They **never** see your address or your city.
- Your email address, phone number and availability are shown **only if you turn them on** in Profile. All three start off.
- Someone who isn't a member yet never sees your name. A new member sees only how many members share each interest, not who they are, until a Steering Committee member has welcomed them, by a call or at their first meeting.
- Family members added to your membership are members like anyone else: they see other members, and other members see them. Your household has one vote.

### Who in the club sees more

Steering Committee members see only what their job needs. The greeter at the door sees names and whether a membership is current. Officers see members' records, including addresses and payments, to keep the membership list correct.

Every time someone opens another member's details, the app writes it down in a log: who looked, what they looked at, when, and from what internet address and browser. The Secretary reviews the log every month and brings any concerns to that month's Steering Committee meeting. Nobody can change an entry, and entries are deleted after 3 years.

### Who else handles your information

- **PayPal** takes payments made in the app.
- **Google's Gmail** sends the club's email, from the club's own address.
- **OpenStreetMap** turns your Arizona address into a point on a map, once, so the app can work out drive times. The club's server asks, sending only the address, never your name. The map point stays on the club's server.
- **Google's Gemini** makes the drawing from your selfie. The Secretary sends only the picture, never your name, with Gemini's activity history turned off.
- **DigitalOcean** runs the club's server, where everything is stored.

### Email from the club

Every paid member gets the monthly newsletter by email, and reminders when it's time to renew. We send sign-in codes when you ask for them. The club sends nothing by postal mail.

### On your phone or computer

The app keeps you signed in with a cookie, and remembers a few choices on your device, such as light or dark display and whether you've set up fingerprint or face. There are no advertising or tracking cookies.

### How long we keep things

The club keeps what the law asks it to keep, and lets go of the rest.

- **The club's books:** each payment (who paid, how much, how and when) and the dates of each membership. We keep these for 7 years, which covers what the IRS and the State of Arizona may ask to see.
- **Your contact details:** your email address, phone number, addresses, the map point for your home, your picture, your interests and your sharing choices. We keep them only while you're a member. A year after your membership ends, we erase them automatically. Your name stays with the payment records, because those are the club's books.
- **Notes other members made** after scanning your card are erased with your contact details.
- **The access log** keeps who looked at what for 3 years. Nobody can change it, so your name stays in it for that time.
- **Check-ins at meetings** are kept for 3 years.
- **Sign-in codes and links** are kept for 90 days, then deleted.

### Changing or removing your information

You can change your details, interests and sharing choices in Profile at any time. To change or remove your picture, ask the Secretary. If you leave the club, officers take you off the roster: other members no longer see you, and your club card stops working. You can also ask us to forget you: write to the club, and within 30 days we erase your contact details, addresses, picture, interests, sharing choices and the notes other members made about you. We keep only your name and your payment records (which show the years you were a member), because the IRS and Arizona law require them, and only for as long as they do.

Questions? Write to the club at the club's email address.

---

## Decisions, and what's left to build

1. **How long we keep things.** Decided by the owner (2026-12-15). The club is registered as an Arizona nonprofit corporation, so A.R.S. 10-11601 applies: it keeps a record of current members' names and addresses (the app does), minutes of members' meetings for 3 years, and its accounting records. The books (payments and membership dates, with the payer's name) are kept 7 years for the IRS. A year after someone's membership ends, everything else about them is erased automatically.
   - **To build:** the app doesn't erase former members' details yet. Today only a duplicate or test record is erased (D26). Needed: a nightly job that erases contact details, addresses, map point, picture, interests, sharing choices and card-scan notes a year after a membership ends, or a year after someone is taken off the roster, keeping the name, membership dates and payments; the same erase at once when a member asks; and deleting check-ins, access log entries and sign-in records past their time, and payments past 7 years. Nothing on this page should go live before that's built.
2. **Erasing a former member on request** (D26). Decided (owner, 2026-12-15): within 30 days of a request, the club erases everything in question 1's erase list. It keeps the name and payment records (which imply the years someone was a member), as Arizona and the IRS require, and only for the 7 years. **To build:** an officer's "Erase their details" action on the SC record, for a member who asks (the same erase as the nightly job), recorded in the access log.
3. **The access log and location.** Decided (owner, 2026-12-15): no approximate location. The log keeps the internet address, as the page says; VPNs make a looked-up city unreliable.
4. **App health reports** (D9). Decided (owner, 2026-12-15): anonymous, never naming the member. Not built yet; when it is, add a sentence to "What we keep" saying the app reports errors and where people get stuck, without their name.
5. **The club's email address and the Secretary's name** should come from the app's settings on the live page, as the portrait instructions already do.
6. **Who signs off.** Decided (owner, 2026-12-15): the SC reviews the text and votes on it; no single officer signs it, since no outside rule asks for one. The page shows the date it last changed.
7. **Pictures and Gemini.** Decided (owner, 2026-12-15): the Secretary makes drawings with Gemini's activity history turned off. The owner (the Secretary today) confirms the setting can be turned off on the account used. Even with it off, Google may hold a conversation briefly to run the service, so the page says only that history is off, not that Google keeps nothing.
8. **Reviewing the access log.** Decided (owner, 2026-12-15): the Secretary reviews it monthly and brings any concerns to that month's SC meeting (D21).
