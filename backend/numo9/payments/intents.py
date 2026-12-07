"""PaymentIntents for invoice payments (P-02-T05, P-02-T06).

``prepare_intent(state, amount=None)`` — for a payable pay link (``resolver.PayLinkState``): under
a lock of the invoice row, the current revision's balance is read; the amount is the whole
balance (or, when the link allows partial payments, the amount asked: more than 0 and never above
the balance). The **idempotency key** is ``<org>:<revision>:<hash of balance and amount>`` — one
PaymentIntent per (revision, balance snapshot): asking again (refresh, a second tab, a double
click) returns the **same** intent (the stored ``OnlinePayment``; Stripe's idempotency key is the
same too, so even a lost response can't create a second one). A cancelled intent for the same key
gets a fresh one (``:2``, ``:3`` …). The intent is a **direct charge** on the organisation's
connected account (``Stripe-Account``), in the invoice's currency, with the methods the
organisation turned on (wallets ride on cards; PAD only for CAD), the application fee of the
platform setting (0 by default) and metadata naming the organisation, the invoice chain, the
revision and the key.

``check_before_confirm(payment)`` — called by the pay page right before the payer confirms: under
the invoice lock, the revision must still be current and the balance unchanged; otherwise the
intent is cancelled at Stripe, the row marked ``canceled`` and ``RevisionChanged`` raised (409
``payments.pay.revision_changed``): no charge, the page reloads with the new amount.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.i18n.errors import CatalogueError, define
from numo9.tenancy.context import org_context

from .config import application_fee
from .gateway import gateway_for
from .models import GatewayStatus, OnlinePayment, OnlinePaymentStatus, PaymentMethod
from .onboarding import active_gateway

UNAVAILABLE = define(
    "payments.pay.unavailable",
    _("Online payment isn't available for this invoice right now. Nothing was charged."),
    503,
)
NOT_PAYABLE = define(
    "payments.pay.not_payable",
    _("This invoice can't be paid online: %(reason)s."),
    409,
)
AMOUNT_INVALID = define(
    "payments.pay.amount_invalid",
    _("Enter an amount more than 0.00 and no more than %(balance)s."),
)
REVISION_CHANGED = define(
    "payments.pay.revision_changed",
    _(
        "This invoice changed while you were paying. Nothing was charged — the amount below is "
        "what's owed now."
    ),
    409,
)
CENT = Decimal("0.01")


class RevisionChanged(CatalogueError):
    def __init__(self) -> None:
        super().__init__(REVISION_CHANGED)


def methods_for(gateway: Any, currency: str) -> list[str]:
    enabled = set(gateway.methods_enabled or [])
    methods = []
    if PaymentMethod.CARD in enabled:
        methods.append("card")
    if PaymentMethod.ACSS_DEBIT in enabled and currency.upper() == "CAD":
        methods.append("acss_debit")
    return methods


def _key(organisation: Any, revision: Any, balance: Decimal, amount: Decimal) -> str:
    digest = hashlib.sha256(f"{balance:.2f}:{amount:.2f}".encode()).hexdigest()[:16]
    return f"{organisation.public_id}:{revision.public_id}:{digest}"


def payable_gateway(organisation: Any) -> Any:
    gateway = active_gateway(organisation=organisation)
    if (
        gateway is None
        or not gateway.stripe_account_id
        or gateway.status != GatewayStatus.ACTIVE
        or not gateway.charges_enabled
        or not methods_for(gateway, "CAD")
        and not methods_for(gateway, "USD")
    ):
        return None
    return gateway


def _locked_balance(invoice: Any) -> tuple[Any, Decimal, Any]:
    from numo9.sales.current import open_balance
    from numo9.sales.models import Invoice

    locked = (
        Invoice.objects.select_for_update(of=("self",))
        .select_related("current_revision")
        .get(pk=invoice.pk)
    )
    return locked, open_balance(locked), locked.current_revision


def prepare_intent(state: Any, amount: Decimal | None = None) -> tuple[OnlinePayment, str]:
    """The intent for paying the link's invoice (module docstring); ``(payment, client secret)``."""
    if not state.payable:
        raise CatalogueError(NOT_PAYABLE, reason=state.state)
    link = state.link
    organisation = link.organisation
    gateway = payable_gateway(organisation)
    if gateway is None:
        raise CatalogueError(UNAVAILABLE)
    stripe = gateway_for(gateway)
    with org_context(organisation), transaction.atomic():
        invoice, balance, revision = _locked_balance(state.invoice)
        if balance <= 0 or revision is None:
            raise CatalogueError(NOT_PAYABLE, reason="paid")
        wanted = balance if amount is None else Decimal(amount).quantize(CENT)
        if wanted <= 0 or wanted > balance or (wanted != balance and not link.allow_partial):
            raise CatalogueError(AMOUNT_INVALID, balance=f"{balance:.2f}")
        methods = methods_for(gateway, invoice.currency)
        if not methods:
            raise CatalogueError(UNAVAILABLE)
        base = _key(organisation, revision, balance, wanted)
        key, attempt = base, 1
        existing = OnlinePayment.objects.filter(idempotency_key=key).first()
        while existing is not None and existing.status == OnlinePaymentStatus.CANCELED:
            attempt += 1
            key = f"{base}:{attempt}"
            existing = OnlinePayment.objects.filter(idempotency_key=key).first()
        if existing is not None:
            intent = stripe.retrieve_payment_intent(
                gateway.stripe_account_id, existing.payment_intent_id
            )
            return existing, str(intent.get("client_secret") or "")
        cents = int((wanted * 100).to_integral_value())
        intent = stripe.create_payment_intent(
            gateway.stripe_account_id,
            amount=cents,
            currency=invoice.currency,
            methods=methods,
            metadata={
                "numo9_org": str(organisation.public_id),
                "numo9_invoice": str(invoice.public_id),
                "numo9_revision": str(revision.public_id),
                "numo9_number": revision.number_display or invoice.number,
                "numo9_key": key,
            },
            idempotency_key=f"numo9-pay-{key}",
            description=str(revision.number_display or invoice.number),
            application_fee=application_fee(cents),
        )
        payment = OnlinePayment.objects.create(
            organisation=organisation,
            gateway=gateway,
            invoice=invoice,
            revision=revision,
            pay_link=link,
            payment_intent_id=str(intent["id"]),
            idempotency_key=key,
            amount=wanted,
            currency=invoice.currency,
            balance_snapshot=balance,
        )
        return payment, str(intent.get("client_secret") or "")


def check_before_confirm(payment: OnlinePayment) -> OnlinePayment:
    """Revision and balance unchanged since the intent was made, else cancel (no charge)."""
    if payment.statement_link_id is not None:  # D-08-T07: the statement's open invoices
        from .statement_links import check_statement

        return check_statement(payment)
    with org_context(payment.organisation), transaction.atomic():
        row: OnlinePayment = OnlinePayment.objects.select_for_update().get(pk=payment.pk)
        invoice, balance, revision = _locked_balance(row.invoice)
        if (
            revision is not None
            and revision.pk == row.revision_id
            and balance == row.balance_snapshot
        ):
            return row
        if row.status == OnlinePaymentStatus.REQUIRES_PAYMENT:
            gateway_for(row.gateway).cancel_payment_intent(
                row.gateway.stripe_account_id, row.payment_intent_id
            )
            row.status = OnlinePaymentStatus.CANCELED
            row.save(update_fields=["status", "updated_at"])
    raise RevisionChanged()
