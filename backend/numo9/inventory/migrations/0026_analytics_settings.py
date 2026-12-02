"""ABC thresholds of the inventory analytics (H-09-T07): ``AnalyticsSettings``, one live row per
organisation (A 80 % / B 15 % by default, A > 0, B ≥ 0, A + B < 100), forced RLS."""

import uuid
from decimal import Decimal

import django.db.models.deletion
import django.db.models.expressions
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0025_sales_fact_state"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AnalyticsSettings",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                (
                    "abc_a",
                    models.DecimalField(
                        db_default=Decimal("80"),
                        decimal_places=2,
                        default=Decimal("80"),
                        max_digits=5,
                        verbose_name="class A: share of revenue (%)",
                    ),
                ),
                (
                    "abc_b",
                    models.DecimalField(
                        db_default=Decimal("15"),
                        decimal_places=2,
                        default=Decimal("15"),
                        max_digits=5,
                        verbose_name="class B: next share of revenue (%)",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
            ],
            options={
                "verbose_name": "analytics settings",
                "verbose_name_plural": "analytics settings",
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("organisation",),
                        name="inventory_analyticssettings_one_per_org",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("abc_a__gt", 0),
                            ("abc_b__gte", 0),
                            (
                                "abc_a__lt",
                                django.db.models.expressions.CombinedExpression(
                                    models.Value(Decimal("100")), "-", models.F("abc_b")
                                ),
                            ),
                        ),
                        name="inventory_analyticssettings_abc_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("inventory_analyticssettings"),
    ]
