"""Fulfilling a pay-per-service purchase (P-03-T04 … T07).

Handlers of the Checkout events of a **practice's** connected account (stored once by event id
and run once by the Connect processor — P-01-T06; a practice's account belongs to no
organisation, so the handlers enter each organisation's context themselves):

- ``checkout.session.completed`` — paid now (``payment_status`` ``paid``: card) → ``fulfil``;
  not yet (``unpaid``: PAD, the debit takes days) → status ``processing``, nothing posted;
- ``checkout.session.async_payment_succeeded`` — the PAD debit cleared → ``fulfil``;
- ``checkout.session.async_payment_failed`` / ``checkout.session.expired`` → P-03-T07.

A session without ``numo9_purchase`` metadata, or one Numo9 doesn't know on that account, is
ignored (other Checkout uses of the endpoint stay untouched).

``fulfil(purchase, session)`` — **once per Checkout session**: under a row lock of the purchase, a
purchase already ``fulfilled`` returns as it is (a replayed or re-sent event, ``completed`` then
``async_payment_succeeded``…). Otherwise, in the practice's **billing organisation** (D-03a /
D-05), all in the event's transaction:

1. the customer — the buying organisation as a contact (found by name or created, like engagement
   billing, O-02-T10);
2. the **invoice** — one line with the snapshot (description, quantity, unit price, the snapshot
   tax code's version in force today, the first revenue account), approved and posted; its total
   must equal the purchase's total (else the event fails and retries — nothing half-posted);
3. the **online payment** (``OnlinePayment`` on the practice's gateway, the session's payment
   intent) and its D-05 customer payment through the P-02 path (``record_success``: Dr Stripe
   Clearing of the billing organisation / Cr AR, allocated to the invoice — the invoice is paid;
   the P-02 receipt follows);
4. the purchase is ``fulfilled`` with its links; then every ``FULFILMENT_STEPS`` step runs
   (the organisation's bill, P-03-T05; the engagement, P-03-T06) — each idempotent on its own
   link, so a retry completes what is missing and never repeats what is done.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context, practice_context

from .models import (
    ConnectEvent,
    OnlinePayment,
    OnlinePaymentStatus,
    PurchaseStatus,
    ServicePurchase,
)
from .processing import register_handler

logger = logging.getLogger("numo9.payments")
CENT = Decimal("0.01")

#: ``purchase -> None`` — run after the practice side is posted, inside the same transaction:
#: the organisation's bill (P-03-T05) and the engagement (P-03-T06). Each is idempotent.
FULFILMENT_STEPS: list[Callable[[ServicePurchase], None]] = []


class FulfilmentMismatch(ValueError):
    """The invoice doesn't add up to what the buyer paid (never posted half-way)."""


def purchase_of(event: ConnectEvent) -> ServicePurchase | None:
    session = event.data_object
    session_id = str(session.get("id") or "")
    metadata = session.get("metadata") or {}
    if not session_id.startswith("cs_") or not metadata.get("numo9_purchase"):
        return None
    found: ServicePurchase | None = (
        ServicePurchase._base_manager.select_for_update(of=("self",))
        .filter(checkout_session_id=session_id, gateway_id=event.gateway_id)
        .select_related("practice", "organisation", "service", "gateway", "billing_organisation")
        .first()
    )
    return found


def _intent_of(purchase: ServicePurchase, session: dict[str, Any]) -> dict[str, Any]:
    """The session's payment intent with its latest charge (expanded), best effort."""
    from .gateway import gateway_for

    intent = session.get("payment_intent")
    if isinstance(intent, dict):
        return intent
    try:
        fresh = gateway_for(purchase.gateway).retrieve_checkout_session(
            purchase.gateway.stripe_account_id, str(session.get("id") or "")
        )
        expanded = fresh.get("payment_intent")
        if isinstance(expanded, dict):
            return expanded
    except Exception:  # noqa: BLE001 — the method shown is cosmetic; posting never waits for it
        logger.warning("payments.checkout.intent_unavailable", extra={"purchase": purchase.pk})
    return {"id": str(intent or ""), "payment_method_types": session.get("payment_method_types")}


def _invoice(purchase: ServicePurchase, books: Any, day: Any) -> Any:
    from numo9.practice.billing import _customer, _revenue_account
    from numo9.sales.models import Invoice, InvoiceLine
    from numo9.sales.posting import approve, recalculate
    from numo9.tax.resolver import code_for

    invoice = Invoice(
        organisation=books,
        contact=_customer(books, purchase.organisation),
        date=day,
        due_date=day,
        reference=f"{purchase.description} — portal"[:255],
        created_by=purchase.created_by,
    )
    invoice.save()
    InvoiceLine(
        organisation=books,
        document=invoice,
        position=0,
        description=purchase.description,
        quantity=purchase.quantity,
        unit_price=purchase.unit_price,
        account=_revenue_account(),
        tax_code=code_for(purchase.tax_code, "sales", day, books),
    ).save()
    invoice = recalculate(invoice)
    if Decimal(invoice.total).quantize(CENT) != purchase.total:
        raise FulfilmentMismatch(
            f"invoice total {invoice.total} differs from the purchase's {purchase.total}"
        )
    return approve(invoice, None)


def fulfil(purchase: ServicePurchase, session: dict[str, Any]) -> ServicePurchase:
    """Record the paid purchase once (module docstring)."""
    from numo9.contacts.models import organisation_today

    from .invoice_payments import record_success

    if purchase.status == PurchaseStatus.FULFILLED:
        return purchase
    paid = int(session.get("amount_total") or 0)
    if paid and paid != int((purchase.total * 100).to_integral_value()):
        raise FulfilmentMismatch(
            f"session total {paid} differs from the purchase's {purchase.total}"
        )
    books = purchase.billing_organisation
    if books is None:
        raise FulfilmentMismatch("the purchase has no billing organisation")
    intent = _intent_of(purchase, session)
    intent_id = str(intent.get("id") or session.get("payment_intent") or "")
    with org_context(books), transaction.atomic():
        day = organisation_today(books)
        invoice = _invoice(purchase, books, day)
        payment = OnlinePayment.objects.create(
            organisation=books,
            gateway=purchase.gateway,
            invoice=invoice,
            revision=invoice.current_revision,
            payment_intent_id=intent_id,
            idempotency_key=f"purchase:{purchase.public_id}",
            amount=purchase.total,
            currency=purchase.currency,
            balance_snapshot=purchase.total,
            status=OnlinePaymentStatus.PROCESSING,
        )
        record_success(payment, intent)
        invoice.refresh_from_db()
    with practice_context(purchase.practice):
        purchase.invoice = invoice
        purchase.invoice_number = str(invoice.number or "")[:40]
        purchase.online_payment = payment
        purchase.payment_intent_id = intent_id[:64]
        purchase.status = PurchaseStatus.FULFILLED
        purchase.fulfilled_at = timezone.now()
        purchase.failure_message = ""
        purchase.save()
    for step in FULFILMENT_STEPS:
        step(purchase)
    logger.info(
        "payments.service_purchase.fulfilled",
        extra={"purchase": str(purchase.public_id), "invoice": purchase.invoice_number},
    )
    return purchase


def complete_steps(purchase: ServicePurchase) -> None:
    """Run the steps again for a fulfilled purchase (a retry after one of them failed)."""
    if purchase.status == PurchaseStatus.FULFILLED:
        for step in FULFILMENT_STEPS:
            step(purchase)


@register_handler("checkout.session.completed")
def session_completed(event: ConnectEvent) -> None:
    purchase = purchase_of(event)
    if purchase is None:
        logger.info("payments.checkout.unknown", extra={"event": event.event_id})
        return
    session = event.data_object
    if purchase.status == PurchaseStatus.FULFILLED:
        complete_steps(purchase)
        return
    if str(session.get("payment_status") or "") in ("paid", "no_payment_required"):
        fulfil(purchase, session)
        return
    # PAD: the debit clears in a few days (async_payment_succeeded / _failed follow).
    with practice_context(purchase.practice):
        purchase.status = PurchaseStatus.PROCESSING
        purchase.payment_intent_id = str(session.get("payment_intent") or "")[:64]
        purchase.save(update_fields=["status", "payment_intent_id", "updated_at"])


@register_handler("checkout.session.async_payment_succeeded")
def session_async_succeeded(event: ConnectEvent) -> None:
    purchase = purchase_of(event)
    if purchase is None:
        return
    if purchase.status == PurchaseStatus.FULFILLED:
        complete_steps(purchase)
        return
    fulfil(purchase, event.data_object)
