"""Minimum contribution margin of the price guard rails (H-12-T07) on ``AnalyticsSettings``:
``min_margin_pct`` (0 % by default, database default so existing rows keep working); check:
−100 < value < 100."""

from decimal import Decimal

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0034_price_scenario"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="analyticssettings",
            name="min_margin_pct",
            field=models.DecimalField(
                db_default=Decimal("0"),
                decimal_places=2,
                default=Decimal("0"),
                max_digits=5,
                verbose_name="minimum contribution margin for prices (%)",
            ),
        ),
        migrations.AddConstraint(
            model_name="analyticssettings",
            constraint=models.CheckConstraint(
                condition=models.Q(("min_margin_pct__gt", -100), ("min_margin_pct__lt", 100)),
                name="inventory_analyticssettings_min_margin_valid",
            ),
        ),
    ]
