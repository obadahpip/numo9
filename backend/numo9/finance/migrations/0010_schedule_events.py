"""Recalculation events of loan schedules (FN-02-T10), with forced row-level security."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0009_partition_schedule_lines"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="LoanScheduleEvent",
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
                            ("rate_change", "Rate change"),
                            ("extra_payment", "Extra payment"),
                            ("payment_holiday", "Payment holiday"),
                            ("restructure", "Restructure"),
                        ],
                        max_length=20,
                        verbose_name="kind",
                    ),
                ),
                ("date", models.DateField(verbose_name="date")),
                (
                    "from_n",
                    models.PositiveSmallIntegerField(verbose_name="from payment"),
                ),
                (
                    "amount",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=18,
                        null=True,
                        verbose_name="amount",
                    ),
                ),
                (
                    "recurring",
                    models.BooleanField(default=False, verbose_name="recurring"),
                ),
                (
                    "until",
                    models.DateField(blank=True, null=True, verbose_name="until"),
                ),
                (
                    "payments",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="payments"
                    ),
                ),
                (
                    "new_rate",
                    models.DecimalField(
                        blank=True,
                        decimal_places=4,
                        max_digits=7,
                        null=True,
                        verbose_name="new annual rate (%)",
                    ),
                ),
                (
                    "payment_type",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("blended", "Blended (principal and interest)"),
                            ("fixed_principal", "Fixed principal plus interest"),
                            ("interest_only", "Interest only"),
                            ("custom", "Custom payment"),
                        ],
                        max_length=20,
                        verbose_name="payment type",
                    ),
                ),
                (
                    "payment_amount",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=18,
                        null=True,
                        verbose_name="payment",
                    ),
                ),
                ("reason", models.CharField(max_length=500, verbose_name="reason")),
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
                    "loan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="schedule_events",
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
                    "rate_change",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="finance.loanratechange",
                        verbose_name="rate change",
                    ),
                ),
                (
                    "version",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="events",
                        to="finance.loanscheduleversion",
                        verbose_name="schedule version",
                    ),
                ),
            ],
            options={
                "verbose_name": "loan schedule event",
                "verbose_name_plural": "loan schedule events",
                "ordering": ("loan", "date", "pk"),
                "indexes": [
                    models.Index(fields=["loan", "date"], name="finance_sched_event_loan_idx")
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                [
                                    "rate_change",
                                    "extra_payment",
                                    "payment_holiday",
                                    "restructure",
                                ],
                            )
                        ),
                        name="finance_schedule_event_kind_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("from_n__gte", 1)),
                        name="finance_schedule_event_from_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("amount__isnull", True), ("amount__gt", 0), _connector="OR"
                        ),
                        name="finance_schedule_event_amount_positive",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("reason", ""), _negated=True),
                        name="finance_schedule_event_reason",
                    ),
                ],
            },
        ),
        EnableOrgRLS("finance_loanscheduleevent"),
    ]
