"""Renewal reminder emails (club/reminders.py, DESIGN.md D11). Run by a systemd timer each morning
(ops/templates/reminders.timer); safe to run at any time, as often as you like.
    python manage.py renewal_reminders
    python manage.py renewal_reminders --only someone@example.com   # just that member's, to try it"""
from django.core.management.base import BaseCommand

from club import reminders
from club.util import audit


class Command(BaseCommand):
    help = "Email the renewal reminders that are due today."

    def add_arguments(self, parser):
        parser.add_argument("--only", metavar="EMAIL", help="send only this member's reminder, if one is due")

    def handle(self, *args, **opts):
        c = reminders.send_due(only=opts["only"])
        if any(c.values()):
            audit(None, "sc", "renewal-reminders", detail=f"{c['sent']} sent, {c['held']} held, {c['failed']} failed")
        self.stdout.write(f"Renewal reminders: {c['sent']} sent, {c['held']} held, {c['failed']} failed.")
