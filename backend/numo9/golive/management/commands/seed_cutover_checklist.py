"""``manage.py seed_cutover_checklist`` — the cut-over checklist from the runbook (T-05-T02).

    python manage.py seed_cutover_checklist --write   # regenerate steps.json from the runbook
    python manage.py seed_cutover_checklist --check   # CI: steps.json equals the runbook's table
    python manage.py seed_cutover_checklist           # upsert the checklist steps by id

Seeding keeps each step's status, times and owner; texts and planned minutes follow the runbook.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.golive.checklist import STEPS_FILE, render_steps, seed


class Command(BaseCommand):
    help = "Seed the cut-over checklist from the runbook (or --write / --check steps.json)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--write", action="store_true")
        parser.add_argument("--check", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["write"] or options["check"]:
            text = render_steps()
            if options["check"]:
                current = STEPS_FILE.read_text(encoding="utf-8") if STEPS_FILE.exists() else ""
                if current != text:
                    raise CommandError(
                        "numo9/golive/steps.json differs from docs/runbook/cutover.md: run "
                        "`python manage.py seed_cutover_checklist --write`."
                    )
                self.stdout.write("Cut-over steps are in step with the runbook.")
                return
            STEPS_FILE.write_text(text, encoding="utf-8")
            self.stdout.write(f"wrote {STEPS_FILE}")
            return
        result = seed()
        self.stdout.write(
            f"Cut-over checklist: {len(result['added'])} added, {len(result['updated'])} "
            f"updated"
            + (
                f"; not in the runbook any more: {', '.join(result['orphaned'])}"
                if result["orphaned"]
                else ""
            )
        )
