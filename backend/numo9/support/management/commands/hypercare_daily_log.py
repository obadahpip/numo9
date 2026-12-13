"""``manage.py hypercare_daily_log`` — the daily hypercare log (T-05H-T16).

    python manage.py hypercare_daily_log --date 2026-11-10 --org <id> --org <id> \\
        --window 1 --day 1 [--out daily-log.md]

Markdown with the template's sections (docs/runbook/hypercare-templates.md#daily-log): summary,
tickets with SLA clocks, alerts, the nightly integrity run, the exceptions engine of the given
organisations (every active organisation when none is given), notes for people. ``--date``
is an Eastern-time day (default: today in Toronto).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from numo9.support.daily_log import daily_log
from numo9.support.sla import ET
from numo9.tenancy.models import Organisation, OrganisationStatus


class Command(BaseCommand):
    help = "Generate the daily hypercare log (Markdown) for an Eastern-time day (T-05H-T16)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--date", help="YYYY-MM-DD (Eastern time); default today")
        parser.add_argument("--org", action="append", default=[], help="Organisation public id")
        parser.add_argument("--window", default="", help="Hypercare window (1 or 2)")
        parser.add_argument("--day", default="", help="Day of the window (1–5)")
        parser.add_argument("--out", help="Write to this file instead of the screen")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            day = (
                dt.date.fromisoformat(options["date"])
                if options["date"]
                else timezone.now().astimezone(ET).date()
            )
        except ValueError:
            raise CommandError("--date must be YYYY-MM-DD.") from None
        if options["org"]:
            organisations = list(Organisation.objects.filter(public_id__in=options["org"]))
            if len(organisations) != len(set(options["org"])):
                raise CommandError("Unknown organisation id.")
        else:
            organisations = list(
                Organisation.objects.filter(status=OrganisationStatus.ACTIVE).order_by("name")
            )
        text = daily_log(day, organisations, window=options["window"], number=options["day"])
        if options["out"]:
            Path(options["out"]).write_text(text, encoding="utf-8")
            self.stdout.write(f"Wrote {options['out']}")
        else:
            self.stdout.write(text)
