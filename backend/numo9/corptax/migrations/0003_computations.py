"""G-08-T04: corporate tax computations and their versions; a confirmed version is immutable
(model guard + the trigger below)."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS

IMMUTABLE = """
CREATE OR REPLACE FUNCTION corptax_version_immutable() RETURNS trigger AS $$
BEGIN
    IF OLD.status = 'confirmed' THEN
        RAISE EXCEPTION 'corptax: confirmed computation version % is immutable', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER corptax_version_immutable
    BEFORE UPDATE OR DELETE ON corptax_taxcomputationversion
    FOR EACH ROW EXECUTE FUNCTION corptax_version_immutable();
"""
DROP = """
DROP TRIGGER IF EXISTS corptax_version_immutable ON corptax_taxcomputationversion;
DROP FUNCTION IF EXISTS corptax_version_immutable();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("corptax", "0002_tax_profile"),
        ("ledger", "0030_disposal_roles"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxComputation",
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
                ("tax_year", models.PositiveSmallIntegerField(verbose_name="tax year")),
                (
                    "year_start",
                    models.DateField(verbose_name="first day of the tax year"),
                ),
                ("year_end", models.DateField(verbose_name="last day of the tax year")),
                (
                    "loss_to_apply",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        help_text="Empty: the most that can be applied.",
                        max_digits=18,
                        null=True,
                        verbose_name="non-capital loss to apply",
                    ),
                ),
                (
                    "last_number",
                    models.PositiveIntegerField(default=0, verbose_name="last version number"),
                ),
                (
                    "stale_reason",
                    models.CharField(
                        blank=True, max_length=200, verbose_name="out of date because"
                    ),
                ),
                (
                    "marked_stale_at",
                    models.DateTimeField(
                        blank=True, null=True, verbose_name="marked out of date at"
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
                "verbose_name": "corporate tax computation",
                "verbose_name_plural": "corporate tax computations",
                "ordering": ("-tax_year",),
            },
        ),
        migrations.CreateModel(
            name="TaxComputationVersion",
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
                ("number", models.PositiveIntegerField(verbose_name="version")),
                (
                    "status",
                    models.CharField(
                        choices=[("draft", "Draft"), ("confirmed", "Confirmed")],
                        default="draft",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "inputs",
                    models.JSONField(default=dict, verbose_name="inputs snapshot"),
                ),
                ("steps", models.JSONField(default=dict, verbose_name="step results")),
                (
                    "net_income_for_tax",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="net income for tax",
                    ),
                ),
                (
                    "taxable_income",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="taxable income",
                    ),
                ),
                (
                    "federal_tax",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="federal tax",
                    ),
                ),
                (
                    "provincial_tax",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="provincial tax",
                    ),
                ),
                (
                    "total_tax",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="total tax",
                    ),
                ),
                (
                    "paid",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="instalments and credits paid",
                    ),
                ),
                (
                    "balance",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="balance owing (refund when negative)",
                    ),
                ),
                (
                    "loss_created",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="non-capital loss of the year",
                    ),
                ),
                (
                    "ledger_version",
                    models.CharField(max_length=200, verbose_name="ledger version"),
                ),
                (
                    "cca_feed_version",
                    models.PositiveIntegerField(default=0, verbose_name="CCA data version"),
                ),
                (
                    "confirmed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="confirmed at"),
                ),
                (
                    "provision_amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="provision posted (difference from the last confirmed)",
                    ),
                ),
                (
                    "computation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="versions",
                        to="corptax.taxcomputation",
                        verbose_name="computation",
                    ),
                ),
                (
                    "computed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="computed by",
                    ),
                ),
                (
                    "confirmed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="confirmed by",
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
                    "provision_journal",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.journalentry",
                        verbose_name="provision journal",
                    ),
                ),
            ],
            options={
                "verbose_name": "corporate tax computation version",
                "verbose_name_plural": "corporate tax computation versions",
                "ordering": ("-number",),
            },
        ),
        migrations.AddField(
            model_name="taxcomputation",
            name="confirmed_version",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="corptax.taxcomputationversion",
                verbose_name="confirmed version",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxcomputationversion",
            constraint=models.UniqueConstraint(
                fields=("computation", "number"), name="corptax_version_unique_number"
            ),
        ),
        migrations.AddConstraint(
            model_name="taxcomputationversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["draft", "confirmed"])),
                name="corptax_version_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxcomputationversion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "confirmed"), _negated=True),
                    ("confirmed_at__isnull", False),
                    _connector="OR",
                ),
                name="corptax_version_confirmed_has_time",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxcomputation",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("organisation", "tax_year"),
                name="corptax_computation_one_per_year",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxcomputation",
            constraint=models.CheckConstraint(
                condition=models.Q(("year_start__lte", models.F("year_end"))),
                name="corptax_computation_dates_ordered",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxcomputation",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("loss_to_apply__isnull", True),
                    ("loss_to_apply__gte", 0),
                    _connector="OR",
                ),
                name="corptax_computation_loss_not_negative",
            ),
        ),
        migrations.AddConstraint(
            model_name="taxcomputation",
            constraint=models.CheckConstraint(
                condition=models.Q(("tax_year__gte", 1900), ("tax_year__lte", 2999)),
                name="corptax_computation_tax_year_range",
            ),
        ),
        EnableOrgRLS("corptax_taxcomputation"),
        EnableOrgRLS("corptax_taxcomputationversion"),
        migrations.RunSQL(IMMUTABLE, DROP),
    ]
