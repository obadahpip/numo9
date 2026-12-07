"""Stripe Clearing against the Stripe balance (P-01-T11).

``clearing_report(gateway)`` compares, for an organisation's connected account:

- **clearing balance** — the ledger balance of the Stripe Clearing bank account (every posted
  journal: payments in, payouts out);
- **Stripe** — what Stripe still holds for the organisation, before fees: the balance (available
  + pending, in the settlement currency — net of Stripe's fees) **plus the fees** of the balance
  transactions since the last booked payout (Stripe takes them from the balance when the charge
  settles; Numo9 books them only with the payout, P-01-T09);

``difference`` = clearing − Stripe, 0.00 when the books and Stripe agree. A difference means a
payment, refund or payout that is in one and not in the other (a payout waiting for its bank
account is listed under ``waiting_payouts``); balances in other currencies are listed apart.
``manage.py reconcile_stripe_clearing`` prints the report for every connected organisation (or
one); ``--check`` exits 1 when any difference isn't 0.00 (a scheduled job / CI on staging).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils import timezone

from numo9.banking.balances import ledger_balance
from numo9.tenancy.context import org_context

from .gateway import gateway_for
from .models import PaymentGatewayAccount, StripePayout
from .payouts import MISSING_PAYOUT_ACCOUNT, cents


def _last_booked_payout(gateway: PaymentGatewayAccount) -> StripePayout | None:
    return (
        StripePayout.objects.filter(gateway=gateway, journal_entry__isnull=False)
        .exclude(stripe_created__isnull=True)
        .order_by("-stripe_created", "-id")
        .first()
    )


def clearing_report(gateway: PaymentGatewayAccount) -> dict[str, Any]:
    organisation = gateway.organisation
    if organisation is None or gateway.clearing_account is None:
        raise ValueError("only an organisation's mapped gateway has a clearing account")
    currency = gateway.default_currency.lower()
    stripe = gateway_for(gateway)
    with org_context(organisation):
        clearing = Decimal(ledger_balance(gateway.clearing_account)).quantize(Decimal("0.01"))
        last = _last_booked_payout(gateway)
        waiting = list(
            StripePayout.objects.filter(
                gateway=gateway, journal_entry__isnull=True, problem=MISSING_PAYOUT_ACCOUNT
            ).values_list("payout_id", flat=True)
        )
    balance = stripe.retrieve_balance(gateway.stripe_account_id)
    net = Decimal("0.00")
    others: dict[str, Decimal] = {}
    for part in ("available", "pending"):
        for entry in balance.get(part) or []:
            amount = cents(entry.get("amount"))
            if str(entry.get("currency") or "").lower() == currency:
                net += amount
            else:
                key = str(entry.get("currency") or "").upper()
                others[key] = others.get(key, Decimal("0.00")) + amount
    since = int(last.stripe_created.timestamp()) if last and last.stripe_created else 0
    recent = stripe.balance_transactions_since(gateway.stripe_account_id, since)
    unbooked_fees = sum(
        (
            cents(t.get("fee"))
            for t in recent
            if str(t.get("type") or "") != "payout"
            and str(t.get("currency") or "").lower() == currency
        ),
        Decimal("0.00"),
    )
    stripe_gross = net + unbooked_fees
    return {
        "organisation": str(organisation.public_id),
        "account": gateway.masked_account,
        "currency": currency.upper(),
        "clearing_balance": clearing,
        "stripe_balance": net,
        "unbooked_fees": unbooked_fees,
        "stripe_before_fees": stripe_gross,
        "difference": clearing - stripe_gross,
        "waiting_payouts": waiting,
        "other_currencies": {k: str(v) for k, v in sorted(others.items())},
        "checked_at": timezone.now().isoformat(),
    }


def connected_gateways(organisation: Any = None) -> list[PaymentGatewayAccount]:
    rows = PaymentGatewayAccount.objects.filter(
        disconnected_at__isnull=True,
        organisation__isnull=False,
        clearing_account__isnull=False,
    ).exclude(stripe_account_id="")
    if organisation is not None:
        rows = rows.filter(organisation=organisation)
    return list(rows.select_related("organisation").order_by("id"))
