"""Missed loan payments (FN-03-T09): grace days before a payment is overdue and the optional late
fee."""

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("contacts", "0020_paymentterm_discount_tax_adjust"),
        ("finance", "0014_finance_settings"),
        ("ledger", "0028_journal_type_loans"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="loan",
            name="late_fee_amount",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=18,
                null=True,
                verbose_name="late fee",
            ),
        ),
        migrations.AddField(
            model_name="loan",
            name="overdue_grace_days",
            field=models.PositiveSmallIntegerField(
                db_default=5, default=5, verbose_name="overdue after (days)"
            ),
        ),
        migrations.AddConstraint(
            model_name="loan",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("late_fee_amount__isnull", True),
                    ("late_fee_amount__gte", 0),
                    _connector="OR",
                ),
                name="finance_loan_late_fee_not_negative",
            ),
        ),
    ]
