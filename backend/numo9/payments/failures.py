"""Failed automatic collections (P-04-T07; the retry policy and notices are P-04-T08).

``on_failed_attempt(row, day, message)`` — an attempt was refused (a declined card when the intent
was created, or ``payment_intent.payment_failed`` of a debit): the collection stops."""

from __future__ import annotations

import datetime as dt

from .models import AutoCollection, CollectionStatus


def on_failed_attempt(row: AutoCollection, day: dt.date, message: str) -> None:
    row.status, row.next_attempt_on = CollectionStatus.STOPPED, None
    row.last_error, row.stop_reason = message[:255], "failed"
    row.save(update_fields=["status", "next_attempt_on", "last_error", "stop_reason", "updated_at"])
