"""Movement-class thresholds of the inventory analytics (H-10-T05) on ``AnalyticsSettings``: dead
days (180), slow cover days (180), fast cover days (30), the default window (90) and the
stock-out default (off); check: 1 … 3650 days, Fast below Slow, window 30 / 90 / 180 / 365. Every
column has a database default, so existing rows keep working."""

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0027_stock_daily_snapshot"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="analyticssettings",
            name="dead_days",
            field=models.PositiveIntegerField(
                db_default=180, default=180, verbose_name="dead: days without a sale"
            ),
        ),
        migrations.AddField(
            model_name="analyticssettings",
            name="exclude_stockouts",
            field=models.BooleanField(
                db_default=False,
                default=False,
                verbose_name="exclude stock-out days by default",
            ),
        ),
        migrations.AddField(
            model_name="analyticssettings",
            name="fast_cover_days",
            field=models.PositiveIntegerField(
                db_default=30, default=30, verbose_name="fast: cover at most (days)"
            ),
        ),
        migrations.AddField(
            model_name="analyticssettings",
            name="slow_cover_days",
            field=models.PositiveIntegerField(
                db_default=180, default=180, verbose_name="slow: cover above (days)"
            ),
        ),
        migrations.AddField(
            model_name="analyticssettings",
            name="window",
            field=models.PositiveSmallIntegerField(
                db_default=90, default=90, verbose_name="default analysis window (days)"
            ),
        ),
        migrations.AddConstraint(
            model_name="analyticssettings",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("dead_days__gte", 1),
                    ("dead_days__lte", 3650),
                    ("fast_cover_days__gte", 1),
                    ("fast_cover_days__lt", models.F("slow_cover_days")),
                    ("slow_cover_days__lte", 3650),
                    ("window__in", (30, 90, 180, 365)),
                ),
                name="inventory_analyticssettings_movement_valid",
            ),
        ),
    ]
