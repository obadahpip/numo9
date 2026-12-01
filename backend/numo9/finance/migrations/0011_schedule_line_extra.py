"""The extra payment of a schedule line (FN-02-T14: the schedule shows it as a chip)."""

from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0010_schedule_events"),
    ]

    operations = [
        migrations.AddField(
            model_name="loanscheduleline",
            name="extra",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="extra payment",
            ),
        ),
    ]
