"""Journal lines keep a foreign amount (R-02-T01): currency, foreign amount and exchange rate.

``debit`` / ``credit`` stay the base-currency (CAD) ledger amounts. The three columns are
**nullable without a default** on the partitioned ``ledger_journalline``: ``ADD COLUMN`` only
changes the catalogue (no row rewritten). The two checks (currency ⇔ foreign amount; rate above
zero) are validated with one scan per partition that finds only NULLs. Reversible: the backward
step drops the checks, then the columns.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("contacts", "0020_paymentterm_discount_tax_adjust"),
        ("ledger", "0026_account_require_project"),
        ("projects", "0001_projects"),
        ("tenancy", "0007_organisation_demo_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="journalline",
            name="currency",
            field=models.CharField(blank=True, max_length=3, null=True, verbose_name="currency"),
        ),
        migrations.AddField(
            model_name="journalline",
            name="exchange_rate",
            field=models.DecimalField(
                blank=True,
                decimal_places=10,
                max_digits=20,
                null=True,
                verbose_name="exchange rate",
            ),
        ),
        migrations.AddField(
            model_name="journalline",
            name="foreign_amount",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=18,
                null=True,
                verbose_name="foreign amount",
            ),
        ),
        migrations.AddConstraint(
            model_name="journalline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("currency__isnull", True), ("foreign_amount__isnull", True)),
                    models.Q(("currency__isnull", False), ("foreign_amount__isnull", False)),
                    _connector="OR",
                ),
                name="ledger_line_foreign_currency_pair",
            ),
        ),
        migrations.AddConstraint(
            model_name="journalline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("exchange_rate__isnull", True),
                    ("exchange_rate__gt", 0),
                    _connector="OR",
                ),
                name="ledger_line_exchange_rate_positive",
            ),
        ),
    ]
