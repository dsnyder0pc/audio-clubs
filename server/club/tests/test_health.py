"""The nightly check, manage.py health_check (D4, OWASP A09): an email only when something's wrong."""
from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from club.models import AuditEntry, Checkout, OutboxEmail, Person, Role, SignIn
from club.tests.base import Base
from club.util import audit

CMD = "club.management.commands.health_check.Command"


@mock.patch(f"{CMD}.server", return_value=[])  # systemd and the journal are the server's, not the test's
class HealthCheckTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = Person.objects.get(email="linda.park@example.com")
        Role.objects.create(person=self.admin, role="admin")

    def run_check(self, *args):
        out = StringIO()
        before = OutboxEmail.objects.count()
        call_command("health_check", *args, stdout=out)
        return out.getvalue(), list(OutboxEmail.objects.order_by("id")[before:])

    def test_all_well_sends_nothing(self, _):
        out, sent = self.run_check()
        self.assertEqual(sent, [])
        self.assertIn("nothing sent", out)

    def test_always_sends_to_the_site_admin(self, _):
        _, sent = self.run_check("--always")
        self.assertEqual([m.to for m in sent], [self.admin.email])

    def test_a_changed_audit_entry_is_reported(self, _):
        audit(None, "sc", "member-view", self.bob)
        audit(None, "sc", "member-view", self.bob)
        AuditEntry.objects.filter(pk=AuditEntry.objects.order_by("id").first().pk).update(detail="edited later")
        _, sent = self.run_check()
        self.assertEqual(len(sent), 1)
        self.assertIn("chain is broken", sent[0].body)

    @override_settings(CODE_FAILURES_PER_DAY=10)
    def test_code_guessing_is_reported(self, _):
        for p in Person.objects.all()[:3]:
            SignIn.objects.create(email=p.email, person=p, kind="self", token_hash=f"t{p.pk}", code_hash="x",
                                  attempts=10, expires=timezone.now())
        _, sent = self.run_check()
        self.assertIn("Someone may be guessing codes", sent[0].body)

    def test_many_strangers_are_reported_with_the_busiest_address(self, _):
        for i in range(30):
            SignIn.objects.create(email=f"s{i}@example.net", kind="self", token_hash=f"s{i}", ip="203.0.113.9",
                                  expires=timezone.now(), replaced=True)
        _, sent = self.run_check()
        self.assertIn("checking who's a member", sent[0].body)
        self.assertIn("203.0.113.9", sent[0].body)

    def test_a_stuck_bank_payment_is_reported(self, _):
        Checkout.objects.create(purpose="renew", person=self.bob, amount=35,
                                pending_since=timezone.now() - timedelta(days=11))
        _, sent = self.run_check()
        self.assertIn("waited at PayPal", sent[0].body)

    def test_email_trouble_is_reported(self, _):
        with mock.patch("club.mail.health", return_value={"backend": "gmail", "ok": False, "error": "token revoked"}):
            out, sent = self.run_check("--dry-run")
        self.assertIn("token revoked", out)
        self.assertEqual(sent, [])  # a dry run sends nothing

    def test_server_problems_are_included(self, server):
        server.return_value = ["These jobs failed on the server: azavclub-pending-prod.service."]
        _, sent = self.run_check()
        self.assertIn("azavclub-pending-prod", sent[0].body)

    @override_settings(ALERT_EMAIL="ops@example.com, ")
    def test_alert_email_adds_people(self, _):
        _, sent = self.run_check("--always")
        self.assertEqual(sorted(m.to for m in sent), ["linda.park@example.com", "ops@example.com"])

    def test_no_one_to_tell_fails_loudly(self, server):
        Role.objects.filter(role="admin").delete()
        server.return_value = ["Only 3% of the server's disk is free."]
        with self.assertRaises(CommandError) as e:
            self.run_check()
        self.assertIn("disk", str(e.exception))

    def test_a_failed_send_fails_loudly(self, server):
        server.return_value = ["Only 3% of the server's disk is free."]
        with mock.patch("club.mail.send", side_effect=__import__("club.mail", fromlist=["MailError"]).MailError("down")):
            with self.assertRaises(CommandError) as e:
                self.run_check()
        self.assertIn("Couldn't send", str(e.exception))


class HealthCheckServerTests(Base):
    def test_failed_jobs_and_server_errors_are_read_from_systemd(self):
        from subprocess import CompletedProcess
        from club.management.commands.health_check import Command
        journal = "\n".join(["[pid: 1] GET /api/x => generated 9 bytes in 3 msecs (HTTP/2.0 500) 2 headers"] * 3
                            + ["[pid: 1] GET /api/me => generated 9 bytes in 3 msecs (HTTP/2.0 200) 2 headers"] * 50)
        def fake(*cmd, **kw):
            if cmd[0] == "systemctl":
                return CompletedProcess(cmd, 0, "azavclub-pending-prod.service loaded failed failed Pending\n", "")
            return CompletedProcess(cmd, 0, journal, "")
        with mock.patch("club.management.commands.health_check.subprocess.run", side_effect=lambda cmd, **kw: fake(*cmd)):
            p = Command().server("azavclub-prod")
        self.assertTrue(any("azavclub-pending-prod.service" in x for x in p), p)
        self.assertTrue(any("answered 3 requests with an error" in x for x in p), p)

    def test_quiet_server_says_nothing(self):
        from subprocess import CompletedProcess
        from club.management.commands.health_check import Command
        ok = "[pid: 1] GET /api/me => generated 9 bytes in 3 msecs (HTTP/2.0 200) 2 headers\n" * 20
        with mock.patch("club.management.commands.health_check.subprocess.run",
                        side_effect=lambda cmd, **kw: CompletedProcess(cmd, 0, "" if cmd[0] == "systemctl" else ok, "")):
            self.assertEqual(Command().server("azavclub-prod"), [])


class HealthCheckCommandLineTests(Base):
    def test_runs_as_the_timer_starts_it(self):
        # Found 2026-12-18: a method named check() replaced Django's own system check, so the command
        # worked through call_command() in tests but crashed when the timer started it.
        import sys
        from django.core.management import ManagementUtility
        out = StringIO()
        with mock.patch(f"{CMD}.server", return_value=[]), mock.patch.object(sys, "stdout", out):
            ManagementUtility(["manage.py", "health_check", "--dry-run"]).execute()
        self.assertIn("All well", out.getvalue())
