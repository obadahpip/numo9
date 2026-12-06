"""Revenu Québec components of a remittance (N-07-T06): QPP / QPP2 / QPIP employee and employer,
Québec income tax and the Health Services Fund — money columns, 0.00 by default (also in the
database for existing rows)."""

from decimal import Decimal

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("remittances", "0006_remittance_payment"),
    ]

    operations = [
        migrations.AddField(
            model_name="remittance",
            name="hsf",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="Health Services Fund",
            ),
        ),
        migrations.AddField(
            model_name="remittance",
            name="qpip_employee",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="QPIP — employee",
            ),
        ),
        migrations.AddField(
            model_name="remittance",
            name="qpip_employer",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="QPIP — employer",
            ),
        ),
        migrations.AddField(
            model_name="remittance",
            name="qpp2_employee",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="QPP2 — employee",
            ),
        ),
        migrations.AddField(
            model_name="remittance",
            name="qpp2_employer",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="QPP2 — employer",
            ),
        ),
        migrations.AddField(
            model_name="remittance",
            name="qpp_employee",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="QPP — employee",
            ),
        ),
        migrations.AddField(
            model_name="remittance",
            name="qpp_employer",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="QPP — employer",
            ),
        ),
        migrations.AddField(
            model_name="remittance",
            name="quebec_tax",
            field=models.DecimalField(
                db_default=Decimal("0.00"),
                decimal_places=2,
                default=Decimal("0.00"),
                max_digits=18,
                verbose_name="Québec income tax",
            ),
        ),
    ]
