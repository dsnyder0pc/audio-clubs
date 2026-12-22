"""Two people doing the same thing at the same moment (pen test, 2026-12-21). SQLite takes turns by itself, so
these run only against MariaDB, the servers' database: tools/test_mariadb.sh."""
import threading

from django.core.management import call_command
from django.db import connections
from django.test import Client, TransactionTestCase, override_settings, skipUnlessDBFeature

from club.models import AuditEntry, CheckIn, Handoff, Payment, Person, Role
from club.tests.base import last_mail

ROUNDS = 8


@skipUnlessDBFeature("has_select_for_update")
@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=True, GEOCODER="off", OSRM_URL="http://127.0.0.1:9")
class RaceTests(TransactionTestCase):
    def setUp(self):
        call_command("seed_demo", site=False, stdout=open("/dev/null", "w"))
        self.bob = Person.objects.get(email="robert.hennessey@example.com")
        self.a, self.b = (self.greeter(e) for e in ("gary.morales@example.com", "linda.park@example.com"))

    def greeter(self, email):
        Role.objects.create(person=Person.objects.get(email=email), role="greeter")
        c = Client()
        c.post("/api/auth/email", {"email": email}, content_type="application/json")
        code = last_mail()[1]
        self.assertEqual(c.post("/api/auth/code", {"email": email, "code": code}, content_type="application/json").status_code, 200)
        return c

    def together(self, *calls):
        gate, out = threading.Barrier(len(calls)), [None] * len(calls)

        def go(i, client, url, data):
            try:
                gate.wait()
                out[i] = client.post(url, data, content_type="application/json").status_code
            finally:
                connections.close_all()
        threads = [threading.Thread(target=go, args=(i, *c)) for i, c in enumerate(calls)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return sorted(x or 0 for x in out)

    def both(self, url, data):
        return self.together((self.a, url, data), (self.b, url, data))

    def test_the_same_dues_are_recorded_once(self):
        for _ in range(ROUNDS):
            Payment.objects.all().delete()
            Handoff.objects.all().delete()
            end = Person.objects.get(pk=self.bob.pk).term_end
            self.assertEqual(self.both("/api/sc/payment", {"person_id": self.bob.pk, "method": "cash"}), [200, 409])
            self.assertEqual(Payment.objects.count(), 1)
            self.assertEqual(Person.objects.get(pk=self.bob.pk).term_end.year, end.year + 1)

    def test_the_same_new_member_joins_once(self):
        for i in range(ROUNDS):
            new = {"method": "cash", "join": {"name": "New Person", "email": f"n{i}@example.org"}}
            self.assertEqual(self.both("/api/sc/payment", new), [200, 409])

    def test_two_payments_share_one_hand_off(self):
        ids = list(Person.objects.filter(household_of=None, lifetime=False, removed_on=None, roles=None).values_list("pk", flat=True)[:2])
        for _ in range(ROUNDS):
            Payment.objects.all().delete()
            Handoff.objects.all().delete()
            self.together(*((self.a, "/api/sc/payment", {"person_id": i, "method": "cash"}) for i in ids))
            self.assertEqual((Payment.objects.count(), Handoff.objects.count()), (2, 1))

    def test_each_person_is_checked_in_once(self):
        for _ in range(ROUNDS):
            CheckIn.objects.all().delete()
            self.both("/api/sc/checkin", {"person_id": self.bob.pk})
            self.both("/api/sc/guest", {"name": "Gus Guest"})
            self.assertEqual(CheckIn.objects.count(), 2)
        self.assertIsNone(AuditEntry.verify_chain()[1])
