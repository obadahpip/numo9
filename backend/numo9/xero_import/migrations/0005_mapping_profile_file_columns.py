"""T-01-T12: ImportFile.columns (the confirmed column mapping) and ImportMappingProfile (a
practice's saved mapping per export type; a practice record, no organisation RLS)."""

import uuid

import django.db.models.deletion
import django.db.models.functions.text
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0008_practice_province"),
        ("xero_import", "0004_mapping_decision"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="importfile",
            name="columns",
            field=models.JSONField(
                blank=True,
                default=dict,
                help_text='File header → field, "" for a column that is not imported (T-01-T12).',
                verbose_name="column mapping",
            ),
        ),
        migrations.CreateModel(
            name="ImportMappingProfile",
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
                    "export_type",
                    models.CharField(
                        choices=[
                            ("chart_of_accounts", "Chart of accounts"),
                            ("contacts", "Contacts"),
                            ("items", "Items"),
                            ("sales_invoices", "Sales invoices and credit notes"),
                            ("bills", "Bills and supplier credits"),
                            ("manual_journals", "Manual journals"),
                            (
                                "account_transactions",
                                "Account transactions (bank lines)",
                            ),
                            ("fixed_assets", "Fixed asset register"),
                            ("trial_balance", "Trial balance"),
                            ("aged_receivables", "Aged receivables detail"),
                            ("aged_payables", "Aged payables detail"),
                            ("tax_rates", "Tax rates list"),
                            ("unknown", "Unknown file"),
                        ],
                        max_length=24,
                        verbose_name="export type",
                    ),
                ),
                ("name", models.CharField(max_length=80, verbose_name="name")),
                ("columns", models.JSONField(default=dict, verbose_name="columns")),
                (
                    "header_key",
                    models.CharField(
                        editable=False,
                        max_length=64,
                        verbose_name="headers fingerprint",
                    ),
                ),
                (
                    "use_count",
                    models.PositiveIntegerField(default=0, verbose_name="times used"),
                ),
                (
                    "last_used_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="last used"),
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
                    "practice",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.practice",
                        verbose_name="practice",
                    ),
                ),
            ],
            options={
                "verbose_name": "import mapping profile",
                "verbose_name_plural": "import mapping profiles",
                "ordering": ("-last_used_at", "name"),
                "indexes": [
                    models.Index(
                        fields=["practice", "export_type", "header_key"],
                        name="xero_profile_headers_idx",
                    )
                ],
                "constraints": [
                    models.UniqueConstraint(
                        models.F("practice"),
                        models.F("export_type"),
                        django.db.models.functions.text.Lower("name"),
                        condition=models.Q(("deleted_at__isnull", True)),
                        name="xero_profile_name_unique",
                    )
                ],
            },
        ),
    ]
