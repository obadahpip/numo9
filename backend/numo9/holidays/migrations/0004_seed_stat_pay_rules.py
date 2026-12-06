"""Seed the 2026 statutory holiday pay rules (N-13-T03) from data/stat_pay_rules.json: ON, BC, AB,
QC (+ commission), NS, MB, SK and federal (+ commission).

Idempotent (``numo9.holidays.seed.seed_stat_pay_rules``); every seeded rule is
``client_confirmed = False``.
"""

from typing import Any

from django.db import migrations


def forwards(apps: Any, schema_editor: Any) -> None:
    from numo9.holidays.seed import seed_stat_pay_rules

    seed_stat_pay_rules(apps.get_model("holidays", "StatPayRule"))


def backwards(apps: Any, schema_editor: Any) -> None:
    apps.get_model("holidays", "StatPayRule").objects.filter(client_confirmed=False).delete()


class Migration(migrations.Migration):
    dependencies = [("holidays", "0003_stat_pay_rule")]

    operations = [migrations.RunPython(forwards, backwards)]
