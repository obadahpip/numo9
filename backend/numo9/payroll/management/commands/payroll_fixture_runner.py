"""``manage.py payroll_fixture_runner`` — run the CRA payroll fixtures (N-04-T22).

manage.py payroll_fixture_runner                 # every CRA scenario (tests/fixtures/…/payroll)
manage.py payroll_fixture_runner path/a.json dir # given files / directories
manage.py payroll_fixture_runner --strict        # scenarios pending PDOC capture fail too
manage.py payroll_fixture_runner --only qc_      # scenarios whose id contains the text
manage.py payroll_fixture_runner --verbose       # every line, also of passing scenarios

Prints the diff table (expected vs actual per line) and exits non-zero on any cent difference,
an invalid file or an engine error — and, with ``--strict``, on any scenario not compared.
Needs the payroll editions of the pay dates in the database (``load_payroll_edition``).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.payroll import fixture_runner


class Command(BaseCommand):
    help = (
        "Run the CRA payroll fixture scenarios through the statutory engine and print the diff "
        "table; fail on any cent difference (N-04-T22)."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "paths", nargs="*", help="Scenario files or directories (default: the CRA fixtures)."
        )
        parser.add_argument(
            "--strict",
            action="store_true",
            help="Fail when a scenario is not compared (pending PDOC capture).",
        )
        parser.add_argument("--only", default="", help="Only scenarios whose id contains this.")
        parser.add_argument(
            "--verbose", action="store_true", help="Show every line of passing scenarios too."
        )

    def handle(self, *args: Any, **options: Any) -> None:
        paths = [Path(p) for p in options["paths"]]
        files = fixture_runner.discover(paths)
        if options["only"]:
            files = [f for f in files if options["only"] in f.stem]
        if not files:
            raise CommandError("No payroll fixture scenario found.")
        report = fixture_runner.run(files)
        for line in fixture_runner.render(report, verbose=options["verbose"]):
            self.stdout.write(line)
        if report.failed:
            raise CommandError(
                f"{report.count(fixture_runner.FAIL)} scenario(s) differ from the expected "
                f"values, {report.count(fixture_runner.ERROR)} error(s)."
            )
        if options["strict"] and report.pending:
            raise CommandError(
                f"--strict: {report.count(fixture_runner.NOT_COMPARED)} scenario(s) not "
                "compared — expected values pending PDOC capture (docs/payroll/pdoc-capture.md)."
            )
