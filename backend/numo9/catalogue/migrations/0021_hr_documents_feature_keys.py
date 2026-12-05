"""Feature keys of HR documents & letters (M-05; the plan's "hr.documents").

- ``payroll.hr_documents.read`` — see letter templates, the merge fields and the letters
  generated for workers;
- ``payroll.hr_documents.write`` — edit templates, check and generate letters (PDF attached to the
  worker's documents, optionally emailed).
HR is sold with the Payroll product (like ``payroll.hr_core``, 0018): a catalogue key has three
parts (product.area.action), so "hr.documents" becomes the area ``hr_documents`` of Payroll.

Like 0003 … 0019, ``seed`` is idempotent and re-run after every migrate / flush
(CatalogueConfig.ready).
"""

from __future__ import annotations

from typing import Any

from django.db import migrations

#: (product, area, actions, first sort position)
FEATURES: tuple[tuple[str, str, tuple[str, ...], int], ...] = (
    ("payroll", "hr_documents", ("read", "write"), 802),  # after payroll.hr_core (800, 801)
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
    dependencies = [("catalogue", "0020_payroll_core_write_feature_key")]

    operations = [migrations.RunPython(seed, unseed)]
