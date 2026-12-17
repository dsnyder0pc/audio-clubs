"""The monthly newsletter (D16)."""
from datetime import date, datetime
from pathlib import Path

from django.test import override_settings

from club import mail, rules
from club.models import AuditEntry, Newsletter, OutboxEmail, Person, Role
from club.tests.base import Base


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
        def flaky(to, subj, body, bulk=False):  # Gmail stops answering part-way through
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
        def bounce(to, subj, body, bulk=False):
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
