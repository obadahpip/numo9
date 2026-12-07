"""T-01-T14: ImportFile parse state — status, parse key, chunks read, rows by status."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("xero_import", "0005_mapping_profile_file_columns"),
    ]

    operations = [
        migrations.AddField(
            model_name="importfile",
            name="parse_key",
            field=models.CharField(blank=True, max_length=64, verbose_name="parse key"),
        ),
        migrations.AddField(
            model_name="importfile",
            name="parsed_chunks",
            field=models.JSONField(blank=True, default=list, verbose_name="chunks read"),
        ),
        migrations.AddField(
            model_name="importfile",
            name="row_stats",
            field=models.JSONField(blank=True, default=dict, verbose_name="rows by status"),
        ),
        migrations.AddField(
            model_name="importfile",
            name="status",
            field=models.CharField(
                choices=[
                    ("uploaded", "Uploaded"),
                    ("parsing", "Reading rows"),
                    ("parsed", "Rows read"),
                    ("failed", "Couldn't be read"),
                ],
                default="uploaded",
                max_length=10,
                verbose_name="status",
            ),
        ),
    ]
