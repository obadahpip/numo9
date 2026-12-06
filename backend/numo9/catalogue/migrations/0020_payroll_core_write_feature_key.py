"""Write key of the Payroll product's core (N-02-T18).

- ``payroll.core.write`` — run payroll: approve and post pay runs (wizard steps 4–5,
  ``POST /api/v1/o/<org>/payroll/runs/<id>/approve`` and ``…/post``). Reading a run uses
  ``payroll.core.read`` (N-01). The full run API (N-02-T13) uses the same two keys.

Like 0003 … 0019, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position) — 1200 is payroll.core.read.
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("payroll", "core", ("write",), 1201),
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
    dependencies = [("catalogue", "0019_tax_corporate_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
