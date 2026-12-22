"""Membership rules, statuses and counts (rules.py, D36)."""
import io
from datetime import date, timedelta

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from club import rules
from club.models import AuditEntry, Checkout, Payment, Person, Role
from club.tests.base import HOME, Base, last_mail


class MembershipTests(Base):
    def test_joining_needs_a_phone_number(self):
        # The welcome call needs it (owner, 2026-12-21). Someone already on file may still have none.
        for blank in ({}, {"phone": ""}, {"phone": "   "}):
            r = self.post("/api/join", {"addresses": HOME, "name": "Nell Nophone", "email": "nell@example.org", **blank})
            self.assertEqual((r.status_code, r.json()["field"], r.json()["error"]), (400, "phone", "Please enter your phone number."))
        self.assertEqual(self.post("/api/join", {"check": "email", "email": "nell@example.org"}).status_code, 200)

    def test_join_pretend_paypal(self):
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Margaret Ellison", "nickname": "Peggy", "email": "peggy@example.org",
                                    "interests": ["Vinyl Collecting", "Nonsense"], "auto_renew": True})
        cid = r.json()["checkout"]
        self.assertFalse(Person.objects.filter(email="peggy@example.org").exists(), "no record before payment")
        r = self.post(f"/api/pay/pretend/{cid}")
        p = Person.objects.get(email="peggy@example.org")
        self.assertEqual(p.interests, ["Vinyl Collecting"])
        # A full member from the day they pay, not yet welcomed (D19).
        self.assertEqual(rules.status(p), "current")
        self.assertEqual(p.term_start, rules.today())
        self.assertEqual(p.term_end, rules.add_year(rules.today()))
        self.assertTrue(rules.votes(p))
        self.assertFalse(rules.welcomed(p))
        self.assertTrue(self.client.get("/api/me").json()["signed_in"])
        self.assertEqual(Payment.objects.filter(person=p).count(), 1)
        self.assertEqual(self.post(f"/api/pay/pretend/{cid}").status_code, 200)
        self.assertEqual(Payment.objects.filter(person=p).count(), 1, "paying twice must not record twice")
        _, code, _ = last_mail()
        self.assertTrue(code, "welcome email carries a sign-in code")

    def test_join_existing_email(self):
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Bob Hennessey", "email": self.bob.email})
        self.assertEqual(r.status_code, 409)

    def test_renew_keeps_anniversary(self):
        self.sign_in_as(self.bob)
        end = self.bob.term_end
        cid = self.post("/api/renew").json()["checkout"]
        self.post(f"/api/pay/pretend/{cid}")
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.term_end, rules.add_year(end))

    def test_no_renewing_while_paid_well_ahead(self):
        """Renewing opens RENEW_WINDOW_DAYS before the renewal date (owner, 2026-12-15), so a member
        who can't remember whether they renewed can't pay a second year by mistake."""
        self.sign_in_as(self.bob)
        self.bob.term_end = rules.today() + timedelta(days=46)
        self.bob.save()
        r = self.post("/api/renew")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["why"], "paid-ahead")
        self.assertFalse(Checkout.objects.filter(person=self.bob).exists())
        self.bob.term_end = rules.today() + timedelta(days=45)
        self.bob.save()
        self.assertEqual(self.post("/api/renew").status_code, 200)
        self.assertEqual(self.client.get("/api/me").json()["renew_window"], 45)

    def test_lapsed_renewal_starts_today(self):
        frank = Person.objects.get(email="frank.delgado@example.com")
        self.sign_in_as(frank)
        self.post(f"/api/pay/pretend/{self.post('/api/renew').json()['checkout']}")
        frank.refresh_from_db()
        self.assertEqual(frank.term_end, rules.add_year(rules.today()))



class SiteSettingsTests(Base):
    def test_the_page_gets_the_next_meeting_and_club_email_from_settings(self):
        """The Join page once advertised a made-up shootout on Dec 12, the day of the SC demo (2026-12-09)."""
        with override_settings(NEXT_MEETING="Our next meeting is on Wednesday, January 27.", CLUB_EMAIL="club@example.org"):
            r = self.client.get("/api/me").json()
        self.assertEqual(r["next_meeting"], "Our next meeting is on Wednesday, January 27.")
        self.assertEqual(r["club_email"], "club@example.org")
        with override_settings(NEXT_MEETING="", CLUB_EMAIL=""):
            r = self.client.get("/api/me").json()
        self.assertEqual((r["next_meeting"], r["club_email"]), ("", ""))

    @override_settings(ZOOM_CHAT="Every Friday, 7:00 to 8:30 PM Arizona time", ZOOM_CHAT_URL="https://zoom.example.com/j/1?pwd=x")
    def test_the_zoom_link_goes_only_to_welcomed_members_in_good_standing(self):
        """D37: someone admits people by sight, so no newcomer is left in the waiting room."""
        link = lambda: self.client.get("/api/me").json()["zoom_chat_url"]
        self.assertEqual(self.client.get("/api/me").json()["zoom_chat"], "Every Friday, 7:00 to 8:30 PM Arizona time")
        self.assertEqual(link(), "")  # a visitor
        self.sign_in_as(self.bob)
        self.assertEqual(link(), "https://zoom.example.com/j/1?pwd=x")
        tom = Person.objects.get(email="tom.reyes@example.com")  # paid, not welcomed yet
        self.sign_in_as(tom)
        self.assertEqual(link(), "")
        self.sign_in_as(Person.objects.get(email="frank.delgado@example.com"))  # lapsed
        self.assertEqual(link(), "")
        from club import newsletter
        from club.models import Newsletter
        n = Newsletter(month=date(2027, 1, 1))
        body = str(newsletter.letter(n, self.bob).__dict__)
        self.assertIn("Every Friday", body)
        self.assertNotIn("zoom.example.com", body)



class MembersPathTests(Base):
    """The Members app lives at /members/ (DESIGN.md D5); every link and
    redirect the server makes must point there, not at the site root."""
    def test_sign_in_email_links_to_members(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        m, _, _ = last_mail()
        self.assertIn("http://localhost:8765/members/#link:", m.body)

    def test_payment_redirects_land_in_members(self):
        r = self.client.get("/api/pay/cancel?c=nope")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/members/#"), r["Location"])
        r = self.client.get("/api/pay/return?c=nope&token=x")
        self.assertTrue(r["Location"].startswith("/members/#"), r["Location"])



class NewMemberTermEditTests(Base):
    def test_an_officer_can_correct_a_new_members_date_and_it_doesnt_welcome_them(self):
        """Their year starts at payment (D19), so Member through is an ordinary field; editing it
        is not a welcome."""
        officer = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=officer, role="secretary")
        tom = Person.objects.get(email="tom.reyes@example.com")
        self.sign_in_as(officer)
        r = self.post(f"/api/sc/person/{tom.pk}/edit", {"term_end": "2027-06-01"})
        self.assertEqual(r.status_code, 200, r.content)
        tom.refresh_from_db()
        self.assertEqual(tom.term_end, date(2027, 6, 1))
        self.assertTrue(tom.awaiting_welcome)



class MemberCountTests(Base):
    """How many members the club has, and Industry members (DESIGN.md D36)."""
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="treasurer")
        self.sign_in_as(self.linda)

    def people(self, status="current"):
        return self.client.get(f"/api/sc/people?status={status}").json()

    def test_the_total_is_paying_lifetime_industry_and_household(self):
        everyone = [p for p in Person.objects.all() if not p.removed_on]
        good = [p for p in everyone if rules.status(p) in rules.MEMBER]
        t = self.people()["totals"]
        self.assertEqual(t["total"], len(good))
        self.assertEqual(t["total"], t["paying"] + t["lifetime"] + t["industry"] + t["household"])
        self.assertEqual(t["lifetime"], 1)  # Walt
        self.assertEqual(t["grace"], sum(rules.status(p) == "grace" for p in good))
        self.bob.test_account = True  # a tester's join on the test site isn't a member
        self.bob.save()
        t2 = self.people()["totals"]
        self.assertEqual((t2["total"], t2["test"]), (t["total"] - 1, 1))

    def test_industry_and_household_have_their_own_filters_that_add_up(self):
        self.bob.term_end = rules.today() + timedelta(days=200)
        self.bob.save()
        carol = Person.objects.create(name="Carol Hennessey", email="carol.h@example.com", household_of=self.bob)
        frank = Person.objects.get(email="frank.delgado@example.com")  # lapsed
        frank.industry = True
        frank.save()
        r = self.people("industry")
        self.assertEqual([p["id"] for p in r["people"]], [frank.pk])
        self.assertEqual([p["id"] for p in self.people("household")["people"]], [carol.pk])
        self.assertNotIn(carol.pk, [p["id"] for p in self.people("current")["people"]])
        t, c = r["totals"], r["counts"]
        self.assertEqual((t["industry"], t["household"]), (1, 1))
        self.assertEqual(t["total"] + t["test"], sum(c.get(k, 0) for k in ("current", "soon", "grace", "lifetime", "industry", "household")))
        self.assertEqual(t["paying"], sum(c.get(k, 0) for k in ("current", "soon", "grace")))

    def test_lapsed_and_removed_people_are_not_counted(self):
        before = self.people()["totals"]["total"]
        Person.objects.create(name="Never Paid", email="never.paid@example.com")
        self.assertEqual(self.people()["totals"]["total"], before)
        self.assertIn(rules.status(self.bob), rules.MEMBER)
        self.bob.removed_on = rules.today()
        self.bob.save()
        self.assertEqual(self.people()["totals"]["total"], before - 1)

    def test_an_industry_member_pays_no_dues_never_expires_and_has_no_vote(self):
        frank = Person.objects.get(email="frank.delgado@example.com")
        r = self.post(f"/api/sc/person/{frank.pk}/edit", {"industry": True})
        self.assertEqual(r.status_code, 200, r.content)
        frank.refresh_from_db()
        self.assertEqual(rules.status(frank), "industry")
        self.assertFalse(rules.votes(frank))
        self.assertTrue(rules.door_verdict(frank)["enter"])
        self.assertIsNone(rules.door_verdict(frank)["renew"])
        from club import newsletter, reminders
        self.assertIn(frank, newsletter.recipients())
        self.assertIsNone(reminders.due_stage(frank, rules.today()) if frank.term_end else None)
        self.assertIn("industry: False to True", AuditEntry.objects.filter(action="member-edit").last().detail)
        pay = self.post("/api/sc/payment", {"person_id": frank.pk, "method": "cash"})
        self.assertEqual(pay.status_code, 400)
        self.assertIn("Industry member", pay.json()["error"])
        self.assertEqual(self.post(f"/api/sc/person/{frank.pk}/edit", {"industry": "yes"}).status_code, 400)
        self.sign_in_as(frank)
        self.assertEqual(self.client.get("/api/me").json()["person"]["membership"]["status"], "industry")
        self.assertIn("Industry", self.post("/api/renew", {}).json()["error"])

    def test_lifetime_and_industry_are_never_both_on(self):
        frank = Person.objects.get(email="frank.delgado@example.com")
        edit = lambda **d: self.post(f"/api/sc/person/{frank.pk}/edit", d)
        self.assertEqual(edit(lifetime=True, industry=True).status_code, 400)
        self.assertEqual(edit(industry=True).json()["person"]["edit"]["industry"], True)
        r = edit(lifetime=True).json()["person"]
        self.assertEqual((r["edit"]["lifetime"], r["edit"]["industry"], r["membership"]["status"]), (True, False, "lifetime"))
        self.assertIn("industry: True to False", AuditEntry.objects.filter(action="member-edit").last().detail)
        r = edit(industry=True).json()["person"]
        self.assertEqual((r["edit"]["lifetime"], r["edit"]["industry"], r["membership"]["status"]), (False, True, "industry"))

    def test_an_old_paid_term_never_shows_for_lifetime_or_industry_or_their_household(self):
        """QA 2026-12-16: a household under an Industry leader read "Member through" a date long past."""
        ed = Person.objects.get(email="ed.kowalski@example.com")  # lapsed, with an old term on file
        old = ed.term_end
        ed.industry = True
        ed.save()
        kim = Person.objects.create(name="Kim Kowalski", email="kim.k@example.com", household_of=ed)
        for p in (ed, kim):
            s = rules.summary(p)
            self.assertIsNone(s["term_end"])
            self.assertNotIn("grace_end", s)
        self.assertEqual(rules.summary(kim)["status"], "current")
        ed.industry = False  # switched off: the paid term is back
        ed.save()
        self.assertEqual(rules.summary(ed)["term_end"], old.isoformat())

    def test_the_newsletter_screen_counts_test_accounts(self):
        Role.objects.create(person=self.linda, role="editor")
        self.bob.test_account = True
        self.bob.save()
        r = self.client.get("/api/sc/newsletter").json()
        self.assertEqual(r["test_recipients"], 1)

    def test_an_industry_leaders_household_is_current(self):
        frank = Person.objects.get(email="frank.delgado@example.com")
        frank.industry = True
        frank.save()
        kid = Person.objects.create(name="Sam Delgado", email="sam.d@example.com", household_of=frank)
        self.assertEqual(rules.status(kid), "current")
        self.assertEqual(rules.member_totals([frank, kid])["household"], 1)



class TestAccountTests(Base):
    """Records made on the test site are sorted, so test accounts don't move to production."""
    def run_cmd(self, *args):
        out = io.StringIO()
        call_command("test_accounts", *args, stdout=out)
        return out.getvalue()

    def test_join_on_the_test_site_is_a_test_account(self):
        cid = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Margaret Ellison", "email": "peggy@example.org"}).json()["checkout"]
        self.post(f"/api/pay/pretend/{cid}")
        self.assertIs(Person.objects.get(email="peggy@example.org").test_account, True)

    @override_settings(POC=False)
    def test_join_in_production_is_not_marked(self):
        p = Person.objects.create(name="Real Joiner", email="real@example.org")
        self.assertIsNone(p.test_account)

    def test_lists_and_sorts(self):
        self.bob.sheet_row = {"name": self.bob.name}
        self.bob.save()
        spouse = Person.objects.create(name="Spouse Hennessey", email="spouse@example.org", household_of=self.bob)
        tester = Person.objects.create(name="Test Joiner", email="tj@example.org", test_account=True)
        kid = Person.objects.create(name="Kid Joiner", email="kid@example.org", household_of=tester)
        fake = Person.objects.create(name="Test Spouse", email="bob+spouse@example.org", household_of=self.bob)
        # Sample addresses are all example.org, so let that domain pass here to see the default.
        from unittest import mock
        with mock.patch("club.management.commands.test_accounts.FAKE_DOMAINS", set()):
            out = self.run_cmd()
        to_check = out.split("Test accounts")[0]
        real = out.split("Real people")[1]
        self.assertIn("Spouse Hennessey", real, "a real member's household member counts as real")
        self.assertIn("Test Spouse", to_check, "one that looks made up is flagged")
        self.assertIn("Looks made up: a +tag address", to_check)
        fake.delete()
        out = self.run_cmd()
        self.assertIn("Kid Joiner", out.split("Test accounts")[1].split("Real people")[0], "follows a test leader")
        self.assertNotIn("@", out, "never prints email addresses")
        self.assertIn("Spouse Hennessey: real.", self.run_cmd("--keep", "SPOUSE@example.org"))
        self.assertIs(Person.objects.get(pk=spouse.pk).test_account, False)
        self.assertIn("test 2, real 1,", self.run_cmd("--count"))  # the spouse, marked
        with self.assertRaises(CommandError):
            self.run_cmd("--test", self.bob.email)  # from the spreadsheet: always moves
        with self.assertRaises(CommandError):
            self.run_cmd("--test", "nobody@example.org")
        self.run_cmd("--unsort", "kid@example.org")
        self.assertIsNone(Person.objects.get(pk=kid.pk).test_account)
