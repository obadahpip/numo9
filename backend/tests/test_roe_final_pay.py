"""N-09-T04 — ROE block 17 (vacation pay, statutory holiday pay, other monies) from the final pay
(``numo9.roe.final_pay``).

Acceptance (unit): the values match the final run — a termination run calculated by the real
calculators (N-13 "Vacation pay on termination" from the worker's bank, statutory engine) with a
severance, a pay in lieu of notice and statutory holiday pay for a holiday after the last day paid.
Also: those monies leave 15B / 15C (only their insurable part); N-13's generated holiday pay of a
regular run, a recurring vacation pay item, draft runs and a holiday pay without a holiday after
the last day stay out of block 17.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.leave import ledger
from numo9.leave.models import EntryKind
from numo9.payroll.models import PayItemKind, PayItemType, PayRunType
from numo9.payroll.offcycle import create_off_cycle_run
from numo9.payroll.runs import add_item, calculate
from numo9.roe import final_pay
from numo9.roe.autofill import SEPARATION_PROVIDERS, history
from numo9.roe.models import ROEReasonCode
from numo9.roe.prefill import PREFILL_PROVIDERS, create_roe, prefill
from numo9.roe.validation import validate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import policy
from tests.payroll_run_helpers import schedule, worker_pay
from tests.roe_payroll_helpers import hire, pay, payroll_org, regular_runs

pytestmark = pytest.mark.django_db
D = dt.date
M = Decimal
SALARY = "2615.38"
LAST_DAY = D(2026, 12, 4)  # Friday; Christmas (Fri 25 Dec) is the next Ontario holiday


def _prorated(period: Any, days: int) -> list[tuple[str, str]]:
    return [("salary", f"{(M(SALARY) * days / 14).quantize(M('0.01'))}")]


def _terminated(org: Organisation) -> tuple[Any, Any]:
    """Maya Chen (bi-weekly, 68,000.00, Ontario vacation 4 % with 1,234.56 in the bank) laid off
    Fri 4 Dec 2026: regular runs posted for 8–21 Nov and 22 Nov–5 Dec (13 days: 2,428.57)."""
    sched = schedule(org)
    maya = hire(org)
    worker_pay(org, maya, sched)
    vacation = policy(org)
    with org_context(org):
        ledger.post(
            maya,
            vacation,
            EntryKind.ACCRUAL,
            effective_date=D(2026, 10, 1),
            days=M("10"),
            amount=M("1234.56"),
        )
        from numo9.people.lifecycle import terminate

        terminate(maya, LAST_DAY, "Laid off")
        maya.refresh_from_db()
    regular_runs(
        org, maya, sched, D(2026, 11, 8), LAST_DAY, [("salary", SALARY)], partial=_prorated
    )
    return maya, sched


def _final_run(org: Organisation, maya: Any) -> Any:
    """The termination run (pay date Fri 11 Dec): severance 5,000.00, pay in lieu of notice
    2,615.38, statutory holiday pay 200.00 for one holiday — calculated (N-13 adds the vacation
    pay on termination, N-04 the deductions)."""
    with org_context(org):
        run = create_off_cycle_run(org, PayRunType.TERMINATION, D(2026, 12, 11), workers=[maya])
        line = run.lines.get()
        add_item(line, kind=PayItemKind.EARNING, code="severance", amount=M("5000.00"))
        add_item(line, kind=PayItemKind.EARNING, code="pay_in_lieu", amount=M(SALARY))
        add_item(
            line,
            kind=PayItemKind.EARNING,
            code="stat_holiday_pay",
            amount=M("200.00"),
            quantity=M("1"),
        )
    return calculate(run)


def _item(run: Any, code: str) -> Decimal:
    with org_context(run.organisation):
        return M(run.lines.get().items.get(code=code).amount)


def test_providers_are_registered_in_order() -> None:
    from numo9.roe.autofill import payroll_history

    assert PREFILL_PROVIDERS.index(payroll_history) < PREFILL_PROVIDERS.index(
        final_pay.final_pay_blocks
    )
    assert final_pay.separation_amount in SEPARATION_PROVIDERS


def test_block_17_matches_the_calculated_termination_run() -> None:
    org = payroll_org()
    maya, _sched = _terminated(org)
    run = _final_run(org, maya)
    vacation_paid = _item(run, "vacation_pay")
    assert vacation_paid >= M("1234.56")  # the bank + this run's accrual (N-13-T08)
    with org_context(org):
        rows = final_pay.payments(maya, maya.hire_date, LAST_DAY)
    assert rows == [
        {"block": "17A", "code": "2", "amount": vacation_paid},
        {"block": "17B", "code": "", "start_date": D(2026, 12, 25), "amount": M("200.00")},
        {"block": "17C", "code": "E00", "amount": M("5000.00")},
        {"block": "17C", "code": "Y00", "amount": M(SALARY)},
    ]
    # Separation monies leave 15C: the termination run (paid after the final pay period, counted
    # in pay period 1) adds nothing insurable there — p1 stays the prorated salary.
    with org_context(org):
        line = run.lines.get()
        assert final_pay.separation_amount(line, LAST_DAY) == M(line.bases["insurable"])
        found = history(maya, first_day=D(2026, 11, 8))
    assert found is not None and found.final_pay_period_end == D(2026, 12, 5)
    assert [p["amount"] for p in found.pay_periods] == [M("2428.57"), M(SALARY)]


def test_prefill_writes_block_17_and_it_validates() -> None:
    org = payroll_org()
    maya, _sched = _terminated(org)
    run = _final_run(org, maya)
    with org_context(org):
        suggested = prefill(maya)
        assert suggested["sources"]["payments"] == "payroll"
        roe = create_roe(maya, {"reason": ROEReasonCode.objects.get(code="A00")})
        written = sorted((p.block, p.code, p.start_date, p.amount) for p in roe.payments.all())
        report = validate(roe)
    assert written == [
        ("17A", "2", None, _item(run, "vacation_pay")),
        ("17B", "", D(2026, 12, 25), M("200.00")),
        ("17C", "E00", None, M("5000.00")),
        ("17C", "Y00", None, M(SALARY)),
    ]
    assert not [i for i in report.errors if i.block in ("17A", "17B", "17C")]


def test_draft_final_run_is_not_read() -> None:
    org = payroll_org()
    maya, _sched = _terminated(org)
    with org_context(org):
        run = create_off_cycle_run(org, PayRunType.TERMINATION, D(2026, 12, 11), workers=[maya])
        add_item(run.lines.get(), kind=PayItemKind.EARNING, code="severance", amount=M("5000"))
        assert final_pay.payments(maya, maya.hire_date, LAST_DAY) == []


def test_only_separation_items_and_their_insurable_part() -> None:
    """Regular final run (22 Nov–5 Dec): N-13's generated holiday pay and a recurring vacation pay
    item stay in 15C; a typed holiday pay with no holiday after the last day (no province) too. A
    non-insurable severance type: reported in 17C, nothing taken off 15C for it."""
    org = payroll_org()
    sched = schedule(org)
    maya = hire(org, terminated=LAST_DAY)
    with org_context(org):
        PayItemType(
            organisation=org,
            code="severance",
            name="Severance pay",
            category="earning",
            calc_method="fixed",
            taxable_federal=True,
            taxable_provincial=True,
            taxable_quebec=True,
            insurable=False,
            pensionable=False,
        ).save()
    line = pay(
        org,
        maya,
        D(2026, 11, 22),
        D(2026, 12, 5),
        [("salary", "2428.57"), ("stat_holiday_pay", "180.00", "1")],
        sched=sched,
    )
    with org_context(org):
        assert final_pay.separation_items(line, LAST_DAY) == []
    off = pay(
        org,
        maya,
        D(2026, 12, 11),
        D(2026, 12, 11),
        [("severance", "8000.00"), ("stat_holiday_pay", "150.00", "1")],
        run_type="termination",
        insurable="150.00",
        province="",
    )
    with org_context(org):
        found = final_pay.separation_items(off, LAST_DAY)
        assert [(r.block, r.code) for r in found] == [("17C", "E00"), ("17B", "")]
        # no province → no holiday dates: the 150.00 stays ordinary insurable earnings
        assert final_pay.separation_amount(off, LAST_DAY) == M("0")
        rows = final_pay.payments(maya, maya.hire_date, LAST_DAY)
    assert rows == [{"block": "17C", "code": "E00", "amount": M("8000.00")}]


def test_holiday_pay_split_over_its_holidays() -> None:
    """Quantity 2 → the next two Ontario holidays after Fri 18 Dec: Christmas (25 Dec) and Boxing
    Day (observed Mon 28 Dec); 301.01 → 150.51 + 150.50."""

    class Item:
        quantity = M("2")
        amount = M("301.01")

    rows = final_pay._holiday_lines(Item(), [D(2026, 12, 25), D(2026, 12, 28), D(2027, 1, 1)])
    assert rows == [(D(2026, 12, 25), M("150.51")), (D(2026, 12, 28), M("150.50"))]
