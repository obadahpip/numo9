"""N-04-T05 — CPP base contribution: pro-rated exemption (3,500 ÷ P), 5.95 %, YTD cap 4,230.45,
age / election / disability exemptions.

Acceptance (unit, fixtures): fixture cases incl. the cap reached mid-run. Figures come from the
seeded 2026 editions (Plan §1.7). Also: the engine registered after the N-03 calculators writes
the cpp / cpp_employer items and the trace on the line, replaces them on recalculation, keeps a
person's item, leaves reversal runs alone and doesn't calculate without an edition.
"""

from __future__ import annotations

import datetime as dt
import io
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import PayrollConstants, constants_for
from numo9.payroll.statutory.dto import YTD, CalcInput, Exemptions, GrossBases, cents
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.pension import base_contribution
from numo9.payroll.statutory.trace import Trace
from numo9.people import td1

D = Decimal
PAY = dt.date(2026, 6, 12)


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


@pytest.fixture
def on(editions: None) -> PayrollConstants:
    return constants_for(PAY, "ON")


def line(pi: str, periods: int = 26, ytd: str = "0", province: str = "ON", **ex: Any) -> CalcInput:
    return CalcInput(
        pay_date=PAY,
        province=province,
        quebec=province == "QC",
        periods=periods,
        gross=GrossBases(pensionable=D(pi), taxable_federal=D(pi), insurable=D(pi)),
        exemptions=Exemptions(**ex),
        # The plan of the province only: the other plan's YTD means a move (N-04-T20).
        ytd=YTD(
            tax_year=2026,
            cpp=D("0") if province == "QC" else D(ytd),
            qpp=D(ytd) if province == "QC" else D("0"),
        ),
    )


def cpp(inputs: CalcInput, constants: PayrollConstants) -> tuple[Decimal, Decimal, bool, Trace]:
    trace = Trace(constants.edition_id, constants.edition_name)
    found = base_contribution(inputs, constants, trace)
    return found.employee, found.employer, found.max_reached, trace


@pytest.mark.parametrize(
    ("pi", "periods", "ytd", "expected", "reached"),
    [
        # bi-weekly: 0.0595 × (2,615.38 − 134.61) = 147.6058 → 147.61
        ("2615.38", 26, "0", "147.61", False),
        # weekly: 0.0595 × (1,200.00 − 67.30) = 67.3957 → 67.40
        ("1200.00", 52, "0", "67.40", False),
        # semi-monthly: 0.0595 × (3,000.00 − 145.83) = 169.8231 → 169.82
        ("3000.00", 24, "0", "169.82", False),
        # monthly: 0.0595 × (5,000.00 − 291.66) = 280.1462 → 280.15
        ("5000.00", 12, "0", "280.15", False),
        # 27-period year: 0.0595 × (2,500.00 − 129.62) = 141.0376 → 141.04
        ("2500.00", 27, "0", "141.04", False),
        # cap reached mid-run: 4,230.45 − 4,200.00 = 30.45 < 147.61
        ("2615.38", 26, "4200.00", "30.45", True),
        # already at the maximum
        ("2615.38", 26, "4230.45", "0.00", True),
        # earnings below the period's exemption
        ("100.00", 26, "0", "0.00", False),
        ("0.00", 26, "0", "0.00", False),
    ],
)
def test_cpp_fixtures(
    on: PayrollConstants, pi: str, periods: int, ytd: str, expected: str, reached: bool
) -> None:
    employee, employer, max_reached, trace = cpp(line(pi, periods, ytd), on)
    assert employee == D(expected) and employer == employee
    assert max_reached is reached
    assert trace.value("C", "cpp") == D(expected)
    assert trace.get("C").edition == "T4127 January 2026"  # type: ignore[union-attr]
    assert (trace.get("C").note == "payroll.calc.cpp_max_reached") is reached  # type: ignore[union-attr]


@pytest.mark.parametrize(
    ("periods", "exemption"), [(52, "67.30"), (26, "134.61"), (24, "145.83"), (12, "291.66")]
)
def test_basic_exemption_per_pay_drops_the_third_decimal(
    on: PayrollConstants, periods: int, exemption: str
) -> None:
    """T4127 Table 6.1 values."""
    assert cpp(line("1000.00", periods), on)[3].value("exemption") == D(exemption)


def test_partial_year_maximum_pro_rated(on: PayrollConstants) -> None:
    # Turned 18 in May: PM 7 → 4,230.45 × 7 ÷ 12 = 2,467.76; 2,400.00 already paid.
    employee, _e, reached, trace = cpp(line("2615.38", ytd="2400.00", pensionable_months=7), on)
    assert trace.value("max") == D("2467.76")
    assert (employee, reached) == (D("67.76"), True)


@pytest.mark.parametrize("reason", ["under_age", "over_age", "election", "disability"])
def test_exempt_workers_contribute_nothing(on: PayrollConstants, reason: str) -> None:
    employee, employer, reached, trace = cpp(line("2615.38", pension_exempt_reason=reason), on)
    assert (employee, employer, reached) == (D("0"), D("0"), False)
    assert trace.get("C").note == f"payroll.calc.pension_exempt.{reason}"  # type: ignore[union-attr]


def test_contractor_contributes_nothing(on: PayrollConstants) -> None:
    found = line("2615.38", withhold_pension=False, pension_exempt_reason="not_withheld")
    assert cpp(found, on)[0] == 0


def test_engine_reports_the_maximum_reached(on: PayrollConstants) -> None:
    result = calculate_line(line("2615.38", ytd="4200.00"), on)
    assert result.contributions.pension == D("30.45")
    assert result.contributions.maxima_reached[:1] == ("cpp",)
    assert ("statutory", "cpp", D("30.45")) in result.items()
    assert ("employer", "cpp_employer", D("30.45")) in result.items()


def test_no_statutory_literal_needed(on: PayrollConstants) -> None:
    """Change the edition's rate and the result follows (figures are data)."""
    pension = replace(on.pension, rate=D("0.06"), max_contribution=D("5000"))
    other = replace(on, pension=pension)
    assert cpp(line("2615.38"), other)[0] == cents(D("0.06") * (D("2615.38") - D("134.61")))


@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    pays=st.lists(
        st.decimals(min_value=D("0"), max_value=D("20000"), places=2), min_size=1, max_size=30
    )
)
def test_property_ytd_maximum_never_exceeded(on: PayrollConstants, pays: list[Decimal]) -> None:
    ytd = D("0")
    for pi in pays:
        employee = cpp(line(str(pi), ytd=str(ytd)), on)[0]
        assert employee >= 0
        ytd += employee
        assert ytd <= on.pension.max_contribution


# ---- the pay-run calculator ----------------------------------------------------------------------


def test_run_calculation_writes_cpp_items_and_trace(editions: None) -> None:
    from numo9.payroll.models import PayItemKind, PayRunItem, PayRunLine
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import CALCULATORS, calculate
    from numo9.payroll.statutory.engine import apply_statutory
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from tests.payroll_run_helpers import PERIOD, employee, schedule

    names = [c.__name__ for c in CALCULATORS]
    assert names[-1] == "apply_statutory"
    assert names.index("record_bases") < names.index("apply_statutory")
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    employee(org, sched, "Maya", "Chen", date_of_birth=dt.date(1990, 3, 15))
    pay_run = create_regular_run(sched, *PERIOD)
    calculate(pay_run)
    calculate(pay_run)  # recalculation replaces, never duplicates
    with org_context(org):
        row = PayRunLine.objects.get(run=pay_run)
        items = {i.code: i.amount for i in row.items.all()}
        assert items["cpp"] == D("147.61") and items["cpp_employer"] == D("147.61")
        assert PayRunItem.objects.filter(line=row, code="cpp").count() == 1
        assert row.trace["status"] == "calculated"
        assert row.trace["edition"]["name"] == "T4127 July 2026"
        assert Trace.from_json(row.trace["trace"]).value("C", "cpp") == D("147.61")
        # A person's item is kept.
        PayRunItem.objects.filter(line=row, code="cpp").update(manual=True, amount=D("100.00"))
        apply_statutory(pay_run, row)
        kept = row.items.filter(code="cpp", kind=PayItemKind.STATUTORY)
        assert sorted(i.amount for i in kept) == [D("100.00"), D("147.61")]


@pytest.mark.django_db
def test_without_an_edition_the_line_is_not_calculated() -> None:
    from numo9.payroll.models import PayRunLine
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import calculate
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from tests.payroll_run_helpers import PERIOD, employee, schedule

    constants_module.clear_cache()
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    employee(org, sched, "Maya", "Chen")
    pay_run = create_regular_run(sched, *PERIOD)
    calculate(pay_run)
    with org_context(org):
        row = PayRunLine.objects.get(run=pay_run)
        assert row.trace["status"] == "not_calculated"
        assert row.trace["reason"] == "payroll.calc.no_edition"
        assert not row.items.filter(code="cpp").exists()
