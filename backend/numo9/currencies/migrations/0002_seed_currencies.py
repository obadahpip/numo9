"""Seed the ISO 4217 currency list (R-01-T01)."""

from typing import Any

from django.db import migrations


def seed(apps: Any, schema_editor: Any) -> None:
    from numo9.currencies.seed import seed_currencies

    seed_currencies(apps.get_model("currencies", "Currency"))


class Migration(migrations.Migration):
    dependencies = [("currencies", "0001_currencies")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
