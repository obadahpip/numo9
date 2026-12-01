"""Automatic loan postings (FN-03-T03): one row per posted, held or overdue loan posting, with its
idempotency key; forced row-level security."""

import uuid
from decimal import Decimal

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0009_reconciliation_settings"),
        ("finance", "0011_schedule_line_extra"),
        ("ledger", "0026_account_require_project"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="LoanPosting",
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
                            ("payment", "Payment"),
                            ("accrual", "Interest accrual"),
                            ("statement_interest", "Statement interest"),
                        ],
                        max_length=20,
                        verbose_name="kind",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("posted", "Posted"),
                            ("held", "Held"),
                            ("overdue", "Overdue"),
                        ],
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("scheduler", "Daily job"),
                            ("manual", "Posted by a person"),
                            ("bank_match", "Bank match"),
                            ("statement", "Lender statement"),
                        ],
                        default="manual",
                        max_length=12,
                        verbose_name="posted by",
                    ),
                ),
                (
                    "idempotency_key",
                    models.CharField(max_length=160, verbose_name="idempotency key"),
                ),
                (
                    "n",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="payment number"
                    ),
                ),
                ("date", models.DateField(verbose_name="date")),
                (
                    "payment",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="amount",
                    ),
                ),
                (
                    "principal",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="principal",
                    ),
                ),
                (
                    "interest",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="interest",
                    ),
                ),
                (
                    "extra",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="extra principal",
                    ),
                ),
                (
                    "fee",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="fee",
                    ),
                ),
                (
                    "variance",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("0.00"),
                        max_digits=18,
                        verbose_name="variance",
                    ),
                ),
                (
                    "hold_code",
                    models.CharField(blank=True, max_length=60, verbose_name="reason code"),
                ),
                (
                    "hold_message",
                    models.CharField(blank=True, max_length=500, verbose_name="reason"),
                ),
                (
                    "notified_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="notified at"),
                ),
                (
                    "period_end",
                    models.DateField(blank=True, null=True, verbose_name="period end"),
                ),
                (
                    "reverse_on",
                    models.DateField(blank=True, null=True, verbose_name="reversed on"),
                ),
                (
                    "calculated_interest",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=18,
                        null=True,
                        verbose_name="calculated interest",
                    ),
                ),
                (
                    "period_start",
                    models.DateField(blank=True, null=True, verbose_name="period start"),
                ),
                (
                    "bank_transaction",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="banking.banktransaction",
                        verbose_name="bank transaction",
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
                    "entry",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.journalentry",
                        verbose_name="journal entry",
                    ),
                ),
                (
                    "loan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="postings",
                        to="finance.loan",
                        verbose_name="loan",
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
                    "statement_line",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="banking.statementline",
                        verbose_name="statement line",
                    ),
                ),
                (
                    "variance_account",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.account",
                        verbose_name="variance account",
                    ),
                ),
                (
                    "version",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="postings",
                        to="finance.loanscheduleversion",
                        verbose_name="schedule version",
                    ),
                ),
            ],
            options={
                "verbose_name": "loan posting",
                "verbose_name_plural": "loan postings",
                "ordering": ("loan", "-date", "-pk"),
                "indexes": [
                    models.Index(
                        fields=["loan", "kind", "status"],
                        name="finance_posting_loan_idx",
                    ),
                    models.Index(
                        fields=["organisation", "status", "date"],
                        name="finance_posting_status_idx",
                    ),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("organisation", "idempotency_key"),
                        name="finance_posting_key_unique",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True), ("kind", "payment")),
                        fields=("loan", "n"),
                        name="finance_posting_one_per_payment",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("kind__in", ["payment", "accrual", "statement_interest"])
                        ),
                        name="finance_posting_kind_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["posted", "held", "overdue"])),
                        name="finance_posting_status_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "source__in",
                                ["scheduler", "manual", "bank_match", "statement"],
                            )
                        ),
                        name="finance_posting_source_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("entry__isnull", False), ("status", "posted")),
                            models.Q(
                                models.Q(("status", "posted"), _negated=True),
                                ("entry__isnull", True),
                            ),
                            _connector="OR",
                        ),
                        name="finance_posting_entry_when_posted",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind", "payment"), _negated=True),
                            ("n__isnull", False),
                            _connector="OR",
                        ),
                        name="finance_posting_payment_has_n",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("idempotency_key", ""), _negated=True),
                        name="finance_posting_key_required",
                    ),
                ],
            },
        ),
        EnableOrgRLS("finance_loanposting"),
    ]
