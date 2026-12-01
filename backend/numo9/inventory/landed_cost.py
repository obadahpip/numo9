"""Landed cost (H-05-T11, ADR-0011 §6): a bill line's freight, duty, brokerage or insurance added
to the cost of the goods it brought in.

- ``split(amount, weights)`` — ``amount`` spread over ``weights`` to the cent, the **penny
  remainder to the largest line**: the parts always add up to the amount exactly.
- ``plan(bill_line, receipts, basis, weights=None, date=None)`` — the preview: per receipt
  movement its basis value (value, quantity or the weight entered), its share and the split of
  the share into the part still **on hand** (FIFO: what is left of the receipt's layer; moving
  average: the received quantity still in the item's scope, at most the receipt's) and the part
  already **sold**. Nothing is written.
- ``apply(...)`` — one journal **Dr Inventory** (on hand) / **Dr COGS** (sold) / **Cr the bill
  line's account** through ``post_journal()`` (AP lock), the on-hand parts as landed-cost
  revaluation movements (quantity 0, ``adjusts`` the receipt) linked to that journal, and the
  ``LandedCostAllocation`` with its lines — in one transaction.
- ``reverse_allocation(allocation, user, reason, date=None)`` — reverses the revaluations and the
  journal (a voided bill reverses its lines' allocations: ``hooks.bill_voided``).

Rules: the bill is posted; the line is not a stock line itself and has a positive amount; one
applied allocation per line; receipts are live receipt movements of the organisation (not
reversed); by weight each receipt needs a weight above zero; the date (the bill's by default) is
never before a receipt's date. The amount is the line's net in base currency at the bill's rate.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalType
from numo9.ledger.services import ACTING, post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import acting_user
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from . import sources
from .accounts import cogs_account, inventory_account
from .cost_engine import FifoState, ref_id, share
from .models import (
    CostBasis,
    InventoryError,
    LandedCostAllocation,
    LandedCostAllocationLine,
    LandedCostBasis,
    LandedCostStatus,
    MovementType,
    StockMovement,
)
from .stock import item_label

ZERO = Decimal(0)
CENT = Decimal("0.01")
#: Source type of landed-cost revaluations and journals (source id: the allocation).
LANDED_COST = sources.LANDED_COST
RECEIPT_TYPES = frozenset({MovementType.RECEIPT, MovementType.ASSEMBLY_RECEIPT})


def split(amount: Decimal, weights: Sequence[Decimal]) -> list[Decimal]:
    """``amount`` over ``weights`` to the cent; the remainder to the largest weight (first)."""
    total = sum((Decimal(w) for w in weights), ZERO)
    if not weights or total <= 0:
        raise InventoryError(
            _("Nothing to spread the cost over: the receipts' basis adds up to zero."),
            code="inventory.landed_cost.no_basis",
        )
    parts = [
        (Decimal(amount) * Decimal(w) / total).quantize(CENT, rounding=ROUND_HALF_UP)
        for w in weights
    ]
    largest = max(range(len(weights)), key=lambda i: (Decimal(weights[i]), -i))
    parts[largest] += Decimal(amount) - sum(parts, ZERO)
    return parts


@dataclass
class Share:
    receipt: StockMovement
    basis_value: Decimal
    amount: Decimal = ZERO
    on_hand_qty: Decimal = ZERO
    on_hand: Decimal = ZERO
    sold: Decimal = ZERO
    weight: Decimal | None = None


@dataclass
class Plan:
    bill_line: Any
    basis: str
    amount: Decimal
    date: dt.date
    shares: list[Share] = field(default_factory=list)

    @property
    def to_inventory(self) -> Decimal:
        return sum((s.on_hand for s in self.shares), ZERO)

    @property
    def to_cogs(self) -> Decimal:
        return sum((s.sold for s in self.shares), ZERO)


def _refuse(message: str, code: str) -> InventoryError:
    return InventoryError(message, code=code)


def line_amount(bill_line: Any) -> Decimal:
    """The bill line's net in base currency at the bill's rate."""
    bill = bill_line.document
    rate = Decimal(bill.exchange_rate or 1)
    return (Decimal(bill_line.net or 0) * rate).quantize(CENT, rounding=ROUND_HALF_UP)


def _check_line(bill_line: Any) -> None:
    bill = bill_line.document
    if not bill.is_posted:
        raise _refuse(
            _("Approve the bill first: only a posted bill's line can be allocated to receipts."),
            "inventory.landed_cost.bill_not_posted",
        )
    if bill_line.item_id is not None and bill_line.item.is_tracked:
        raise _refuse(
            _("This line is stock itself: allocate a freight, duty or other cost line instead."),
            "inventory.landed_cost.stock_line",
        )
    if bill_line.account_id is None:
        raise _refuse(
            _("Give the line an account before allocating it."), "inventory.landed_cost.account"
        )
    taken = LandedCostAllocation._base_manager.filter(
        bill_line_id=bill_line.pk, status=LandedCostStatus.APPLIED, deleted_at__isnull=True
    ).exists()
    if taken:
        raise _refuse(
            _("This line is already allocated to receipts: reverse that allocation first."),
            "inventory.landed_cost.already_allocated",
        )


def _receipts(organisation: Any, ids: Sequence[Any]) -> list[StockMovement]:
    if not ids:
        raise _refuse(
            _("Choose at least one receipt to allocate the cost to."),
            "inventory.landed_cost.no_receipts",
        )
    wanted = [str(x) for x in ids]
    rows = list(
        StockMovement._base_manager.filter(organisation_id=organisation.pk, public_id__in=wanted)
        .select_related("item", "location")
        .order_by("date", "pk")
    )
    if len(rows) != len(set(wanted)):
        raise _refuse(
            _("A chosen receipt doesn't exist in this organisation."),
            "inventory.landed_cost.receipt_unknown",
        )
    for row in rows:
        reversed_already = StockMovement._base_manager.filter(reversal_of_id=row.pk).exists()
        if (
            row.type not in RECEIPT_TYPES
            or Decimal(row.base_qty) <= 0
            or row.reversal_of_id is not None
            or reversed_already
        ):
            raise _refuse(
                _("Only live stock receipts take a landed cost (%(item)s on %(date)s isn't one).")
                % {"item": item_label(row.item), "date": row.date.isoformat()},
                "inventory.landed_cost.not_a_receipt",
            )
    return rows


def _on_hand_qty(receipt: StockMovement, day: dt.date) -> Decimal:
    """How much of ``receipt`` is still on hand in its costing scope (module docstring)."""
    from .ledger_costing import LedgerCostingService

    state = LedgerCostingService()._quote(receipt.item, receipt.location, day)
    received = Decimal(receipt.base_qty)
    if isinstance(state, FifoState):
        return sum((layer.qty for layer in state.layers if ref_id(layer.ref) == receipt.pk), ZERO)
    return min(received, max(Decimal(state.qty), ZERO))


def plan(
    bill_line: Any,
    receipts: Sequence[Any],
    basis: str = LandedCostBasis.VALUE,
    weights: dict[str, Any] | None = None,
    date: dt.date | None = None,
) -> Plan:
    """The allocation preview (module docstring); refuses with an ``InventoryError``."""
    organisation = bill_line.organisation
    if basis not in LandedCostBasis.values:
        raise InventoryError.on(
            "basis", _("Choose by value, by quantity or by weight."), "inventory.landed_cost.basis"
        )
    with org_context(organisation):
        _check_line(bill_line)
        amount = line_amount(bill_line)
        if amount <= 0:
            raise _refuse(
                _("Only a line with an amount above zero can be allocated."),
                "inventory.landed_cost.amount",
            )
        rows = _receipts(organisation, receipts)
        day = date or max([bill_line.document.date, *(r.date for r in rows)])
        if any(r.date > day for r in rows):
            raise InventoryError.on(
                "date",
                _("Date the allocation on or after the last receipt (%(date)s).")
                % {"date": max(r.date for r in rows).isoformat()},
                "inventory.landed_cost.date",
            )
        shares: list[Share] = []
        for row in rows:
            if basis == LandedCostBasis.VALUE:
                shares.append(Share(row, Decimal(row.total_cost)))
            elif basis == LandedCostBasis.QUANTITY:
                shares.append(Share(row, Decimal(row.base_qty)))
            else:
                raw = (weights or {}).get(str(row.public_id))
                try:
                    weight = Decimal(str(raw)) if raw not in (None, "") else ZERO
                except ArithmeticError:
                    weight = ZERO
                if weight <= 0:
                    raise InventoryError.on(
                        "weights",
                        _("Enter the weight of %(item)s received on %(date)s.")
                        % {"item": item_label(row.item), "date": row.date.isoformat()},
                        "inventory.landed_cost.weight",
                    )
                shares.append(Share(row, weight, weight=weight))
        for each, part in zip(shares, split(amount, [s.basis_value for s in shares]), strict=True):
            each.amount = part
            each.on_hand_qty = _on_hand_qty(each.receipt, day)
            each.on_hand = share(part, each.on_hand_qty, Decimal(each.receipt.base_qty))
            each.sold = part - each.on_hand
        return Plan(bill_line, basis, amount, day, shares)


def apply(
    bill_line: Any,
    receipts: Sequence[Any],
    basis: str = LandedCostBasis.VALUE,
    weights: dict[str, Any] | None = None,
    date: dt.date | None = None,
    user: Any = ACTING,
) -> LandedCostAllocation:
    """Post the allocation (module docstring)."""
    from numo9.items.models import Item

    from .movements import MovementLine, MovementService

    person = acting_user() if user is ACTING else user
    organisation = bill_line.organisation
    with org_context(organisation), transaction.atomic():
        from numo9.purchases.models import BillLine

        locked = (
            BillLine._base_manager.select_for_update(of=("self",))
            .select_related("document", "account", "item")
            .get(pk=bill_line.pk)
        )
        items = sorted({r.item_id for r in _receipts(organisation, receipts)})
        list(Item._base_manager.select_for_update().filter(pk__in=items).values("pk"))
        made = plan(locked, receipts, basis, weights, date)
        bill = locked.document
        allocation = LandedCostAllocation(
            organisation=organisation,
            bill_line=locked,
            basis=made.basis,
            amount=made.amount,
            date=made.date,
        )
        if getattr(person, "is_authenticated", False):
            allocation.created_by = person
        allocation.save()
        text = _("Landed cost from bill %(number)s — %(line)s") % {
            "number": bill.number or "",
            "line": (locked.description or "")[:80],
        }
        specs: list[LineSpec] = []
        for each in made.shares:
            item = each.receipt.item
            label = f"{text} · {item_label(item)}"
            if each.on_hand:
                specs.append(
                    LineSpec(inventory_account(item), debit=each.on_hand, description=label)
                )
            if each.sold:
                specs.append(LineSpec(cogs_account(item), debit=each.sold, description=label))
        assert locked.account is not None  # noqa: S101 — _check_line refuses a line without one
        specs.append(
            LineSpec(locked.account, credit=made.amount, description=text, contact=bill.contact)
        )
        entry = post_journal(
            JournalSpec(
                date=made.date,
                lines=specs,
                type=JournalType.PURCHASE,
                narration=text,
                source_type=LANDED_COST,
                source_id=str(allocation.public_id),
            ),
            organisation=organisation,
            user=person,
            module=LockModule.AP,
        )
        on_hand = [s for s in made.shares if s.on_hand]
        revaluations: dict[int, StockMovement] = {}
        if on_hand:
            done = MovementService.record(
                [
                    MovementLine(
                        s.receipt.item,
                        s.receipt.location,
                        ZERO,
                        MovementType.REVALUATION,
                        contra_account=locked.account,
                        description=text[:300],
                        total=s.on_hand,
                        adjusts=s.receipt,
                        cost_basis=CostBasis.LANDED_COST,
                    )
                    for s in on_hand
                ],
                date=made.date,
                source_type=LANDED_COST,
                source_id=str(allocation.public_id),
                module=LockModule.AP,
                user=person,
                journal_entry=entry,
            )
            revaluations = {s.receipt.pk: m for s, m in zip(on_hand, done.movements, strict=True)}
        LandedCostAllocationLine._base_manager.bulk_create(
            LandedCostAllocationLine(
                organisation=organisation,
                allocation=allocation,
                receipt=s.receipt,
                weight=s.weight,
                basis_value=s.basis_value,
                amount=s.amount,
                on_hand_qty=s.on_hand_qty,
                on_hand_amount=s.on_hand,
                sold_amount=s.sold,
                revaluation=revaluations.get(s.receipt.pk),
            )
            for s in made.shares
        )
        allocation.journal_entry = entry
        allocation.save(update_fields=["journal_entry", "updated_at"])
        return allocation


def reverse_allocation(
    allocation: LandedCostAllocation,
    user: Any = ACTING,
    *,
    reason: str,
    date: dt.date | None = None,
) -> LandedCostAllocation:
    """Reverse an applied allocation: its revaluations and journal (module docstring)."""
    from numo9.ledger.services import reverse as reverse_journal

    from .movements import MovementService

    person = acting_user() if user is ACTING else user
    organisation = allocation.organisation
    with org_context(organisation), transaction.atomic():
        locked = LandedCostAllocation._base_manager.select_for_update().get(pk=allocation.pk)
        if locked.status != LandedCostStatus.APPLIED:
            raise _refuse(
                _("This landed cost was already reversed."), "inventory.landed_cost.reversed"
            )
        day = date or locked.date
        revaluations = list(
            StockMovement._base_manager.filter(
                organisation_id=organisation.pk,
                source_type=LANDED_COST,
                source_id=str(locked.public_id),
                reversal_of__isnull=True,
            )
            .select_related("item", "location", "journal_entry")
            .order_by("pk")
        )
        if revaluations:
            done = MovementService.reverse(
                revaluations, date=day, reason=reason, module=LockModule.AP, user=person
            )
            locked.reversal_entry = done.journal_entry
        elif locked.journal_entry is not None:
            locked.reversal_entry = reverse_journal(
                locked.journal_entry, date=day, narration=reason, user=person, module=LockModule.AP
            )
        locked.status = LandedCostStatus.REVERSED
        locked.save(update_fields=["status", "reversal_entry", "updated_at"])
        return locked


def reverse_for_bill(bill: Any, user: Any, date: dt.date, reason: str) -> None:
    """A voided bill takes its lines' landed costs back."""
    for allocation in LandedCostAllocation._base_manager.filter(
        bill_line__document_id=bill.pk, status=LandedCostStatus.APPLIED
    ).order_by("pk"):
        reverse_allocation(allocation, user, reason=reason, date=max(date, allocation.date))
