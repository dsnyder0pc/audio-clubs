"""What every test module shares: the sample club (seed_demo), signing in, and the last email sent."""
import json
import re

from django.core.management import call_command
from django.test import TestCase, override_settings

from club.models import OutboxEmail, Person


# A made-up address that's complete, for joining (the Join form needs one, owner 2026-12-13).
HOME = [{"line1": "1 Example Way", "city": "Sun City West", "state": "AZ", "zip": "85375"}]



def last_mail():
    m = OutboxEmail.objects.order_by("-id").first()
    code = re.search(r"code is (\d{6})|use this code: (\d{6})", m.body)
    token = re.search(r"#link:([\w-]+)", m.body)
    return m, (code.group(1) or code.group(2)) if code else None, token.group(1) if token else None



# Tests never reach the Census Bureau, and port 9 refuses at once, so drive times fall back to
# straight-line estimates instead of needing the routing engine.
@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=True, GEOCODER="off", OSRM_URL="http://127.0.0.1:9")
class Base(TestCase):
    def setUp(self):
        call_command("seed_demo", site=False, stdout=open("/dev/null", "w"))
        self.bob = Person.objects.get(email="robert.hennessey@example.com")

    def post(self, url, data=None, **kw):
        return self.client.post(url, json.dumps(data or {}), content_type="application/json", **kw)

    def sign_in_as(self, person):
        self.post("/api/auth/email", {"email": person.email})
        _, code, _ = last_mail()
        return self.post("/api/auth/code", {"email": person.email, "code": code})



def mock_today(d):
    from unittest import mock
    return mock.patch("club.rules.today", return_value=d)
