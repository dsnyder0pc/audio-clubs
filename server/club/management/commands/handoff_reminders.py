"""Hand-off reminders (club/handoffs.py, DESIGN.md D29): dues someone collected that haven't reached
the Treasurer yet. Run by a systemd timer each morning (ops/templates/handoffs.timer); safe to run
at any time, as often as you like.
    python manage.py handoff_reminders"""
from django.core.management.base import BaseCommand

from club import handoffs
from club.util import audit


class Command(BaseCommand):
    help = "Email this morning's reminders about dues on their way to the Treasurer."

    def handle(self, *args, **opts):
        n = handoffs.send_due()
        if n:
            audit(None, "sc", "handoff-reminders", detail=f"{n} sent")
        self.stdout.write(f"Hand-off reminders: {n} sent.")
