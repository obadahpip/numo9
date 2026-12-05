"""Variable cost rules of the margin view (H-12-T02): ``VariableCostRule`` — scope item / category /
organisation, type amount per unit / % of revenue / % of cost, kind, optional expense account,
effective dates; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0029_eoq_default_formulas"),
        ("items", "0011_item_tracking_mode"),
        ("ledger", "0030_disposal_roles"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="VariableCostRule",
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
                    "scope",
                    models.CharField(
                        choices=[
                            ("item", "Item"),
                            ("category", "Category"),
                            ("organisation", "Organisation"),
                        ],
                        max_length=12,
                        verbose_name="scope",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("freight_out", "Freight-out"),
                            ("commission", "Commissions"),
                            ("payment_processing", "Payment processing"),
                            ("packaging", "Packaging"),
                            ("other", "Other variable cost"),
                        ],
                        max_length=20,
                        verbose_name="kind",
                    ),
                ),
                (
                    "name",
                    models.CharField(blank=True, max_length=80, verbose_name="name"),
                ),
                (
                    "basis",
                    models.CharField(
                        choices=[
                            ("amount", "Amount per unit"),
                            ("pct_revenue", "% of revenue"),
                            ("pct_cost", "% of cost"),
                        ],
                        max_length=12,
                        verbose_name="type",
                    ),
                ),
                (
                    "value",
                    models.DecimalField(decimal_places=4, max_digits=18, verbose_name="value"),
                ),
                ("effective_from", models.DateField(verbose_name="effective from")),
                (
                    "effective_to",
                    models.DateField(blank=True, null=True, verbose_name="effective to"),
                ),
                (
                    "account",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.account",
                        verbose_name="expense account",
                    ),
                ),
                (
                    "category",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="+",
                        to="items.itemcategory",
                        verbose_name="category",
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
                    "item",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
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
            ],
            options={
                "verbose_name": "variable cost rule",
                "verbose_name_plural": "variable cost rules",
                "ordering": ("kind", "scope", "effective_from"),
                "indexes": [
                    models.Index(
                        fields=["organisation", "kind"],
                        name="inventory_varcost_org_kind",
                    )
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("scope__in", ["item", "category", "organisation"])),
                        name="inventory_varcost_scope_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "freight_out",
                                    "commission",
                                    "payment_processing",
                                    "packaging",
                                    "other",
                                ],
                            )
                        ),
                        name="inventory_varcost_kind_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("basis__in", ["amount", "pct_revenue", "pct_cost"])),
                        name="inventory_varcost_basis_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("category__isnull", True),
                                ("item__isnull", False),
                                ("scope", "item"),
                            ),
                            models.Q(
                                ("category__isnull", False),
                                ("item__isnull", True),
                                ("scope", "category"),
                            ),
                            models.Q(
                                ("category__isnull", True),
                                ("item__isnull", True),
                                ("scope", "organisation"),
                            ),
                            _connector="OR",
                        ),
                        name="inventory_varcost_scope_target",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("value__gte", 0),
                            models.Q(
                                ("basis", "amount"),
                                ("value__lte", 100),
                                _connector="OR",
                            ),
                        ),
                        name="inventory_varcost_value_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("effective_to__isnull", True),
                            ("effective_to__gte", models.F("effective_from")),
                            _connector="OR",
                        ),
                        name="inventory_varcost_range_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("inventory_variablecostrule"),
    ]
