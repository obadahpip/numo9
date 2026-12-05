"""GIFI schedule (100 / 125) and sign on every code (G-07-T01), filled from the code's range and
section (``numo9.ledger.gifi.schedule_of`` / ``sign_of``)."""

from typing import Any

from django.db import migrations, models


def fill(apps: Any, schema_editor: Any) -> None:
    from numo9.ledger.gifi import fill_attributes

    fill_attributes(apps)


class Migration(migrations.Migration):
    dependencies = [
        ("ledger", "0030_disposal_roles"),
    ]

    operations = [
        migrations.AddField(
            model_name="gificode",
            name="schedule",
            field=models.PositiveSmallIntegerField(
                choices=[
                    (100, "Schedule 100 — Balance sheet"),
                    (125, "Schedule 125 — Income statement"),
                ],
                db_default=0,
                default=0,
                verbose_name="schedule",
            ),
        ),
        migrations.AddField(
            model_name="gificode",
            name="sign",
            field=models.SmallIntegerField(db_default=1, default=1, verbose_name="sign"),
        ),
        migrations.AddConstraint(
            model_name="gificode",
            constraint=models.CheckConstraint(
                condition=models.Q(("sign__in", (1, -1))), name="ledger_gifi_sign_valid"
            ),
        ),
        # Reverse: nothing to undo (the columns are dropped).
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
