"""Feature keys of the EOQ reorder engine (H-11-T11).

- ``inventory.eoq.read`` — the EOQ parameters grid, the engine's suggestion and explanation, the
  EOQ settings, the EOQ columns of the reorder suggestions;
- ``inventory.eoq.write`` — edit the EOQ parameters (bulk), derive them from history, change the
  EOQ settings.
The EOQ engine is part of the Inventory product (Plan v2.1, H-11). The Formula Registry itself is
part of every organisation's settings (``@core``).

Like 0003 … 0012, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("inventory", "eoq", ("read", "write"), 1020),  # after inventory.analytics (1010, 1011)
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
    dependencies = [("catalogue", "0012_finance_credit_terms_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
