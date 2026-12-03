"""H-10-T10 — the movement-analysis fixture set: tests/fixtures/inventory/movement/*.yaml (6
velocity, 6 cover / sell-through / turnover / DIO and 4 class scenarios) with known movements and
expected metrics worked by hand; each runs on fresh books through the real services — stock
movements through the movement service (receipts, issues, credit-note returns, transfers), sales
facts as the H-09 builder writes them, the daily snapshots, ``analyse`` and the classification —
and every listed figure must reproduce exactly. The YAML files carry their review status
(accountant sign-off pending with the pull request)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.inventory.analytics_classes import Thresholds, apply
from numo9.inventory.analytics_models import FactKind
from numo9.inventory.analytics_movement import MovementQuery, MovementRow, analyse
from numo9.inventory.models import MovementType, StockMovement
from numo9.inventory.movements import MovementLine, MovementService
from numo9.tenancy.context import org_context
from tests.inventory_helpers import tracked_item
from tests.movement_helpers import movement_books, sale

pytestmark = pytest.mark.django_db
D = Decimal
FIXTURES = Path(__file__).parent / "fixtures" / "inventory" / "movement"
COUNTS = {"velocity": 6, "cover": 6, "classes": 4}
COST = D("5.00")


def _cases() -> list[Any]:
    cases = []
    for name in COUNTS:
        data = yaml.safe_load((FIXTURES / f"{name}.yaml").read_text())
        for scenario in data["scenarios"]:
            cases.append(pytest.param(scenario, id=scenario["name"].split(" ")[0]))
    return cases


def test_fixture_set_has_the_planned_scenarios() -> None:
    for name, count in COUNTS.items():
        data = yaml.safe_load((FIXTURES / f"{name}.yaml").read_text())
        assert len(data["scenarios"]) == count, name
        assert str(data["review"]).startswith("pending")


def _record(books: dict[str, Any], day: dt.date, line: MovementLine) -> Any:
    with org_context(books["org"]):
        return MovementService.record(
            [line],
            date=day,
            source_type="tests.movement_fixture",
            source_id=uuid.uuid4().hex[:12],
            user=books["owner"],
        ).movements[0]


def run(books: dict[str, Any], events: list[dict[str, Any]]) -> None:
    """Replay the scenario's events in date order (same-day events in file order)."""
    for event in sorted(events, key=lambda e: e["day"]):
        op, day, qty = event["op"], event["day"], D(event["qty"])
        item = books[event["item"]]
        if op == "receive":
            where = books[event["where"]]
            _record(
                books,
                day,
                MovementLine(
                    item,
                    where,
                    qty,
                    MovementType.RECEIPT,
                    unit_cost=COST,
                    contra_account=books["grni"],
                ),
            )
        elif op == "sell":
            where = books[event["where"]]
            issued = _record(
                books,
                day,
                MovementLine(item, where, -qty, MovementType.ISSUE, contra_account=books["cogs"]),
            )
            sale(
                books,
                event["item"],
                day,
                str(qty),
                where=event["where"],
                cogs=str(-D(issued.total_cost)),
            )
        elif op == "credit":  # a credit note without a return: no location, no COGS
            sale(
                books,
                event["item"],
                day,
                str(-qty),
                where=None,
                cogs="0",
                kind=FactKind.CREDIT_NOTE,
            )
        elif op == "return":  # a credit-note return is a positive issue at the cost
            where = books[event["where"]]
            _record(
                books,
                day,
                MovementLine(
                    item,
                    where,
                    qty,
                    MovementType.ISSUE,
                    unit_cost=COST,
                    contra_account=books["cogs"],
                ),
            )
            sale(
                books,
                event["item"],
                day,
                str(-qty),
                where=event["where"],
                cogs=str(-qty * COST),
                kind=FactKind.CREDIT_NOTE,
            )
        elif op == "transfer":
            with org_context(books["org"]):
                MovementService.record(
                    [
                        MovementLine(item, books[event["from"]], -qty, MovementType.TRANSFER_OUT),
                        MovementLine(item, books[event["to"]], qty, MovementType.TRANSFER_IN),
                    ],
                    date=day,
                    source_type="tests.movement_fixture",
                    source_id=uuid.uuid4().hex[:12],
                    user=books["owner"],
                )
        elif op == "backorder":  # an issue beyond stock, as a back-order leaves it
            with org_context(books["org"]):
                StockMovement(
                    organisation=books["org"],
                    item=item,
                    location=books[event["where"]],
                    date=day,
                    type=MovementType.ISSUE,
                    base_qty=-qty,
                ).save()
            sale(books, event["item"], day, str(qty), where=event["where"], cogs="0")
        else:
            raise AssertionError(f"unknown op {op}")


def figures(row: MovementRow, as_at: dt.date) -> dict[str, Any]:
    """Every figure a fixture may expect, as the fixture writes it."""
    from numo9.inventory.analytics_classes import idle_days

    def text(value: Decimal | None) -> str | None:
        return None if value is None else f"{value}"

    def qty(value: Decimal) -> str:
        return f"{value.normalize():f}"

    velocity = row.velocity
    return {
        "sold": qty(row.sold),
        "days": velocity.days,
        "history_days": velocity.history_days,
        "stockout_days": velocity.stockout_days,
        "insufficient": velocity.insufficient_history,
        "velocity": text(velocity.velocity),
        "sigma": text(velocity.sigma),
        "on_hand": qty(row.on_hand),
        "on_hand_value": text(row.on_hand_value),
        "back_order": row.back_order,
        "opening": qty(row.opening),
        "received": qty(row.received),
        "cover": text(row.cover_days),
        "sell_through": text(row.sell_through),
        "average_value": text(row.average_value),
        "cogs": text(row.cogs),
        "turnover": text(row.turnover),
        "dio": text(row.dio),
        "last_sale": row.last_sale,
        "last_receipt": row.last_receipt,
        "class": row.cls,
        "reason": row.reason,
        "idle_days": idle_days(row, as_at),
    }


@pytest.mark.parametrize("scenario", _cases())
def test_every_metric_reproduces(scenario: dict[str, Any]) -> None:
    books = movement_books()
    org = books["org"]
    books["rug"] = tracked_item(org, "RUG-8", name="Wool rug 8×10")
    books["desk"] = tracked_item(org, "DSK-2", name="Walnut desk")
    run(books, scenario["events"])
    as_at = scenario["as_at"]
    query = MovementQuery(
        as_at, scenario["window"], exclude_stockouts=scenario.get("exclude_stockouts", False)
    )
    limits = Thresholds(**scenario.get("thresholds", {}))
    rows = apply(analyse(org, query), org, as_at, limits)
    items = {books[k].pk: k for k in ("chair", "table", "lamp", "rug", "desk")}
    places = {books[k].pk: k for k in ("main", "store")}
    found = {f"{items[r.item_id]}@{places[r.location_id]}": figures(r, as_at) for r in rows}
    for pair, expected in scenario["expect"].items():
        assert pair in found, (pair, sorted(found))
        got = {key: found[pair][key] for key in expected}
        assert got == expected, (scenario["name"], pair)
