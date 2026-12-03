"""Daily stock snapshots of the movement analysis (H-10-T02).

``inventory_stockdailysnapshot`` (primary key ``(organisation, date, item, location)``) gets
forced row-level security (``EnableOrgRLS``), then is rebuilt as a parent range-partitioned by
month on ``date`` with a default partition and the months from 13 before to 3 after the current
one (``numo9.inventory.snapshot_partitions``, ADR-0005 §1 layout); the policy applies to every
partition. ``inventory_snapshotstate`` (one row per organisation) gets forced RLS. The SQL steps
run on PostgreSQL only; the partitioning is not reversed (a reverse drops the table).
"""

import uuid
from typing import Any

import django.db.models.deletion
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


def partition(apps: Any, schema_editor: Any) -> None:
    if schema_editor.connection.vendor != "postgresql":
        return
    from numo9.inventory.snapshot_partitions import convert_to_partitioned

    with schema_editor.connection.cursor() as cursor:
        convert_to_partitioned(cursor)


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0026_analytics_settings"),
        ("items", "0011_item_tracking_mode"),
        ("tenancy", "0007_organisation_demo_fields"),
    ]

    operations = [
        migrations.CreateModel(
            name="StockDailySnapshot",
            fields=[
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "organisation",
                        "date",
                        "item",
                        "location",
                        blank=True,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("date", models.DateField(verbose_name="date")),
                (
                    "qty",
                    models.DecimalField(
                        decimal_places=6,
                        max_digits=24,
                        verbose_name="quantity on hand (base unit)",
                    ),
                ),
                (
                    "value",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=18,
                        verbose_name="value (base currency)",
                    ),
                ),
                (
                    "item",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="items.item",
                        verbose_name="item",
                    ),
                ),
                (
                    "location",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="inventory.location",
                        verbose_name="location",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
            ],
            options={
                "verbose_name": "stock daily snapshot",
                "verbose_name_plural": "stock daily snapshots",
                "ordering": ("date", "item", "location"),
            },
        ),
        EnableOrgRLS("inventory_stockdailysnapshot"),
        migrations.RunPython(partition, migrations.RunPython.noop, elidable=False),
        migrations.CreateModel(
            name="SnapshotState",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                ("first_date", models.DateField(verbose_name="complete from")),
                ("last_date", models.DateField(verbose_name="complete through")),
                (
                    "dirty_from",
                    models.DateField(blank=True, null=True, verbose_name="changed from"),
                ),
                ("built_at", models.DateTimeField(verbose_name="built at")),
                (
                    "rows",
                    models.PositiveIntegerField(
                        default=0, verbose_name="rows written by the last build"
                    ),
                ),
                (
                    "duration_ms",
                    models.PositiveIntegerField(default=0, verbose_name="duration (ms)"),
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
            ],
            options={
                "verbose_name": "stock snapshot state",
                "verbose_name_plural": "stock snapshot states",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("organisation",), name="inventory_snapshotstate_once"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("first_date__lte", models.F("last_date"))),
                        name="inventory_snapshotstate_range",
                    ),
                ],
            },
        ),
        EnableOrgRLS("inventory_snapshotstate"),
    ]
