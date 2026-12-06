"""Remittance payments (N-07-T09 / T10): G-09 or manually recorded payments with their payment
journal; one per confirmation per remittance, idempotency key unique; forced RLS."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0009_reconciliation_settings"),
        ("ledger", "0031_gifi_schedule_sign"),
        ("remittances", "0005_remittance_reminder"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="RemittancePayment",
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
                    "method",
                    models.CharField(
                        choices=[
                            ("g09", "Paid from Numo9 (tax payments)"),
                            ("manual", "Recorded manually"),
                        ],
                        max_length=8,
                        verbose_name="method",
                    ),
                ),
                (
                    "confirmation",
                    models.CharField(max_length=100, verbose_name="confirmation or reference"),
                ),
                (
                    "amount",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="amount",
                    ),
                ),
                ("paid_on", models.DateField(verbose_name="payment date")),
                (
                    "allocation",
                    models.JSONField(
                        blank=True,
                        default=dict,
                        verbose_name="split over the liabilities",
                    ),
                ),
                (
                    "idempotency_key",
                    models.CharField(blank=True, max_length=120, verbose_name="idempotency key"),
                ),
                (
                    "bank_account",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="remittance_payments",
                        to="banking.bankaccount",
                        verbose_name="paid from",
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
                    "journal",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="remittance_payment",
                        to="ledger.journalentry",
                        verbose_name="payment journal",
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
                    "remittance",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="payments",
                        to="remittances.remittance",
                        verbose_name="remittance",
                    ),
                ),
            ],
            options={
                "verbose_name": "remittance payment",
                "verbose_name_plural": "remittance payments",
                "ordering": ("remittance", "paid_on", "id"),
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("remittance", "confirmation"),
                        name="remittances_payment_once_per_confirmation",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("idempotency_key", ""), _negated=True),
                        fields=("organisation", "idempotency_key"),
                        name="remittances_payment_key_unique",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("method__in", ["g09", "manual"])),
                        name="remittances_payment_method_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount__gt", 0)),
                        name="remittances_payment_amount_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("confirmation", ""), _negated=True),
                        name="remittances_payment_confirmation",
                    ),
                ],
            },
        ),
        EnableOrgRLS("remittances_remittancepayment"),
    ]
