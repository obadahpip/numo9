"""N-02-T12 — off-cycle run types (bonus, termination, correction) flagged for the N-04 bonus
method.

Acceptance: an off-cycle run is created without affecting the regular period. Also: default and
explicit tax methods, calculation flags for N-04, the regular run before / after the off-cycle
one, termination runs only for workers with a termination date, contractors refused, a correction
needs a note, a bonus run goes through the whole lifecycle and posts (negative correction amounts
post on the other side).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll.approvals import approve, submit_for_approval
from numo9.payroll.models import PayItemKind, PayRun, PayRunStatus, PayRunType, TaxMethod
from numo9.payroll.offcycle import calculation_flags, create_off_cycle_run
from numo9.payroll.population import create_regular_run
from numo9.payroll.posting import post
from numo9.payroll.runs import PayRunRefused, add_item, calculate
from numo9.people.lifecycle import terminate
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import (
    PAY_DATE,
    PERIOD,
    chart_org,
    employee,
    payroll_team,
    schedule,
)

pytestmark = pytest.mark.django_db
BONUS_DAY = dt.date(2026, 12, 18)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    sched = schedule(org)
    return {
        "org": org,
        "schedule": sched,
        "maya": employee(org, sched, "Maya", "Chen"),
        **payroll_team(org),
    }


def test_off_cycle_run_never_takes_the_regular_period(ctx: dict[str, Any]) -> None:
    bonus = create_off_cycle_run(
        ctx["org"],
        PayRunType.BONUS,
        PAY_DATE,
        schedule=ctx["schedule"],
        period_start=PERIOD[0],
        period_end=PERIOD[1],
        workers=[ctx["maya"]],
        user=ctx["dana"],
    )
    regular = create_regular_run(ctx["schedule"], *PERIOD, user=ctx["dana"])  # same days
    assert regular.status == PayRunStatus.DRAFT and bonus.is_off_cycle
    correction = create_off_cycle_run(
        ctx["org"],
        PayRunType.CORRECTION,
        PAY_DATE,
        schedule=ctx["schedule"],
        period_start=PERIOD[0],
        period_end=PERIOD[1],
        note="Missing overtime on run 2026-24",
    )
    with org_context(ctx["org"]):
        assert PayRun.objects.filter(run_type=PayRunType.REGULAR).count() == 1
    assert {bonus.number, regular.number, correction.number} == {"2026-01", "2026-02", "2026-03"}
    # the bonus line has no generated salary: amounts are entered by hand
    with org_context(ctx["org"]):
        assert bonus.lines.get().gross == Decimal("0.00")
        assert regular.lines.get().gross == Decimal("2615.38")


def test_tax_method_flags_for_n04(ctx: dict[str, Any]) -> None:
    bonus = create_off_cycle_run(ctx["org"], PayRunType.BONUS, BONUS_DAY, schedule=ctx["schedule"])
    assert bonus.tax_method == TaxMethod.BONUS
    assert calculation_flags(bonus) == {
        "run_type": "bonus",
        "off_cycle": True,
        "bonus_method": True,
        "periods_per_year": 26,
    }
    correction = create_off_cycle_run(
        ctx["org"], PayRunType.CORRECTION, BONUS_DAY, note="Retro pay for November"
    )
    assert correction.tax_method == TaxMethod.PERIODIC
    assert calculation_flags(correction)["bonus_method"] is False
    explicit = create_off_cycle_run(
        ctx["org"], PayRunType.BONUS, BONUS_DAY, tax_method=TaxMethod.PERIODIC
    )
    assert explicit.tax_method == TaxMethod.PERIODIC
    assert (explicit.period_start, explicit.period_end) == (BONUS_DAY, BONUS_DAY)
    regular = create_regular_run(ctx["schedule"], *PERIOD)
    assert calculation_flags(regular)["off_cycle"] is False


def test_termination_run_rules(ctx: dict[str, Any]) -> None:
    with pytest.raises(PayRunRefused) as caught:
        create_off_cycle_run(ctx["org"], PayRunType.TERMINATION, BONUS_DAY, workers=[ctx["maya"]])
    assert caught.value.code == "payroll.run.not_terminated"
    with org_context(ctx["org"]):
        terminate(ctx["maya"], dt.date(2026, 12, 4), "Resigned")
    final = create_off_cycle_run(
        ctx["org"], PayRunType.TERMINATION, BONUS_DAY, workers=[ctx["maya"]]
    )
    assert final.tax_method == TaxMethod.BONUS
    with org_context(ctx["org"]):
        assert final.lines.count() == 1


def test_refusals(ctx: dict[str, Any]) -> None:
    contractor = employee(ctx["org"], ctx["schedule"], "Cam", "Contractor", type="contractor")
    cases: list[tuple[str, list[Any], str]] = [
        (PayRunType.REGULAR, [], "payroll.run.not_off_cycle"),
        (PayRunType.REVERSAL, [], "payroll.run.not_off_cycle"),
        (PayRunType.CORRECTION, [], "payroll.run.note_required"),
        (PayRunType.BONUS, [contractor], "payroll.run.contractor"),
    ]
    for run_type, workers, rule in cases:
        with pytest.raises(PayRunRefused) as caught:
            create_off_cycle_run(ctx["org"], run_type, BONUS_DAY, workers=workers)
        assert caught.value.code == rule


def test_bonus_and_correction_runs_post(ctx: dict[str, Any]) -> None:
    bonus = create_off_cycle_run(
        ctx["org"], PayRunType.BONUS, BONUS_DAY, workers=[ctx["maya"]], user=ctx["dana"]
    )
    correction = create_off_cycle_run(
        ctx["org"],
        PayRunType.CORRECTION,
        BONUS_DAY,
        workers=[ctx["maya"]],
        note="Salary overpaid on run 2026-24",
        user=ctx["dana"],
    )
    with org_context(ctx["org"]):
        add_item(bonus.lines.get(), kind=PayItemKind.EARNING, code="bonus", amount=Decimal("1000"))
        add_item(
            correction.lines.get(),
            kind=PayItemKind.EARNING,
            code="salary",
            amount=Decimal("-100.00"),
        )
        add_item(
            correction.lines.get(),
            kind=PayItemKind.STATUTORY,
            code="income_tax",
            amount=Decimal("-20.00"),
        )
    results = []
    for pay_run in (bonus, correction):
        pay_run = submit_for_approval(calculate(pay_run, ctx["dana"]), ctx["dana"])
        results.append(post(approve(pay_run, ctx["omar"]), ctx["dana"]))
    assert results[0].run.status == PayRunStatus.POSTED and results[0].run.gross == Decimal("1000")
    with org_context(ctx["org"]):
        lines = {
            (line.account.code, line.debit, line.credit)
            for line in results[1].journal.lines.select_related("account")
        }
    # a negative correction posts on the other side: Cr wages, Dr tax withheld and net pay
    assert lines == {
        ("6300", Decimal("0.00"), Decimal("100.00")),
        ("2230", Decimal("20.00"), Decimal("0.00")),
        ("2200", Decimal("80.00"), Decimal("0.00")),
    }
