"""Feature keys of HR — the worker master (M-01-T10; the plan's "hr.core").

- ``payroll.hr_core.read`` — see employees and contractors (list, profile, province and employment
  history, masked SIN / bank) and reveal values with the reveal permissions;
- ``payroll.hr_core.write`` — add, change, import, change the status of and archive workers.
HR is sold with the Payroll product (Project Plan §3 Components M + N; Phase 3 plan U-03 row:
"Payroll product keys payroll.*; HR keys hr.*"). A catalogue key has three parts
(product.area.action), so "hr.core" becomes the area ``hr_core`` of Payroll; M-02 uses the same
keys.

Like 0003 … 0012, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("payroll", "hr_core", ("read", "write"), 800),  # first keys of the Payroll product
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
    dependencies = [("catalogue", "0017_inventory_pricing_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
