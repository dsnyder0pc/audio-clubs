"""Renewal reminder emails (club/reminders.py, DESIGN.md D11). Run by a systemd timer each morning
(ops/templates/reminders.timer); safe to run at any time, as often as you like.
    python manage.py renewal_reminders"""
from django.core.management.base import BaseCommand

from club import reminders
from club.util import audit


class Command(BaseCommand):
    help = "Email the renewal reminders that are due today."

    def handle(self, *args, **opts):
        c = reminders.send_due()
        if any(c.values()):
            audit(None, "sc", "renewal-reminders", detail=f"{c['sent']} sent, {c['held']} held, {c['failed']} failed")
        self.stdout.write(f"Renewal reminders: {c['sent']} sent, {c['held']} held, {c['failed']} failed.")
