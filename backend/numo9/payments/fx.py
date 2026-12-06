"""Foreign-currency invoice payments (P-02-T09, R-02, gap 11).

A USD invoice is charged **in USD** (the intent's currency is the invoice's, P-02-T05); Stripe
converts it into the account's settlement currency (CAD) when the charge settles and records the
CAD on the charge's balance transaction. ``currency_hook`` (a ``CURRENCY_HOOKS`` entry of the
success handler) reads that balance transaction and posts the D-05 payment as a **cross-currency
payment** (R-02-T05): ``currency`` USD, ``bank_amount`` = the CAD Stripe credited, into the CAD
Stripe Clearing account — the realised exchange gain or loss against the invoice's rate is posted
with the payment (R-02-T04). Stripe Clearing therefore holds exactly the CAD Stripe has, so the
payout (P-01-T09) clears it to the cent: ``clearing_amount_hook`` (a ``CLEARING_AMOUNT_HOOKS``
entry) gives the payout the CAD the payment put in clearing for the transaction, and any
difference left (none when the figures come from the same balance transaction) is the payout's
exchange difference.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .gateway import gateway_for
from .models import OnlinePayment

CENT = Decimal("0.01")


def currency_hook(payment: OnlinePayment, intent: dict[str, Any]) -> dict[str, Any] | None:
    settlement = (payment.gateway.default_currency or "CAD").upper()
    if payment.currency.upper() == settlement or not payment.balance_transaction_id:
        return None
    txn = gateway_for(payment.gateway).retrieve_balance_transaction(
        payment.gateway.stripe_account_id, payment.balance_transaction_id
    )
    cad = (Decimal(int(txn.get("amount") or 0)) / 100).quantize(CENT)
    return {"currency": payment.currency.upper(), "bank_amount": cad}


def clearing_amount_hook(organisation: Any, transaction: dict[str, Any]) -> Decimal | None:
    from numo9.tenancy.context import org_context

    txn = str(transaction.get("id") or "")
    if not txn:
        return None
    with org_context(organisation):
        found = (
            OnlinePayment.objects.filter(balance_transaction_id=txn, clearing_amount__isnull=False)
            .values_list("clearing_amount", flat=True)
            .first()
        )
    return Decimal(found) if found is not None else None


def register() -> None:
    from .invoice_payments import CURRENCY_HOOKS
    from .payouts import CLEARING_AMOUNT_HOOKS

    if currency_hook not in CURRENCY_HOOKS:
        CURRENCY_HOOKS.append(currency_hook)
    if clearing_amount_hook not in CLEARING_AMOUNT_HOOKS:
        CLEARING_AMOUNT_HOOKS.append(clearing_amount_hook)
