"""Payments: PayPal, pretend payments, bank payments, cash and checks, hand-offs (D8, D10, D29)."""
from datetime import date, timedelta

from django.test import TestCase, override_settings

from club import rules
from club.models import AuditEntry, Handoff, OutboxEmail, Payment, Person, Role
from club.tests.base import HOME, Base, last_mail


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
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Pat Switch", "email": "pat.switch@example.org"}).json()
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
        for when, who in [(datetime(2026, 12, 8, 17, 30, tzinfo=az), "after 5 PM"),
                          (datetime(2026, 12, 8, 0, 5, tzinfo=az), "after midnight"),
                          (datetime(2026, 12, 7, 23, 55, tzinfo=az), "yesterday")]:
            Payment.objects.create(person=self.bob, purpose="renew", amount=35, method="paypal", paid_at=when,
                                   check_number=who)
        with mock.patch("club.rules.today", return_value=day):
            r = self.client.get("/api/sc/payments")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(sorted(x["check_number"] for x in r.json()["payments"]),
                         ["after 5 PM", "after midnight"])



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
            self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Sally Test", "email": email})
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
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Sally Test", "email": "sally.test@example.org"})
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
        self.assertEqual(self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Sally Test", "email": "sally.test@example.org"}).status_code, 200)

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
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Bea Buttons", "email": "bea.buttons@example.org", "buttons": True,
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
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, **base, "source": "card"}).json()
        self.assertFalse(Checkout.objects.get(pk=r["checkout"]).auto_renew)
        r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, **base, "source": "paypal"}).json()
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
            r = self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Rex Redirect", "email": "rex@example.org"}).json()
        self.assertEqual(r, {"redirect": "https://paypal.test/go"})



class HandoffTests(Base):
    """Dues collected by anyone but the Treasurer (DESIGN.md D29): the Treasurer hears at once and when
    the day is set or changed, and only then; the collector gets reminders on the planned day and
    every day after, until it's marked received."""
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
        self.assertEqual(len(self.to(self.treasurer)), 4)  # recorded, the first day, then its two changes
        r = self.post("/api/sc/handoff/day", {"on": (self.today + timedelta(days=9)).isoformat()})
        self.assertEqual(r.status_code, 409)
        for bad in ["", "yesterday", (self.today - timedelta(days=1)).isoformat(), (self.today + timedelta(days=91)).isoformat(), ["x"]]:
            self.assertEqual(self.post("/api/sc/handoff/day", {"on": bad}).status_code, 400, bad)

    def test_reminders_on_the_day_and_every_day_after(self):
        day = self.today + timedelta(days=2)
        self.record(self.bob, handoff_on=day.isoformat())
        OutboxEmail.objects.all().delete()
        self.assertEqual(self.h.send_due(self.today + timedelta(days=1)), 0)
        self.assertEqual(self.h.send_due(day), 1)
        self.assertEqual(self.h.send_due(day), 0, "once a day")
        self.assertIn("Today", self.to(self.collector)[0])
        self.assertEqual(self.h.send_due(day + timedelta(days=1)), 1)
        self.assertEqual(self.h.send_due(day + timedelta(days=2)), 1)
        self.assertIn("Reminder", self.to(self.collector)[-1])
        self.assertEqual(self.to(self.treasurer), [], "the Treasurer gets no reminders, only the news")

    def test_no_day_means_daily_reminders_from_the_next_morning(self):
        self.record(self.bob)
        OutboxEmail.objects.all().delete()
        self.assertEqual(self.h.send_due(self.today), 0)
        for n in range(1, 4):
            self.assertEqual(self.h.send_due(self.today + timedelta(days=n)), 1)
        self.assertIn("choose the day", OutboxEmail.objects.filter(to=self.collector.email).first().body)
        self.assertEqual(self.to(self.treasurer), [], "no daily email to the Treasurer while no day is set")
        # Setting the day later is news for the Treasurer: one email, with the day.
        day = self.today + timedelta(days=5)
        self.post("/api/sc/handoff/day", {"on": day.isoformat()})
        self.assertEqual(len(self.to(self.treasurer)), 1)
        self.assertIn(f"{day:%B} {day.day}", self.to(self.treasurer)[0])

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


@override_settings(MAIL_BACKEND="outbox", PAYPAL_MODE="sandbox", PAYPAL_CLIENT_ID="public-client-id", POC=True)
class LostAnswerTests(Base):
    """PayPal may take the money without us hearing (a timeout, a restart). Nobody pays twice, and nobody
    pays for nothing (pen test, 2026-12-21)."""
    EMAIL = "sally.test@example.org"

    def setUp(self):
        super().setUp()
        from unittest import mock
        self.mock = mock
        for p in (mock.patch("club.paypal.create_button_order", side_effect=lambda cid, *a: f"ORD-{cid}"),
                  mock.patch("club.paypal._access_token", return_value="t"), mock.patch("club.paypal.pace")):
            p.start()
            self.addCleanup(p.stop)

    def join(self):
        return self.post("/api/join", {"phone": "602-555-0142", "addresses": HOME, "name": "Sally Test", "email": self.EMAIL, "buttons": True})

    def paypal(self, *answers):
        """What PayPal answers, in order: an exception, or (status code, JSON)."""
        def reply(a):
            if isinstance(a, Exception):
                return a
            r = self.mock.Mock(status_code=a[0], text=str(a[1]), content=b"x")
            r.json.return_value = a[1]
            return r
        return self.mock.patch("club.paypal.requests.request", side_effect=[reply(a) for a in answers])

    def order(self, status="COMPLETED", amount="35.00"):
        return (200, {"status": "COMPLETED", "purchase_units": [{"payments": {"captures": [
            {"id": "CAP-9", "status": status, "amount": {"value": amount, "currency_code": "USD"}}]}}]})

    def capture(self, r, *answers):
        with self.paypal(*answers):
            return self.post("/api/pay/capture", {"checkout": r["checkout"], "order_id": r["order_id"]})

    def lost(self, *answers):
        import requests
        from club.models import Checkout
        r = self.join().json()
        got = self.capture(r, *(answers or [requests.ReadTimeout()]))
        self.assertEqual((got.status_code, got.json()["next"]), (200, "join-checking"))
        return r, Checkout.objects.get(pk=r["checkout"])

    def sweep(self, *answers, minutes=5):
        from club.member_views import check_unsure
        from club.models import Checkout
        for c in Checkout.unsure():
            Checkout.objects.filter(pk=c.pk).update(capture_started=c.capture_started - timedelta(minutes=minutes))
        with self.paypal(*answers):
            return check_unsure()

    def test_money_taken_without_an_answer_still_makes_a_member(self):
        self.lost()
        self.assertFalse(Person.objects.filter(email=self.EMAIL).exists())
        self.assertEqual(self.sweep(self.order())["completed"], 1)
        p = Payment.objects.get(person__email=self.EMAIL)
        self.assertEqual(p.paypal_capture_id, "CAP-9")
        self.assertEqual(last_mail()[0].subject, "Welcome to the Arizona Audio/Video Club")

    def test_the_open_page_finds_out_and_signs_them_in(self):
        self.lost()
        with self.paypal(self.order()):
            self.assertEqual(self.post("/api/pay/check").json()["next"], "join-done")
        self.assertEqual(self.client.get("/api/me").json()["person"]["name"], "Sally Test")

    def test_paying_again_first_looks_up_the_last_try(self):
        import requests
        self.lost()
        with self.paypal(requests.ConnectionError()):
            r = self.join()
        self.assertEqual(r.status_code, 409)
        self.assertIn("Please don't pay again", r.json()["error"])
        with self.paypal(self.order()):
            r = self.join()
        self.assertEqual((r.status_code, r.json()["paid"]), (409, True))
        self.assertEqual(Payment.objects.filter(person__email=self.EMAIL).count(), 1)

    def test_nothing_taken_says_so_and_lets_them_try_again(self):
        self.lost()
        approved = (200, {"status": "APPROVED", "purchase_units": [{}]})
        with self.paypal(approved):
            self.assertEqual(self.post("/api/pay/check").json()["next"], "join-checking", "too soon to be sure")
        self.assertEqual(self.sweep(approved)["failed"], 1)
        self.assertIn("nothing was charged", last_mail()[0].body)
        self.assertEqual(self.join().status_code, 200)

    def test_trouble_at_paypal_and_nonsense_count_as_no_answer(self):
        for answer in ((503, {}), (200, []), self.order(amount="1.00")):
            with self.subTest(answer):
                from club.models import Checkout
                Checkout.objects.all().delete()
                self.lost(answer)

    def test_a_restart_in_the_middle_is_followed_up(self):
        from club.models import Checkout
        r = self.join().json()
        with self.mock.patch("club.paypal.capture", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.post("/api/pay/capture", {"checkout": r["checkout"], "order_id": r["order_id"]})
        self.assertEqual(Checkout.unsure().count(), 1)

    def test_a_plain_no_lets_them_try_the_same_order_again(self):
        r = self.join().json()
        self.assertEqual(self.capture(r, (422, {"name": "INSTRUMENT_DECLINED"})).json()["next"], "pay-problem")
        self.assertEqual(self.capture(r, self.order()).json()["next"], "join-done")

    def test_a_second_request_never_captures_too(self):
        r, _ = self.lost()
        with self.mock.patch("club.paypal.capture") as cap:
            got = self.capture(r, self.order())
        cap.assert_not_called()
        self.assertEqual(got.json()["next"], "join-done")

    def test_a_bank_payment_found_later_waits_like_any_other(self):
        from club.models import Checkout
        self.lost()
        self.assertEqual(self.sweep(self.order("PENDING"))["pending"], 1)
        self.assertEqual(Checkout.waiting().get().paypal_capture_id, "CAP-9")

    def test_starting_a_payment_without_an_answer_is_a_polite_error(self):
        from club import paypal
        with self.mock.patch("club.paypal.create_button_order", side_effect=paypal.PayPalUnsure("x")):
            self.assertEqual(self.join().status_code, 502)

    def test_one_timeout_does_not_stop_the_other_checks(self):
        import requests
        from django.utils import timezone
        from club.member_views import check_pending
        from club.models import Checkout
        for i in range(2):
            Checkout.objects.create(purpose="renew", person=self.bob, amount=35, pending_since=timezone.now(), paypal_capture_id=f"C{i}")
        with self.paypal(requests.ReadTimeout(), (200, {"status": "PENDING"})):
            self.assertEqual(check_pending()["waiting"], 2)

    def test_the_member_and_the_door_know(self):
        from django.utils import timezone
        from club.models import Checkout
        Checkout.objects.create(purpose="renew", person=self.bob, amount=35, capture_started=timezone.now(), paypal_order_id="O")
        self.sign_in_as(self.bob)
        self.assertIs(self.client.get("/api/me").json()["pending"]["checking"], True)
        linda = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=linda, role="treasurer")
        self.sign_in_as(linda)
        r = self.post("/api/sc/payment", {"person_id": self.bob.pk, "method": "cash"})
        self.assertEqual(r.status_code, 409)
        self.assertIn("hasn't confirmed it yet", r.json()["error"])
        self.assertIs(self.client.get("/api/sc/payments").json()["pending"][0]["checking"], True)

    def test_bank_payments_are_checked_in_the_daytime_only(self):
        from datetime import datetime
        from io import StringIO
        from zoneinfo import ZoneInfo
        from django.core.management import call_command
        cmd = "club.management.commands.check_pending_payments"
        with self.mock.patch(f"{cmd}.check_unsure", return_value={"completed": 0}) as unsure, \
                self.mock.patch(f"{cmd}.check_pending", return_value={"completed": 0, "failed": 0, "waiting": 0}) as bank:
            for hour, minute, expected in ((3, 0, 0), (8, 5, 1), (8, 10, 1), (11, 10, 2), (19, 0, 2)):
                at = datetime(2027, 1, 11, hour, minute, tzinfo=ZoneInfo("America/Phoenix"))
                with self.mock.patch(f"{cmd}.timezone.now", return_value=at):
                    call_command("check_pending_payments", stdout=StringIO())
                self.assertEqual(bank.call_count, expected, (hour, minute))
        self.assertEqual(unsure.call_count, 5)


class OwnDuesTests(Base):
    """Nobody records their own dues, whatever their role (owner, 2026-12-21)."""
    def test_every_role_is_refused(self):
        self.sign_in_as(self.bob)
        self.assertEqual(self.client.get("/api/sc/me").json()["id"], self.bob.pk, "the page needs it to say so up front")
        for role in ("greeter", "sc_member", "editor", "webmaster", "welcome_caller", "secretary", "vice_president",
                     "president", "treasurer", "admin"):
            Role.objects.filter(person=self.bob).delete()
            Role.objects.create(person=self.bob, role=role)
            self.sign_in_as(self.bob)
            for method in ({"method": "cash"}, {"method": "check", "check_number": "9"}):
                r = self.post("/api/sc/payment", {"person_id": self.bob.pk, "again": True, **method})
                self.assertEqual(r.status_code, 403, role)
        self.assertFalse(Payment.objects.filter(person=self.bob).filter(method__in=("cash", "check")).exists())

    def test_nor_their_household_leaders(self):
        kim = Person.objects.create(name="Kim Hennessey", email="kim@example.org", household_of=self.bob)
        Role.objects.create(person=kim, role="secretary")
        self.sign_in_as(kim)
        self.assertEqual(self.post("/api/sc/payment", {"person_id": self.bob.pk, "method": "cash"}).status_code, 403)
        # The same year another way: changing the leader's dates or class.
        for change in ({"term_end": "2029-01-01"}, {"lifetime": True}, {"industry": True}):
            self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", change).status_code, 403, change)
        same = {"term_end": self.bob.term_end.isoformat(), "nickname": "Rob"}
        self.assertEqual(self.post(f"/api/sc/person/{self.bob.pk}/edit", same).status_code, 200)
