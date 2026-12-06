"""Feature keys of year-end slips (N-08-T20; the plan's "payroll.yearend").

- ``payroll.yearend.read`` — see the year-end hub: slip years, readiness, T4 / T4A / T5 slips and
  Summaries, the T5 worksheet, XML filings and their validation, RL-1 export, slip PDFs;
- ``payroll.yearend.write`` — prepare the slips (build, change, amend, cancel), review / generate
  the year, write and validate the XML returns, keep the T5 worksheet and the transmitter settings.
Like the other Payroll areas (0015, 0018, 0021, 0022), year-end is sold with the Payroll product:
without it the year-end API answers 402 naming Payroll. ROE (N-09-T08) reuses the same keys.

Like 0003 … 0022, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("payroll", "yearend", ("read", "write"), 810),  # after leave (802, 803)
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
    dependencies = [("catalogue", "0023_payroll_classification_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
