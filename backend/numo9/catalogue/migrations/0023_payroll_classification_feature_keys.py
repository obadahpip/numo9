"""Feature keys of worker classification (N-11-T08; the plan's "payroll.classification").

- ``payroll.classification.read`` — see classification assessments, the questionnaire and its
  guidance, the suggestion, determinations and their history, and the badges on the worker list;
- ``payroll.classification.write`` — start and answer an assessment, attach evidence, refresh the
  suggestion and record a determination (which sets the worker's source-deduction treatment).
Classification drives payroll (CPP / EI / income tax withheld or not, T4 vs T4A box 048), so it
is an area of the Payroll product — without it the classification API answers 402 naming Payroll.

Like 0003 … 0022, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("payroll", "classification", ("read", "write"), 1210),  # after payroll.core (1200, 1201)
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
    dependencies = [("catalogue", "0022_hr_leave_feature_keys")]

    operations = [migrations.RunPython(seed, unseed)]
