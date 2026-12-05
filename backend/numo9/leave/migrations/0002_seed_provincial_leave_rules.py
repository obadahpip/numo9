"""Seed the provincial / federal leave rules (M-03-T02) from data/provincial_leave_rules.json.

Idempotent (``numo9.leave.seed.seed_rules``); every seeded rule is ``client_confirmed = False``.
"""

from typing import Any

from django.db import migrations


def forwards(apps: Any, schema_editor: Any) -> None:
    from numo9.leave.seed import seed_rules

    seed_rules(apps.get_model("leave", "ProvincialLeaveRule"))


def backwards(apps: Any, schema_editor: Any) -> None:
    apps.get_model("leave", "ProvincialLeaveRule").objects.filter(client_confirmed=False).delete()


class Migration(migrations.Migration):
    dependencies = [("leave", "0001_provincial_leave_rule")]

    operations = [migrations.RunPython(forwards, backwards)]
