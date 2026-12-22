# D39. Editing the website: our own screens, not a CMS

> **D42 (proposed 2026-12-22) would change who approves and who may contribute.** This page holds until the owner approves it.

- **Status:** decided (owner, 2026-12-17). The site builder is built; the editing screens are not. Needed for the Webmaster's February event, which goes on the site after the Jan 27 meeting.

## What holds

- **Our own editing screens, not Wagtail or another CMS.** They belong to the Communications app (D3), behind roles given in the SC app (D7). The editors use computers, with a keyboard and mouse.
- **Who edits what:**
  - **Webmaster:** event announcements and event reviews.
  - **Editor-in-chief** (a new role): approves everything, below.
  - **Live music editor** (a new role): the live music listings. What those listings are (club events or local performances) is still to be settled; if they're outside performances, they may need the no-endorsement line planned for dealer content.
- **Each kind of item is a short form, not a free-form page.** An event has a title, date and time, place (the usual venue by default), a short summary, the formatted text and one picture with a line describing it. Only the text box is formatted: bold, italic, links, headings, lists, quotes and inserted pictures.
- **The editor is Trix** (Basecamp, MIT), kept in `vendor/` like jsQR, with no build step, and its toolbar restyled to large buttons with words.
- **What's saved is cleaned on the server** with `nh3`, keeping only what the toolbar can make. Pictures are checked, re-encoded and resized as portraits are (D27).
- **Reviews are uploads, not pages:** the Webmaster uploads the PDF and picks its event; the server makes the cover from page 1 (`pdftoppm`, with a size limit and a timeout), files it under its year, and Past events shows "Read the review" on that event, as the newsletter does (D16).
- **The public pages stay static.** The server builds them from the database (`server/club/website.py`, built 2026-12-17) whenever something is published, after a newsletter goes out, and just after midnight each day, so an event moves from upcoming to past the day after it. A build writes only pages that change.
- **At `/edit/`** (owner, 2026-12-17): a fourth path beside `/members/` and `/sc/` (D5).
- **Going public is a deliberate step** (owner, 2026-12-17): a draft saves as it's typed, so nothing is lost (D14), and only **Put it on the website** makes it public; after later changes, **Update the website**. A half-typed sentence never reaches the public site.
- **One editor approves everything (owner, 2026-12-20).** An **Editor-in-chief** role, given to one SC member the owner has picked, has editorial control and approval over every change to the website. Nothing a contributor writes goes public without them. For each submission they can:
  - **edit it**, then **publish now** or **schedule it** for a chosen day;
  - **send it back** to its author with their feedback attached, for the author to revise and resubmit.
  Each submission shows up in the Editor-in-chief's inbox: an email saying it's waiting, and a review list at `/edit/`. The author is told when it's published, scheduled or sent back.
- **Members may contribute (owner, 2026-12-20, being considered).** Any welcomed member in good standing could suggest an edit, such as a new listing on Local resources or a correction, through the same review. Contributing happens at `/edit/`, in the Communications app, never in the Members app (D3). Not yet decided: whether to open it to all members or only to the editor roles at first, and whether the Webmaster and the live music editor still publish their own items directly or go through the same review.
- **Local resources** (owner, 2026-12-20): the old site's Community page (dealers, vinyl retailers, repair work, links) moves to a Local resources page, checked listing by listing and with the no-endorsement line, before the April cutover (`ops/README.md`). It's the first content that needs the review, since its listings name local businesses and people.
- **Fallback:** until the screens are ready, the Webmaster sends a Word document and the owner and an agent post it by hand.

## Why

- **Not Wagtail:** its editing screens need Django's password accounts, which this backend doesn't use (D1: no passwords), so each editor would need a second account and a second place for roles (D7). Its screens don't follow the apps' type, sizes and layout. And it adds about a dozen packages and a release every three months for volunteers to keep current. It suits sites with many free-form pages; the club needs three or four kinds of short item.
- **Trix:** a deliberately small toolbar suits editors who aren't web experts, it's actively maintained (2.1.17 fixed a security issue in March 2026), and it needs no build step.
- **Static pages:** fast, secure and well indexed by search engines (D5).

## Where it applies

The builder: `server/club/website.py`; `SiteEvent` and `SiteDocument` in `server/club/models.py`; `build_site` and `load_site_content`; `ops/templates/site.service` and `site.timer`; the `/` and `/files/` locations in `ops/templates/nginx-https.conf`; `WebsiteTests` in `server/club/tests/test_website.py`. Still to build: the editing screens at `/edit/`, the Editor-in-chief and live music editor roles, the review list, scheduling and sending back, the Local resources page, and their tests (including `HostileInputTests` cases for every new endpoint, D4).
