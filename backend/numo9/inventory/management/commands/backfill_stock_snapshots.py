"""H-10-T02 — build the daily stock snapshots of the past from the stock movements.

    python manage.py backfill_stock_snapshots                       # every organisation
    python manage.py backfill_stock_snapshots --org <public id> --from 2025-01-01 --to 2026-11-30

Default range: each organisation's first movement through its local yesterday. Month by month,
newest first, one transaction per month (``numo9.inventory.snapshots.backfill``); rows older than
the three-year daily retention are written for month-ends only. Safe to run again: a month is
replaced, never duplicated.
"""

from __future__ import annotations

import datetime as dt
import time
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.inventory.snapshots import backfill, organisations_with_stock


def _date(value: str | None, name: str) -> dt.date | None:
    if value is None:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise CommandError(f"--{name}: enter a date as YYYY-MM-DD") from None


class Command(BaseCommand):
    help = "Build the daily stock snapshots of the past from the stock movements (H-10-T02)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org", help="Public id of one organisation (default: all)")
        parser.add_argument("--from", dest="date_from", help="First date (YYYY-MM-DD)")
        parser.add_argument("--to", dest="date_to", help="Last date (YYYY-MM-DD)")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.tenancy.models import Organisation

        date_from = _date(options.get("date_from"), "from")
        date_to = _date(options.get("date_to"), "to")
        if date_from and date_to and date_to < date_from:
            raise CommandError("--to is before --from")
        if options.get("org"):
            found = Organisation.objects.filter(public_id=options["org"]).first()
            if found is None:
                raise CommandError("No organisation with that public id.")
            organisations = [found]
        else:
            organisations = organisations_with_stock()
        for organisation in organisations:
            started = time.monotonic()
            rows = backfill(organisation, date_from, date_to)
            self.stdout.write(
                f"{organisation.name}: {rows} snapshot rows "
                f"in {int((time.monotonic() - started) * 1000)} ms"
            )
