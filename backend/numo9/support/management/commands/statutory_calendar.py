"""``manage.py statutory_calendar`` — the 12-month statutory calendar (T-05H-T31).

    python manage.py statutory_calendar --from 2027-01-01 [--months 12]
    python manage.py statutory_calendar --from 2027-01-01 --write docs/runbook/statutory-calendar.md
    python manage.py statutory_calendar --reminders     # what the daily job does: open due tickets

The calendar is Markdown (published to the client); ``--reminders`` opens the *statutory update*
tickets whose preparation date has come (once per event).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from numo9.support.statutory_calendar import calendar, create_reminders, render_markdown


class Command(BaseCommand):
    help = "Print or write the 12-month statutory calendar; --reminders opens due tickets."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--from", dest="start", help="YYYY-MM-DD (default: today)")
        parser.add_argument("--months", type=int, default=12)
        parser.add_argument("--write", help="Write the Markdown to this file")
        parser.add_argument("--reminders", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["reminders"]:
            made = create_reminders()
            self.stdout.write(f"Opened {len(made)} statutory update ticket(s): {made}")
            return
        try:
            start = (
                dt.date.fromisoformat(options["start"])
                if options["start"]
                else timezone.localdate()
            )
        except ValueError:
            raise CommandError("--from must be YYYY-MM-DD.") from None
        text = render_markdown(calendar(start, options["months"]), start, options["months"])
        if options["write"]:
            Path(options["write"]).write_text(text, encoding="utf-8")
            self.stdout.write(f"Wrote {options['write']}")
        else:
            self.stdout.write(text)
