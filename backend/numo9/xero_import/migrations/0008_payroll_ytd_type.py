"""T-01-T43: export type payroll_ytd (the client's payroll year-to-date by employee)."""

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tenancy", "0008_practice_province"),
        ("xero_import", "0007_file_as_at"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="importfile",
            name="xero_file_type_valid",
        ),
        migrations.AlterField(
            model_name="importfile",
            name="export_type",
            field=models.CharField(
                choices=[
                    ("chart_of_accounts", "Chart of accounts"),
                    ("contacts", "Contacts"),
                    ("items", "Items"),
                    ("sales_invoices", "Sales invoices and credit notes"),
                    ("bills", "Bills and supplier credits"),
                    ("manual_journals", "Manual journals"),
                    ("account_transactions", "Account transactions (bank lines)"),
                    ("fixed_assets", "Fixed asset register"),
                    ("trial_balance", "Trial balance"),
                    ("aged_receivables", "Aged receivables detail"),
                    ("aged_payables", "Aged payables detail"),
                    ("tax_rates", "Tax rates list"),
                    ("payroll_ytd", "Payroll year-to-date by employee"),
                    ("unknown", "Unknown file"),
                ],
                default="unknown",
                max_length=24,
                verbose_name="export type",
            ),
        ),
        migrations.AlterField(
            model_name="importmappingprofile",
            name="export_type",
            field=models.CharField(
                choices=[
                    ("chart_of_accounts", "Chart of accounts"),
                    ("contacts", "Contacts"),
                    ("items", "Items"),
                    ("sales_invoices", "Sales invoices and credit notes"),
                    ("bills", "Bills and supplier credits"),
                    ("manual_journals", "Manual journals"),
                    ("account_transactions", "Account transactions (bank lines)"),
                    ("fixed_assets", "Fixed asset register"),
                    ("trial_balance", "Trial balance"),
                    ("aged_receivables", "Aged receivables detail"),
                    ("aged_payables", "Aged payables detail"),
                    ("tax_rates", "Tax rates list"),
                    ("payroll_ytd", "Payroll year-to-date by employee"),
                    ("unknown", "Unknown file"),
                ],
                max_length=24,
                verbose_name="export type",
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
                            "payroll_ytd",
                            "unknown",
                        ],
                    )
                ),
                name="xero_file_type_valid",
            ),
        ),
    ]
