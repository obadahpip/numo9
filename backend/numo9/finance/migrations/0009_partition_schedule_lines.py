"""``finance_loanscheduleline`` becomes a parent hash-partitioned by organisation into 16
partitions (FN-02-T03), the layout of the journal lines (ledger 0006, ADR-0003 §5).

Constraint and index names, the ``id`` sequence, the posted-line trigger and the organisation RLS
policy are kept (``numo9.partitioning``); the trigger and the policy apply to every partition.
PostgreSQL only; not reversible (a reverse would rebuild the table again, which no release needs).
"""

from typing import Any

from django.db import migrations


def forwards(apps: Any, schema_editor: Any) -> None:
    if schema_editor.connection.vendor != "postgresql":
        return
    from numo9.finance.partitions import convert_to_partitioned

    with schema_editor.connection.cursor() as cursor:
        convert_to_partitioned(cursor)


class Migration(migrations.Migration):
    dependencies = [("finance", "0008_schedule_versions")]

    operations = [migrations.RunPython(forwards, migrations.RunPython.noop, elidable=False)]
