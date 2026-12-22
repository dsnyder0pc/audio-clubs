# D42. Members write for the website, and the Webmaster decides what goes up

- **Status:** proposed (owner's direction, 2026-12-22; the details marked "proposed" are an agent's and need the owner's say). Nothing is built. Builds on D39, and changes it where noted at the end.

## The owner's direction

- **The Communications app is the website, with editing.** Virtually every page can be edited by one or more people in the club.
- **Any signed-in, approved member may contribute.** Every edit waits for the Webmaster, who approves it, schedules it, or sends it back with feedback. The Webmaster has editorial control over what goes up and when.
- **An edit covers one page.** Only the Webmaster, or the Site admin where code is needed, adds a top-level section.
- **A member can start a regular column,** such as a weekly one about what they're doing in the hobby. The Webmaster approves each piece and can schedule them, such as one every Sunday.
- **Some pages keep themselves,** such as the newsletter archive, and nobody edits them. The home page may be another exception.
- **Two audiences.** Visitors and search engines get a fairly static site, plus meeting announcements and teasers for the newest newsletter and event write-ups. Signed-in members also get more content, more of it written by members.
- **Newsletters:** visitors see the first few pages of the newest issue, or a summary. Members read every issue in full.

## Proposed: three kinds of page

| Kind | Examples | Who changes it |
| --- | --- | --- |
| **Keeps itself** | Newsletter archive, calendar, Steering Committee list, past events list, the list of columns | Nobody. Built from the club's records. |
| **Short form** | An event, a write-up of an event, a listing on Local resources | Any member suggests; the Webmaster decides |
| **Written page** | About the club, Local resources' introduction, a how-to, a piece in a column | Any member suggests; the Webmaster decides |

- **The home page** is built from the next meeting, the newest newsletter and the newest write-up. Only the Webmaster changes its few lines of welcome text.
- **Facts stay out of written text.** Dues, the next meeting's date and officers' names come from the club's records, even on a page someone can edit, so an edit can't make them wrong.
- **Locked pages:** the privacy page and the bylaws. The SC approves those words.

## Proposed: who sees what

- **Each page is for "Everyone" or "Members only".** New member writing starts as Members only. The Webmaster can make a piece public, only if its author agreed to that when sending it in, because a public byline puts a member's name on the open web and today visitors see no members' names (D13).
- **"Members" here means welcomed members in good standing** (`rules.py`, as for names, D19), because bylines are names. A paid member not yet welcomed sees the public site and full newsletters.
- **Public pages stay static files. Members-only words and pictures are never in them:** the server hands those out after checking who's asking. A hidden block in a public page isn't private, since anyone can read a page's source.
- **On screen it's one website.** A signed-in member sees the same pages in the same places, plus a "For members" section in the menu. Everyone else sees "Members can read more. Sign in." Sign-in is the one the apps already share.

## Proposed: newsletters

- **The emailed link keeps opening the full issue without signing in** (D16). Many readers would be stopped by a sign-in. It can be forwarded, as a PDF can today.
- **Visitors get the first pages as a short PDF,** made by the server. The Newsletter editor picks how many when uploading (2 unless changed) and sees the result, since an early page may hold members' names or an address.
- **The archive needs sign-in.** Today its PDFs are public files, so they move to where the server checks first. Copies already saved by search engines or visitors can't be recalled.
- **The SC decides this one** (D16 leaves it open). Until then the archive stays public.

## Proposed: how an edit travels

1. **Suggest.** Each editable page has "Suggest an edit"; the members' section has "Write something". Both open at `/edit/`. The draft saves as it's typed (D14).
2. **Send to the Webmaster.** The author can add a note, and take it back until it's reviewed.
3. **Review.** The Webmaster sees the page as it will look, with what changed marked, and can fix small things first. Then one of four: **Put it on the website**, **Schedule it**, **Send it back** with a note, or **Not this time**, also with a note.
4. **The author hears the outcome,** including anything the Webmaster changed.

- **Two people editing one page:** each suggestion remembers the version it began from. If the page has changed since, the Webmaster is told and sees both. Nothing is overwritten silently.
- **Every published version is kept,** so the Webmaster can put an earlier one back.
- **Nothing goes up because nobody answered.** More than one person can hold the role, so there's cover for travel; the owner is asked to name a second. The Webmaster's own changes need no second approval, and are in the audit log (D21) like everyone's.
- **Little email.** The Webmaster gets at most one a day, only when something is waiting. Authors get one per decision. Members get none about new pieces; the newsletter can mention them.

## Proposed: columns

- A member suggests a column: a name, a line about it, and how often. The Webmaster approves it once. It appears under "Members' columns", which is a section already there, so a new column isn't a new top-level section.
- Each piece goes through the review above. Approved pieces line up, and one goes out on each of the column's days, such as Sunday at 9:00 am Arizona time. The Webmaster can reorder or hold them.
- With nothing lined up, nothing goes out, nobody is nagged, and the page never says "weekly".

## Proposed: rules for writers (the SC approves these)

- Your own words and pictures. Link to other people's articles, never copy them.
- Ask before naming or picturing someone. No one's address, phone number or email.
- Say so if you have a business interest in what you're writing about.
- No items for sale or deal tips (owner, 2026-12-16: not pursued). Businesses are listed with the no-endorsement line.
- An author can ask for a piece to come down. When someone leaves the club, their pieces stay, with the name removed if they ask.

## Security: this is the riskiest thing the project will have added

The website shares its address and sign-in with both apps. A script slipped into a member's article would run as whoever reads it, an officer included.

- Clean everything on the server when it's saved and again when it's shown (`website.clean_html`), and re-encode pictures (D27).
- Pages showing members' writing get a stricter Content-Security-Policy, with **no inline scripts**. Today's site policy allows them, and `website.py` uses three small ones, which move to files first.
- Members-only pictures are served after a check, never from the public `/files/`.
- Daily limits on suggestions and uploads per member. `HostileInputTests` for every endpoint, and a full `pen-test` before members get it.

## Proposed: build order

1. **The editor and the review,** for the Webmaster alone: events, write-ups and written pages. It replaces sending Word documents, and the February event needs it first.
2. **The members' section and newsletters:** sign-in checks, first pages for visitors, the archive once the SC agrees.
3. **Suggestions from members:** a few testers, then everyone. Try the editor on an Android phone and tablet first: D39 chose Trix for editors on computers, and members won't all be on one.
4. **Columns and their schedule.**

Each step is useful if the next one is late. All of it can be built and tried on the test site, without the club's accounts.

## What this changes in D39, once approved

- The Webmaster approves, so there is no separate Editor-in-chief role.
- Written pages join the short forms.
- Contributing is open to all welcomed members, not only "being considered", and not only from computers.

## Open

- Does the Webmaster agree to review everything, and who covers for them?
- Newsletters: first pages or a summary, and does the archive go behind sign-in? (SC)
- Which of today's public pages become members-only, if any? Proposed: only the newsletter archive.
- Does the live music editor (D39) still publish directly, or go through the Webmaster?
