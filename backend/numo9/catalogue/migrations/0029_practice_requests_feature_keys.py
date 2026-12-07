"""Feature keys of practice document requests (O-03-T07; the plan's "practice requests").

- ``practice.requests.read`` — see the practice's document requests, their checklists and the
  files clients sent;
- ``practice.requests.write`` — build, send and cancel requests and review what clients send.
Like the other practice keys (0026, 0027), they belong to the free Practice set: part of every
package for organisations, and always included for the practice itself — the practice API has no
organisation, and ``numo9.catalogue.drf`` allows a Practice-set key there (O-01-T06). The client
side uses the existing ``portal.requests.*`` keys.

Like 0003 … 0028, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("practice", "requests", ("read", "write"), 560),  # after practice.engagements (558, 559)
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
    dependencies = [("catalogue", "0028_accounting_online_payments_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
