"""``manage.py warranty_report --month YYYY-MM`` — the monthly warranty report (T-05H-T36).

    python manage.py warranty_report --month 2027-01 --warranty-month 2 --out report-2027-01.md

Markdown with the template's sections (docs/runbook/hypercare-templates.md#monthly-warranty-report):
defects by severity, SLA compliance, statutory updates done and upcoming, warranty adjustments
delivered and decided, risks, notes for people.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.support.warranty_report import warranty_report


class Command(BaseCommand):
    help = "Generate the monthly warranty report (Markdown) for an Eastern-time month."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--month", required=True, help="YYYY-MM")
        parser.add_argument("--warranty-month", default="", help="Month of the warranty (1–12)")
        parser.add_argument("--out", help="Write to this file instead of the screen")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            month = dt.date.fromisoformat(f"{options['month']}-01")
        except ValueError:
            raise CommandError("--month must be YYYY-MM.") from None
        text = warranty_report(month, warranty_month=options["warranty_month"])
        if options["out"]:
            Path(options["out"]).write_text(text, encoding="utf-8")
            self.stdout.write(f"Wrote {options['out']}")
        else:
            self.stdout.write(text)
