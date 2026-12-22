"""Follow up payments that aren't finished. A systemd timer runs this every few minutes.

- Payments PayPal never answered about (a timeout, a restart in the middle): every time, since the
  member is waiting to hear whether they paid.
- Bank payments PayPal is holding for days: a few times a day, in Arizona daytime, so an email about
  one arrives at a sensible hour. --all checks them now.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from club.member_views import check_pending, check_unsure
from club.models import Setting

LAST = "pending_checked"
EVERY = timedelta(hours=3)
HOURS = range(8, 18)


class Command(BaseCommand):
    help = "Settle payments PayPal never answered about, and bank payments that have cleared or failed."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="check the bank payments now, whatever the hour")

    def handle(self, *args, all=False, **options):
        u = check_unsure()
        if any(u.values()):
            self.stdout.write(f"unanswered: completed {u['completed']}, bank payment {u['pending']}, "
                              f"nothing taken {u['failed']}, still unsure {u['unsure']}")
        now = timezone.now()
        if not all and (timezone.localtime(now).hour not in HOURS
                        or now.timestamp() - float(Setting.get(LAST, 0) or 0) < EVERY.total_seconds()):
            return
        done = check_pending()
        Setting.objects.update_or_create(key=LAST, defaults={"value": now.timestamp()})
        self.stdout.write(f"completed {done['completed']}, failed {done['failed']}, still waiting {done['waiting']}")
