"""The movement service (H-04-T05): the one way stock moves — and the one way its journal posts.

    recorded = MovementService.record(
        [MovementLine(item, location, Decimal("10"), MovementType.RECEIPT,
                      unit_cost=Decimal("5"), contra_account=grni)],
        date=…, source_type="purchases.goods_receipt", source_id=…, module=LockModule.AP,
    )

In **one transaction** (the caller's, when there is one):

1. **validate** — tracked items of one organisation, quantities in the base unit (≠ 0, six
   decimals); the **lock dates** of ``module`` (and closed periods) for the date, even when
   nothing posts to the ledger (a transfer);
2. **cost** — each line's unit cost: its own (a goods receipt at the PO price, a bill line, a
   typed adjustment cost, a reversal at the reversed movement's cost), else the costing service
   (``numo9.inventory.costing``: H-05; a fixed-cost stub until then); total = qty × unit cost to
   the cent;
3. **stock** — ``StockLevelService.apply_many`` (row locks in item/location order, the negative
   and back-dated checks: ``InsufficientStock``);
4. **journal** — per line with a value and a ``contra_account``: in (qty > 0) **Dr Inventory /
   Cr contra**, out **Dr contra / Cr Inventory**, the item's inventory account (else the
   organisation's, provisioned when missing, H-01-T08); posted through ``post_journal()`` with
   the source document as the journal's source. A line whose contra is the inventory account
   itself, or a transfer (no contra), posts nothing. ``journal_entry=`` links the movements to a
   journal posted by the caller instead (nothing more posts);
5. **movements** — one append-only ``StockMovement`` row per line with its cost and journal.

Any failure rolls everything back: never stock without its journal, nor a journal without stock.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalType
from numo9.ledger.services import ACTING, post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import acting_user
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from .accounts import inventory_account
from .costing import costing_service, total_cost, unit_cost
from .models import QTY_PLACES, InventoryError, Location, MovementType, StockMovement
from .stock import StockChange, StockLevelService, item_label

ZERO = Decimal(0)
_QUANTUM = Decimal(1).scaleb(-QTY_PLACES)
#: Movement types that bring stock in when positive (the costing service's receipt side).
INBOUND = frozenset({MovementType.RECEIPT, MovementType.TRANSFER_IN, MovementType.ASSEMBLY_RECEIPT})


@dataclass(frozen=True)
class MovementLine:
    """One movement to record (module docstring)."""

    item: Any
    location: Location
    qty: Decimal  # signed, in the item's base unit
    type: str
    unit_cost: Decimal | None = None
    contra_account: Any = None
    source_line_id: str = ""
    description: str = ""
    reversal_of: StockMovement | None = None
    contact: Any = None
    batch_ref: str | None = None
    serial_ref: str | None = None


@dataclass
class Recorded:
    movements: list[StockMovement] = field(default_factory=list)
    journal_entry: Any = None
    journal_entries: list[Any] = field(default_factory=list)


def _quantity(value: Any) -> Decimal:
    qty = Decimal(value)
    if qty != qty.quantize(_QUANTUM):
        raise InventoryError(
            _("Use at most %(places)s decimals for a stock quantity.") % {"places": QTY_PLACES},
            code="inventory.stock.quantity_precision",
        )
    if qty == 0:
        raise InventoryError(
            _("A stock movement needs a quantity other than zero."),
            code="inventory.movement.zero",
        )
    return qty


def _cost(line: MovementLine, qty: Decimal, date: dt.date) -> Decimal:
    if line.unit_cost is not None:
        return unit_cost(line.unit_cost)
    if line.reversal_of is not None:
        return unit_cost(line.reversal_of.unit_cost)
    service = costing_service()
    if qty > 0 and line.type in INBOUND:
        return unit_cost(service.receipt_cost(line.item, line.location, qty, date))
    return unit_cost(service.issue_cost(line.item, line.location, abs(qty), date))


def _journal_lines(
    lines: Sequence[MovementLine], quantities: list[Decimal], totals: list[Decimal]
) -> list[LineSpec]:
    specs: list[LineSpec] = []
    for line, qty, total in zip(lines, quantities, totals, strict=True):
        if total == 0 or line.contra_account is None:
            continue
        inventory = inventory_account(line.item)
        if getattr(line.contra_account, "pk", line.contra_account) == inventory.pk:
            continue
        amount = abs(total)
        text = line.description or (
            f"{item_label(line.item)} {qty.normalize():f} @ {line.location.code}"
        )
        debit, credit = (
            (inventory, line.contra_account)
            if qty > 0
            else (
                line.contra_account,
                inventory,
            )
        )
        specs.append(LineSpec(debit, debit=amount, description=text, contact=line.contact))
        specs.append(LineSpec(credit, credit=amount, description=text, contact=line.contact))
    return specs


class MovementService:
    """See the module docstring."""

    @staticmethod
    def record(
        lines: Sequence[MovementLine],
        *,
        date: dt.date,
        source_type: str,
        source_id: str,
        narration: str = "",
        journal_type: str = JournalType.ADJUSTMENT,
        module: str = LockModule.GL,
        user: Any = ACTING,
        journal_entry: Any = None,
    ) -> Recorded:
        if not lines:
            return Recorded()
        organisations = {line.item.organisation_id for line in lines} | {
            line.location.organisation_id for line in lines
        }
        if len(organisations) != 1:
            raise InventoryError(
                _("A stock change belongs to one organisation."), code="inventory.stock.mixed"
            )
        organisation = lines[0].item.organisation
        person = acting_user() if user is ACTING else user
        from numo9.ledger.periods import assert_can_post

        with org_context(organisation), transaction.atomic():
            assert_can_post(organisation, date, person, module)
            quantities = [_quantity(line.qty) for line in lines]
            costs = [_cost(line, qty, date) for line, qty in zip(lines, quantities, strict=True)]
            totals = [total_cost(q, c) for q, c in zip(quantities, costs, strict=True)]
            StockLevelService.apply_many(
                StockChange(line.item, line.location, qty, date)
                for line, qty in zip(lines, quantities, strict=True)
            )
            entry = journal_entry
            if entry is None:
                specs = _journal_lines(lines, quantities, totals)
                if specs:
                    entry = post_journal(
                        JournalSpec(
                            date=date,
                            lines=specs,
                            type=journal_type,
                            narration=narration,
                            source_type=source_type,
                            source_id=source_id,
                        ),
                        organisation=organisation,
                        user=person,
                        module=module,
                    )
            creator = person if getattr(person, "is_authenticated", False) else None
            rows = [
                StockMovement(
                    organisation=organisation,
                    item=line.item,
                    location=line.location,
                    date=date,
                    type=line.type,
                    base_qty=qty,
                    unit_cost=cost,
                    total_cost=total,
                    source_type=source_type,
                    source_id=str(source_id),
                    source_line_id=str(line.source_line_id or ""),
                    journal_entry=entry,
                    reversal_of=line.reversal_of,
                    batch_ref=line.batch_ref,
                    serial_ref=line.serial_ref,
                    description=(line.description or "")[:300],
                    created_by=creator,
                )
                for line, qty, cost, total in zip(lines, quantities, costs, totals, strict=True)
            ]
            StockMovement._base_manager.bulk_create(rows)
            return Recorded(rows, entry, [entry] if entry is not None else [])

    @staticmethod
    def reverse(
        movements: Sequence[StockMovement],
        *,
        date: dt.date,
        reason: str,
        module: str = LockModule.GL,
        user: Any = ACTING,
    ) -> Recorded:
        """Reverse ``movements`` (H-04-T09, T12): one opposite movement each (``reversal_of``)
        at the same unit and total cost, with the source of the movement it reverses, and the
        **reversal of every journal** they posted (C-02 ``reverse``: the mirror entry on
        ``date``), in one transaction. A journal is reversed only with every movement it
        carries; a movement is reversed once; a reason is required."""
        from numo9.ledger.models import JournalEntry
        from numo9.ledger.periods import assert_can_post
        from numo9.ledger.services import reverse as reverse_journal

        reason = " ".join((reason or "").split())
        if len(reason) < 3:
            raise InventoryError(
                _("Say why the stock is reversed."), code="inventory.movement.reason"
            )
        if not movements:
            return Recorded()
        organisation = movements[0].organisation
        person = acting_user() if user is ACTING else user
        with org_context(organisation), transaction.atomic():
            ids = [m.pk for m in movements]
            locked = list(
                StockMovement._base_manager.select_for_update(of=("self",))
                .filter(pk__in=ids)
                .select_related("item", "location", "journal_entry")
                .order_by("pk")
            )
            for movement in locked:
                if movement.reversal_of_id is not None:
                    raise InventoryError(
                        _("A reversal can't be reversed: record a new movement instead."),
                        code="inventory.movement.reverse_reversal",
                    )
                if StockMovement._base_manager.filter(reversal_of_id=movement.pk).exists():
                    raise InventoryError(
                        _("This stock movement was already reversed."),
                        code="inventory.movement.reversed",
                    )
            assert_can_post(organisation, date, person, module)
            StockLevelService.apply_many(
                StockChange(m.item, m.location, -Decimal(m.base_qty), date) for m in locked
            )
            reversals: dict[int, Any] = {}
            for entry_id in sorted({m.journal_entry_id for m in locked if m.journal_entry_id}):
                carried = set(
                    StockMovement._base_manager.filter(journal_entry_id=entry_id).values_list(
                        "pk", flat=True
                    )
                )
                if not carried <= set(ids):
                    raise InventoryError(
                        _("Reverse every stock movement of the journal together."),
                        code="inventory.movement.partial_journal",
                    )
                entry = JournalEntry._base_manager.get(pk=entry_id)
                reversals[entry_id] = reverse_journal(
                    entry, date=date, narration=reason, user=person, module=module
                )
            creator = person if getattr(person, "is_authenticated", False) else None
            rows = [
                StockMovement(
                    organisation=organisation,
                    item=m.item,
                    location=m.location,
                    date=date,
                    type=m.type,
                    base_qty=-Decimal(m.base_qty),
                    unit_cost=m.unit_cost,
                    total_cost=-Decimal(m.total_cost),
                    source_type=m.source_type,
                    source_id=m.source_id,
                    source_line_id=m.source_line_id,
                    journal_entry=reversals.get(m.journal_entry_id or 0),
                    reversal_of=m,
                    batch_ref=m.batch_ref,
                    serial_ref=m.serial_ref,
                    description=reason[:300],
                    created_by=creator,
                )
                for m in locked
            ]
            StockMovement._base_manager.bulk_create(rows)
            entries = list(reversals.values())
            return Recorded(rows, entries[0] if entries else None, entries)
