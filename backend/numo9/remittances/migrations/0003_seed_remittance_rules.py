"""Seed the CRA remittance rules (N-07-T03) from data/remittance_rules.json.

Idempotent (``numo9.remittances.seed.seed_rules``); every seeded rule is ``client_confirmed =
False``.
"""

from typing import Any

from django.db import migrations


def forwards(apps: Any, schema_editor: Any) -> None:
    from numo9.remittances.seed import seed_rules

    seed_rules(apps.get_model("remittances", "RemittanceRule"))


def backwards(apps: Any, schema_editor: Any) -> None:
    apps.get_model("remittances", "RemittanceRule").objects.filter(client_confirmed=False).delete()


class Migration(migrations.Migration):
    dependencies = [("remittances", "0002_remittance_rule")]

    operations = [migrations.RunPython(forwards, backwards)]
