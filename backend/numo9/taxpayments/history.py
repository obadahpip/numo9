"""The payment's status history (G-09-T09): ``log_event`` writes one append-only
``TaxPaymentEvent`` per status change; ``timeline(payment)`` reads them oldest first (what the
payment detail's status timeline shows, G-09-T31). The state machine (``states``) calls
``log_event`` for every transition, so the history equals the transitions."""

from __future__ import annotations

from typing import Any

from numo9.tenancy.context import org_context

from .models import EventSource, TaxPayment, TaxPaymentEvent


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def log_event(
    payment: TaxPayment,
    from_status: str,
    to_status: str,
    *,
    source: str = EventSource.SYSTEM,
    actor: Any = None,
    note: str = "",
    data: dict[str, Any] | None = None,
) -> TaxPaymentEvent:
    with org_context(payment.organisation):
        event = TaxPaymentEvent(
            organisation=payment.organisation,
            payment=payment,
            from_status=from_status or "",
            to_status=to_status,
            source=source,
            actor=_person(actor),
            note=(note or "")[:300],
            data=data or {},
        )
        event.save()
        return event


def timeline(payment: TaxPayment) -> list[TaxPaymentEvent]:
    with org_context(payment.organisation):
        return list(
            TaxPaymentEvent.objects.filter(payment=payment)
            .select_related("actor")
            .order_by("created_at", "id")
        )
