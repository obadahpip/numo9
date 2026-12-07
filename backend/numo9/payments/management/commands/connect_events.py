"""``manage.py connect_events`` — look at and retry stored Connect events (P-01-T06; runbook
"Stripe webhook failures", P-01-T20).

    manage.py connect_events                  # the unprocessed events (oldest first)
    manage.py connect_events --retry          # queue every unprocessed event again
    manage.py connect_events --event evt_…    # process one event now, in this process

Processing stays idempotent: an event already processed is skipped.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.payments.models import ConnectEvent
from numo9.payments.processing import EventFailed, process_event


class Command(BaseCommand):
    help = "List, retry or process stored Stripe Connect webhook events."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--retry", action="store_true", help="Queue every unprocessed event")
        parser.add_argument("--event", default="", help="Process this event id now")

    def handle(self, *args: Any, **options: Any) -> None:
        from numo9.payments.tasks import process_connect_event

        if options["event"]:
            row = ConnectEvent.objects.filter(event_id=options["event"]).first()
            if row is None:
                raise CommandError(f"No stored event {options['event']}.")
            try:
                outcome = process_event(row.pk)
            except EventFailed as error:
                raise CommandError(f"{row.event_id} failed: {error}") from error
            self.stdout.write(f"{row.event_id} {row.type}: {outcome}")
            return
        pending = ConnectEvent.objects.filter(processed_at__isnull=True).order_by("stripe_created")
        for row in pending:
            self.stdout.write(
                f"{row.event_id} {row.type} {row.account or '-'} attempts={row.attempts} "
                f"{row.error[:120]}"
            )
            if options["retry"]:
                process_connect_event.delay(row.pk)
        count = pending.count()
        verb = "queued" if options["retry"] else "unprocessed"
        self.stdout.write(f"{count} event(s) {verb}")
