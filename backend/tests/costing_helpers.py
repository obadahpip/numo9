"""Helpers for the costing tests (H-05): record receipts / issues / transfers through the real
MovementService and read the cost state back."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.inventory.models import CostingSettings, MovementType, StockMovement
from numo9.inventory.movements import MovementLine, MovementService
from numo9.inventory.tieout import differences
from numo9.tenancy.context import org_context

D = Decimal
DAY = dt.date(2026, 11, 20)


def move(
    books: dict[str, Any],
    qty: str,
    cost: str | None = None,
    *,
    kind: str = MovementType.RECEIPT,
    where: str = "main",
    day: dt.date = DAY,
    item: Any = None,
    contra: Any = None,
) -> StockMovement:
    """One movement: a receipt (``cost`` per unit) by default, an issue for a negative qty."""
    qty_value = D(qty)
    if kind == MovementType.RECEIPT and qty_value < 0:
        kind = MovementType.ISSUE
    if contra is None:
        contra = books["grni"] if qty_value > 0 else books["cogs"]
    with org_context(books["org"]):
        done = MovementService.record(
            [
                MovementLine(
                    item or books["chair"],
                    books[where],
                    qty_value,
                    kind,
                    unit_cost=D(cost) if cost is not None else None,
                    contra_account=contra,
                )
            ],
            date=day,
            source_type="tests.source",
            source_id="S",
            user=books["owner"],
        )
    return done.movements[0]


def transfer(
    books: dict[str, Any], qty: str, src: str = "main", dst: str = "store", day: dt.date = DAY
) -> list[StockMovement]:
    item = books["chair"]
    with org_context(books["org"]):
        return MovementService.record(
            [
                MovementLine(
                    item, books[src], -D(qty), MovementType.TRANSFER_OUT, source_line_id="L"
                ),
                MovementLine(
                    item, books[dst], D(qty), MovementType.TRANSFER_IN, source_line_id="L"
                ),
            ],
            date=day,
            source_type="tests.transfer",
            source_id="T",
            user=books["owner"],
        ).movements


def use_method(books: dict[str, Any], method: str, per_location: bool = False) -> None:
    """Choose a costing from the start (no movement yet): a setting dated far back (the guarded
    path, ``change_costing``, is tested in test_inventory_costing_settings)."""
    with org_context(books["org"]):
        CostingSettings(
            organisation=books["org"],
            method=method,
            per_location=per_location,
            effective_from=dt.date(2000, 1, 1),
        ).save()


def corrections(books: dict[str, Any], target: StockMovement | None = None) -> list[Decimal]:
    with org_context(books["org"]):
        rows = StockMovement.objects.filter(type=MovementType.REVALUATION, cost_basis="correction")
        if target is not None:
            rows = rows.filter(adjusts=target)
        return [D(m.total_cost) for m in rows.order_by("pk")]


def effective(movement: StockMovement) -> Decimal:
    with org_context(movement.organisation):
        extra = sum(
            (
                D(m.total_cost)
                for m in StockMovement.objects.filter(adjusts=movement, cost_basis="correction")
            ),
            D(0),
        )
    return D(movement.total_cost) + extra


def tied(books: dict[str, Any]) -> bool:
    with org_context(books["org"]):
        return differences(books["org"]) == []
