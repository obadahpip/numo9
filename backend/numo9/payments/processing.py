"""Processing stored Connect events (P-01-T06): handlers by event type, exactly once.

``process_event(pk)`` (the Celery task ``numo9.payments.process_connect_event``):

- locks the event row; an event already processed is skipped (a re-delivered task, the same event
  queued twice, a replay) — handlers run **once** per event id;
- an event of an account Numo9 doesn't know (no gateway) is recorded as processed and ignored;
- calls the handler registered for its type (``register_handler``: P-01-T07 accounts, T09
  payouts, P-02 payment intents …) inside the event's transaction, in the organisation's tenant
  context when the gateway belongs to one; a type without handler is recorded as processed
  (Stripe sends more types than Numo9 needs);
- on success sets ``processed_at``; on an error records ``attempts`` and ``error`` (scrubbed) and
  raises ``EventFailed`` — the handler's changes rolled back, the task retries with backoff.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import nullcontext
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.security.scrubbing import scrub_text
from numo9.tenancy.context import org_context

from .metrics import sentry_tags
from .models import ConnectEvent

Handler = Callable[[ConnectEvent], Any]

_handlers: dict[str, Handler] = {}

ERROR_MAX = 2000


def register_handler(*event_types: str) -> Callable[[Handler], Handler]:
    def decorator(handler: Handler) -> Handler:
        for event_type in event_types:
            _handlers[event_type] = handler
        return handler

    return decorator


def handler_for(event_type: str) -> Handler | None:
    return _handlers.get(event_type)


class EventFailed(RuntimeError):
    pass


def process_event(pk: int) -> str:
    """Run the event's handler once; ``processed``, ``skipped``, ``ignored`` or ``unknown``."""
    try:
        with transaction.atomic():
            event = (
                ConnectEvent.objects.select_for_update(of=("self",))
                .select_related("gateway")
                .get(pk=pk)
            )
            if event.processed_at is not None:
                return "skipped"
            handler = handler_for(event.type)
            outcome = "ignored"
            sentry_tags(event)
            if event.gateway is None:
                outcome = "unknown"
            elif handler is not None:
                organisation = event.gateway.organisation
                with org_context(organisation) if organisation is not None else nullcontext():
                    handler(event)
                outcome = "processed"
            ConnectEvent.objects.filter(pk=pk).update(
                processed_at=timezone.now(), attempts=event.attempts + 1, error=""
            )
            return outcome
    except Exception as error:
        message = scrub_text(f"{type(error).__name__}: {error}")[:ERROR_MAX]
        attempts = ConnectEvent.objects.filter(pk=pk).values_list("attempts", flat=True).first()
        ConnectEvent.objects.filter(pk=pk).update(attempts=(attempts or 0) + 1, error=message)
        raise EventFailed(message) from error
