"""The costing service of H-05 (H-05-T08, ADR-0011): what ``MovementService`` asks for the cost of
every movement once the fixed-cost stub is replaced.

``LedgerCostingService`` — installed at start-up (``InventoryConfig.ready``):

- ``receipt_cost`` / ``issue_cost`` — the quotes of the ``CostingService`` protocol (the current
  average, or the oldest FIFO layer's cost), changing nothing;
- ``session(organisation)`` — a ``CostingSession`` for one ``MovementService`` call: it costs the
  call's lines **one after the other** through the cost machine of the setting in force on the
  date (``step``), keeps the states in memory, and after the movements are saved
  (``finish``) stores the states (``ItemCost`` / ``CostLayer``) and posts the **corrections**:
  back-orders filled by a receipt (H-05-T10) and the difference between a movement's recorded
  cost and the cost the machine gives it (a reversal of a corrected issue, a FIFO receipt
  reversal) — as quantity-0 revaluation movements with their journal (Inventory against the
  corrected movement's contra).

``step(state, per_location, s)`` — the one place a movement meets the machine, shared with the
replay (``replay_item``, also used to build a missing or stale cache and by the back-dated
recalculation of H-05-T09): it returns the **expected effective cost** of the movement.

A movement's *effective* cost is its total cost plus the corrections that adjust it.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils.translation import gettext as _

from . import sources
from .cost_engine import (
    AverageState,
    CostState,
    FifoState,
    Outcome,
    money,
    new_state,
    per_unit,
    ref_id,
)
from .costing import strategy
from .costing_settings import Regime, regime_on, regimes
from .models import CostBasis, MovementType, StockMovement
from .stock import format_qty

ZERO = Decimal(0)
TRANSFERS = frozenset({MovementType.TRANSFER_OUT, MovementType.TRANSFER_IN})
#: Source type of a cost correction (its source id: the corrected movement's public id).
COST_CORRECTION = sources.COST_CORRECTION


class Pending:
    """A movement of the current call before it is saved: its ``pk`` is set once it is."""

    pk: int | None = None

    def __repr__(self) -> str:  # pragma: no cover — debugging aid
        return f"Pending({self.pk})"


@dataclass
class Step:
    """One movement as the machine sees it (live or replayed)."""

    ref: Any
    type: str
    qty: Decimal
    basis: str
    date: dt.date | None = None
    #: The recorded total: a document's or a reversal's cost (None: the machine decides).
    recorded: Decimal | None = None
    #: A reversal: the reversed movement and its effective cost.
    reverses: Any = None
    reverses_effective: Decimal | None = None
    #: A transfer-in: the expected cost of its transfer-out (negative).
    pair_expected: Decimal | None = None
    adjusts: Any = None


def step(state: CostState, per_location: bool, s: Step) -> tuple[Decimal, Outcome | None]:
    """The expected effective total of ``s`` (signed), applying it to ``state``."""
    qty = Decimal(s.qty)
    if s.type == MovementType.REVALUATION:
        amount = Decimal(s.recorded or 0)
        return amount, state.value_event(s.adjusts, amount)
    if s.type in TRANSFERS and not per_location:
        # Organisation-wide costing: a transfer moves quantity between locations, not value.
        if s.recorded is not None:
            return Decimal(s.recorded), None
        if s.type == MovementType.TRANSFER_IN and s.pair_expected is not None:
            return -Decimal(s.pair_expected), None
        unit = state.quote_issue() if qty < 0 else state.quote_receipt()
        return money(qty * unit), None
    if s.reverses is not None:
        effective = Decimal(s.reverses_effective or 0)
        if qty > 0:
            out = _reverse_issue(state, s, qty, -effective)
            return -effective, out
        out = state.reverse_receipt(s.reverses, -qty, -effective)
        return out.total, out
    if qty > 0:
        if s.type == MovementType.TRANSFER_IN and s.pair_expected is not None:
            total = -Decimal(s.pair_expected)
        elif s.recorded is not None:
            total = Decimal(s.recorded)
        else:
            total = money(qty * state.quote_receipt())
        return total, _receive(state, s, qty, total)
    if s.recorded is not None and isinstance(state, AverageState):
        # A document's own outgoing cost (or an issue recorded before H-05): kept as recorded.
        out = state.reverse_receipt(s.ref, -qty, Decimal(s.recorded))
        return Decimal(s.recorded), out
    out = state.issue(s.ref, -qty)
    return out.total, out


def _receive(state: CostState, s: Step, qty: Decimal, total: Decimal) -> Outcome:
    if isinstance(state, FifoState):
        return state.receive(s.ref, qty, total, s.date)
    return state.receive(s.ref, qty, total)


def _reverse_issue(state: CostState, s: Step, qty: Decimal, expected: Decimal) -> Outcome:
    if isinstance(state, FifoState):
        return state.reverse_issue(s.reverses, qty, expected, s.date)
    return state.reverse_issue(s.reverses, qty, expected)


# ---- effective costs and the replay --------------------------------------------------------------


def corrections_of(movement_ids: Iterable[int]) -> dict[int, Decimal]:
    """Σ corrections per corrected movement."""
    ids = list(movement_ids)
    if not ids:
        return {}
    rows = (
        StockMovement._base_manager.filter(adjusts_id__in=ids, cost_basis=CostBasis.CORRECTION)
        .values("adjusts_id")
        .annotate(total=Sum("total_cost"))
        .order_by()
    )
    return {int(row["adjusts_id"]): Decimal(row["total"] or 0) for row in rows}


def effective_cost(movement: StockMovement) -> Decimal:
    return Decimal(movement.total_cost) + corrections_of([movement.pk]).get(movement.pk, ZERO)


def _regime_end(organisation: Any, regime: Regime) -> dt.date | None:
    begin = regime.start or dt.date.min
    later = [r.start for r in regimes(organisation) if r.start is not None and begin < r.start]
    return min(later) if later else None


@dataclass
class Replay:
    """The result of replaying an item under one setting."""

    regime: Regime
    states: dict[tuple[int, int | None], CostState] = field(default_factory=dict)
    expected: dict[int, Decimal] = field(default_factory=dict)
    actual: dict[int, Decimal] = field(default_factory=dict)
    movements: list[StockMovement] = field(default_factory=list)
    outcomes: dict[int, Outcome] = field(default_factory=dict)
    before: dict[int, tuple[Decimal, Decimal, Decimal]] = field(default_factory=dict)


def _opening(
    organisation: Any, item_id: int, regime: Regime
) -> dict[tuple[int, int | None], tuple[Decimal, Decimal]]:
    """Σ quantity and Σ effective value per scope of the movements before the setting starts."""
    if regime.start is None:
        return {}
    before = StockMovement._base_manager.filter(
        organisation_id=organisation.pk, item_id=item_id, date__lt=regime.start
    )
    opening: dict[tuple[int, int | None], list[Decimal]] = defaultdict(lambda: [ZERO, ZERO])
    for location_id, qty, total in before.exclude(cost_basis=CostBasis.CORRECTION).values_list(
        "location_id", "base_qty", "total_cost"
    ):
        scope = regime.scope(item_id, location_id)
        opening[scope][0] += Decimal(qty)
        opening[scope][1] += Decimal(total)
    for location_id, total in StockMovement._base_manager.filter(
        organisation_id=organisation.pk,
        item_id=item_id,
        cost_basis=CostBasis.CORRECTION,
        adjusts__date__lt=regime.start,
    ).values_list("location_id", "total_cost"):
        opening[regime.scope(item_id, location_id)][1] += Decimal(total)
    return {scope: (q, v) for scope, (q, v) in opening.items()}


def replay_item(
    organisation: Any, item_id: int, regime: Regime, *, upto: int | None = None
) -> Replay:
    """Replay the item's movements under ``regime`` in (date, id) order (ADR-0011 §4): the state
    of each scope at the end (or just before movement ``upto``), and each movement's expected and
    actual effective cost. Corrections are folded into the movement they adjust."""
    end = _regime_end(organisation, regime)
    rows = StockMovement._base_manager.filter(organisation_id=organisation.pk, item_id=item_id)
    if regime.start is not None:
        rows = rows.filter(date__gte=regime.start)
    if end is not None:
        rows = rows.filter(date__lt=end)
    movements = list(
        rows.exclude(cost_basis=CostBasis.CORRECTION)
        .select_related("reversal_of", "location")
        .order_by("date", "pk")
    )
    corrections = corrections_of([m.pk for m in movements])
    result = Replay(regime, movements=movements)
    for scope, (qty, value) in _opening(organisation, item_id, regime).items():
        result.states[scope] = new_state(regime.method, qty, value)
    pairs: dict[tuple[str, str, str], Decimal] = {}
    outside: dict[int, Decimal] = {}
    for movement in movements:
        if upto is not None and movement.pk == upto:
            break
        scope = regime.scope(item_id, movement.location_id)
        state = result.states.get(scope)
        if state is None:
            state = result.states[scope] = new_state(regime.method)
        actual = Decimal(movement.total_cost) + corrections.get(movement.pk, ZERO)
        result.actual[movement.pk] = actual
        s = _replay_step(movement, regime, actual, result.expected, pairs, outside)
        result.before[movement.pk] = (state.qty, state.valuation, state.average)
        expected, out = step(state, regime.per_location, s)
        result.expected[movement.pk] = expected
        if out is not None:
            result.outcomes[movement.pk] = out
            for fill in out.fills:
                target = ref_id(fill.ref)
                if target in result.expected:
                    result.expected[target] += fill.correction
        if movement.type == MovementType.TRANSFER_OUT:
            pairs[_pair_key(movement)] = expected
    return result


def _pair_key(movement: Any) -> tuple[str, str, str]:
    return (movement.source_type, movement.source_id, movement.source_line_id)


def _replay_step(
    movement: StockMovement,
    regime: Regime,
    actual: Decimal,
    expected: dict[int, Decimal],
    pairs: dict[tuple[str, str, str], Decimal],
    outside: dict[int, Decimal],
) -> Step:
    basis = movement.cost_basis
    s = Step(
        ref=movement.pk,
        type=movement.type,
        qty=Decimal(movement.base_qty),
        basis=basis,
        date=movement.date,
        adjusts=movement.adjusts_id,
    )
    if movement.type == MovementType.REVALUATION:
        s.recorded = Decimal(movement.total_cost)
        return s
    if movement.type in TRANSFERS and not regime.per_location:
        s.recorded = actual
        return s
    if movement.reversal_of_id is not None:
        target = movement.reversal_of_id
        if target not in expected and target not in outside:
            assert movement.reversal_of is not None  # noqa: S101 — select_related
            outside[target] = effective_cost(movement.reversal_of)
        s.reverses = target
        s.reverses_effective = expected.get(target, outside.get(target))
        return s
    if movement.type == MovementType.TRANSFER_IN and basis == CostBasis.TRANSFER:
        s.pair_expected = pairs.get(_pair_key(movement))
        if s.pair_expected is None:
            s.recorded = Decimal(movement.total_cost)
        return s
    if basis != CostBasis.COSTING:
        s.recorded = Decimal(movement.total_cost)
    return s


def rebuild(organisation: Any, item_id: int, regime: Regime) -> dict[tuple[int, int | None], Any]:
    """Build (and store) the cached states of an item under ``regime`` from its movements."""
    replay = replay_item(organisation, item_id, regime)
    chosen = strategy(regime.method)
    for (item, location), state in replay.states.items():
        chosen.store(organisation, item, location, regime.start, state)
    return dict(replay.states)


# ---- live costing --------------------------------------------------------------------------------


@dataclass
class Correction:
    """A cost correction to post: ``amount`` is the change of inventory value (the corrected
    movement's total changes by the same amount)."""

    target: Any  # a movement, or a Pending of this call
    item: Any
    location: Any
    amount: Decimal
    date: dt.date
    contra: Any
    cause: str = ""


@dataclass
class Costed:
    unit_cost: Decimal
    total: Decimal
    basis: str
    outcome: Outcome | None = None


class CostingSession:
    """Costs the lines of one ``MovementService`` call (module docstring)."""

    def __init__(self, organisation: Any) -> None:
        self.organisation = organisation
        self.states: dict[tuple[tuple[int, int | None], Any], tuple[Regime, CostState]] = {}
        self.pending: list[tuple[Pending, Any]] = []  # (ref, line)
        self.corrections: list[Correction] = []
        self.pairs: dict[tuple[int, str], Decimal] = {}
        self.backdated: dict[int, dt.date] = {}

    def _state(self, item: Any, location: Any, day: dt.date) -> tuple[Regime, CostState]:
        regime = regime_on(self.organisation, day)
        scope = regime.scope(item.pk, location.pk)
        key = (scope, regime.start)
        if key not in self.states:
            chosen = strategy(regime.method)
            loaded = chosen.load(self.organisation, scope[0], scope[1], regime.start)
            if loaded is None:
                loaded = rebuild(self.organisation, item.pk, regime).get(scope) or chosen.new()
            self.states[key] = (regime, loaded)
        return self.states[key]

    def cost(self, line: Any, qty: Decimal, day: dt.date, given_total: Decimal | None) -> Costed:
        """Cost one line (``given_total``: its document / reversal cost, else None)."""
        regime, state = self._state(line.item, line.location, day)
        ref = Pending()
        self.pending.append((ref, line))
        self._note_backdated(line, regime, day)
        basis = getattr(line, "cost_basis", None) or (
            CostBasis.REVERSAL
            if line.reversal_of is not None
            else CostBasis.DOCUMENT
            if given_total is not None
            else CostBasis.COSTING
        )
        s = Step(ref, line.type, qty, basis, day, recorded=given_total)
        if line.type == MovementType.REVALUATION:
            s.adjusts = line.adjusts
        elif line.reversal_of is not None:
            s.reverses = line.reversal_of.pk
            s.reverses_effective = effective_cost(line.reversal_of)
        elif line.type == MovementType.TRANSFER_IN and given_total is None:
            pair = self.pairs.get((line.item.pk, str(line.source_line_id or "")))
            if pair is not None:
                s.pair_expected = pair
                basis = s.basis = CostBasis.TRANSFER
        expected, out = step(state, regime.per_location, s)
        recorded = expected if given_total is None else given_total
        if line.type == MovementType.TRANSFER_OUT:
            self.pairs[(line.item.pk, str(line.source_line_id or ""))] = expected
        if out is not None:
            for fill in out.fills:
                if fill.correction:
                    self.corrections.append(self._fill_correction(fill, line, day))
        if recorded != expected and line.type != MovementType.REVALUATION:
            cause = _("its cost under the costing method differs from the recorded cost")
            self.corrections.append(
                Correction(ref, line.item, line.location, expected - recorded, day, None, cause)
            )
        unit = per_unit(abs(recorded), abs(qty)) if qty else ZERO
        return Costed(unit, recorded, basis, out)

    def _fill_correction(self, fill: Any, line: Any, day: dt.date) -> Correction:
        """A back-ordered issue covered by this receipt (H-05-T10): its cost becomes the
        receipt's for the quantity filled; the difference posts on the receipt's date (never
        before the issue)."""
        target = fill.ref
        cause = _(
            "back-order of %(qty)s filled by the receipt of %(date)s at %(cost)s instead of %(was)s"
        ) % {
            "qty": format_qty(fill.qty),
            "date": day.isoformat(),
            "cost": per_unit(fill.actual, fill.qty),
            "was": per_unit(fill.provisional, fill.qty),
        }
        for ref, earlier in self.pending:
            if ref is target:
                return Correction(
                    ref, earlier.item, earlier.location, fill.correction, day, None, cause
                )
        movement = (
            StockMovement._base_manager.select_related("item", "location")
            .filter(pk=ref_id(target))
            .first()
        )
        if movement is None:  # an opening back-order of a setting change: nothing to correct
            return Correction(None, line.item, line.location, ZERO, day, None, cause)
        return Correction(
            movement,
            movement.item,
            movement.location,
            fill.correction,
            max(day, movement.date),  # never dated before the issue it corrects
            None,
            cause,
        )

    def _note_backdated(self, line: Any, regime: Regime, day: dt.date) -> None:
        if line.type == MovementType.REVALUATION and getattr(line, "cost_basis", "") == (
            CostBasis.CORRECTION
        ):
            return
        later = StockMovement._base_manager.filter(
            organisation_id=self.organisation.pk, item_id=line.item.pk, date__gt=day
        ).exclude(cost_basis=CostBasis.CORRECTION)
        if regime.per_location:
            later = later.filter(location_id=line.location.pk)
        if later.exists():
            current = self.backdated.get(line.item.pk)
            self.backdated[line.item.pk] = min(day, current) if current else day

    def finish(self, rows: Sequence[StockMovement], user: Any, module: str) -> None:
        """After the call's movements are saved: store the states, post the corrections."""
        for (ref, _line), row in zip(self.pending, rows, strict=True):
            ref.pk = row.pk
        for ((item_id, location_id), start), (regime, state) in self.states.items():
            strategy(regime.method).store(self.organisation, item_id, location_id, start, state)
        by_ref = {id(ref): row for (ref, _line), row in zip(self.pending, rows, strict=True)}
        todo = []
        for correction in self.corrections:
            if correction.target is None or not correction.amount:
                continue
            if isinstance(correction.target, Pending):
                correction.target = by_ref[id(correction.target)]
            todo.append(correction)
        if todo:
            post_corrections(self.organisation, todo, user=user)


def correction_contra(movement: StockMovement) -> Any:
    """The account a correction of ``movement`` posts against (ADR-0011 §3): none for a transfer,
    the reason's account for an adjustment, else the item's cost of goods sold."""
    from .accounts import cogs_account

    if movement.type in TRANSFERS:
        return None
    if movement.type == MovementType.ADJUSTMENT and movement.reversal_of_id is None:
        from .models import StockAdjustment
        from .reasons import reason_account

        document = (
            StockAdjustment._base_manager.select_related("reason")
            .filter(organisation_id=movement.organisation_id, public_id=movement.source_id)
            .first()
            if movement.source_id
            else None
        )
        if document is not None and document.reason is not None:
            return reason_account(document.reason)
    return cogs_account(movement.item)


def post_corrections(
    organisation: Any, corrections: Sequence[Correction], *, user: Any = None
) -> list[StockMovement]:
    """Post each correction as a revaluation movement (``adjusts`` = the corrected movement,
    ``cost_basis`` correction) with its journal, grouped by date."""
    from numo9.ledger.models import JournalType
    from numo9.orgsettings.models import LockModule

    from .movements import MovementLine, MovementService
    from .stock import item_label

    made: list[StockMovement] = []
    by_date: dict[tuple[dt.date, str], list[Correction]] = defaultdict(list)
    for correction in corrections:
        by_date[(correction.date, str(correction.target.public_id))].append(correction)
    for (day, target_id), group in sorted(by_date.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        target = group[0].target
        lines = [
            MovementLine(
                c.item,
                c.location,
                ZERO,
                MovementType.REVALUATION,
                contra_account=c.contra or correction_contra(c.target),
                description=(
                    _("Cost correction of %(item)s (%(date)s): %(cause)s")
                    % {
                        "item": item_label(c.item),
                        "date": c.target.date.isoformat(),
                        "cause": c.cause,
                    }
                )[:300],
                total=c.amount,
                adjusts=c.target,
                cost_basis=CostBasis.CORRECTION,
            )
            for c in group
        ]
        done = MovementService.record(
            lines,
            date=day,
            source_type=COST_CORRECTION,
            source_id=target_id,
            narration=_("Cost correction of a stock movement dated %(date)s")
            % {"date": target.date.isoformat()},
            journal_type=JournalType.ADJUSTMENT,
            module=LockModule.GL,
            user=user,
            costing=False,
        )
        made.extend(done.movements)
    return made


class LedgerCostingService:
    """The H-05 costing service (module docstring)."""

    def _quote(self, item: Any, location: Any, day: dt.date) -> CostState:
        from django.db import transaction

        from numo9.tenancy.context import org_context

        regime = regime_on(item.organisation, day)
        scope = regime.scope(item.pk, location.pk)
        chosen = strategy(regime.method)
        with org_context(item.organisation), transaction.atomic():
            loaded = chosen.load(item.organisation, scope[0], scope[1], regime.start)
            state: CostState = (
                loaded
                if loaded is not None
                else rebuild(item.organisation, item.pk, regime).get(scope) or chosen.new()
            )
        return state

    def receipt_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal:
        return self._quote(item, location, date).quote_receipt()

    def issue_cost(self, item: Any, location: Any, qty: Decimal, date: dt.date) -> Decimal:
        return self._quote(item, location, date).quote_issue()

    def session(self, organisation: Any) -> CostingSession:
        return CostingSession(organisation)
