"""T-01-T05: ImportRow — the sequence first (the id's default), the table with (batch, id) as
primary key, then hash-partitioned by batch into 16 partitions (numo9.xero_import.partitions),
the organisation RLS policy on the parent and every partition. PostgreSQL only for the sequence
and the partitioning; not reversible past the partitioning (no release needs it)."""

from typing import Any

import django.db.models.deletion
from django.db import migrations, models

from numo9.audit.pg import PostgresOnly
from numo9.tenancy.rls import EnableOrgRLS


def partition(apps: Any, schema_editor: Any) -> None:
    if schema_editor.connection.vendor != "postgresql":
        return
    from numo9.xero_import.partitions import convert_to_partitioned

    with schema_editor.connection.cursor() as cursor:
        convert_to_partitioned(cursor)


class Migration(migrations.Migration):
    dependencies = [
        ("contenttypes", "0002_remove_content_type_name"),
        ("tenancy", "0008_practice_province"),
        ("xero_import", "0001_import_batch_file"),
    ]

    operations = [
        PostgresOnly(
            sql="CREATE SEQUENCE xero_import_importrow_id_seq AS bigint",
            reverse_sql="DROP SEQUENCE IF EXISTS xero_import_importrow_id_seq",
        ),
        migrations.CreateModel(
            name="ImportRow",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "batch",
                        "id",
                        blank=True,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "id",
                    models.BigIntegerField(
                        db_default=models.Func(
                            models.Value("xero_import_importrow_id_seq"),
                            function="nextval",
                        ),
                        editable=False,
                        verbose_name="row ID",
                    ),
                ),
                ("row_no", models.PositiveIntegerField(verbose_name="row")),
                ("raw", models.JSONField(default=dict, verbose_name="cells")),
                (
                    "parsed",
                    models.JSONField(blank=True, default=dict, verbose_name="parsed values"),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("ok", "OK"),
                            ("warning", "Warning"),
                            ("rejected", "Rejected"),
                            ("skipped", "Skipped"),
                        ],
                        default="ok",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "messages",
                    models.JSONField(blank=True, default=list, verbose_name="messages"),
                ),
                (
                    "target_id",
                    models.CharField(blank=True, max_length=64, verbose_name="record"),
                ),
                (
                    "batch",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="xero_import.importbatch",
                        verbose_name="batch",
                    ),
                ),
                (
                    "file",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="rows",
                        to="xero_import.importfile",
                        verbose_name="file",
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
                (
                    "target_ct",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="contenttypes.contenttype",
                        verbose_name="record type",
                    ),
                ),
            ],
            options={
                "verbose_name": "import row",
                "verbose_name_plural": "import rows",
                "ordering": ("file_id", "row_no"),
                "indexes": [
                    models.Index(fields=["batch", "status"], name="xero_row_batch_status_idx")
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("batch", "file", "row_no"),
                        name="xero_row_unique_per_file",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("status__in", ["ok", "warning", "rejected", "skipped"])
                        ),
                        name="xero_row_status_valid",
                    ),
                ],
            },
        ),
        PostgresOnly(
            sql="ALTER SEQUENCE xero_import_importrow_id_seq OWNED BY xero_import_importrow.id",
            reverse_sql=migrations.RunSQL.noop,
        ),
        EnableOrgRLS("xero_import_importrow"),
        migrations.RunPython(partition, migrations.RunPython.noop, elidable=False),
    ]
