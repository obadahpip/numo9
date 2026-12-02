"""The sales fact snapshot of the inventory analytics (H-09-T03).

``inventory_salesitemfact`` is created partition-ready — primary key ``(organisation_id, id)``,
``id`` from the sequence ``inventory_salesitemfact_id_seq`` (created first, then owned by the
column) — with forced row-level security (``EnableOrgRLS``), then rebuilt as a parent
hash-partitioned by organisation into 16 partitions (``numo9.inventory.analytics_partitions``, the
layout of the journal lines, ledger 0006 / ADR-0003 §5): constraint and index names, the sequence
and the RLS policy are kept and the policy applies to every partition. The SQL steps run on
PostgreSQL only; the partitioning is not reversed (a reverse drops the table).
"""

from typing import Any

import django.db.models.deletion
from django.db import migrations, models

from numo9.audit.pg import PostgresOnly
from numo9.tenancy.rls import EnableOrgRLS


def partition(apps: Any, schema_editor: Any) -> None:
    if schema_editor.connection.vendor != "postgresql":
        return
    from numo9.inventory.analytics_partitions import convert_to_partitioned

    with schema_editor.connection.cursor() as cursor:
        convert_to_partitioned(cursor)


class Migration(migrations.Migration):
    dependencies = [
        ("contacts", "0020_paymentterm_discount_tax_adjust"),
        ("inventory", "0023_assembly_builds"),
        ("items", "0011_item_tracking_mode"),
        ("tenancy", "0007_organisation_demo_fields"),
    ]

    operations = [
        PostgresOnly(
            sql="CREATE SEQUENCE inventory_salesitemfact_id_seq AS bigint",
            reverse_sql="DROP SEQUENCE IF EXISTS inventory_salesitemfact_id_seq",
        ),
        migrations.CreateModel(
            name="SalesItemFact",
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
                        "organisation",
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
                            models.Value("inventory_salesitemfact_id_seq"),
                            function="nextval",
                        ),
                        editable=False,
                        verbose_name="fact ID",
                    ),
                ),
                ("date", models.DateField(verbose_name="date")),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("invoice", "Invoice"),
                            ("void", "Void"),
                            ("credit_note", "Credit note"),
                            ("cost_adjustment", "Cost correction"),
                        ],
                        max_length=16,
                        verbose_name="kind",
                    ),
                ),
                (
                    "item_type",
                    models.CharField(max_length=12, verbose_name="item type"),
                ),
                (
                    "qty_base",
                    models.DecimalField(
                        decimal_places=6,
                        max_digits=24,
                        verbose_name="quantity (base unit)",
                    ),
                ),
                (
                    "revenue_base",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=18,
                        verbose_name="net revenue (base currency)",
                    ),
                ),
                (
                    "cogs_base",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=18,
                        verbose_name="cost of goods sold (base currency)",
                    ),
                ),
                (
                    "document_type",
                    models.CharField(
                        choices=[
                            ("sales.invoice", "Invoice"),
                            ("sales.credit_note", "Credit note"),
                        ],
                        max_length=20,
                        verbose_name="document type",
                    ),
                ),
                ("document_id", models.UUIDField(verbose_name="document")),
                (
                    "revision_id",
                    models.UUIDField(blank=True, null=True, verbose_name="revision"),
                ),
                ("line_id", models.UUIDField(verbose_name="document line")),
                (
                    "document_number",
                    models.CharField(blank=True, max_length=50, verbose_name="number"),
                ),
                (
                    "category",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="items.itemcategory",
                        verbose_name="category",
                    ),
                ),
                (
                    "customer",
                    models.ForeignKey(
                        db_index=False,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="contacts.contact",
                        verbose_name="customer",
                    ),
                ),
                (
                    "item",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="items.item",
                        verbose_name="item",
                    ),
                ),
                (
                    "location",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="inventory.location",
                        verbose_name="location",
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
                    "price_list",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="items.pricelist",
                        verbose_name="price list",
                    ),
                ),
            ],
            options={
                "verbose_name": "sales item fact",
                "verbose_name_plural": "sales item facts",
                "ordering": ("date", "id"),
                "indexes": [
                    models.Index(
                        fields=["organisation", "date", "item"],
                        include=("qty_base", "revenue_base", "cogs_base"),
                        name="inventory_salesfact_rank_idx",
                    ),
                    models.Index(
                        fields=["organisation", "item", "date"],
                        name="inventory_salesfact_item_idx",
                    ),
                    models.Index(
                        fields=["organisation", "document_type", "document_id"],
                        name="inventory_salesfact_doc_idx",
                    ),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "kind__in",
                                ["invoice", "void", "credit_note", "cost_adjustment"],
                            )
                        ),
                        name="inventory_salesfact_kind_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "document_type__in",
                                ["sales.invoice", "sales.credit_note"],
                            )
                        ),
                        name="inventory_salesfact_document_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("kind", "cost_adjustment"), _negated=True),
                            models.Q(("qty_base", 0), ("revenue_base", 0)),
                            _connector="OR",
                        ),
                        name="inventory_salesfact_adjustment_cogs_only",
                    ),
                ],
            },
        ),
        PostgresOnly(
            sql="ALTER SEQUENCE inventory_salesitemfact_id_seq OWNED BY inventory_salesitemfact.id",
            reverse_sql=migrations.RunSQL.noop,
        ),
        EnableOrgRLS("inventory_salesitemfact"),
        migrations.RunPython(partition, migrations.RunPython.noop, elidable=False),
    ]
