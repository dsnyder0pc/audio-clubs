from django.db import migrations, models


def mark_app_joins(apps, schema_editor):
    """On the test site, someone who joined through the app paid with PayPal's sandbox or Pretend
    PayPal, so no real money moved: a test account. Members loaded from the spreadsheet, and
    household members, are left for the owner to sort with `manage.py test_accounts`."""
    Person = apps.get_model("club", "Person")
    for p in Person.objects.filter(sheet_row={}, household_of__isnull=True,
                                   payments__purpose="join", payments__method__in=["paypal", "pretend"]).distinct():
        p.test_account = True
        p.save(update_fields=["test_account"])


class Migration(migrations.Migration):
    dependencies = [("club", "0021_met_scanned")]
    operations = [
        migrations.AddField(model_name="person", name="test_account",
                            field=models.BooleanField(blank=True, default=None, null=True)),
        migrations.RunPython(mark_app_joins, migrations.RunPython.noop),
    ]
