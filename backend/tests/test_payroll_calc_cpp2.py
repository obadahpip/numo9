"""N-04-T06 — CPP2: 4 % on YTD pensionable earnings between YMPE (74,600) and YAMPE (85,000),
maximum 416.00.

Acceptance (unit + property): earnings crossing 74,600 mid-run are split correctly. Also: below
the YMPE nothing, above it the whole period, the cap at the YAMPE, a part year (PM), exemptions,
the engine's items and maxima, and a Hypothesis property over random pay sequences.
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
from numo9.payroll.statutory.dto import YTD, CalcInput, Exemptions, GrossBases
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.pension import second_contribution
from numo9.payroll.statutory.trace import Trace

D = Decimal
PAY = dt.date(2026, 10, 9)


@pytest.fixture
def on(db: Any) -> PayrollConstants:
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    return constants_for(PAY, "ON")


def line(pi: str, piytd: str, d2: str = "0", months: int = 12, **ex: Any) -> CalcInput:
    return CalcInput(
        pay_date=PAY,
        province="ON",
        periods=26,
        gross=GrossBases(pensionable=D(pi), taxable_federal=D(pi), insurable=D(pi)),
        exemptions=Exemptions(pensionable_months=months, **ex),
        ytd=YTD(tax_year=2026, pensionable=D(piytd), cpp2=D(d2), cpp=D("4230.45")),
    )


def cpp2(inputs: CalcInput, constants: PayrollConstants) -> tuple[Decimal, bool, Trace]:
    trace = Trace(constants.edition_id, constants.edition_name)
    found = second_contribution(inputs, constants, trace)
    assert found.employer == found.employee
    return found.employee, found.max_reached, trace


@pytest.mark.parametrize(
    ("pi", "piytd", "d2", "expected", "reached"),
    [
        ("2615.38", "70000.00", "0", "0.00", False),  # 72,615.38 < YMPE
        ("2615.38", "71984.62", "0", "0.00", False),  # lands exactly on 74,600.00
        # crosses the YMPE: only 76,000 − 74,600 = 1,400 × 4 % = 56.00
        ("3000.00", "73000.00", "0", "56.00", False),
        ("3000.00", "80000.00", "216.00", "120.00", False),  # fully above
        # reaches the YAMPE: room 416.00 − 376.00 = 40.00
        ("3000.00", "84000.00", "376.00", "40.00", True),
        ("3000.00", "87000.00", "416.00", "0.00", True),  # already at the maximum
    ],
)
def test_cpp2_fixtures(
    on: PayrollConstants, pi: str, piytd: str, d2: str, expected: str, reached: bool
) -> None:
    amount, max_reached, trace = cpp2(line(pi, piytd, d2), on)
    assert (amount, max_reached) == (D(expected), reached)
    assert trace.value("C2", "cpp2") == D(expected)


def test_crossing_split_shows_w_in_the_trace(on: PayrollConstants) -> None:
    _amount, _r, trace = cpp2(line("3000.00", "73000.00"), on)
    assert trace.value("W") == D("74600")
    working = trace.get("rate_x_earnings")
    assert working is not None
    assert working.working == "(73,000.00 + 3,000.00 − 74,600.00) × 0.04"


def test_part_year_pro_rates_ympe_and_maximum(on: PayrollConstants) -> None:
    # PM 6: W = 74,600 × 6 ÷ 12 = 37,300; maximum 416.00 × 6 ÷ 12 = 208.00.
    amount, reached, trace = cpp2(line("5000.00", "35000.00", months=6), on)
    assert trace.value("W") == D("37300") and trace.value("max") == D("208.00")
    assert (amount, reached) == (D("108.00"), False)  # (40,000 − 37,300) × 4 %


def test_exempt_worker_pays_no_cpp2(on: PayrollConstants) -> None:
    assert cpp2(line("3000.00", "80000.00", pension_exempt_reason="over_age"), on)[0] == 0


def test_engine_items_and_maxima(on: PayrollConstants) -> None:
    result = calculate_line(line("3000.00", "84000.00", "376.00"), on)
    assert result.contributions.pension == 0  # CPP already at its maximum
    assert result.contributions.pension2 == D("40.00")
    assert set(result.contributions.maxima_reached) == {"cpp", "cpp2"}
    items = result.items()
    assert ("statutory", "cpp2", D("40.00")) in items
    assert ("employer", "cpp2_employer", D("40.00")) in items


@settings(
    max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    pays=st.lists(
        st.decimals(min_value=D("0"), max_value=D("15000"), places=2), min_size=1, max_size=26
    )
)
def test_property_cpp2_only_between_ympe_and_yampe(
    on: PayrollConstants, pays: list[Decimal]
) -> None:
    plan = on.pension
    piytd = d2 = D("0")
    for count, pi in enumerate(pays, start=1):
        amount = cpp2(line(str(pi), str(piytd), str(d2)), on)[0]
        if piytd + pi <= plan.ympe:
            assert amount == 0
        # the period's share of earnings between YMPE and YAMPE at 4 % (rounded per period)
        above = max(D(0), min(piytd + pi, plan.yampe) - max(piytd, plan.ympe))
        assert amount <= above * plan.second_rate + D("0.005")
        piytd += pi
        d2 += amount
        assert d2 <= plan.second_max_contribution
        assessed = max(D(0), min(piytd, plan.yampe) - plan.ympe)
        assert abs(d2 - assessed * plan.second_rate) <= D("0.005") * count
