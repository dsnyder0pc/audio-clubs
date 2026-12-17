# D39. Editing the website: our own screens, not a CMS

- **Status:** decided (owner, 2026-12-17); not built. Needed for the Webmaster's February event, which goes on the site after the Jan 27 meeting.

## What holds

- **Our own editing screens, not Wagtail or another CMS.** They belong to the Communications app (D3), behind roles given in the SC app (D7). The editors use computers, with a keyboard and mouse.
- **Who edits what:**
  - **Webmaster:** event announcements and event reviews.
  - **Live music editor** (a new role): the live music listings. What those listings are (club events or local performances) is still to be settled; if they're outside performances, they may need the no-endorsement line planned for dealer content.
- **Each kind of item is a short form, not a free-form page.** An event has a title, date and time, place (the usual venue by default), a short summary, the formatted text and one picture with a line describing it. Only the text box is formatted: bold, italic, links, headings, lists, quotes and inserted pictures.
- **The editor is Trix** (Basecamp, MIT), kept in `vendor/` like jsQR, with no build step, and its toolbar restyled to large buttons with words.
- **What's saved is cleaned on the server** with `nh3`, keeping only what the toolbar can make. Pictures are checked, re-encoded and resized as portraits are (D27).
- **Reviews are uploads, not pages:** the Webmaster uploads the PDF and picks its event; the server makes the cover from page 1 (`pdftoppm`, with a size limit and a timeout), files it under its year, and Past events shows "Read the review" on that event, as the newsletter does (D16).
- **The public pages stay static.** The builder in `tools/mock_site.py` moves into the server and reads from the database, and it runs whenever something is published, and each morning, so an event moves from upcoming to past the day after it. The morning run writes nothing unless a page would change.
- **At `/edit/`** (owner, 2026-12-17): a fourth path beside `/members/` and `/sc/` (D5).
- **Going public is a deliberate step** (owner, 2026-12-17): a draft saves as it's typed, so nothing is lost (D14), and only **Put it on the website** makes it public; after later changes, **Update the website**. A half-typed sentence never reaches the public site.
- **Fallback:** until the screens are ready, the Webmaster sends a Word document and the owner and an agent post it by hand.

## Why

- **Not Wagtail:** its editing screens need Django's password accounts, which this backend doesn't use (D1: no passwords), so each editor would need a second account and a second place for roles (D7). Its screens don't follow the apps' type, sizes and layout. And it adds about a dozen packages and a release every three months for volunteers to keep current. It suits sites with many free-form pages; the club needs three or four kinds of short item.
- **Trix:** a deliberately small toolbar suits editors who aren't web experts, it's actively maintained (2.1.17 fixed a security issue in March 2026), and it needs no build step.
- **Static pages:** fast, secure and well indexed by search engines (D5).

## Where it applies

Not built yet. Will cover the Communications app's editing screens, the site builder, the Webmaster and live music editor roles, and their tests (including `HostileInputTests` cases for every new endpoint, D4).
