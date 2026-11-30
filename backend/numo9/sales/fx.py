"""Realised exchange gains and losses on receivables (R-02-T04).

A foreign-currency invoice sits on accounts receivable at its **document rate**
(``to_base(total, rate)`` CAD, R-02-T03). Money that settles it — a payment, a customer credit,
a credit note — carried its own CAD figure: a payment the rate of **its** date. The difference is
the **realised** exchange gain or loss, recognised only on settlement (CRA, ASPE 1651):

- ``relief(invoice, settled)`` — the CAD the settlement takes off the invoice: ``settled`` at
  the invoice rate, or — when it **closes** the invoice — whatever CAD it still carries (its
  converted total less the CAD of every settlement still applied), so a fully paid invoice
  leaves exactly 0.00 on AR however many partial payments at however many rates paid it;
- ``carried(amount, rate)`` — what the settling money carried in CAD;
- ``realised_fx = carried − relief`` — positive: a gain (more CAD came in than the receivable
  was booked at), negative: a loss. Posted as Dr AR / Cr FX gain or loss (4520) — inside the
  payment's own journal when a payment is received (``receipts.payment_lines``), else in an
  exchange journal of its own (``post_fx``) when a payment's unallocated money, a customer credit
  or a credit note is applied later; removing the allocation reverses it.

A base-currency invoice (rate 1, CAD money) never has a difference: nothing here posts.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils.translation import gettext as _

from numo9.currencies.conversion import fx_account, is_foreign, to_base
from numo9.currencies.rates import base_currency
from numo9.ledger.models import JournalEntry, JournalType
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.models import LockModule

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
#: The source type of an exchange journal of its own (an application after the payment posted).
FX_SOURCE = "sales.allocation_fx"


def foreign(document: Any) -> bool:
    return is_foreign(document.currency or "", base_currency(document.organisation))


def rate_of(row: Any) -> Decimal:
    return Decimal(getattr(row, "exchange_rate", None) or 1)


def relieved(invoice: Any) -> Decimal:
    """The CAD already taken off the invoice by settlements still applied."""
    from .models import CreditApplication, PaymentAllocation

    total = ZERO
    for model in (PaymentAllocation, CreditApplication):
        found = model._base_manager.filter(
            invoice_id=invoice.pk, reversed_at__isnull=True, base_amount__isnull=False
        ).aggregate(total=Sum("base_amount"))["total"]
        total += Decimal(found or 0)
    return total


def relief(invoice: Any, settled: Decimal, *, closes: bool) -> Decimal:
    """The CAD ``settled`` (document currency) takes off ``invoice`` (module docstring)."""
    if closes:
        return to_base(Decimal(invoice.total), rate_of(invoice)) - relieved(invoice)
    return to_base(settled, rate_of(invoice))


def carried(amount: Decimal, rate: Decimal) -> Decimal:
    return to_base(amount, rate)


def post_fx(
    *,
    organisation: Any,
    contact: Any,
    date: dt.date,
    realised: Decimal,
    currency: str,
    narration: str,
    source_id: str,
    person: Any = None,
) -> JournalEntry | None:
    """An exchange journal of its own: Dr AR / Cr FX gain or loss ``realised`` (negative: the
    other way round); the AR line keeps the currency with a foreign amount of 0 — it moves only
    CAD."""
    from numo9.ledger.services import post_journal

    from .receipts import ar_account

    if not realised:
        return None
    amount = abs(realised)
    gain = realised > 0
    return post_journal(
        JournalSpec(
            date=date,
            type=JournalType.PAYMENT,
            narration=narration,
            source_type=FX_SOURCE,
            source_id=source_id,
            lines=[
                LineSpec(
                    ar_account(),
                    debit=amount if gain else ZERO,
                    credit=ZERO if gain else amount,
                    contact=contact,
                    currency=currency,
                    foreign_amount=ZERO,
                    description=_("Realised exchange gain or loss"),
                ),
                LineSpec(
                    fx_account(organisation),
                    debit=ZERO if gain else amount,
                    credit=amount if gain else ZERO,
                    description=_("Realised exchange gain or loss"),
                ),
            ],
        ),
        organisation=organisation,
        user=person,
        module=LockModule.AR,
    )


def undo_fx(row: Any, *, voiding: JournalEntry | None = None, person: Any = None) -> None:
    """An allocation or application is removed: its realised gain or loss goes too — its own
    exchange journal is reversed; one posted inside a payment's journal is countered (unless
    that payment journal is itself being reversed: ``voiding``)."""
    from numo9.ledger.services import reverse

    realised = Decimal(row.realised_fx or 0)
    entry = row.fx_entry
    if not realised or entry is None or (voiding is not None and entry.pk == voiding.pk):
        return
    if entry.source_type == FX_SOURCE and entry.status == "posted":
        reverse(entry, date=entry.date, user=person, module=LockModule.AR)
        return
    from django.utils import timezone

    from numo9.orgsettings.locks import local_date

    post_fx(
        organisation=row.organisation,
        contact=row.invoice.contact,
        date=max(local_date(row.organisation, timezone.now()), row.date),
        realised=-realised,
        currency=row.invoice.currency,
        narration=_("Allocation removed: exchange gain or loss reversed"),
        source_id=str(row.invoice.public_id),
        person=person,
    )
