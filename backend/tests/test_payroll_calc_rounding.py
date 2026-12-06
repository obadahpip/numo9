"""N-04-T18 — rounding and the negative-tax floor (ADR-0016 rounding policy).

Acceptance (property): no negative tax or contribution; every per-pay amount is a Decimal exact
to the cent, rounded half up; totals stable (the same inputs give the same items, the totals are
the sums of the items and a recalculated run keeps its totals). Also: the guard
``rounding.finalize`` floors and rounds what a path would leave (and says so in the trace), the
half-up rule on a .5 cent, negative earnings (a correction) never produce a negative deduction.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import PayrollConstants, constants_for
from numo9.payroll.jurisdictions import PROVINCES
from numo9.payroll.statutory.dto import (
    YTD,
    CalcInput,
    CalcResult,
    ClaimInput,
    Contributions,
    Deductions,
    FederalTax,
    GrossBases,
    RunFlags,
    TD1Input,
    cents,
)
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.rounding import finalize, is_money, money_out
from numo9.payroll.statutory.trace import Trace
from numo9.people import td1

D = Decimal
PAY = dt.date(2026, 6, 12)
_CONSTANTS: dict[str, PayrollConstants] = {}


@pytest.fixture
def editions(db: Any) -> dict[str, PayrollConstants]:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    _CONSTANTS.clear()
    _CONSTANTS.update({p: constants_for(PAY, p) for p in sorted(PROVINCES)})
    return _CONSTANTS


def test_money_out_rounds_half_up_and_floors() -> None:
    assert money_out(D("10.005")) == D("10.01")  # half up, never half even (10.00)
    assert money_out(D("10.015")) == D("10.02")
    assert money_out(D("10.004999")) == D("10.00")
    assert money_out(D("-0.01")) == 0 and money_out(D("-250")) == 0
    assert cents(D("2.675")) == D("2.68")  # float would give 2.67
    assert is_money(D("1.20")) and not is_money(D("1.205")) and not is_money(D("-1.00"))


def test_finalize_floors_and_rounds_and_traces() -> None:
    trace = Trace(1, "T4127 January 2026")
    result = CalcResult(
        inputs=CalcInput(pay_date=PAY, province="ON", periods=26),
        contributions=Contributions(pension=D("147.605"), ei=D("-3.00")),
        federal=FederalTax(per_period=D("-12.40"), additional=D("25.004")),
        trace=trace,
    )
    fixed = finalize(result)
    assert fixed.contributions.pension == D("147.61") and fixed.contributions.ei == 0
    assert fixed.federal.per_period == 0 and fixed.federal.additional == D("25.00")
    notes = {e.variable: e.note for e in trace.step("inputs")}
    assert notes["contributions.ei"] == "payroll.calc.negative_floored"
    assert notes["contributions.pension"] == "payroll.calc.rounded"
    assert notes["federal.per_period"] == "payroll.calc.negative_floored"
    # A correct result passes through unchanged (no trace entry).
    again = finalize(fixed)
    assert again == fixed and len(trace.step("inputs")) == 4


def test_negative_earnings_never_give_negative_deductions(
    editions: dict[str, PayrollConstants],
) -> None:
    amount = D("-1500.00")
    line = CalcInput(
        pay_date=PAY,
        province="QC",
        quebec=True,
        periods=26,
        gross=GrossBases(amount, amount, amount, amount, amount),
    )
    result = calculate_line(line, editions["QC"])
    assert result.items() == []
    assert all(is_money(a) or a == 0 for a in (result.federal.total, result.provincial.total))
    assert result.trace.notes().count("payroll.calc.negative_floored") == 0


def test_td1_additional_tax_with_extra_decimals_is_rounded(
    editions: dict[str, PayrollConstants],
) -> None:
    line = CalcInput(
        pay_date=PAY,
        province="ON",
        periods=26,
        gross=GrossBases(D("2615.38"), D("2615.38"), D("2615.38"), D("2615.38")),
        td1=TD1Input(additional_tax=D("10.005")),
    )
    result = calculate_line(line, editions["ON"])
    assert result.federal.additional == D("10.01")
    assert ("statutory", "federal_tax", D("274.94")) in result.items()  # 264.93 + 10.01


AMOUNT = st.decimals(min_value=D("-2000"), max_value=D("30000"), places=2)
YTD_STRATEGY = st.builds(
    YTD,
    pensionable=st.decimals(min_value=D("0"), max_value=D("120000"), places=2),
    insurable=st.decimals(min_value=D("0"), max_value=D("120000"), places=2),
    qpip_insurable=st.decimals(min_value=D("0"), max_value=D("120000"), places=2),
    cpp=st.decimals(min_value=D("0"), max_value=D("4500"), places=2),
    cpp2=st.decimals(min_value=D("0"), max_value=D("450"), places=2),
    qpp=st.decimals(min_value=D("0"), max_value=D("4500"), places=2),
    qpp2=st.decimals(min_value=D("0"), max_value=D("450"), places=2),
    ei=st.decimals(min_value=D("0"), max_value=D("1200"), places=2),
    qpip=st.decimals(min_value=D("0"), max_value=D("500"), places=2),
    qpip_employer=st.decimals(min_value=D("0"), max_value=D("650"), places=2),
    non_periodic=st.decimals(min_value=D("0"), max_value=D("50000"), places=2),
)


@st.composite
def lines(draw: Any) -> CalcInput:
    province = draw(st.sampled_from(sorted(PROVINCES)))
    pay = draw(AMOUNT)
    bonus_method = draw(st.booleans())
    claim = draw(st.sampled_from(["0", "1", "X", "E"]))
    tc = draw(st.decimals(min_value=D("0"), max_value=D("40000"), places=2))
    federal = ClaimInput("FED", claim, tc, tc, defaulted=claim == "1", exempt=claim == "E")
    provincial = ClaimInput(province, "1", tc, tc, exempt=draw(st.booleans()) and claim == "E")
    regular = draw(st.decimals(min_value=D("0"), max_value=D("15000"), places=2))
    return CalcInput(
        pay_date=PAY,
        province=province,
        quebec=province == "QC",
        periods=draw(st.sampled_from([52, 26, 24, 12, 27])),
        flags=RunFlags("bonus" if bonus_method else "regular", bonus_method, bonus_method),
        gross=GrossBases(
            taxable_federal=pay,
            taxable_provincial=pay,
            pensionable=pay,
            insurable=pay,
            qpip_insurable=pay if province == "QC" else D("0"),
            bonus=pay if bonus_method and pay > 0 else D("0"),
            regular_taxable=regular,
            regular_taxable_provincial=regular,
        ),
        deductions=Deductions(
            rpp_rrsp=draw(st.decimals(min_value=D("0"), max_value=D("500"), places=2)),
            union_dues=draw(st.decimals(min_value=D("0"), max_value=D("80"), places=2)),
            extra={"quebec_additional_tax": draw(st.decimals(D("0"), D("50"), places=3))},
        ),
        td1=TD1Input(
            federal=federal,
            provincial=provincial,
            additional_tax=draw(st.decimals(min_value=D("0"), max_value=D("100"), places=3)),
        ),
        ytd=draw(YTD_STRATEGY),
    )


@settings(
    max_examples=300, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(line=lines())
def test_property_no_negative_and_every_amount_to_the_cent(
    editions: dict[str, PayrollConstants], line: CalcInput
) -> None:
    constants = editions[line.province]
    result = calculate_line(line, constants)
    for _kind, _code, amount in result.items():
        assert amount > 0 and amount.as_tuple().exponent == -2, (_code, amount)
    for value in (
        result.federal.per_period,
        result.federal.additional,
        result.provincial.per_period,
        result.provincial.additional,
        *(getattr(result.contributions, f) for f in ("pension", "pension2", "ei", "qpip")),
    ):
        assert value >= 0 and value == cents(value)
    # The guard had nothing to fix: the formulas round and floor where the policy says.
    assert "payroll.calc.negative_floored" not in result.trace.notes()
    assert "payroll.calc.rounded" not in result.trace.notes()
    # Totals stable: deterministic, and the totals are the sums of the items.
    again = calculate_line(line, constants)
    assert again.items() == result.items() and again.trace == result.trace
    assert result.employee_total == sum(
        (a for k, _c, a in result.items() if k == "statutory"), D("0")
    )
    if not line.flags.bonus_method and line.td1.federal.code != "E":
        assert result.federal.per_period == cents(result.federal.t1 / line.periods)


def test_recalculated_run_keeps_its_totals(editions: dict[str, PayrollConstants]) -> None:
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import calculate
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from tests.payroll_run_helpers import employee, schedule

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    for first, salary in (("Maya", "68000.00"), ("Omar", "92500.00"), ("Lin", "31234.57")):
        employee(org, sched, first, "Tester", annual_salary=D(salary))
    run = create_regular_run(sched, dt.date(2026, 5, 31), dt.date(2026, 6, 13))
    calculate(run)
    run.refresh_from_db()
    totals = (run.gross, run.employee_deductions, run.employer_contributions, run.net)
    with org_context(org):
        items = sorted(
            (line.worker_id, i.code, i.amount) for line in run.lines.all() for i in line.items.all()
        )
        for line in run.lines.all():
            assert line.net == line.gross - line.employee_deductions
            assert all(i.amount == cents(i.amount) and i.amount >= 0 for i in line.items.all())
    calculate(run)
    run.refresh_from_db()
    assert (run.gross, run.employee_deductions, run.employer_contributions, run.net) == totals
    with org_context(org):
        again = sorted(
            (line.worker_id, i.code, i.amount) for line in run.lines.all() for i in line.items.all()
        )
        assert again == items
        assert run.net == sum((line.net for line in run.lines.all()), D("0"))
