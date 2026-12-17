"""Emails: letters, subjects, the test site's tester-only rule, renewal reminders."""
import io
from datetime import date, datetime, timedelta

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from club import mail, rules
from club.auth_views import issue
from club.models import AuditEntry, Checkout, OutboxEmail, Person, Role, SignIn
from club.tests.base import Base, last_mail, mock_today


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

    @override_settings(MAIL_ONLY_TO=["tester@example.org"], MAIL_ALSO_HOUSEHOLDS=True)
    def test_testers_can_add_household_members_who_get_their_email(self):
        from club import mail
        Person.objects.create(name="Carol Hennessey", email="carol.h@example.com", household_of=self.bob)
        self.assertTrue(mail.allowed("carol.h@example.com"))
        self.assertTrue(mail.allowed("Carol.H@Example.com "))
        self.assertFalse(mail.allowed("carol.h@example.com", bulk=True), "never the newsletter or reminders")
        self.assertFalse(mail.allowed(self.bob.email), "a leader isn't let through by having a household")
        self.assertEqual(mail.mail_scope(), "members")

    def test_the_members_already_here_get_one_persons_mail_but_not_the_newsletter(self):
        from club import mail
        last = Person.objects.order_by("-pk").first().pk
        with override_settings(MAIL_ONLY_TO=["tester@example.org"], MAIL_ALSO_RECORDS_UP_TO=last):
            newcomer = Person.objects.create(name="New Joiner", email="new.joiner@example.net")
            self.assertTrue(mail.allowed(self.bob.email))
            self.assertFalse(mail.allowed(self.bob.email, bulk=True))
            self.assertFalse(mail.allowed(newcomer.email), "a record made after the setting is held")
            self.assertFalse(mail.allowed("stranger@example.net"))
            mail.send(self.bob.email, "Hi", "body")
            mail.send(self.bob.email, "Newsletter", "body", bulk=True)
            self.assertEqual(list(OutboxEmail.objects.order_by("id").values_list("status", flat=True))[-2:], ["kept", "held"])
        self.assertEqual(mail.mail_scope(), "everyone")

    def test_production_sends_to_anyone(self):
        from club import mail
        self.assertTrue(mail.allowed("anyone@example.net"))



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
