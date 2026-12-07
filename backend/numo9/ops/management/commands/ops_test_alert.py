"""``manage.py ops_test_alert`` — the alert drill switch from the server shell (S-04-T13).

    docker compose exec backend python manage.py ops_test_alert --minutes 15   # raise
    docker compose exec backend python manage.py ops_test_alert --clear        # clear
    docker compose exec backend python manage.py ops_test_alert --status

Same switch as ``POST/DELETE /api/v1/platform/ops/test-alert`` (``numo9.ops.drill``), audited as
the system (the command), for the drill script ``infra/monitoring/drill/alert_drill.sh``.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.ops import drill


class Command(BaseCommand):
    help = "Raise, clear or show the alert drill's test alert (NUMO9TestAlert)."

    def add_arguments(self, parser: CommandParser) -> None:
        group = parser.add_mutually_exclusive_group()
        group.add_argument("--minutes", type=int, default=None, help="raise it for N minutes")
        group.add_argument("--clear", action="store_true", help="clear it now")
        group.add_argument("--status", action="store_true", help="print the state as JSON")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["clear"]:
            drill.clear_test_alert(None)
            self.stdout.write("test alert cleared")
            return
        if options["status"] or options["minutes"] is None:
            self.stdout.write(json.dumps(drill.current() or {"active": False}))
            return
        try:
            state = drill.raise_test_alert(None, options["minutes"])
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f"test alert raised until {state['expires_at']}")
