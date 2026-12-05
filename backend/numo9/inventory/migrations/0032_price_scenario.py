"""Price scenarios (H-12-T05): ``PriceScenario`` (name, status draft / applied / discarded, baseline
period, price list and currency, cached totals, where and when it was applied; audited) and
``PriceScenarioLine`` (item, current price, change type and value, elasticity, rounding rule,
expected units, baseline and projected figures, warnings; one per item); forced RLS."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0031_margin_default_formulas"),
        ("items", "0011_item_tracking_mode"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PriceScenario",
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
                ("name", models.CharField(max_length=120, verbose_name="name")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("applied", "Applied"),
                            ("discarded", "Discarded"),
                        ],
                        default="draft",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("manual", "Created by hand"),
                            ("markdown", "Markdown from Movement & cover"),
                        ],
                        default="manual",
                        max_length=10,
                        verbose_name="created from",
                    ),
                ),
                ("baseline_from", models.DateField(verbose_name="baseline from")),
                ("baseline_to", models.DateField(verbose_name="baseline to")),
                (
                    "currency",
                    models.CharField(default="CAD", max_length=3, verbose_name="currency"),
                ),
                ("notes", models.TextField(blank=True, verbose_name="notes")),
                (
                    "projected_on",
                    models.DateField(blank=True, null=True, verbose_name="projected on"),
                ),
                (
                    "totals",
                    models.JSONField(blank=True, default=dict, verbose_name="projected totals"),
                ),
                (
                    "applied_from",
                    models.DateField(blank=True, null=True, verbose_name="applied from"),
                ),
                (
                    "applied_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="applied at"),
                ),
                (
                    "applied_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="applied by",
                    ),
                ),
                (
                    "applied_price_list",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="items.pricelist",
                        verbose_name="applied to price list",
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
                (
                    "price_list",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="items.pricelist",
                        verbose_name="price list",
                    ),
                ),
            ],
            options={
                "verbose_name": "price scenario",
                "verbose_name_plural": "price scenarios",
                "ordering": ("-created_at",),
            },
        ),
        migrations.CreateModel(
            name="PriceScenarioLine",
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
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "current_price",
                    models.DecimalField(
                        decimal_places=4,
                        max_digits=18,
                        null=True,
                        verbose_name="current price",
                    ),
                ),
                (
                    "change_type",
                    models.CharField(
                        choices=[
                            ("pct", "Change by %"),
                            ("amount", "Change by amount"),
                            ("target_margin", "Target margin %"),
                            ("target_price", "Target price"),
                        ],
                        default="pct",
                        max_length=14,
                        verbose_name="change type",
                    ),
                ),
                (
                    "change_value",
                    models.DecimalField(
                        decimal_places=4,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="change value",
                    ),
                ),
                (
                    "elasticity",
                    models.DecimalField(
                        decimal_places=4,
                        default=Decimal("0"),
                        max_digits=9,
                        verbose_name="elasticity",
                    ),
                ),
                (
                    "rounding",
                    models.CharField(
                        choices=[
                            ("none", "To the cent"),
                            ("99", "End in .99"),
                            ("95", "End in .95"),
                            ("05", "To the nickel (.05)"),
                            ("whole", "Whole dollar"),
                        ],
                        default="none",
                        max_length=5,
                        verbose_name="rounding",
                    ),
                ),
                (
                    "expected_units",
                    models.DecimalField(
                        blank=True,
                        decimal_places=6,
                        max_digits=18,
                        null=True,
                        verbose_name="expected units",
                    ),
                ),
                (
                    "baseline_units",
                    models.DecimalField(
                        decimal_places=6,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="baseline units",
                    ),
                ),
                (
                    "baseline_revenue",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="baseline revenue",
                    ),
                ),
                (
                    "baseline_cogs",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="baseline COGS",
                    ),
                ),
                (
                    "baseline_variable_costs",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="baseline variable costs",
                    ),
                ),
                (
                    "baseline_cm",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="baseline contribution margin",
                    ),
                ),
                (
                    "unit_cost",
                    models.DecimalField(
                        blank=True,
                        decimal_places=6,
                        max_digits=18,
                        null=True,
                        verbose_name="landed unit cost",
                    ),
                ),
                (
                    "projected_price",
                    models.DecimalField(
                        decimal_places=4,
                        max_digits=18,
                        null=True,
                        verbose_name="projected price",
                    ),
                ),
                (
                    "projected_units",
                    models.DecimalField(
                        decimal_places=6,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="projected units",
                    ),
                ),
                (
                    "projected_revenue",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="projected revenue",
                    ),
                ),
                (
                    "projected_cogs",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="projected COGS",
                    ),
                ),
                (
                    "projected_variable_costs",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="projected variable costs",
                    ),
                ),
                (
                    "projected_cm",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0"),
                        max_digits=18,
                        verbose_name="projected contribution margin",
                    ),
                ),
                (
                    "warnings",
                    models.JSONField(blank=True, default=list, verbose_name="warnings"),
                ),
                (
                    "item",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="items.item",
                        verbose_name="item",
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
                (
                    "scenario",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lines",
                        to="inventory.pricescenario",
                        verbose_name="scenario",
                    ),
                ),
            ],
            options={
                "verbose_name": "price scenario line",
                "verbose_name_plural": "price scenario lines",
                "ordering": ("scenario", "id"),
            },
        ),
        migrations.AddConstraint(
            model_name="pricescenario",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["draft", "applied", "discarded"])),
                name="inventory_scenario_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenario",
            constraint=models.CheckConstraint(
                condition=models.Q(("baseline_to__gte", models.F("baseline_from"))),
                name="inventory_scenario_baseline_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenario",
            constraint=models.CheckConstraint(
                condition=models.Q(("name", ""), _negated=True),
                name="inventory_scenario_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenario",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "applied"), _negated=True),
                    models.Q(
                        ("applied_from__isnull", False),
                        ("applied_price_list__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="inventory_scenario_applied_target",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenarioline",
            constraint=models.UniqueConstraint(
                fields=("scenario", "item"), name="inventory_scenarioline_once"
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenarioline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "change_type__in",
                        ["pct", "amount", "target_margin", "target_price"],
                    )
                ),
                name="inventory_scenarioline_change_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenarioline",
            constraint=models.CheckConstraint(
                condition=models.Q(("rounding__in", ["none", "99", "95", "05", "whole"])),
                name="inventory_scenarioline_rounding_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenarioline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("elasticity__gte", Decimal("-50")),
                    ("elasticity__lte", Decimal("50")),
                ),
                name="inventory_scenarioline_elasticity_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenarioline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("expected_units__isnull", True),
                    ("expected_units__gte", 0),
                    _connector="OR",
                ),
                name="inventory_scenarioline_expected_units",
            ),
        ),
        migrations.AddConstraint(
            model_name="pricescenarioline",
            constraint=models.CheckConstraint(
                condition=models.Q(("projected_units__gte", 0)),
                name="inventory_scenarioline_units_floored",
            ),
        ),
        EnableOrgRLS("inventory_pricescenario"),
        EnableOrgRLS("inventory_pricescenarioline"),
    ]
