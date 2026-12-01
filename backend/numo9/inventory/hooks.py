"""Stock hooks of the purchase and sales documents (H-04-T06 … T10): the one module the
documents call, so their own services stay as they were.

Purchases:

- **Goods receipts** (H-04-T06) — ``InventorySink`` is the E-01 stock movement sink
  (``numo9.purchases.stock``), installed at start-up: each receipt line of a tracked item becomes
  a **receipt movement** at the default location, in the item's base unit (the PO line's
  quantity × its base-unit ratio: 2 box of 12 → 24 ea), at the PO line's cost per base unit,
  posting **Dr Inventory / Cr GRNI**; a receipt reversal reverses those movements (Dr GRNI /
  Cr Inventory). In the receipt's transaction: a refused movement (a lock date) refuses the
  receipt.
- **GRNI clearing on bill match** (H-04-T06) — ``settle_grni(po_lines)`` keeps, per PO line of a
  tracked item, the value cleared from GRNI equal to the value received **and** billed (approved,
  not void, bills): it posts the difference **Dr GRNI / Cr the bill line's account** (the one
  the bill debited), or the opposite when a bill is voided or a receipt reversed, and keeps a
  ``GrniClearing`` row. Called after receipts, receipt reversals, bill approval and bill void.
  A bill line coded to GRNI itself needs no clearing (its own journal clears it).
- **Bills without a purchase order** (H-04-T07) — a tracked line on a bill with no PO line is a
  receipt at the line's cost per base unit: the bill debits the line's account, the receipt posts
  **Dr Inventory / Cr that account** — Inventory instead of the expense; voiding the bill reverses
  it. A line already coded to the inventory account posts nothing more (its stock still moves).
- ``bill_posted(bill, user)`` / ``bill_voided(bill, user, date)`` — what bill approval and void
  call (``numo9.purchases.bill_posting``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalType
from numo9.ledger.services import ACTING, post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import local_date
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from . import sources
from .accounts import grni_account
from .models import QTY_PLACES, GrniClearing, MovementType, StockMovement
from .movements import MovementLine, MovementService

ZERO = Decimal(0)
CENT = Decimal("0.01")
_QTY = Decimal(1).scaleb(-QTY_PLACES)


def _tracked(line: Any) -> bool:
    item = line.item if line.item_id is not None else None
    return bool(item is not None and item.is_tracked)


def base_ratio(line: Any) -> Decimal:
    """Base units per entered unit of a document line (1 without an item unit)."""
    if line.base_qty is None or not Decimal(line.quantity):
        return Decimal(1)
    return Decimal(line.base_qty) / Decimal(line.quantity)


def base_cost(line: Any) -> Decimal:
    """Cost per base unit of a purchase line: its net ÷ base quantity when calculated, else its
    price per base unit (H-02-T08)."""
    if line.base_qty and Decimal(line.net or 0) > 0:
        return Decimal(line.net) / Decimal(line.base_qty)
    if line.base_unit_price is not None:
        return Decimal(line.base_unit_price)
    return Decimal(line.unit_price or 0) / base_ratio(line)


def base_rate(organisation: Any, document: Any, day: dt.date) -> Decimal:
    """Base currency per unit of ``document``'s currency on ``day`` (H-05 edge case: currency
    receipts are costed at the R-02 rate of the receipt's date): 1 for a base-currency
    document; else the R-01 resolver's rate for the day, falling back to the document's own rate
    when no rate is known."""
    from numo9.currencies.rates import RateMissing, base_currency, resolve_rate

    currency = (getattr(document, "currency", "") or "").upper()
    if not currency or currency == base_currency(organisation).upper():
        return Decimal(1)
    try:
        return Decimal(resolve_rate(organisation, currency, day).rate)
    except RateMissing:
        return Decimal(getattr(document, "exchange_rate", None) or 1)


def _base(qty: Decimal) -> Decimal:
    return Decimal(qty).quantize(_QTY, rounding=ROUND_HALF_UP)


# ---- goods receipts (H-04-T06) ----------------------------------------------------------------


class InventorySink:
    """The E-01 stock movement sink of H-04 (module docstring)."""

    def record(self, movements: Sequence[Any]) -> None:
        from numo9.purchases.models import GoodsReceipt, PurchaseOrderLine

        from .locations import default_location

        if not movements:
            return
        receipt = GoodsReceipt._base_manager.select_related("purchase_order").get(
            pk=movements[0].receipt_id
        )
        organisation = receipt.organisation
        with org_context(organisation), transaction.atomic():
            grni = grni_account(organisation)
            location = default_location(organisation)
            lines: list[MovementLine] = []
            po_lines = []
            rate = base_rate(organisation, receipt.purchase_order, receipt.date)
            for movement in movements:
                po_line = PurchaseOrderLine._base_manager.select_related("item").get(
                    pk=movement.po_line_id
                )
                po_lines.append(po_line)
                if movement.reason == "reversal":
                    lines.extend(self._reversals(receipt, po_line))
                    continue
                lines.append(
                    MovementLine(
                        po_line.item,
                        location,
                        _base(Decimal(movement.quantity) * base_ratio(po_line)),
                        MovementType.RECEIPT,
                        unit_cost=base_cost(po_line) * rate,
                        contra_account=grni,
                        source_line_id=str(po_line.public_id),
                        contact=receipt.purchase_order.contact,
                        description=_("Received on %(order)s")
                        % {"order": receipt.purchase_order.number or ""},
                    )
                )
            reversal = movements[0].reason == "reversal"
            # A receipt posts on its date; its reversal on the day it is reversed.
            day = local_date(organisation, timezone.now()) if reversal else receipt.date
            MovementService.record(
                lines,
                date=day,
                source_type=sources.GOODS_RECEIPT,
                source_id=str(receipt.public_id),
                narration=(
                    _("Reversal of receipt on %(order)s") if reversal else _("Receipt on %(order)s")
                )
                % {"order": receipt.purchase_order.number or str(receipt.purchase_order)},
                journal_type=JournalType.PURCHASE,
                module=LockModule.AP,
            )
            settle_grni(po_lines, day)

    @staticmethod
    def _reversals(receipt: Any, po_line: Any) -> list[MovementLine]:
        originals = StockMovement._base_manager.filter(
            organisation_id=receipt.organisation_id,
            source_type=sources.GOODS_RECEIPT,
            source_id=str(receipt.public_id),
            source_line_id=str(po_line.public_id),
            reversal_of__isnull=True,
            reversed_by__isnull=True,
        ).select_related("item", "location")
        grni = grni_account(receipt.organisation)
        return [
            MovementLine(
                m.item,
                m.location,
                -Decimal(m.base_qty),
                m.type,
                unit_cost=Decimal(m.unit_cost),
                contra_account=grni,
                source_line_id=m.source_line_id,
                reversal_of=m,
                contact=receipt.purchase_order.contact,
                description=_("Receipt reversed: %(reason)s")
                % {"reason": receipt.reversal_reason or ""},
            )
            for m in originals
        ]


# ---- GRNI clearing (H-04-T06) -------------------------------------------------------------------


def _received(po_line: Any) -> tuple[Decimal, Decimal]:
    rows = StockMovement._base_manager.filter(
        organisation_id=po_line.organisation_id,
        source_type=sources.GOODS_RECEIPT,
        source_line_id=str(po_line.public_id),
    ).values_list("base_qty", "total_cost")
    qty, value = ZERO, ZERO
    for base_qty, total in rows:
        qty += Decimal(base_qty)
        value += Decimal(total)
    return qty, value


def _billed(po_line: Any, including: Any = None, excluding: Any = None) -> tuple[Decimal, Any]:
    """Base quantity on posted bills of the PO line (the bill being approved counts already, the
    one being voided no longer) and the last such bill line."""
    from django.db.models import Q

    from numo9.purchases.models import BillLine

    posted = ~Q(document__status__in=("draft", "awaiting_approval", "void"))
    if including is not None:
        posted |= Q(document_id=including.pk)
    rows = BillLine._base_manager.filter(posted, po_line_id=po_line.pk)
    if excluding is not None:
        rows = rows.exclude(document_id=excluding.pk)
    lines = list(rows.select_related("account").order_by("document__approved_at", "pk"))
    qty = sum(
        (Decimal(bl.base_qty if bl.base_qty is not None else bl.quantity) for bl in lines), ZERO
    )
    return qty, (lines[-1] if lines else None)


def settle_grni(
    po_lines: Iterable[Any],
    date: dt.date,
    user: Any = ACTING,
    *,
    including: Any = None,
    excluding: Any = None,
) -> list[GrniClearing]:
    """Clear GRNI for ``po_lines`` up to the value received and billed (module docstring)."""
    made: list[GrniClearing] = []
    seen: set[int] = set()
    for po_line in po_lines:
        if po_line.pk in seen or not _tracked(po_line):
            continue
        seen.add(po_line.pk)
        organisation = po_line.organisation
        with org_context(organisation), transaction.atomic():
            received_qty, received_value = _received(po_line)
            billed_qty, last_line = _billed(po_line, including, excluding)
            target_qty = max(min(received_qty, billed_qty), ZERO)
            if received_qty <= 0 or target_qty <= 0:
                target_value = ZERO
            elif target_qty == received_qty:
                target_value = received_value
            else:
                target_value = (received_value * target_qty / received_qty).quantize(
                    CENT, rounding=ROUND_HALF_UP
                )
            rows = GrniClearing._base_manager.filter(po_line_id=po_line.pk)
            cleared_value = sum((Decimal(r.amount) for r in rows), ZERO)
            cleared_qty = sum((Decimal(r.qty) for r in rows), ZERO)
            delta = target_value - cleared_value
            if delta == 0 and target_qty == cleared_qty:
                continue
            grni = grni_account(organisation)
            if last_line is not None and last_line.account_id is not None:
                account = last_line.account
            else:  # every bill voided: undo against the account of the last clearing
                previous = rows.exclude(account__isnull=True).order_by("-pk").first()
                account = previous.account if previous is not None else None
            entry = None
            if delta != 0 and account is not None and account.pk != grni.pk:
                text = _("GRNI cleared — %(order)s, %(item)s") % {
                    "order": po_line.document.number or "",
                    "item": po_line.item.code,
                }
                debit, credit = (grni, account) if delta > 0 else (account, grni)
                contact = po_line.document.contact
                entry = post_journal(
                    JournalSpec(
                        date=date,
                        type=JournalType.PURCHASE,
                        narration=text,
                        source_type="purchases.purchase_order",
                        source_id=str(po_line.document.public_id),
                        lines=(
                            LineSpec(debit, debit=abs(delta), description=text, contact=contact),
                            LineSpec(credit, credit=abs(delta), description=text, contact=contact),
                        ),
                    ),
                    organisation=organisation,
                    user=user,
                    module=LockModule.AP,
                )
            made.append(
                GrniClearing._base_manager.create(
                    organisation=organisation,
                    po_line=po_line,
                    bill_line=last_line,
                    account=account,
                    date=date,
                    qty=target_qty - cleared_qty,
                    amount=delta,
                    journal_entry=entry,
                )
            )
    return made


# ---- bills ---------------------------------------------------------------------------------


def _unmatched_tracked(bill: Any) -> list[Any]:
    return [
        line
        for line in bill.lines.filter(po_line__isnull=True)
        .select_related("item__inventory_account", "account")
        .order_by("position", "pk")
        if _tracked(line) and Decimal(line.quantity) != 0
    ]


def bill_posted(bill: Any, user: Any = ACTING) -> None:
    """Bill approval (``numo9.purchases.bill_posting.approve``): tracked lines without a PO are
    receipts (H-04-T07), PO lines clear GRNI (H-04-T06)."""
    from .locations import default_location

    lines = _unmatched_tracked(bill)
    if lines:
        location = default_location(bill.organisation)
        MovementService.record(
            [
                MovementLine(
                    line.item,
                    location,
                    _base(Decimal(line.base_qty if line.base_qty is not None else line.quantity)),
                    MovementType.RECEIPT,
                    # In base currency at the bill's rate: what the bill debited (R-02).
                    unit_cost=base_cost(line) * Decimal(bill.exchange_rate or 1),
                    # The bill debited the line's account; the receipt moves it to Inventory.
                    contra_account=line.account,
                    source_line_id=str(line.public_id),
                    contact=bill.contact,
                    description=_("Received on bill %(number)s") % {"number": bill.number},
                )
                for line in lines
            ],
            date=bill.date,
            source_type=sources.BILL,
            source_id=str(bill.public_id),
            narration=_("Stock received on bill %(number)s — %(contact)s")
            % {"number": bill.number, "contact": bill.contact.display_name},
            journal_type=JournalType.PURCHASE,
            module=LockModule.AP,
            user=user,
        )
    po_lines = [
        line.po_line
        for line in bill.lines.filter(po_line__isnull=False).select_related("po_line__item")
    ]
    settle_grni(po_lines, bill.date, user, including=bill)


def bill_voided(bill: Any, user: Any = ACTING, date: dt.date | None = None) -> None:
    """Bill void: its landed costs (H-05-T11) and receipts are reversed and its GRNI clearing
    given back."""
    from .landed_cost import reverse_for_bill

    day = date or bill.date
    reverse_for_bill(bill, user, day, _("Bill %(number)s voided") % {"number": bill.number})
    received = list(
        StockMovement._base_manager.filter(
            organisation_id=bill.organisation_id,
            source_type=sources.BILL,
            source_id=str(bill.public_id),
            reversal_of__isnull=True,
            reversed_by__isnull=True,
        ).order_by("pk")
    )
    if received:
        MovementService.reverse(
            received,
            date=day,
            reason=_("Bill %(number)s voided") % {"number": bill.number},
            module=LockModule.AP,
            user=user,
        )
    po_lines = [
        line.po_line
        for line in bill.lines.filter(po_line__isnull=False).select_related("po_line__item")
    ]
    settle_grni(po_lines, day, user, excluding=bill)
