"""Proposed adjustments and their lines (K-10-T02), with organisation row-level security."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("ledger", "0030_disposal_roles"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProposedAdjustment",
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
                ("number", models.PositiveIntegerField(verbose_name="number")),
                ("date", models.DateField(verbose_name="date")),
                (
                    "description",
                    models.CharField(blank=True, max_length=500, verbose_name="description"),
                ),
                (
                    "book",
                    models.CharField(
                        choices=[
                            ("both", "Both books"),
                            ("accounting", "Accounting book"),
                            ("tax", "Tax book"),
                        ],
                        default="both",
                        max_length=16,
                        verbose_name="book",
                    ),
                ),
                (
                    "journal_type",
                    models.CharField(
                        choices=[
                            ("adjusting", "Adjusting"),
                            ("reclass", "Reclass"),
                            ("tax_adjustment", "Tax adjustment"),
                        ],
                        default="adjusting",
                        max_length=20,
                        verbose_name="journal type",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("posted", "Posted"),
                            ("discarded", "Discarded"),
                        ],
                        default="draft",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "posted_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="posted at"),
                ),
                (
                    "discarded_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="discarded at"),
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
                    "journal",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.journalentry",
                        verbose_name="journal",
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
                "verbose_name": "proposed adjustment",
                "verbose_name_plural": "proposed adjustments",
                "ordering": ("number",),
            },
        ),
        migrations.CreateModel(
            name="ProposedAdjustmentLine",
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
                ("line_no", models.PositiveSmallIntegerField(verbose_name="line")),
                (
                    "debit",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="debit",
                    ),
                ),
                (
                    "credit",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="credit",
                    ),
                ),
                (
                    "description",
                    models.CharField(blank=True, max_length=500, verbose_name="line note"),
                ),
                (
                    "account",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.account",
                        verbose_name="account",
                    ),
                ),
                (
                    "adjustment",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lines",
                        to="adjustments.proposedadjustment",
                        verbose_name="adjustment",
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
                    "tax_category",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.taxadjustmentcategory",
                        verbose_name="tax adjustment category",
                    ),
                ),
            ],
            options={
                "verbose_name": "proposed adjustment line",
                "verbose_name_plural": "proposed adjustment lines",
                "ordering": ("adjustment", "line_no"),
            },
        ),
        migrations.AddConstraint(
            model_name="proposedadjustment",
            constraint=models.UniqueConstraint(
                fields=("organisation", "number"),
                name="adjustments_number_unique_per_org",
            ),
        ),
        migrations.AddConstraint(
            model_name="proposedadjustment",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["draft", "posted", "discarded"])),
                name="adjustments_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="proposedadjustment",
            constraint=models.CheckConstraint(
                condition=models.Q(("book__in", ["both", "accounting", "tax"])),
                name="adjustments_book_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="proposedadjustment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("journal_type__in", ["adjusting", "reclass", "tax_adjustment"])
                ),
                name="adjustments_journal_type_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="proposedadjustment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "posted"), _negated=True),
                    ("journal__isnull", False),
                    _connector="OR",
                ),
                name="adjustments_posted_has_journal",
            ),
        ),
        migrations.AddConstraint(
            model_name="proposedadjustmentline",
            constraint=models.UniqueConstraint(
                fields=("adjustment", "line_no"), name="adjustments_line_no_unique"
            ),
        ),
        migrations.AddConstraint(
            model_name="proposedadjustmentline",
            constraint=models.CheckConstraint(
                condition=models.Q(("credit__gte", 0), ("debit__gte", 0)),
                name="adjustments_line_amounts_not_negative",
            ),
        ),
        EnableOrgRLS("adjustments_proposedadjustment"),
        EnableOrgRLS("adjustments_proposedadjustmentline"),
    ]
