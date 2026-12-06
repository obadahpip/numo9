"""Remittance rules (N-07-T03): CRA remitting periods and due dates per remitter type — platform
data (no organisation, no RLS), seeded by 0003."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("remittances", "0001_remitter_profile"),
    ]

    operations = [
        migrations.CreateModel(
            name="RemittanceRule",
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
                    "remitter_type",
                    models.CharField(
                        choices=[
                            ("regular", "Regular (monthly)"),
                            ("quarterly", "Quarterly"),
                            ("accelerated_1", "Accelerated — threshold 1"),
                            ("accelerated_2", "Accelerated — threshold 2"),
                        ],
                        max_length=16,
                        verbose_name="remitter type",
                    ),
                ),
                ("sequence", models.PositiveSmallIntegerField(verbose_name="segment")),
                (
                    "months",
                    models.PositiveSmallIntegerField(
                        default=1,
                        help_text="1, or 3 for one period per quarter.",
                        verbose_name="months per period",
                    ),
                ),
                (
                    "start_day",
                    models.PositiveSmallIntegerField(verbose_name="first day"),
                ),
                (
                    "end_day",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Empty: the last day of the month.",
                        null=True,
                        verbose_name="last day",
                    ),
                ),
                (
                    "due_kind",
                    models.CharField(
                        choices=[
                            ("day_of_month", "A day of the month"),
                            ("working_days_after", "Working days after the period"),
                        ],
                        max_length=20,
                        verbose_name="due date rule",
                    ),
                ),
                (
                    "due_months_after",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="months after the period"
                    ),
                ),
                (
                    "due_day",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="due day of the month"
                    ),
                ),
                (
                    "due_working_days",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        null=True,
                        verbose_name="working days after the period",
                    ),
                ),
                ("effective_from", models.DateField(verbose_name="effective from")),
                (
                    "effective_to",
                    models.DateField(blank=True, null=True, verbose_name="effective to"),
                ),
                ("source", models.CharField(max_length=300, verbose_name="source")),
                (
                    "note",
                    models.CharField(blank=True, max_length=500, verbose_name="note"),
                ),
                (
                    "client_confirmed",
                    models.BooleanField(
                        default=False,
                        help_text="Seeded rules stay unconfirmed until the client confirms them.",
                        verbose_name="confirmed by the client",
                    ),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
            ],
            options={
                "verbose_name": "remittance rule",
                "verbose_name_plural": "remittance rules",
                "ordering": ("remitter_type", "effective_from", "sequence"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("remitter_type", "sequence", "effective_from"),
                        name="remittances_rule_unique_segment",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "remitter_type__in",
                                [
                                    "regular",
                                    "quarterly",
                                    "accelerated_1",
                                    "accelerated_2",
                                ],
                            )
                        ),
                        name="remittances_rule_type_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("due_kind__in", ["day_of_month", "working_days_after"])
                        ),
                        name="remittances_rule_due_kind_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("months__in", (1, 3))),
                        name="remittances_rule_months_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("start_day__gte", 1), ("start_day__lte", 28)),
                        name="remittances_rule_start_day",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("end_day__isnull", True),
                            models.Q(
                                ("end_day__gte", models.F("start_day")),
                                ("end_day__lte", 28),
                            ),
                            _connector="OR",
                        ),
                        name="remittances_rule_end_day",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("months", 1),
                            models.Q(("end_day__isnull", True), ("start_day", 1)),
                            _connector="OR",
                        ),
                        name="remittances_rule_quarter_whole_months",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("due_day__gte", 1),
                                ("due_day__lte", 31),
                                ("due_kind", "day_of_month"),
                                ("due_months_after__lte", 3),
                                ("due_working_days__isnull", True),
                            ),
                            models.Q(
                                ("due_day__isnull", True),
                                ("due_kind", "working_days_after"),
                                ("due_months_after__isnull", True),
                                ("due_working_days__gte", 1),
                                ("due_working_days__lte", 20),
                            ),
                            _connector="OR",
                        ),
                        name="remittances_rule_due_fields",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("effective_to__isnull", True),
                            ("effective_to__gte", models.F("effective_from")),
                            _connector="OR",
                        ),
                        name="remittances_rule_period_valid",
                    ),
                ],
            },
        ),
    ]
