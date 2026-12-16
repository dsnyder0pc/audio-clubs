from django.db import migrations, models


class Migration(migrations.Migration):
    """D32: a member can keep a note on anyone from the Members tab, not only on members whose
    card they scanned. Every row so far came from a scan."""

    dependencies = [("club", "0020_welcome_d19")]

    operations = [
        migrations.AddField(model_name="met", name="scanned", field=models.BooleanField(default=True)),
    ]
