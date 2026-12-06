"""N-03-T07 — pay item calculation (fixed, hours × rate × multiplier, % of a base) producing
``PayRunItem``s, hooked into N-02's population and calculation.

Acceptance (unit): overtime 1.5× correct. Also: items appear when the run is populated, the
calculator runs first, fixed / percentage (gross, vacationable, another type) / formula with a
stored amount, the worker's hourly rate or the item's rate, refusal without a rate, frequency
monthly and once, effective dates, inactive types, off-cycle runs, recalculation replaces
generated items and keeps typed ones, a one-off typed item from the hours grid, regular pay
linked to its system type, net pay.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.items import add_typed_item, apply_pay_items
from numo9.payroll.models import PayItemType, PayRun, PayRunItem, PayRunType
from numo9.payroll.population import POPULATION_HOOKS, create_regular_run
from numo9.payroll.runs import CALCULATORS, PayRunRefused, calculate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_item_helpers import assign, system_types
from tests.payroll_run_helpers import PERIOD, employee, run, schedule

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def items(pay_run: PayRun, worker: Any) -> dict[str, PayRunItem]:
    with org_context(pay_run.organisation):
        return {
            i.code: i
            for i in PayRunItem.objects.filter(line__run=pay_run, line__worker=worker)
            .select_related("item_type", "source")
            .order_by("sort", "id")
        }


def regular(org: Organisation, sched: Any, start: dt.date = PERIOD[0]) -> PayRun:
    return create_regular_run(sched, start, start + dt.timedelta(days=13))


def custom(org: Organisation, **fields: Any) -> PayItemType:
    with org_context(org):
        row = PayItemType(organisation=org, **fields)
        row.full_clean()
        row.save()
        return row


def test_registered_first_and_as_population_hook() -> None:
    assert CALCULATORS[0] is apply_pay_items
    assert apply_pay_items in POPULATION_HOOKS


def test_overtime_time_and_a_half_for_an_hourly_employee(org: Organisation) -> None:
    sched = schedule(org)
    luc = employee(
        org, sched, "Luc", "Tremblay", pay_basis="hourly", hourly_rate=D("25.00"),
        hours_per_period=D("80"),
    )  # fmt: skip
    assign(org, luc, "overtime", quantity="10")
    pay_run = regular(org, sched)
    found = items(pay_run, luc)  # populated: shown before calculation
    assert found["hourly"].amount == D("2000.00")
    overtime = found["overtime"]
    assert (overtime.quantity, overtime.rate, overtime.amount) == (D("10"), D("37.5"), D("375.00"))
    assert overtime.kind == "earning" and overtime.item_type_id == system_types(org)["overtime"].pk
    assert overtime.description == "Overtime 1.5×" and overtime.source is not None
    calculate(pay_run)
    pay_run.refresh_from_db()
    assert pay_run.gross == D("2375.00")


def test_salaried_overtime_needs_the_rate_on_the_item(org: Organisation) -> None:
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    item = assign(org, maya, "overtime", quantity="6")
    with pytest.raises(PayRunRefused) as caught:
        regular(org, sched)
    assert caught.value.code == "payroll.pay_item.no_rate"
    assert "Overtime 1.5× for Maya Chen needs an hourly rate" in str(
        caught.value.message % caught.value.params
    )
    with org_context(org):
        item.rate = D("32.50")
        item.save()
    pay_run = regular(org, sched)
    assert items(pay_run, maya)["overtime"].amount == D("292.50")  # 6 × 32.50 × 1.5


def test_fixed_and_percentages(org: Organisation) -> None:
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")  # 68,000 ÷ 26 = 2,615.38
    assign(org, maya, "overtime", quantity="6", rate="32.50")  # 292.50, vacationable
    assign(org, maya, "bonus", amount="500.00")  # not vacationable
    assign(org, maya, "vacation_pay", rate="4")
    assign(org, maya, "rrsp", amount="150.00")
    assign(org, maya, "expense_reimbursement", amount="45.60")
    custom(
        org, code="union_pct", name="Union dues 1.1 %", category="pre_tax_deduction",
        calc_method="percent", percent_base="gross", taxable_federal=True,
        taxable_provincial=True, taxable_quebec=True, t4_box="44", rl1_box="F",
    )  # fmt: skip
    rrsp = system_types(org)["rrsp"]
    custom(
        org, code="rrsp_half", name="RRSP match 50 %", category="employer_contribution",
        calc_method="percent", percent_base="item_type", base_type=rrsp, not_reported=True,
    )  # fmt: skip
    with org_context(org):
        types = {t.code: t for t in PayItemType.objects.all()}
    assign_custom(org, maya, types["union_pct"], rate="1.10")
    assign_custom(org, maya, types["rrsp_half"], rate="50")
    pay_run = regular(org, sched)
    found = items(pay_run, maya)
    # Vacation pay: 4 % × (salary 2,615.38 + overtime 292.50) = 116.3152 → 116.32.
    assert (found["vacation_pay"].quantity, found["vacation_pay"].amount) == (
        D("2907.88"),
        D("116.32"),
    )
    # Percentages follow the types' order: vacation pay first, so 1.10 % of gross = (2,615.38
    # + 292.50 + 500.00 + 116.32) = 3,524.20 → 38.77.
    assert found["union_pct"].amount == D("38.77")
    assert found["rrsp_half"].amount == D("75.00") and found["rrsp_half"].kind == "employer"
    assert (
        found["rrsp"].kind == "deduction" and found["expense_reimbursement"].kind == "reimbursement"
    )
    calculate(pay_run)
    with org_context(org):
        line = pay_run.lines.get(worker=maya)
    gross = D("2615.38") + D("292.50") + D("500.00") + D("116.32")
    assert line.gross == gross
    assert line.net == gross - D("150.00") - D("38.77") + D("45.60")
    assert line.employer_contributions == D("75.00")


def assign_custom(org: Organisation, worker: Any, kind: PayItemType, **fields: Any) -> Any:
    from numo9.payroll.models import WorkerPayItem

    with org_context(org):
        row = WorkerPayItem(
            organisation=org,
            worker=worker,
            item_type=kind,
            effective_from=dt.date(2026, 1, 1),
            **{k: D(v) for k, v in fields.items()},
        )
        row.full_clean()
        row.save()
        return row


def test_formula_without_handler_uses_the_stored_amount(org: Organisation) -> None:
    from numo9.payroll import items as module

    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    saved = module.FORMULAS.pop("housing", None)
    try:
        row = assign(org, maya, "housing")
        with pytest.raises(PayRunRefused) as caught:
            regular(org, sched)
        assert caught.value.code == "payroll.pay_item.formula"
        with org_context(org):
            row.amount = D("120.00")
            row.save()
        pay_run = regular(org, sched)
        assert items(pay_run, maya)["housing"].amount == D("120.00")
        assert items(pay_run, maya)["housing"].kind == "benefit"
    finally:
        if saved is not None:
            module.FORMULAS["housing"] = saved


def test_monthly_once_dates_and_inactive_types(org: Organisation) -> None:
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    assign(org, maya, "allowance", amount="200.00", frequency="monthly")
    assign(org, maya, "bonus", amount="500.00", frequency="once")
    assign(org, maya, "commission", amount="80.00", effective_to=dt.date(2026, 10, 31))
    assign(org, maya, "retro_pay", amount="40.00", effective_from=dt.date(2026, 11, 30))
    assign(org, maya, "union_dues", amount="20.00")
    with org_context(org):
        dues = PayItemType.objects.get(code="union_dues")
        dues.active = False
        dues.save()
    # Run A: Nov 8 – 21, paid Nov 27 (first pay of November).
    first = regular(org, sched, dt.date(2026, 11, 8))
    found = items(first, maya)
    assert found["allowance"].amount == D("200.00") and found["bonus"].amount == D("500.00")
    assert "commission" not in found and "retro_pay" not in found and "union_dues" not in found
    # Run B: Nov 22 – Dec 5, paid Dec 11 (first pay of December); the bonus was paid once.
    second = regular(org, sched)
    found = items(second, maya)
    assert "allowance" in found and "bonus" not in found and found["retro_pay"].amount == D("40.00")
    # Run C: Dec 6 – 19, paid Dec 25: not the first pay of December → no monthly allowance.
    third = regular(org, sched, dt.date(2026, 12, 6))
    assert "allowance" not in items(third, maya)
    # Recalculating run A keeps its one-off bonus.
    calculate(first)
    assert items(first, maya)["bonus"].amount == D("500.00")


def test_recalculation_replaces_generated_and_keeps_typed_items(org: Organisation) -> None:
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    dues = assign(org, maya, "union_dues", amount="20.00")
    pay_run = regular(org, sched)
    with org_context(org):
        line = pay_run.lines.get(worker=maya)
    typed = add_typed_item(line, system_types(org)["overtime"], quantity=D("2"), rate=D("30"))
    assert (typed.amount, typed.manual, typed.item_type_id) == (
        D("90.00"),
        True,
        system_types(org)["overtime"].pk,
    )
    pay_run.refresh_from_db()
    assert pay_run.stale is False  # a draft isn't stale; a calculated run would be
    with org_context(org):
        dues.amount = D("25.00")
        dues.save()
    calculate(pay_run)
    found = items(pay_run, maya)
    assert found["union_dues"].amount == D("25.00") and found["overtime"].amount == D("90.00")
    with org_context(org):
        assert PayRunItem.objects.filter(line=line, code="union_dues").count() == 1
    assert (
        found["salary"].item_type_id == system_types(org)["salary"].pk
    )  # N-02's regular pay linked


def test_off_cycle_runs_take_no_pay_items(org: Organisation) -> None:
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    assign(org, maya, "union_dues", amount="20.00")
    from numo9.payroll.population import add_worker

    bonus_run = run(org, None, run_type=PayRunType.BONUS)
    add_worker(bonus_run, maya)
    assert "union_dues" not in items(bonus_run, maya)
