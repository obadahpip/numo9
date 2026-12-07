"""T-01-T04: ImportBatch (one active per organisation) and ImportFile (unique SHA-256 per batch);
forced RLS on both."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("tenancy", "0008_practice_province"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ImportBatch",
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
                    "source",
                    models.CharField(
                        choices=[("xero", "Xero")],
                        default="xero",
                        max_length=10,
                        verbose_name="source",
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("conversion", "Conversion import"),
                            ("history", "History import"),
                        ],
                        default="conversion",
                        max_length=12,
                        verbose_name="kind",
                    ),
                ),
                (
                    "conversion_date",
                    models.DateField(
                        help_text="The first day the organisation's books are kept in Numo9.",
                        verbose_name="conversion date",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("checked", "Files checked"),
                            ("mapped", "Mappings reviewed"),
                            ("dry_run", "Dry run done"),
                            ("importing", "Importing"),
                            ("imported", "Imported"),
                            ("finalised", "Finalised"),
                            ("undone", "Undone"),
                        ],
                        default="draft",
                        max_length=12,
                        verbose_name="status",
                    ),
                ),
                (
                    "stats",
                    models.JSONField(blank=True, default=dict, verbose_name="figures"),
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
                "verbose_name": "import batch",
                "verbose_name_plural": "import batches",
                "ordering": ("-created_at",),
            },
        ),
        migrations.CreateModel(
            name="ImportFile",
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
                ("name", models.CharField(max_length=255, verbose_name="file name")),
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
                        default="unknown",
                        max_length=24,
                        verbose_name="export type",
                    ),
                ),
                (
                    "file_key",
                    models.CharField(max_length=500, verbose_name="storage key"),
                ),
                ("size", models.PositiveBigIntegerField(verbose_name="size")),
                (
                    "mime",
                    models.CharField(blank=True, max_length=120, verbose_name="type"),
                ),
                ("sha256", models.CharField(max_length=64, verbose_name="SHA-256")),
                (
                    "encoding",
                    models.CharField(blank=True, max_length=20, verbose_name="encoding"),
                ),
                (
                    "delimiter",
                    models.CharField(blank=True, max_length=2, verbose_name="delimiter"),
                ),
                (
                    "sheet",
                    models.CharField(blank=True, max_length=100, verbose_name="sheet"),
                ),
                (
                    "header_row",
                    models.PositiveIntegerField(blank=True, null=True, verbose_name="header row"),
                ),
                (
                    "date_format",
                    models.CharField(blank=True, max_length=20, verbose_name="date format"),
                ),
                (
                    "row_count",
                    models.PositiveIntegerField(default=0, verbose_name="rows"),
                ),
                (
                    "batch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="files",
                        to="xero_import.importbatch",
                        verbose_name="batch",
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
                "verbose_name": "import file",
                "verbose_name_plural": "import files",
                "ordering": ("batch", "created_at"),
            },
        ),
        migrations.AddConstraint(
            model_name="importbatch",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("deleted_at__isnull", True),
                    models.Q(("status__in", ["finalised", "undone"]), _negated=True),
                ),
                fields=("organisation",),
                name="xero_batch_one_active",
            ),
        ),
        migrations.AddConstraint(
            model_name="importbatch",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "status__in",
                        [
                            "draft",
                            "checked",
                            "mapped",
                            "dry_run",
                            "importing",
                            "imported",
                            "finalised",
                            "undone",
                        ],
                    )
                ),
                name="xero_batch_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="importbatch",
            constraint=models.CheckConstraint(
                condition=models.Q(("source__in", ["xero"])),
                name="xero_batch_source_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="importfile",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("batch", "sha256"),
                name="xero_file_unique_sha",
            ),
        ),
        migrations.AddConstraint(
            model_name="importfile",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "export_type__in",
                        [
                            "chart_of_accounts",
                            "contacts",
                            "items",
                            "sales_invoices",
                            "bills",
                            "manual_journals",
                            "account_transactions",
                            "fixed_assets",
                            "trial_balance",
                            "aged_receivables",
                            "aged_payables",
                            "tax_rates",
                            "unknown",
                        ],
                    )
                ),
                name="xero_file_type_valid",
            ),
        ),
        EnableOrgRLS("xero_import_importbatch"),
        EnableOrgRLS("xero_import_importfile"),
    ]
