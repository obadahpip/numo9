"""Tax payments (G-09-T08): one payment of an obligation — route, provider reference, status,
idempotency key (unique), journal, receipt; one in-flight payment per obligation (partial unique
index); forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0009_reconciliation_settings"),
        ("files", "0002_inbound_address"),
        ("ledger", "0031_gifi_schedule_sign"),
        ("taxpayments", "0002_provincial_payroll_tax"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="TaxPayment",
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
                    "amount",
                    models.DecimalField(decimal_places=2, max_digits=18, verbose_name="amount"),
                ),
                (
                    "currency",
                    models.CharField(default="CAD", max_length=3, verbose_name="currency"),
                ),
                (
                    "route",
                    models.CharField(
                        choices=[
                            ("provider", "Payment provider"),
                            ("bank_file", "Bank bill-payment file"),
                            ("assisted", "Paid on the CRA or Revenu Québec site"),
                        ],
                        max_length=10,
                        verbose_name="route",
                    ),
                ),
                (
                    "provider_key",
                    models.CharField(blank=True, max_length=40, verbose_name="provider"),
                ),
                (
                    "provider_ref",
                    models.CharField(blank=True, max_length=120, verbose_name="provider reference"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("scheduled", "Scheduled"),
                            ("awaiting_approval", "Awaiting approval"),
                            ("initiated", "Initiated"),
                            ("submitted", "Submitted"),
                            ("confirmed", "Confirmed"),
                            ("failed", "Failed"),
                            ("cancelled", "Cancelled"),
                            ("needs_review", "Needs review"),
                        ],
                        default="initiated",
                        max_length=20,
                        verbose_name="status",
                    ),
                ),
                (
                    "scheduled_for",
                    models.DateField(blank=True, null=True, verbose_name="scheduled for"),
                ),
                (
                    "idempotency_key",
                    models.CharField(max_length=200, unique=True, verbose_name="idempotency key"),
                ),
                (
                    "attempt_no",
                    models.PositiveSmallIntegerField(default=1, verbose_name="attempt"),
                ),
                (
                    "confirmation_no",
                    models.CharField(blank=True, max_length=60, verbose_name="confirmation number"),
                ),
                (
                    "failure_reason",
                    models.CharField(blank=True, max_length=300, verbose_name="failure reason"),
                ),
                (
                    "payment_date",
                    models.DateField(blank=True, null=True, verbose_name="payment date"),
                ),
                (
                    "approved_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="approved at"),
                ),
                (
                    "submitted_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="submitted at"),
                ),
                (
                    "confirmed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="confirmed at"),
                ),
                (
                    "details",
                    models.JSONField(blank=True, default=dict, verbose_name="details"),
                ),
                (
                    "approved_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="approved by",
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
                    "initiated_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="initiated by",
                    ),
                ),
                (
                    "journal",
                    models.OneToOneField(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.journalentry",
                        verbose_name="journal",
                    ),
                ),
                (
                    "obligation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="payments",
                        to="taxpayments.taxobligation",
                        verbose_name="obligation",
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
                    "receipt",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="files.document",
                        verbose_name="receipt",
                    ),
                ),
                (
                    "source_account",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="banking.bankaccount",
                        verbose_name="paid from",
                    ),
                ),
            ],
            options={
                "verbose_name": "tax payment",
                "verbose_name_plural": "tax payments",
                "ordering": ("-created_at", "-id"),
                "indexes": [
                    models.Index(
                        fields=["provider_key", "provider_ref"],
                        name="taxpay_payment_ref_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(
                            ("deleted_at__isnull", True),
                            (
                                "status__in",
                                (
                                    "scheduled",
                                    "awaiting_approval",
                                    "initiated",
                                    "submitted",
                                    "needs_review",
                                ),
                            ),
                        ),
                        fields=("obligation",),
                        name="taxpay_one_in_flight_per_obligation",
                        violation_error_code="taxpayments.payment.in_flight",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount__gt", 0)),
                        name="taxpay_payment_amount_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("route__in", ["provider", "bank_file", "assisted"])),
                        name="taxpay_payment_route_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                [
                                    "scheduled",
                                    "awaiting_approval",
                                    "initiated",
                                    "submitted",
                                    "confirmed",
                                    "failed",
                                    "cancelled",
                                    "needs_review",
                                ],
                            )
                        ),
                        name="taxpay_payment_status_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "confirmed"), _negated=True),
                            models.Q(("confirmation_no", ""), _negated=True),
                            _connector="OR",
                        ),
                        name="taxpay_payment_confirmed_has_number",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxpayments_taxpayment"),
    ]
