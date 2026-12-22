"""Copy the club's real members from the test site (staging) to production (DESIGN.md D15).

`manage.py export_members` writes them as JSON on the test site; `manage.py import_members` reads
that on production. Between them they carry who people are and what they chose, never what happened
while testing:

- **Copied:** the fields in FIELDS, who is in whose household, and what the spreadsheet said at the
  last import (Person.sheet_row), so `import_roster` on production still knows what a member changed.
- **Left behind:** test accounts, anyone off the roster, membership dates, payments, check-ins,
  roles, welcome calls, sign-ins, card codes, portraits, and notes and sharing between two members.

Dues, Lifetime, Industry and "member since" come from the club's workbook afterward (import_roster).
"""
from django.core.exceptions import ValidationError
from django.db import transaction

from .management.commands.test_accounts import verdict
from .models import Person

FORMAT = "azavclub-members"
VERSION = 1
# The map point goes with the address: production needn't look every home up again, and a point an
# officer placed by hand (home_manual) isn't lost.
FIELDS = ("name", "nickname", "email", "phone", "texts", "addresses", "interests", "system_note", "sharing",
          "home_lat", "home_lon", "home_key", "home_manual", "sheet_row")
# Only for a household member added in the app, whom the workbook doesn't know.
HOUSEHOLD_FIELDS = ("member_since",)


class CopyError(Exception):
    """Why nothing was copied, in words for the person running the command."""


def collect():
    """(the data to write, a report of what stays or needs a look). Raises CopyError."""
    people = list(Person.objects.select_related("household_of").order_by("pk"))
    on_roster = [p for p in people if not p.removed_on]
    # Someone off the roster never moves, so an unsorted one needn't hold up the rest. An erased
    # record has no email address left to sort it by.
    kind = {p.pk: False if p.sheet_row else verdict(p) for p in on_roster}
    unsorted = [p for p in on_roster if kind[p.pk] is None]
    if unsorted:
        raise CopyError(f"{len(unsorted)} record(s) aren't sorted into test or real yet. Run manage.py "
                        "test_accounts, then mark each with --test or --keep.")
    real = [p for p in on_roster if kind[p.pk] is False]
    # Leaders first, so each household member can point back at a record already read.
    real.sort(key=lambda p: (p.household_of_id is not None, p.pk))
    place = {p.pk: i for i, p in enumerate(real)}
    stranded = [p for p in real if p.household_of_id and p.household_of_id not in place]
    if stranded:
        raise CopyError(f"{len(stranded)} real household member(s) have a leader who isn't moving: "
                        + ", ".join(p.name for p in stranded)
                        + ". Mark the leader real, or change the household in the SC app.")
    nested = [p for p in real if p.household_of_id and p.household_of.household_of_id]
    if nested:
        raise CopyError("A household leader is in someone else's household: "
                        + ", ".join(p.household_of.name for p in nested) + ". Fix it in the SC app first.")
    rows = []
    for p in real:
        row = {f: getattr(p, f) for f in FIELDS}
        if p.household_of_id:
            row["leader"] = place[p.household_of_id]
            if not p.sheet_row:
                row.update({f: getattr(p, f) for f in HOUSEHOLD_FIELDS})
        rows.append(row)
    report = {
        "test": [p.name for p in on_roster if kind[p.pk]],
        # Production won't know they were removed, so a workbook that still lists them brings them back.
        "removed": [p.name for p in people if p.removed_on and p.sheet_row and not p.erased],
        "erased": sum(1 for p in people if p.removed_on and p.sheet_row and p.erased),
        "free": [p.name for p in real if p.lifetime or p.industry],
        "no_dues": [p.name for p in real if not p.sheet_row and not p.household_of_id],
        "portraits": [p.name for p in real if p.portrait],
    }
    return {"format": FORMAT, "version": VERSION, "count": len(rows), "people": rows}, report


def _check(data):
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise CopyError("This isn't a file written by export_members.")
    if data.get("version") != VERSION:
        raise CopyError("This file came from a different version of the app. Deploy the same version to both "
                        "sites and export again.")
    rows = data.get("people")
    if not isinstance(rows, list) or len(rows) != data.get("count"):
        raise CopyError("The file is incomplete. Export again.")
    allowed = set(FIELDS) | set(HOUSEHOLD_FIELDS) | {"leader"}
    emails = set()
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or set(row) - allowed or set(FIELDS) - set(row):
            raise CopyError(f"Record {i} doesn't have the fields expected. Export again.")
        lead = row.get("leader")
        if lead is not None and (type(lead) is not int or not 0 <= lead < i - 1 or "leader" in rows[lead]):
            raise CopyError(f"Record {i} points at a household leader who isn't there. Export again.")
        if not row["email"] and lead is None:
            raise CopyError(f"Record {i} has no email address and no household. Give them one on the test site first.")
        if row["email"] in emails:
            raise CopyError(f"Record {i} has the same email address as another. Export again.")
        if row["email"]:
            emails.add(row["email"])
    return rows


@transaction.atomic
def load(data):
    """Add everyone in the file who isn't here yet. Someone already here is left exactly as they
    are, so it's safe to run again. Returns (names added, names already here). Raises CopyError."""
    rows = _check(data)
    placed, added, here = [], [], []
    for i, row in enumerate(rows, 1):
        lead = placed[row["leader"]] if "leader" in row else None
        if row["email"]:
            p = Person.objects.filter(email=row["email"]).first()
        else:  # uses the leader's address (D25), so the household and name are all there is to go by
            p = lead.household.filter(email__isnull=True, name__iexact=row["name"]).first()
        if p:
            here.append(p.name)
            placed.append(p)
            continue
        if lead and (lead.household_of_id or lead.removed_on):
            raise CopyError(f"{lead.name} leads a household in the file, but here they're off the roster or in "
                            "someone else's household. Fix that in the SC app first.")
        p = Person(household_of=lead, **{f: v for f, v in row.items() if f != "leader"})
        try:
            p.full_clean()
        except ValidationError as e:
            # The field names only: the values are a member's details.
            raise CopyError(f"Record {i} can't be saved as it is. Check: {', '.join(sorted(e.message_dict))}.")
        p.save()
        added.append(p.name)
        placed.append(p)
    return added, here
