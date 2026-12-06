"""Seed the ROE reference tables (N-09-T02) from data/roe_reference.json (N-09-T01).

Idempotent (``numo9.roe.seed.seed_reference``): reason codes, pay-period lookback rules and the
block 17A / 17C / 19 codes.
"""

from typing import Any

from django.db import migrations


def forwards(apps: Any, schema_editor: Any) -> None:
    from numo9.roe.seed import seed_reference

    seed_reference(
        apps.get_model("roe", "ROEReasonCode"),
        apps.get_model("roe", "ROEPayPeriodRule"),
        apps.get_model("roe", "ROEMoneyCode"),
    )


def backwards(apps: Any, schema_editor: Any) -> None:
    for name in ("ROEMoneyCode", "ROEPayPeriodRule", "ROEReasonCode"):
        apps.get_model("roe", name).objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [("roe", "0001_roe_reference_and_roe")]

    operations = [migrations.RunPython(forwards, backwards)]
