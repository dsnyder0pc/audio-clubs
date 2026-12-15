"""D19: a new member's 12 months start the day they paid, not at the welcome call, and the A6
switch is gone. Anyone still waiting for a welcome gets the term their payment bought."""
from django.db import migrations
from django.utils import timezone


def add_year(d):
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # Feb 29
        return d.replace(year=d.year + 1, day=28)


def forwards(apps, schema_editor):
    Person = apps.get_model("club", "Person")
    for p in Person.objects.filter(awaiting_welcome=True, term_end__isnull=True, household_of__isnull=True):
        d = timezone.localtime(p.paid_on).date() if p.paid_on else timezone.localdate()
        p.term_start, p.term_end = d, add_year(d)
        p.save(update_fields=["term_start", "term_end"])
    apps.get_model("club", "Setting").objects.filter(key="a6").delete()


class Migration(migrations.Migration):
    dependencies = [("club", "0019_handoff")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
