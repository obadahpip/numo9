"""N-04-T07 — EI premium: 1.63 %, MIE 68,900, maximum 1,123.07; EI-exempt; employer 1.4× or a
reduced-rate multiplier.

Acceptance (unit): fixtures pass; employer = 1.4 × employee. Also: maximum reached mid-run,
already at the maximum, insurable earnings only (non-cash benefits aren't), the reduced rate, the
exempt owner and the contractor, and a property that the maximum is never exceeded.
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
from numo9.payroll.statutory.dto import YTD, CalcInput, Exemptions, GrossBases, cents
from numo9.payroll.statutory.ei import ei_premium
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.pension import Amount
from numo9.payroll.statutory.trace import Trace

D = Decimal
PAY = dt.date(2026, 6, 12)


@pytest.fixture
def on(db: Any) -> PayrollConstants:
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    return constants_for(PAY, "ON")


def line(ie: str, d1: str = "0", multiplier: str | None = None, **ex: Any) -> CalcInput:
    return CalcInput(
        pay_date=PAY,
        province="ON",
        periods=26,
        gross=GrossBases(insurable=D(ie), pensionable=D(ie), taxable_federal=D(ie)),
        exemptions=Exemptions(**ex),
        ytd=YTD(tax_year=2026, ei=D(d1)),
        ei_employer_multiplier=D(multiplier) if multiplier else None,
    )


def ei(inputs: CalcInput, constants: PayrollConstants) -> tuple[Amount, Trace]:
    trace = Trace(constants.edition_id, constants.edition_name)
    return ei_premium(inputs, constants, trace), trace


@pytest.mark.parametrize(
    ("ie", "d1", "employee", "employer", "reached"),
    [
        ("2615.38", "0", "42.63", "59.68", False),  # 1.63 % × 2,615.38 = 42.6307; × 1.4 = 59.682
        ("1200.00", "0", "19.56", "27.38", False),  # 19.56 × 1.4 = 27.384
        ("5000.00", "0", "81.50", "114.10", False),
        ("0.00", "0", "0.00", "0.00", False),
        ("2615.38", "1100.00", "23.07", "32.30", True),  # room 23.07; 32.298 → 32.30
        ("2615.38", "1123.07", "0.00", "0.00", True),
    ],
)
def test_ei_fixtures(
    on: PayrollConstants, ie: str, d1: str, employee: str, employer: str, reached: bool
) -> None:
    found, trace = ei(line(ie, d1), on)
    assert (found.employee, found.employer, found.max_reached) == (
        D(employee),
        D(employer),
        reached,
    )
    assert found.employer == cents(D("1.4") * found.employee)  # employer = 1.4 × employee
    assert trace.value("EI", "ei") == D(employee)


def test_reduced_rate_multiplier(on: PayrollConstants) -> None:
    found, trace = ei(line("2615.38", multiplier="1.226"), on)
    assert (found.employee, found.employer) == (D("42.63"), D("52.26"))  # 52.264
    assert trace.get("EI_employer").note == "payroll.calc.ei_reduced_rate"  # type: ignore[union-attr]


def test_ei_exempt_owner_and_contractor(on: PayrollConstants) -> None:
    owner, trace = ei(line("2615.38", ei_exempt=True), on)
    assert (owner.employee, owner.employer) == (D("0"), D("0"))
    assert trace.get("EI").note == "payroll.calc.ei_exempt"  # type: ignore[union-attr]
    contractor, trace = ei(line("2615.38", withhold_ei=False), on)
    assert contractor.employee == 0
    assert trace.get("EI").note == "payroll.calc.not_withheld"  # type: ignore[union-attr]


def test_only_insurable_earnings(on: PayrollConstants) -> None:
    # Salary 2,000 + a 300 non-cash benefit: IE is 2,000 (N-03 bases).
    inputs = CalcInput(
        pay_date=PAY,
        province="ON",
        periods=26,
        gross=GrossBases(insurable=D("2000"), pensionable=D("2300"), taxable_federal=D("2300")),
    )
    assert ei(inputs, on)[0].employee == D("32.60")


def test_engine_items(on: PayrollConstants) -> None:
    result = calculate_line(line("2615.38", "1100.00"), on)
    assert (result.contributions.ei, result.contributions.ei_employer) == (D("23.07"), D("32.30"))
    assert "ei" in result.contributions.maxima_reached
    assert ("statutory", "ei", D("23.07")) in result.items()
    assert ("employer", "ei_employer", D("32.30")) in result.items()


@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    pays=st.lists(
        st.decimals(min_value=D("0"), max_value=D("20000"), places=2), min_size=1, max_size=30
    )
)
def test_property_maximum_and_employer_ratio(on: PayrollConstants, pays: list[Decimal]) -> None:
    d1 = D("0")
    for ie in pays:
        found = ei(line(str(ie), str(d1)), on)[0]
        assert found.employer == cents(on.ei.employer_multiplier * found.employee)
        d1 += found.employee
        assert d1 <= on.ei.max_premium
