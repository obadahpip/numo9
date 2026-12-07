"""Status updates from the provider (G-09-T16) — the P-06 poller and webhook move payments.

``on_provider_status(change)`` is registered with ``numo9.taxproviders.interface.
add_status_listener`` (``TaxPaymentsConfig.ready``): every provider status change of a tracked
payment (``StatusChange`` — poller, webhook, an action) finds the tax payment by its
**idempotency key** (the key the provider was given) and moves it:

- *confirmed* → **confirmed** with the provider's confirmation number (the reference when the
  provider gives none) and the payment date (today, the organisation's) — then the
  ``AFTER_CONFIRMED`` hooks run (posting, G-09-T17);
- *failed* → **failed** with the provider's reason; *cancelled* → cancelled; *needs review* →
  needs review; *submitted* → submitted.

The event's source says where it came from (status check, provider notification, person). A
change for a payment that is already final changes nothing (the state machine: final statuses
are final; the same status is a no-op), so a replayed webhook after a poll posts nothing twice.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import EventSource, PaymentStatus, TaxPayment
from .provider_route import apply_provider_status
from .states import transition

SOURCES = {"poll": EventSource.POLLER, "webhook": EventSource.WEBHOOK, "action": EventSource.PERSON}

#: Called with the payment once it is confirmed (posting registers here, G-09-T17).
AFTER_CONFIRMED: list[Callable[[TaxPayment], Any]] = []


def confirm(
    payment: TaxPayment,
    confirmation_no: str,
    *,
    source: str = EventSource.PROVIDER,
    actor: Any = None,
    payment_date: Any = None,
) -> TaxPayment:
    """→ confirmed with the confirmation number and the payment date, then the hooks."""
    from numo9.contacts.models import organisation_today

    if payment.status == PaymentStatus.CONFIRMED:
        return payment
    day = payment_date or payment.payment_date or organisation_today(payment.organisation)
    confirmed = transition(
        payment,
        PaymentStatus.CONFIRMED,
        source=source,
        actor=actor,
        data={"confirmation_no": confirmation_no, "payment_date": day.isoformat()},
        confirmation_no=confirmation_no[:60],
        payment_date=day,
    )
    for hook in list(AFTER_CONFIRMED):
        hook(confirmed)
    return confirmed


def on_provider_status(change: Any) -> None:
    """``StatusChange`` → the tax payment's status (module docstring)."""
    payment = (
        TaxPayment._base_manager.select_related("organisation", "obligation")
        .filter(
            organisation_id=change.organisation_id,
            idempotency_key=change.idempotency_key,
            deleted_at__isnull=True,
        )
        .first()
    )
    if payment is None or payment.is_final:
        return
    source = SOURCES.get(change.source, EventSource.PROVIDER)
    with org_context(payment.organisation):
        if change.status == "confirmed":
            confirm(payment, change.confirmation_no or change.ref, source=source)
            return
        apply_provider_status(
            payment,
            change.status,
            ref=change.ref,
            raw=change.raw_status,
            reason=change.failure_reason
            or (
                _("The provider reported the payment as failed.")
                if change.status == "failed"
                else ""
            ),
            source=source,
        )
