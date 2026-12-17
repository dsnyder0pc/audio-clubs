"""Welcome calls and names after the welcome (D17, D19)."""
from django.utils import timezone

from club import rules
from club.models import AuditEntry, Person, Role, WelcomeCall
from club.tests.base import Base, last_mail


class OwnWelcomeCallTests(Base):
    """No one logs their own welcome call or approves themselves (DESIGN.md D7; ux-review 2026-12-09)."""

    def test_a_welcome_caller_cannot_approve_themselves(self):
        me = Person.objects.filter(awaiting_welcome=True).first()
        Role.objects.create(person=me, role="welcome_caller")
        calls = me.calls.count()
        self.sign_in_as(me)
        row = next(c for c in self.client.get("/api/sc/candidates").json()["candidates"] if c["id"] == me.pk)
        self.assertTrue(row["self"])
        self.assertEqual(self.post("/api/sc/call", {"person_id": me.pk, "outcome": "Talked with them"}).status_code, 403)
        self.assertEqual(self.post("/api/sc/approve", {"person_id": me.pk}).status_code, 403)
        me.refresh_from_db()
        self.assertTrue(me.awaiting_welcome)
        self.assertEqual(me.calls.count(), calls)
        other = Person.objects.filter(awaiting_welcome=True).exclude(pk=me.pk).first()
        self.assertEqual(self.post("/api/sc/approve", {"person_id": other.pk}).status_code, 200)



class WelcomeTests(Base):
    """D19: a new member is a full member from the day they pay, and sees other members' names once
    the club has welcomed them: a welcome call logged as "Talked with them", or a greeter checking
    them in. Only someone else's action counts, and a mistaken check-in takes its welcome back."""

    def setUp(self):
        super().setUp()
        self.tom = Person.objects.get(email="tom.reyes@example.com")
        self.caller = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.caller, role="welcome_caller")
        self.assertFalse(rules.welcomed(self.tom))
        self.end = self.tom.term_end

    def finder_as(self, p):
        self.client.cookies.clear()
        self.sign_in_as(p)
        return self.client.get("/api/finder")

    def test_talking_with_them_welcomes_them_and_leaves_their_dates_alone(self):
        self.assertEqual(self.finder_as(self.tom).json()["why"], "welcome")
        self.client.cookies.clear()
        self.sign_in_as(self.caller)
        r = self.post("/api/sc/call", {"person_id": self.tom.pk, "outcome": "Left a message"})
        self.assertFalse(r.json()["welcomed"], "a message isn't a welcome")
        self.tom.refresh_from_db()
        self.assertTrue(self.tom.awaiting_welcome)
        r = self.post("/api/sc/call", {"person_id": self.tom.pk, "outcome": "Talked with them"})
        self.assertTrue(r.json()["welcomed"])
        m, _, _ = last_mail()
        self.assertEqual(m.to, self.tom.email)
        self.assertIn("other members' names", m.body)
        self.tom.refresh_from_db()
        self.assertFalse(self.tom.awaiting_welcome)
        self.assertEqual(self.tom.approved_on, rules.today())
        self.assertEqual(self.tom.term_end, self.end, "the year still runs from payment")
        self.assertNotIn(self.tom.pk, [c["id"] for c in self.client.get("/api/sc/candidates").json()["candidates"]])
        r = self.finder_as(self.tom)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["members"])
        self.client.cookies.clear()
        self.sign_in_as(self.bob)
        self.assertIn("Tom Reyes", [m["name"] for m in self.client.get("/api/finder").json()["members"]])

    def test_a_greeter_checking_them_in_welcomes_them(self):
        self.sign_in_as(self.caller)
        r = self.post("/api/sc/checkin", {"code": self.tom.card_token}).json()
        self.assertTrue(r["verdict"]["enter"])
        self.assertTrue(r["welcomed_now"])
        self.assertTrue(r["person"]["membership"]["welcomed"])
        self.assertFalse(self.post("/api/sc/checkin", {"code": self.tom.card_token}).json()["welcomed_now"])
        self.assertTrue(AuditEntry.objects.filter(action="welcomed-at-door", subject=self.tom).exists())
        self.assertEqual(self.finder_as(self.tom).status_code, 200)

    def test_checking_yourself_in_is_not_a_welcome(self):
        Role.objects.create(person=self.tom, role="greeter")
        self.sign_in_as(self.tom)
        r = self.post("/api/sc/checkin-me").json()
        self.assertFalse(r["welcomed_now"])
        self.tom.refresh_from_db()
        self.assertTrue(self.tom.awaiting_welcome)

    def test_undoing_the_check_in_takes_its_welcome_back(self):
        self.sign_in_as(self.caller)
        cid = self.post("/api/sc/checkin", {"person_id": self.tom.pk}).json()["checkin_id"]
        self.assertEqual(self.post(f"/api/sc/checkin/{cid}/undo").status_code, 200)
        self.tom.refresh_from_db()
        self.assertTrue(self.tom.awaiting_welcome)
        self.assertIsNone(self.tom.approved_on)
        self.assertEqual(self.finder_as(self.tom).json()["why"], "welcome")

    def test_a_welcome_call_since_the_check_in_stands_when_it_is_undone(self):
        self.sign_in_as(self.caller)
        cid = self.post("/api/sc/checkin", {"person_id": self.tom.pk}).json()["checkin_id"]
        self.tom.refresh_from_db()
        WelcomeCall.objects.create(person=self.tom, by=self.caller, outcome="Talked with them")
        self.post(f"/api/sc/checkin/{cid}/undo")
        self.tom.refresh_from_db()
        self.assertFalse(self.tom.awaiting_welcome)

    def test_undoing_a_welcomed_members_check_in_changes_nothing(self):
        self.sign_in_as(self.caller)
        cid = self.post("/api/sc/checkin", {"person_id": self.bob.pk}).json()["checkin_id"]
        self.post(f"/api/sc/checkin/{cid}/undo")
        self.bob.refresh_from_db()
        self.assertFalse(self.bob.awaiting_welcome)

    def test_before_their_welcome_they_vote_renew_and_get_the_newsletter(self):
        from club import newsletter
        self.assertEqual(rules.status(self.tom), "current")
        self.assertTrue(rules.votes(self.tom))
        self.assertIn(rules.status(self.tom), newsletter.RECIPIENTS)
        s = rules.summary(self.tom)
        self.assertFalse(s["welcomed"])
        self.assertTrue(s["paid_on"])

    def test_a_household_follows_its_leader(self):
        lead = self.tom
        fam = Person.objects.create(name="Rita Reyes", email="rita.reyes@example.com", household_of=lead)
        self.assertFalse(rules.welcomed(fam))
        self.assertFalse(rules.named(fam))
        self.sign_in_as(self.caller)
        r = self.post("/api/sc/checkin", {"person_id": fam.pk}).json()
        self.assertTrue(r["welcomed_now"], "one membership: meeting either of them welcomes the household")
        lead.refresh_from_db()
        self.assertFalse(lead.awaiting_welcome)
        self.assertTrue(rules.welcomed(fam))

    def test_nobody_already_waiting_is_left_without_a_year(self):
        """The migration gives anyone waiting under the old A6 rule the year their payment bought."""
        import importlib
        from django.apps import apps
        mig = importlib.import_module("club.migrations.0020_welcome_d19")
        Person.objects.filter(pk=self.tom.pk).update(term_start=None, term_end=None)
        mig.forwards(apps, None)
        self.tom.refresh_from_db()
        paid = timezone.localtime(self.tom.paid_on).date()
        self.assertEqual((self.tom.term_start, self.tom.term_end), (paid, rules.add_year(paid)))
