"""T-01-T33: ImportFile.as_at — a report export's date (trial balance, aged receivables / payables)."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("xero_import", "0006_file_parse_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="importfile",
            name="as_at",
            field=models.DateField(blank=True, null=True, verbose_name="as at"),
        ),
    ]
