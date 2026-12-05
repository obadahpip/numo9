"""Worksheet merged ranges kept from an XLSX import and written back on export (L-04-T01)."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("sheets", "0005_workbook_signoff"),
    ]

    operations = [
        migrations.AddField(
            model_name="worksheet",
            name="merges",
            field=models.JSONField(blank=True, default=list, verbose_name="merged cells"),
        ),
    ]
