"""Expiry date of a temporary SIN (M-01-T05)."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0003_province_history"),
    ]

    operations = [
        migrations.AddField(
            model_name="worker",
            name="sin_expiry",
            field=models.DateField(blank=True, null=True, verbose_name="SIN expiry date"),
        ),
    ]
