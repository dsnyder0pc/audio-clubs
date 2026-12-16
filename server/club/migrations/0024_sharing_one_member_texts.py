# Sharing with one member (DESIGN.md D33), "can get texts", and days and times shared by picking
# them (D34). Days and times picked while the old "usually free" switch was off were never shared,
# so they're cleared rather than suddenly shown. "Usually busy" and the switch go.

from django.db import migrations, models


def tidy_sharing(apps, schema_editor):
    Person = apps.get_model("club", "Person")
    for p in Person.objects.all():
        s = p.sharing if isinstance(p.sharing, dict) else {}
        new = {"email": s.get("email") is True, "phone": s.get("phone") is True,
               "days": s.get("days") or [] if s.get("avail") is True else [],
               "times": s.get("times") or [] if s.get("avail") is True else []}
        if s and new != s:
            p.sharing = new
            p.save(update_fields=["sharing"])


class Migration(migrations.Migration):

    dependencies = [
        ("club", "0023_role_site_admin_label"),
    ]

    operations = [
        migrations.AddField(model_name="person", name="texts", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="met", name="share_email", field=models.BooleanField(default=False)),
        migrations.AddField(model_name="met", name="share_phone", field=models.BooleanField(default=False)),
        migrations.RunPython(tidy_sharing, migrations.RunPython.noop),
    ]
