"""Freshness of the inventory analytics (H-09-T05): one ``SalesFactState`` row per organisation
(last full rebuild = the "as of" stamp, last incremental update, rows, duration), forced RLS."""

import uuid

import django.db.models.deletion
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("inventory", "0024_sales_item_fact"),
        ("tenancy", "0007_organisation_demo_fields"),
    ]

    operations = [
        migrations.CreateModel(
            name="SalesFactState",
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
                ("built_at", models.DateTimeField(verbose_name="built at")),
                ("rows", models.PositiveIntegerField(default=0, verbose_name="rows")),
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
                "verbose_name": "sales fact state",
                "verbose_name_plural": "sales fact states",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("organisation",), name="inventory_salesfactstate_once"
                    )
                ],
            },
        ),
        EnableOrgRLS("inventory_salesfactstate"),
    ]
