"""Storing Connect events once (P-01-T06): ``record_event(event)``.

``INSERT … ON CONFLICT (event_id) DO NOTHING``: a duplicate ``event_id`` — Stripe re-delivers an
event until it gets a 2xx, the Stripe CLI replays one, an attacker re-posts a captured one —
inserts nothing and returns the row already stored with ``created=False``, so it is never
processed again. The event is matched to the active gateway account of its ``account``
(``acct_…``) when Numo9 knows it.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import transaction

from .models import ConnectEvent, PaymentGatewayAccount


class MalformedEvent(ValueError):
    """Not a Stripe event: no ``evt_`` id, type or created time."""


def _created(value: Any) -> dt.datetime:
    try:
        return dt.datetime.fromtimestamp(int(value), tz=dt.UTC)
    except (TypeError, ValueError, OverflowError) as error:
        raise MalformedEvent("created") from error


def gateway_of(account: str) -> PaymentGatewayAccount | None:
    if not account:
        return None
    return (
        PaymentGatewayAccount.objects.filter(stripe_account_id=account)
        .order_by("disconnected_at", "-created_at")
        .first()
    )


def record_event(event: dict[str, Any]) -> tuple[ConnectEvent, bool]:
    """Store the event unless its ``event_id`` is already stored; ``(row, created)``."""
    event_id = str(event.get("id") or "")
    event_type = str(event.get("type") or "")
    if not event_id.startswith("evt_") or not event_type:
        raise MalformedEvent("id/type")
    account = str(event.get("account") or "")
    row = ConnectEvent(
        event_id=event_id,
        type=event_type,
        account=account,
        payload=event,
        stripe_created=_created(event.get("created")),
        livemode=bool(event.get("livemode", False)),
        gateway=gateway_of(account),
    )
    with transaction.atomic():
        inserted = ConnectEvent.objects.bulk_create([row], ignore_conflicts=True)
        stored = ConnectEvent.objects.get(event_id=event_id)
    created = bool(inserted) and stored.public_id == row.public_id
    return stored, created
