"""Seed the worker-classification factor sets (N-11-T02) from data/classification_factor_sets.json:
version 1 = the CRA six factors, 19 questions, published, ``client_confirmed = False``.

Idempotent (``numo9.people.classification_seed.seed_factor_sets``).
"""

from typing import Any

from django.db import migrations


def forwards(apps: Any, schema_editor: Any) -> None:
    from numo9.people.classification_seed import seed_factor_sets

    seed_factor_sets(
        apps.get_model("people", "ClassificationFactorSet"),
        apps.get_model("people", "Factor"),
        apps.get_model("people", "FactorQuestion"),
    )


def backwards(apps: Any, schema_editor: Any) -> None:
    apps.get_model("people", "ClassificationFactorSet").objects.filter(
        client_confirmed=False
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("people", "0010_classification_factor_set")]

    operations = [migrations.RunPython(forwards, backwards)]
