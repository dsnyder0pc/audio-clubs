"""Sending email, behind one small interface.

Backends:
  outbox  keep the message in the database (OutboxEmail) for the SC app's test outbox
  gmail   send through the Gmail API with the gmail.send scope (HTTPS, since
          DigitalOcean blocks SMTP ports). See tools/gmail_token.py.
Switching to Postmark or SES later means adding a backend here, nothing else.
"""
import base64
import logging
import time
from email.message import EmailMessage

import requests
from django.conf import settings

from .models import OutboxEmail

log = logging.getLogger(__name__)
_token = {"value": None, "expires": 0}


class MailError(Exception):
    pass


def _gmail_access_token():
    if _token["value"] and _token["expires"] > time.time() + 60:
        return _token["value"]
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


def send(to, subject, body):
    """Send a plain-text email. Raises MailError if the provider refuses it."""
    backend = settings.MAIL_BACKEND
    row = OutboxEmail.objects.create(to=to, subject=subject, backend=backend,
                                     body=body if backend == "outbox" else "")
    if backend == "outbox":
        row.status = "kept"
        row.save(update_fields=["status"])
        return
    msg = EmailMessage()
    msg["To"], msg["From"], msg["Subject"] = to, settings.MAIL_FROM, subject
    msg.set_content(body)
    try:
        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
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
