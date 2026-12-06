"""N-13-T03 — StatPayRule: statutory holiday pay rules per jurisdiction (platform data,
effective-dated, versions never overlap — btree_gist exclusion, PostgreSQL only; the extension
comes from packages 0002)."""

from decimal import Decimal

import django.contrib.postgres.constraints
from django.db import migrations, models

import numo9.leave.models
from numo9.packages.pg import PostgresOnlyAddConstraint


class Migration(migrations.Migration):
    dependencies = [
        ("holidays", "0002_seed_stat_holidays"),
        # btree_gist (created there) for the no-overlap exclusion constraint.
        ("packages", "0002_package_price"),
    ]

    operations = [
        migrations.CreateModel(
            name="StatPayRule",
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
                    "jurisdiction",
                    models.CharField(
                        choices=[
                            ("FED", "Federal"),
                            ("AB", "Alberta"),
                            ("BC", "British Columbia"),
                            ("MB", "Manitoba"),
                            ("NB", "New Brunswick"),
                            ("NL", "Newfoundland and Labrador"),
                            ("NS", "Nova Scotia"),
                            ("NT", "Northwest Territories"),
                            ("NU", "Nunavut"),
                            ("ON", "Ontario"),
                            ("PE", "Prince Edward Island"),
                            ("QC", "Quebec"),
                            ("SK", "Saskatchewan"),
                            ("YT", "Yukon"),
                        ],
                        max_length=3,
                        verbose_name="jurisdiction",
                    ),
                ),
                (
                    "variant",
                    models.CharField(
                        choices=[
                            ("standard", "Standard"),
                            ("commission", "Paid on commission"),
                        ],
                        default="standard",
                        max_length=12,
                        verbose_name="variant",
                    ),
                ),
                ("effective_from", models.DateField(verbose_name="effective from")),
                (
                    "effective_to",
                    models.DateField(blank=True, null=True, verbose_name="effective to"),
                ),
                (
                    "min_days_employed",
                    models.PositiveSmallIntegerField(
                        default=0, verbose_name="days employed before the holiday"
                    ),
                ),
                (
                    "qualifying_days",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="days worked to qualify"
                    ),
                ),
                (
                    "qualifying_window_days",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        null=True,
                        verbose_name="qualifying window (calendar days)",
                    ),
                ),
                (
                    "qualifying_counts_paid_days_off",
                    models.BooleanField(
                        default=False, verbose_name="paid days off count to qualify"
                    ),
                ),
                (
                    "requires_adjacent_days",
                    models.BooleanField(
                        default=False,
                        verbose_name="must work the scheduled days before and after",
                    ),
                ),
                (
                    "regular_day_weeks",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        null=True,
                        verbose_name="weeks worked on the holiday's weekday",
                    ),
                ),
                (
                    "regular_day_window_weeks",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True, verbose_name="regular-day window (weeks)"
                    ),
                ),
                (
                    "forfeit_on_no_show",
                    models.BooleanField(
                        default=True,
                        verbose_name="no pay when absent on a scheduled holiday",
                    ),
                ),
                (
                    "lookback_basis",
                    models.CharField(
                        choices=[
                            (
                                "weeks_before_holiday_week",
                                "Weeks before the holiday's week",
                            ),
                            ("weeks_before_holiday", "Weeks before the holiday"),
                            ("days_before_holiday", "Calendar days before the holiday"),
                        ],
                        max_length=32,
                        verbose_name="lookback window",
                    ),
                ),
                (
                    "lookback_length",
                    models.PositiveSmallIntegerField(verbose_name="lookback length"),
                ),
                (
                    "included_earnings",
                    models.JSONField(
                        default=list,
                        help_text="The kinds of earnings in the window that count, e.g. regular wages.",
                        verbose_name="earnings counted",
                    ),
                ),
                (
                    "divisor_method",
                    models.CharField(
                        choices=[
                            ("fixed", "Fixed divisor"),
                            (
                                "days_worked",
                                "Days worked in the window (average day's pay)",
                            ),
                        ],
                        max_length=12,
                        verbose_name="divisor",
                    ),
                ),
                (
                    "divisor",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=6,
                        null=True,
                        verbose_name="fixed divisor",
                    ),
                ),
                (
                    "divisor_counts_paid_days_off",
                    models.BooleanField(
                        default=False, verbose_name="paid days off count as days worked"
                    ),
                ),
                (
                    "premium_multiplier",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("1.50"),
                        max_digits=4,
                        verbose_name="premium multiplier",
                    ),
                ),
                (
                    "premium_hours_cap",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=5,
                        null=True,
                        verbose_name="premium hours cap",
                    ),
                ),
                (
                    "premium_multiplier_after_cap",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        max_digits=4,
                        null=True,
                        verbose_name="multiplier after the cap",
                    ),
                ),
                (
                    "ineligible_multiplier",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("1.50"),
                        max_digits=4,
                        verbose_name="multiplier when not eligible",
                    ),
                ),
                (
                    "substitute_day_allowed",
                    models.BooleanField(default=False, verbose_name="substitute day allowed"),
                ),
                (
                    "substitute_multiplier",
                    models.DecimalField(
                        decimal_places=2,
                        default=Decimal("1.00"),
                        max_digits=4,
                        verbose_name="multiplier with a substitute day",
                    ),
                ),
                (
                    "source",
                    models.CharField(
                        help_text="The statute or official page the rule is from.",
                        max_length=300,
                        verbose_name="source",
                    ),
                ),
                ("note", models.TextField(blank=True, verbose_name="note")),
                (
                    "client_confirmed",
                    models.BooleanField(
                        default=False,
                        help_text="Seeded rules stay unconfirmed until the client confirms them.",
                        verbose_name="confirmed by the client",
                    ),
                ),
                (
                    "confirmed_on",
                    models.DateField(blank=True, null=True, verbose_name="confirmed on"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
            ],
            options={
                "verbose_name": "statutory holiday pay rule",
                "verbose_name_plural": "statutory holiday pay rules",
                "ordering": ("jurisdiction", "variant", "effective_from"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("jurisdiction", "variant", "effective_from"),
                        name="holidays_statpay_unique_start",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "jurisdiction__in",
                                [
                                    "FED",
                                    "AB",
                                    "BC",
                                    "MB",
                                    "NB",
                                    "NL",
                                    "NS",
                                    "NT",
                                    "NU",
                                    "ON",
                                    "PE",
                                    "QC",
                                    "SK",
                                    "YT",
                                ],
                            )
                        ),
                        name="holidays_statpay_jurisdiction_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("variant__in", ["standard", "commission"])),
                        name="holidays_statpay_variant_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "lookback_basis__in",
                                [
                                    "weeks_before_holiday_week",
                                    "weeks_before_holiday",
                                    "days_before_holiday",
                                ],
                            )
                        ),
                        name="holidays_statpay_lookback_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("lookback_length__gt", 0)),
                        name="holidays_statpay_lookback_length",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("effective_to__isnull", True),
                            ("effective_to__gte", models.F("effective_from")),
                            _connector="OR",
                        ),
                        name="holidays_statpay_dates_ordered",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("divisor__gt", 0),
                                ("divisor__isnull", False),
                                ("divisor_method", "fixed"),
                            ),
                            models.Q(
                                ("divisor__isnull", True),
                                ("divisor_method", "days_worked"),
                            ),
                            _connector="OR",
                        ),
                        name="holidays_statpay_divisor",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("qualifying_days__isnull", True),
                                ("qualifying_window_days__isnull", True),
                            ),
                            models.Q(
                                ("qualifying_days__gt", 0),
                                ("qualifying_days__isnull", False),
                                (
                                    "qualifying_window_days__gte",
                                    models.F("qualifying_days"),
                                ),
                                ("qualifying_window_days__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="holidays_statpay_qualifying",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("regular_day_weeks__isnull", True),
                                ("regular_day_window_weeks__isnull", True),
                            ),
                            models.Q(
                                ("regular_day_weeks__gt", 0),
                                ("regular_day_weeks__isnull", False),
                                (
                                    "regular_day_window_weeks__gte",
                                    models.F("regular_day_weeks"),
                                ),
                                ("regular_day_window_weeks__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="holidays_statpay_regular_day",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("premium_multiplier__gte", 1),
                            ("ineligible_multiplier__gte", 1),
                            ("substitute_multiplier__gte", 1),
                        ),
                        name="holidays_statpay_multipliers",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("premium_hours_cap__isnull", True),
                                ("premium_multiplier_after_cap__isnull", True),
                            ),
                            models.Q(
                                ("premium_hours_cap__gt", 0),
                                ("premium_hours_cap__isnull", False),
                                ("premium_multiplier_after_cap__gte", 1),
                                ("premium_multiplier_after_cap__isnull", False),
                            ),
                            _connector="OR",
                        ),
                        name="holidays_statpay_premium_cap",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("confirmed_on__isnull", True),
                            ("client_confirmed", True),
                            _connector="OR",
                        ),
                        name="holidays_statpay_confirmed_on",
                    ),
                ],
            },
        ),
        # PostgreSQL only (numo9.packages.pg): SQLite throw-away databases skip it.
        PostgresOnlyAddConstraint(
            model_name="statpayrule",
            constraint=django.contrib.postgres.constraints.ExclusionConstraint(
                expressions=[
                    ("jurisdiction", "="),
                    ("variant", "="),
                    (
                        numo9.leave.models.DateRange(
                            "effective_from", "effective_to", models.Value("[]")
                        ),
                        "&&",
                    ),
                ],
                name="holidays_statpay_no_overlap",
                violation_error_code="holidays.statpay.overlap",
                violation_error_message="Another version of this stat-pay rule is already in force on some of these days.",
            ),
        ),
    ]
