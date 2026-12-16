"""Tests for the risky parts: sign-in codes and links, payments and the door.
Run: DB_ENGINE=sqlite DJANGO_DEBUG=1 POC=1 python manage.py test club"""
import io
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from club import mail, rules, wording
from club.auth_views import issue
from club.models import AuditEntry, CheckIn, Checkout, Handoff, Met, Newsletter, OutboxEmail, Passkey, Payment, Person, Role, Setting, SignIn, WelcomeCall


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

    def test_remove_needs_sign_in_and_post(self):
        k = self.key(self.bob, 5)
        self.assertEqual(self.post(f"/api/passkey/{k.pk}/delete").status_code, 401)
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get(f"/api/passkey/{k.pk}/delete").status_code, 405)
        self.assertTrue(Passkey.objects.filter(pk=k.pk).exists())


class MembershipTests(Base):
    def test_join_pretend_paypal(self):
        r = self.post("/api/join", {"addresses": HOME, "name": "Margaret Ellison", "nickname": "Peggy", "email": "peggy@example.org",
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
        r = self.post("/api/join", {"addresses": HOME, "name": "Bob Hennessey", "email": self.bob.email})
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
        r = self.post("/api/join", {"addresses": HOME, "name": "Pat Switch", "email": "pat.switch@example.org"}).json()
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


class NearbyTests(Base):
    """Unnamed "a member in <city> enjoys ..." examples (DESIGN.md D13)."""

    def names(self):
        return [p.name for p in Person.objects.all()] + [w for p in Person.objects.all() for w in p.name.split() if len(w) > 3]

    def test_visitors_get_cities_and_interests_never_names(self):
        r = self.client.get("/api/nearby").json()
        self.assertTrue(1 <= len(r["examples"]) <= 5)
        text = json.dumps(r)
        for n in self.names():
            if n not in ("Park",):  # "Linda Park" vs "Litchfield Park"
                self.assertNotIn(n, text)
        for k in ("email", "phone", "line1", "zip", "name"):
            self.assertNotIn(f'"{k}"', text)

    def test_one_common_interest_per_example_without_repeats(self):
        members = [p for p in Person.objects.all() if rules.status(p) in ("current", "soon", "grace", "lifetime")]
        count = lambda i: sum(i in p.interests for p in members)
        for signed_in in (False, True):
            if signed_in:
                self.sign_in_as(self.bob)
            ex = self.client.get("/api/nearby").json()["examples"]
            self.assertTrue(ex)
            for e in ex:
                self.assertEqual(len(e["interests"]), 1)
                self.assertGreaterEqual(count(e["interests"][0]), 3, e)
            pairs = [(e["city"], e["interests"][0]) for e in ex]
            self.assertEqual(len(pairs), len(set(pairs)))

    def test_a_city_with_fewer_than_three_members_is_never_named(self):
        cities = {e["city"] for e in self.client.get("/api/nearby").json()["examples"]}
        self.assertTrue(cities <= {"Peoria", "Sun City West", "Glendale"}, cities)

    def test_new_and_welcomed_members_see_more_led_by_their_interests(self):
        mike = Person.objects.get(email="mike.brandt@example.com")
        self.assertFalse(rules.welcomed(mike))
        self.sign_in_as(mike)
        ex = self.client.get("/api/nearby").json()["examples"]
        self.assertGreater(len(ex), 5)
        self.assertTrue(set(mike.interests) & set(ex[0]["interests"]))

    def test_odd_addresses_dont_break_it(self):
        for odd in ["Peoria", [None], [{"city": 5}], [{"city": ["x"]}], {"city": "Peoria"}, []]:
            Person.objects.filter(pk=self.bob.pk).update(addresses=odd)
            self.assertEqual(self.client.get("/api/nearby").status_code, 200, odd)


class DriveTimeTests(Base):
    """Drive times from a member's Arizona home (DESIGN.md D13). Names only for welcomed members (D19)."""

    def test_a_member_not_yet_welcomed_gets_counts_by_interest_never_names(self):
        mike = Person.objects.get(email="mike.brandt@example.com")
        self.sign_in_as(mike)
        r = self.client.get("/api/nearby").json()
        d = r["drive"]
        self.assertEqual(d["minutes"], 30)
        self.assertTrue(d["approx"], "no routing engine in tests, so straight-line estimates")
        self.assertEqual(set(d["counts"]), set(mike.interests))
        for v in d["counts"].values():
            self.assertTrue(v == "few" or v == 0 or v >= 3, v)
        r = self.client.get("/api/finder")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json()["why"], "welcome")

    def test_a_lapsed_member_is_told_to_renew_not_to_wait_for_a_call(self):
        """Frank (lapsed) was told "after your welcome call", and his screen said no one lived nearby (2026-12-09)."""
        frank = Person.objects.get(email="frank.delgado@example.com")
        self.sign_in_as(frank)
        r = self.client.get("/api/finder")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.json().get("why"), "lapsed")
        self.assertIn("renew", r.json()["error"].lower())
        self.assertNotIn("welcome call", r.json()["error"])

    def test_one_nearby_member_is_never_told_apart_from_two(self):
        """"1 member lives near you" beside "a few share Home Cinema" singled that member out (2026-12-09)."""
        tom = Person.objects.get(email="tom.reyes@example.com")
        near = Person.objects.get(email="gary.morales@example.com")
        Person.objects.exclude(pk__in=[tom.pk, near.pk]).update(home_lat=None, home_lon=None)
        Person.objects.filter(pk=near.pk).update(home_lat=tom.home_lat, home_lon=tom.home_lon)
        self.sign_in_as(tom)
        d = self.client.get("/api/nearby").json()["drive"]
        self.assertEqual(d["total"], "few")
        for v in d["counts"].values():
            self.assertIn(v, ("few", 0))

    def test_visitors_and_members_get_no_counts_block(self):
        self.assertNotIn("drive", self.client.get("/api/nearby").json())

    def test_an_approved_member_sees_names_drive_times_and_only_what_is_shared(self):
        self.sign_in_as(self.bob)
        before = AuditEntry.objects.filter(action="finder").count()
        r = self.client.get("/api/finder").json()
        self.assertTrue(r["members"])
        text = json.dumps(r)
        for leak in ("city", "line1", "zip", "home_lat", "lat", "Peoria", "Glendale", "Sun City", "Example Ave"):
            self.assertNotIn(leak, text)
        names = [m["name"] for m in r["members"]]
        self.assertNotIn("Robert Hennessey", names, "not myself")
        self.assertNotIn("Mike Brandt", names, "members not yet welcomed aren't listed")
        timed = [m["mins"] for m in r["members"] if m["mins"] is not None]
        for mins in timed:
            self.assertEqual(mins % 5, 0)
        self.assertEqual(timed, sorted(timed))
        by = {m["name"]: m for m in r["members"]}
        if "Frank Delgado" in by:
            self.assertNotIn("email", by["Frank Delgado"])
        if "Walt Brenner" in by:
            self.assertEqual(by["Walt Brenner"]["email"], "walt.brenner@example.com")
        self.assertEqual(AuditEntry.objects.filter(action="finder").count(), before + 1)

    def test_members_far_away_or_off_the_map_are_listed_too(self):
        """The President (2026-12-12): members should find each other however far apart they live. The
        page filters by distance; the server lists every approved member, nearest first, and
        members with no map point last."""
        others = [p for p in Person.objects.exclude(pk=self.bob.pk).filter(home_lat__isnull=False).order_by("pk")
                  if rules.named(p)]
        far, lost = others[0], others[1]
        Person.objects.filter(pk=far.pk).update(home_lat=35.2, home_lon=-111.65)  # Flagstaff, hours north
        Person.objects.filter(pk=lost.pk).update(home_lat=None, home_lon=None)
        self.sign_in_as(self.bob)
        members = self.client.get("/api/finder").json()["members"]
        by = {m["name"]: m for m in members}
        self.assertGreater(by[far.name]["mins"], 60)
        self.assertIsNone(by[lost.name]["mins"])
        self.assertIsNone(members[-1]["mins"], "no drive time goes last")

    def test_no_address_on_the_map_says_why(self):
        Person.objects.filter(pk=self.bob.pk).update(home_lat=None, home_lon=None, addresses=[])
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get("/api/finder").json()["missing"], "no-address")

    def test_saving_an_address_the_map_cant_find_says_so(self):
        """Dobby saved a street OpenStreetMap doesn't have and heard nothing on Profile (2026-12-09)."""
        from unittest import mock
        self.sign_in_as(self.bob)
        addr = [{"line1": "123 Nowhere Dr", "city": "Peoria", "state": "AZ", "zip": "85383"}]
        with override_settings(GEOCODER="nominatim"):
            with mock.patch("club.geo.lookup", return_value=None):
                r = self.post("/api/profile", {"addresses": addr})
            self.assertEqual(r.json()["person"]["home"], "not-found")
            self.assertEqual(self.client.get("/api/me").json()["person"]["home"], "not-found")
            self.assertEqual(self.client.get("/api/finder").json()["missing"], "not-found")
            addr[0]["line1"] = "124 Nowhere Dr"
            with mock.patch("club.geo.lookup", side_effect=TimeoutError):
                r = self.post("/api/profile", {"addresses": addr})
            self.assertEqual(r.json()["person"]["home"], "unchecked", "a timeout isn't the member's mistake")
            self.assertEqual(self.client.get("/api/finder").json()["missing"], "unchecked")
            with mock.patch("club.geo.lookup", return_value=(33.7, -112.3)):
                r = self.post("/api/profile", {"addresses": addr})
            self.assertEqual(r.json()["person"]["home"], "found")
            self.assertNotIn("33.7", json.dumps(r.json()), "map points never reach a browser")

    def test_a_lookup_happens_once_per_address(self):
        from unittest import mock
        from club import geo
        with override_settings(GEOCODER="census"), mock.patch("club.geo.lookup", return_value=(33.6, -112.2)) as look:
            p = Person.objects.create(name="Lu Lookup", email="lu@example.org",
                                      addresses=[{"line1": "1 Main St", "city": "Peoria", "state": "AZ", "zip": "85345"}])
            geo.refresh_home(p)
            geo.refresh_home(p)
            self.assertEqual(look.call_count, 1)
            self.assertEqual((p.home_lat, p.home_lon), (33.6, -112.2))
            p.addresses[0]["line1"] = "2 Main St"
            geo.refresh_home(p)
            self.assertEqual(look.call_count, 2)
            look.side_effect = TimeoutError
            p.addresses[0]["line1"] = "3 Main St"
            geo.refresh_home(p)  # never raises; tries again next time
            self.assertEqual(p.home_lat, 33.6)
        with mock.patch("club.geo.lookup") as look:
            p.addresses[0]["line1"] = "4 Main St"
            geo.refresh_home(p)
            look.assert_not_called()

    def test_a_zip_or_town_match_is_not_good_enough(self):
        from unittest import mock
        from club import geo
        a = {"line1": "1 Main St", "city": "Peoria", "state": "AZ", "zip": "85383"}
        reply = lambda rank: mock.Mock(raise_for_status=lambda: None,
                                       json=lambda: [{"lat": "33.7", "lon": "-112.3", "place_rank": rank}])
        with override_settings(GEOCODER="nominatim"):
            for rank, want in ((30, (33.7, -112.3)), (26, (33.7, -112.3)), (21, None), (16, None)):
                with mock.patch("club.geo.requests.get", return_value=reply(rank)) as get:
                    self.assertEqual(geo.lookup(a), want, rank)
                    self.assertNotIn("@", get.call_args.kwargs["headers"]["User-Agent"])
            with mock.patch("club.geo.requests.get", return_value=mock.Mock(raise_for_status=lambda: None, json=lambda: [])):
                self.assertIsNone(geo.lookup(a))

    def test_summer_address_is_not_the_arizona_home(self):
        from club import geo
        p = Person(addresses=[{"line1": "9 Lake Rd", "city": "Duluth", "state": "MN", "zip": "55803"},
                              {"line1": "5 Sun Ave", "city": "Surprise", "state": "az", "zip": "85374"}])
        self.assertEqual(geo.arizona_address(p)["city"], "Surprise")

    def test_rounding(self):
        from club import geo
        self.assertEqual([geo.rounded(m) for m in (0, 1, 5, 5.1, 22, 29.9)], [5, 5, 5, 10, 25, 30])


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


class HostileInputTests(Base):
    """Requests can come from anywhere, not just our pages. Odd shapes and
    values must get a polite 4xx (or a harmless 200), never a crash, and must
    never store anything outside the known choices."""
    POSTS = ["auth/email", "auth/code", "passkey/register/verify", "passkey/login/verify", "join", "renew", "sc/checkin-me", "sc/role/grant", "sc/role/end", "sc/person/1/edit",
             "profile", "profile/email/confirm", "profile/email/cancel", "sc/checkin", "sc/guest", "sc/payment", "sc/call", "sc/approve", "sc/send-link", "sc/person/1/map-point", "sc/newsletter/upload", "sc/newsletter/test", "sc/newsletter/send-now", "sc/newsletter/remove",
             "household/add", "household/remove", "sc/person/1/household", "auth/pick", "address-check",
             "sc/person/1/remove", "sc/person/1/restore", "sc/person/1/portrait", "sc/person/1/portrait/remove",
             "met/scan", "met/1/note", "met/1/forget", "met/person/1/note", "met/person/1/share", "sc/handoff/day", "sc/handoff/1/received", "sc/checkin/1/undo"]
    VALUES = [None, 0, -1, 1e308, True, "", [], {}, [1, "x", None], {"a": [1]}, "x" * 5000,
              "<script>alert(1)</script>", "' OR 1=1 -- ", "\x00\r\n", "1; DROP TABLE club_person"]
    KEYS = ["email", "code", "next", "credential", "name", "addresses", "interests", "sharing", "industry",
            "person_id", "method", "check_number", "join", "note", "outcome", "on", "role", "id", "phone", "since", "term_end", "lifetime", "nickname", "point", "again", "month", "file", "leader_id", "make_leader", "shared", "reason", "system_note", "texts"]

    def test_finder_needs_sign_in_and_is_read_only(self):
        self.client.post("/api/auth/signout")
        self.assertEqual(self.client.get("/api/finder").status_code, 401)
        self.assertEqual(self.post("/api/finder", {}).status_code, 405)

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
            r = self.post("/api/join", {"addresses": HOME, "name": "Hal Hostile", "email": "hal@example.org", "buttons": True}).json()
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

    def test_odd_field_values_never_crash(self):
        for ep in self.POSTS:
            for k in self.KEYS:
                for v in self.VALUES:
                    r = self.post(f"/api/{ep}", {k: v})
                    self.assertLess(r.status_code, 500, (ep, k, v))
            self.sign_in_as(self.linda)  # a case may have signed us out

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


class DayPartTests(TestCase):
    def test_words_follow_arizona_time(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        az = ZoneInfo("America/Phoenix")
        for hour, words in [(2, "tonight"), (4, "this morning"), (11, "this morning"), (12, "this afternoon"),
                            (16, "this afternoon"), (17, "tonight"), (23, "tonight")]:
            self.assertEqual(rules.day_part(datetime(2027, 1, 27, hour, 30, tzinfo=az)), words, hour)


class TodaysPaymentsTests(Base):
    """The Payments tab lists what was paid today in Arizona, including PayPal
    payments made late in the afternoon (already the next day in UTC)."""
    def test_lists_todays_payments_by_arizona_date(self):
        from datetime import datetime, time
        from unittest import mock
        from zoneinfo import ZoneInfo
        az = ZoneInfo("America/Phoenix")
        day = datetime(2026, 12, 8, tzinfo=az).date()
        treasurer = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=treasurer, role="treasurer")
        self.sign_in_as(treasurer)
        for when, who in [(datetime(2026, 12, 8, 17, 30, tzinfo=az), "today, after 5 PM"),
                          (datetime(2026, 12, 8, 0, 5, tzinfo=az), "today, just after midnight"),
                          (datetime(2026, 12, 7, 23, 55, tzinfo=az), "yesterday")]:
            Payment.objects.create(person=self.bob, purpose="renew", amount=35, method="paypal", paid_at=when,
                                   check_number=who)
        with mock.patch("club.rules.today", return_value=day):
            r = self.client.get("/api/sc/payments")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(sorted(x["check_number"] for x in r.json()["payments"]),
                         ["today, after 5 PM", "today, just after midnight"])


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


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="sandbox", POC=True)
class PendingPaymentTests(Base):
    """A bank payment (eCheck) waits at PayPal for days. Nobody becomes a member on money that
    hasn't cleared, nobody is told to pay again, and the membership finishes when it clears."""
    def setUp(self):
        super().setUp()
        from unittest import mock
        self.mock = mock
        patch = mock.patch("club.paypal.create_order", side_effect=lambda cid, *a: (f"ORD-{cid}", "https://paypal.test/x"))
        patch.start()
        self.addCleanup(patch.stop)

    def return_with(self, status, purpose="join", email="sally.test@example.org"):
        from club.models import Checkout
        if purpose == "join":
            self.post("/api/join", {"addresses": HOME, "name": "Sally Test", "email": email})
        else:
            self.post("/api/renew", {})
        c = Checkout.objects.order_by("-created").first()
        with self.mock.patch("club.paypal.capture", return_value=("CAP-1", str(c.amount), status)):
            r = self.client.get(f"/api/pay/return?c={c.pk}&token={c.paypal_order_id}")
        c.refresh_from_db()
        return r, c

    def clear(self, status, amount=None):
        from club.member_views import check_pending
        from club.models import Checkout
        c = Checkout.waiting().first()
        with self.mock.patch("club.paypal.check_capture", return_value=(status, amount or str(c.amount))):
            return check_pending()

    def test_pending_join_waits_then_finishes(self):
        r, c = self.return_with("PENDING")
        self.assertEqual(r["Location"], "/members/#join-pending")
        self.assertFalse(Person.objects.filter(email="sally.test@example.org").exists())
        self.assertEqual(c.paypal_capture_id, "CAP-1")
        m, _, _ = last_mail()
        self.assertEqual(m.subject, "Your AZAVClub payment is on its way")
        self.assertIn("no need to pay again", m.body)
        # Trying again is refused instead of taking a second payment.
        r = self.post("/api/join", {"addresses": HOME, "name": "Sally Test", "email": "sally.test@example.org"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("still processing", r.json()["error"])
        self.assertEqual(self.clear("PENDING"), {"completed": 0, "failed": 0, "waiting": 1})
        self.assertEqual(self.clear("COMPLETED"), {"completed": 1, "failed": 0, "waiting": 0})
        sally = Person.objects.get(email="sally.test@example.org")
        self.assertEqual(sally.paid_on, c.pending_since, "the year counts from the day she paid")
        self.assertEqual(Payment.objects.get(person=sally).paypal_capture_id, "CAP-1")
        m, code, token = last_mail()
        self.assertEqual(m.subject, "Welcome to the Arizona Audio/Video Club")
        self.assertTrue(code and token, "the welcome email is her way into the app")
        self.assertIn("has cleared", m.body, "a late welcome says why it's late")
        self.assertNotIn("We received your dues", m.body)

    def test_failed_bank_payment_tells_the_member(self):
        self.return_with("PENDING")
        self.assertEqual(self.clear("DECLINED")["failed"], 1)
        m, _, _ = last_mail()
        self.assertEqual(m.subject, "Your AZAVClub payment didn't go through")
        self.assertFalse(Person.objects.filter(email="sally.test@example.org").exists())
        self.assertEqual(self.clear_none(), 0)
        self.assertEqual(self.post("/api/join", {"addresses": HOME, "name": "Sally Test", "email": "sally.test@example.org"}).status_code, 200)

    def clear_none(self):
        from club.models import Checkout
        return Checkout.waiting().count()

    def test_cleared_join_for_someone_who_joined_meanwhile_is_another_year(self):
        from datetime import date
        self.return_with("PENDING")
        sally = Person.objects.create(name="Sally Test", email="sally.test@example.org",
                                      term_start=date(2026, 12, 9), term_end=date(2027, 12, 9), approved_on=date(2026, 12, 9))
        self.clear("COMPLETED")
        sally.refresh_from_db()
        self.assertFalse(sally.awaiting_welcome, "an approved member stays approved")
        self.assertEqual(sally.term_end, date(2028, 12, 9))

    def test_cleared_amount_must_match(self):
        self.return_with("PENDING")
        self.assertEqual(self.clear("COMPLETED", amount="1.00")["waiting"], 1)
        self.assertFalse(Person.objects.filter(email="sally.test@example.org").exists())

    def test_return_twice_sends_one_email(self):
        from club.models import OutboxEmail
        r, c = self.return_with("PENDING")
        before = OutboxEmail.objects.count()
        r = self.client.get(f"/api/pay/return?c={c.pk}&token={c.paypal_order_id}")
        self.assertEqual(r["Location"], "/members/#join-pending")
        self.assertEqual(OutboxEmail.objects.count(), before)

    def test_pending_renewal_shows_and_blocks_a_second_payment(self):
        self.sign_in_as(self.bob)
        end = self.bob.term_end
        r, c = self.return_with("PENDING", purpose="renew")
        self.assertEqual(r["Location"], "/members/#renew-pending")
        self.assertEqual(self.client.get("/api/me").json()["pending"]["amount"], str(c.amount))
        self.assertEqual(self.post("/api/renew", {}).status_code, 409)
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.term_end, end)
        self.clear("COMPLETED")
        self.bob.refresh_from_db()
        self.assertGreater(self.bob.term_end, end)
        self.assertIsNone(self.client.get("/api/me").json()["pending"])

    def test_treasurer_sees_pending_payments(self):
        self.return_with("PENDING")
        t = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=t, role="treasurer")
        self.sign_in_as(t)
        pending = self.client.get("/api/sc/payments").json()["pending"]
        self.assertEqual([(x["name"], x["purpose"]) for x in pending], [("Sally Test", "join")])


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="sandbox", PAYPAL_CLIENT_ID="public-client-id", POC=True)
class PayButtonsTests(Base):
    """PayPal's own buttons on our page (DESIGN D10): our server still creates and captures every order."""
    def setUp(self):
        super().setUp()
        from unittest import mock
        self.mock = mock
        self.orders = []
        patch = mock.patch("club.paypal.create_button_order",
                           side_effect=lambda cid, amount, desc, payer: self.orders.append(payer) or f"ORD-{cid}")
        patch.start()
        self.addCleanup(patch.stop)

    def start_join(self):
        r = self.post("/api/join", {"addresses": HOME, "name": "Bea Buttons", "email": "bea.buttons@example.org", "buttons": True,
                                    "addresses": [{"line1": "1 Main St", "city": "Peoria", "state": "AZ", "zip": "85383"}]})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def capture(self, r, status="COMPLETED", **extra):
        from club.models import Checkout
        amount = str(Checkout.objects.get(pk=r["checkout"]).amount)
        with self.mock.patch("club.paypal.capture", return_value=("CAP-B", amount, status)):
            return self.post("/api/pay/capture", {"checkout": r["checkout"], "order_id": r["order_id"], **extra})

    def test_client_id_is_shown_only_with_real_paypal(self):
        self.assertEqual(self.client.get("/api/me").json()["paypal_client_id"], "public-client-id")
        with self.settings(PAYPAL_MODE="pretend"):
            self.assertEqual(self.client.get("/api/me").json()["paypal_client_id"], "")

    def test_join_with_buttons_signs_the_member_in(self):
        r = self.start_join()
        self.assertEqual(r["order_id"], f"ORD-{r['checkout']}")
        self.assertEqual(self.orders[0], {"email": "bea.buttons@example.org", "given": "Bea", "surname": "Buttons", "zip": "85383"})
        res = self.capture(r)
        self.assertEqual(res.json()["next"], "join-done")
        me = self.client.get("/api/me").json()
        self.assertTrue(me["signed_in"])
        self.assertEqual(me["person"]["email"], "bea.buttons@example.org")
        self.assertEqual(Payment.objects.get(person__email="bea.buttons@example.org").paypal_capture_id, "CAP-B")
        # Capturing again changes nothing.
        self.assertEqual(self.capture(r).json()["next"], "join-done")
        self.assertEqual(Payment.objects.filter(person__email="bea.buttons@example.org").count(), 1)

    def test_a_card_never_turns_auto_renew_on(self):
        from club.models import Checkout
        base = {"addresses": HOME, "name": "Cara Card", "email": "cara@example.org", "buttons": True, "auto_renew": True}
        r = self.post("/api/join", {"addresses": HOME, **base, "source": "card"}).json()
        self.assertFalse(Checkout.objects.get(pk=r["checkout"]).auto_renew)
        r = self.post("/api/join", {"addresses": HOME, **base, "source": "paypal"}).json()
        self.assertTrue(Checkout.objects.get(pk=r["checkout"]).auto_renew)

    def test_bank_payment_through_buttons_waits(self):
        r = self.start_join()
        self.assertEqual(self.capture(r, status="PENDING").json()["next"], "join-pending")
        self.assertFalse(Person.objects.filter(email="bea.buttons@example.org").exists())

    def test_renew_with_buttons(self):
        self.sign_in_as(self.bob)
        end = self.bob.term_end
        r = self.post("/api/renew", {"buttons": True}).json()
        self.assertEqual(self.capture(r).json()["next"], "renew-done")
        self.bob.refresh_from_db()
        self.assertGreater(self.bob.term_end, end)

    def test_without_buttons_it_still_goes_to_paypal(self):
        with self.mock.patch("club.paypal.create_order", return_value=("ORD-R", "https://paypal.test/go")):
            r = self.post("/api/join", {"addresses": HOME, "name": "Rex Redirect", "email": "rex@example.org"}).json()
        self.assertEqual(r, {"redirect": "https://paypal.test/go"})


class LetterTests(TestCase):
    def test_text_and_html_say_the_same_thing(self):
        from club.mail import Letter
        letter = Letter("Bob").p("Tom & <Jerry> say hi.").code("123456").button("Open the club app", "https://x.test/#link:a")
        text, html = letter.text(), letter.html()
        self.assertIn("Hello Bob,", text)
        self.assertIn("Your sign-in code is 123456", text)
        self.assertIn("Open the club app: https://x.test/#link:a", text)
        self.assertIn("Tom &amp; &lt;Jerry&gt; say hi.", html, "text is escaped in the HTML")
        self.assertNotIn("<Jerry>", html)
        self.assertIn('href="https://x.test/#link:a"', html)
        for dash in ("\u2014", "\u2013"):
            self.assertNotIn(dash, text + html)

    @override_settings(MAIL_BACKEND="gmail")
    def test_gmail_gets_text_and_html(self):
        import base64
        import email
        from unittest import mock
        from club import mail
        sent = {}
        ok = mock.Mock(status_code=200)
        with mock.patch.object(mail, "_gmail_access_token", return_value="t"), \
                mock.patch("club.mail.requests.post", side_effect=lambda *a, **k: sent.update(k) or ok):
            mail.send("bob@example.com", "Hi", mail.Letter("Bob").p("Hello there."))
        msg = email.message_from_bytes(base64.urlsafe_b64decode(sent["json"]["raw"]))
        self.assertEqual(msg.get_content_type(), "multipart/alternative")
        self.assertEqual([p.get_content_type() for p in msg.get_payload()], ["text/plain", "text/html"])


class WelcomeCodeTests(Base):
    """The code in a welcome email works on its own, typed on the Sign in screen ("I already have a code")."""
    def test_welcome_code_signs_in(self):
        self.post("/api/join", {"addresses": HOME, "name": "Wendy Welcome", "email": "wendy.welcome@example.org"})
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


class RoleAssignmentTests(Base):
    """Only club officers assign roles, never their own (DESIGN.md D7)."""
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="secretary")
        self.sign_in_as(self.linda)

    def test_officer_gives_and_ends_a_role(self):
        r = self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "greeter"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.bob.roles_now(), ["greeter"])
        self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "greeter"})
        self.assertEqual(Role.objects.filter(person=self.bob, role="greeter").count(), 1, "no duplicates")
        holders = self.client.get("/api/sc/roles").json()["holders"]
        rid = next(h["id"] for h in holders if h["person_id"] == self.bob.pk)
        self.assertEqual(self.post("/api/sc/role/end", {"id": rid}).status_code, 200)
        self.assertEqual(self.bob.roles_now(), [], "access ends at once, not at midnight")
        self.assertEqual(AuditEntry.objects.filter(action__in=["role-grant", "role-end"]).count(), 2)

    def test_vice_president_is_an_officer(self):
        self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "vice_president"})
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.bob)
        self.assertTrue(self.client.get("/api/sc/me").json()["can"]["roles"])

    def test_no_one_changes_their_own_roles(self):
        self.assertEqual(self.post("/api/sc/role/grant", {"person_id": self.linda.pk, "role": "president"}).status_code, 403)
        mine = Role.objects.get(person=self.linda)
        self.assertEqual(self.post("/api/sc/role/end", {"id": mine.pk}).status_code, 403)
        self.assertEqual(self.linda.roles_now(), ["secretary"])

    def test_admin_role_is_not_assignable_here(self):
        self.assertEqual(self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "admin"}).status_code, 400)
        admin = Role.objects.create(person=self.bob, role="admin")
        self.assertEqual(self.post("/api/sc/role/end", {"id": admin.pk}).status_code, 404)

    def test_non_officers_cannot(self):
        greeter = Person.objects.exclude(pk__in=[self.linda.pk, self.bob.pk]).first()
        Role.objects.create(person=greeter, role="greeter")
        self.client.post("/api/auth/signout")
        self.sign_in_as(greeter)
        self.assertEqual(self.client.get("/api/sc/roles").status_code, 403)
        self.assertEqual(self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "president"}).status_code, 403)


class SCRealMembersFlagTests(Base):
    """The SC app's test tools card says the test site holds real members (MAIL_ONLY_TO set)."""
    def setUp(self):
        super().setUp()
        Role.objects.create(person=self.bob, role="admin", start=date(2026, 1, 1))
        self.sign_in_as(self.bob)

    def test_sample_data_locally(self):
        self.assertIs(self.client.get("/api/sc/me").json()["real_members"], False)

    def test_real_members_on_the_test_site(self):
        with override_settings(MAIL_ONLY_TO=["robert.hennessey@example.com"]):
            self.assertIs(self.client.get("/api/sc/me").json()["real_members"], True)


class SCJobsAndAuditTests(Base):
    """Every SC job can work the door; officers read the audit log, role changes included."""
    def test_every_sc_role_can_work_the_door(self):
        for role in ["sc_member", "webmaster", "editor"]:
            p = Person.objects.create(email=f"{role}@example.com", name=f"Test {role}")
            Role.objects.create(person=p, role=role)
            self.client.post("/api/auth/signout")
            self.sign_in_as(p)
            can = self.client.get("/api/sc/me").json()["can"]
            self.assertTrue(can["door"], role)
            self.assertFalse(can["roles"] or can["audit"] or can["members"], role)

    def test_officers_see_who_gave_which_role(self):
        paul = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=paul, role="treasurer")
        self.sign_in_as(paul)
        self.post("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "webmaster"})
        r = self.client.get("/api/sc/audit?only=roles").json()
        self.assertEqual(r["entries"][0]["text"], f"{paul.name} gave {self.bob.name} the Webmaster role")
        self.assertTrue(r["chain_ok"])
        self.assertTrue(AuditEntry.objects.filter(action="audit-view").exists(), "reading the log is logged too")

    def test_the_log_filters_changes_views_and_check_ins(self):
        """The owner (2026-12-13): changes were buried among views. Filters as on the Members tab."""
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(linda)
        self.client.get(f"/api/sc/person/{self.bob.pk}")
        self.post(f"/api/sc/person/{self.bob.pk}/edit", {"interests": ["Headphones"]})
        from club.util import audit
        audit(None, "sc", "door-checkin", self.bob)
        audit(None, "sc", "something-new", self.bob)
        get = lambda f: self.client.get("/api/sc/audit" + (f"?only={f}" if f else "")).json()
        changes = [e["text"] for e in get("changes")["entries"]]
        self.assertIn(f"{linda.name} changed {self.bob.name}'s record", changes)
        self.assertTrue(any("something new" in t for t in changes), "an action not yet sorted shows as a change, never hidden")
        self.assertFalse(any("opened" in t or "checked" in t for t in changes))
        views = [e["text"] for e in get("views")["entries"]]
        self.assertTrue(views and all("changed" not in t for t in views))
        self.assertTrue(any(f"opened {self.bob.name}'s record" in t for t in views))
        self.assertEqual(len(get("checkins")["entries"]), 1)
        self.assertEqual(get("changes")["filter"], "changes")
        self.assertEqual(get("")["filter"], "", "no filter is everything")
        self.assertEqual(get("bogus")["filter"], "", "an unknown filter is everything")
        self.assertTrue(get("views")["chain_ok"])

    def test_non_officers_cannot_read_the_log(self):
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get("/api/sc/audit").status_code, 403)


class OfficerEditTests(Base):
    """Officers correct member records from the Members tab (DESIGN.md D7)."""
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="treasurer")
        self.sign_in_as(self.linda)

    def edit(self, who, **data):
        return self.post(f"/api/sc/person/{who.pk}/edit", data)

    def test_officer_corrects_details_and_status(self):
        r = self.edit(self.bob, name="Robert J. Hennessey", phone="602-555-0199",
                      addresses=[{"line1": "1 Main St", "city": "Mesa", "state": "az", "zip": "85201"}],
                      term_end="2027-12-31", lifetime=True, since="2011")
        self.assertEqual(r.status_code, 200)
        self.bob.refresh_from_db()
        self.assertEqual((self.bob.name, self.bob.member_since, self.bob.lifetime), ("Robert J. Hennessey", 2011, True))
        self.assertEqual(self.bob.addresses[0]["state"], "AZ")
        e = AuditEntry.objects.filter(action="member-edit").last()
        self.assertIn("lifetime: False to True", e.detail)
        self.assertIn("edit", self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"])

    def test_officer_sets_interests_from_the_fixed_list(self):
        """The owner (2026-12-13): officers may pick interests for members they know. Only the
        fixed list, never free text; email and phone sharing stay the member's own choice."""
        Person.objects.filter(pk=self.bob.pk).update(interests=["Headphones"])
        r = self.edit(self.bob, interests=["Vinyl Collecting", "Headphones", "Listening in the nude", 7, "Vinyl Collecting"])
        self.assertEqual(r.status_code, 200)
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.interests, ["Vinyl Collecting", "Headphones"])
        e = AuditEntry.objects.filter(action="member-edit").last()
        self.assertIn("interests: added Vinyl Collecting", e.detail)
        r = self.edit(self.bob, interests=["Vinyl Collecting"])
        self.assertIn("removed Headphones", AuditEntry.objects.filter(action="member-edit").last().detail)
        self.assertEqual(self.edit(self.bob, interests="Headphones").status_code, 400)
        ed = self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["edit"]
        self.assertIn("Live Music", ed["interest_choices"])
        sharing = dict(self.bob.sharing or {})
        self.edit(self.bob, sharing={"email": True, "phone": True})
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.sharing or {}, sharing, "officers never change what a member shares")

    def test_only_what_the_officer_changed_is_logged(self):
        """The owner (2026-12-13): adding an interest also logged "addresses", though the
        address was untouched. The form sends every field back; a stored address may lack some."""
        stored = [{"line1": "1 Main St", "line2": "", "city": "Mesa", "state": "AZ", "zip": "85201"}]
        Person.objects.filter(pk=self.bob.pk).update(addresses=stored, nickname="", interests=[])
        self.bob.refresh_from_db()
        form = {"name": self.bob.name, "nickname": "", "email": self.bob.email, "phone": self.bob.phone,
                "addresses": [{**stored[0], "season": ""}, {"line1": "", "line2": "", "city": "", "state": "", "zip": "", "season": ""}],
                "since": str(self.bob.member_since or ""), "lifetime": self.bob.lifetime,
                "interests": ["Room Acoustics & DSP"]}
        if not self.bob.awaiting_welcome:
            form["term_end"] = self.bob.term_end.isoformat() if self.bob.term_end else ""
        r = self.edit(self.bob, **form)
        self.assertEqual(r.json()["changed"], 1)
        self.assertEqual(AuditEntry.objects.filter(action="member-edit").last().detail, "interests: added Room Acoustics & DSP")
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.addresses, stored, "an untouched address is left as it was")

    def test_bad_values_are_refused(self):
        other = Person.objects.exclude(pk__in=[self.bob.pk, self.linda.pk]).first()
        self.assertEqual(self.edit(self.bob, email=other.email).status_code, 400)
        self.assertEqual(self.edit(self.bob, term_end="someday").status_code, 400)
        self.assertEqual(self.edit(self.bob, since="1800").status_code, 400)
        self.assertEqual(self.edit(self.bob, lifetime="yes").status_code, 400)
        self.assertEqual(self.edit(self.bob, name=" ").status_code, 400)

    def test_not_your_own_record(self):
        self.assertEqual(self.edit(self.linda, lifetime=True).status_code, 403)
        self.linda.refresh_from_db()
        self.assertFalse(self.linda.lifetime)

    def test_other_sc_roles_cannot_edit(self):
        greeter = Person.objects.exclude(pk__in=[self.bob.pk, self.linda.pk]).first()
        Role.objects.create(person=greeter, role="greeter")
        self.client.post("/api/auth/signout")
        self.sign_in_as(greeter)
        self.assertEqual(self.edit(self.bob, name="Bob").status_code, 403)


class EmailSubjectTests(Base):
    """Subjects say what the email is about, never a code (owner, 2026-12-13)."""
    def test_no_code_in_any_subject(self):
        self.post("/api/auth/email", {"email": self.bob.email})
        m, code, _ = last_mail()
        self.assertEqual(m.subject, "Your AZAVClub sign-in code")
        self.assertIn(code, m.body)
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(linda)
        self.post("/api/sc/send-link", {"person_id": self.bob.pk, "purpose": "renew"})
        self.assertEqual(last_mail()[0].subject, "Renew your AZAVClub membership")
        self.post("/api/sc/send-link", {"person_id": self.bob.pk})
        self.assertEqual(last_mail()[0].subject, "Sign in to the AZAVClub app")
        self.assertFalse(OutboxEmail.objects.filter(subject__regex=r"\d{6}").exists())


class RosterRemovalTests(Base):
    """Officers take people off the roster: moved, died, left, removed, or a test record (DESIGN.md D26)."""
    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.linda, role="treasurer")
        self.officer = Client()
        self.client, self.officer = self.officer, self.client  # sign_in_as uses self.client
        self.sign_in_as(self.linda)
        self.client, self.officer = self.officer, self.client
        # Bob is signed in on his own device, with a passkey and an unused sign-in code.
        self.sign_in_as(self.bob)
        Passkey.objects.create(person=self.bob, credential_id=b"x", credential_id_b64="eA", public_key=b"k")
        self.post("/api/auth/email", {"email": self.bob.email})

    def remove(self, who, **data):
        return self.officer.post(f"/api/sc/person/{who.pk}/remove", json.dumps(data), content_type="application/json")

    def test_moved_away_takes_them_off_every_list_and_signs_them_out(self):
        token = self.bob.card_token
        Role.objects.create(person=self.bob, role="greeter")
        self.assertEqual(self.client.get("/api/me").status_code, 200)
        r = self.remove(self.bob, reason="moved", note="To Oregon")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["person"]["membership"]["status"], "removed")
        self.bob.refresh_from_db()
        self.assertEqual(rules.status(self.bob), "removed")
        self.assertNotEqual(self.bob.card_token, token)
        self.assertEqual(self.bob.name, "Robert Hennessey")  # kept: only a test record is erased
        self.assertFalse(self.bob.passkeys.exists())
        self.assertEqual(self.bob.roles_now(), [])
        self.assertTrue(AuditEntry.objects.filter(action="role-end", subject=self.bob, detail="greeter").exists())
        e = AuditEntry.objects.filter(action="member-remove", subject=self.bob).get()
        self.assertEqual((e.actor, e.detail), (self.linda, "Moved away; To Oregon"))
        # Signed out at once, and the unused code no longer works.
        self.assertEqual(self.client.get("/api/me").json().get("person"), None)
        _, code, _ = last_mail()
        self.assertEqual(self.post("/api/auth/code", {"email": self.bob.email, "code": code}).status_code, 400)
        # A new request gets a "membership has ended" email, with no code.
        self.post("/api/auth/email", {"email": self.bob.email})
        m, code, link = last_mail()
        self.assertIn("membership has ended", m.body)
        self.assertEqual((code, link), (None, None))
        # Not at the door: by card, by name, by id, or as a "new" guest.
        o = lambda url, d: self.officer.post(url, json.dumps(d), content_type="application/json")
        self.assertTrue(o("/api/sc/checkin", {"code": token}).json().get("unknown"))
        self.assertEqual(o("/api/sc/checkin", {"person_id": self.bob.pk}).status_code, 404)
        self.assertEqual(self.officer.get("/api/sc/search?q=Robert").json()["people"], [])
        self.assertEqual(o("/api/sc/guest", {"name": "Robert Hennessey"}).status_code, 409)
        self.assertEqual(o("/api/sc/payment", {"person_id": self.bob.pk, "method": "cash"}).status_code, 404)
        # Gone from the member lists, except the officers' own "Off the roster" filter.
        people = self.officer.get("/api/sc/people?status=current").json()
        self.assertEqual(people["counts"].get("removed"), 1)
        self.assertNotIn(self.bob.pk, [p["id"] for p in people["people"]])
        self.assertEqual([p["id"] for p in self.officer.get("/api/sc/people?status=removed").json()["people"]], [self.bob.pk])
        from club import newsletter
        self.assertNotIn(self.bob, newsletter.recipients())
        # Nothing to edit, email or grant until they're put back.
        self.assertEqual(self.officer.post(f"/api/sc/person/{self.bob.pk}/edit", json.dumps({"phone": "1"}),
                                           content_type="application/json").status_code, 409)
        self.assertEqual(o("/api/sc/send-link", {"person_id": self.bob.pk}).status_code, 409)
        self.assertEqual(o("/api/sc/role/grant", {"person_id": self.bob.pk, "role": "greeter"}).status_code, 409)
        # Joining again with the same address sends them to an officer, not round in circles.
        r = self.post("/api/join", {"addresses": HOME, "name": "Robert Hennessey", "email": self.bob.email})
        self.assertEqual(r.status_code, 409)
        self.assertIn("ended", r.json()["error"])

    def test_put_back_on_the_roster(self):
        before = rules.status(self.bob)
        self.remove(self.bob, reason="left")
        r = self.officer.post(f"/api/sc/person/{self.bob.pk}/restore", "{}", content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content)
        self.bob.refresh_from_db()
        self.assertEqual(rules.status(self.bob), before)
        self.assertTrue(AuditEntry.objects.filter(action="member-restore", subject=self.bob).exists())
        self.client.post("/api/auth/signout")
        self.assertEqual(self.sign_in_as(self.bob).status_code, 200)

    def test_a_test_record_is_erased_but_payments_and_the_audit_log_stay(self):
        Payment.objects.create(person=self.bob, purpose="renew", amount=35, method="cash")
        r = self.remove(self.bob, reason="duplicate")
        self.assertEqual(r.status_code, 200, r.content)
        self.bob.refresh_from_db()
        self.assertEqual((self.bob.name, self.bob.email, self.bob.phone, self.bob.addresses), ("Removed record", None, "", []))
        self.assertIsNone(self.bob.home_lat)
        self.assertTrue(self.bob.payments.exists())
        self.assertIn("was Robert Hennessey", AuditEntry.objects.get(action="member-remove").detail)
        self.assertEqual(AuditEntry.verify_chain()[1], None)
        self.assertEqual(self.officer.get("/api/sc/people?status=removed").json()["people"], [])
        r = self.officer.post(f"/api/sc/person/{self.bob.pk}/restore", "{}", content_type="application/json")
        self.assertEqual(r.status_code, 409)
        # The address is free for a fresh join.
        self.assertFalse(Person.objects.filter(email="robert.hennessey@example.com").exists())

    def test_what_is_refused(self):
        self.assertEqual(self.remove(self.bob).status_code, 400)  # a reason is needed
        self.assertEqual(self.remove(self.bob, reason="because").status_code, 400)
        self.assertEqual(self.remove(self.bob, reason="other").status_code, 400)  # "other" says why
        self.assertEqual(self.remove(self.linda, reason="moved").status_code, 403)  # never yourself
        carol = Person.objects.create(name="Carol Hennessey", email="carol.h@example.com", household_of=self.bob)
        r = self.remove(self.bob, reason="died")
        self.assertEqual(r.status_code, 409)
        self.assertIn("leads a household", r.json()["error"])
        # A household member can go; the leader's membership is untouched.
        self.assertEqual(self.remove(carol, reason="moved").status_code, 200)
        carol.refresh_from_db()
        self.assertIsNone(carol.household_of)
        self.assertEqual(self.remove(self.bob, reason="died").status_code, 200)
        self.assertEqual(self.remove(self.bob, reason="died").status_code, 409)  # already off
        # Members and greeters can't do it.
        self.client.post("/api/auth/signout")
        self.sign_in_as(Person.objects.get(email="mike.brandt@example.com"))
        self.assertEqual(self.post(f"/api/sc/person/{self.linda.pk}/remove", {"reason": "moved"}).status_code, 403)

    def test_reminders_skip_people_off_the_roster(self):
        from club import reminders
        Person.objects.filter(pk=self.bob.pk).update(term_end=rules.today() + timedelta(days=7), lifetime=False,
                                                     awaiting_welcome=False)
        self.remove(self.bob, reason="moved")
        reminders.send_due(only=self.bob.email)
        self.assertFalse(self.bob.reminders.exists())
        self.officer.post(f"/api/sc/person/{self.bob.pk}/restore", "{}", content_type="application/json")
        reminders.send_due(only=self.bob.email)
        self.assertTrue(self.bob.reminders.exists())  # so the filter, not something else, held it back


class JoinAddressTests(Base):
    """A tester at the party: a made-up address went through with no word (owner, 2026-12-13)."""

    def join(self, **a):
        return self.post("/api/join", {"name": "Pat Joiner", "email": "pat.joiner@example.org",
                                       "addresses": [{**HOME[0], **a}]})

    def test_an_incomplete_address_is_refused_at_the_field(self):
        self.assertEqual(self.post("/api/join", {"name": "Pat Joiner", "email": "p@example.org"}).json()["field"], "j-a1")
        self.assertEqual(self.join(line1="Main Street").json()["field"], "j-a1", "no house number")
        self.assertEqual(self.join(line1="PO Box 12").status_code, 200)
        self.assertEqual(self.join(city="").json()["field"], "j-city")
        self.assertEqual(self.join(zip="853").json()["field"], "j-zip")
        self.assertEqual(self.join(zip="85375-1234").status_code, 200, "ZIP+4 is fine")
        r = self.post("/api/join", {"name": "Pat Two", "email": "pat2@example.org",
                                    "addresses": [HOME[0], {"line1": "9 Lake Rd", "city": "Duluth", "state": "MN", "zip": "x"}]})
        self.assertEqual(r.json()["field"], "j-bzip")

    def test_the_map_check(self):
        from unittest import mock
        with override_settings(GEOCODER="census"):
            with mock.patch("club.geo.lookup", return_value=None):
                self.assertIs(self.post("/api/address-check", HOME[0]).json()["found"], False)
            with mock.patch("club.geo.lookup", return_value=(33.6, -112.4)):
                self.assertIs(self.post("/api/address-check", HOME[0]).json()["found"], True)
            with mock.patch("club.geo.lookup", side_effect=TimeoutError):
                self.assertIsNone(self.post("/api/address-check", HOME[0]).json()["found"], "the map's trouble isn't theirs")
            r = self.post("/api/address-check", {**HOME[0], "zip": ""}).json()
            self.assertEqual((r["found"], r["field"]), (False, "zip"))
            from django.core.cache import cache
            cache.clear()
            with mock.patch("club.geo.lookup", return_value=None) as look:
                for _ in range(25):
                    last = self.post("/api/address-check", HOME[0]).json()
                self.assertEqual(look.call_count, 20, "a limit per hour from one place")
                self.assertIsNone(last["found"])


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

HEADER_2026 = ["First Name", "Last Name", "Display Name", "Amount Paid", "Payment Method", "SC 2026", "Business",
               "EMAIL", "Update Email", "PHONE", "STREET ADDRESS", "CITY/STATE/ZIP", "Date Paid"]
HEADER_2025 = ["First Name", "Last Name", "Display Name", "Amount Paid", "Payment Method", "SC 2025", "Business",
               "EMAIL", "PHONE", "STREET ADDRESS", "CITY/STATE/ZIP", "Date Paid"]


def roster_book(path, rows_2026, rows_2025=(), rows_2021=()):
    """A made-up workbook shaped like the club's: one tab per year, newest first."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "2026"
    ws.append(HEADER_2026)
    for r in rows_2026:
        ws.append([r.get(k) for k in ("first", "last", "display", "amount", "method", "sc", "biz", "email",
                                      "new_email", "phone", "street", "csz", "date")])
    ws = wb.create_sheet("2025")
    ws.append(HEADER_2025)
    for r in rows_2025:
        ws.append([r.get(k) for k in ("first", "last", "display", "amount", "method", "sc", "biz", "email",
                                      "phone", "street", "csz", "date")])
    ws = wb.create_sheet("2021")
    ws.append(["First Name", "Last Name", "2021 Paid Member", "EMAIL"])
    for r in rows_2021:
        ws.append([r["first"], r["last"], "Yes", r["email"]])
    wb.create_sheet("former members").append(["FORMER MEMBERS", "EMAIL"])
    wb.save(path)


def zoe(**kw):
    return {"first": "Zoë ", "last": "Quill", "amount": 35, "method": "Paypal", "email": " Zoe.Quill@Example.com",
            "phone": "‭602-555-0101‬", "street": "1 Example Way", "csz": "Sun City West Az 85375",
            "date": datetime(2026, 1, 9), **kw}


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="pretend", POC=False, GEOCODER="off")
class RosterImportTests(TestCase):
    """Loading the club's membership spreadsheet must be safe to repeat with a newer copy (2026-12-09)."""

    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.path = f"{self.dir}/roster.xlsx"

    def run_import(self, *args):
        out = io.StringIO()
        call_command("import_roster", self.path, *args, stdout=out)
        return out.getvalue()

    def test_dry_run_saves_nothing(self):
        roster_book(self.path, [zoe()])
        out = self.run_import()
        self.assertIn("Would add: 1", out)
        self.assertFalse(Person.objects.exists())

    def test_a_paid_member_is_current_through_december_with_the_payment_dated(self):
        roster_book(self.path, [zoe()], rows_2021=[zoe(email="zoe.quill@example.com")])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertEqual((p.name, p.email, p.phone), ("Zoë Quill", "zoe.quill@example.com", "602-555-0101"))
        self.assertEqual(p.addresses[0]["city"], "Sun City West")
        self.assertEqual(p.addresses[0]["state"], "AZ")
        self.assertEqual((p.term_start, p.term_end), (date(2026, 1, 1), date(2026, 12, 31)))
        self.assertEqual(p.member_since, 2021, "the first year on any tab")
        pay = Payment.objects.get(person=p)
        self.assertEqual((pay.source, pay.method, str(pay.amount)), ("sheet:2026", "paypal", "35.00"))
        self.assertEqual(timezone.localtime(pay.paid_at).date(), date(2026, 1, 9))
        self.assertTrue(AuditEntry.objects.filter(action="roster-import").exists())

    def test_members_from_the_sheet_count_as_already_welcomed(self):
        """Only people who join in the app get the welcome call (owner, 2026-12-09)."""
        roster_book(self.path, [zoe()], rows_2021=[zoe(email="zoe.quill@example.com", date=datetime(2021, 2, 3))])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertFalse(p.awaiting_welcome)
        self.assertEqual(p.approved_on, date(2021, 1, 1), "January 1 of their first year on any tab")
        # A member loaded before this rule gets it on the next import, once.
        Person.objects.update(approved_on=None)
        self.assertIn("welcomed (from the sheet)", self.run_import("--apply"))
        self.assertIn("Unchanged: 1", self.run_import("--apply"))
        # Someone who joined in the app and is waiting for their call is left waiting.
        Person.objects.update(approved_on=None, awaiting_welcome=True)
        self.run_import("--apply")
        self.assertIsNone(Person.objects.get().approved_on)

    def test_the_same_row_twice_is_skipped_and_a_household_member_is_added_once(self):
        roster_book(self.path, [zoe(), zoe(), zoe(first="Al", amount=None)])
        out = self.run_import("--apply")
        self.assertIn("same email as row 2", out)
        self.assertEqual(Person.objects.count(), 2)
        self.run_import("--apply")
        self.assertEqual(Person.objects.count(), 2, "importing again adds no one")

    def test_importing_again_changes_nothing(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        out = self.run_import("--apply")
        self.assertIn("Unchanged: 1", out)
        self.assertEqual(Person.objects.count(), 1)
        self.assertEqual(Payment.objects.count(), 1)

    def test_a_newer_sheet_adds_people_and_applies_changes(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        roster_book(self.path, [zoe(phone="623-555-0199", date=datetime(2026, 1, 10)),
                                {"first": "Abe", "last": "Lane", "amount": 35, "method": "Check",
                                 "email": "abe.lane@example.com", "date": datetime(2026, 3, 2)}])
        out = self.run_import("--apply")
        self.assertIn("Added: 1", out)
        p = Person.objects.get(email="zoe.quill@example.com")
        self.assertEqual(p.phone, "623-555-0199")
        pay = Payment.objects.get(person=p)
        self.assertEqual(timezone.localtime(pay.paid_at).date(), date(2026, 1, 10), "the payment is corrected, not doubled")

    def test_what_a_member_changed_in_the_app_is_kept(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        p = Person.objects.get()
        p.phone = "(480) 555-0123"
        p.save()
        roster_book(self.path, [zoe(phone="623-555-0199")])
        out = self.run_import("--apply")
        p.refresh_from_db()
        self.assertEqual(p.phone, "480-555-0123")
        self.assertIn("phone: kept what's in the app", out)

    def test_a_term_is_never_shortened(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        p = Person.objects.get()
        p.term_end = date(2027, 2, 3)  # renewed in the app
        p.save()
        self.run_import("--apply")
        p.refresh_from_db()
        self.assertEqual(p.term_end, date(2027, 2, 3))

    def test_unpaid_this_year_falls_back_to_the_last_year_paid(self):
        abe25 = {"first": "Abe", "last": "Lane", "amount": 35, "method": "PayPal", "email": "abe.lane@example.com",
                 "date": datetime(2025, 2, 1)}
        roster_book(self.path, [{"first": "Abe", "last": "Lane", "email": "abe.lane@example.com"},
                                {"first": "Cy", "last": "Moss", "email": "cy.moss@example.com"}], rows_2025=[abe25])
        out = self.run_import("--apply")
        abe = Person.objects.get()
        self.assertEqual(abe.term_end, date(2025, 12, 31))
        self.assertIn("Cy Moss: on the 2026 tab, but no dues paid on any tab", out)
        self.assertFalse(Payment.objects.exists(), "only the roster tabs' payments are recorded")

    def test_perpetual_membership_is_lifetime(self):
        roster_book(self.path, [zoe(amount=0, sc="Perpetual Membership")])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertTrue(p.lifetime)
        self.assertFalse(Payment.objects.exists())

    def test_industry_in_the_sc_column_makes_an_industry_member(self):
        """D36: no dues, so no payment and no "no dues paid" skip, and a later import never undoes it."""
        roster_book(self.path, [zoe(amount=0, sc="Industry", date=None)])
        out = self.run_import("--apply")
        p = Person.objects.get()
        self.assertTrue(p.industry and not p.lifetime)
        self.assertEqual(rules.status(p), "industry")
        self.assertNotIn("no dues paid", out)
        self.assertFalse(Payment.objects.exists())
        roster_book(self.path, [zoe(amount=0, sc="")])
        self.run_import("--apply")
        self.assertTrue(Person.objects.get().industry)

    def test_the_update_email_column_moves_the_account(self):
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        roster_book(self.path, [zoe(new_email="zq@example.org")])
        self.run_import("--apply")
        self.assertEqual(Person.objects.get().email, "zq@example.org")

    def test_sheet_problems_are_reported_not_guessed(self):
        roster_book(self.path, [zoe(date=None), zoe(email="zoe.quill@example.com", first="Twin"),
                                zoe(email="not an email", first="Nobody"),
                                zoe(email="b@example.com", first="Bea", method="Water Contributions", date=46078,
                                    csz="Somewhere")])
        out = self.run_import("--apply")
        self.assertIn("dues paid, but no date", out)
        # A second person on the tab with the same email is a household member who shares it (D25).
        twin = Person.objects.get(name="Twin Quill")
        self.assertIsNone(twin.email)
        self.assertEqual(twin.household_of.name, "Zoë Quill")
        self.assertIn("paid dues of their own", out)
        self.assertIn("no usable email address", out)
        self.assertIn("recorded as Other", out)
        self.assertIn("couldn't read the city", out)
        bea = Person.objects.get(email="b@example.com")
        self.assertEqual(timezone.localtime(Payment.objects.get(person=bea).paid_at).date(), date(2026, 2, 25))
        self.assertFalse(Payment.objects.filter(person__email="zoe.quill@example.com").exists())

    def test_a_row_carried_over_from_last_year_is_flagged(self):
        roster_book(self.path, [zoe(date=datetime(2025, 5, 23))], rows_2025=[zoe(date=datetime(2025, 5, 23))])
        out = self.run_import()
        self.assertIn("may be carried over and 2026 unpaid", out)

    def test_dues_from_2027_run_twelve_months_from_the_day_received(self):
        from club import roster
        row = roster.Row(year=2027, line=2, name="A B", email="a@example.com", new_email="", phone="", address=None,
                         amount=35, method="paypal", method_text="PayPal", paid=date(2026, 12, 20), sc="")
        self.assertEqual(roster.term_for(row), (date(2026, 12, 20), date(2027, 12, 20)))

    def test_renewing_a_calendar_year_membership_starts_the_anniversary_on_payment_day(self):
        """Transition clause: 2027 dues run twelve months from the day received (2026-12-09)."""
        roster_book(self.path, [zoe()])
        self.run_import("--apply")
        p = Person.objects.get()
        self.assertTrue(rules.calendar_term(p))
        for on in (date(2026, 12, 15), date(2027, 1, 20)):  # early, and in the grace period
            self.assertEqual(rules.renewal_term(p, on), (on, rules.add_year(on)))
        rules.apply_renewal(p, timezone.make_aware(datetime(2027, 1, 20, 10)))
        self.assertEqual(p.term_end, date(2028, 1, 20))
        self.assertFalse(rules.calendar_term(p), "from then on it's an anniversary term like any other")
        self.assertEqual(rules.renewal_term(p, date(2028, 1, 5)), (date(2028, 1, 20), date(2029, 1, 20)))

    @override_settings(POC=True, MAIL_ONLY_TO=[])
    def test_the_test_site_refuses_without_its_email_gate(self):
        roster_book(self.path, [zoe()])
        with self.assertRaisesMessage(CommandError, "MAIL_ONLY_TO is empty"):
            self.run_import("--apply", "--allow-test-site")
        self.assertFalse(Person.objects.exists())

    @override_settings(POC=True, MAIL_ONLY_TO=["tester@example.org"])
    def test_the_test_site_loads_with_its_gate_and_the_flag(self):
        roster_book(self.path, [zoe()])
        with self.assertRaises(CommandError):
            self.run_import("--apply")
        self.run_import("--apply", "--allow-test-site")
        self.assertEqual(Person.objects.count(), 1)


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


class MapPointTests(Base):
    """An address the map can't place is kept, and an officer places it by hand."""
    def setUp(self):
        super().setUp()
        self.officer = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.officer, role="secretary")
        self.bob.addresses = [{"line1": "123 Nowhere Dr", "city": "Peoria", "state": "AZ", "zip": "85383"}]
        self.bob.email = "bob.real@club.test"  # geocode_members skips the sample members
        self.bob.save()

    def test_parse_point(self):
        from club.geo import parse_point
        self.assertEqual(parse_point("33.6375, -112.2401"), (33.6375, -112.2401))
        self.assertEqual(parse_point("33.6375 112.2401"), (33.6375, -112.2401), "minus sign forgotten")
        self.assertEqual(parse_point("(33.6375,-112.2401)"), (33.6375, -112.2401))
        for bad in ("", "33.6", "40.7, -74.0", "nowhere", None, "1, 2, 3"):
            self.assertIsNone(parse_point(bad), bad)

    def test_officer_places_a_flagged_address_and_a_new_address_clears_it(self):
        from unittest import mock
        from club import geo
        with override_settings(GEOCODER="nominatim"):
            with mock.patch("club.geo.lookup", return_value=None):
                geo.refresh_home(self.bob)
            self.sign_in_as(self.officer)
            r = self.client.get("/api/sc/map-checks").json()
            self.assertEqual([p["name"] for p in r["people"]], [self.bob.name])
            self.assertIn("Nowhere Dr", r["people"][0]["address"])
            url = f"/api/sc/person/{self.bob.pk}/map-point"
            self.assertEqual(self.post(url, {"point": "40.7, -74.0"}).status_code, 400, "not in Arizona")
            r = self.post(url, {"point": "33.71, -112.30"})
            self.assertEqual(r.status_code, 200)
            self.assertNotIn("33.71", json.dumps(r.json()), "map points never reach a browser")
            self.assertEqual(self.client.get("/api/sc/map-checks").json()["people"], [])
            self.bob.refresh_from_db()
            self.assertEqual((self.bob.home_lat, self.bob.home_manual), (33.71, True))
            with mock.patch("club.geo.lookup") as look:  # a run of geocode_members keeps it
                call_command("geocode_members", "--missing", stdout=io.StringIO())
                call_command("geocode_members", "--again", stdout=io.StringIO())
                look.assert_not_called()
            self.bob.refresh_from_db()
            self.assertEqual(self.bob.home_lat, 33.71)
            self.bob.addresses[0]["line1"] = "125 Nowhere Dr"  # the member moves
            self.bob.save()
            with mock.patch("club.geo.lookup", return_value=None):
                geo.refresh_home(self.bob)
            self.assertEqual((self.bob.home_lat, self.bob.home_manual), (None, False))
            with mock.patch("club.geo.lookup", return_value=(33.6, -112.2)):
                r = self.post(url, {"again": True})
            self.assertEqual(r.json()["person"]["status"], "found")
        self.assertTrue(AuditEntry.objects.filter(action="map-point", subject=self.bob).exists())

    def test_only_officers(self):
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get("/api/sc/map-checks").status_code, 403)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/map-point", {"point": "33.7, -112.3"}).status_code, 403)


class StreetForLookupTests(TestCase):
    def test_unit_parts_and_periods_are_left_out_of_the_lookup(self):
        """7 of 61 real Arizona addresses weren't found only because of these (2026-12-09)."""
        from club.geo import street_for_lookup as s
        self.assertEqual(s("4241 N 3rd Ave. Apt 2"), "4241 N 3rd Ave")
        self.assertEqual(s("100 W Main St, Unit 14B"), "100 W Main St")
        self.assertEqual(s("12 E Elm Dr #3"), "12 E Elm Dr")
        self.assertEqual(s("5 Suite Rd"), "5 Suite Rd", "a street named Suite is kept")
        self.assertEqual(s("8 Lot Ln Lot 7"), "8 Lot Ln")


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


class TestSiteMailTests(Base):
    """The test site emails only its testers once real members are loaded there (2026-12-09)."""

    @override_settings(MAIL_ONLY_TO=["tester@example.org"])
    def test_mail_to_anyone_else_is_held_not_sent(self):
        from club import mail
        mail.send("tester+dobby@Example.org", "Hi", "body")
        mail.send("real.member@example.net", "Hi", "body")
        rows = {m.to: m for m in OutboxEmail.objects.all()}
        self.assertEqual(rows["tester+dobby@Example.org"].status, "kept")
        held = rows["real.member@example.net"]
        self.assertEqual((held.status, held.body), ("held", ""))

    @override_settings(MAIL_ONLY_TO=["robert.hennessey@example.com"])
    def test_an_officer_cant_send_a_link_to_a_non_tester(self):
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="secretary")
        self.sign_in_as(self.bob)  # Bob is the tester, so his own code arrives
        self.client = Client()
        # Linda isn't a tester, so her own sign-in code is held; sign her in directly.
        _, code = issue(linda, linda.email, "self")
        self.post("/api/auth/code", {"email": linda.email, "code": code})
        gary = Person.objects.get(email="gary.morales@example.com")
        r = self.post("/api/sc/send-link", {"person_id": gary.pk})
        self.assertEqual(r.status_code, 409)
        self.assertIn("emails only its testers", r.json()["error"])
        self.assertFalse(SignIn.objects.filter(person=gary, kind="officer").exists())
        self.assertEqual(self.post("/api/sc/send-link", {"person_id": self.bob.pk}).status_code, 200)

    def test_production_sends_to_anyone(self):
        from club import mail
        self.assertTrue(mail.allowed("anyone@example.net"))


@override_settings(NEWSLETTER_DAY=14, NEWSLETTER_HOUR=9, NEWSLETTER_REMIND_DAYS=[11, 12], NEWSLETTER_START="2027-01")
class NewsletterTests(Base):
    """The editor uploads the month's PDF; members get a link on the 14th at 9 (DESIGN.md D16)."""
    PDF = b"%PDF-1.4\n% a tiny test file\n%%EOF\n"

    def setUp(self):
        super().setUp()
        import tempfile
        self.media = tempfile.mkdtemp()
        self.enterContext(override_settings(MEDIA_ROOT=Path(self.media)))
        self.editor = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.editor, role="editor", start=date(2026, 1, 1))
        self.officer = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=self.officer, role="treasurer", start=date(2026, 1, 1))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.media, ignore_errors=True)

    def at(self, y, m, d, h=10, mi=0):
        from zoneinfo import ZoneInfo
        return datetime(y, m, d, h, mi, tzinfo=ZoneInfo("America/Phoenix"))

    def upload(self, month, data=None, name="news.pdf"):
        from django.core.files.uploadedfile import SimpleUploadedFile
        f = SimpleUploadedFile(name, self.PDF if data is None else data, content_type="application/pdf")
        return self.client.post("/api/sc/newsletter/upload", {"month": month, "file": f})

    def test_upload_schedules_the_14th_at_9_and_a_late_one_for_next_morning(self):
        from unittest import mock
        from club import newsletter
        self.sign_in_as(self.editor)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 5)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 5)):
            r = self.upload("2027-01")
            self.assertEqual(r.status_code, 200, r.content)
            self.assertIn("January 14 at 9:00 am", r.json()["issue"]["send_at"])
            n = Newsletter.objects.get()
            self.assertTrue((Path(self.media) / "newsletters" / n.file).exists())
            self.assertRegex(n.file, r"^2027-01-[\w-]{12}\.pdf$", "the link can't be guessed before it's sent")
            old = n.file
            self.upload("2027-01", self.PDF + b"v2")  # a corrected copy replaces it at the same link
            n.refresh_from_db()
            self.assertEqual(n.file, old)
            self.assertTrue((Path(self.media) / "newsletters" / old).read_bytes().endswith(b"v2"))
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 2, 16, 15)), \
                mock.patch("club.rules.today", return_value=date(2027, 2, 16)):
            r = self.upload("2027-02")
            self.assertIn("February 17 at 9:00 am", r.json()["issue"]["send_at"])
            self.assertEqual(self.upload("2026-12").status_code, 400, "December was never uploaded, and its month is over")
            self.assertEqual(self.upload("2027-01").status_code, 200, "January, uploaded but not yet sent, can be replaced")
        self.assertEqual(newsletter.send_time(date(2027, 3, 1), self.at(2027, 3, 14, 8)), self.at(2027, 3, 14, 9))

    def test_bad_files_and_access(self):
        from unittest import mock
        with mock.patch("club.rules.today", return_value=date(2027, 1, 5)):
            self.sign_in_as(self.officer)
            self.assertEqual(self.upload("2027-01").status_code, 403, "only the newsletter editor")
            self.assertEqual(self.client.get("/api/sc/newsletter").status_code, 403)
            self.client.post("/api/auth/signout")
            self.sign_in_as(self.editor)
            self.assertEqual(self.upload("2027-01", b"<html>not a pdf").status_code, 400)
            self.assertEqual(self.upload("2027-05").status_code, 400, "only this month or next")
            self.assertEqual(self.upload("../../etc").status_code, 400)
            with override_settings(NEWSLETTER_MAX_MB=0):
                self.assertEqual(self.upload("2027-01").status_code, 400)
            self.assertEqual(Newsletter.objects.count(), 0)

    def test_paid_up_members_get_a_link_once_even_if_the_send_is_interrupted(self):
        from unittest import mock
        from club import newsletter
        self.sign_in_as(self.editor)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 5)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 5)):
            self.upload("2027-01")
        n = Newsletter.objects.get()
        want = {p.email for p in Person.objects.all() if rules.status(p, date(2027, 1, 14)) in newsletter.RECIPIENTS}
        self.assertTrue(want)
        lapsed = [p for p in Person.objects.all() if rules.status(p, date(2027, 1, 14)) == "lapsed"]
        self.assertTrue(lapsed)
        OutboxEmail.objects.all().delete()
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 14, 8, 45)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 14)):
            self.assertEqual(newsletter.tick(), [], "not before 9")
        real_send, calls = mail.send, []
        def flaky(to, subj, body):  # Gmail stops answering part-way through
            calls.append(to)
            if len(calls) == 3:
                raise KeyboardInterrupt
            return real_send(to, subj, body)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 14, 9)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 14)):
            with mock.patch("club.mail.send", side_effect=flaky), self.assertRaises(KeyboardInterrupt):
                newsletter.tick()
            self.assertEqual([x.pk for x in newsletter.tick()], [n.pk])
            self.assertEqual(newsletter.tick(), [], "sent once")
        got = list(OutboxEmail.objects.filter(subject__contains="January 2027").values_list("to", flat=True))
        self.assertEqual(sorted(got), sorted(want), "each paid-up member exactly once, no lapsed members")
        m = OutboxEmail.objects.filter(subject__contains="January 2027").first()
        self.assertIn(f"/newsletters/{n.file}", m.body)
        self.assertNotIn("unsubscribe", m.body.lower(), "no opt-out for members")
        n.refresh_from_db()
        self.assertIsNotNone(n.sent_at)
        with mock.patch("club.rules.today", return_value=date(2027, 1, 20)):
            r = self.client.get("/api/sc/newsletter").json()
        self.assertEqual(r["sent"][0]["counts"]["sent"], len(want))
        self.assertEqual([o["month"] for o in r["open"]], ["2027-02"], "January is done")

    def test_test_site_holds_members_copies(self):
        from unittest import mock
        from club import newsletter
        n = Newsletter.objects.create(month=date(2027, 1, 1), file="2027-01-x.pdf", send_at=self.at(2027, 1, 14, 9))
        with override_settings(MAIL_ONLY_TO=[self.bob.email]), \
                mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 14, 9, 15)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 14)):
            newsletter.tick()
        c = newsletter.counts(n)
        self.assertEqual(c["sent"], 1)
        self.assertGreater(c["held"], 3)
        self.assertFalse(OutboxEmail.objects.filter(status="held").exclude(body="").exists(), "held mail keeps no body")

    def test_reminders_to_the_editor_then_the_officers(self):
        from unittest import mock
        from club import newsletter
        def run(d, h=9):
            with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, d, h)), \
                    mock.patch("club.rules.today", return_value=date(2027, 1, d)):
                newsletter.tick()
            return list(OutboxEmail.objects.order_by("id").values_list("to", "subject"))
        OutboxEmail.objects.all().delete()
        self.assertEqual(run(10), [])
        self.assertEqual(run(11, 8), [], "not before 9")
        self.assertEqual(run(11), [(self.editor.email, "Reminder: the January newsletter")])
        run(11, 15)
        self.assertEqual(len(run(11, 16)), 1, "once a day")
        got = run(12)[1:]
        self.assertIn((self.editor.email, "Another reminder: the January newsletter"), got)
        self.assertIn((self.officer.email, "The January newsletter isn't uploaded yet"), got)
        got = run(14)[3:]
        self.assertEqual({s for _, s in got}, {"The January newsletter didn't go out today"})
        self.assertEqual({t for t, _ in got}, {self.editor.email, self.officer.email})
        OutboxEmail.objects.all().delete()
        Newsletter.objects.create(month=date(2027, 2, 1), file="2027-02-x.pdf", send_at=self.at(2027, 2, 14, 9))
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 2, 11, 9)), \
                mock.patch("club.rules.today", return_value=date(2027, 2, 11)):
            newsletter.tick()
        self.assertFalse(OutboxEmail.objects.exists(), "no reminder once it's uploaded")
        Newsletter.objects.all().delete()  # nothing waiting to be sent, so any email would be a reminder
        with override_settings(NEWSLETTER_START=""):
            with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 3, 12, 9)), \
                    mock.patch("club.rules.today", return_value=date(2027, 3, 12)):
                newsletter.tick()
        self.assertFalse(OutboxEmail.objects.exists(), "no reminders on a site without NEWSLETTER_START")
        with mock.patch("django.utils.timezone.now", return_value=self.at(2026, 12, 12, 9)), \
                mock.patch("club.rules.today", return_value=date(2026, 12, 12)):
            newsletter.tick()
        self.assertFalse(OutboxEmail.objects.exists(), "none for months before NEWSLETTER_START")

    def test_review_fixes(self):
        """The ux-review of 2026-12-09: file name, sending and late states, emails with a next step."""
        from unittest import mock
        from club import newsletter
        self.assertEqual([newsletter.hour_text(h) for h in (9, 12, 14, 0)], ["9:00 am", "12:00 pm", "2:00 pm", "12:00 am"])
        self.assertEqual(newsletter.clean_name("C:\\Users\\jim\\AZAV Dec 2026.pdf"), "AZAV Dec 2026.pdf")
        self.assertEqual(newsletter.clean_name("../../x\x00.pdf"), "x.pdf")
        self.sign_in_as(self.editor)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 5)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 5)):
            r = self.client.get("/api/sc/newsletter").json()
            self.assertEqual([(o["month"], o["late"]) for o in r["open"]], [("2027-01", False), ("2027-02", False)])
            r = self.upload("2027-01", name="AZAV Jan 2027.pdf").json()["issue"]
            self.assertEqual((r["file_name"], r["sending"]), ("AZAV Jan 2027.pdf", False))
            self.post("/api/sc/newsletter/send-now", {"month": "2027-01"})
            self.assertTrue(self.client.get("/api/sc/newsletter").json()["open"][0]["issue"]["sending"])
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 2, 16)), \
                mock.patch("club.rules.today", return_value=date(2027, 2, 16)):
            opened = self.client.get("/api/sc/newsletter").json()["open"]
            self.assertEqual(opened[0]["month"], "2027-01", "January, still waiting to go, stays first")
            o = opened[1]
            self.assertEqual((o["month"], o["late"]), ("2027-02", True))
            self.assertIn("February 17 at 9:00 am", o["scheduled"])
        n = Newsletter.objects.get()
        with override_settings(NEXT_MEETING="Our next meeting is on Wednesday, January 27."):
            text = newsletter.letter(n, self.bob).text()
        self.assertIn("Open the newsletter", text)
        self.assertIn("Wednesday, January 27", text)
        OutboxEmail.objects.all().delete()
        n.send_at, n.sent_at = self.at(2027, 1, 14, 9), None
        n.save()
        real = mail.send
        def bounce(to, subj, body):
            if to == self.bob.email:
                raise mail.MailError("refused")
            return real(to, subj, body)
        with mock.patch("club.mail.send", side_effect=bounce), \
                mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 14, 9)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 14)):
            newsletter.tick()
        note = OutboxEmail.objects.get(to=self.officer.email, subject__contains="didn't reach 1 member")
        self.assertIn(self.bob.name, note.body)
        self.assertIn(self.bob.email, note.body)
        self.assertFalse(OutboxEmail.objects.filter(to=self.editor.email, subject__contains="didn't reach").exists(),
                         "names go to officers, not the editor")

    def test_officer_and_late_emails_say_what_to_do(self):
        from unittest import mock
        from club import newsletter
        OutboxEmail.objects.all().delete()
        for d in (11, 12, 14):
            with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, d, 9)), \
                    mock.patch("club.rules.today", return_value=date(2027, 1, d)):
                newsletter.tick()
        officer = OutboxEmail.objects.get(to=self.officer.email, subject="The January newsletter isn't uploaded yet").body
        self.assertIn("Settings tab", officer)
        self.assertIn("/sc/#settings", officer)
        second = OutboxEmail.objects.get(to=self.editor.email, subject__startswith="Another reminder").body
        self.assertIn("officers are getting a note", second)
        missed = OutboxEmail.objects.get(to=self.editor.email, subject="The January newsletter didn't go out today").body
        self.assertIn("/sc/#newsletter", missed)
        self.assertNotIn(":00 am am", missed)

    def test_replace_keeps_the_link_even_after_sending(self):
        """Owner, 2026-12-09: the newsletter editor can upload a fix when members report errors; the emailed link
        stays the same and opens the corrected copy."""
        from unittest import mock
        from club import newsletter
        self.sign_in_as(self.editor)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 5)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 5)):
            link = self.upload("2027-01").json()["issue"]["url"]
            self.assertEqual(self.upload("2027-01", self.PDF + b"v2").json()["issue"]["url"], link)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 14, 9)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 14)):
            newsletter.tick()
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 20)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 20)):
            r = self.upload("2027-01", self.PDF + b"v3", name="AZAV Jan 2027 fixed.pdf")
            self.assertEqual(r.status_code, 200, r.content)
            self.assertEqual(r.json()["issue"]["url"], link)
        n = Newsletter.objects.get()
        self.assertTrue((Path(self.media) / "newsletters" / n.file).read_bytes().endswith(b"v3"))
        self.assertEqual(n.original_name, "AZAV Jan 2027 fixed.pdf")
        self.assertEqual(len(list((Path(self.media) / "newsletters").iterdir())), 1, "no stray copies")
        sends = n.sends.count()
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 20, 10)):
            self.assertEqual(newsletter.tick(), [], "a fix isn't emailed again")
        self.assertEqual(n.sends.count(), sends)
        self.assertTrue(AuditEntry.objects.filter(action="newsletter-upload", detail__contains="after sending").exists())

    def test_last_months_waiting_issue_stays_visible(self):
        """Uploaded late on Dec 31, it goes out Jan 1 at 9; on Jan 1 at 8 it must still be on the screen."""
        from unittest import mock
        self.sign_in_as(self.editor)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2026, 12, 31, 23)), \
                mock.patch("club.rules.today", return_value=date(2026, 12, 31)):
            self.upload("2026-12")
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 1, 8)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 1)):
            r = self.client.get("/api/sc/newsletter").json()
            self.assertEqual(r["open"][0]["month"], "2026-12")
            self.assertTrue(r["open"][0]["issue"])
            self.assertEqual(self.upload("2026-12").status_code, 200, "can still be replaced")
            self.assertEqual(self.post("/api/sc/newsletter/remove", {"month": "2026-12"}).status_code, 200)
            self.assertEqual(self.upload("2026-12").status_code, 400, "a month that's over can't be started late")

    def test_club_email_down_retries_instead_of_marking_sent(self):
        from unittest import mock
        from club import newsletter
        n = Newsletter.objects.create(month=date(2027, 1, 1), file="2027-01-x.pdf", send_at=self.at(2027, 1, 14, 9))
        down = mail.MailError("Gmail refused the message (401)")
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 14, 9)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 14)):
            with mock.patch("club.mail.send", side_effect=down):
                self.assertEqual(newsletter.tick(), [])
            n.refresh_from_db()
            self.assertIsNone(n.sent_at, "not sent while the club's email is down")
            self.assertTrue(n.problem)
            self.assertEqual(newsletter.counts(n)["failed"], 0, "no one is written off")
            self.sign_in_as(self.editor)
            issue_json = self.client.get("/api/sc/newsletter").json()["open"][0]["issue"]
            self.assertTrue(issue_json["problem"])
            OutboxEmail.objects.all().delete()
            self.assertEqual([x.pk for x in newsletter.tick()], [n.pk], "the next run sends it")
        n.refresh_from_db()
        self.assertEqual((newsletter.counts(n)["failed"], n.problem), (0, ""))
        self.assertGreater(newsletter.counts(n)["sent"], 3)

    def test_remove_is_refused_once_sending_has_begun(self):
        from unittest import mock
        self.sign_in_as(self.editor)
        with mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 5)), \
                mock.patch("club.rules.today", return_value=date(2027, 1, 5)):
            self.upload("2027-01")
            self.post("/api/sc/newsletter/send-now", {"month": "2027-01"})
            r = self.post("/api/sc/newsletter/remove", {"month": "2027-01"})
            self.assertEqual(r.status_code, 409)
            self.assertIn("replace", r.json()["error"])
        self.assertTrue(Newsletter.objects.exists())

    def test_send_now_test_copy_and_remove(self):
        from unittest import mock
        self.sign_in_as(self.editor)
        with mock.patch("club.rules.today", return_value=date(2027, 1, 5)), \
                mock.patch("django.utils.timezone.now", return_value=self.at(2027, 1, 5)):
            self.upload("2027-01")
            OutboxEmail.objects.all().delete()
            r = self.post("/api/sc/newsletter/test", {"month": "2027-01"})
            self.assertEqual(list(OutboxEmail.objects.values_list("to", flat=True)), [self.editor.email])
            f = Newsletter.objects.get().file
            self.assertEqual(self.post("/api/sc/newsletter/remove", {"month": "2027-01"}).status_code, 200)
            self.upload("2027-01")
            self.post("/api/sc/newsletter/send-now", {"month": "2027-01"})
            self.assertEqual(Newsletter.objects.get().send_at, self.at(2027, 1, 5))
            Newsletter.objects.all().delete()
            self.assertFalse(Newsletter.objects.exists())
            self.assertFalse((Path(self.media) / "newsletters" / f).exists())
        self.assertTrue(AuditEntry.objects.filter(action="newsletter-upload").exists())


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


class RenewalReminderTests(Base):
    """Reminder emails 30 and 7 days before a member's date, on the day and 30 days after (DESIGN.md D11)."""
    END = date(2027, 3, 15)

    def setUp(self):
        super().setUp()
        self.bob.lifetime, self.bob.awaiting_welcome = False, False
        self.bob.term_start, self.bob.term_end = date(2026, 3, 16), self.END
        self.bob.save()

    def run_on(self, day):
        from club import reminders
        with override_settings(MAIL_BACKEND="outbox"):
            return reminders.send_due(day)

    def mails(self):
        return list(OutboxEmail.objects.filter(to=self.bob.email).order_by("id"))

    def test_each_stage_goes_out_once_and_none_after_the_grace_period(self):
        sent_on = []
        d = self.END - timedelta(days=45)
        while d <= self.END + timedelta(days=90):
            before = len(self.mails())
            self.run_on(d)
            self.run_on(d)  # a second run the same day sends nothing more
            if len(self.mails()) > before:
                self.assertEqual(len(self.mails()), before + 1)
                sent_on.append((d - self.END).days)
            d += timedelta(days=1)
        self.assertEqual(sent_on, [-30, -7, 0, 30])

    def test_the_email_counts_the_days_and_links_to_renew(self):
        self.run_on(self.END - timedelta(days=30))
        m = self.mails()[-1]
        self.assertEqual(m.subject, "Your AZAVClub membership is due for renewal on March 15")
        self.assertIn("runs through Monday, March 15, 30 days from now", m.body)
        self.assertIn("/members/#renew", m.body)
        self.assertIn("$35.00 for another year, through Wednesday, March 15, 2028", m.body)
        self.assertIn("cash or check", m.body)
        self.run_on(self.END + timedelta(days=30))
        m = self.mails()[-1]
        self.assertEqual(m.subject, "Please renew your AZAVClub membership")
        self.assertIn("ran through Monday, March 15", m.body)
        self.assertIn("until Friday, May 14", m.body)
        self.assertIn("so you keep your renewal date", m.body)
        self.assertNotIn("early", m.body)

    def test_a_missed_run_sends_only_the_latest_and_spaces_them_out(self):
        self.run_on(self.END - timedelta(days=5))  # the server was down from day -30 to -6
        self.assertEqual(len(self.mails()), 1)
        self.assertIn("5 days from now", self.mails()[0].body)
        self.run_on(self.END - timedelta(days=4))
        self.run_on(self.END - timedelta(days=3))
        self.assertEqual(len(self.mails()), 1)
        self.run_on(self.END)
        self.assertEqual(len(self.mails()), 2)

    def test_after_renewing_the_old_years_reminders_stop(self):
        self.run_on(self.END - timedelta(days=30))
        rules.apply_renewal(self.bob, timezone.make_aware(datetime(2027, 2, 20, 10)))
        self.bob.save()
        for days in (-7, 0, 30):
            self.run_on(self.END + timedelta(days=days))
        self.assertEqual(len(self.mails()), 1)
        self.run_on(date(2028, 2, 14))  # 30 days before the new date
        self.assertEqual(len(self.mails()), 2)

    def test_no_reminders_for_lifetime_lapsed_or_payments_on_their_way(self):
        day = self.END - timedelta(days=7)
        self.bob.lifetime = True
        self.bob.save()
        self.run_on(day)
        self.bob.lifetime = False
        self.bob.save()
        Checkout.objects.create(purpose="renew", person=self.bob, amount=35, pending_since=timezone.now())
        self.run_on(day)
        Checkout.objects.all().delete()
        self.run_on(self.END + timedelta(days=61))  # lapsed
        self.assertEqual(self.mails(), [])

    def test_a_new_member_not_yet_welcomed_still_gets_reminders(self):
        """Their year runs from payment (D19), so it ends like anyone's."""
        self.bob.awaiting_welcome = True
        self.bob.save()
        self.run_on(self.END - timedelta(days=7))
        self.assertEqual(len(self.mails()), 1)

    def test_a_calendar_year_member_hears_that_the_day_they_pay_becomes_their_date(self):
        self.bob.term_end, self.bob.sheet_row = date(2026, 12, 31), {"name": self.bob.name}
        self.bob.save()
        self.run_on(date(2026, 12, 1))
        self.assertIn("that day becomes your club anniversary", self.mails()[-1].body)

    @override_settings(MAIL_ONLY_TO=["someone.else@example.com"])
    def test_the_test_site_holds_them_and_does_not_retry(self):
        from club.models import RenewalReminder
        self.run_on(self.END - timedelta(days=7))
        self.run_on(self.END - timedelta(days=7))
        self.assertEqual([m.status for m in self.mails()], ["held"])
        self.assertEqual(RenewalReminder.objects.get(person=self.bob).result, "held")

    def test_a_failed_email_is_tried_again_next_run(self):
        from unittest import mock
        from club import reminders
        with mock.patch("club.mail.send", side_effect=mail.MailError("down")):
            c = reminders.send_due(self.END - timedelta(days=7))
        self.assertGreaterEqual(c["failed"], 1)
        self.assertLessEqual(c["failed"], reminders.OUTAGE, "it stops once the club's email looks down")
        self.run_on(self.END - timedelta(days=6))
        self.assertEqual(len(self.mails()), 1)

    def test_only_sends_just_that_members_and_the_rest_still_get_theirs(self):
        from club import reminders
        day = self.END - timedelta(days=7)
        hal = Person.objects.get(email="hal.simmons@example.com")
        hal.lifetime, hal.awaiting_welcome, hal.term_end = False, False, self.END
        hal.save()
        reminders.send_due(day, only=self.bob.email.upper())
        self.assertEqual(len(self.mails()), 1)
        self.assertFalse(OutboxEmail.objects.filter(to=hal.email).exists())
        reminders.send_due(day)
        self.assertEqual(len(self.mails()), 1)
        self.assertEqual(OutboxEmail.objects.filter(to=hal.email).count(), 1)

    @override_settings(RENEWAL_REMINDERS=False)
    def test_switched_off_sends_nothing(self):
        from club import reminders
        self.assertEqual(reminders.send_due(self.END - timedelta(days=7)), {"sent": 0, "held": 0, "failed": 0})
        self.assertEqual(self.mails(), [])

    def test_the_command_runs_and_audits(self):
        with mock_today(self.END - timedelta(days=7)):
            out = io.StringIO()
            call_command("renewal_reminders", stdout=out)
        self.assertIn("Renewal reminders:", out.getvalue())
        self.assertTrue(AuditEntry.objects.filter(action="renewal-reminders").exists())


def mock_today(d):
    from unittest import mock
    return mock.patch("club.rules.today", return_value=d)


class PortraitTests(Base):
    """Member portraits (DESIGN.md D27): a face counts as a name. Officers add the drawing the member
    approved; it is shown to exactly the people who may see the name, and its file never leaves
    the server any other way."""

    def setUp(self):
        super().setUp()
        import tempfile
        self.media = tempfile.mkdtemp()
        self.enterContext(override_settings(MEDIA_ROOT=Path(self.media)))
        self.officer = Person.objects.get(email="hal.simmons@example.com")  # the Secretary makes the portraits
        Role.objects.create(person=self.officer, role="treasurer", start=date(2026, 1, 1))
        Role.objects.create(person=self.officer, role="secretary", start=date(2026, 1, 1))
        self.friend = Person.objects.get(email="linda.park@example.com")
        st = {p: rules.status(p) for p in Person.objects.all()}
        self.candidate = next(p for p in st if not rules.welcomed(p) and st[p] == "current")  # joined, not yet welcomed (D19)
        self.lapsed = next(p for p, s in st.items() if s == "lapsed")
        self.assertIn(st[self.bob], ("current", "soon", "grace", "lifetime"))
        self.assertIn(st[self.friend], ("current", "soon", "grace", "lifetime"))

    def tearDown(self):
        import shutil
        shutil.rmtree(self.media, ignore_errors=True)

    @staticmethod
    def picture(size=(600, 800), fmt="JPEG", gps=True):
        from PIL import Image
        img = Image.new("RGB", size, (120, 90, 60))
        out = io.BytesIO()
        kw = {}
        if gps and fmt == "JPEG":
            exif = Image.Exif()
            exif[0x010F] = "PhoneMaker"  # camera make
            exif[0x8825] = {1: "N", 2: (33.0, 36.0, 0.0)}  # where the photo was taken
            kw["exif"] = exif.tobytes()
        img.save(out, format=fmt, **kw)
        out.seek(0)
        out.name = f"selfie.{fmt.lower()}"
        return out

    def upload(self, person, f=None):
        return self.client.post(f"/api/sc/person/{person.pk}/portrait", {"file": f or self.picture()})

    def add_for_bob(self):
        self.sign_in_as(self.officer)
        r = self.upload(self.bob)
        self.assertEqual(r.status_code, 200, r.content)
        self.client.post("/api/auth/signout")
        return Person.objects.get(pk=self.bob.pk).portrait

    def get(self, token, size="s"):
        return self.client.get(f"/api/portrait/{token}/{size}")

    def test_officer_adds_it_cleaned_and_sized(self):
        from PIL import Image
        token = self.add_for_bob()
        self.assertTrue(token)
        folder = Path(self.media) / "portraits"
        files = sorted(f.name for f in folder.iterdir())
        self.assertEqual(files, sorted([f"{token}.jpg", f"{token}-s.webp", f"{token}-l.webp"]))
        for name, px in [(f"{token}-s.webp", 256), (f"{token}-l.webp", 1024), (f"{token}.jpg", 600)]:
            with Image.open(folder / name) as im:
                self.assertEqual(im.size, (px, px), name)  # square, cropped from the 600x800 selfie
                self.assertFalse(im.getexif(), f"{name} kept the photo's hidden details")
        self.assertEqual((folder / f"{token}.jpg").stat().st_mode & 0o777, 0o600)
        e = AuditEntry.objects.filter(action="member-edit", subject=self.bob).latest("id")
        self.assertEqual(e.detail, "picture added")

    def test_shown_only_to_those_who_see_the_name(self):
        token = self.add_for_bob()
        self.assertEqual(self.get(token).status_code, 401)  # the public
        self.sign_in_as(self.bob)  # their own
        r = self.get(token)
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/webp"))
        self.assertIn("private", r["Cache-Control"])
        self.assertEqual(self.client.get("/api/me").json()["person"]["portrait"], token)
        self.sign_in_as(self.friend)  # an approved member: in the finder, and the picture
        self.assertEqual(self.get(token, "l").status_code, 200)
        listed = {m["name"]: m["portrait"] for m in self.client.get("/api/finder").json()["members"]}
        self.assertEqual(listed[self.bob.name], token)
        for who in [self.candidate, self.lapsed]:  # no names for them, so no faces either
            self.sign_in_as(who)
            self.assertEqual(self.get(token).status_code, 404, rules.status(who))
        greeter = self.lapsed
        Role.objects.create(person=greeter, role="greeter", start=date(2026, 1, 1))
        self.sign_in_as(greeter)  # the door shows names, so it shows faces
        self.assertEqual(self.get(token).status_code, 200)
        found = self.client.get("/api/sc/search?q=robert").json()["people"]
        self.assertEqual(found[0]["portrait"], token)
        self.post("/api/sc/checkin", {"person_id": self.bob.pk})  # today's check-ins list, too
        rows = {c["name"]: c["portrait"] for c in self.client.get("/api/sc/checkins").json()["checkins"]}
        self.assertEqual(rows[self.bob.name], token)
        # The heading's "this morning" comes from each check-in's own hour in Arizona, not the clock now.
        from django.utils import timezone
        hours = {c["name"]: c["hour"] for c in self.client.get("/api/sc/checkins").json()["checkins"]}
        self.assertEqual(hours[self.bob.name], timezone.localtime(CheckIn.objects.get(person=self.bob).at).hour)
        Role.objects.create(person=self.bob, role="sc_member", start=date(2026, 1, 1))
        self.sign_in_as(self.officer)  # and the Roles list in Settings
        held = {h["name"]: h["portrait"] for h in self.client.get("/api/sc/roles").json()["holders"]}
        self.assertEqual(held[self.bob.name], token)

    def test_off_the_roster_shows_no_face(self):
        token = self.add_for_bob()
        self.sign_in_as(self.officer)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/remove", {"reason": "moved"}).status_code, 200)
        self.assertEqual(self.get(token).status_code, 404)
        self.assertIsNone(self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["portrait"])
        self.assertTrue((Path(self.media) / "portraits" / f"{token}.jpg").exists(), "kept in case they come back")

    def test_erasing_a_duplicate_deletes_it(self):
        token = self.add_for_bob()
        self.sign_in_as(self.officer)
        self.post(f"/api/sc/person/{self.bob.pk}/remove", {"reason": "duplicate"})
        self.assertEqual(Person.objects.get(pk=self.bob.pk).portrait, "")
        self.assertEqual(list((Path(self.media) / "portraits").iterdir()), [])

    def test_replace_and_remove_delete_the_old_files(self):
        old = self.add_for_bob()
        self.sign_in_as(self.officer)
        self.upload(self.bob)
        new = Person.objects.get(pk=self.bob.pk).portrait
        self.assertNotEqual(old, new)
        names = {f.name for f in (Path(self.media) / "portraits").iterdir()}
        self.assertFalse(any(n.startswith(old) for n in names))
        self.assertEqual(self.get(old).status_code, 404)
        r = self.post(f"/api/sc/person/{self.bob.pk}/portrait/remove")
        self.assertIsNone(r.json()["person"]["portrait"])
        self.assertEqual(list((Path(self.media) / "portraits").iterdir()), [])
        details = list(AuditEntry.objects.filter(action="member-edit", subject=self.bob).values_list("detail", flat=True))
        self.assertEqual(details, ["picture added", "picture replaced", "picture removed"])

    def test_only_real_pictures(self):
        self.sign_in_as(self.officer)
        for name, data in [("notes.txt", b"hello"), ("x.pdf", b"%PDF-1.4\n%%EOF"), ("x.jpg", b"\xff\xd8\xff" + b"0" * 500),
                           ("tiny.png", self.picture((100, 100), "PNG").read()), ("x.gif", self.picture((300, 300), "GIF").read())]:
            f = io.BytesIO(data)
            f.name = name
            r = self.upload(self.bob, f)
            self.assertEqual(r.status_code, 400, name)
        self.assertEqual(self.client.post(f"/api/sc/person/{self.bob.pk}/portrait", {}).status_code, 400)
        from unittest import mock
        with mock.patch("club.portraits.MAX_MB", 0):  # larger than the limit
            self.assertEqual(self.upload(self.bob).status_code, 400)
        self.assertEqual(Person.objects.get(pk=self.bob.pk).portrait, "")
        self.assertFalse((Path(self.media) / "portraits").exists() and any((Path(self.media) / "portraits").iterdir()))
        png = self.picture((400, 300), "PNG")  # a PNG is fine, and comes out square
        self.assertEqual(self.upload(self.bob, png).status_code, 200)

    def test_only_the_portrait_role_adds_one(self):
        """Only whoever holds PORTRAIT_ROLE (the Secretary for now), never another officer or SC member,
        and never a member changing their own (owner, 2026-12-15)."""
        self.sign_in_as(self.bob)  # a member, for their own picture
        self.assertEqual(self.upload(self.bob).status_code, 403)
        treasurer = Person.objects.get(email="walt.brenner@example.com")
        Role.objects.create(person=treasurer, role="treasurer", start=date(2026, 1, 1))
        Role.objects.create(person=treasurer, role="admin", start=date(2026, 1, 1))
        self.sign_in_as(treasurer)  # an officer with every other permission
        self.assertEqual(self.upload(self.bob).status_code, 403)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/portrait/remove").status_code, 403)
        self.assertFalse(self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["can_picture"])
        self.sign_in_as(self.officer)  # the Secretary, for someone else and for themselves
        self.assertTrue(self.client.get(f"/api/sc/person/{self.bob.pk}").json()["person"]["can_picture"])
        self.assertEqual(self.upload(self.bob).status_code, 200)
        self.assertEqual(self.upload(self.officer).status_code, 200)
        with override_settings(PORTRAIT_ROLE="webmaster"):  # the job moved to another role
            self.assertEqual(self.upload(self.bob).status_code, 403)
        self.assertEqual(self.client.post("/api/sc/person/999999/portrait", {"file": self.picture()}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/sc/person/{self.bob.pk}/portrait").status_code, 405)

    def test_odd_paths_find_nothing(self):
        token = self.add_for_bob()
        self.sign_in_as(self.bob)
        for path in [f"{token}/original", f"{token}/x", "..%2f..%2fsettings/s", f"{token[:10]}/s",
                     "A" * 40 + "/s", f"{token}.jpg/s", "%00/s"]:
            r = self.client.get(f"/api/portrait/{path}")
            self.assertIn(r.status_code, (404,), path)
        self.assertEqual(self.client.post(f"/api/portrait/{token}/s").status_code, 405)

    @override_settings(PORTRAIT_ROLE="secretary")
    def test_selfies_go_to_the_role_holder(self):
        Role.objects.filter(role="secretary").delete()
        self.sign_in_as(self.bob)
        self.assertIsNone(self.client.get("/api/me").json()["portrait_contact"])  # no one has the role
        Role.objects.create(person=self.friend, role="secretary", start=date(2026, 1, 1))
        later = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=later, role="secretary", start=date(2026, 6, 1))
        c = self.client.get("/api/me").json()["portrait_contact"]
        self.assertEqual(c, {"first": self.friend.first, "email": self.friend.email})  # longest held
        with override_settings(PORTRAIT_ROLE="webmaster"):
            self.assertIsNone(self.client.get("/api/me").json()["portrait_contact"])
        self.client.post("/api/auth/signout")
        self.assertIsNone(self.client.get("/api/me").json()["portrait_contact"])  # nothing for the public
        self.add_for_bob()
        self.sign_in_as(self.bob)  # with a portrait: whom to ask to change it
        self.assertEqual(self.client.get("/api/me").json()["portrait_contact"]["first"], self.friend.first)


class MetTests(Base):
    """Scanning another member's club card (DESIGN.md D28): an approved member sees what the Members
    tab would show them, keeps a private note, and learns nothing the tab wouldn't tell them."""

    def setUp(self):
        super().setUp()
        st = {p: rules.status(p) for p in Person.objects.all()}
        approved = ("current", "soon", "grace", "lifetime")
        self.friend = Person.objects.get(email="linda.park@example.com")
        self.candidate = next(p for p in st if not rules.welcomed(p) and st[p] == "current")  # joined, not yet welcomed (D19)
        self.lapsed = next(p for p, s in st.items() if s == "lapsed")
        self.assertIn(st[self.bob], approved)
        self.assertIn(st[self.friend], approved)
        self.sign_in_as(self.bob)

    def scan(self, code):
        return self.post("/api/met/scan", {"code": code})

    def test_scanning_a_member_shows_their_card_and_remembers_them(self):
        r = self.scan(self.friend.card_token).json()
        m = r["met"]
        self.assertEqual(m["name"], self.friend.name)
        self.assertFalse(r["again"])
        for never in ("addresses", "city", "email_address", "card_token", "home_lat", "status"):
            self.assertNotIn(never, m)
        self.assertNotIn(self.friend.card_token, json.dumps(r))
        # The card's QR code as the app draws it, lower case and all, finds them too.
        r = self.scan("AZAVClub card " + self.friend.card_token.lower()).json()
        self.assertTrue(r["again"])
        self.assertEqual(Met.objects.filter(owner=self.bob).count(), 1)
        self.assertTrue(AuditEntry.objects.filter(actor=self.bob, action="met-scan", subject=self.friend).exists())
        self.assertEqual([x["name"] for x in self.client.get("/api/met").json()["met"]], [self.friend.name])

    def test_cards_that_arent_current_tell_nothing(self):
        self.assertEqual(self.scan(self.candidate.card_token).json(), {"new": True})
        self.assertEqual(self.scan(self.bob.card_token).json(), {"self": True})
        unknown = [self.scan(c).json() for c in (self.lapsed.card_token, "ZZZZ-ZZZZ", "", "x" * 5000)]
        self.assertTrue(all(u == {"unknown": True} for u in unknown), unknown)
        self.assertFalse(Met.objects.exists())
        self.friend.removed_on = date(2026, 12, 1)
        self.friend.save()
        self.assertEqual(self.scan(self.friend.card_token).json(), {"unknown": True})

    def test_only_approved_members_scan(self):
        self.client.post("/api/auth/signout")
        self.assertEqual(self.scan(self.friend.card_token).status_code, 401)
        self.assertEqual(self.client.get("/api/met").status_code, 401)
        for who in (self.candidate, self.lapsed):
            self.client.post("/api/auth/signout")
            self.sign_in_as(who)
            self.assertEqual(self.scan(self.friend.card_token).status_code, 403)
            self.assertEqual(self.client.get("/api/met").status_code, 403)
        self.assertEqual(self.client.get("/api/met/scan").status_code, 405)

    def test_notes_are_private_to_whoever_wrote_them(self):
        mid = self.scan(self.friend.card_token).json()["met"]["id"]
        r = self.post(f"/api/met/{mid}/note", {"note": "  Has a pair of Quads.\x00 "})
        self.assertEqual(r.json()["note"], "Has a pair of Quads.")
        self.assertEqual(self.post(f"/api/met/{mid}/note", {"note": "x" * 9000}).json()["note"], "x" * 2000)
        self.assertEqual(self.post(f"/api/met/{mid}/note", {"note": ["x"]}).status_code, 400)
        # Someone else can neither read nor change it, and the friend never learns of it.
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.friend)
        self.assertEqual(self.post(f"/api/met/{mid}/note", {"note": "mine now"}).status_code, 404)
        self.assertEqual(self.post(f"/api/met/{mid}/forget").status_code, 404)
        self.assertEqual(self.client.get("/api/met").json()["met"], [])
        self.assertNotIn("x" * 50, self.client.get("/api/me").content.decode())
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.bob)
        self.assertEqual(self.post(f"/api/met/{mid}/forget").status_code, 200)
        self.assertFalse(Met.objects.exists())

    def test_someone_who_lapses_drops_off_the_list(self):
        self.scan(self.friend.card_token)
        Payment.objects.filter(person=self.friend).delete()
        self.friend.lifetime = False
        self.friend.term_end = date(2020, 1, 1)
        self.friend.household_of = None
        self.friend.save()
        self.assertNotIn(rules.status(self.friend), ("current", "soon", "grace", "lifetime"))
        self.assertEqual(self.client.get("/api/met").json()["met"], [])
        self.assertEqual(Met.objects.count(), 1, "kept, in case they renew")

    def test_guessing_card_codes_is_cut_off(self):
        for i in range(12):
            self.assertEqual(self.scan(f"ZZZZ-ZZ{i:02d}").status_code, 200)
        self.assertEqual(self.scan(self.friend.card_token).status_code, 429)

    def test_erasing_a_duplicate_takes_notes_about_them(self):
        self.scan(self.friend.card_token)
        officer = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=officer, role="secretary", start=date(2026, 1, 1))
        self.client.post("/api/auth/signout")
        self.sign_in_as(officer)
        self.assertEqual(self.post(f"/api/sc/person/{self.friend.pk}/remove", {"reason": "duplicate"}).status_code, 200)
        self.assertFalse(Met.objects.exists())


class HandoffTests(Base):
    """Dues collected by anyone but the Treasurer (DESIGN.md D29): the Treasurer hears at once, and
    both get reminders on the planned day and every day after, until it's marked received."""

    def setUp(self):
        super().setUp()
        from club import handoffs
        self.h = handoffs
        Role.objects.filter(role="treasurer").delete()
        self.treasurer = Person.objects.get(email="hal.simmons@example.com")
        Role.objects.create(person=self.treasurer, role="treasurer", start=date(2026, 1, 1))
        self.collector = Person.objects.get(email="linda.park@example.com")
        Role.objects.filter(person=self.collector).delete()
        Role.objects.create(person=self.collector, role="president", start=date(2026, 1, 1))
        self.frank = Person.objects.get(email="frank.delgado@example.com")
        self.today = rules.today()
        self.sign_in_as(self.collector)
        OutboxEmail.objects.all().delete()

    def to(self, person):
        return list(OutboxEmail.objects.filter(to=person.email).order_by("id").values_list("subject", flat=True))

    def record(self, who, **extra):
        return self.post("/api/sc/payment", {"method": "cash", "person_id": who.pk, **extra})

    def test_recording_tells_the_treasurer_with_the_day(self):
        day = self.today + timedelta(days=3)
        r = self.record(self.bob, handoff_on=day.isoformat()).json()
        self.assertEqual(r["handoff"]["planned_on"], day.isoformat())
        self.assertEqual(r["handoff"]["changes_left"], 2)
        m = OutboxEmail.objects.get(to=self.treasurer.email)
        self.assertIn("Linda took dues", m.subject)
        self.assertIn(f"{day:%B} {day.day}", m.body)
        self.assertIn(self.bob.name, m.body)
        # A second payment joins the same hand-off, and the Treasurer hears about that too.
        self.record(self.frank)
        self.assertEqual(Handoff.objects.count(), 1)
        self.assertEqual(Handoff.objects.get().payments.count(), 2)
        self.assertIn("$70.00", OutboxEmail.objects.filter(to=self.treasurer.email).last().body)

    def test_the_treasurers_own_collections_need_no_handoff(self):
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.treasurer)
        OutboxEmail.objects.all().delete()
        self.assertIsNone(self.record(self.bob).json()["handoff"])
        self.assertFalse(Handoff.objects.exists())
        self.assertEqual(OutboxEmail.objects.count(), 0)

    def test_a_day_set_later_is_a_second_email_and_changes_are_limited(self):
        self.record(self.bob)
        self.assertIn("hasn't said yet", OutboxEmail.objects.get(to=self.treasurer.email).body)
        for n in range(1, 4):
            r = self.post("/api/sc/handoff/day", {"on": (self.today + timedelta(days=n)).isoformat()})
            self.assertEqual(r.status_code, 200, n)
        self.assertEqual(r.json()["mine"]["changes_left"], 0)
        self.assertEqual(len(self.to(self.treasurer)), 4)  # recorded, then each new day
        r = self.post("/api/sc/handoff/day", {"on": (self.today + timedelta(days=9)).isoformat()})
        self.assertEqual(r.status_code, 409)
        for bad in ["", "yesterday", (self.today - timedelta(days=1)).isoformat(), (self.today + timedelta(days=91)).isoformat(), ["x"]]:
            self.assertEqual(self.post("/api/sc/handoff/day", {"on": bad}).status_code, 400, bad)

    def test_reminders_on_the_day_and_every_day_after(self):
        day = self.today + timedelta(days=2)
        self.record(self.bob, handoff_on=day.isoformat())
        OutboxEmail.objects.all().delete()
        self.assertEqual(self.h.send_due(self.today + timedelta(days=1)), 0)
        self.assertEqual(self.h.send_due(day), 2)
        self.assertEqual(self.h.send_due(day), 0, "once a day")
        self.assertIn("Today", self.to(self.collector)[0])
        self.assertIn("expects to hand you dues today", self.to(self.treasurer)[0])
        self.assertEqual(self.h.send_due(day + timedelta(days=1)), 2)
        self.assertEqual(self.h.send_due(day + timedelta(days=2)), 2)
        self.assertIn("Dues still with Linda", self.to(self.treasurer)[-1])

    def test_no_day_means_daily_reminders_from_the_next_morning(self):
        self.record(self.bob)
        OutboxEmail.objects.all().delete()
        self.assertEqual(self.h.send_due(self.today), 0)
        self.assertEqual(self.h.send_due(self.today + timedelta(days=1)), 2)
        self.assertIn("choose the day", OutboxEmail.objects.get(to=self.collector.email).body)

    def test_only_the_treasurer_marks_it_received_and_that_stops_everything(self):
        self.record(self.bob)
        hid = self.client.get("/api/sc/handoffs").json()["mine"]["id"]
        self.assertEqual(self.post(f"/api/sc/handoff/{hid}/received").status_code, 403)
        self.client.post("/api/auth/signout")
        self.sign_in_as(self.treasurer)
        listed = self.client.get("/api/sc/handoffs").json()
        self.assertTrue(listed["treasurer"])
        self.assertEqual([x["collector"] for x in listed["receiving"]], [self.collector.name])
        OutboxEmail.objects.all().delete()
        self.assertEqual(self.post(f"/api/sc/handoff/{hid}/received").status_code, 200)
        self.assertEqual(self.post(f"/api/sc/handoff/{hid}/received").status_code, 404)
        self.assertIn("deposited", self.to(self.collector)[0])
        self.assertEqual(self.h.send_due(self.today + timedelta(days=5)), 0)
        self.assertEqual(self.client.get("/api/sc/handoffs").json()["receiving"], [])
        self.assertTrue(AuditEntry.objects.filter(action="handoff-received", subject=self.collector).exists())

    def test_a_greeter_at_the_door_gets_the_same(self):
        greeter = Person.objects.get(email="denise.rowan@example.com")
        Role.objects.filter(person=greeter).delete()
        Role.objects.create(person=greeter, role="greeter", start=date(2026, 1, 1))
        self.client.post("/api/auth/signout")
        self.sign_in_as(greeter)
        self.assertIsNotNone(self.record(self.bob, handoff_on=self.today.isoformat()).json()["handoff"])
        mine = self.client.get("/api/sc/handoffs").json()
        self.assertEqual(mine["mine"]["state"], "today")
        self.assertNotIn("receiving", mine)
        self.client.post("/api/auth/signout")
        self.assertEqual(self.client.get("/api/sc/handoffs").status_code, 401)


class SystemNoteTests(Base):
    """D31: "My system" on Profile, and the "usually busy" line, are shown to welcomed members
    with the writer's name, so they're checked first. A refused one keeps the saved text and
    says why, and the rest of the profile still saves. The bad words in these tests are built
    from pieces so this public file doesn't spell them out."""

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        self.sign_in_as(self.linda)

    def save(self, **kw):
        return self.post("/api/profile", {"name": "Linda Park", "email": "linda.park@example.com", **kw})

    def test_the_checks(self):
        ok = ["McIntosh MC275 into Klipsch RP-8000F horns, and a Thorens TD-124 I restored.",
              "Bass, class, assess, cocktails, Dickens, Hancock, Scunthorpe, spices and a raccoon.",
              "Magna cum laude in 1975 1982. Model 350 2000. A Pass XA30.8 and 2A3 SET amps.",
              "Sunday mornings", ""]
        for text in ok:
            self.assertIsNone(wording.problem(text), text)
        contact = ["Call 602-555-0123", "(602) 555 0123", "555.0123", "+1 602 555 0123", "6025550123",
                   "me@example.com", "me (at) example.com"]
        for text in contact:
            self.assertEqual(wording.problem(text), wording.CONTACT, text)
        for text in ["see https://example.com", "www.example.com", "example.com has deals"]:
            self.assertEqual(wording.problem(text), wording.LINKS, text)
        bad = "sh" + "it"
        for text in [bad, bad.upper(), "This is " + bad + "!", "SH" + "1T", "sh" + "iiit"]:
            self.assertEqual(wording.problem(text), wording.PROFANITY, text)
        self.assertEqual(wording.tidy("a\u200b\x07b\r\n\n\n\nc  ", 280), "ab\n\nc")
        self.assertEqual(len(wording.tidy("x" * 500, 280)), 280)

    def test_my_system_holds_500_characters(self):
        self.assertEqual(self.save(system_note="x" * 600).json()["problems"], {})
        self.assertEqual(len(Person.objects.get(pk=self.linda.pk).system_note), 500)

    def test_a_refused_note_keeps_the_old_one_and_the_rest_still_saves(self):
        self.assertEqual(self.save(system_note="Tubes and vinyl").json()["problems"], {})
        r = self.save(system_note="Tubes and " + "sh" + "it", interests=["Headphones"])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["problems"], {"system_note": wording.PROFANITY})
        p = Person.objects.get(pk=self.linda.pk)
        self.assertEqual(p.system_note, "Tubes and vinyl")
        self.assertEqual(p.interests, ["Headphones"], "the rest of the profile still saves")
        self.assertEqual(self.save(system_note="  Tubes\n\n\n\nand horns \x00").json()["problems"], {})
        self.assertEqual(Person.objects.get(pk=self.linda.pk).system_note, "Tubes\n\nand horns")
        self.assertEqual(self.save(system_note="").json()["problems"], {})
        self.assertEqual(Person.objects.get(pk=self.linda.pk).system_note, "", "a member can clear it")

    def test_there_is_no_busy_line_any_more(self):
        # D34: "Usually busy" is gone, so nothing written there is stored or shown.
        r = self.save(sharing={"avail": True, "busy": "call 602-555-0123"}).json()
        self.assertEqual(r["problems"], {})
        self.assertNotIn("busy", Person.objects.get(pk=self.linda.pk).sharing)

    def test_welcomed_members_and_the_sc_see_it_new_members_dont(self):
        self.save(system_note="Tubes and vinyl")
        self.client.cookies.clear()
        self.sign_in_as(self.bob)
        cards = {m["name"]: m for m in self.client.get("/api/finder").json()["members"]}
        self.assertEqual(cards["Linda Park"]["system"], "Tubes and vinyl")
        tom = Person.objects.get(email="tom.reyes@example.com")
        self.assertFalse(rules.welcomed(tom))
        self.client.cookies.clear()
        self.sign_in_as(tom)
        r = self.client.get("/api/finder")
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("Tubes", r.content.decode())
        self.client.cookies.clear()
        officer = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.bob, role="president")
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get(f"/api/sc/person/{officer.pk}").json()["person"]["system_note"], "Tubes and vinyl")


class MemberPanelNoteTests(Base):
    """D32: a member keeps a private note on anyone the Members tab shows them, scanned or not.
    The Members tab carries only their own notes. A note on someone never scanned goes when it's
    cleared, and scanning them later makes it a real meeting."""

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        self.tom = Person.objects.get(email="tom.reyes@example.com")
        self.sign_in_as(self.bob)

    def note(self, p, text):
        return self.post(f"/api/met/person/{p.pk}/note", {"note": text})

    def test_a_note_on_someone_never_scanned(self):
        r = self.note(self.linda, "  Ask about her Rega  ").json()["met"]
        self.assertEqual((r["note"], r["scanned"], r["name"], r["pid"]), ("Ask about her Rega", False, "Linda Park", self.linda.pk))
        card = {m["pid"]: m for m in self.client.get("/api/finder").json()["members"]}[self.linda.pk]
        self.assertEqual(card["note"], "Ask about her Rega")
        self.assertIn(self.linda.pk, [m["pid"] for m in self.client.get("/api/met").json()["met"]])
        self.note(self.linda, "Ask about her Rega P8")
        self.assertEqual(Met.objects.get(owner=self.bob, person=self.linda).note, "Ask about her Rega P8")
        self.assertEqual(self.note(self.linda, "").json()["met"], None)
        self.assertFalse(Met.objects.filter(owner=self.bob, person=self.linda).exists(), "cleared and never met: off the list")
        self.assertEqual(self.note(self.linda, "").json()["met"], None, "clearing nothing is fine")

    def test_only_my_own_notes_come_with_the_members_tab(self):
        self.note(self.linda, "Bob's private thought")
        self.client.cookies.clear()
        walt = Person.objects.get(email="walt.brenner@example.com")
        self.sign_in_as(walt)
        r = self.client.get("/api/finder")
        self.assertNotIn("private thought", r.content.decode())

    def test_scanning_after_a_note_makes_it_a_meeting(self):
        self.note(self.linda, "Ask about her Rega")
        r = self.post("/api/met/scan", {"code": self.linda.card_token}).json()
        self.assertFalse(r["again"], "a note isn't a meeting")
        self.assertTrue(r["met"]["scanned"])
        self.assertEqual(r["met"]["note"], "Ask about her Rega")
        self.note(self.linda, "")
        self.assertTrue(Met.objects.filter(owner=self.bob, person=self.linda).exists(), "met in person: stays on the list")

    def test_only_members_the_members_tab_shows(self):
        self.assertFalse(rules.welcomed(self.tom))
        self.assertEqual(self.note(self.tom, "x").status_code, 404, "not welcomed yet: no name, no note")
        self.assertEqual(self.note(self.bob, "x").status_code, 404, "not about yourself")
        self.assertEqual(self.post("/api/met/person/999999/note", {"note": "x"}).status_code, 404)
        self.assertEqual(self.post(f"/api/met/person/{self.linda.pk}/note", {"note": ["x"]}).status_code, 400)
        self.client.cookies.clear()
        self.sign_in_as(self.tom)
        self.assertEqual(self.note(self.linda, "x").status_code, 403, "a member not yet welcomed can't keep notes")
        self.assertFalse(Met.objects.filter(person=self.linda).exists())


class ShareWithOneMemberTests(Base):
    """D33: a member lets one member see their email or phone when they don't share it with the whole
    club. It puts that member on their list (D32), stays when club-wide sharing changes, goes when
    they're taken off the list, and the other member is told it was shared with them personally.
    D34: "can get texts", and days and times shared by picking them."""

    def setUp(self):
        super().setUp()
        self.linda = Person.objects.get(email="linda.park@example.com")
        self.walt = Person.objects.get(email="walt.brenner@example.com")
        self.sign_in_as(self.bob)  # Bob has a phone number and shares nothing with the club

    def as_(self, p):
        self.client.cookies.clear()
        self.sign_in_as(p)

    def share(self, p, **kw):
        return self.post(f"/api/met/person/{p.pk}/share", kw)

    def card_of(self, p, viewer):
        self.as_(viewer)
        return {m["pid"]: m for m in self.client.get("/api/finder").json()["members"]}.get(p.pk)

    def test_sharing_with_one_member(self):
        r = self.share(self.linda, phone=True).json()["met"]
        self.assertEqual((r["give_phone"], r["give_email"], r["scanned"]), (True, False, False))
        self.assertEqual([m["pid"] for m in self.client.get("/api/met").json()["met"]], [self.linda.pk], "on Bob's list")
        self.assertTrue(AuditEntry.objects.filter(actor=self.bob, action="met-share", subject=self.linda, detail="phone on").exists())
        bob = self.card_of(self.bob, self.linda)
        self.assertEqual((bob["phone"], bob["personal"], bob["texts"]), ("623-555-0182", ["phone"], False))
        self.assertNotIn("email", bob)
        self.assertNotIn("phone", self.card_of(self.bob, self.walt), "nobody else sees it")
        # Once Bob says his phone gets texts, Linda may text him.
        self.as_(self.bob)
        self.post("/api/profile", {"texts": True})
        self.assertTrue(self.card_of(self.bob, self.linda)["texts"])

    def test_it_stays_when_club_wide_sharing_changes(self):
        self.share(self.linda, phone=True)
        self.post("/api/profile", {"sharing": {"phone": True}})
        bob = self.card_of(self.bob, self.linda)
        self.assertEqual(bob["phone"], "623-555-0182")
        self.assertNotIn("personal", bob, "shared with everyone, so not personally")
        self.assertIn("phone", self.card_of(self.bob, self.walt))
        self.as_(self.bob)
        self.post("/api/profile", {"sharing": {"phone": False}})
        self.assertEqual(self.card_of(self.bob, self.linda)["personal"], ["phone"], "Linda keeps it")
        self.assertNotIn("phone", self.card_of(self.bob, self.walt))

    def test_turning_it_off_and_taking_them_off_the_list(self):
        self.share(self.linda, phone=True, email=True)
        self.assertEqual(self.card_of(self.bob, self.linda)["personal"], ["email", "phone"])
        self.as_(self.bob)
        self.assertEqual(self.share(self.linda, phone=False).json()["met"]["give_email"], True)
        self.assertEqual(self.share(self.linda, email=False).json()["met"], None, "nothing left: off the list")
        self.assertFalse(Met.objects.filter(owner=self.bob).exists())
        # With a note, the row stays when sharing stops; clearing the note on a row that shares keeps it too.
        self.post(f"/api/met/person/{self.linda.pk}/note", {"note": "Rega"})
        self.share(self.linda, email=True)
        self.post(f"/api/met/person/{self.linda.pk}/note", {"note": ""})
        m = Met.objects.get(owner=self.bob, person=self.linda)
        self.post(f"/api/met/{m.pk}/forget")
        self.assertNotIn("email", self.card_of(self.bob, self.linda), "taken off the list: no longer shared")

    def test_it_waits_out_a_lapse_and_goes_with_an_erased_record(self):
        self.share(self.linda, phone=True)
        bob = Person.objects.get(pk=self.bob.pk)
        end = bob.term_end
        bob.term_end = rules.today() - timedelta(days=200)
        bob.save()
        self.assertIsNone(self.card_of(self.bob, self.linda), "a lapsed member isn't listed")
        bob.term_end = end
        bob.save()
        self.assertEqual(self.card_of(self.bob, self.linda)["personal"], ["phone"], "renewed: it's back")
        Role.objects.create(person=self.walt, role="admin")
        self.as_(self.walt)
        self.post(f"/api/sc/person/{self.linda.pk}/remove", {"reason": "duplicate"})
        self.assertFalse(Met.objects.filter(person=self.linda).exists())

    def test_only_welcomed_members_and_only_on_or_off(self):
        tom = Person.objects.get(email="tom.reyes@example.com")
        self.assertEqual(self.share(tom, phone=True).status_code, 404, "not welcomed: no name, nothing to share with")
        self.assertEqual(self.share(self.bob, phone=True).status_code, 404, "not with yourself")
        self.assertEqual(self.share(self.linda, phone="yes").status_code, 400)
        self.assertEqual(self.share(self.linda).status_code, 400)
        self.assertEqual(self.share(self.linda, phone=False).json()["met"], None, "turning off nothing is fine")
        self.as_(tom)
        self.assertEqual(self.share(self.linda, phone=True).status_code, 403)
        self.assertFalse(Met.objects.exists())

    def test_texts_needs_a_phone_and_only_the_site_admin_sets_it_for_someone(self):
        self.as_(self.linda)  # no phone number
        self.post("/api/profile", {"texts": True})
        self.assertFalse(Person.objects.get(pk=self.linda.pk).texts)
        Role.objects.create(person=self.linda, role="president")
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"texts": True}).status_code, 403)
        Role.objects.create(person=self.walt, role="admin")
        self.as_(self.walt)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"texts": True}).status_code, 200)
        self.assertTrue(Person.objects.get(pk=self.bob.pk).texts)
        self.assertTrue(AuditEntry.objects.filter(action="member-edit", subject=self.bob, detail__contains="texts").exists())
        self.assertEqual(self.post(f"/api/sc/person/{self.linda.pk}/edit", {"texts": True}).status_code, 400, "no phone")
        self.post(f"/api/sc/person/{self.bob.pk}/edit", {"phone": ""})
        self.assertFalse(Person.objects.get(pk=self.bob.pk).texts, "no number, nothing to text")

    def test_days_and_times_are_shared_by_picking_them(self):
        self.post("/api/profile", {"sharing": {"days": ["Weekends"], "times": ["Evenings"]}})
        self.assertEqual(self.card_of(self.bob, self.linda)["avail"], "Weekends, evenings")

    def test_the_migration_clears_days_picked_with_the_switch_off(self):
        import importlib
        from django.apps import apps
        tidy = importlib.import_module("club.migrations.0024_sharing_one_member_texts").tidy_sharing
        Person.objects.filter(pk=self.bob.pk).update(sharing={"avail": False, "days": ["Weekends"], "busy": "x", "phone": True})
        Person.objects.filter(pk=self.linda.pk).update(sharing={"avail": True, "days": ["Weekends"], "times": [], "busy": "y"})
        tidy(apps, None)
        self.assertEqual(Person.objects.get(pk=self.bob.pk).sharing, {"email": False, "phone": True, "days": [], "times": []})
        self.assertEqual(Person.objects.get(pk=self.linda.pk).sharing, {"email": False, "phone": False, "days": ["Weekends"], "times": []})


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


class PhoneNumberTests(Base):
    """Every phone number is written 602-555-0123 (owner, 2026-12-16), however it was typed, and
    only US numbers with an area code are taken, since calling abroad can be expensive."""

    def setUp(self):
        super().setUp()
        self.sign_in_as(self.bob)

    def test_full_width_digits_and_what_the_message_says(self):
        from club import phones
        self.assertEqual(phones.tidy("\uff16\uff10\uff12-\uff15\uff15\uff15-\uff10\uff11\uff12\uff13"), "602-555-0123")
        self.assertIsNone(phones.tidy("602-555-0123 x12"))
        self.assertIn("extension", phones.PROBLEM)

    def test_the_forms_members_typed(self):
        from club.phones import tidy
        for typed, want in [("16025550147", "602-555-0147"), ("(480) 555-0168", "480-555-0168"),
                            ("623-555-0135", "623-555-0135"), ("602.555.0123", "602-555-0123"),
                            ("+1 602 555 0123", "602-555-0123"), ("\u202d602-555-0101\u202c", "602-555-0101"),
                            ("", ""), ("  ", "")]:
            self.assertEqual(tidy(typed), want, typed)
        for bad in ["+44 20 7946 0958", "+33 1 23 45 67 89", "555-0123", "602-555-0123 x12", "602555012345", "call me"]:
            self.assertIsNone(tidy(bad), bad)

    def test_profile_tidies_and_refuses(self):
        self.assertEqual(self.post("/api/profile", {"phone": "16025550147"}).json()["person"]["phone"], "602-555-0147")
        r = self.post("/api/profile", {"phone": "+44 20 7946 0958", "interests": ["Headphones"]})
        self.assertEqual((r.status_code, r.json().get("field")), (400, "phone"))
        self.assertEqual(Person.objects.get(pk=self.bob.pk).phone, "602-555-0147", "a refused number changes nothing")

    def test_join_household_and_the_sc_app_refuse_too(self):
        r = self.post("/api/join", {"addresses": HOME, "name": "Hal Abroad", "email": "hal@example.org", "phone": "+44 20 7946 0958"})
        self.assertEqual((r.status_code, r.json().get("field")), (400, "phone"))
        r = self.post("/api/household/add", {"name": "Pat Hennessey", "email": "pat.h@example.org", "phone": "555-0123"})
        self.assertEqual((r.status_code, r.json().get("field")), (400, "phone"))
        self.assertEqual(self.post("/api/household/add", {"name": "Pat Hennessey", "email": "pat.h@example.org",
                                                          "phone": "(623) 555-0111"}).status_code, 200)
        self.assertEqual(Person.objects.get(email="pat.h@example.org").phone, "623-555-0111")
        walt = Person.objects.get(email="walt.brenner@example.com")
        Role.objects.create(person=walt, role="admin")
        self.client.cookies.clear()
        self.sign_in_as(walt)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"phone": "+44 20 7946 0958"}).status_code, 400)
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", {"phone": "6025550199"}).json()["person"]["phone"], "602-555-0199")

    def test_the_migration_tidies_numbers_and_the_sheets_copy(self):
        import importlib
        from django.apps import apps
        one_way = importlib.import_module("club.migrations.0025_phone_numbers_one_way").one_way
        Person.objects.filter(pk=self.bob.pk).update(phone="(623) 555-0182", sheet_row={"phone": "(623) 555-0182", "name": "x"})
        walt = Person.objects.get(email="walt.brenner@example.com")
        Person.objects.filter(pk=walt.pk).update(phone="+44 20 7946 0958")
        one_way(apps, None)
        bob = Person.objects.get(pk=self.bob.pk)
        self.assertEqual((bob.phone, bob.sheet_row["phone"], bob.sheet_row["name"]), ("623-555-0182", "623-555-0182", "x"))
        self.assertEqual(Person.objects.get(pk=walt.pk).phone, "+44 20 7946 0958", "not a US number: kept as it was")


class TestAccountTests(Base):
    """Records made on the test site are sorted, so test accounts don't move to production."""

    def run_cmd(self, *args):
        out = io.StringIO()
        call_command("test_accounts", *args, stdout=out)
        return out.getvalue()

    def test_join_on_the_test_site_is_a_test_account(self):
        cid = self.post("/api/join", {"addresses": HOME, "name": "Margaret Ellison", "email": "peggy@example.org"}).json()["checkout"]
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
