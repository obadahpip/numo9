"""Open-item query (K-03-T01): the documents still open **as at** a date, for the aging reports.

``open_items(organisation, side, as_at, contacts=None)`` → ``[OpenDocument]`` — every document of
the side (``receivables`` / ``payables``) not fully settled at the end of ``as_at``, with what is
still outstanding then. Amounts are **signed from the organisation's point of view of the side**:
positive is owed (an invoice the customer owes us, a bill we owe), negative is a credit the contact
has (a credit note, a prepayment or overpayment; a supplier credit). The sum over a contact is the
contact's balance on the control account; the sum over the side, the sub-ledger total.

The side's documents come from **sources** registered per side (``register_source``), so AR and AP
share the query and the aging engine (K-03-T02) and the report definitions only name a side:

- **receivables** (this module, ``ReceivablesOpenItems``) — through the sales app's one query layer
  for invoices, ``InvoiceCurrent`` (D-03b-T12): posted invoices dated on or before ``as_at`` at
  their **current revision** (number, total), less the payments and customer credits **allocated**
  and the credit notes **applied** with a date on or before ``as_at`` (an allocation removed after
  ``as_at`` still counts; one removed before doesn't); customer credits (prepayments and
  overpayments, D-05-T04) dated on or before ``as_at`` less what was allocated and refunded by then;
  approved credit notes less what was applied by then (and refunded). A payment dated after
  ``as_at`` therefore leaves the invoice open in the report of ``as_at``.
- **payables** — registered by the purchases side (K-03-T04): bills and supplier credits in the
  same shape.

A void invoice is left out at every date (``InvoiceCurrent``: its void journal nets it to zero).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol

from django.db.models import DecimalField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce

Side = Literal["receivables", "payables"]
SIDES: tuple[Side, ...] = ("receivables", "payables")
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
MONEY = DecimalField(max_digits=18, decimal_places=2)


@dataclass(frozen=True)
class OpenDocument:
    """One open document as at the date asked (module docstring)."""

    side: Side
    kind: str  # invoice, credit_note, prepayment, overpayment, bill, supplier_credit
    contact_id: int
    document: str  # what it is shown as: "INV-0101-1", "CN-0003", "Prepayment"
    ref: str  # the document's public id
    date: dt.date
    due_date: dt.date | None
    original: Decimal  # the document's total, signed like ``outstanding``
    outstanding: Decimal  # what is still open at the date asked: + owed, − a credit
    currency: str = "CAD"

    @property
    def is_credit(self) -> bool:
        return self.outstanding < ZERO


class OpenItemSource(Protocol):
    side: Side

    def open_documents(
        self, organisation: Any, as_at: dt.date, contacts: set[int] | None
    ) -> list[OpenDocument]: ...


_sources: dict[Side, list[OpenItemSource]] = defaultdict(list)


def register_source(source: OpenItemSource) -> OpenItemSource:
    if source not in _sources[source.side]:
        _sources[source.side].append(source)
    return source


def unregister_source(source: OpenItemSource) -> None:
    if source in _sources[source.side]:
        _sources[source.side].remove(source)


def sources(side: Side) -> list[OpenItemSource]:
    return list(_sources[side])


def open_items(
    organisation: Any,
    side: Side,
    as_at: dt.date,
    contacts: Iterable[int] | None = None,
) -> list[OpenDocument]:
    """The open documents of ``side`` at the end of ``as_at``, oldest due first (docstring)."""
    if side not in SIDES:
        raise ValueError(side)
    wanted = None if contacts is None else set(contacts)
    found = [
        item
        for source in sources(side)
        for item in source.open_documents(organisation, as_at, wanted)
        if item.outstanding != ZERO
    ]
    return sorted(
        found, key=lambda i: (i.contact_id, i.due_date or i.date, i.date, i.document, i.ref)
    )


def _money(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def live_on(as_at: dt.date) -> Q:
    """An allocation or application that counts at the end of ``as_at``: dated on or before it,
    and not removed — or removed only after it."""
    return Q(date__lte=as_at) & (Q(reversed_at__isnull=True) | Q(reversed_at__date__gt=as_at))


def summed(model: Any, link: str, as_at: dt.date, *, removable: bool = True) -> Coalesce:
    """Σ ``amount`` of ``model`` rows pointing at the outer row through ``link``, as at."""
    when = live_on(as_at) if removable else Q(date__lte=as_at)
    rows = (
        model._base_manager.filter(when, **{link: OuterRef("pk")})
        .order_by()
        .values(link)
        .annotate(total=Sum("amount"))
        .values("total")
    )
    return Coalesce(Subquery(rows, output_field=MONEY), Value(ZERO, output_field=MONEY))


# ---- receivables -------------------------------------------------------------------------------


class ReceivablesOpenItems:
    """Invoices (current revisions), customer credits and credit notes (module docstring)."""

    side: Side = "receivables"

    def open_documents(
        self, organisation: Any, as_at: dt.date, contacts: set[int] | None
    ) -> list[OpenDocument]:
        from django.utils.translation import gettext as _

        from numo9.sales.current import NOTES_LIVE, current_invoices
        from numo9.sales.models import (
            CreditApplication,
            CreditNote,
            CreditSource,
            CustomerCredit,
            CustomerCreditRefund,
            PaymentAllocation,
        )

        out: list[OpenDocument] = []
        for item in current_invoices(organisation, as_at=as_at, open_only=True):
            if contacts is not None and item.contact_id not in contacts:
                continue
            out.append(
                OpenDocument(
                    side=self.side,
                    kind="invoice",
                    contact_id=item.contact_id,
                    document=item.number,
                    ref=item.public_id,
                    date=item.date,
                    due_date=item.due_date,
                    original=item.total,
                    outstanding=item.balance,
                    currency=item.currency,
                )
            )
        credits = CustomerCredit._base_manager.filter(organisation=organisation, date__lte=as_at)
        notes = CreditNote._base_manager.filter(
            organisation=organisation,
            status__in=NOTES_LIVE,
            deleted_at__isnull=True,
            date__lte=as_at,
        )
        if contacts is not None:
            credits = credits.filter(contact_id__in=contacts)
            notes = notes.filter(contact_id__in=contacts)
        credits = credits.annotate(
            applied_as_at=summed(PaymentAllocation, "credit", as_at),
            refunded_as_at=summed(CustomerCreditRefund, "credit", as_at, removable=False),
        )
        labels: dict[str, str] = {
            str(CreditSource.PREPAYMENT): _("Prepayment"),
            str(CreditSource.OVERPAYMENT): _("Overpayment"),
        }
        for credit in credits:
            left = (
                _money(credit.amount) - _money(credit.applied_as_at) - _money(credit.refunded_as_at)
            )
            if left > ZERO:
                out.append(
                    OpenDocument(
                        side=self.side,
                        kind=str(credit.source),
                        contact_id=credit.contact_id,
                        document=labels.get(str(credit.source), str(credit.get_source_display())),
                        ref=str(credit.public_id),
                        date=credit.date,
                        due_date=None,
                        original=-_money(credit.amount),
                        outstanding=-left,
                        currency=credit.currency,
                    )
                )
        notes = notes.annotate(applied_as_at=summed(CreditApplication, "credit_note", as_at))
        for note in notes:
            # A credit note's refunds aren't dated yet (D-06-T05): counted from the note's date.
            left = _money(note.total) - _money(note.applied_as_at) - _money(note.amount_refunded)
            if left > ZERO:
                out.append(
                    OpenDocument(
                        side=self.side,
                        kind="credit_note",
                        contact_id=note.contact_id,
                        document=note.number,
                        ref=str(note.public_id),
                        date=note.date,
                        due_date=None,
                        original=-_money(note.total),
                        outstanding=-left,
                        currency=note.currency,
                    )
                )
        return out


RECEIVABLES = register_source(ReceivablesOpenItems())


def balances(items: Iterable[OpenDocument]) -> dict[int, Decimal]:
    """Σ outstanding per contact."""
    out: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for item in items:
        out[item.contact_id] += item.outstanding
    return dict(out)
