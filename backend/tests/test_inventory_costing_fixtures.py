"""H-05-T16 — the costing fixture set: tests/fixtures/inventory/costing/*.yaml (10 average, 10
FIFO, 5 landed-cost, 5 back-dated scenarios) with hand-calculated expected answers, each run
through the real services (MovementService, the costing session, landed cost, recalculation) on
fresh books and checked to the cent; GL inventory = valuation after every scenario. The YAML
files carry their review status (accountant sign-off pending with the pull request)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.inventory import recalc
from numo9.inventory.costing import FixedCostStub, using_costing_service
from numo9.inventory.landed_cost import apply as apply_landed_cost
from numo9.inventory.models import CostLayer, ItemCost, LandedCostAllocation, MovementType
from numo9.inventory.movements import MovementService
from numo9.orgsettings.models import LockDate
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.costing_helpers import D, effective, move, tied, transfer, use_method
from tests.inventory_books import balance
from tests.inventory_helpers import location
from tests.test_inventory_landed_cost import books as landed_books

pytestmark = pytest.mark.django_db
books = landed_books
FIXTURES = Path(__file__).parent / "fixtures" / "inventory" / "costing"
COUNTS = {"average": 10, "fifo": 10, "landed_cost": 5, "back_dated": 5}


def _cases() -> list[Any]:
    cases = []
    for name in COUNTS:
        data = yaml.safe_load((FIXTURES / f"{name}.yaml").read_text())
        for scenario in data["scenarios"]:
            scenario.setdefault("method", data.get("method", "average"))
            cases.append(pytest.param(scenario, id=scenario["name"].split(" ")[0]))
    return cases


def test_fixture_set_has_the_planned_scenarios() -> None:
    for name, count in COUNTS.items():
        data = yaml.safe_load((FIXTURES / f"{name}.yaml").read_text())
        assert len(data["scenarios"]) == count, name
        assert str(data["review"]).startswith("pending")


def day(n: int) -> dt.date:
    return dt.date(2026, 11, int(n))


def run(books: dict[str, Any], scenario: dict[str, Any]) -> dict[int, Any]:
    """Run the steps; returns what each step made (a movement, a pair, an allocation)."""
    made: dict[int, Any] = {}
    for index, step in enumerate(scenario["steps"]):
        op, when = step["op"], day(step.get("day", 1))
        item = books[step.get("item", "chair")]
        where = step.get("where", "main")
        if op == "receive":
            if step.get("stub"):
                with using_costing_service(FixedCostStub()):
                    made[index] = move(books, step["qty"], step["cost"], day=when, item=item)
            else:
                made[index] = move(
                    books, step["qty"], step["cost"], where=where, day=when, item=item
                )
        elif op == "issue":
            made[index] = move(books, f"-{step['qty']}", where=where, day=when, item=item)
        elif op == "adjust":
            made[index] = move(
                books, step["qty"], kind=MovementType.ADJUSTMENT, contra=books["cogs"], day=when
            )
        elif op == "transfer":
            made[index] = transfer(books, step["qty"], step["from"], step["to"], day=when)
        elif op == "reverse":
            with org_context(books["org"]):
                done = MovementService.reverse([made[step["step"]]], date=when, reason="Fixture")
            made[index] = done.movements[0]
        elif op == "landed":
            line = _freight(books, step["amount"])
            weights = {
                str(made[int(k)].public_id): v for k, v in (step.get("weights") or {}).items()
            }
            made[index] = apply_landed_cost(
                line,
                [str(made[i].public_id) for i in step["receipts"]],
                step["basis"],
                weights,
                when,
                user=books["owner"],
            )
        elif op == "lock":
            with org_context(books["org"]):
                LockDate(organisation=books["org"], module="gl", level="everyone", date=when).save()
        elif op == "recalculate":
            with org_context(books["org"]):
                recalc.recalculate(books["org"], books["chair"].pk, when)
        else:  # pragma: no cover — a typo in a fixture
            raise AssertionError(f"unknown op {op}")
    return made


def _freight(books: dict[str, Any], amount: str) -> Any:
    posted = approve_bill(bill(books, [("1", amount)], account=books["freight"]), books["owner"])
    with org_context(books["org"]):
        return posted.lines.get()


def _state(books: dict[str, Any], where: str | None = None) -> ItemCost:
    with org_context(books["org"]):
        rows = ItemCost.objects.filter(item=books["chair"])
        found: ItemCost = (
            rows.get(location__isnull=True) if where is None else rows.get(location=books[where])
        )
        return found


@pytest.mark.parametrize("scenario", _cases())
def test_costing_fixture(books: dict[str, Any], scenario: dict[str, Any]) -> None:
    books["store"] = location(books["org"], "MTL", "Montréal Store")
    if scenario.get("backorder"):
        books["chair"].allow_backorder = True
        books["chair"].save()
    if scenario["method"] != "average" or scenario.get("per_location"):
        use_method(books, scenario["method"], bool(scenario.get("per_location")))
    made = run(books, scenario)
    expect = scenario["expect"]
    for step, total in (expect.get("totals") or {}).items():
        assert made[int(step)].total_cost == D(total), f"total of step {step}"
    for step, total in (expect.get("effective") or {}).items():
        assert effective(made[int(step)]) == D(total), f"effective of step {step}"
    for step, (out, back_in) in (expect.get("transfer") or {}).items():
        pair = made[int(step)]
        assert (pair[0].total_cost, pair[1].total_cost) == (D(out), D(back_in))
    if "corrections" in expect:
        with org_context(books["org"]):
            found = sorted(
                (m.adjusts_id, m.date, m.total_cost)
                for m in made[0].item.stock_movements.filter(cost_basis="correction")
            )
        wanted = sorted(
            (made[c["step"]].pk, day(c["day"]), D(c["amount"])) for c in expect["corrections"]
        )
        assert found == wanted
    if not scenario.get("per_location") and any(k in expect for k in ("qty", "value", "average")):
        state = _state(books)
        if "qty" in expect:
            assert state.quantity == D(expect["qty"])
        if "value" in expect:
            assert state.value == D(expect["value"])
        if "average" in expect:
            assert state.avg_cost == D(expect["average"])
    for where, (qty, value) in (expect.get("scopes") or {}).items():
        state = _state(books, where)
        assert (state.quantity, state.value) == (D(qty), D(value)), where
    if "layers" in expect:
        with org_context(books["org"]):
            layers = list(
                CostLayer.objects.filter(item=books["chair"])
                .order_by("sequence")
                .values_list("qty_remaining", "value_remaining")
            )
        assert layers == [(D(q), D(v)) for q, v in expect["layers"]]
    if "landed" in expect:
        allocation = next(m for m in made.values() if isinstance(m, LandedCostAllocation))
        with org_context(books["org"]):
            lines = list(allocation.lines.order_by("pk"))
        landed = expect["landed"]
        assert [line.amount for line in lines] == [D(a) for a in landed["amounts"]]
        if "to_inventory" in landed:
            assert sum((x.on_hand_amount for x in lines), Decimal(0)) == D(landed["to_inventory"])
        if "to_cogs" in landed:
            assert sum((x.sold_amount for x in lines), Decimal(0)) == D(landed["to_cogs"])
    if "cogs" in expect:
        assert balance(books["cogs"]) == D(expect["cogs"])
    assert tied(books)
