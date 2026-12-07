"""``manage.py tieout <org> <date>`` (T-01-T51): the tie-out of the organisation's import (its
active batch, else its latest) at a date — the rows that differ and the difference; exit status
1 when it isn't 0.00."""

from __future__ import annotations

import datetime as dt
import sys
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.tenancy.context import org_context
from numo9.xero_import.models import ImportBatch
from numo9.xero_import.tieout import tieout

from ._common import organisation_of


class Command(BaseCommand):
    help = "Compare the Xero trial balances with Numo9's for an organisation's import."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("org", help="Organisation public id or name.")
        parser.add_argument("date", help="YYYY-MM-DD: a trial balance date of the import.")

    def handle(self, *args: Any, **options: Any) -> None:
        organisation = organisation_of(options["org"])
        day = dt.date.fromisoformat(options["date"]).isoformat()
        with org_context(organisation):
            batch = (
                ImportBatch.objects.active().first()
                or ImportBatch.objects.order_by("-created_at").first()
            )
            if batch is None:
                raise CommandError(f"{organisation.name} has no import.")
            result = tieout(batch)
        found = next((d for d in result["dates"] if d["date"] == day), None)
        if found is None:
            dates = ", ".join(d["date"] for d in result["dates"])
            raise CommandError(f"No trial balance at {day}: {dates or 'none'}.")
        for row in found["rows"]:
            if row["difference"] != "0.00":
                self.stdout.write(
                    f"{row['xero_code'] or '·'} {row['name']}: Xero {row['xero']} "
                    f"Numo9 {row['numo9']} difference {row['difference']}"
                )
        self.stdout.write(f"{organisation.name} at {day}: difference {found['difference']}")
        if found["difference"] != "0.00":
            sys.exit(1)
