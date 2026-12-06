"""N-03-T10 — group term life, board and lodging (housing) and allowance handlers.

Acceptance (unit): the box / code is assigned correctly — group term life T4 14 + 40 / RL-1 A + L,
housing 14 + 30 / A + V, allowance 14 + 40 / A + L (and automobile 14 + 34 / A + W, union dues
44 / F, RRSP not reported). Also each handler's arithmetic, the stored amount without inputs,
bad inputs, and the items a pay run produces with their type.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError

from numo9.payroll.benefit_handlers import allowance, group_term_life, housing
from numo9.payroll.box_codes import reporting_of
from numo9.payroll.items import FORMULAS, FormulaContext
from numo9.payroll.models import PayRunItem, WorkerPayItem
from numo9.payroll.population import create_regular_run
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_item_helpers import assign, system_types
from tests.payroll_run_helpers import PERIOD, employee, schedule

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def ctx(inputs: dict[str, Any], amount: str | None = None) -> FormulaContext:
    row = WorkerPayItem(inputs=inputs, amount=D(amount) if amount else None)
    return FormulaContext(run=None, line=None, assignment=row, item_type=None)  # type: ignore[arg-type]


def test_boxes_and_codes_assigned(org: Organisation) -> None:
    t = system_types(org)
    assert reporting_of(t["group_term_life"]) == [
        ("T4", "14"),
        ("T4", "40"),
        ("RL1", "A"),
        ("RL1", "L"),
    ]
    assert reporting_of(t["housing"]) == [("T4", "14"), ("T4", "30"), ("RL1", "A"), ("RL1", "V")]
    assert reporting_of(t["allowance"]) == [("T4", "14"), ("T4", "40"), ("RL1", "A"), ("RL1", "L")]
    assert reporting_of(t["automobile"]) == [("T4", "14"), ("T4", "34"), ("RL1", "A"), ("RL1", "W")]
    assert reporting_of(t["union_dues"]) == [("T4", "44"), ("RL1", "F")]
    assert reporting_of(t["commission"]) == [("T4", "14"), ("T4", "42"), ("RL1", "A"), ("RL1", "M")]
    assert reporting_of(t["qc_private_health"]) == [("RL1", "A"), ("RL1", "J")]
    assert reporting_of(t["rrsp"]) == []


def test_group_term_life() -> None:
    values = group_term_life(ctx({"premium": "17.04", "sales_tax_rate": "8"}))
    assert values is not None and values.amount == D("18.40")  # 17.04 + 1.36
    values = group_term_life(ctx({"premium": "20", "sales_tax": "1.80", "employee_paid": "5"}))
    assert values is not None and values.amount == D("16.80")
    values = group_term_life(ctx({"premium": "10", "employee_paid": "12"}))
    assert values is not None and values.amount == D("0")
    stored = group_term_life(ctx({}, "18.40"))
    assert stored is not None and stored.amount == D("18.40")
    assert group_term_life(ctx({})) is None


def test_housing_and_allowance() -> None:
    values = housing(ctx({"fair_market_value": "650.00", "rent_paid": "200.00"}))
    assert values is not None and values.amount == D("450.00")
    values = housing(ctx({"fair_market_value": "100", "rent_paid": "150"}))
    assert values is not None and values.amount == D("0")
    per_km = allowance(ctx({"km": "420", "rate_per_km": "0.55"}))
    assert per_km is not None and (per_km.amount, per_km.quantity) == (D("231.00"), D("420"))
    flat = allowance(ctx({}, "200.00"))
    assert flat is not None and flat.amount == D("200.00")


def test_bad_inputs() -> None:
    with pytest.raises(ValidationError) as caught:
        housing(ctx({"fair_market_value": "-1"}))
    assert caught.value.error_dict["fair_market_value"][0].code == "payroll.benefit.input"


def test_handlers_in_a_pay_run(org: Organisation) -> None:
    assert {"group_term_life", "housing", "allowance"} <= set(FORMULAS)
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    assign(org, maya, "group_term_life", inputs={"premium": "17.04", "sales_tax_rate": "8"})
    assign(org, maya, "housing", inputs={"fair_market_value": "650", "rent_paid": "200"})
    assign(org, maya, "allowance", amount="200.00")
    pay_run = create_regular_run(sched, *PERIOD)
    with org_context(org):
        found = {
            i.code: i
            for i in PayRunItem.objects.filter(line__run=pay_run).select_related("item_type")
        }
    assert (found["group_term_life"].kind, found["group_term_life"].amount) == (
        "benefit",
        D("18.40"),
    )
    assert (found["housing"].kind, found["housing"].amount) == ("benefit", D("450.00"))
    assert (found["allowance"].kind, found["allowance"].amount) == ("earning", D("200.00"))
    assert reporting_of(found["housing"].item_type)[1] == ("T4", "30")
