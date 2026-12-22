"""Hostile input, rate limits and the audit log (D4, D21)."""
from django.test import TestCase, override_settings

from club.models import AuditEntry, OutboxEmail, Person, Role, Setting
from club.tests.base import HOME, Base, last_mail


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=True,
                   EMAIL_REQUESTS_PER_15_MIN=100, EMAIL_REQUESTS_PER_HOUR_IP=100)
class AbuseLimitTests(Base):
    def test_wrong_codes_pause_code_sign_in_for_a_day(self):
        from django.conf import settings
        for _ in range(settings.CODE_FAILURES_PER_DAY // settings.CODE_ATTEMPTS):
            self.post("/api/auth/email", {"email": self.bob.email})
            for _ in range(settings.CODE_ATTEMPTS):
                self.post("/api/auth/code", {"email": self.bob.email, "code": "000000"})
        self.post("/api/auth/email", {"email": self.bob.email})
        _, code, token = last_mail()
        r = self.post("/api/auth/code", {"email": self.bob.email, "code": code})
        self.assertEqual(r.status_code, 429)   # even the right code is refused today
        self.assertEqual(self.post(f"/api/auth/link/{token}/confirm").status_code, 200)  # the link still works

    @override_settings(EMAIL_REQUESTS_PER_DAY=4)
    def test_daily_cap_per_address(self):
        codes = [self.post("/api/auth/email", {"email": self.bob.email}).status_code for _ in range(5)]
        self.assertEqual(codes, [200, 200, 200, 200, 429])

    @override_settings(UNKNOWN_EMAILS_PER_DAY=2)
    def test_strangers_get_few_emails_and_the_same_answer(self):
        before = OutboxEmail.objects.count()
        for i in range(5):
            r = self.post("/api/auth/email", {"email": f"stranger{i}@example.net"})
            self.assertEqual(r.status_code, 200)
        self.assertEqual(OutboxEmail.objects.count() - before, 2)

    def test_email_with_extra_recipients_refused(self):
        for bad in ["a,b@example.com", "a@example.com;c@example.com", '"x"@example.com', "a@b"]:
            self.assertEqual(self.post("/api/auth/email", {"email": bad}).status_code, 400, bad)



class HostileInputTests(Base):
    """Requests can come from anywhere, not just our pages. Odd shapes and
    values must get a polite 4xx (or a harmless 200), never a crash, and must
    never store anything outside the known choices."""
    POSTS = ["auth/email", "auth/code", "auth/signout-others", "passkey/register/verify", "passkey/login/verify", "join", "renew", "pay/check", "sc/checkin-me", "sc/role/grant", "sc/role/end", "sc/person/1/edit",
             "profile", "profile/email/confirm", "profile/email/cancel", "sc/checkin", "sc/guest", "sc/payment", "sc/call", "sc/approve", "sc/send-link", "sc/person/1/map-point", "sc/newsletter/upload", "sc/newsletter/test", "sc/newsletter/send-now", "sc/newsletter/remove",
             "household/add", "household/remove", "sc/person/1/household", "auth/pick", "address-check",
             "sc/person/1/remove", "sc/person/1/restore", "sc/person/1/portrait", "sc/person/1/portrait/remove",
             "met/scan", "met/1/note", "met/1/forget", "met/person/1/note", "met/person/1/share", "sc/handoff/day", "sc/handoff/1/received", "sc/checkin/1/undo", "selfie"]
    VALUES = [None, 0, -1, 1e308, True, "", [], {}, [1, "x", None], {"a": [1]}, "x" * 5000,
              "<script>alert(1)</script>", "' OR 1=1 -- ", "\x00\r\n", "1; DROP TABLE club_person"]
    KEYS = ["email", "code", "next", "credential", "name", "addresses", "interests", "sharing", "industry",
            "person_id", "method", "check_number", "join", "note", "outcome", "on", "role", "id", "phone", "since", "term_end", "lifetime", "nickname", "point", "again", "month", "file", "leader_id", "make_leader", "shared", "reason", "system_note", "texts"]

    def test_finder_needs_sign_in_and_is_read_only(self):
        self.client.post("/api/auth/signout")
        self.assertEqual(self.client.get("/api/finder").status_code, 401)
        self.assertEqual(self.post("/api/finder", {}).status_code, 405)

    def test_contact_file_needs_sign_in_and_is_read_only(self):
        # D41; the full checks are in test_contact_card.py.
        url = f"/api/member/{self.bob.pk}/contact.vcf"
        self.client.post("/api/auth/signout")
        self.assertEqual(self.client.get(url).status_code, 401)
        self.sign_in_as(self.bob)
        self.assertEqual(self.post(url, {"phone": "x"}).status_code, 405)
        for odd in ["0", "-1", "99999999999999999999", "1%0d%0aX:1", "abc", "1/../2"]:
            self.assertIn(self.client.get(f"/api/member/{odd}/contact.vcf").status_code, (403, 404), odd)

    def test_take_out_downloads_need_sign_in_and_are_read_only(self):
        # D40; the full checks are in test_takeout.py.
        for url in ["/api/sc/takeout/members.xlsx", "/api/sc/takeout/website.zip"]:
            self.client.post("/api/auth/signout")
            self.assertEqual(self.client.get(url + "?x=<script>").status_code, 401)
            self.assertEqual(self.post(url, {"file": "../../etc/passwd"}).status_code, 405)

    def test_nearby_is_read_only_and_ignores_odd_queries(self):
        self.assertEqual(self.post("/api/nearby", {"city": "x"}).status_code, 405)
        self.client.post("/api/auth/signout")
        for q in ["?limit=99999", "?city=<script>", "?me=1", "?" + "a=1&" * 500]:
            r = self.client.get("/api/nearby" + q)
            self.assertEqual(r.status_code, 200, q)
            self.assertLessEqual(len(r.json()["examples"]), 5)

    def test_capture_needs_the_matching_order(self):
        from unittest import mock
        with override_settings(PAYPAL_MODE="sandbox"), \
                mock.patch("club.paypal.create_button_order", return_value="ORD-REAL"):
            r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Hal Hostile", "email": "hal@example.org", "buttons": True}).json()
            for bad in [{"checkout": r["checkout"], "order_id": "ORD-OTHER"}, {"checkout": "nope", "order_id": "ORD-REAL"},
                        {"checkout": r["checkout"]}, {"checkout": ["x"] * 1000, "order_id": {"$ne": 1}}, {}]:
                with mock.patch("club.paypal.capture") as cap:
                    self.assertEqual(self.post("/api/pay/capture", bad).status_code, 404, bad)
                    cap.assert_not_called()
        self.assertEqual(self.client.get("/api/pay/capture").status_code, 405)

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="admin")
        self.sign_in_as(self.linda)

    def test_odd_bodies_never_crash(self):
        for ep in self.POSTS:
            for raw in [b"not json", b"[1,2]", b'"text"', b"null", b"42", b"\xff\xfe"]:
                r = self.client.post(f"/api/{ep}", raw, content_type="application/json")
                self.assertLess(r.status_code, 500, (ep, raw))


    def test_profile_keeps_only_known_choices(self):
        r = self.post("/api/profile", {"name": "Linda Park", "email": "linda.park@example.com",
                                       "interests": ["Headphones", "Headphones", "<b>x</b>", ["Vinyl Collecting"]],
                                       "addresses": ["text", {"line1": "1 Main", "city": "Mesa", "evil": "x"}],
                                       "sharing": {"email": "yes", "phone": True, "days": ["Weekends", "Caturday"],
                                                   "busy": ["x"], "extra": 1}})
        self.assertEqual(r.status_code, 200)
        p = Person.objects.get(pk=self.linda.pk)
        self.assertEqual(p.interests, ["Headphones"])
        self.assertEqual(len(p.addresses), 1)
        self.assertNotIn("evil", p.addresses[0])
        self.assertEqual(p.sharing, {"email": False, "phone": True, "days": ["Weekends"], "times": []})

    def test_csrf_required_on_every_post(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        for ep in self.POSTS:
            r = c.post(f"/api/{ep}", "{}", content_type="application/json")
            self.assertEqual(r.status_code, 403, ep)

    def test_stranger_cannot_reach_sc(self):
        self.post("/api/auth/signout")
        self.sign_in_as(self.bob)  # a member with no role
        for ep in ["sc/checkin", "sc/guest", "sc/payment", "sc/call", "sc/approve", "sc/send-link"]:
            self.assertEqual(self.post(f"/api/{ep}", {"person_id": self.bob.pk}).status_code, 403, ep)
        for ep in ["sc/people", "sc/person/1", "sc/payments", "sc/candidates", "sc/audit", "sc/poc/outbox"]:
            self.assertEqual(self.client.get(f"/api/{ep}").status_code, 403, ep)



class DailyLimitTests(Base):
    """Limits found missing by the pen test of 2026-12-18. Each is well past normal use."""

    def test_household_adds_stop_for_the_day(self):
        from club.member_views.households import HOUSEHOLD_ADDS_PER_DAY
        self.sign_in_as(self.bob)
        codes = []
        for i in range(HOUSEHOLD_ADDS_PER_DAY + 1):
            r = self.post("/api/household/add", {"name": f"Stranger Number{i}", "email": f"stranger{i}@example.net"})
            codes.append(r.status_code)
            if r.status_code == 200:  # remove again, as an abuser would, so the household cap never applies
                hid = next(h["id"] for h in r.json()["household"]["members"] if h["name"] == f"Stranger Number{i}")
                self.post("/api/household/remove", {"id": hid})
        self.assertEqual(codes, [200] * HOUSEHOLD_ADDS_PER_DAY + [429])

    def test_email_changes_stop_for_the_day(self):
        from club.member_views.profile import EMAIL_CHANGES_PER_DAY
        self.sign_in_as(self.bob)
        codes = []
        with override_settings(EMAIL_REQUESTS_PER_15_MIN=100):
            for i in range(EMAIL_CHANGES_PER_DAY + 1):
                codes.append(self.post("/api/profile", {"email": f"new{i}@example.net"}).status_code)
        self.assertEqual(codes, [200] * EMAIL_CHANGES_PER_DAY + [429])

    def test_many_home_moves_keep_the_old_map_point(self):
        from unittest import mock
        from club.member_views.profile import HOME_MOVES_PER_DAY
        self.sign_in_as(self.bob)
        with override_settings(GEOCODER="nominatim"), mock.patch("club.geo.lookup", return_value=(33.5, -112.1)) as look:
            for i in range(HOME_MOVES_PER_DAY + 2):
                r = self.post("/api/profile", {"addresses": [{"line1": f"{100 + i} W Test Rd", "city": "Mesa", "state": "AZ", "zip": "85201"}]})
                self.assertEqual(r.status_code, 200)  # the address itself always saves
            self.assertEqual(look.call_count, HOME_MOVES_PER_DAY)
            # Saving something else doesn't count as a move.
            self.post("/api/profile", {"nickname": "Bobby"})
        self.assertEqual(Person.objects.get(pk=self.bob.pk).addresses[0]["line1"], f"{100 + HOME_MOVES_PER_DAY + 1} W Test Rd")

    def test_a_failed_lookup_is_retried_without_counting_as_moves(self):
        # A normal member: one new address, the map lookup times out, then they keep using Profile.
        from unittest import mock
        self.sign_in_as(self.bob)
        addr = [{"line1": "200 W Retry Rd", "city": "Mesa", "state": "AZ", "zip": "85201"}]
        with override_settings(GEOCODER="nominatim"):
            with mock.patch("club.geo.lookup", side_effect=TimeoutError):
                self.post("/api/profile", {"addresses": addr})
                for nick in ["Bobby", "Rob", "Robert", "Bob", "B", "Bo"]:  # more saves than the daily limit
                    self.post("/api/profile", {"nickname": nick})
            with mock.patch("club.geo.lookup", return_value=(33.4, -111.8)) as look:
                self.post("/api/profile", {"nickname": "Bob"})
                look.assert_called_once()  # still retried, and now it works
        self.assertEqual(AuditEntry.objects.filter(actor=self.bob, action="home-move").count(), 1)
        self.assertEqual(Person.objects.get(pk=self.bob.pk).home_lat, 33.4)


class PaceTests(TestCase):
    def test_calls_to_one_service_are_spaced_out(self):
        """Bulk runs must not get us banned by Nominatim and friends (owner, 2026-12-09)."""
        from unittest import mock
        from club.util import pace
        clock = [1000.0]
        slept = []
        def sleep(s):
            slept.append(round(s, 3)); clock[0] += s
        with mock.patch("club.util.time.time", lambda: clock[0]), mock.patch("club.util.time.sleep", sleep):
            pace("nominatim", 1.1)
            pace("nominatim", 1.1)
            pace("nominatim", 1.1)
            pace("gmail", 0.5)  # another service has its own pace
            clock[0] += 5
            pace("nominatim", 1.1)  # long after the last call: no wait
        self.assertEqual(slept, [1.1, 1.1])

    def test_every_outside_call_is_paced(self):
        import inspect
        import re as _re
        from club import geo, mail, paypal
        for mod in (geo, mail, paypal):
            src = inspect.getsource(mod)
            calls = len(_re.findall(r"requests\.(get|post)\(", src))
            if mod is geo:
                calls -= 1  # OSRM is our own routing engine on the same server
            self.assertLessEqual(calls, src.count("pace("), mod.__name__)



class AuditLockTests(Base):
    def test_appends_take_turns_on_one_lock_row(self):
        """On MariaDB, locking the last entry let two requests chain to the same one (2026-12-09).
        SQLite can't show the race, so check the lock row is in place and the chain holds."""
        from club.util import AUDIT_LOCK, audit
        for i in range(3):
            audit(None, "sc", "test", detail=str(i))
        self.assertTrue(Setting.objects.filter(key=AUDIT_LOCK).exists())
        n, broken, _ = AuditEntry.verify_chain()
        self.assertIsNone(broken)


class AccountTakeoverTests(Base):
    """An officer who changes an email address decides who can sign in as that person (pen test, 2026-12-21)."""
    def setUp(self):
        super().setUp()
        self.officer = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.officer, role="secretary")

    def edit(self, p, email):
        return self.post(f"/api/sc/person/{p.pk}/edit", {"email": email})

    def test_the_site_admins_address_cannot_be_changed(self):
        Role.objects.create(person=self.bob, role="admin")
        self.sign_in_as(self.officer)
        self.assertEqual(self.edit(self.bob, "mine@example.org").status_code, 403)
        self.assertEqual(self.edit(self.bob, self.bob.email).status_code, 200, "the form sends it back unchanged")
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.email, "robert.hennessey@example.com")

    def test_the_old_address_is_told_and_its_codes_stop(self):
        old = self.bob.email
        self.post("/api/auth/email", {"email": old})
        _, _, token = last_mail()
        self.sign_in_as(self.officer)
        self.assertEqual(self.edit(self.bob, "new@example.org").status_code, 200)
        m = OutboxEmail.objects.order_by("-id").first()
        self.assertEqual((m.to, m.subject), (old, "Your AZAVClub email address was changed"))
        self.assertIn("new@example.org", m.body)
        self.assertEqual(self.post(f"/api/auth/link/{token}/confirm").status_code, 410)

    def test_other_edits_send_nothing(self):
        self.sign_in_as(self.officer)
        n = OutboxEmail.objects.count()
        self.post(f"/api/sc/person/{self.bob.pk}/edit", {"email": self.bob.email, "nickname": "Rob"})
        self.assertEqual(OutboxEmail.objects.count(), n)


class SharedAddressLimitTests(Base):
    """Limits by internet address: a roomful on one Wi-Fi fits; trying a list of addresses doesn't."""
    def test_a_full_meeting_can_ask_for_codes(self):
        for i in range(60):
            Person.objects.create(name=f"Member {i}", email=f"m{i}@example.org")
            self.assertEqual(self.post("/api/auth/email", {"email": f"m{i}@example.org"}).status_code, 200, i)

    def ask(self, email, ip="203.0.113.9"):
        return self.post("/api/join", {"phone": "602-555-0142", "name": "A Person", "email": email, "addresses": HOME}, REMOTE_ADDR=ip).status_code

    def test_checking_before_the_dues_starts_nothing_and_counts_too(self):
        from club.models import Checkout
        from club.member_views.payments import ON_FILE_PER_HOUR
        ask = lambda email: self.post("/api/join", {"phone": "602-555-0142", "name": "A Person", "email": email, "addresses": HOME, "check": True})
        r = ask("stranger@example.org")
        self.assertEqual((r.status_code, r.json()), (200, {}))
        only = lambda email: self.post("/api/join", {"email": email, "check": "email"})
        self.assertEqual((only("stranger@example.org").status_code, only("nonsense").status_code), (200, 400))
        self.assertEqual((only(self.bob.email).status_code, only(self.bob.email).json()["exists"]), (409, True))
        for _ in range(ON_FILE_PER_HOUR - 2):
            r = ask(self.bob.email)
            self.assertEqual((r.status_code, r.json()["exists"]), (409, True))
        self.assertEqual((ask(self.bob.email).status_code, ask("stranger@example.org").status_code), (429, 429))
        self.assertEqual(only("stranger@example.org").status_code, 429)
        self.assertFalse(Checkout.objects.exists())

    def test_join_stops_saying_who_is_on_file(self):
        from club.member_views.payments import ON_FILE_PER_HOUR
        self.assertEqual({self.ask(self.bob.email) for _ in range(ON_FILE_PER_HOUR)}, {409})
        self.assertEqual(self.ask(self.bob.email), 429)
        self.assertEqual(self.ask("tom.reyes@example.com"), 429)
        self.assertEqual(self.ask("stranger@example.org"), 429, "or the answer would still say who's on file")
        self.assertEqual(self.ask(self.bob.email, ip="203.0.113.10"), 409, "other places aren't affected")


class OddValues:
    """Every odd value in every field of every POST. The longest test by far, so it's in four parts that can
    run at the same time; together they cover all of HostileInputTests.POSTS."""
    POSTS, VALUES, KEYS = HostileInputTests.POSTS, HostileInputTests.VALUES, HostileInputTests.KEYS
    PART = None

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="admin")
        self.sign_in_as(self.linda)

    def test_odd_field_values_never_crash(self):
        for ep in self.POSTS[self.PART::4]:
            for k in self.KEYS:
                for v in self.VALUES:
                    r = self.post(f"/api/{ep}", {k: v})
                    self.assertLess(r.status_code, 500, (ep, k, v))
            self.sign_in_as(self.linda)  # a case may have signed us out


class OddValues1Tests(OddValues, Base):
    PART = 0


class OddValues2Tests(OddValues, Base):
    PART = 1


class OddValues3Tests(OddValues, Base):
    PART = 2


class OddValues4Tests(OddValues, Base):
    PART = 3
