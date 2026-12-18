"""Take-out (DESIGN.md D40): the club can always take all of its records to another service.

members_workbook() is an Excel file of the club's member records for the officers. website_zip() is
the whole public site as a ZIP: every page, picture, review and newsletter at the same paths as on
the site, so it works as it is on any web host, plus the content in a form another system can read.
"""
import io
import json
import os
import re
import secrets
import time
import zipfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from . import rules, website
from .models import CheckIn, Newsletter, Payment, Person, Role, SiteDocument, SiteEvent, WelcomeCall

STATUS_WORDS = {"current": "Current", "soon": "Renewal due soon", "grace": "In the grace period", "lapsed": "Lapsed",
                "lifetime": "Lifetime member", "industry": "Industry member", "none": "Never paid",
                "removed": "Off the roster"}


def _local(dt):
    return timezone.localtime(dt).replace(tzinfo=None) if dt else None


def _people():
    """Everyone the club keeps a record of, except the test site's own test accounts."""
    return Person.objects.exclude(test_account=True).select_related("household_of").order_by("name")


def members_workbook():
    """The club's member records as an Excel workbook (bytes), one sheet per kind of record. Left out
    on purpose: sign-in records and fingerprint or face keys, card codes, map points, and the notes a
    member keeps about another member, which are private to them (D28)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    today = rules.today()
    roles_now = {}
    for r in Role.objects.exclude(role="admin").filter(start__lte=today):
        if r.end is None or r.end >= today:
            roles_now.setdefault(r.person_id, []).append(dict(Role.ROLES)[r.role])

    wb = Workbook()
    sheets = []

    def sheet(title, head, rows, first=False):
        ws = wb.active if first else wb.create_sheet()
        ws.title = title
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True)
        for row in rows:
            ws.append(row)
            # Text a member typed is never a formula: "=HYPERLINK(...)" in an address must open as
            # those letters in an officer's spreadsheet, not as a live link or command (D4).
            for c in ws[ws.max_row]:
                if c.data_type == "f":
                    c.data_type = "s"
        ws.freeze_panes = "A2"
        for i, h in enumerate(head, 1):
            longest = max([len(str(h))] + [len(str(v)) for v in (row[i - 1] for row in ws.iter_rows(min_row=2, values_only=True)) if v is not None])
            ws.column_dimensions[get_column_letter(i)].width = min(max(10, longest + 2), 60)
            for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                for c in row:
                    if isinstance(c.value, datetime):
                        c.number_format = "yyyy-mm-dd hh:mm"
                    elif hasattr(c.value, "isoformat"):
                        c.number_format = "yyyy-mm-dd"
        sheets.append(title)

    people = list(_people())
    addr = lambda p, i: p.addresses[i] if len(p.addresses or []) > i else {}
    rows = []
    for p in people:
        a1, a2 = addr(p, 0), addr(p, 1)
        rows.append([
            p.name, p.nickname, p.inbox or "", p.phone, "Yes" if p.texts else "",
            STATUS_WORDS.get(rules.status(p, today), ""), p.term_start, p.term_end, p.member_since,
            p.household_of.name if p.household_of else "",
            a1.get("line1", ""), a1.get("line2", ""), a1.get("city", ""), a1.get("state", ""), a1.get("zip", ""), a1.get("season", ""),
            a2.get("line1", ""), a2.get("line2", ""), a2.get("city", ""), a2.get("state", ""), a2.get("zip", ""), a2.get("season", ""),
            ", ".join(p.interests or []), p.system_note, _local(p.paid_on), p.approved_on,
            ", ".join(roles_now.get(p.pk, [])), p.removed_on, p.get_removed_reason_display() if p.removed_reason else "",
            p.removed_note,
        ])
    sheet("Members", ["Name", "Nickname", "Email", "Phone", "Can get texts", "Status", "Year started", "Year ends",
                      "Member since", "Household of",
                      "Address", "Address line 2", "City", "State", "ZIP", "Season",
                      "Second address", "Second address line 2", "Second city", "Second state", "Second ZIP", "Second season",
                      "Interests", "My system", "First paid", "Welcomed on", "Roles now",
                      "Off the roster on", "Why", "Note"], rows, first=True)

    sheet("Payments", ["Paid", "Name", "For", "Amount", "How", "Check number", "PayPal payment", "Recorded by", "Year ends after"],
          [[_local(x.paid_at), x.person.name, x.get_purpose_display(), float(x.amount), x.get_method_display(),
            x.check_number, x.paypal_capture_id, x.recorded_by.name if x.recorded_by else "", x.term_end_after]
           for x in Payment.objects.exclude(person__test_account=True).select_related("person", "recorded_by").order_by("paid_at")])

    sheet("Roles", ["Name", "Role", "Started", "Ended"],
          [[r.person.name, dict(Role.ROLES)[r.role], r.start, r.end]
           for r in Role.objects.exclude(role="admin").exclude(person__test_account=True).select_related("person").order_by("start", "person__name")])

    sheet("Check-ins", ["Day", "Name", "Kind", "Guest's email", "Checked in by"],
          [[c.day, c.person.name if c.person else c.guest_name, c.get_kind_display(), c.guest_email, c.by.name if c.by else ""]
           for c in CheckIn.objects.exclude(person__test_account=True).select_related("person", "by").order_by("day", "at")])

    sheet("Welcome calls", ["When", "Member", "Called by", "How it went", "Note"],
          [[_local(w.at), w.person.name, w.by.name if w.by else "", w.outcome, w.note]
           for w in WelcomeCall.objects.exclude(person__test_account=True).select_related("person", "by").order_by("at")])

    ws = wb.create_sheet("Read me", 0)
    for line in [
        f"The Arizona Audio/Video Club's member records, taken out on {timezone.localtime():%B %-d, %Y at %-I:%M %p} Arizona time.",
        "",
        "It holds members' private details (addresses, email addresses and phone numbers). Keep it safe, "
        "share it only with the officers, and delete copies you no longer need.",
        "",
        f"Sheets: {', '.join(sheets)}.",
        "Left out on purpose: sign-in records, fingerprint or face keys, club card codes, map points, and "
        "the notes members keep about one another, which are private to each member.",
        "Member portraits are pictures, kept with the app on the server, not in this file.",
    ]:
        ws.append([line])
    ws.column_dimensions["A"].width = 110
    ws["A1"].font = Font(bold=True)
    wb.active = 0

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), len(people)


# ---------- The website ----------

def takeout_dir():
    d = settings.MEDIA_ROOT / "takeout"
    d.mkdir(mode=0o750, parents=True, exist_ok=True)
    return d


def clear_old(max_age=3600):
    """A take-out file is for downloading right away; remove any older than an hour."""
    d = settings.MEDIA_ROOT / "takeout"
    if d.is_dir():
        for f in d.iterdir():
            if f.is_file() and time.time() - f.stat().st_mtime > max_age:
                f.unlink(missing_ok=True)


README = """The Arizona Audio/Video Club's website, taken out on {when} Arizona time.

This folder is the whole public website, laid out as it is served, so any web host can serve it as
it is: put everything at the top of the site (index.html is the home page). Pages link to each other
and to their files with addresses that start with "/", so they need to be at the top of a website,
not in a folder of one.

  index.html and the folders with an index.html   the pages (calendar, join, past events and so on)
  files/docs/        event reviews, and newsletters from before the app sent them (PDFs)
  files/covers/      a picture of each PDF's first page
  files/pictures/    the pictures that go with events
  newsletters/       the newsletters the app sent (PDFs)
  site.css, switch.js, assets/   the look of the pages, the logo and photos
  content.json       everything above as data, for building a new website with other software:
                     each event (its words, picture, and review), each review and each newsletter,
                     with the file that holds it

The pages and content.json hold no member's private details. The Steering Committee page names the
people who held club roles when this was made.
"""


def _content():
    reviews = [{"title": d.title, "day": d.day.isoformat(), "caption": d.caption, "file": f"files/docs/{d.file}",
                "cover": f"files/covers/{d.cover}" if d.cover else "", "event_id": d.event_id}
               for d in SiteDocument.objects.filter(kind="review").order_by("day")]
    issues = [{"month": f"{d.day:%Y-%m}", "file": f"files/docs/{d.file}", "cover": f"files/covers/{d.cover}" if d.cover else ""}
              for d in SiteDocument.objects.filter(kind="newsletter")]
    issues += [{"month": f"{n.month:%Y-%m}", "file": f"newsletters/{n.file}", "cover": f"files/covers/{n.cover}" if n.cover else ""}
               for n in Newsletter.objects.filter(sent_at__isnull=False)]
    events = []
    for e in SiteEvent.objects.order_by("day"):
        live = e.live or {}
        events.append({"id": e.pk, "kind": e.kind, "on_the_website": e.live is not None,
                       "day": live.get("day", e.day.isoformat()), "time": live.get("time", e.time),
                       "title": live.get("title", e.title), "place": live.get("place", e.place),
                       "summary": live.get("summary", e.summary), "body_html": live.get("body", e.body),
                       "picture": f"files/pictures/{live.get('picture', e.picture)}" if live.get("picture", e.picture) else "",
                       "picture_alt": live.get("picture_alt", e.picture_alt)})
    return {"club": "Arizona Audio/Video Club", "taken_out": timezone.localtime().isoformat(timespec="minutes"),
            "events": events, "reviews": reviews, "newsletters": sorted(issues, key=lambda x: x["month"])}


def website_zip():
    """Write the website's take-out ZIP into MEDIA_ROOT/takeout/ and return its path. PDFs and pictures
    are stored as they are (already compressed); pages are compressed."""
    clear_old()
    website.build()  # the pages as of today
    name = f"azavclub-website-{timezone.localdate():%Y-%m-%d}-{secrets.token_hex(6)}.zip"
    path = takeout_dir() / name
    tmp = path.with_suffix(".part")
    media, www = settings.MEDIA_ROOT, Path(settings.WWW_ROOT)

    def add(z, src, arc, compress=False):
        if src.is_file():
            z.write(src, arc, compress_type=zipfile.ZIP_DEFLATED if compress else zipfile.ZIP_STORED)

    with zipfile.ZipFile(tmp, "w") as z:
        z.writestr("README.txt", README.format(when=f"{timezone.localtime():%B %-d, %Y at %-I:%M %p}"),
                   compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("content.json", json.dumps(_content(), indent=1), compress_type=zipfile.ZIP_DEFLATED)
        site = media / "site"
        for f in sorted(site.rglob("index.html")):
            add(z, f, str(f.relative_to(site)), compress=True)
        for sub in ("docs", "covers", "pictures"):
            for f in sorted((media / "files" / sub).glob("*")):
                add(z, f, f"files/{sub}/{f.name}")
        for n in Newsletter.objects.filter(sent_at__isnull=False):
            add(z, media / "newsletters" / n.file, f"newsletters/{n.file}")
        for f in ("site.css", "switch.js"):
            add(z, www / f, f, compress=True)
        # The pictures the pages name: the logo, the home page's photo and the like.
        names = set()
        for f in site.rglob("index.html"):
            names |= set(re.findall(r"/assets/([\w.-]+)", f.read_text()))
        for n in sorted(names):
            add(z, www / "assets" / n, f"assets/{n}")
    os.chmod(tmp, 0o640)  # Nginx reads it through the folder's group
    os.replace(tmp, path)
    return path
