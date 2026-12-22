"""Write the club's real members from the test site, for import_members on production.

    manage.py export_members --check            # what would move, as numbers; writes nothing
    manage.py export_members --check --names    # with the names to look at
    manage.py export_members --out FILE         # a new file only you can read; delete it afterward
    manage.py export_members | ...              # or straight into import_members, with no file

What is copied and what stays behind: club/members_copy.py. It refuses while any record on the
roster isn't sorted into test or real (manage.py test_accounts). The report goes to the error
stream, so it never mixes with the members' details. It never changes a member's record."""
import json
import os

from django.core.management.base import BaseCommand, CommandError

from club import members_copy
from club.util import audit


class Command(BaseCommand):
    help = "Write the club's real members as JSON, to load on production with import_members."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="only report what would move")
        parser.add_argument("--names", action="store_true", help="name the people to look at in the report")
        parser.add_argument("--out", metavar="FILE", help="write to a new file instead of standard output")

    def handle(self, *args, check=False, names=False, out=None, **_):
        try:
            data, rep = members_copy.collect()
        except members_copy.CopyError as e:
            raise CommandError(str(e))
        if not check:
            if not out and self.stdout.isatty():
                raise CommandError("This would print members' details on the screen. Use --check, --out FILE, "
                                   "or pipe it into import_members.")
            text = json.dumps(data, ensure_ascii=True)
            if out:
                try:
                    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                except FileExistsError:
                    raise CommandError(f"{out} is already there. Delete it, or pick another name.")
                except OSError as e:
                    raise CommandError(f"Can't write {out}: {e.strerror}.")
                with os.fdopen(fd, "w") as f:
                    f.write(text)
            audit(None, "sc", "members-export", detail=f"{data['count']} members, to copy to production")
            if not out:
                self.stdout.write(text)
        self.report(data, rep, names, check, out)

    def report(self, data, rep, names, check, out):
        w = lambda s: self.stderr.write(s, style_func=lambda x: x)
        w(f"{'Would copy' if check else 'Copied out'}: {data['count']}")
        w(f"Test accounts left behind: {len(rep['test'])}")
        for key, title in (
                ("removed", "Off the roster here, so not copied. If the workbook still lists them, take them off "
                            "it or remove them again after import_roster"),
                ("free", "Lifetime or Industry here. Check each still is after import_roster"),
                ("no_dues", "Not from the workbook. They have no membership until dues are recorded"),
                ("portraits", "With a portrait, which is copied separately")):
            if rep[key]:
                w(f"{title}: {len(rep[key])}")
                if names:
                    for n in rep[key]:
                        w(f"  {n}")
        if rep["erased"]:
            w(f"Erased here as a test or duplicate, but loaded from the workbook: {rep['erased']}. "
              "import_roster will add them again if the workbook still lists them")
        if check:
            w("Nothing was written.")
        elif out:
            w(f"Saved to {out}. It holds members' details: delete it once production has them.")
