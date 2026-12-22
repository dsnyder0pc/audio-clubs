from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("club", "0030_handoff_no_treasurer_reminders"),
    ]

    operations = [
        migrations.AddField(
            model_name="checkout",
            name="capture_started",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
