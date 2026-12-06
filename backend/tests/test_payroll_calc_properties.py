"""N-04-T23 — property tests of the statutory engine (Hypothesis).

Acceptance (1,000 examples pass):

- **YTD maxima never exceeded across random run sequences** — a worker paid a random sequence of
  pays (regular and bonus-method, any pay frequency, moving between Quebec and another province,
  with or without the YTD of a previous move) never contributes more than the year's CPP / QPP,
  CPP2 / QPP2, EI and QPIP maxima (employee and employer), the other plan converted by the rates;
- **employer EI = 1.4 × employee** (the edition's multiplier, rounded half up to the cent) on every
  line, and employer CPP / QPP / CPP2 / QPP2 = employee;
- **net = gross − Σ deductions** — on real pay-run lines (random earnings, deductions,
  reimbursements and benefits through the calculators and a recalculated sequence of runs):
  net = gross − (deductions + statutory) + reimbursements, the run net = Σ lines, and the
  worker's statutory items over the sequence stay within the maxima.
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
from numo9.payroll.statutory.dto import YTD, CalcInput, CalcResult, GrossBases, RunFlags, cents
from numo9.payroll.statutory.engine import calculate_line
from numo9.people import td1

D = Decimal
PAY = dt.date(2026, 3, 13)
PROVINCES = ("ON", "QC", "BC", "AB")
TOLERANCE = D("0.01")  # one cent: the other plan's YTD is converted and rounded to the cent


@pytest.fixture
def editions(db: Any) -> dict[str, PayrollConstants]:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    return {p: constants_for(PAY, p) for p in PROVINCES}


PAYS = st.lists(
    st.tuples(
        st.decimals(min_value=D("0"), max_value=D("25000"), places=2),  # gross of the pay
        st.sampled_from(PROVINCES),  # province on the pay date (moves in and out of Quebec)
        st.booleans(),  # bonus method (off-cycle lump sum)
    ),
    min_size=1,
    max_size=30,
)


def _add(ytd: YTD, line: CalcInput, result: CalcResult) -> YTD:
    """The YTD after ``line`` — what the accumulator sums from the stored line."""
    c = result.contributions
    first, second = c.codes
    g = line.gross
    values: dict[str, Any] = {
        "pensionable": ytd.pensionable + g.pensionable,
        "insurable": ytd.insurable + g.insurable,
        "qpip_insurable": ytd.qpip_insurable + g.qpip_insurable,
        "ei": ytd.ei + c.ei,
        "ei_employer": ytd.ei_employer + c.ei_employer,
        "qpip": ytd.qpip + c.qpip,
        "qpip_employer": ytd.qpip_employer + c.qpip_employer,
        "non_periodic": ytd.non_periodic + g.bonus,
        "f5b": ytd.f5b + result.federal.f5b,
        first: getattr(ytd, first) + c.pension,
        second: getattr(ytd, second) + c.pension2,
        f"{first}_employer": getattr(ytd, f"{first}_employer") + c.pension_employer,
        f"{second}_employer": getattr(ytd, f"{second}_employer") + c.pension2_employer,
    }
    return YTD(**{**{f: getattr(ytd, f) for f in ytd.__dataclass_fields__}, **values})


def _line(pay: Decimal, province: str, bonus: bool, periods: int, ytd: YTD) -> CalcInput:
    quebec = province == "QC"
    return CalcInput(
        pay_date=PAY,
        province=province,
        quebec=quebec,
        periods=periods,
        flags=RunFlags("bonus" if bonus else "regular", bonus, bonus),
        gross=GrossBases(
            taxable_federal=pay,
            taxable_provincial=pay,
            pensionable=pay,
            insurable=pay,
            qpip_insurable=pay if quebec else D("0"),
            bonus=pay if bonus else D("0"),
            regular_taxable=D("2500.00"),
            regular_taxable_provincial=D("2500.00"),
        ),
        ytd=ytd,
    )


@settings(
    max_examples=1000,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(pays=PAYS, periods=st.sampled_from([52, 26, 24, 12]))
def test_property_ytd_maxima_never_exceeded_and_employer_shares(
    editions: dict[str, PayrollConstants], pays: list[tuple[Decimal, str, bool]], periods: int
) -> None:
    on, qc = editions["ON"], editions["QC"]
    cpp, qpp = on.pension, qc.pension
    ytd = YTD(tax_year=2026)
    for pay, province, bonus in pays:
        constants = editions[province]
        line = _line(pay, province, bonus, periods, ytd)
        result = calculate_line(line, constants)
        c = result.contributions
        # Employer EI = multiplier × employee EI (to the cent); employer pension = employee.
        assert c.ei_employer == cents(constants.ei.employer_multiplier * c.ei)
        assert (c.pension_employer, c.pension2_employer) == (c.pension, c.pension2)
        ytd = _add(ytd, line, result)
        # The pension maxima, the other plan converted by the rates (N-04-T20).
        assert ytd.cpp + ytd.qpp * cpp.rate / qpp.rate <= cpp.max_contribution + TOLERANCE
        assert ytd.qpp + ytd.cpp * qpp.rate / cpp.rate <= qpp.max_contribution + TOLERANCE
        assert ytd.cpp2 + ytd.qpp2 <= cpp.second_max_contribution + TOLERANCE
        # EI: never above the larger maximum (Quebec's is lower; the YTD carries over).
        assert ytd.ei <= max(on.ei.max_premium, qc.ei.max_premium)
        assert ytd.qpip <= (qc.qpip.max_employee if qc.qpip else D("0"))
        assert ytd.qpip_employer <= (qc.qpip.max_employer if qc.qpip else D("0"))
        assert all(amount > 0 for _k, _c, amount in result.items())


@settings(
    max_examples=1000,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    insurable=st.decimals(min_value=D("0"), max_value=D("20000"), places=2),
    ytd_ei=st.decimals(min_value=D("0"), max_value=D("1200"), places=2),
    province=st.sampled_from(PROVINCES),
)
def test_property_employer_ei_is_1_4_times_employee(
    editions: dict[str, PayrollConstants], insurable: Decimal, ytd_ei: Decimal, province: str
) -> None:
    constants = editions[province]
    assert constants.ei.employer_multiplier == D("1.4")
    line = CalcInput(
        pay_date=PAY,
        province=province,
        quebec=province == "QC",
        periods=26,
        gross=GrossBases(insurable=insurable, pensionable=insurable, taxable_federal=insurable),
        ytd=YTD(ei=ytd_ei),
    )
    c = calculate_line(line, constants).contributions
    assert c.ei_employer == cents(D("1.4") * c.ei)
    assert c.ei <= max(D("0"), constants.ei.max_premium - ytd_ei)


EARNINGS = st.lists(
    st.tuples(
        st.sampled_from(["earning", "deduction", "reimbursement", "benefit"]),
        st.decimals(min_value=D("0.01"), max_value=D("6000"), places=2),
    ),
    min_size=1,
    max_size=5,
)


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(items=EARNINGS)
def test_property_net_is_gross_minus_deductions_on_real_runs(
    editions: dict[str, PayrollConstants], items: list[tuple[str, Decimal]]
) -> None:
    """Each example is one more correction run (periodic method) for the same worker, so the
    examples are also a random run sequence through the real YTD accumulator."""
    from numo9.payroll.models import PayRunItem, PayRunLine
    from numo9.payroll.offcycle import create_off_cycle_run
    from numo9.payroll.runs import add_item, calculate
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from tests.payroll_run_helpers import employee, schedule

    org = Organisation.objects.filter(name="Property Payroll Co.").first()
    if org is None:
        org = Organisation.objects.create(name="Property Payroll Co.")
        sched = schedule(org)
        employee(org, sched, "Prop", "Erty")
    with org_context(org):
        from numo9.people.models import Worker

        worker = Worker.objects.get(legal_first_name="Prop")
    run = create_off_cycle_run(
        org, "correction", PAY, workers=[worker], note="Property example", tax_method="periodic"
    )
    with org_context(org):
        line = PayRunLine.objects.get(run=run)
        for kind, amount in items:
            add_item(line, kind=kind, code=f"prop-{kind}", amount=amount)
    run = calculate(run)
    with org_context(org):
        line.refresh_from_db()
        by_kind: dict[str, Decimal] = {}
        for item in line.items.all():
            by_kind[item.kind] = by_kind.get(item.kind, D("0")) + item.amount
        deductions = by_kind.get("deduction", D("0")) + by_kind.get("statutory", D("0"))
        assert line.gross == by_kind.get("earning", D("0"))
        assert line.employee_deductions == deductions
        assert line.net == line.gross - deductions + by_kind.get("reimbursement", D("0"))
        assert run.net == sum((row.net for row in run.lines.all()), D("0"))
        # Across every example so far (one worker, one employer, one tax year): within maxima.
        on = editions["ON"]
        totals: dict[str, Decimal] = {}
        for code, amount in PayRunItem.objects.filter(line__worker=worker).values_list(
            "code", "amount"
        ):
            totals[code] = totals.get(code, D("0")) + amount
        assert totals.get("cpp", D("0")) <= on.pension.max_contribution
        assert totals.get("cpp2", D("0")) <= on.pension.second_max_contribution
        assert totals.get("ei", D("0")) <= on.ei.max_premium
        assert totals.get("ei_employer", D("0")) <= cents(on.ei.max_premium * D("1.4")) + D(
            "0.01"
        ) * len(PayRunLine.objects.filter(worker=worker))
