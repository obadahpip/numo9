"""``manage.py uat_seed`` — create or refresh a UAT run from the Plan and the UAT scripts
(T-02-T02).

    manage.py uat_seed --name "Phase 5 UAT" --phase 5 [--environment staging]
                       [--plan docs/Numo9_Project_Plan.md] [--scripts docs/uat]
                       [--phase-plans docs/phase_plans] [--check]

One row per Plan §3 acceptance criterion, per §4 gap row and per script-defined row; scripts'
steps / test data / expected result copied onto the rows. Idempotent: re-running adds 0 rows.
``--check`` fails (exit 1) when a row has no script — the CI guard that every criterion is
scripted.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.uat.models import Environment
from numo9.uat.scripts import ScriptError
from numo9.uat.seed import DOCS, seed_run


class Command(BaseCommand):
    help = "Create or refresh a UAT run: one row per Plan criterion, gap row and script row."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--name", required=True, help='Run name, e.g. "Phase 5 UAT".')
        parser.add_argument("--phase", type=int, required=True, choices=range(10))
        parser.add_argument("--environment", default="staging", choices=Environment.values)
        parser.add_argument("--plan", type=Path, default=DOCS / "Numo9_Project_Plan.md")
        parser.add_argument("--scripts", type=Path, default=DOCS / "uat")
        parser.add_argument("--phase-plans", type=Path, default=DOCS / "phase_plans")
        parser.add_argument(
            "--check", action="store_true", help="Fail when a row has no UAT script."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["plan"].is_file():
            raise CommandError(f"Plan not found: {options['plan']}")
        try:
            result = seed_run(
                options["name"],
                phase=options["phase"],
                environment=options["environment"],
                plan_path=options["plan"],
                scripts_dir=options["scripts"],
                phase_plans_dir=options["phase_plans"],
            )
        except ScriptError as error:
            raise CommandError(str(error)) from error
        rows = result.run.rows.count()
        self.stdout.write(
            f"{result.run.name}: {rows} rows — {result.created} created, {result.updated} "
            f"updated, {result.unchanged} unchanged; {result.skipped_later_phase} left out "
            f"(later phase); {len(result.unscripted)} without a script."
        )
        if result.orphans:
            self.stdout.write(f"Not in the Plan or scripts any more: {', '.join(result.orphans)}")
        if options["check"] and result.unscripted:
            raise CommandError(f"Rows without a UAT script: {', '.join(result.unscripted)}")
