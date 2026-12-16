# Every phone number written one way, 602-555-0123 (owner, 2026-12-16). Numbers that aren't a
# US number with an area code are left as they were. The spreadsheet's copy (sheet_row) changes
# too, so a later import doesn't mistake the new form for a change in the sheet.
import re

from django.db import migrations


def tidy(raw):
    """A copy of club.phones.tidy_or_keep as it was when this was written: migrations don't import app code."""
    text = re.sub(r"[​-‏‪-‮⁠-⁤﻿ ]", " ", str(raw or "")).strip()
    if not text or re.search(r"[^\d\s().+-]", text):
        return text
    d = re.sub(r"\D", "", text)
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    if len(d) != 10 or (text.startswith("+") and not text[1:].lstrip().startswith("1")):
        return text
    return f"{d[:3]}-{d[3:6]}-{d[6:]}"


def one_way(apps, schema_editor):
    Person = apps.get_model("club", "Person")
    for p in Person.objects.exclude(phone=""):
        fields = []
        if tidy(p.phone) != p.phone:
            p.phone = tidy(p.phone)
            fields.append("phone")
        row = p.sheet_row if isinstance(p.sheet_row, dict) else {}
        if row.get("phone") and tidy(row["phone"]) != row["phone"]:
            p.sheet_row = {**row, "phone": tidy(row["phone"])}
            fields.append("sheet_row")
        if fields:
            p.save(update_fields=fields)


class Migration(migrations.Migration):

    dependencies = [
        ("club", "0024_sharing_one_member_texts"),
    ]

    operations = [
        migrations.RunPython(one_way, migrations.RunPython.noop),
    ]
