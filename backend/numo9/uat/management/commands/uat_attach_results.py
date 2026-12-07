"""``manage.py uat_attach_results`` — attach CI test results to UAT rows (T-02-T28).

    manage.py uat_attach_results --junit backend/junit.xml --source pytest \\
        --run-url https://github.com/<repo>/actions/runs/123 --commit <sha> [--run "Phase 5 UAT"]
    … --junit - --source playwright < e2e-junit.xml        # read the report from stdin

Every open run (or the named one) gets the latest result of each test linked to its rows: by the
test file a row's script names ("Automated: `…`") or by the row's ref the test is tagged with
(gap-NN / criterion IDs). Signed runs are left untouched. Run by .github/workflows/uat-evidence.yml
after CI on main.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.uat.evidence import attach, parse_junit
from numo9.uat.models import RunStatus, TestSource, UATRun


class Command(BaseCommand):
    help = "Attach CI test results (JUnit XML) to the UAT rows they prove."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--junit", action="append", required=True, help="JUnit XML file; '-' for stdin."
        )
        parser.add_argument("--source", required=True, choices=TestSource.values)
        parser.add_argument("--run-url", default="", help="Link to the CI run.")
        parser.add_argument("--commit", default="", help="Commit the results are for.")
        parser.add_argument("--run", default="", help="UAT run name (default: every open run).")

    def handle(self, *args: Any, **options: Any) -> None:
        cases = []
        for name in options["junit"]:
            try:
                if name == "-":
                    cases += parse_junit(sys.stdin.buffer, options["source"])
                else:
                    with Path(name).open("rb") as stream:
                        cases += parse_junit(stream, options["source"])
            except (OSError, ValueError, SyntaxError) as error:
                raise CommandError(f"Can't read {name}: {error}") from error
        runs = UATRun.objects.filter(status=RunStatus.OPEN)
        if options["run"]:
            runs = UATRun.objects.filter(name=options["run"])
            if not runs.exists():
                raise CommandError(f"No UAT run named {options['run']!r}.")
        result = attach(cases, runs, run_url=options["run_url"], commit=options["commit"])
        self.stdout.write(
            f"{result.cases} test results; {result.linked} links to {result.rows} rows in "
            f"{len(result.runs)} open run(s): {', '.join(result.runs) or '—'}."
        )
