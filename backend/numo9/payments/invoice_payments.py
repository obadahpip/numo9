"""Invoice payments from Stripe events (P-02-T07, T08, T09).

Handlers of the connected accounts' PaymentIntent events (registered with the Connect event
processor — stored once by event id, run once, in the organisation's tenant context):

- ``payment_intent.succeeded`` → ``record_success``: under a lock of the ``OnlinePayment``, and only
  when it has no customer payment yet (``d05_payment`` — one-to-one), the D-05 payment is posted
  with ``receive_payment`` into the **Stripe Clearing** bank account (Dr Stripe Clearing / Cr AR)
  and allocated to the invoice's **current** revision — the amount it still owes at most (a
  payment that arrives after the invoice was paid another way leaves the rest as the customer's
  credit, D-05); status ``succeeded``, method and the CAD put in clearing are kept. A replayed or
  re-sent event, or two events of one intent, post nothing more.
- ``payment_intent.processing`` → ``processing`` (PAD: AR is not reduced until it succeeds; the
  invoice shows "payment pending", P-02-T08).
- ``payment_intent.payment_failed`` → ``failed`` with Stripe's message (P-02-T08 notifies and, when
  a payment was posted, reverses it).

Seams filled here: the status card's failed counter (``health.FAILED_COUNTERS``) and the
disconnect check's pending payments (``disconnect.PENDING_SOURCES``: processing PAD payments).
"""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from .models import ConnectEvent, OnlinePayment, OnlinePaymentStatus
from .processing import register_handler

logger = logging.getLogger("numo9.payments")
CENT = Decimal("0.01")
FINAL = (OnlinePaymentStatus.SUCCEEDED, OnlinePaymentStatus.REFUNDED, OnlinePaymentStatus.DISPUTED)


def _payment_of(event: ConnectEvent) -> OnlinePayment | None:
    intent = str(event.data_object.get("id") or "")
    if not intent.startswith("pi_"):
        return None
    found: OnlinePayment | None = (
        OnlinePayment.objects.select_for_update()
        .filter(payment_intent_id=intent, gateway_id=event.gateway_id)
        .first()
    )
    return found


def _method(intent: dict[str, Any]) -> tuple[str, str]:
    charge = intent.get("latest_charge")
    details = charge.get("payment_method_details") if isinstance(charge, dict) else None
    if isinstance(details, dict) and details.get("type"):
        kind = str(details["type"])
        info = details.get(kind) or {}
        brand = str(info.get("brand") or info.get("bank_name") or kind).title()
        last4 = str(info.get("last4") or "")
        return kind, (f"{brand} •••• {last4}" if last4 else brand)[:40]
    types = intent.get("payment_method_types") or []
    kind = str(types[0]) if types else ""
    return kind, ""


def _today(organisation: Any) -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation)


def clearing_of(payment: OnlinePayment) -> Any:
    """The Stripe Clearing bank account the payment lands in: the organisation's gateway mapping
    (P-01-T08); a practice's account (P-03) has no mapping — its sales are recorded in its billing
    organisation's own "Stripe Clearing" account (``accounts.clearing_account_of``)."""
    gateway = payment.gateway
    if gateway.clearing_account_id is not None:
        return gateway.clearing_account
    if gateway.practice_id is not None:
        from .accounts import clearing_account_of

        return clearing_account_of(payment.organisation, None, payment.currency)
    raise ValueError("the gateway has no Stripe Clearing account")


def record_success(payment: OnlinePayment, intent: dict[str, Any]) -> OnlinePayment:
    """Post the D-05 payment of a succeeded intent, once (module docstring)."""
    from numo9.sales.current import open_balance
    from numo9.sales.receipts import receive_payment

    if payment.d05_payment_id is not None:
        return payment
    clearing = clearing_of(payment)
    invoice = payment.invoice
    if payment.statement_link_id is not None:
        # D-08-T07: a statement payment pays the open invoices oldest due first
        from .statement_links import statement_plan

        plan = statement_plan(payment)
    else:
        owed = open_balance(invoice)
        allocate = min(payment.amount, owed) if owed > 0 else Decimal("0.00")
        plan = [(invoice, allocate)] if allocate > 0 else []
    charge = intent.get("latest_charge")
    if isinstance(charge, dict):
        payment.charge_id = str(charge.get("id") or "")[:64]
        txn = charge.get("balance_transaction")
        payment.balance_transaction_id = str(
            (txn.get("id") if isinstance(txn, dict) else txn) or ""
        )[:64]
    elif isinstance(charge, str):
        payment.charge_id = charge[:64]
    extra: dict[str, Any] = {}
    for hook in CURRENCY_HOOKS:
        extra = hook(payment, intent) or extra
    posted = receive_payment(
        invoice.contact,
        clearing,
        _today(payment.organisation),
        payment.amount,
        None,
        allocations=plan,
        reference=f"Stripe {payment.payment_intent_id}",
        **extra,
    )
    kind, detail = _method(intent)
    payment.d05_payment = posted
    payment.status = OnlinePaymentStatus.SUCCEEDED
    payment.succeeded_at = timezone.now()
    payment.method = kind or payment.method
    payment.method_detail = detail or payment.method_detail
    bank_amount = getattr(posted, "bank_amount", None)
    payment.clearing_amount = (
        Decimal(bank_amount).quantize(CENT) if bank_amount is not None else Decimal(payment.amount)
    )
    payment.failure_message = ""
    payment.save()
    for listener in SUCCESS_LISTENERS:
        listener(payment)
    return payment


#: ``(payment, intent) → dict | None``: extra ``receive_payment`` arguments (FX, P-02-T09).
CURRENCY_HOOKS: list[Any] = []
#: ``payment → None``: called after a payment is posted (receipt, P-02-T10).
SUCCESS_LISTENERS: list[Any] = []
#: ``(payment, previous status) → None``: called when a payment fails (P-02-T08).
FAILURE_LISTENERS: list[Any] = []


@register_handler("payment_intent.succeeded")
def intent_succeeded(event: ConnectEvent) -> None:
    payment = _payment_of(event)
    if payment is None:
        logger.info("payments.intent.unknown", extra={"event": event.event_id})
        return
    with transaction.atomic():
        record_success(payment, event.data_object)


@register_handler("payment_intent.processing")
def intent_processing(event: ConnectEvent) -> None:
    payment = _payment_of(event)
    if payment is None or payment.status in FINAL:
        return
    kind, detail = _method(event.data_object)
    payment.status = OnlinePaymentStatus.PROCESSING
    payment.method = kind or payment.method
    payment.method_detail = detail or payment.method_detail
    payment.save(update_fields=["status", "method", "method_detail", "updated_at"])


@register_handler("payment_intent.payment_failed")
def intent_failed(event: ConnectEvent) -> None:
    payment = _payment_of(event)
    if payment is None:
        return
    before = payment.status
    error = event.data_object.get("last_payment_error") or {}
    payment.failure_message = str(error.get("message") or "")[:255]
    if before not in FINAL:
        payment.status = OnlinePaymentStatus.FAILED
    payment.save(update_fields=["status", "failure_message", "updated_at"])
    for listener in FAILURE_LISTENERS:
        listener(payment, before)


def failed_since(gateway: Any, since: dt.datetime) -> int:
    if gateway.organisation is None:
        return 0
    from numo9.tenancy.context import org_context

    with org_context(gateway.organisation):
        return OnlinePayment.objects.filter(
            gateway=gateway, status=OnlinePaymentStatus.FAILED, updated_at__gte=since
        ).count()


def processing_payments(gateway: Any) -> tuple[int, Decimal, str]:
    from django.db.models import Count, Sum
    from django.utils.translation import gettext as _

    from numo9.tenancy.context import org_context

    if gateway.organisation is None:
        return (0, Decimal("0.00"), "")
    with org_context(gateway.organisation):
        rows = OnlinePayment.objects.filter(
            gateway=gateway, status=OnlinePaymentStatus.PROCESSING
        ).aggregate(count=Count("id"), amount=Sum("amount"))
    return (int(rows["count"] or 0), Decimal(rows["amount"] or 0), _("payments processing"))


def register() -> None:
    from .disconnect import PENDING_SOURCES
    from .health import FAILED_COUNTERS

    if failed_since not in FAILED_COUNTERS:
        FAILED_COUNTERS.append(failed_since)
    if processing_payments not in PENDING_SOURCES:
        PENDING_SOURCES.append(processing_payments)
