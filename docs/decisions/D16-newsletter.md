# D16. Sending the monthly newsletter

- **Status:** decided (dsnyder with the President, 2026-12-09) and built.

## What holds

- **The editor uploads, the app sends:** the Newsletter editor uploads each month's PDF on the SC app's **Newsletter** tab, which only that role sees (not officers, not admin). The app emails every member in good standing a link to it on the 14th at 9:00 am Arizona time (`NEWSLETTER_DAY`, `NEWSLETTER_HOUR`).
- **Who gets it:** current members, those due soon or in the 60-day grace period, Lifetime and Industry members. Not lapsed members. No opt-out: it's the club's main way of keeping members up to date.
- **A link, not an attachment:** the email says "The January issue of the club newsletter is here", has an "Open the newsletter" button and the `NEXT_MEETING` line when set, and adds "It opens as a PDF on your phone or computer." The PDF's name has a random part, so an issue can't be found before it's sent. Nginx serves it at `/newsletters/`, marked noindex, with `Cache-Control: no-cache`.
- **The editor's screen:** this month's issue first. Next month's card appears only once this month's is uploaded or sent, so a PDF can't land in the wrong month. A late issue says so ("This issue is late. Upload it now, and it goes to 58 members on ..."). After upload: the file's own name, when it goes and to how many ("Going out within 15 minutes" once due), Open the PDF, Email me a test copy, Replace the PDF, Send it now (asks first) and Remove it (asks first). Below, the last 12 sent issues with counts.
- **Late issues:** one uploaded after its day goes out the next morning at 9, so the editor has the evening to fix a wrong file. One still waiting from an earlier month stays on screen until it goes; a month that's over can't be started late.
- **Corrections keep the link** (owner, 2026-12-09): replacing a PDF, before or after sending, keeps the same link, so everyone who opens the email gets the latest copy. The three most recent sent issues have "Replace with a corrected copy". A fix isn't emailed again, and the audit log notes it. Once an issue is going out, it can be replaced but not removed.
- **Reminders:** with nothing uploaded, the editor is emailed on the 11th and 12th at 9 (`NEWSLETTER_REMIND_DAYS`; the last says the officers are being told), the officers on the 12th, and both on the 14th that it didn't go out. Each email ends with a next step: for the editor, a button to the tab; for the officers, a suggestion to call or text and how to give the role to someone else. With no editor, officers hear from the first reminder. Reminders run only from `NEWSLETTER_START` (such as `2027-01`), set on production only, so the test site never nags the real editor.
- **Sending:** `manage.py newsletter_tick` runs every 15 minutes (`ops/templates/newsletter.timer`). Each member's copy is recorded (`NewsletterSend`), so an interrupted send never emails anyone twice. Gmail calls are paced (`util.pace`). The test site holds copies for non-testers, as for all mail (D15). Officers get the names and emails of any copy that couldn't be delivered; the editor sees only the count.
- **When the club's email is down:** three failures in a row (six after some copies went through) mean Gmail itself is down. The send stops without marking anyone, the editor's screen says "Not sent yet. The club's email isn't working", and the next run tries again.

## Why

- **Sent by the app** (the President and the owner): the editor stops sending from his own Gmail, and the club's list is always current. This is "telling people about the club", a Communications job (D3), but that app is live only from late February and sending must work from January.
- **A link:** a 5 to 10 MB PDF attached to every email is heavy and may bounce.
- **Next morning for late issues:** time to catch a wrong file.
- **Three failures mean Gmail is down:** Gmail accepts mail to addresses that don't exist (those bounce later to the club's inbox), so repeated refusals mean Gmail itself.

## Open (for the Communications app and the SC)

- **The public archive** lists an issue once its send time has passed, never before; the emailed link doesn't depend on it. Issues stay public, as on GoDaddy, until the SC decides otherwise. The SC will discuss another club's approach: part of the current issue public, the archive for signed-in members only, which needs a short public excerpt for each issue.
- Loading the old GoDaddy issues as sent but never emailed, and making each cover image from the PDF's first page.
- A newsletter-only list for non-members, if the SC approves: its own table (email, a first name at most), a confirmation email, and a one-tap unsubscribe link that deletes the row.

## Where it applies

`server/club/newsletter.py`; `server/club/sc_views/newsletter.py`; `newsletter_tick`; `ops/templates/newsletter.service` and `newsletter.timer`; the `/newsletters/` and upload locations in `ops/templates/nginx-https.conf`; `sc/js/newsletter.js`; `NewsletterTests` in `server/club/tests/test_newsletter.py`.
