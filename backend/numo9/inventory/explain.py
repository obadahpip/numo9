""" "Why this cost?" (H-05-T12, T15): the arithmetic behind one movement's cost.

``explain(movement)`` replays the movement's item under the setting in force on its date
(``ledger_costing.replay_item`` — the same machine that costed it) and answers with numbers only
(the screen words them):

- ``method`` / ``per_location`` / ``scope`` — the costing in force and the pool;
- ``before`` — quantity, value and average (FIFO: the oldest layer's cost) of the pool just before
  the movement;
- ``qty`` / ``unit_cost`` / ``total_cost`` — the movement as recorded; ``effective_total`` with its
  ``corrections`` (date, amount, description, journal); ``expected_total`` — what the costing
  gives today (equal unless a recalculation job is still waiting);
- ``layers`` — FIFO: the layers an issue took (receipt, date, quantity, unit cost, value);
- ``backordered`` — the quantity issued beyond on hand at the last known cost; ``fills`` — the
  back-orders a receipt covered.

A correction is explained through the movement it corrects (``correction_of``).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .cost_engine import money, per_unit, ref_id
from .costing_settings import regime_on
from .ledger_costing import replay_item
from .models import CostBasis, CostingMethod, StockMovement

ZERO = Decimal(0)


def _num(value: Any) -> str:
    return f"{Decimal(value).normalize():f}" if value is not None else ""


def _money(value: Any) -> str:
    return f"{Decimal(value).quantize(Decimal('0.01')):f}"


def _cost(value: Any) -> str:
    return f"{Decimal(value).quantize(Decimal('0.000001')):f}"


def explain(movement: StockMovement) -> dict[str, Any]:
    from .api import journal_ref, location_ref

    if movement.cost_basis == CostBasis.CORRECTION and movement.adjusts_id is not None:
        target = StockMovement._base_manager.select_related("item", "location").get(
            pk=movement.adjusts_id
        )
        body = explain(target)
        body["correction_of"] = str(target.public_id)
        return body
    organisation = movement.organisation
    regime = regime_on(organisation, movement.date)
    replay = replay_item(organisation, movement.item_id, regime)
    before = replay.before.get(movement.pk, (ZERO, ZERO, ZERO))
    outcome = replay.outcomes.get(movement.pk)
    linked = [ref_id(t.ref) for t in (outcome.takes if outcome else []) if ref_id(t.ref)]
    linked += [ref_id(f.ref) for f in (outcome.fills if outcome else []) if ref_id(f.ref)]
    receipts = {m.pk: m for m in StockMovement._base_manager.filter(pk__in=linked)}
    corrections = list(
        StockMovement._base_manager.filter(adjusts_id=movement.pk, cost_basis=CostBasis.CORRECTION)
        .select_related("journal_entry__organisation")
        .order_by("date", "pk")
    )
    effective = Decimal(movement.total_cost) + sum(
        (Decimal(c.total_cost) for c in corrections), ZERO
    )
    qty = Decimal(movement.base_qty)
    expected = replay.expected.get(movement.pk, effective)
    return {
        "movement": str(movement.public_id),
        "type": movement.type,
        "date": movement.date.isoformat(),
        "method": regime.method,
        "method_label": str(CostingMethod(regime.method).label),
        "per_location": regime.per_location,
        "scope": location_ref(movement.location) if regime.per_location else None,
        "cost_basis": movement.cost_basis,
        "cost_basis_label": str(CostBasis(movement.cost_basis).label),
        "before": {
            "qty": _num(before[0]),
            "value": _money(before[1]),
            "average": _cost(before[2]),
        },
        "qty": _num(qty),
        "unit_cost": _cost(movement.unit_cost),
        "total_cost": _money(movement.total_cost),
        "effective_total": _money(effective),
        "effective_unit_cost": _cost(per_unit(abs(effective), abs(qty))) if qty else "0.000000",
        "expected_total": _money(money(expected)),
        "recalculation_pending": money(expected) != money(effective),
        "backordered": _num(outcome.backordered) if outcome else "0",
        "layers": [
            {
                "receipt": str(receipts[ref_id(t.ref)].public_id)
                if ref_id(t.ref) in receipts
                else None,
                "date": (t.date.isoformat() if t.date else None),
                "qty": _num(t.qty),
                "unit_cost": _cost(t.unit_cost),
                "value": _money(t.value),
                "opening": ref_id(t.ref) is None,
            }
            for t in (outcome.takes if outcome else [])
        ],
        "fills": [
            {
                "issue": str(receipts[ref_id(f.ref)].public_id)
                if ref_id(f.ref) in receipts
                else None,
                "qty": _num(f.qty),
                "provisional": _money(f.provisional),
                "actual": _money(f.actual),
            }
            for f in (outcome.fills if outcome else [])
        ],
        "corrections": [
            {
                "id": str(c.public_id),
                "date": c.date.isoformat(),
                "amount": _money(c.total_cost),
                "description": c.description,
                "journal": journal_ref(c.journal_entry),
            }
            for c in corrections
        ],
    }
