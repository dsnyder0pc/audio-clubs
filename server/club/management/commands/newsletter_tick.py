"""Newsletter reminders and scheduled sends (club/newsletter.py, DESIGN.md D16). Run by a systemd
timer every 15 minutes (ops/templates/newsletter.timer); safe to run at any time, as often as you like.
    python manage.py newsletter_tick"""
from django.core.management import call_command
from django.core.management.base import BaseCommand

from club import newsletter
from club.util import audit


class Command(BaseCommand):
    help = "Send newsletter reminders, and any issue whose time has come."

    def handle(self, *args, **opts):
        sent = newsletter.tick()
        for n in sent:
            c = newsletter.counts(n)
            audit(None, "sc", "newsletter-sent", detail=f"{n.month:%Y-%m}: {c['sent']} sent, {c['held']} held, {c['failed']} failed")
            self.stdout.write(f"{newsletter.month_name(n.month)}: {c['sent']} sent, {c['held']} held, {c['failed']} failed.")
        if sent:  # the public site lists an issue once it has gone out (D16, D39)
            call_command("build_site", stdout=self.stdout)
