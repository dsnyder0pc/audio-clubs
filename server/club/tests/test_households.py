"""Households and shared addresses and emails (D25)."""
import re
from datetime import timedelta

from django.utils import timezone

from club import rules
from club.models import AuditEntry, OutboxEmail, Person, Role
from club.tests.base import HOME, Base, last_mail


class HouseholdTests(Base):
    """One membership covers the household; only the leader adds people (DESIGN.md D25)."""
    def add(self, **data):
        return self.post("/api/household/add", {"name": "Carol Hennessey", "email": "carol.h@example.com", **data})

    def test_the_leader_adds_someone_who_gets_their_own_record_and_an_email(self):
        self.sign_in_as(self.bob)
        r = self.add(phone="602-555-0100")
        self.assertEqual(r.status_code, 200, r.content)
        carol = Person.objects.get(email="carol.h@example.com")
        self.assertEqual(carol.household_of, self.bob)
        self.assertEqual(carol.addresses, self.bob.addresses)
        self.assertEqual(rules.status(carol), rules.status(self.bob))
        self.assertFalse(rules.votes(carol))
        self.assertTrue(rules.votes(self.bob) or rules.status(self.bob) not in ("current", "soon", "grace"))
        m, code, token = last_mail()
        self.assertEqual(m.to, "carol.h@example.com")
        self.assertIn("added you to their AZAVClub membership", m.subject)
        self.assertTrue(code and token)
        self.assertEqual([x["name"] for x in r.json()["household"]["members"]], ["Carol Hennessey"])
        self.assertTrue(AuditEntry.objects.filter(action="household-add", subject=carol).exists())
        # She signs in with the code and sees whose membership hers comes with.
        self.client.post("/api/auth/signout")
        self.assertEqual(self.post("/api/auth/code", {"email": carol.email, "code": code}).status_code, 200)
        me = self.client.get("/api/me").json()["person"]
        self.assertEqual(me["household"]["leader"]["name"], self.bob.name)
        self.assertEqual(me["membership"]["household_leader"]["name"], self.bob.name)
        self.assertNotIn("renewal", me["membership"])
        self.assertEqual(self.post("/api/renew", {}).status_code, 400, "her leader renews")
        self.assertEqual(self.add(email="kid@example.com").status_code, 403, "only the leader adds people")

    def test_what_the_leader_cannot_do(self):
        self.sign_in_as(self.bob)
        other = Person.objects.exclude(pk=self.bob.pk).first()
        self.assertEqual(self.add(email=other.email).status_code, 409)
        self.assertTrue(self.add(name="Kim Hennessey", email=self.bob.email).json()["shared"], "his own address: they share it")
        self.assertEqual(self.add(name="x").status_code, 400)
        self.assertEqual(self.add(email="not an email").status_code, 400)
        frank = Person.objects.get(email="frank.delgado@example.com")  # lapsed
        self.client.post("/api/auth/signout")
        self.sign_in_as(frank)
        self.assertEqual(self.add().status_code, 400, "renew first")

    def test_removing_someone_tells_them_and_ends_their_membership(self):
        self.sign_in_as(self.bob)
        self.add()
        carol = Person.objects.get(email="carol.h@example.com")
        other = Person.objects.exclude(pk__in=[self.bob.pk, carol.pk]).first()
        self.assertEqual(self.post("/api/household/remove", {"id": other.pk}).status_code, 404, "not in my household")
        r = self.post("/api/household/remove", {"id": carol.pk})
        self.assertEqual(r.status_code, 200)
        carol.refresh_from_db()
        self.assertIsNone(carol.household_of)
        self.assertEqual(rules.status(carol), "none")
        self.assertEqual(last_mail()[0].to, carol.email)

    def test_household_members_get_no_reminders_and_follow_a_lifetime_leader(self):
        from club import reminders
        self.sign_in_as(self.bob)
        self.add()
        carol = Person.objects.get(email="carol.h@example.com")
        Person.objects.filter(pk=carol.pk).update(term_end=self.bob.term_end)  # say she had paid before
        self.assertNotIn(carol.pk, [p.pk for p in reminders.Person.objects.filter(household_of__isnull=True)])
        Person.objects.filter(pk=self.bob.pk).update(lifetime=True)
        carol.refresh_from_db()
        self.assertEqual(rules.status(carol), "current")
        self.assertIsNone(rules.door_verdict(carol)["renew"])

    def test_officers_move_people_and_see_the_same_home(self):
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        tom = Person.objects.get(email="tom.reyes@example.com")  # a candidate
        Person.objects.filter(pk=tom.pk).update(addresses=self.bob.addresses)
        self.sign_in_as(linda)
        cands = {c["name"]: c for c in self.client.get("/api/sc/candidates").json()["candidates"]}
        self.assertIn(self.bob.name, cands[tom.name]["same_home"])
        r = self.post(f"/api/sc/person/{tom.pk}/household", {"leader_id": self.bob.pk})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["person"]["household"]["leader"]["name"], self.bob.name)
        r = self.post("/api/sc/payment", {"person_id": tom.pk, "method": "cash"})
        self.assertEqual(r.status_code, 400, "pay on the leader's record")
        r = self.post(f"/api/sc/person/{tom.pk}/household", {"make_leader": True})
        self.assertEqual(r.status_code, 200, r.content)
        tom.refresh_from_db(); self.bob.refresh_from_db()
        self.assertIsNone(tom.household_of)
        self.assertEqual(self.bob.household_of, tom)
        self.assertEqual(tom.term_end, self.bob.term_end)
        r = self.post(f"/api/sc/person/{self.bob.pk}/household", {"leader_id": None})
        self.bob.refresh_from_db()
        self.assertIsNone(self.bob.household_of)
        self.assertEqual(self.post(f"/api/sc/person/{linda.pk}/household", {"leader_id": self.bob.pk}).status_code, 403)
        self.assertTrue(AuditEntry.objects.filter(action="household-change").count() >= 3)



class SharedEmailTests(Base):
    """A household member may use the leader's email address; they say who they are at sign-in (D25)."""

    def setUp(self):
        super().setUp()
        self.sign_in_as(self.bob)
        r = self.post("/api/household/add", {"name": "Carol Hennessey", "shared": True})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()["shared"])
        self.carol = Person.objects.get(name="Carol Hennessey")
        self.client.post("/api/auth/signout")

    def test_the_welcome_goes_to_the_shared_inbox_and_its_link_signs_her_in(self):
        self.assertIsNone(self.carol.email)
        self.assertEqual(self.carol.inbox, self.bob.email)
        m = OutboxEmail.objects.filter(subject__contains="added you").order_by("-id").first()
        self.assertEqual(m.to, self.bob.email)
        self.assertIn("both sign in with this email address", m.body)
        token = re.search(r"#link:([\w-]+)", m.body).group(1)
        self.assertEqual(self.post(f"/api/auth/link/{token}/confirm").json()["person"]["name"], "Carol Hennessey")

    def test_a_code_from_the_shared_inbox_asks_who_is_using_the_app(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        _, code, token = last_mail()
        peek = self.client.get(f"/api/auth/link/{token}").json()
        self.assertIn(" or ", peek["name"])
        r = self.post("/api/auth/code", {"email": self.bob.email, "code": code}).json()
        self.assertEqual({x["name"] for x in r["pick"]}, {self.bob.name, "Carol Hennessey"})
        self.assertFalse(self.client.get("/api/me").json()["signed_in"], "not signed in until they pick")
        other = Person.objects.exclude(pk__in=[self.bob.pk, self.carol.pk]).first()
        self.assertEqual(self.post("/api/auth/pick", {"id": other.pk}).status_code, 400)
        r = self.post("/api/auth/pick", {"id": self.carol.pk})
        self.assertEqual(r.status_code, 200)
        me = self.client.get("/api/me").json()["person"]
        self.assertEqual((me["name"], me["email"], me["shares_email"]), ("Carol Hennessey", self.bob.email, True))
        # The choice is used up: picking again from this session does nothing.
        self.assertEqual(self.post("/api/auth/pick", {"id": self.bob.pk}).status_code, 410)

    def test_the_pick_expires(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        _, code, _ = last_mail()
        self.post("/api/auth/code", {"email": self.bob.email, "code": code})
        s = self.client.session
        s["pick"]["until"] = (timezone.now() - timedelta(minutes=1)).isoformat()
        s.save()
        self.assertEqual(self.post("/api/auth/pick", {"id": self.carol.pk}).status_code, 410)

    def test_her_profile_saves_without_touching_the_shared_address_and_she_can_get_her_own(self):
        self.sign_in_as_deb()
        me = self.client.get("/api/me").json()["person"]
        self.assertEqual(self.post("/api/profile", {**me, "phone": "602-555-0101"}).status_code, 200)
        self.carol.refresh_from_db()
        self.assertIsNone(self.carol.email)
        self.assertEqual(self.carol.phone, "602-555-0101")
        self.post("/api/profile", {**me, "email": "carol.own@example.com"})
        m, code, _ = last_mail()
        self.assertEqual(m.to, "carol.own@example.com")
        self.assertEqual(self.post("/api/profile/email/confirm", {"code": code}).status_code, 200)
        self.carol.refresh_from_db()
        self.assertEqual(self.carol.email, "carol.own@example.com")
        self.assertEqual(last_mail()[0].to, self.bob.email, "the shared inbox hears about it")

    def sign_in_as_deb(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        _, code, _ = last_mail()
        self.post("/api/auth/code", {"email": self.bob.email, "code": code})
        self.post("/api/auth/pick", {"id": self.carol.pk})

    def test_one_newsletter_per_inbox_and_officers_keep_her_reachable(self):
        from club import newsletter
        ids = [p.pk for p in newsletter.recipients()]
        self.assertIn(self.bob.pk, ids)
        self.assertNotIn(self.carol.pk, ids)
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(linda)
        rec = self.client.get(f"/api/sc/person/{self.carol.pk}").json()["person"]
        self.assertEqual((rec["email"], rec["shares_email"]), (self.bob.email, True))
        # Saving her contact card with the shared address unchanged changes nothing.
        self.assertEqual(self.post(f"/api/sc/person/{self.carol.pk}/edit", {"email": self.bob.email, "phone": ""}).status_code, 200)
        self.carol.refresh_from_db()
        self.assertIsNone(self.carol.email)
        # Taking her out would leave her no way to sign in.
        self.assertEqual(self.post(f"/api/sc/person/{self.carol.pk}/household", {"leader_id": None}).status_code, 400)
        self.assertEqual(self.post(f"/api/sc/person/{self.carol.pk}/household", {"make_leader": True}).status_code, 400)


# ---------- Importing the membership spreadsheet (club/roster.py) ----------



class HouseholdAddressTests(Base):
    """A household lives at its leader's addresses (D25, owner 2026-12-16)."""

    def test_household_member_follows_leader(self):
        self.bob.addresses = HOME
        self.bob.home_lat, self.bob.home_lon = 33.6, -112.3
        self.bob.save()
        carol = Person.objects.create(name="Carol Hennessey", email="carol.h@example.com", household_of=self.bob)
        self.assertEqual(carol.addresses, HOME)
        self.assertEqual(carol.home_lat, 33.6)
        # Her own edit doesn't take: the household shares the leader's addresses.
        self.sign_in_as(carol)
        other = [{**HOME[0], "line1": "1 Elsewhere Rd"}]
        self.assertEqual(self.post("/api/profile", {"addresses": other, "phone": "602-555-0101"}).status_code, 200)
        carol.refresh_from_db()
        self.assertEqual(carol.addresses, HOME)
        self.assertEqual(carol.phone, "602-555-0101", "the rest of her profile still saves")
        # The leader's change reaches her, map point included.
        self.sign_in_as(self.bob)
        self.post("/api/profile", {"addresses": other})
        self.bob.refresh_from_db()
        self.bob.home_lat, self.bob.home_lon = 33.7, -112.1
        self.bob.save(update_fields=["home_lat", "home_lon"])  # as a map lookup saves it
        carol.refresh_from_db()
        self.assertEqual(carol.addresses[0]["line1"], "1 Elsewhere Rd")
        self.assertEqual((carol.home_lat, carol.home_lon), (33.7, -112.1))

    def test_other_saves_leave_household_alone(self):
        carol = Person.objects.create(name="Carol Hennessey", email="carol.h@example.com", household_of=self.bob)
        carol.nickname = "Cee"
        carol.save(update_fields=["nickname"])
        self.bob.term_end = rules.today()
        self.bob.save(update_fields=["term_end"])
        carol.refresh_from_db()
        self.assertEqual(carol.nickname, "Cee")
