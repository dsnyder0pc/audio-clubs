"""Look up the map point of every member whose Arizona address is new or changed (club/geo.py).
Saving an address does this at once; this catches any lookup that failed (say, the lookup
service was down) and fills in members added before drive times existed.
    python manage.py geocode_members [--again | --missing]"""
import time

from django.core.management.base import BaseCommand

from club import geo
from club.models import Person


class Command(BaseCommand):
    help = "Look up map points for members' Arizona addresses (settings.GEOCODER)."

    def add_arguments(self, parser):
        parser.add_argument("--again", action="store_true", help="look up every real member again, not only changed ones")
        parser.add_argument("--missing", action="store_true", help="look up again only addresses the map didn't find")

    def handle(self, *args, **opts):
        found = missing = 0
        for p in Person.objects.exclude(email__endswith="@example.com"):  # sample members have made-up points
            if opts["again"] or (opts["missing"] and p.home_lat is None):
                p.home_key = ""
            before = p.home_key
            geo.refresh_home(p)
            if p.home_key != before:
                time.sleep(1.1)  # Nominatim's usage policy: at most one lookup a second
            if p.home_lat is not None:
                found += 1
            else:
                missing += 1
        self.stdout.write(f"{found} members on the map, {missing} without (no Arizona address, or it didn't match).")
