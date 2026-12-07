"""Stripe payouts in the books (P-01-T09, ADR-0017).

``payout.paid`` (an organisation's connected account paid its balance to its bank) →
``record_payout(gateway, payout, event_created)``:

1. the payout's **balance transactions** are read from Stripe (every page, on the connected
   account) — the charges, refunds, disputes and adjustments it paid out, each with its ``amount``
   (gross, in the settlement currency's cents) and ``fee``; the payout's own transaction is left
   out;
2. a ``StripePayout`` row is made once (``payout_id`` unique: a replayed event or a second delivery
   finds it and does nothing);
3. the journal is posted on the arrival date (bank lock date applies, source
   ``payments.payout``)::

       Dr payouts bank account        amount       (what reached the bank = Σ amount − Σ fee)
       Dr Payment processing fees     Σ fee
       Cr Stripe Clearing             Σ amount     (what the payments had put in clearing)

   so Stripe Clearing goes back to what is still waiting at Stripe — to 0.00 when every payment
   in it was paid out (P-01-T11 checks it against the Stripe balance). **FX** (P-02-T09): a
   transaction whose payment was posted to clearing at another CAD amount (a USD invoice converted
   at the day's rate, Stripe converted at its own) has that amount credited instead and the
   difference posted to the realised exchange gain / loss account — through the hook
   ``CLEARING_AMOUNT_HOOKS`` (``transaction → Decimal | None``) the invoice-payment module fills.
4. without a payouts bank account in the mapping the row is kept with
   ``problem="payout_account_missing"`` and posted by ``post_pending_payouts`` when the owner
   chooses one.

``payout.failed`` / ``payout.canceled`` — a payout already posted is reversed (the money is back
in the Stripe balance, so back in clearing); one not posted is just marked.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalType, SystemRole
from numo9.ledger.services import post_journal, reverse
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import assert_not_locked
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from .gateway import gateway_for
from .models import ConnectEvent, PaymentGatewayAccount, PayoutStatus, StripePayout
from .processing import register_handler

logger = logging.getLogger("numo9.payments")

SOURCE = "payments.payout"
CENT = Decimal("0.01")
MISSING_PAYOUT_ACCOUNT = "payout_account_missing"
#: ``(organisation, transaction dict) → Decimal | None``: the CAD a transaction's payment put in
#: clearing when it differs from Stripe's amount (FX, P-02-T09).
CLEARING_AMOUNT_HOOKS: list[Callable[[Any, dict[str, Any]], Decimal | None]] = []


def cents(value: Any) -> Decimal:
    return (Decimal(int(value or 0)) / 100).quantize(CENT)


def _paid_transactions(transactions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [t for t in transactions if str(t.get("type") or "") != "payout"]


def summarise(organisation: Any, transactions: list[dict[str, Any]]) -> dict[str, Decimal]:
    """Gross (Stripe's amounts), fees, what clearing holds for them and the FX difference."""
    gross = fees = cleared = Decimal("0.00")
    for item in _paid_transactions(transactions):
        amount = cents(item.get("amount"))
        gross += amount
        fees += cents(item.get("fee"))
        posted = None
        for hook in CLEARING_AMOUNT_HOOKS:
            posted = hook(organisation, item)
            if posted is not None:
                break
        cleared += amount if posted is None else Decimal(posted).quantize(CENT)
    return {"gross": gross, "fees": fees, "cleared": cleared, "fx": gross - cleared}


def _lines(payout: StripePayout, gateway: PaymentGatewayAccount, cleared: Decimal) -> list[Any]:
    from numo9.ledger.models import Account

    clearing = gateway.clearing_account
    bank = payout.bank_account
    if clearing is None or bank is None or gateway.fee_account is None:
        raise ValueError("payout mapping incomplete")
    reference = payout.payout_id
    lines = [LineSpec(bank.gl_account, debit=payout.amount, description=reference)]
    if payout.fees:
        lines.append(
            LineSpec(
                gateway.fee_account,
                debit=payout.fees,
                description=_("Stripe fees %(payout)s") % {"payout": reference},
            )
        )
    lines.append(LineSpec(clearing.gl_account, credit=cleared, description=reference))
    difference = payout.fx_difference
    if difference:
        fx = Account.objects.filter(system_role=SystemRole.FX_GAIN_LOSS).first()
        if fx is None:
            raise ValueError("no foreign exchange gain or loss account")
        label = _("Exchange difference on payout")
        if difference > 0:
            lines.append(LineSpec(fx, credit=difference, description=label))
        else:
            lines.append(LineSpec(fx, debit=-difference, description=label))
    return lines


def _post(payout: StripePayout, gateway: PaymentGatewayAccount) -> None:
    organisation = gateway.organisation
    if organisation is None:
        raise ValueError("a practice's payout has no books")
    cleared = payout.gross - payout.fx_difference
    assert_not_locked(organisation, LockModule.BANK, payout.arrival_date, None)
    payout.journal_entry = post_journal(
        JournalSpec(
            date=payout.arrival_date,
            type=JournalType.BANK,
            narration=_("Stripe payout %(payout)s") % {"payout": payout.payout_id},
            source_type=SOURCE,
            source_id=str(payout.public_id),
            lines=_lines(payout, gateway, cleared),
        ),
        organisation=organisation,
        user=None,
        module=LockModule.BANK,
        override_reason=_("Stripe payout: the money already moved at Stripe."),
    )
    payout.problem = ""
    payout.save(update_fields=["journal_entry", "problem", "updated_at"])


def record_payout(
    gateway: PaymentGatewayAccount, data: dict[str, Any], event_created: dt.datetime | None = None
) -> StripePayout | None:
    """Make (once) and post the payout of ``data`` (Stripe's payout object)."""
    organisation = gateway.organisation
    payout_id = str(data.get("id") or "")
    if organisation is None or not payout_id.startswith("po_"):
        return None  # a practice's payout: no books in Numo9 (P-03 seam)
    with org_context(organisation), transaction.atomic():
        existing: StripePayout | None = StripePayout.objects.filter(payout_id=payout_id).first()
        if existing is not None:
            return existing
        transactions = gateway_for(gateway).payout_balance_transactions(
            gateway.stripe_account_id, payout_id
        )
        totals = summarise(organisation, transactions)
        amount = totals["gross"] - totals["fees"]
        if amount != cents(data.get("amount")):
            logger.warning(
                "payments.payout.amount_mismatch",
                extra={"payout": payout_id, "computed": str(amount)},
            )
        arrival = dt.datetime.fromtimestamp(
            int(data.get("arrival_date") or data.get("created") or 0), tz=dt.UTC
        ).date()
        payout = StripePayout(
            organisation=organisation,
            gateway=gateway,
            payout_id=payout_id,
            currency=str(data.get("currency") or "cad").upper(),
            amount=amount,
            gross=totals["gross"],
            fees=totals["fees"],
            fx_difference=totals["fx"],
            arrival_date=arrival,
            transactions=[
                {k: t.get(k) for k in ("id", "type", "amount", "fee", "net", "source", "currency")}
                for t in _paid_transactions(transactions)
            ],
            bank_account=gateway.payout_account,
            stripe_created=(
                dt.datetime.fromtimestamp(int(data["created"]), tz=dt.UTC)
                if data.get("created")
                else event_created
            ),
        )
        payout.save()
        if gateway.payout_account is None:
            payout.problem = MISSING_PAYOUT_ACCOUNT
            payout.save(update_fields=["problem", "updated_at"])
            return payout
        _post(payout, gateway)
        return payout


def post_pending_payouts(gateway: PaymentGatewayAccount) -> int:
    """Post the payouts waiting for a payouts bank account (after the owner chose one)."""
    organisation = gateway.organisation
    if organisation is None or gateway.payout_account is None:
        return 0
    posted = 0
    with org_context(organisation), transaction.atomic():
        for payout in StripePayout.objects.select_for_update().filter(
            gateway=gateway, journal_entry__isnull=True, problem=MISSING_PAYOUT_ACCOUNT
        ):
            payout.bank_account = gateway.payout_account
            payout.save(update_fields=["bank_account", "updated_at"])
            _post(payout, gateway)
            posted += 1
    return posted


@register_handler("payout.paid")
def payout_paid(event: ConnectEvent) -> None:
    if event.gateway is not None:
        record_payout(event.gateway, event.data_object, event.stripe_created)


@register_handler("payout.failed", "payout.canceled")
def payout_failed(event: ConnectEvent) -> None:
    gateway = event.gateway
    if gateway is None or gateway.organisation is None:
        return
    payout = (
        StripePayout.objects.select_for_update()
        .filter(payout_id=str(event.data_object.get("id") or ""))
        .first()
    )
    if payout is None:
        return
    status = PayoutStatus.FAILED if event.type == "payout.failed" else PayoutStatus.CANCELED
    if payout.journal_entry is not None and payout.reversal_entry is None:
        payout.reversal_entry = reverse(
            payout.journal_entry,
            narration=_("Stripe payout %(payout)s failed") % {"payout": payout.payout_id},
            user=None,
            module=LockModule.BANK,
        )
    payout.status = status
    payout.save(update_fields=["status", "reversal_entry", "updated_at"])
