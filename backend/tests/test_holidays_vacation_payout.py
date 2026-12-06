"""N-13-T08 — vacation pay payout modes: when taken / each period / on termination.

Acceptance: termination pays the remaining balance (regular run with the termination date in the
period, and a termination run). Also: each period — the accrual on the stub and the bank stays
at zero after posting; when taken — the share of the bank for the days taken (hourly), the
salaried top-up over the salary that continues; an N-03 vacation pay item wins over the
each-period line; recalculation replaces the generated item; correction runs and no days taken
pay nothing.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.holidays import vacation
from numo9.leave import ledger, requests
from numo9.leave.models import EntryKind, VacationPayMode
from numo9.payroll.models import PayBasis, PayItemKind, PayRunType
from numo9.payroll.offcycle import create_off_cycle_run
from numo9.payroll.population import create_regular_run
from numo9.payroll.posting import post
from numo9.payroll.runs import calculate
from numo9.people.lifecycle import terminate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import policy
from tests.payroll_run_helpers import (
    PERIOD,
    approved_run,
    chart_org,
    employee,
    payroll_team,
    schedule,
)

pytestmark = pytest.mark.django_db
D = Decimal
d = dt.date
OCT_1 = d(2026, 10, 1)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    return {"org": org, "schedule": schedule(org)}


def vacation_items(row: Any) -> list[tuple[str, Decimal]]:
    with org_context(row.organisation):
        return [
            (i.description, i.amount)
            for i in row.items.filter(kind=PayItemKind.EARNING, code="vacation_pay")
        ]


def bank(w: Any, p: Any, amount: str, days: str = "10") -> None:
    with org_context(w.organisation):
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=OCT_1, days=D(days), amount=D(amount))


def take(w: Any, p: Any, start: dt.date, end: dt.date) -> None:
    with org_context(w.organisation):
        r = requests.create(w, p, start, end)
        requests.submit(r)
        requests.approve(r)


def only_line(pay_run: Any) -> Any:
    with org_context(pay_run.organisation):
        return pay_run.lines.select_related("worker").get()


def test_each_period_pays_the_accrual_on_the_stub_and_the_bank_stays_empty() -> None:
    org = chart_org()
    team = payroll_team(org)
    p = policy(org, vacation_pay_mode=VacationPayMode.EACH_PERIOD)
    approved = approved_run(org, team)
    with org_context(org):
        maya = approved.lines.get(worker__legal_first_name="Maya")
    assert vacation_items(maya) == [("Vacation pay 4 % of 2,615.38", D("104.62"))]
    assert maya.gross == D("2720.00")
    post(approved, team["dana"])
    with org_context(org):
        total = ledger.balance(maya.worker, p)
        kinds = list(
            p.entries.filter(worker=maya.worker).values_list("kind", "amount").order_by("id")
        )
    assert total.amount == D("0")
    assert kinds == [(EntryKind.ACCRUAL, D("104.62")), (EntryKind.PAYOUT, D("-104.62"))]


def test_when_taken_pays_the_share_of_the_bank_for_the_days_taken(ctx: dict[str, Any]) -> None:
    w = employee(
        ctx["org"],
        ctx["schedule"],
        "Priya",
        "Nair",
        pay_basis=PayBasis.HOURLY,
        hourly_rate=D("25.00"),
        hours_per_period=D("75"),
    )
    p = policy(ctx["org"])  # when taken (default)
    bank(w, p, "800.00")
    take(w, p, d(2026, 11, 23), d(2026, 11, 25))  # Mon–Wed: 3 days of 10 in the bank
    pay_run = calculate(create_regular_run(ctx["schedule"], *PERIOD))
    row = only_line(pay_run)
    assert vacation_items(row) == [("Vacation pay for 3 days taken", D("240.00"))]
    with org_context(ctx["org"]):
        payout = vacation.payout_for(pay_run, row)
        assert payout is not None and (payout.item, payout.ledger) == (D("240.00"), D("240.00"))
        vacation.post_run_vacation(pay_run)
        # 800.00 + 4 % × 1,875.00 (vacation pay is not vacationable) − 240.00
        assert ledger.balance(w, p).amount == D("635.00")


def test_when_taken_salaried_gets_the_top_up_over_the_salary(ctx: dict[str, Any]) -> None:
    w = employee(ctx["org"], ctx["schedule"], "Maya", "Chen")  # 68,000: 2,615.38 a period
    p = policy(ctx["org"])
    bank(w, p, "3000.00")
    take(w, p, d(2026, 11, 23), d(2026, 11, 25))
    pay_run = calculate(create_regular_run(ctx["schedule"], *PERIOD))
    row = only_line(pay_run)
    with org_context(ctx["org"]):
        payout = vacation.payout_for(pay_run, row)
    # share 3,000 × 3 / 10 = 900.00; salary for 3 of 10 working days = 784.61 → top-up 115.39
    assert payout is not None and (payout.item, payout.ledger) == (D("115.39"), D("900.00"))
    assert vacation_items(row) == [("Vacation pay for 3 days taken", D("115.39"))]
    with org_context(ctx["org"]):
        vacation.post_run_vacation(pay_run)
        # 3,000 + 4 % × 2,615.38 (104.62) − 900.00
        assert ledger.balance(w, p).amount == D("2204.62")


def test_termination_in_the_period_pays_the_remaining_balance(ctx: dict[str, Any]) -> None:
    w = employee(ctx["org"], ctx["schedule"], "Arjun", "Mehta")
    p = policy(ctx["org"], vacation_pay_mode=VacationPayMode.EACH_PERIOD)
    bank(w, p, "500.00", days="4")
    with org_context(ctx["org"]):
        terminate(w, d(2026, 11, 28), "Resigned")
    pay_run = calculate(create_regular_run(ctx["schedule"], *PERIOD))
    row = only_line(pay_run)
    salary = row.gross - sum((a for _n, a in vacation_items(row)), D("0"))
    accrued = (salary * 4 / 100).quantize(D("0.01"))
    assert vacation_items(row) == [("Vacation pay on termination", D("500.00") + accrued)]
    with org_context(ctx["org"]):
        vacation.post_run_vacation(pay_run)
        left = ledger.balance(w, p)
    assert (left.amount, left.days) == (D("0"), D("0"))


def test_termination_run_pays_the_balance(ctx: dict[str, Any]) -> None:
    w = employee(ctx["org"], ctx["schedule"], "Liam", "Tremblay")
    p = policy(ctx["org"])
    bank(w, p, "1234.56")
    with org_context(ctx["org"]):
        terminate(w, d(2026, 12, 4), "Laid off")
        pay_run = create_off_cycle_run(
            ctx["org"], PayRunType.TERMINATION, d(2026, 12, 11), workers=[w]
        )
    pay_run = calculate(pay_run)
    row = only_line(pay_run)
    assert vacation_items(row) == [("Vacation pay on termination", D("1234.56"))]
    with org_context(ctx["org"]):
        vacation.post_run_vacation(pay_run)
        assert ledger.balance(w, p).amount == D("0")


def test_an_n03_vacation_pay_item_wins_over_the_each_period_line(ctx: dict[str, Any]) -> None:
    from numo9.payroll.item_seed import ensure_system_item_types
    from numo9.payroll.models import PayItemType, WorkerPayItem

    w = employee(ctx["org"], ctx["schedule"], "Maya", "Chen")
    policy(ctx["org"], vacation_pay_mode=VacationPayMode.EACH_PERIOD)
    ensure_system_item_types(ctx["org"])
    with org_context(ctx["org"]):
        WorkerPayItem.objects.create(
            organisation=ctx["org"],
            worker=w,
            item_type=PayItemType.objects.get(code="vacation_pay"),
            rate=D("4"),
            effective_from=d(2026, 1, 5),
        )
    pay_run = calculate(create_regular_run(ctx["schedule"], *PERIOD))
    items = vacation_items(only_line(pay_run))
    assert [a for _n, a in items] == [D("104.62")]  # the pay item's line only


def test_recalculation_replaces_and_nothing_without_days_or_on_correction(
    ctx: dict[str, Any],
) -> None:
    w = employee(ctx["org"], ctx["schedule"], "Priya", "Nair")
    p = policy(ctx["org"], vacation_pay_mode=VacationPayMode.EACH_PERIOD)
    pay_run = calculate(calculate(create_regular_run(ctx["schedule"], *PERIOD)))
    assert len(vacation_items(only_line(pay_run))) == 1
    with org_context(ctx["org"]):
        p.vacation_pay_mode = VacationPayMode.WHEN_TAKEN
        p.save()
    bank(w, p, "800.00")
    pay_run = calculate(pay_run)  # when taken, no vacation in the period
    assert vacation_items(only_line(pay_run)) == []
    with org_context(ctx["org"]):
        correction = create_off_cycle_run(
            ctx["org"], PayRunType.CORRECTION, d(2026, 12, 11), workers=[w], note="Fix"
        )
        assert vacation.payout_for(correction, correction.lines.get()) is None
