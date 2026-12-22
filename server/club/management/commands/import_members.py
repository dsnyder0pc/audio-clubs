"""Load members written by export_members on the test site into production.

    manage.py import_members FILE            # shows what would change ("-" reads standard input)
    manage.py import_members FILE --apply    # makes the changes

Run it on the new, empty production site, before import_roster (the dues) and before anyone gets a
role. It only adds people: someone already here is left as they are, so it's safe to run again. All
or nothing: if one record can't be saved, none are. Nobody is emailed. What is copied:
club/members_copy.py."""
import json
import sys

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from club import members_copy
from club.util import audit


class _DryRun(Exception):
    pass


class Command(BaseCommand):
    help = "Add the members written by export_members."

    def add_arguments(self, parser):
        parser.add_argument("path", help='the file, or "-" for standard input')
        parser.add_argument("--apply", action="store_true", help="save the changes (default: only show them)")
        parser.add_argument("--names", action="store_true", help="name everyone added or already here")

    def handle(self, path, apply=False, names=False, **_):
        if settings.POC:
            raise CommandError("This is the test site (POC=1). Members are copied from it, never to it.")
        try:
            if path == "-":
                data = json.load(sys.stdin)
            else:
                with open(path, encoding="utf-8") as f:
                    data = json.load(f)
        except OSError as e:
            raise CommandError(f"Can't read {path}: {e.strerror}.")
        except ValueError:
            raise CommandError("The file is empty or incomplete. Export again.")
        try:
            with transaction.atomic():
                done = members_copy.load(data, pictures=apply)
                if not apply:
                    raise _DryRun
                audit(None, "sc", "members-import", detail=f"{len(done['added'])} added, {len(done['here'])} already here")
        except _DryRun:
            pass
        except members_copy.CopyError as e:
            raise CommandError(f"{e} Nothing was saved.")
        w = self.stdout.write
        for title, people in ((("Added" if apply else "Would add"), done["added"]), ("Already here, left as they are", done["here"])):
            w(f"{title}: {len(people)}")
            if names:
                for n in people:
                    w(f"  {n}")
        w(f"With a portrait: {done['portraits']}")
        w(f"Sharing an email or phone number with one member: {done['shares']}")
        w("Saved. Next: import_roster with the club's latest workbook." if apply
          else "Nothing was saved. Run again with --apply to make these changes.")
