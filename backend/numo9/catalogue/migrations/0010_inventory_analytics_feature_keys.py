"""Feature keys of the inventory analytics (H-09-T08).

- ``inventory.analytics.read`` — the best-sellers rankings (quantity, revenue, margin, ABC classes,
  rank movement), their lines and CSV / XLSX export, the item's Analytics tab, the dashboard
  widget "Top 5 items by margin" and the Refresh of the snapshot;
- ``inventory.analytics.write`` — change the analytics settings (ABC thresholds).
Inventory analytics are part of the Inventory product (Quotation §4 ★, Plan v2.1).

Like 0003 … 0008, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("inventory", "analytics", ("read", "write"), 1010),  # after inventory.items (1000, 1001)
)


def seed(apps: Any, schema_editor: Any = None, *, missing_only: bool = False) -> None:
    Product = apps.get_model("catalogue", "Product")
    FeatureKey = apps.get_model("catalogue", "FeatureKey")
    for code, area, actions, start in FEATURES:
        product = Product.objects.filter(code=code).first()
        if product is None:
            continue
        for offset, action in enumerate(actions):
            key = f"{code}.{area}.{action}"
            write = (
                FeatureKey.objects.get_or_create
                if missing_only
                else FeatureKey.objects.update_or_create
            )
            write(
                key=key,
                defaults={
                    "product": product,
                    "description_i18n_key": f"catalogue.feature.{key}",
                    "is_read_only": action == "read",
                    "sort": start + offset,
                },
            )


def unseed(apps: Any, schema_editor: Any) -> None:
    FeatureKey = apps.get_model("catalogue", "FeatureKey")
    keys = [f"{c}.{a}.{x}" for c, a, actions, _ in FEATURES for x in actions]
    FeatureKey.objects.filter(key__in=keys).delete()


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0009_tax_cca_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
