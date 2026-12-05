"""G-08-T11: the ledger / CCA versions a computation was last computed at."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("corptax", "0004_instalment_payments"),
    ]

    operations = [
        migrations.AddField(
            model_name="taxcomputation",
            name="checked_at",
            field=models.DateTimeField(blank=True, null=True, verbose_name="last computed at"),
        ),
        migrations.AddField(
            model_name="taxcomputation",
            name="checked_cca_version",
            field=models.PositiveIntegerField(
                db_default=0, default=0, verbose_name="CCA data version checked"
            ),
        ),
        migrations.AddField(
            model_name="taxcomputation",
            name="checked_ledger_version",
            field=models.CharField(
                blank=True, db_default="", max_length=200, verbose_name="ledger version checked"
            ),
        ),
    ]
