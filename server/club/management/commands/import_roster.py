"""Load the membership spreadsheet into the database. Safe to run again with a newer copy.

    manage.py import_roster "AZAV Club Members.xlsm"            # shows what would change
    manage.py import_roster "AZAV Club Members.xlsm" --apply    # makes the changes

The rules are in club/roster.py. Without --apply nothing is saved. Real members go into the test
site (POC=1) only with its safeguards on (DESIGN.md D15): it refuses unless MAIL_ONLY_TO lists the
testers, so no member is ever emailed from it, and --allow-test-site is given."""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from club import roster
from club.util import audit


class _DryRun(Exception):
    pass


class Command(BaseCommand):
    help = "Import or update members from the club's membership spreadsheet (.xlsx or .xlsm)."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--apply", action="store_true", help="save the changes (default: only show them)")
        parser.add_argument("--since", type=int, default=2026, help="first year tab that makes up the roster")
        parser.add_argument("--allow-test-site", action="store_true")

    def handle(self, path, apply=False, since=2026, allow_test_site=False, **_):
        if settings.POC and not settings.MAIL_ONLY_TO:
            raise CommandError("This is the test site (POC=1) and MAIL_ONLY_TO is empty, so it could email the "
                               "members you load. Set MAIL_ONLY_TO to the testers first (DESIGN.md D15).")
        if settings.POC and not allow_test_site:
            raise CommandError("This is the test site (POC=1). Add --allow-test-site to load members here.")
        try:
            tabs = roster.read_workbook(path)
        except FileNotFoundError:
            raise CommandError(f"No file at {path}")
        if not any(y >= since for y in tabs):
            raise CommandError(f"The workbook has no year tab from {since} on (found: {sorted(tabs) or 'none'}).")
        try:
            with transaction.atomic():
                report = roster.import_roster(tabs, since)
                if apply:
                    audit(None, "sc", "roster-import",
                          detail=f"{len(report.created)} added, {len(report.updated)} updated, {report.unchanged} unchanged")
                else:
                    raise _DryRun
        except _DryRun:
            pass
        self.show(report, tabs, since, apply)

    def show(self, rep, tabs, since, applied):
        w = self.stdout.write
        w(f"Tabs read: {', '.join(str(y) for y in sorted(tabs))}. Roster: the {', '.join(str(y) for y in sorted(tabs) if y >= since)} tab(s).")
        w("")
        w(f"{'Added' if applied else 'Would add'}: {len(rep.created)}")
        w(f"{'Updated' if applied else 'Would update'}: {len(rep.updated)}")
        w(f"Unchanged: {rep.unchanged}")
        w(f"Not imported: {len(rep.skipped)}")
        for title, items in (("Updates", [f"{n}: {', '.join(c)}" for n, c in rep.updated]),
                             ("Kept what members changed in the app", [f"{n}: {c}" for n, c in rep.kept]),
                             ("Not imported", [f"{n}: {why}" for n, why in rep.skipped]),
                             ("To check in the sheet", [f"{n}: {i}" for n, i in rep.issues]),
                             ("Imported before, not on the sheet now (left as they are)", rep.gone)):
            if items:
                w("")
                w(f"{title}:")
                for line in items:
                    w(f"  {line}")
        w("")
        w("Saved." if applied else "Nothing was saved. Run again with --apply to make these changes.")
