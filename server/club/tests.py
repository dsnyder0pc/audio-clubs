"""Tests for the risky parts: sign-in codes and links, payments and the door.
Run: DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 python manage.py test club"""
import json
import re
from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from club import rules
from club.models import AuditEntry, CheckIn, OutboxEmail, Payment, Person, Role, SignIn


def last_mail():
    m = OutboxEmail.objects.order_by("-id").first()
    code = re.search(r"code is (\d{6})|use this code: (\d{6})", m.body)
    token = re.search(r"#link:([\w-]+)", m.body)
    return m, (code.group(1) or code.group(2)) if code else None, token.group(1) if token else None


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=True)
class Base(TestCase):
    def setUp(self):
        call_command("seed_demo", stdout=open("/dev/null", "w"))
        self.bob = Person.objects.get(email="robert.hennessey@example.com")

    def post(self, url, data=None, **kw):
        return self.client.post(url, json.dumps(data or {}), content_type="application/json", **kw)

    def sign_in_as(self, person):
        self.post("/api/auth/email", {"email": person.email})
        _, code, _ = last_mail()
        return self.post("/api/auth/code", {"email": person.email, "code": code})


class SignInTests(Base):
    def test_code_signs_in_once(self):
        r = self.post("/api/auth/email", {"email": " Robert.Hennessey@example.com "})
        self.assertEqual(r.status_code, 200)
        m, code, token = last_mail()
        self.assertIn(code, m.subject)
        self.assertTrue(token)
        self.assertEqual(self.post("/api/auth/code", {"email": self.bob.email, "code": code}).status_code, 200)
        self.assertTrue(self.client.get("/api/me").json()["signed_in"])
        self.client.post("/api/auth/signout")
        r = self.post("/api/auth/code", {"email": self.bob.email, "code": code})
        self.assertEqual(r.status_code, 400)
        # The link from the same email died with the code.
        self.assertEqual(self.client.get(f"/api/auth/link/{token}").status_code, 410)

    def test_wrong_code_limits(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        _, code, _ = last_mail()
        wrong = f"{(int(code) + 1) % 10**6:06d}"
        for _ in range(5):
            self.post("/api/auth/code", {"email": self.bob.email, "code": wrong})
        r = self.post("/api/auth/code", {"email": self.bob.email, "code": code})
        self.assertEqual(r.status_code, 400, "the right code must not work after 5 wrong tries")

    def test_link_peek_does_not_use_it(self):
        self.post("/api/auth/email", {"email": self.bob.email, "next": "renew"})
        _, _, token = last_mail()
        for _ in range(3):  # an email scanner fetching the page
            self.assertEqual(self.client.get(f"/api/auth/link/{token}").status_code, 200)
        r = self.post(f"/api/auth/link/{token}/confirm")
        self.assertEqual(r.json()["next"], "renew")
        self.assertEqual(self.post(f"/api/auth/link/{token}/confirm").status_code, 410)

    def test_new_request_replaces_old(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        _, old_code, old_token = last_mail()
        self.post("/api/auth/email", {"email": self.bob.email})
        self.assertEqual(self.client.get(f"/api/auth/link/{old_token}").json()["why"], "replaced")

    def test_expired(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        _, code, _ = last_mail()
        SignIn.objects.update(expires=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.post("/api/auth/code", {"email": self.bob.email, "code": code}).status_code, 400)

    def test_unknown_email_same_answer(self):
        r = self.post("/api/auth/email", {"email": "stranger@example.org"})
        self.assertEqual(r.status_code, 200)
        m, code, _ = last_mail()
        self.assertIsNone(code)
        self.assertIn("doesn't have it on file", m.body)

    def test_rate_limit(self):
        for _ in range(3):
            self.post("/api/auth/email", {"email": self.bob.email})
        self.assertEqual(self.post("/api/auth/email", {"email": self.bob.email}).status_code, 429)

    def test_csrf_enforced(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        r = c.post("/api/auth/email", json.dumps({"email": self.bob.email}), content_type="application/json")
        self.assertEqual(r.status_code, 403)


class MembershipTests(Base):
    def test_join_pretend_paypal(self):
        r = self.post("/api/join", {"name": "Margaret Ellison", "nickname": "Peggy", "email": "peggy@example.org",
                                    "interests": ["Vinyl Collecting", "Nonsense"], "auto_renew": True})
        cid = r.json()["checkout"]
        self.assertFalse(Person.objects.filter(email="peggy@example.org").exists(), "no record before payment")
        r = self.post(f"/api/pay/pretend/{cid}")
        p = Person.objects.get(email="peggy@example.org")
        self.assertEqual(p.interests, ["Vinyl Collecting"])
        self.assertEqual(rules.status(p), "candidate")  # A6 on by default
        self.assertTrue(self.client.get("/api/me").json()["signed_in"])
        self.assertEqual(Payment.objects.filter(person=p).count(), 1)
        self.assertEqual(self.post(f"/api/pay/pretend/{cid}").status_code, 200)
        self.assertEqual(Payment.objects.filter(person=p).count(), 1, "paying twice must not record twice")
        _, code, _ = last_mail()
        self.assertTrue(code, "welcome email carries a sign-in code")

    def test_join_existing_email(self):
        r = self.post("/api/join", {"name": "Bob Hennessey", "email": self.bob.email})
        self.assertEqual(r.status_code, 409)

    def test_renew_keeps_anniversary(self):
        self.sign_in_as(self.bob)
        end = self.bob.term_end
        cid = self.post("/api/renew").json()["checkout"]
        self.post(f"/api/pay/pretend/{cid}")
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.term_end, rules.add_year(end))

    def test_lapsed_renewal_starts_today(self):
        frank = Person.objects.get(email="frank.delgado@example.com")
        self.sign_in_as(frank)
        self.post(f"/api/pay/pretend/{self.post('/api/renew').json()['checkout']}")
        frank.refresh_from_db()
        self.assertEqual(frank.term_end, rules.add_year(rules.today()))


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=True)
class DoorTests(Base):
    def setUp(self):
        super().setUp()
        self.greeter = Person.objects.get(email="marjorie.tate@example.com")
        Role.objects.create(person=self.greeter, role="greeter")
        self.sign_in_as(self.greeter)

    def test_member_cannot_use_sc(self):
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.bob)
        self.assertEqual(self.post("/api/sc/checkin", {"code": self.bob.card_token}).status_code, 403)

    def test_greeter_cannot_see_member_records(self):
        self.assertEqual(self.client.get(f"/api/sc/person/{self.bob.pk}").status_code, 403)

    def test_scan(self):
        r = self.post("/api/sc/checkin", {"code": f"https://x/c/{self.bob.card_token}"}).json()
        self.assertEqual(r["person"]["name"], "Robert Hennessey")
        self.assertTrue(r["verdict"]["enter"])
        self.assertFalse(r["already"])
        self.assertTrue(self.post("/api/sc/checkin", {"code": self.bob.card_token}).json()["already"])
        self.assertTrue(self.post("/api/sc/checkin", {"code": "ZZZZ-9999"}).json()["unknown"])

    def test_lapsed_renews_at_door(self):
        frank = Person.objects.get(email="frank.delgado@example.com")
        r = self.post("/api/sc/checkin", {"person_id": frank.pk}).json()
        self.assertFalse(r["verdict"]["enter"])
        self.assertIsNone(r["checked_in_at"])
        r = self.post("/api/sc/payment", {"person_id": frank.pk, "method": "check", "check_number": "1042"}).json()
        self.assertTrue(r["checkin"]["verdict"]["enter"])
        self.assertTrue(CheckIn.objects.filter(person=frank).exists())

    def test_guests(self):
        self.assertEqual(self.post("/api/sc/guest", {"name": "Jane Whitaker"}).json()["kind"], "guest")
        self.assertIn("already", self.post("/api/sc/guest", {"name": "jane whitaker"}).json())
        self.assertEqual(self.post("/api/sc/guest", {"name": "Ken Albright"}).json()["kind"], "guest-again")
        self.assertEqual(self.post("/api/sc/guest", {"name": "Floyd Toole", "kind": "speaker"}).json()["kind"], "speaker")
        self.assertIn("member", self.post("/api/sc/guest", {"name": "frank delgado"}).json())
        r = self.post("/api/sc/payment", {"join": {"name": "Ken Albright", "email": "ken@example.org"}, "method": "cash"})
        self.assertEqual(r.json()["person"]["membership"]["status"], "candidate")

    def test_audit_chain(self):
        self.post("/api/sc/checkin", {"code": self.bob.card_token})
        self.client.get("/api/sc/search?q=fra")
        entries = list(AuditEntry.objects.order_by("id"))
        self.assertGreaterEqual(len(entries), 2)
        prev = "0" * 64
        for e in entries:
            self.assertEqual(e.prev_hash, prev)
            self.assertEqual(e.compute_hash(), e.hash)
            prev = e.hash
        self.assertEqual(entries[0].actor, self.greeter)


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="sandbox", POC=True)
class PretendSwitchTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.admin, role="admin")

    def test_admin_switches_sandbox_to_pretend_and_back(self):
        from club import paypal
        self.sign_in_as(self.admin)
        self.assertEqual(self.post("/api/sc/poc/pretend-pay", {"on": True}).json()["paypal"], "pretend")
        self.assertEqual(paypal.mode(), "pretend")
        self.assertEqual(paypal.configured_mode(), "sandbox")  # orders already at PayPal still finish there
        r = self.post("/api/join", {"name": "Pat Switch", "email": "pat.switch@example.org"}).json()
        self.assertTrue(r["pretend"])
        self.assertEqual(self.post(f"/api/pay/pretend/{r['checkout']}").status_code, 200)
        self.sign_in_as(self.admin)  # paying signed this browser in as the new member
        self.assertEqual(self.post("/api/sc/poc/pretend-pay", {"on": False}).json()["paypal"], "sandbox")

    def test_member_cannot_flip_it(self):
        self.sign_in_as(self.bob)
        self.assertEqual(self.post("/api/sc/poc/pretend-pay", {"on": True}).status_code, 403)

    @override_settings(POC=False)
    def test_not_on_a_real_site(self):
        from club import paypal
        from club.models import Setting
        Setting.objects.create(key="pay_pretend", value=True)
        self.assertEqual(paypal.mode(), "sandbox")
