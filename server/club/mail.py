"""Sending email, behind one small interface.

Backends:
  outbox  keep the message in the database (OutboxEmail) for the SC app's test outbox
  gmail   send through the Gmail API with the gmail.send scope (HTTPS, since
          DigitalOcean blocks SMTP ports). See tools/gmail_token.py.
Switching to Postmark or SES later means adding a backend here, nothing else.
"""
import base64
import html
import logging
import time
from email.message import EmailMessage

import requests
from django.conf import settings

from .models import OutboxEmail
from .util import pace

log = logging.getLogger(__name__)
_token = {"value": None, "expires": 0}


class MailError(Exception):
    pass


def _gmail_access_token():
    if _token["value"] and _token["expires"] > time.time() + 60:
        return _token["value"]
    pace("gmail", 0.5)
    r = requests.post("https://oauth2.googleapis.com/token", timeout=15, data={
        "client_id": settings.GMAIL_CLIENT_ID,
        "client_secret": settings.GMAIL_CLIENT_SECRET,
        "refresh_token": settings.GMAIL_REFRESH_TOKEN,
        "grant_type": "refresh_token",
    })
    if r.status_code != 200:
        # invalid_grant usually means the Gmail password changed or access was removed.
        raise MailError(f"Gmail sign-in failed ({r.status_code}): {r.text[:200]}")
    data = r.json()
    _token.update(value=data["access_token"], expires=time.time() + int(data.get("expires_in", 3600)))
    return _token["value"]


class Letter:
    """One email, written once and sent two ways: plain text, and HTML in the app's look.
    Mail programs that can't show HTML show the text (multipart/alternative).

        letter = Letter("Sally")
        letter.p("Thank you for joining.")
        letter.code("721322")
        letter.button("Open the club app", url)
        letter.small("It works once, for 7 days.")
    """
    def __init__(self, first=None):
        self.greeting = f"Hello {first}," if first else "Hello,"
        self.blocks = []

    def p(self, text):
        if text:  # an empty one is a paragraph that doesn't apply to this reader
            self.blocks.append(("p", text))
        return self

    def code(self, code, label="Your sign-in code is"):
        self.blocks.append(("code", label, code))
        return self

    def button(self, label, url):
        self.blocks.append(("button", label, url))
        return self

    def small(self, text):
        self.blocks.append(("small", text))
        return self

    def text(self):
        parts = [self.greeting]
        for b in self.blocks:
            parts.append({"p": lambda: b[1], "small": lambda: b[1], "code": lambda: f"{b[1]} {b[2]}",
                          "button": lambda: f"{b[1]}: {b[2]}"}[b[0]]())
        parts.append(CLUB)
        return "\n\n".join(parts) + "\n"

    def html(self):
        e = html.escape
        first_p = next((b[1] for b in self.blocks if b[0] == "p"), "")
        rows = [f'<p style="margin:0 0 18px">{e(self.greeting)}</p>']
        for b in self.blocks:
            if b[0] == "p":
                rows.append(f'<p style="margin:0 0 18px">{e(b[1])}</p>')
            elif b[0] == "small":
                rows.append(f'<p style="margin:0 0 18px;font-size:16px;color:{INK_2}">{e(b[1])}</p>')
            elif b[0] == "code":
                rows.append(
                    f'<p style="margin:0 0 6px;font-size:16px;color:{INK_2}">{e(b[1].removesuffix(" is"))}</p>'
                    f'<p style="margin:0 0 20px;padding:14px 18px;background:{INSET};border-radius:12px;'
                    f'font-size:34px;font-weight:700;letter-spacing:0.15em;font-variant-numeric:tabular-nums;'
                    f'color:{INK}">{e(b[2])}</p>')
            elif b[0] == "button":
                rows.append(
                    '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:4px 0 22px">'
                    f'<tr><td style="background:{BRASS};border-radius:14px">'
                    f'<a href="{e(b[2])}" style="display:inline-block;padding:15px 26px;font-size:20px;font-weight:700;'
                    f'color:{ON_BRASS};text-decoration:none;border-radius:14px">{e(b[1])}</a></td></tr></table>')
        return HTML.format(preheader=e(first_p), body="".join(rows), logo=e(f"{settings.SITE_URL}/assets/azav-logo-256.png"),
                           club=e(CLUB), sans=SANS, serif=SERIF, ink=INK, ink2=INK_2, paper=PAPER, card=CARD,
                           line=LINE, charcoal=CHARCOAL, brass_light=BRASS_LIGHT)


CLUB = "Arizona Audio/Video Club"
# The app's warm gallery palette for the body, with a Dimmed Listening Room band at the top.
PAPER, CARD, INSET, LINE = "#F6F2EB", "#FFFDF9", "#EFE9DF", "#DDD3C4"
INK, INK_2, BRASS, ON_BRASS = "#1F1B16", "#554C41", "#8C5E1A", "#FFFBF3"
CHARCOAL, BRASS_LIGHT = "#1A1D22", "#D4A359"
SANS = "'Source Sans 3',Helvetica,Arial,sans-serif"
SERIF = "Newsreader,Georgia,'Times New Roman',serif"
HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light">
<link href="https://fonts.googleapis.com/css2?family=Newsreader:opsz,wght@6..72,500&amp;family=Source+Sans+3:wght@400;700&amp;display=swap" rel="stylesheet">
</head>
<body style="margin:0;padding:0;background:{paper}">
<div style="display:none;max-height:0;overflow:hidden">{preheader}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{paper}">
<tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:560px;background:{card};border:1px solid {line};border-radius:18px;overflow:hidden">
<tr><td style="background:{charcoal};padding:18px 24px">
<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>
<td style="padding-right:14px"><img src="{logo}" width="56" height="56" alt="" style="display:block;border-radius:50%;border:0"></td>
<td style="font-family:{serif};font-size:22px;font-weight:500;color:{brass_light}">{club}</td>
</tr></table></td></tr>
<tr><td style="padding:28px 24px 10px;font-family:{sans};font-size:18px;line-height:1.55;color:{ink}">
{body}
<p style="margin:0 0 18px;font-family:{serif};font-size:20px">{club}</p>
</td></tr></table>
</td></tr></table>
</body></html>
"""


def _base(addr):
    user, _, domain = str(addr).strip().lower().partition("@")
    return f"{user.split('+', 1)[0]}@{domain}"


def allowed(to, bulk=False):
    """Whether this site may email that address: anyone where MAIL_ONLY_TO is empty; on the test site
    its testers, and for one person's mail (not bulk: the newsletter, renewal reminders) also the
    records that were there when MAIL_ALSO_RECORDS_UP_TO was set and household members leaders add."""
    if not settings.MAIL_ONLY_TO or _base(to) in {_base(a) for a in settings.MAIL_ONLY_TO}:
        return True
    if bulk or not (settings.MAIL_ALSO_RECORDS_UP_TO or settings.MAIL_ALSO_HOUSEHOLDS):
        return False
    from django.db.models import Q
    from .models import Person
    addr = str(to).strip().lower()
    q = Q()
    if settings.MAIL_ALSO_RECORDS_UP_TO:
        q |= Q(pk__lte=settings.MAIL_ALSO_RECORDS_UP_TO)
    if settings.MAIL_ALSO_HOUSEHOLDS:
        q |= Q(household_of__isnull=False)
    return Person.objects.filter(q, email=addr).exists()


def mail_scope():
    """Who the test site emails, for its screens: everyone, testers only, or testers and members."""
    if not settings.MAIL_ONLY_TO:
        return "everyone"
    return "members" if settings.MAIL_ALSO_RECORDS_UP_TO or settings.MAIL_ALSO_HOUSEHOLDS else "testers"


def send(to, subject, body, bulk=False, reply_to=None, jpeg=None):
    """Send an email. body is a Letter (text and HTML) or plain text. jpeg is a picture's bytes, to attach.
    Raises MailError if the provider refuses it. On the test site, mail to anyone but its
    testers is held: recorded as "held" and never sent (DESIGN.md D15)."""
    letter = body if isinstance(body, Letter) else None
    text = letter.text() if letter else body
    if not allowed(to, bulk):
        OutboxEmail.objects.create(to=to, subject=subject, backend=settings.MAIL_BACKEND, status="held")
        log.info("held mail to %s: not a tester on this site", to)
        return
    backend = settings.MAIL_BACKEND
    row = OutboxEmail.objects.create(to=to, subject=subject, backend=backend,
                                     body=text if backend == "outbox" else "")
    if backend == "outbox":
        row.status = "kept"
        row.save(update_fields=["status"])
        return
    msg = EmailMessage()
    msg["To"], msg["From"], msg["Subject"] = to, settings.MAIL_FROM, subject
    msg.set_content(text)
    if letter:
        msg.add_alternative(letter.html(), subtype="html")
    if reply_to:
        msg["Reply-To"] = reply_to
    if jpeg:
        msg.add_attachment(jpeg, maintype="image", subtype="jpeg", filename="selfie.jpg")
    try:
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
        pace("gmail", 0.5)
        r = requests.post("https://gmail.googleapis.com/gmail/v1/users/me/messages/send", timeout=20,
                          headers={"Authorization": f"Bearer {_gmail_access_token()}"}, json={"raw": raw})
        if r.status_code >= 300:
            raise MailError(f"Gmail refused the message ({r.status_code}): {r.text[:200]}")
        row.status = "sent"
    except (MailError, requests.RequestException) as e:
        row.status, row.error = "failed", str(e)[:1000]
        row.save(update_fields=["status", "error"])
        log.error("mail to %s failed: %s", to, e)
        raise MailError(str(e)) from e
    row.save(update_fields=["status"])


def health():
    """For the SC app: is club email connected?"""
    if settings.MAIL_BACKEND == "outbox":
        return {"backend": "outbox", "ok": True}
    try:
        _gmail_access_token()
        return {"backend": "gmail", "ok": True}
    except (MailError, requests.RequestException) as e:
        return {"backend": "gmail", "ok": False, "error": str(e)[:200]}
