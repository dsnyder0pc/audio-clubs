"""Copy the club's real members from the test site (staging) to production (DESIGN.md D15).

`manage.py export_members` writes them as JSON on the test site; `manage.py import_members` reads
that on production. Between them they carry who people are and what they chose, never what happened
while testing:

- **Copied:** the fields in FIELDS, who is in whose household, portraits (each approved by its member,
  D27), an email address or phone number one member shares with another alone (D33) when both of them
  move, and what the spreadsheet said at the last import (Person.sheet_row), so `import_roster` on
  production still knows what a member changed.
- **Left behind:** test accounts, anyone off the roster, membership dates, payments, check-ins,
  roles, welcome calls, sign-ins, card codes, and members' private notes and card scans.

Dues, Lifetime, Industry and "member since" come from the club's workbook afterward (import_roster).
"""
import base64
import binascii

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q

from .management.commands.test_accounts import verdict
from . import portraits
from .models import Met, Person

FORMAT = "azavclub-members"
VERSION = 2
# The map point goes with the address: production needn't look every home up again, and a point an
# officer placed by hand (home_manual) isn't lost.
FIELDS = ("name", "nickname", "email", "phone", "texts", "addresses", "interests", "system_note", "sharing",
          "home_lat", "home_lon", "home_key", "home_manual", "sheet_row")
# Only for a household member added in the app, whom the workbook doesn't know.
HOUSEHOLD_FIELDS = ("member_since",)


class CopyError(Exception):
    """Why nothing was copied, in words for the person running the command."""


def _sort(p):
    """True (a test account), False (real) or None (can't tell)."""
    return False if p.sheet_row else verdict(p)


def unsorted():
    """Everyone on the roster who can't reliably be called test or real, household leaders first: a
    member of someone's household usually follows them. Someone off the roster never moves, so they
    needn't hold up the rest (an erased record has no email address left to sort it by)."""
    people = Person.objects.filter(removed_on__isnull=True).select_related("household_of").order_by("pk")
    return sorted((p for p in people if _sort(p) is None), key=lambda p: (p.household_of_id is not None, p.pk))


def collect(pictures=True):
    """(the data to write, a report of what stays or needs a look). Raises CopyError. Without
    pictures, the portraits are only counted and checked."""
    people = list(Person.objects.select_related("household_of").order_by("pk"))
    on_roster = [p for p in people if not p.removed_on]
    kind = {p.pk: _sort(p) for p in on_roster}
    left = sum(1 for k in kind.values() if k is None)
    if left:
        raise CopyError(f"{left} record(s) aren't sorted into test or real yet. Run this in a terminal and it asks "
                        "about each one, or run manage.py test_accounts and mark each with --test or --keep.")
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
        if p.portrait:
            try:
                picture = portraits.original(p)
            except OSError:
                raise CopyError(f"{p.name}'s portrait file can't be read. Add it again in the SC app, or remove it.")
            row["portrait"] = base64.b64encode(picture).decode() if pictures else ""
        rows.append(row)
    # What one member shares with another alone, never their notes. The other half may be a test account
    # or off the roster: then there's no one to share with.
    given = Met.objects.filter(Q(share_email=True) | Q(share_phone=True)).order_by("pk")
    shares = [{"from": place[m.owner_id], "to": place[m.person_id], "email": m.share_email, "phone": m.share_phone}
              for m in given if m.owner_id in place and m.person_id in place]
    report = {
        "test": [p.name for p in on_roster if kind[p.pk]],
        # Production won't know they were removed, so a workbook that still lists them brings them back.
        "removed": [p.name for p in people if p.removed_on and p.sheet_row and not p.erased],
        "erased": sum(1 for p in people if p.removed_on and p.sheet_row and p.erased),
        "free": [p.name for p in real if p.lifetime or p.industry],
        "no_dues": [p.name for p in real if not p.sheet_row and not p.household_of_id],
        "portraits": [p.name for p in real if p.portrait],
        "shares": len(shares),
        "shares_left": len(given) - len(shares),
    }
    return {"format": FORMAT, "version": VERSION, "count": len(rows), "people": rows, "shares": shares}, report


def _check(data):
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise CopyError("This isn't a file written by export_members.")
    if data.get("version") != VERSION:
        raise CopyError("This file came from a different version of the app. Deploy the same version to both "
                        "sites and export again.")
    rows = data.get("people")
    if not isinstance(rows, list) or len(rows) != data.get("count"):
        raise CopyError("The file is incomplete. Export again.")
    allowed = set(FIELDS) | set(HOUSEHOLD_FIELDS) | {"leader", "portrait"}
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
    shares, pairs = data.get("shares"), set()
    if not isinstance(shares, list):
        raise CopyError("The file is incomplete. Export again.")
    for s in shares:
        if (not isinstance(s, dict) or set(s) != {"from", "to", "email", "phone"}
                or any(type(s[k]) is not int or not 0 <= s[k] < len(rows) for k in ("from", "to"))
                or any(type(s[k]) is not bool for k in ("email", "phone"))
                or s["from"] == s["to"] or (s["from"], s["to"]) in pairs):
            raise CopyError("What members share with each other doesn't match the people in the file. Export again.")
        pairs.add((s["from"], s["to"]))
    return rows, shares


def _picture(row, i):
    """The row's portrait as an upload, checked again as a picture, or None."""
    if not row.get("portrait"):
        return None
    try:
        f = ContentFile(base64.b64decode(row["portrait"], validate=True), name="portrait.jpg")
        portraits.check(f)
    except (binascii.Error, ValueError, TypeError):  # NotAPicture is a ValueError
        raise CopyError(f"Record {i}'s portrait is damaged. Export again.")
    f.seek(0)
    return f


def load(data, pictures=True):
    """Add everyone in the file who isn't here yet, with their portrait and what they share with one
    member alone. Someone already here is left exactly as they are, so it's safe to run again, and
    sharing they've since stopped never comes back. Without pictures (a dry run, whose database
    changes are undone), portraits are checked but no file is written. Returns {"added": names,
    "here": names, "portraits": how many, "shares": how many}. Raises CopyError."""
    stored = []
    try:
        with transaction.atomic():
            return _load(data, pictures, stored)
    except BaseException:
        for token in stored:  # the database forgets these people, so their files go too
            portraits.discard(token)
        raise


def _load(data, pictures, stored):
    rows, shares = _check(data)
    placed, added, here, new, faces = [], [], [], set(), 0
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
        picture = _picture(row, i)
        p = Person(household_of=lead, **{f: v for f, v in row.items() if f not in ("leader", "portrait")})
        try:
            p.full_clean()
        except ValidationError as e:
            # The field names only: the values are a member's details.
            raise CopyError(f"Record {i} can't be saved as it is. Check: {', '.join(sorted(e.message_dict))}.")
        p.save()
        if picture:
            faces += 1
            if pictures:
                stored.append(portraits.store(p, picture))
        added.append(p.name)
        new.add(p.pk)
        placed.append(p)
    given = 0
    for s in shares:
        owner, person = placed[s["from"]], placed[s["to"]]
        if owner.pk in new and owner.pk != person.pk and not person.removed_on:
            # Not "scanned": production hasn't seen them meet (D28).
            Met.objects.create(owner=owner, person=person, share_email=s["email"], share_phone=s["phone"], scanned=False)
            given += 1
    return {"added": added, "here": here, "portraits": faces, "shares": given}
