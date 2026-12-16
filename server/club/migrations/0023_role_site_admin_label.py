# The admin role is shown as "Site admin" (owner, 2026-12-15). Only the label changes.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("club", "0022_person_test_account"),
    ]

    operations = [
        migrations.AlterField(
            model_name="role",
            name="role",
            field=models.CharField(
                choices=[
                    ("admin", "Site admin"),
                    ("president", "President"),
                    ("vice_president", "Vice President"),
                    ("treasurer", "Treasurer"),
                    ("secretary", "Secretary"),
                    ("sc_member", "Steering Committee member"),
                    ("webmaster", "Webmaster"),
                    ("editor", "Newsletter editor"),
                    ("greeter", "Greeter"),
                    ("welcome_caller", "Welcome caller"),
                ],
                max_length=20,
            ),
        ),
    ]
