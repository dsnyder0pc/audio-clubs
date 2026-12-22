"""The nightly check (D4, OWASP A09): email the Site admin only when something needs a look.

Run by azavclub-health-SITE.timer. It reads the last day's records and the server's own state and
changes nothing except its own note of which unfixed holes it has already mentioned. With nothing wrong it sends nothing, so an email from it always means something.

  python manage.py health_check --unit azavclub-SITE   # what the timer runs
  python manage.py health_check --dry-run              # print what it would say; send nothing
  python manage.py health_check --always               # send even when all is well (to try it)

If it can't send (club email is the problem), it logs everything and exits with an error, so the
timer shows as failed on the server.
"""
import importlib.metadata
import re
import shutil
import socket
import ssl
import subprocess
from datetime import datetime, timedelta
from datetime import timezone as dt_timezone

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Count, Sum
from django.utils import timezone

from club import mail
from club.models import AuditEntry, Checkout, OutboxEmail, Person, Setting, SignIn

# Thresholds: more than normal club life, well short of an attack going unnoticed.
SERVER_ERRORS = 3            # 5xx replies in a day
FAILED_EMAILS = 3            # emails Gmail refused in a day
PAUSED_ADDRESSES = 2         # addresses whose code sign-in paused for the day (too many wrong codes)
STRANGER_REQUESTS = 30       # sign-in requests for addresses not on file in a day
ON_FILE_ASKS = 20            # times Join was asked about addresses already on file in a day
UNSURE_HOURS = 1             # a payment PayPal still hasn't answered about after this long
HOLES_TOLD = "holes_told"    # the Setting listing the unfixed holes already mentioned, so each is mentioned once
PAYMENT_STUCK_DAYS = 10      # a bank payment PayPal still holds after this long
DISK_FREE_PERCENT = 10
CERT_DAYS = 14               # Certbot renews at 30 days left; under 14 means it isn't
SERVER_ERROR_LINE = re.compile(r"\(HTTP/[\d.]+ 5\d\d\)")


class Command(BaseCommand):
    help = "Email the Site admin when something on the server needs a look."

    def add_arguments(self, parser):
        parser.add_argument("--unit", default="", help="this site's uWSGI unit, such as azavclub-prod")
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--always", action="store_true")

    def handle(self, *args, unit="", dry_run=False, always=False, **options):
        self.told = None
        problems = self.find_problems(unit)
        if not problems and not always:
            self.stdout.write("All well; nothing sent.")
            return
        lines = problems or ["Nothing needs a look. This email was sent on request (--always)."]
        if dry_run:
            self.stdout.write("\n".join(lines))
            return
        to = self.recipients()
        if not to:
            raise CommandError("No one to tell: give someone the Site admin role, or set ALERT_EMAIL.\n" + "\n".join(lines))
        letter = mail.Letter()
        letter.p(f"The nightly check of {settings.SITE_URL} found {len(problems) or 'nothing'} "
                 f"{'thing' if len(problems) == 1 else 'things'} to look at:" if problems else lines[0])
        for line in problems:
            letter.p(line)
        letter.small("Sent by manage.py health_check, which emails only when something's wrong. "
                     "ops/README.md, \"Keeping it maintained\", says where to look.")
        failed = []
        for addr in to:
            try:
                mail.send(addr, "AZAVClub: something on the server needs a look" if problems else "AZAVClub: nightly check", letter)
            except mail.MailError as e:
                failed.append(f"{addr}: {e}")
        if failed:
            raise CommandError("Couldn't send the alert.\n" + "\n".join(failed + lines))
        if self.told is not None:
            Setting.objects.update_or_create(key=HOLES_TOLD, defaults={"value": self.told})
        self.stdout.write(f"Sent {len(problems)} problems to {len(to)} people.")

    def recipients(self):
        admins = [p.inbox for p in Person.objects.filter(roles__role="admin", removed_on__isnull=True).distinct()
                  if "admin" in p.roles_now() and p.inbox]
        extra = [a.strip() for a in settings.ALERT_EMAIL.split(",") if a.strip()]
        return sorted(set(admins + extra))

    def find_problems(self, unit):
        p, since = [], timezone.now() - timedelta(days=1)

        # The audit log hasn't been changed after the fact (D21).
        count, broken, _ = AuditEntry.verify_chain()
        if broken is not None:
            p.append(f"The audit log's chain is broken at entry {broken}: an entry was changed or removed "
                     "after it was written. Look at it in the SC app (Settings, Audit log) before anything else.")

        # Club email works (sign-in codes depend on it).
        h = mail.health()
        if not h["ok"]:
            p.append(f"Club email isn't connected: {h.get('error', 'no reason given')}. Members can't get sign-in "
                     "codes. Make a new Gmail token (server/tools/gmail_token.py).")
        failed = OutboxEmail.objects.filter(created__gte=since, status="failed").count()
        if failed >= FAILED_EMAILS:
            p.append(f"{failed} emails failed to send in the last day.")

        # Sign-in abuse: many wrong codes, or many requests for addresses not on file.
        paused = (SignIn.objects.filter(created__gte=since, used_at__isnull=True).values("email")
                  .annotate(n=Sum("attempts")).filter(n__gte=settings.CODE_FAILURES_PER_DAY).count())
        if paused >= PAUSED_ADDRESSES:
            p.append(f"Code sign-in paused for {paused} addresses in the last day after too many wrong codes. "
                     "Someone may be guessing codes.")
        strangers = SignIn.objects.filter(created__gte=since, person__isnull=True).count()
        if strangers >= STRANGER_REQUESTS:
            busiest = (SignIn.objects.filter(created__gte=since, person__isnull=True).values("ip")
                       .annotate(n=Count("id")).order_by("-n").first())
            p.append(f"{strangers} sign-in requests for addresses not on file in the last day"
                     + (f", {busiest['n']} of them from one address ({busiest['ip']})" if busiest and busiest["ip"] else "")
                     + ". Someone may be checking who's a member.")

        # Payments PayPal has held too long.
        stuck = Checkout.waiting().filter(pending_since__lte=timezone.now() - timedelta(days=PAYMENT_STUCK_DAYS)).count()
        if stuck:
            p.append(f"{stuck} bank {'payment has' if stuck == 1 else 'payments have'} waited at PayPal more than "
                     f"{PAYMENT_STUCK_DAYS} days. Check them in PayPal and on the SC app's Payments tab.")

        unsure = Checkout.unsure().filter(capture_started__lte=timezone.now() - timedelta(hours=UNSURE_HOURS)).count()
        if unsure:
            p.append(f"{unsure} {'payment has' if unsure == 1 else 'payments have'} no clear answer from PayPal after more "
                     "than an hour (or PayPal took a different amount). Look in PayPal's Activity, then in the server's "
                     "log. Until it's settled, the member is asked not to pay again.")

        asks = AuditEntry.objects.filter(action="join-on-file", at__gte=since).count()
        if asks >= ON_FILE_ASKS:
            p.append(f"Someone asked the Join form about addresses already on file {asks} times in the last day. "
                     "They may be checking who's a member. The audit log has where they came from.")

        # The server: failed jobs, errors, disk, certificate; and the packages it runs.
        p += self.server(unit)
        if unit:
            p += self.packages()
        return p

    def packages(self):
        """Known security holes in the Python packages this server runs, from PyPI, which is sent only
        package names and versions. One with a fix is reported every night until it's in. One with no fix
        yet is mentioned once: there's nothing to do but wait, and the fix is reported when it comes."""
        fixed, waiting, unknown = [], {}, 0
        for d in sorted(importlib.metadata.distributions(), key=lambda d: (d.metadata["Name"] or "").lower()):
            name, version = d.metadata["Name"], d.version
            try:
                r = requests.get(f"https://pypi.org/pypi/{name}/{version}/json", timeout=10)
                if r.status_code == 404:
                    continue  # not from PyPI
                r.raise_for_status()
                holes = [v for v in r.json().get("vulnerabilities") or [] if not v.get("withdrawn")]
            except (requests.RequestException, ValueError, AttributeError):
                unknown += 1
                continue
            for v in holes:
                label = next((a for a in v.get("aliases") or [] if a.startswith("CVE-")), v.get("id", "unnamed"))
                if v.get("fixed_in"):
                    fixed.append(f"{name} {version} has a known security hole ({label}), fixed in {', '.join(v['fixed_in'])}.")
                else:
                    waiting[f"{name} {label}"] = f"{name} {version} has a known security hole ({label}) with no fix yet."
        p = []
        if fixed:
            p.append(" ".join(fixed) + " GitHub should have a pull request from Dependabot with the update. Try it, then "
                     "deploy it (the maintenance skill, \"A known vulnerability\").")
        before = Setting.get(HOLES_TOLD, []) or []
        new = [text for key, text in waiting.items() if key not in before]
        if new:
            p.append(" ".join(new) + " Ask Claude or another agent whether the apps use the part it affects. You'll hear "
                     "again when there's a fix.")
        if new or set(before) - set(waiting):
            self.told = sorted(waiting)
        if unknown > 5:
            p.append(f"Couldn't check {unknown} Python packages for security holes (pypi.org didn't answer).")
        return p

    def server(self, unit):
        p = []
        run = lambda *cmd: subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        try:
            out = run("systemctl", "list-units", "--failed", "--plain", "--no-legend", "azavclub-*").stdout
            failed = [l.split()[0] for l in out.splitlines() if l.strip()]
            if failed:
                p.append(f"These jobs failed on the server: {', '.join(failed)}. "
                         "See why with: sudo journalctl -u NAME -n 50")
        except (OSError, subprocess.SubprocessError):
            pass  # not on a systemd server (a developer's computer)
        if unit:
            try:
                r = run("journalctl", "-u", unit, "--since", "-24h", "-o", "cat", "--no-pager")
                if r.returncode == 0:
                    errors = len(SERVER_ERROR_LINE.findall(r.stdout))  # uWSGI's request lines
                    if errors >= SERVER_ERRORS:
                        p.append(f"The server answered {errors} requests with an error in the last day. "
                                 f"See them with: sudo journalctl -u {unit} --since -24h | grep -B5 Traceback")
                else:
                    p.append(f"Couldn't read the server's log for {unit} ({r.stderr.strip()[:120]}).")
            except (OSError, subprocess.SubprocessError):
                pass
        disk = shutil.disk_usage(settings.MEDIA_ROOT if settings.MEDIA_ROOT.exists() else "/")
        free = 100 * disk.free // disk.total
        if free < DISK_FREE_PERCENT:
            p.append(f"Only {free}% of the server's disk is free.")
        host = settings.SITE_URL.split("//", 1)[-1].split("/")[0]
        if settings.SITE_URL.startswith("https://"):
            try:
                ctx = ssl.create_default_context()
                with socket.create_connection((host, 443), timeout=10) as s, ctx.wrap_socket(s, server_hostname=host) as t:
                    ends = datetime.strptime(t.getpeercert()["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(tzinfo=dt_timezone.utc)
                days = (ends - datetime.now(dt_timezone.utc)).days
                if days < CERT_DAYS:
                    p.append(f"The site's certificate runs out in {days} days, and Certbot should have renewed it at 30. "
                             "Check: sudo certbot renew --dry-run")
            except (OSError, ssl.SSLError) as e:
                p.append(f"Couldn't check the site's certificate ({e.__class__.__name__}: {str(e)[:100]}).")
        return p
