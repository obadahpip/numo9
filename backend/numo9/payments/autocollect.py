"""Automatic collection of approved invoices from the payment method on file (P-04-T07, T08).

**When.** ``on_invoice_approved`` (a ``sales.posting.APPROVAL_LISTENERS`` entry — every approval
path, recurring invoices (D-04) included): once the approval commits, an invoice whose "collect
automatically" is on (``preferences.collects`` — invoice → recurring invoice → contact →
organisation) gets an ``AutoCollection`` row due today and the charge task is queued. The hourly
tick (``run_due``, Celery beat ``numo9.payments.auto_collect``) retries what is due — a worker
that died, Stripe unreachable, a retry date (T08).

**Charge** (``charge(row, today)``), under a lock of the row and the invoice: nothing when the row
isn't scheduled or not due; stops when the invoice is paid / void (``paid``), auto-collect was
turned off (``turned_off``) or no active mandate is on file (``no_mandate``, PAD preferred over a
card). Otherwise ONE off-session PaymentIntent through the P-02-T05 path
(``intents.create_invoice_intent``: direct charge, metadata, the current revision's balance) with
the customer, the payment method and the PAD mandate, confirmed at once. Its idempotency key is
``mandate:<mandate>:<revision>:<date>`` — unique on ``OnlinePayment`` and sent to Stripe — so a
second tick, a re-delivered task or a restarted worker on the same day finds the payment and
charges nothing more: **at most one charge per invoice revision per day**. The row becomes
``processing``; the P-02 webhooks post the payment (Dr Stripe Clearing / Cr AR) on success, and
``on_success`` marks the collection ``succeeded``. Stripe unreachable → still scheduled (next
tick); refused → ``failures.on_failed_attempt`` (T08).
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from django.db import transaction

from numo9.tenancy.context import org_context

from .errors import GatewayError
from .models import (
    AutoCollection,
    CollectionStatus,
    MandateMethod,
    MandateStatus,
    OnlinePayment,
    OnlinePaymentStatus,
    PaymentMandate,
)

logger = logging.getLogger("numo9.payments")
OPEN = ("approved", "sent", "partially_paid")


def today_of(organisation: Any) -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation)


def active_mandate(contact: Any) -> PaymentMandate | None:
    rows = PaymentMandate.objects.filter(
        contact=contact, status=MandateStatus.ACTIVE, deleted_at__isnull=True
    ).exclude(payment_method_id="")
    found: PaymentMandate | None = (
        rows.filter(method=MandateMethod.ACSS_DEBIT).first()
        or rows.filter(method=MandateMethod.CARD).first()
    )
    return found


def schedule(invoice: Any, day: dt.date | None = None) -> AutoCollection | None:
    """The invoice's collection row, due ``day`` (today) — created once."""
    from .preferences import collects

    if invoice.status not in OPEN or not collects(invoice):
        return None
    with org_context(invoice.organisation):
        row: AutoCollection
        row, _created = AutoCollection.objects.get_or_create(
            invoice=invoice,
            defaults={
                "organisation": invoice.organisation,
                "next_attempt_on": day or today_of(invoice.organisation),
            },
        )
        return row


def on_invoice_approved(invoice: Any, user: Any = None) -> None:
    """After the approval commits (a recurring invoice's run row is written in the same
    transaction, after the approval — so "from this recurring invoice" is known only then): the
    collection row, then the charge task. A lost task is harmless: the tick charges the row."""
    organisation, invoice_pk = invoice.organisation, invoice.pk
    transaction.on_commit(lambda: after_approval(invoice_pk, organisation))


def after_approval(invoice_pk: int, organisation: Any) -> None:
    from numo9.sales.models import Invoice

    from .tasks import charge_collection_task

    with org_context(organisation):
        invoice = Invoice.objects.filter(pk=invoice_pk).first()
        row = schedule(invoice) if invoice is not None else None
    if row is not None and row.status == CollectionStatus.SCHEDULED:
        charge_collection_task.delay(row.pk, organisation.pk)


def _stop(row: AutoCollection, reason: str) -> str:
    row.status, row.stop_reason, row.next_attempt_on = CollectionStatus.STOPPED, reason, None
    row.save(update_fields=["status", "stop_reason", "next_attempt_on", "updated_at"])
    return f"stopped:{reason}"


def charge(row_pk: int, organisation: Any, today: dt.date | None = None) -> str:
    """One attempt for the collection (module docstring); returns what happened."""
    from .intents import _locked_balance, create_invoice_intent, payable_gateway
    from .preferences import collects

    day = today or today_of(organisation)
    with org_context(organisation), transaction.atomic():
        row = AutoCollection.objects.select_for_update().filter(pk=row_pk).first()
        if row is None or row.status != CollectionStatus.SCHEDULED:
            return "skipped"
        if row.next_attempt_on is not None and row.next_attempt_on > day:
            return "not_due"
        invoice, balance, revision = _locked_balance(row.invoice)
        if invoice.status not in OPEN or balance <= 0 or revision is None:
            return _stop(row, "paid")
        if not collects(invoice):
            return _stop(row, "turned_off")
        mandate = active_mandate(invoice.contact)
        if mandate is None:
            return _stop(row, "no_mandate")
        gateway = payable_gateway(organisation)
        if gateway is None:
            return "unavailable"  # stays scheduled: the next tick tries again
        key = f"mandate:{mandate.public_id}:{revision.public_id}:{day.isoformat()}"
        if OnlinePayment.objects.filter(idempotency_key=key).exists():
            return "already_charged_today"
        try:
            payment, _intent = create_invoice_intent(
                gateway,
                invoice,
                revision,
                balance,
                balance,
                key,
                methods=[mandate.method],
                off_session={
                    "customer": mandate.stripe_customer_id,
                    "payment_method": mandate.payment_method_id,
                    "mandate": mandate.mandate_id,
                    "off_session": True,
                },
                mandate=mandate,
            )
        except GatewayError as error:
            if not error.reachable:
                logger.info("payments.autocollect.unreachable", extra={"collection": row_pk})
                return "unreachable"
            from .failures import on_failed_attempt

            row.mandate, row.attempts, row.last_attempt_on = mandate, row.attempts + 1, day
            row.save(update_fields=["mandate", "attempts", "last_attempt_on", "updated_at"])
            on_failed_attempt(row, day, error.reason or str(error))
            return "declined"
        row.mandate, row.attempts, row.last_attempt_on = mandate, row.attempts + 1, day
        row.status, row.last_error = CollectionStatus.PROCESSING, ""
        row.save()
        logger.info(
            "payments.autocollect.charged",
            extra={"collection": row_pk, "payment": str(payment.public_id)},
        )
        return "charged"


def on_success(payment: OnlinePayment) -> None:
    """``invoice_payments.SUCCESS_LISTENERS``: the collection is done."""
    if payment.mandate_id is None:
        return
    AutoCollection.objects.filter(invoice=payment.invoice).exclude(
        status=CollectionStatus.SUCCEEDED
    ).update(status=CollectionStatus.SUCCEEDED, next_attempt_on=None, last_error="")


def run_due(today: dt.date | None = None) -> dict[str, int]:
    """The tick: every connected organisation's due collections, on its own date."""
    from .models import PaymentGatewayAccount

    counts: dict[str, int] = {}
    gateways = PaymentGatewayAccount.objects.filter(
        organisation__isnull=False, disconnected_at__isnull=True
    ).select_related("organisation")
    for gateway in gateways:
        organisation = gateway.organisation
        day = today or today_of(organisation)
        with org_context(organisation):
            due = list(
                AutoCollection.objects.filter(
                    status=CollectionStatus.SCHEDULED, next_attempt_on__lte=day
                ).values_list("pk", flat=True)
            )
        for pk in due:
            outcome = charge(pk, organisation, day).split(":")[0]
            counts[outcome] = counts.get(outcome, 0) + 1
    return counts


def register() -> None:
    from numo9.sales.posting import APPROVAL_LISTENERS

    from .invoice_payments import SUCCESS_LISTENERS

    if on_invoice_approved not in APPROVAL_LISTENERS:
        APPROVAL_LISTENERS.append(on_invoice_approved)
    if on_success not in SUCCESS_LISTENERS:
        SUCCESS_LISTENERS.append(on_success)


__all__ = ["OnlinePaymentStatus", "charge", "on_invoice_approved", "run_due", "schedule"]
