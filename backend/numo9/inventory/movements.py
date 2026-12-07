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
   typed adjustment cost, a reversal at the reversed movement's cost), else the costing service.
   Since H-05-T08 that is ``numo9.inventory.ledger_costing.LedgerCostingService``: a costing
   session costs the lines one after the other through the moving average / FIFO machine of the
   setting in force (item rows locked first), records the cost basis, and once the movements are
   saved stores the cost state and posts the corrections (back-orders filled, reversals of
   corrected movements) as quantity-0 revaluation movements with their journal; a back-dated
   movement then recalculates the later costs of its item (``numo9.inventory.recalc``, H-05-T09).
   A costing service without sessions (the H-04 stub, a test's) is asked for one quote per line;
3. **stock** — ``StockLevelService.apply_many`` (row locks in item/location order, the negative
   and back-dated checks: ``InsufficientStock``);
4. **journal** — per line with a value and a ``contra_account``: in (qty > 0) **Dr Inventory /
   Cr contra**, out **Dr contra / Cr Inventory**, the item's inventory account (else the
   organisation's, provisioned when missing, H-01-T08); posted through ``post_journal()`` with
   the source document as the journal's source. A line whose contra is the inventory account
   itself, or a transfer (no contra), posts nothing. ``journal_entry=`` links the movements to a
   journal posted by the caller instead (nothing more posts);
5. **movements** — one append-only ``StockMovement`` row per line with its cost and journal;
6. **batches and serial numbers** (H-06-T05) — for batch- / serial-tracked items, checked and
   planned before the stock moves and written with the movements
   (``numo9.inventory.tracking.TrackingSession``: links, batch levels, serial status);
7. **snapshots** (H-10-T02) — the daily stock snapshots are marked changed from the movement's
   date (``numo9.inventory.snapshots.mark_changed``), so the next build rebuilds them.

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
from .models import (
    QTY_PLACES,
    CostBasis,
    InventoryError,
    Location,
    MovementType,
    StockMovement,
)
from .snapshots import mark_changed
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
    #: H-05: a revaluation's value (quantity 0), the movement it belongs to and its cost basis.
    total: Decimal | None = None
    adjusts: StockMovement | None = None
    cost_basis: str | None = None
    #: H-06-T05: the batches / serial numbers moved (``numo9.inventory.tracking.Tracking``) —
    #: required for batch- and serial-tracked items unless they can be derived.
    tracking: Any = None


@dataclass
class Recorded:
    movements: list[StockMovement] = field(default_factory=list)
    journal_entry: Any = None
    journal_entries: list[Any] = field(default_factory=list)
    #: H-06-T07: ``{"code", "detail"}`` warnings (an expired batch issued under "warn").
    warnings: list[dict[str, str]] = field(default_factory=list)


def _quantity(value: Any, kind: str = "") -> Decimal:
    qty = Decimal(value)
    if kind == MovementType.REVALUATION:
        if qty != 0:
            raise InventoryError(
                _("A cost revaluation changes value only: its quantity is zero."),
                code="inventory.movement.revaluation_qty",
            )
        return qty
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


def _given_total(line: MovementLine, qty: Decimal) -> Decimal | None:
    """The cost a line brings (its document's, or the reversed movement's), else None."""
    if line.unit_cost is not None:
        return total_cost(qty, unit_cost(line.unit_cost))
    if line.reversal_of is not None:
        reversed_qty = Decimal(line.reversal_of.base_qty)
        if reversed_qty == -qty:
            return -Decimal(line.reversal_of.total_cost)
        return total_cost(qty, unit_cost(line.reversal_of.unit_cost))
    return None


@dataclass
class _Costs:
    units: list[Decimal]
    totals: list[Decimal]
    bases: list[str]


def _legacy_costs(
    lines: Sequence[MovementLine], quantities: list[Decimal], date: dt.date
) -> _Costs:
    """A costing service without sessions (the H-04 stub, a test's): one quote per line; a
    transfer-in without a cost takes its transfer-out's."""
    costs = _Costs([], [], [])
    outs: dict[tuple[int, str], tuple[Decimal, Decimal]] = {}
    for line, qty in zip(lines, quantities, strict=True):
        if line.type == MovementType.REVALUATION:
            costs.units.append(ZERO)
            costs.totals.append(Decimal(line.total or 0).quantize(Decimal("0.01")))
            costs.bases.append(line.cost_basis or CostBasis.CORRECTION)
            continue
        key = (line.item.pk, str(line.source_line_id or ""))
        if line.type == MovementType.TRANSFER_IN and line.unit_cost is None and key in outs:
            unit, out_total = outs[key]
            costs.units.append(unit)
            costs.totals.append(-out_total)
            costs.bases.append(CostBasis.TRANSFER)
            continue
        cost = _cost(line, qty, date)
        total = total_cost(qty, cost)
        if line.type == MovementType.TRANSFER_OUT:
            outs[key] = (cost, total)
        costs.units.append(cost)
        costs.totals.append(total)
        costs.bases.append(
            CostBasis.REVERSAL
            if line.reversal_of is not None
            else CostBasis.DOCUMENT
            if line.unit_cost is not None
            else CostBasis.COSTING
        )
    return costs


def _session_costs(
    session: Any, lines: Sequence[MovementLine], quantities: list[Decimal], date: dt.date
) -> _Costs:
    costs = _Costs([], [], [])
    for line, qty in zip(lines, quantities, strict=True):
        if line.type == MovementType.REVALUATION:
            given = Decimal(line.total or 0).quantize(Decimal("0.01"))
            if line.cost_basis != CostBasis.CORRECTION:
                session.cost(line, qty, date, given)
            costs.units.append(ZERO)
            costs.totals.append(given)
            costs.bases.append(line.cost_basis or CostBasis.CORRECTION)
            continue
        costed = session.cost(line, qty, date, _given_total(line, qty))
        costs.units.append(unit_cost(costed.unit_cost))
        costs.totals.append(costed.total)
        costs.bases.append(costed.basis)
    return costs


def _session(organisation: Any, costing: bool) -> Any:
    service = costing_service()
    if not costing or not hasattr(service, "session"):
        return None
    return service.session(organisation)


def _recalculate(organisation: Any, session: Any, person: Any) -> None:
    """Back-dated movements: recalculate the later costs of their items (H-05-T09)."""
    if session.backdated:
        from .recalc import after_backdated

        after_backdated(organisation, dict(session.backdated), person)


def _lock_items(lines: Sequence[MovementLine]) -> None:
    """Costing reads and writes an item's cost state: one costing of an item at a time (item
    rows locked in id order, before the stock levels — the same order everywhere)."""
    from numo9.items.models import Item

    ids = sorted({int(line.item.pk) for line in lines})
    list(Item._base_manager.select_for_update().filter(pk__in=ids).order_by("pk").values("pk"))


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
            if qty > 0 or (qty == 0 and total > 0)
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
        costing: bool = True,
    ) -> Recorded:
        """Record ``lines`` (module docstring); ``costing=False`` for a cost correction posted
        by the costing itself (its state already counts it)."""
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
            quantities = [_quantity(line.qty, line.type) for line in lines]
            session = _session(organisation, costing)
            if session is not None:
                _lock_items(lines)
                priced = _session_costs(session, lines, quantities, date)
            else:
                priced = _legacy_costs(lines, quantities, date)
            costs, totals = priced.units, priced.totals
            from .tracking import TrackingSession

            tracker = TrackingSession(organisation, date, source_type)
            plans = tracker.prepare(lines, quantities)
            StockLevelService.apply_many(
                StockChange(line.item, line.location, qty, date)
                for line, qty in zip(lines, quantities, strict=True)
                if qty != 0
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
                    batch_ref=line.batch_ref or (plan.batch_ref if plan else None),
                    serial_ref=line.serial_ref or (plan.serial_ref if plan else None),
                    description=(line.description or "")[:300],
                    created_by=creator,
                    cost_basis=basis,
                    adjusts=line.adjusts,
                )
                for line, qty, cost, total, basis, plan in zip(
                    lines, quantities, costs, totals, priced.bases, plans, strict=True
                )
            ]
            StockMovement._base_manager.bulk_create(rows)
            mark_changed(organisation.pk, date)  # H-10-T02: daily snapshots from this date
            tracker.finish(rows)
            from numo9.public_api.events import stock_moved

            stock_moved(rows)  # W-01-T21: webhook event, in the movements' transaction
            if session is not None:
                session.finish(rows, person, module)
                _recalculate(organisation, session, person)
            return Recorded(
                rows, entry, [entry] if entry is not None else [], list(tracker.warnings)
            )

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
                .select_related("item", "location", "journal_entry", "adjusts")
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
            session = _session(organisation, True)
            if session is not None:
                _lock_items([MovementLine(m.item, m.location, ZERO, m.type) for m in locked])
                for m in locked:
                    session.cost(
                        MovementLine(
                            m.item,
                            m.location,
                            -Decimal(m.base_qty),
                            m.type,
                            reversal_of=m,
                            source_line_id=m.source_line_id,
                            adjusts=m.adjusts,
                        ),
                        -Decimal(m.base_qty),
                        date,
                        -Decimal(m.total_cost),
                    )
            from .tracking import TrackingSession

            tracker = TrackingSession(organisation, date, locked[0].source_type)
            tracker.prepare(
                [
                    MovementLine(
                        m.item,
                        m.location,
                        -Decimal(m.base_qty),
                        m.type,
                        reversal_of=m,
                        source_line_id=m.source_line_id,
                    )
                    for m in locked
                ],
                [-Decimal(m.base_qty) for m in locked],
                outbound_first=True,
            )
            StockLevelService.apply_many(
                StockChange(m.item, m.location, -Decimal(m.base_qty), date)
                for m in locked
                if Decimal(m.base_qty) != 0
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
                    cost_basis=CostBasis.REVERSAL,
                    adjusts=m.adjusts,
                )
                for m in locked
            ]
            StockMovement._base_manager.bulk_create(rows)
            mark_changed(organisation.pk, date)  # H-10-T02
            tracker.finish(rows)
            from numo9.public_api.events import stock_moved

            stock_moved(rows)  # W-01-T21: webhook event, in the movements' transaction
            if session is not None:
                session.finish(rows, person, module)
                _recalculate(organisation, session, person)
            entries = list(reversals.values())
            return Recorded(rows, entries[0] if entries else None, entries, list(tracker.warnings))
