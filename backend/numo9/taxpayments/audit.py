"""Audit of tax payments (G-09-T26, A-04) — every action on a payment in the audit log.

``record_event(payment, event)`` — called by ``history.log_event`` for every status change (the
state machine writes one ``TaxPaymentEvent`` per transition), in the same transaction, on the
payment (so the audit viewer shows the payment's whole chain):

======================================  ==============================================
action                                  when
======================================  ==============================================
``taxpayments.payment.initiated``       created initiated or awaiting approval (Pay)
``taxpayments.payment.scheduled``       created scheduled (pay later)
``taxpayments.payment.recorded``        the assisted route's "I've paid — record it"
``taxpayments.payment.approved``        awaiting approval → initiated
``taxpayments.payment.sent``            scheduled → initiated (its day came)
``taxpayments.payment.initiated_again`` needs review → initiated
``taxpayments.payment.cancelled``       cancelled
``taxpayments.payment.confirmed``       confirmed (provider, bank file, record)
``taxpayments.payment.submitted`` /     the provider's moves
``.failed`` / ``.needs_review``
======================================  ==============================================

The actor is the person (``event.actor``), else the request's or job's actor (A-04 audit
context: "System: <job>" for the poller); the IP address, User-Agent and request id come from the
request (``AuditContextMiddleware``). ``changes`` holds the status change; ``meta`` the amount,
route, obligation, source, note and the event's data (provider reference, confirmation number,
failure reason — never the idempotency key).

``ACTIONS`` (labels, EN / FR) and ``SCOPE_TYPES`` are registered in ``TaxPaymentsConfig.ready``:
labelled events and ``?scope=tax_payments`` in the audit viewer.
"""

from __future__ import annotations

from typing import Any

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

ACTIONS: dict[str, Promise] = {
    "taxpayments.payment.initiated": _("Tax payment started"),
    "taxpayments.payment.scheduled": _("Tax payment scheduled"),
    "taxpayments.payment.recorded": _("Tax payment recorded (paid on the agency's site)"),
    "taxpayments.payment.approved": _("Tax payment approved"),
    "taxpayments.payment.sent": _("Scheduled tax payment sent"),
    "taxpayments.payment.submitted": _("Tax payment submitted"),
    "taxpayments.payment.confirmed": _("Tax payment confirmed"),
    "taxpayments.payment.failed": _("Tax payment failed"),
    "taxpayments.payment.cancelled": _("Tax payment cancelled"),
    "taxpayments.payment.needs_review": _("Tax payment needs review"),
    "taxpayments.payment.initiated_again": _("Tax payment started again"),
}

SCOPE_TYPES: tuple[str, ...] = ("taxpayments.TaxPayment", "taxpayments.ProvincialPayrollTax")


def audit_action(route: str, from_status: str, to_status: str) -> str:
    """The audit action of a status change (module docstring)."""
    if not from_status:
        if route == "assisted":
            return "taxpayments.payment.recorded"
        if to_status == "scheduled":
            return "taxpayments.payment.scheduled"
        return "taxpayments.payment.initiated"
    if from_status == "awaiting_approval" and to_status == "initiated":
        return "taxpayments.payment.approved"
    if from_status == "scheduled" and to_status == "initiated":
        return "taxpayments.payment.sent"
    if to_status == "initiated":
        return "taxpayments.payment.initiated_again"
    return f"taxpayments.payment.{to_status}"


def record_event(payment: Any, event: Any) -> Any:
    from numo9.audit.service import record

    data = {key: value for key, value in (event.data or {}).items() if key != "key"}
    return record(
        audit_action(payment.route, event.from_status, event.to_status),
        obj=payment,
        organisation=payment.organisation,
        changes={"status": [event.from_status or None, event.to_status]},
        meta={
            "amount": f"{payment.amount:.2f}",
            "route": payment.route,
            "obligation": str(payment.obligation.public_id),
            "source": event.source,
            "note": event.note,
            **data,
        },
        actor=event.actor,
    )
