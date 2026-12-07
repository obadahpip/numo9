"""The tax payment state machine (G-09-T10) — the one way a payment's status changes.

``TRANSITIONS`` (docs/specs/tax-payments-accounting-rules.md §4):

==================  =====================================================================
from                to
==================  =====================================================================
awaiting_approval   initiated (approved), cancelled
scheduled           initiated (the day comes), cancelled, needs_review (amount changed)
initiated           submitted, confirmed, failed, cancelled, needs_review
submitted           confirmed, failed, cancelled (if the provider allows), needs_review
needs_review        initiated, submitted, confirmed, failed, cancelled
confirmed / failed / cancelled — final: nothing
==================  =====================================================================

``transition(payment, to, *, source, actor=None, note="", data=None, **fields)`` — under a row
lock: refuses a transition not in the table (``taxpayments.payment.transition``, naming both
statuses), checks the guards — *confirmed* needs a confirmation number
(``taxpayments.payment.confirmation``), *failed* keeps a reason (a default sentence when none) —,
stamps ``submitted_at`` / ``confirmed_at``, saves the given fields and writes the
``TaxPaymentEvent`` (G-09-T09). Moving to the same status is a no-op (a replayed provider status)
and returns the payment unchanged, with no event.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .history import log_event
from .models import EventSource, TaxPayment, TaxPaymentError
from .models import PaymentStatus as S

TRANSITIONS: dict[str, frozenset[str]] = {
    S.AWAITING_APPROVAL: frozenset({S.INITIATED, S.CANCELLED}),
    S.SCHEDULED: frozenset({S.INITIATED, S.CANCELLED, S.NEEDS_REVIEW}),
    S.INITIATED: frozenset({S.SUBMITTED, S.CONFIRMED, S.FAILED, S.CANCELLED, S.NEEDS_REVIEW}),
    S.SUBMITTED: frozenset({S.CONFIRMED, S.FAILED, S.CANCELLED, S.NEEDS_REVIEW}),
    S.NEEDS_REVIEW: frozenset({S.INITIATED, S.SUBMITTED, S.CONFIRMED, S.FAILED, S.CANCELLED}),
    S.CONFIRMED: frozenset(),
    S.FAILED: frozenset(),
    S.CANCELLED: frozenset(),
}


#: Called with the payment after it moves to failed (G-09-T23 registers the failure handling).
AFTER_FAILED: list[Any] = []


def can_move(current: str, to: str) -> bool:
    return to in TRANSITIONS.get(current, frozenset())


def _label(status: str) -> str:
    return str(S(status).label).lower()


def transition(
    payment: TaxPayment,
    to: str,
    *,
    source: str = EventSource.SYSTEM,
    actor: Any = None,
    note: str = "",
    data: dict[str, Any] | None = None,
    **fields: Any,
) -> TaxPayment:
    """Move ``payment`` to ``to`` (module docstring)."""
    with org_context(payment.organisation), transaction.atomic():
        current: TaxPayment = TaxPayment.objects.select_for_update().get(pk=payment.pk)
        if current.status == to:
            return current
        if not can_move(current.status, to):
            raise TaxPaymentError.on(
                "status",
                _("This payment is %(from)s: it can't become %(to)s."),
                "taxpayments.payment.transition",
                **{"from": _label(current.status), "to": _label(to)},
            )
        for field, value in fields.items():
            setattr(current, field, value)
        if to == S.CONFIRMED and not (current.confirmation_no or "").strip():
            raise TaxPaymentError.on(
                "confirmation_no",
                _("A confirmed payment needs its confirmation number."),
                "taxpayments.payment.confirmation",
            )
        if to == S.FAILED and not current.failure_reason:
            current.failure_reason = str(_("The payment didn't go through."))
        now = timezone.now()
        if to == S.SUBMITTED and current.submitted_at is None:
            current.submitted_at = now
        if to == S.CONFIRMED:
            current.confirmed_at = current.confirmed_at or now
            current.submitted_at = current.submitted_at or now
        before = current.status
        current.status = to
        current.save()
        log_event(
            current,
            before,
            to,
            source=source,
            actor=actor,
            note=note,
            data=data
            or {
                key: str(value)
                for key, value in fields.items()
                if key in ("provider_ref", "confirmation_no", "failure_reason")
            },
        )
    if to == S.FAILED:
        for hook in list(AFTER_FAILED):
            hook(current)
    return current
