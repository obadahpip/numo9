"""``manage.py parallel_run_report`` — the parallel-run reconciliation report (T-05-T22).

    python manage.py parallel_run_report gst --period <period public id> --legacy gst.csv \\
        [--explain 103="Legacy rounds per line"] [--out report.csv]
    python manage.py parallel_run_report payroll --run <pay run public id> --legacy register.csv \\
        [--explain "Maya Chen:cpp=CPP2 phase-in"] [--out report.csv]

Prints the comparison (Numo9, legacy, difference, status per row) and exits 1 when a difference
is unexplained. The CSV formats are in ``numo9.golive.parallel_run``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.golive.parallel_run import LegacyFileError, Report, gst_report, payroll_report


def _explanations(values: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for value in values:
        key, sep, text = value.partition("=")
        if not sep or not key.strip() or not text.strip():
            raise CommandError(f"--explain needs KEY=TEXT, not {value!r}.")
        out[key.strip()] = text.strip()
    return out


class Command(BaseCommand):
    help = "Compare Numo9 with the legacy GST/HST return or payroll register (parallel run)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("kind", choices=("gst", "payroll"))
        parser.add_argument("--period", help="Filing period public id (gst)")
        parser.add_argument("--run", help="Pay run public id (payroll)")
        parser.add_argument("--legacy", required=True, type=Path, help="Legacy figures (CSV)")
        parser.add_argument("--explain", action="append", default=[], metavar="KEY=TEXT")
        parser.add_argument("--out", type=Path, help="Write the report as CSV")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.payroll.run_models import PayRun
        from numo9.tax.models import FilingPeriod

        notes = _explanations(options["explain"])
        content = options["legacy"].read_bytes()
        try:
            report: Report
            if options["kind"] == "gst":
                period = FilingPeriod._base_manager.filter(public_id=options["period"]).first()
                if period is None:
                    raise CommandError("Pass --period with a filing period's public id.")
                report = gst_report(period, content, notes)
            else:
                pay_run = PayRun._base_manager.filter(public_id=options["run"]).first()
                if pay_run is None:
                    raise CommandError("Pass --run with a pay run's public id.")
                report = payroll_report(pay_run, content, notes)
        except LegacyFileError as error:
            raise CommandError(f"{options['legacy']}: {error}") from error
        for row in report.rows:
            d = row.as_dict()
            self.stdout.write(
                f"{d['label']:<40} {d['numo9']:>14} {d['legacy']:>14} {d['difference']:>12} "
                f"{d['status']}{' — ' + d['explanation'] if d['explanation'] else ''}"
            )
        if report.unmatched:
            self.stdout.write(f"In one system only: {', '.join(report.unmatched)}")
        if options["out"]:
            options["out"].write_text(report.to_csv(), encoding="utf-8")
        verdict = "RECONCILED" if report.reconciled else "NOT RECONCILED"
        self.stdout.write(f"{report.title}: {verdict}")
        if not report.reconciled:
            raise CommandError("Unexplained differences: explain each one or fix its cause.")
