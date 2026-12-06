"""Feature keys of online payments (P-01-T13; the plan's "accounting.online_payments").

- ``accounting.online_payments.read`` — see the online-payments status (Settings ▸ Payments,
  the status card on the Sales overview / dashboard);
- ``accounting.online_payments.write`` — connect / disconnect Stripe, onboard, choose payment
  methods and the accounts payments post to.
Payment acceptance is part of the Accounting product (phase plan §2.1 gap 6): an organisation
without it gets 402 naming Accounting — an explicit gate, never a silent redirect.

Like 0003 … 0024, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("accounting", "online_payments", ("read", "write"), 430),  # after assurance (420)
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
    dependencies = [("catalogue", "0027_practice_engagements_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
