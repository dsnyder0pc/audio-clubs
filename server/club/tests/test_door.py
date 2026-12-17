"""The door: check-in, guests, and SC members checking themselves in (D6)."""
from datetime import timedelta

from django.test import override_settings
from django.utils import timezone

from club import rules
from club.models import AuditEntry, CheckIn, Checkout, Person, Role
from club.tests.base import Base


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

    def test_undo_a_mistaken_checkin(self):
        """A click on the wrong name checks someone in; the greeter takes it back (owner, 2026-12-15)."""
        r = self.post("/api/sc/checkin", {"person_id": self.bob.pk}).json()
        cid = r["checkin_id"]
        self.assertTrue(cid)
        listed = self.client.get("/api/sc/checkins").json()["checkins"]
        self.assertEqual([c["id"] for c in listed], [cid])
        self.assertEqual(self.post(f"/api/sc/checkin/{cid}/undo").status_code, 200)
        self.assertFalse(CheckIn.objects.filter(person=self.bob).exists())
        self.assertEqual(self.client.get("/api/sc/checkins").json()["checkins"], [])
        undo = AuditEntry.objects.filter(action="door-checkin-undo").get()
        self.assertEqual((undo.actor, undo.subject), (self.greeter, self.bob))
        self.assertEqual(self.post(f"/api/sc/checkin/{cid}/undo").status_code, 404)  # already gone
        # They can be checked in again, fresh.
        self.assertFalse(self.post("/api/sc/checkin", {"person_id": self.bob.pk}).json()["already"])

    def test_undo_only_today_and_only_door(self):
        old = CheckIn.objects.create(person=self.bob, kind="member", day=rules.today() - timedelta(days=2))
        self.assertEqual(self.post(f"/api/sc/checkin/{old.pk}/undo").status_code, 404)  # a past meeting's record stays
        self.assertTrue(CheckIn.objects.filter(pk=old.pk).exists())
        today = CheckIn.objects.create(person=self.bob, kind="member")
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.bob)  # a member with no SC role
        self.assertEqual(self.post(f"/api/sc/checkin/{today.pk}/undo").status_code, 403)
        self.assertTrue(CheckIn.objects.filter(pk=today.pk).exists())

    def test_undo_a_guest(self):
        r = self.post("/api/sc/guest", {"kind": "guest", "name": "Pat Visitor", "email": "pat@example.com"}).json()
        self.assertEqual(self.post(f"/api/sc/checkin/{r['checkin_id']}/undo").status_code, 200)
        self.assertEqual(AuditEntry.objects.filter(action="door-checkin-undo").get().detail, "Pat Visitor")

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
        m = r.json()["person"]["membership"]
        self.assertEqual(m["status"], "current")
        # Joining at the door checks them in, so the greeter has welcomed them in person (D19).
        self.assertTrue(r.json()["checkin"]["welcomed_now"])
        self.assertTrue(rules.welcomed(Person.objects.get(email="ken@example.org")))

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



class CheckMyselfInTests(Base):
    """Any SC member can check themselves in, even without the door role."""
    def test_sc_member_checks_self_in_once(self):
        caller = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=caller, role="welcome_caller")
        self.sign_in_as(caller)
        r = self.post("/api/sc/checkin-me")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["already"])
        self.assertTrue(CheckIn.objects.filter(person=caller, day=rules.today()).exists())
        self.assertTrue(self.post("/api/sc/checkin-me").json()["already"])
        self.assertIsNotNone(self.client.get("/api/sc/me").json()["checked_in_at"])
        # every SC role works the door now (DESIGN.md D7), so a welcome caller checks others in too
        self.assertEqual(self.post("/api/sc/checkin", {"person_id": self.bob.pk}).status_code, 200)

    def test_member_without_role_cannot(self):
        self.sign_in_as(self.bob)
        self.assertEqual(self.post("/api/sc/checkin-me").status_code, 403)



class DoorPaymentGuardTests(Base):
    """The door never takes a second payment by mistake (qa-test 2026-12-09)."""
    def setUp(self):
        super().setUp()
        self.greeter = Person.objects.get(email="gary.morales@example.com")
        Role.objects.create(person=self.greeter, role="greeter")
        self.sign_in_as(self.greeter)

    def test_the_same_renewal_twice_in_a_day_asks_first(self):
        before = self.bob.term_end
        self.assertEqual(self.post("/api/sc/payment", {"method": "cash", "person_id": self.bob.pk}).status_code, 200)
        r = self.post("/api/sc/payment", {"method": "check", "check_number": "12", "person_id": self.bob.pk})
        self.assertEqual(r.status_code, 409)
        self.assertTrue(r.json()["again"])
        self.assertIn("already recorded today", r.json()["error"])
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.term_end, before.replace(year=before.year + 1))
        # Paying for a second year on purpose still works.
        r = self.post("/api/sc/payment", {"method": "check", "check_number": "12", "person_id": self.bob.pk, "again": True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.bob.payments.count(), 2)

    def test_a_bank_payment_still_clearing_lets_them_in_and_takes_no_cash(self):
        frank = Person.objects.get(email="frank.delgado@example.com")
        Checkout.objects.create(purpose="renew", person=frank, amount=rules.dues(), pending_since=timezone.now())
        r = self.post("/api/sc/checkin", {"person_id": frank.pk}).json()
        self.assertTrue(r["verdict"]["enter"])
        self.assertTrue(r["verdict"]["pending"])
        self.assertIsNone(r["verdict"]["renew"])
        self.assertTrue(r["checked_in_at"])
        r = self.post("/api/sc/payment", {"method": "cash", "person_id": frank.pk})
        self.assertEqual(r.status_code, 409)
        self.assertIn("still processing", r.json()["error"])
        self.assertFalse(frank.payments.exists())

    def test_a_bank_join_still_clearing_is_not_joined_again_by_cash(self):
        Checkout.objects.create(purpose="join", amount=rules.dues(), pending_since=timezone.now(),
                                join_data={"name": "Nina Park", "email": "nina.park@example.com", "nickname": "",
                                           "phone": "", "addresses": [], "interests": []})
        r = self.post("/api/sc/payment", {"method": "cash", "join": {"name": "Nina Park", "email": "Nina.Park@example.com"}})
        self.assertEqual(r.status_code, 409)
        self.assertIn("still processing", r.json()["error"])
        self.assertFalse(Person.objects.filter(email="nina.park@example.com").exists())
