"""How a loan's scheduled payments post (FN-03-T05): automatically, on bank match (default) or
when someone confirms."""

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("contacts", "0020_paymentterm_discount_tax_adjust"),
        ("finance", "0012_loan_postings"),
        ("ledger", "0028_journal_type_loans"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="loan",
            name="posting_mode",
            field=models.CharField(
                choices=[
                    ("auto", "Automatically on the payment date"),
                    ("bank_match", "When the bank line is matched"),
                    ("manual", "Only when someone confirms"),
                ],
                db_default="bank_match",
                default="bank_match",
                max_length=12,
                verbose_name="payments post",
            ),
        ),
        migrations.AddConstraint(
            model_name="loan",
            constraint=models.CheckConstraint(
                condition=models.Q(("posting_mode__in", ["auto", "bank_match", "manual"])),
                name="finance_loan_posting_mode_valid",
            ),
        ),
    ]
