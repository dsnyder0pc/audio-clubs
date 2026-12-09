"""Follow up bank payments PayPal is still holding. A systemd timer runs this a few times a day."""
from django.core.management.base import BaseCommand

from club.member_views import check_pending


class Command(BaseCommand):
    help = "Finish payments that have cleared at PayPal, and tell members about ones that failed."

    def handle(self, *args, **options):
        done = check_pending()
        self.stdout.write(f"completed {done['completed']}, failed {done['failed']}, still waiting {done['waiting']}")
