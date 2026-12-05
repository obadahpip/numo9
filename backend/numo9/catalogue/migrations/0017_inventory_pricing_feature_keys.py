"""Feature keys of margins & price optimisation (H-12-T10).

- ``inventory.pricing.read`` — the margins pivot and waterfall (contribution margin), the variable
  cost rules, price scenarios, their projection and comparison, the pricing settings;
- ``inventory.pricing.write`` — create, edit, project, discard and apply price scenarios, manage
  the variable cost rules and the minimum-margin setting.
Margins & pricing are part of the Inventory product (Plan v2.1, EXTRA X5).

Like 0003 … 0012, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("inventory", "pricing", ("read", "write"), 1020),  # after inventory.analytics (1010, 1011)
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
    dependencies = [("catalogue", "0016_finance_reports_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
