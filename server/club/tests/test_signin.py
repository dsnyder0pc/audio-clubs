"""Sign-in: codes, links, fingerprint or face, and changing email (D1)."""
import json
import re
from datetime import timedelta
from unittest import mock

from django.contrib.sessions.models import Session
from django.test import Client, override_settings
from django.utils import timezone

from club.models import AuditEntry, OutboxEmail, Passkey, Person, SignIn
from club.tests.base import HOME, Base, last_mail


class SignInTests(Base):
    def test_staying_signed_in_counts_from_the_last_use(self):
        """244 days without using the app sign a member out; every use starts the count again (D1)."""
        start = timezone.now()
        self.sign_in_as(self.bob)
        key = self.client.cookies["azav_session"].value
        expires = lambda: (Session.objects.get(session_key=key).expire_date - start).days
        self.assertEqual(expires(), 244)
        for day in (200, 400, 600):  # opening the app now and then, well past 244 days in all
            with mock.patch("django.utils.timezone.now", return_value=start + timedelta(days=day)):
                self.assertTrue(self.client.get("/api/me").json()["signed_in"], f"day {day}")
            self.assertEqual(expires(), day + 244)
        with mock.patch("django.utils.timezone.now", return_value=start + timedelta(days=600 + 245)):
            self.assertFalse(self.client.get("/api/me").json()["signed_in"], "245 days away signs them out")

    def test_code_signs_in_once(self):
        r = self.post("/api/auth/email", {"email": " Robert.Hennessey@example.com "})
        self.assertEqual(r.status_code, 200)
        m, code, token = last_mail()
        self.assertNotIn(code, m.subject)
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



@override_settings(EMAIL_REQUESTS_PER_15_MIN=100)  # this test asks for more codes than a person would
class SignOutEverywhereElseTests(Base):
    """Profile's "Sign out everywhere else" (D1): for a library or a friend's computer left signed in."""

    def other_device(self, person):
        c = Client()
        c.post("/api/auth/email", json.dumps({"email": person.email}), content_type="application/json")
        _, code, _ = last_mail()
        c.post("/api/auth/code", json.dumps({"email": person.email, "code": code}), content_type="application/json")
        return c

    def test_other_devices_are_signed_out_and_this_one_stays(self):
        library, tablet = self.other_device(self.bob), self.other_device(self.bob)
        Passkey.objects.create(person=self.bob, credential_id=b"k1", credential_id_b64="azE", public_key=b"x", sign_count=0, device="Pixel")
        self.sign_in_as(self.bob)
        self.assertTrue(library.get("/api/me").json()["signed_in"])
        self.assertEqual(self.post("/api/auth/signout-others").status_code, 200)
        self.assertTrue(self.client.get("/api/me").json()["signed_in"])  # this device stays signed in
        self.assertEqual(self.client.get("/api/finder").status_code, 200)
        for c in (library, tablet):
            self.assertFalse(c.get("/api/me").json()["signed_in"])
            self.assertEqual(c.get("/api/finder").status_code, 401)
        self.assertEqual(Passkey.objects.filter(person=self.bob).count(), 1)  # fingerprint or face stays set up
        self.assertTrue(AuditEntry.objects.filter(actor=self.bob, action="signout-others").exists())
        # Signing in again there works as usual.
        self.assertTrue(self.other_device(self.bob).get("/api/me").json()["signed_in"])

    def test_it_touches_only_this_member(self):
        linda = Person.objects.get(email="linda.park@example.com")
        hers = self.other_device(linda)
        self.sign_in_as(self.bob)
        self.post("/api/auth/signout-others")
        self.assertTrue(hers.get("/api/me").json()["signed_in"])

    def test_sessions_from_before_still_work(self):
        # Sessions made before the counter existed carry no number, and must stay signed in.
        self.sign_in_as(self.bob)
        s = self.client.session
        del s["epoch"]
        s.save()
        self.assertTrue(self.client.get("/api/me").json()["signed_in"])

    def test_needs_sign_in(self):
        self.client.post("/api/auth/signout")
        self.assertEqual(self.post("/api/auth/signout-others").status_code, 401)


class PasskeyListTests(Base):
    """Profile lists each phone or computer with fingerprint or face sign-in, each with Remove,
    for entries the member deleted on the device itself (Google Passwords, iCloud Keychain)."""
    def key(self, person, n, device="Android phone"):
        return Passkey.objects.create(person=person, credential_id=bytes([n]) * 16, credential_id_b64=f"cred-{person.pk}-{n}",
                                      public_key=b"k", device=device)

    def test_me_lists_each_device_oldest_first_with_last_used(self):
        old, new = self.key(self.bob, 1, "Android phone"), self.key(self.bob, 2, "Windows computer")
        new.last_used = timezone.now(); new.save()
        self.sign_in_as(self.bob)
        keys = self.client.get("/api/me").json()["person"]["passkeys"]
        self.assertEqual([k["id"] for k in keys], [old.pk, new.pk])
        self.assertIsNone(keys[0]["last_used"])
        self.assertEqual(keys[1]["last_used"], timezone.localdate().isoformat())
        self.assertNotIn("public_key", keys[0])

    def test_remove_only_my_own(self):
        mine = self.key(self.bob, 3)
        theirs = self.key(Person.objects.get(email="denise.rowan@example.com"), 4)
        self.sign_in_as(self.bob)
        self.assertEqual(self.post(f"/api/passkey/{theirs.pk}/delete").json()["deleted"], 0)
        self.assertTrue(Passkey.objects.filter(pk=theirs.pk).exists())
        self.assertEqual(self.post(f"/api/passkey/{mine.pk}/delete").json()["deleted"], 1)
        self.assertFalse(Passkey.objects.filter(pk=mine.pk).exists())

    def test_setup_and_removal_go_in_the_audit_log(self):
        # Who can sign in to an account is a security fact (D21, OWASP A09), added 2026-12-18.
        from types import SimpleNamespace
        self.sign_in_as(self.bob)
        self.post("/api/passkey/register/options")
        answer = SimpleNamespace(credential_id=b"new-key-1234", credential_public_key=b"pk", sign_count=0)
        with mock.patch("club.auth_views.verify_registration_response", return_value=answer):
            r = self.post("/api/passkey/register/verify", {"credential": {"id": "x"}, "device": "Pixel phone"})
        self.assertEqual(r.status_code, 200)
        added = AuditEntry.objects.filter(action="passkey-add").last()
        self.assertEqual((added.actor, added.subject, added.detail), (self.bob, self.bob, "Pixel phone"))
        theirs = self.key(Person.objects.get(email="denise.rowan@example.com"), 6)
        self.post(f"/api/passkey/{theirs.pk}/delete")
        self.assertFalse(AuditEntry.objects.filter(action="passkey-remove").exists(), "nothing removed, nothing logged")
        self.post(f"/api/passkey/{r.json()['id']}/delete")
        removed = AuditEntry.objects.filter(action="passkey-remove").last()
        self.assertEqual((removed.actor, removed.detail), (self.bob, "Pixel phone"))
        self.assertIsNone(AuditEntry.verify_chain()[1])

    def test_remove_needs_sign_in_and_post(self):
        k = self.key(self.bob, 5)
        self.assertEqual(self.post(f"/api/passkey/{k.pk}/delete").status_code, 401)
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get(f"/api/passkey/{k.pk}/delete").status_code, 405)
        self.assertTrue(Passkey.objects.filter(pk=k.pk).exists())



class EmailChangeTests(Base):
    """A new email address takes effect only after the member types the code sent to it
    (DESIGN.md D14). A typo on Profile used to send every later sign-in code to nowhere (2026-12-09)."""
    def change(self, new):
        self.sign_in_as(self.bob)
        r = self.post("/api/profile", {"email": new, "phone": "(623) 555-0000"})
        m = OutboxEmail.objects.order_by("-id").first()
        code = re.search(r"\b(\d{6})\b", m.body)
        return r, m, code.group(1) if code else None

    def test_a_new_address_waits_for_its_code(self):
        r, m, code = self.change("Bob.Typo@Exmaple.com")
        self.assertEqual(r.status_code, 200)
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.email, "robert.hennessey@example.com", "not switched yet")
        self.assertEqual(self.bob.phone, "623-555-0000", "the other changes are saved straight away")
        self.assertEqual(r.json()["person"]["email_pending"], "bob.typo@exmaple.com")
        self.assertEqual(m.to, "bob.typo@exmaple.com")
        self.assertEqual(m.subject, "Confirm your new AZAVClub email address")

    def test_the_right_code_switches_and_tells_the_old_address(self):
        _, _, code = self.change("bob.new@example.org")
        wrong = "000000" if code != "000000" else "111111"
        self.assertEqual(self.post("/api/profile/email/confirm", {"code": wrong}).status_code, 400)
        before = AuditEntry.objects.filter(action="email-changed").count()
        r = self.post("/api/profile/email/confirm", {"code": code})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["person"]["email"], "bob.new@example.org")
        self.assertIsNone(r.json()["person"]["email_pending"])
        notice = OutboxEmail.objects.order_by("-id").first()
        self.assertEqual(notice.to, "robert.hennessey@example.com")
        self.assertIn("was changed", notice.subject)
        self.assertEqual(AuditEntry.objects.filter(action="email-changed").count(), before + 1)
        self.assertEqual(self.post("/api/profile/email/confirm", {"code": code}).status_code, 400, "works once")

    def test_the_code_never_signs_anyone_in(self):
        """Whoever owns a mistyped address gets the code; it must not open Bob's account."""
        _, _, code = self.change("stranger@example.org")
        stranger = Client()
        r = stranger.post("/api/auth/code", json.dumps({"email": "stranger@example.org", "code": code}), content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertIsNone(stranger.get("/api/me").json().get("person"))

    def test_an_address_another_member_uses_is_refused(self):
        r, _, _ = self.change("gary.morales@example.com")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["field"], "email")

    def test_keeping_the_old_address_cancels_the_code(self):
        _, _, code = self.change("bob.new@example.org")
        self.assertIsNone(self.post("/api/profile/email/cancel", {}).json()["person"]["email_pending"])
        self.assertEqual(self.post("/api/profile/email/confirm", {"code": code}).status_code, 400)
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.email, "robert.hennessey@example.com")



class WelcomeCodeTests(Base):
    """The code in a welcome email works on its own, typed on the Sign in screen ("I already have a code")."""
    def test_welcome_code_signs_in(self):
        self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Wendy Welcome", "email": "wendy.welcome@example.org"})
        from club.models import Checkout
        c = Checkout.objects.order_by("-created").first()
        self.post(f"/api/pay/pretend/{c.pk}")
        m, code, _ = last_mail()
        self.assertEqual(m.subject, "Welcome to the Arizona Audio/Video Club")
        self.assertIn("I already have a code", m.body)
        self.client.post("/api/auth/signout")
        r = self.post("/api/auth/code", {"email": "wendy.welcome@example.org", "code": code})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.client.get("/api/me").json()["signed_in"])
