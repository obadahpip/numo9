"""Feature keys of the client portal (O-05): the free Client portal set (``portal``), next to the
seeded ``portal.documents.*`` and ``portal.requests.*`` (0003).

- ``portal.home.read`` — open the portal: home ("What needs you"), invoices, loans, the package
  panel (O-05-T02 … T09);
- ``portal.messages.read`` / ``portal.messages.write`` — read and write the organisation's threads
  with its accountant (O-05-T10);
- ``portal.approvals.write`` — approve or reject from the portal's inbox (O-05-T11; the item's own
  approve key is still required);
- ``practice.messages.read`` / ``practice.messages.write`` — the practice side of those threads
  (O-05-T10; the free Practice set, always included on practice endpoints).

Like 0003 … 0030, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("portal", "home", ("read",), 591),  # after portal.requests (580, 590)
    ("portal", "messages", ("read", "write"), 592),
    ("portal", "approvals", ("write",), 594),
    ("practice", "messages", ("read", "write"), 566),  # after practice.tasks (564, 565)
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
    dependencies = [("catalogue", "0031_practice_tasks_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
