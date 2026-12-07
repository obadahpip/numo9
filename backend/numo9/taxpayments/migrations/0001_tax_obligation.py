"""Tax obligations (G-09-T03): the read model of tax amounts owing per registration and period —
one per natural key per organisation; forced RLS."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("orgsettings", "0019_documents_show_currency_code"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxObligation",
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
                    "kind",
                    models.CharField(
                        choices=[
                            ("gst_hst", "GST/HST"),
                            ("qst", "QST"),
                            ("payroll_remittance", "Payroll source deductions"),
                            ("corp_instalment", "Corporate tax instalment"),
                            ("corp_balance", "Corporate tax balance due"),
                            ("prov_payroll", "Provincial payroll tax"),
                        ],
                        max_length=20,
                        verbose_name="type",
                    ),
                ),
                (
                    "agency",
                    models.CharField(
                        choices=[
                            ("cra", "Canada Revenue Agency"),
                            ("rq", "Revenu Québec"),
                        ],
                        max_length=3,
                        verbose_name="agency",
                    ),
                ),
                (
                    "program_account",
                    models.CharField(blank=True, max_length=20, verbose_name="program account"),
                ),
                ("label", models.CharField(max_length=200, verbose_name="label")),
                (
                    "period_start",
                    models.DateField(blank=True, null=True, verbose_name="period start"),
                ),
                (
                    "period_end",
                    models.DateField(blank=True, null=True, verbose_name="period end"),
                ),
                ("due_date", models.DateField(verbose_name="due date")),
                (
                    "amount_due",
                    models.DecimalField(decimal_places=2, max_digits=18, verbose_name="amount due"),
                ),
                (
                    "paid_elsewhere",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="paid outside tax payments",
                    ),
                ),
                (
                    "amount_paid",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="paid through tax payments",
                    ),
                ),
                (
                    "balance",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="balance",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("owing", "Owing"),
                            ("partly_paid", "Partly paid"),
                            ("paid", "Paid"),
                            ("refund_expected", "Refund expected"),
                            ("nothing_owing", "Nothing owing"),
                        ],
                        default="owing",
                        max_length=16,
                        verbose_name="status",
                    ),
                ),
                (
                    "return_filed",
                    models.BooleanField(default=True, verbose_name="return filed"),
                ),
                ("source_type", models.CharField(max_length=40, verbose_name="source")),
                (
                    "source_ref",
                    models.CharField(blank=True, max_length=60, verbose_name="source reference"),
                ),
                (
                    "natural_key",
                    models.CharField(max_length=120, verbose_name="natural key"),
                ),
                (
                    "details",
                    models.JSONField(blank=True, default=dict, verbose_name="details"),
                ),
                (
                    "refreshed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="refreshed at"),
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
                    "registration",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="tax_obligations",
                        to="orgsettings.taxregistration",
                        verbose_name="registration",
                    ),
                ),
            ],
            options={
                "verbose_name": "tax obligation",
                "verbose_name_plural": "tax obligations",
                "ordering": ("due_date", "kind", "id"),
                "indexes": [
                    models.Index(
                        fields=["organisation", "status", "due_date"],
                        name="taxpay_obl_due_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("organisation", "natural_key"),
                        name="taxpay_obligation_natural_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "gst_hst",
                                    "qst",
                                    "payroll_remittance",
                                    "corp_instalment",
                                    "corp_balance",
                                    "prov_payroll",
                                ],
                            )
                        ),
                        name="taxpay_obl_kind_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("agency__in", ["cra", "rq"])),
                        name="taxpay_obl_agency_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                [
                                    "owing",
                                    "partly_paid",
                                    "paid",
                                    "refund_expected",
                                    "nothing_owing",
                                ],
                            )
                        ),
                        name="taxpay_obl_status_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount_paid__gte", 0), ("paid_elsewhere__gte", 0)),
                        name="taxpay_obl_paid_positive",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxpayments_taxobligation"),
    ]
