"""G-08-T02: corporate tax rates (platform data) and the seed of the published 2026 values
(client to confirm; ``numo9.corptax.rates``)."""

from typing import Any

from django.db import migrations, models


def seed(apps: Any, schema_editor: Any) -> None:
    from numo9.corptax.rates import seed_corporate_tax_rates

    seed_corporate_tax_rates(apps)


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="CorporateTaxRate",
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
                            ("CA", "Federal"),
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
                        max_length=2,
                        verbose_name="jurisdiction",
                    ),
                ),
                (
                    "rate_type",
                    models.CharField(
                        choices=[
                            ("small_business", "Small business rate"),
                            ("general", "General rate"),
                            ("abatement", "Federal abatement"),
                        ],
                        max_length=16,
                        verbose_name="rate type",
                    ),
                ),
                (
                    "rate",
                    models.DecimalField(
                        decimal_places=4,
                        help_text="Percent of taxable income, e.g. 9.0000.",
                        max_digits=7,
                        verbose_name="rate (%)",
                    ),
                ),
                (
                    "business_limit",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        help_text="Small business rows: income eligible for the small business rate.",
                        max_digits=18,
                        null=True,
                        verbose_name="business limit",
                    ),
                ),
                ("effective_from", models.DateField(verbose_name="effective from")),
                (
                    "effective_to",
                    models.DateField(blank=True, null=True, verbose_name="effective to"),
                ),
                (
                    "source",
                    models.CharField(blank=True, max_length=500, verbose_name="source"),
                ),
                (
                    "note",
                    models.CharField(blank=True, max_length=1000, verbose_name="note"),
                ),
                (
                    "client_confirmed",
                    models.BooleanField(default=False, verbose_name="confirmed by the client"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
            ],
            options={
                "verbose_name": "corporate tax rate",
                "verbose_name_plural": "corporate tax rates",
                "ordering": ("jurisdiction", "rate_type", "effective_from"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("jurisdiction", "rate_type", "effective_from"),
                        name="corptax_rate_unique_start",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "jurisdiction__in",
                                [
                                    "CA",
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
                        name="corptax_rate_jurisdiction_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "rate_type__in",
                                ["small_business", "general", "abatement"],
                            )
                        ),
                        name="corptax_rate_type_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("rate__gte", 0), ("rate__lte", 100)),
                        name="corptax_rate_range",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("effective_to__isnull", True),
                            ("effective_to__gte", models.F("effective_from")),
                            _connector="OR",
                        ),
                        name="corptax_rate_dates_ordered",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("business_limit__isnull", True),
                            models.Q(
                                ("rate_type", "small_business"),
                                ("business_limit__gte", 0),
                            ),
                            _connector="OR",
                        ),
                        name="corptax_rate_limit_on_small_business",
                    ),
                ],
            },
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
