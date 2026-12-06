"""N-04-T10 — federal basic tax T3 = R × A − K − K1 − K2 − K3 − K4.

Acceptance (unit): matches the T4127 formula on worked cases — R / K from the brackets, K1 with
the BPAF (claim code 1 and the TD1 default, phase-out by NI, code 0, another code's TC), K2 with
the base / enhancement split and its caps (PM pro-rated), K2Q with QPIP for Quebec, K3, K4 (the
lesser of the two), and T3 floored at 0.
"""

from __future__ import annotations

import datetime as dt
import io
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import constants_for
from numo9.payroll.statutory.dto import (
    CalcInput,
    ClaimInput,
    Contributions,
    Deductions,
    Exemptions,
    GrossBases,
    TD1Input,
)
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.federal import (
    AnnualIncome,
    basic_tax,
    bpaf,
    bracket_for,
    lowest_rate,
)
from numo9.payroll.statutory.trace import Trace

D = Decimal
PAY = dt.date(2026, 6, 12)
Q = D("0.0001")


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def line(pay: str = "2615.38", province: str = "ON", **fields: Any) -> CalcInput:
    amount = D(pay)
    return CalcInput(
        pay_date=PAY,
        province=province,
        quebec=province == "QC",
        periods=fields.pop("periods", 26),
        gross=GrossBases(
            taxable_federal=amount,
            taxable_provincial=amount,
            pensionable=amount,
            insurable=amount,
            qpip_insurable=amount if province == "QC" else D("0"),
        ),
        **fields,
    )


def test_brackets_and_lowest_rate(editions: None) -> None:
    on = constants_for(PAY, "ON")
    assert lowest_rate(on) == D("0.14")
    assert bracket_for(on.federal_brackets, D("58000")).rate == D("0.14")
    row = bracket_for(on.federal_brackets, D("67354.86"))
    assert (row.rate, row.constant) == (D("0.205"), D("3804"))
    top = bracket_for(on.federal_brackets, D("400000"))
    assert (top.rate, top.constant) == (D("0.33"), D("26024"))


def test_bpaf_phase_out(editions: None) -> None:
    on = constants_for(PAY, "ON")
    assert bpaf(on, D("100000")) == D("16452") and bpaf(on, D("181440")) == D("16452")
    assert bpaf(on, D("200000")).quantize(Q) == D("16061.0070")
    assert bpaf(on, D("258482")) == D("14829") and bpaf(on, D("500000")) == D("14829")


def test_ontario_bi_weekly_worked_case(editions: None) -> None:
    result = calculate_line(line(), constants_for(PAY, "ON"))
    f = result.federal
    assert (f.r, f.k, f.tc) == (D("0.205"), D("3804"), D("16452"))
    assert f.k1 == D("2303.28")  # 0.14 × 16,452
    # K2 = 0.14 × (26 × 147.61 × 0.0495 ÷ 0.0595 + 26 × 42.63)
    assert f.k2.quantize(Q) == D("602.1710")
    assert f.k3 == 0 and f.k4 == D("210.14")  # 0.14 × CEA 1,501
    # T3 = 0.205 × 67,354.8615 − 3,804 − 2,303.28 − 602.1710 − 210.14
    assert f.t3.quantize(Q) == D("6888.1556")
    assert result.trace.value("T3", "federal") == f.t3


def test_quebec_k2q_includes_qpip(editions: None) -> None:
    result = calculate_line(line(province="QC"), constants_for(PAY, "QC"))
    c = result.contributions
    assert (c.pension, c.ei, c.qpip) == (D("156.29"), D("34.00"), D("11.25"))
    # 0.14 × (26 × 156.29 × 0.053 ÷ 0.063 + 26 × 34.00 + 26 × 11.25)
    assert result.federal.k2.quantize(Q) == D("643.3047")
    assert result.trace.get("K2Q") is not None


def k2_of(paid: Contributions, months: int = 12) -> Decimal:
    on = constants_for(PAY, "ON")
    inputs = line(exemptions=Exemptions(pensionable_months=months))
    income = AnnualIncome(D("100000"), D("0"), D("0"))
    return basic_tax(inputs, on, paid, income, Trace()).k2


def test_k2_caps(editions: None) -> None:
    # A large period: P × C × base share and P × EI exceed the year's maxima.
    capped = k2_of(Contributions(pension=D("400"), ei=D("100")))
    assert capped == D("0.14") * (D("3519.45") + D("1123.07"))
    # PM 6 pro-rates the base maximum: 3,519.45 × 6 ÷ 12 = 1,759.73 (rounded to the cent)
    half = k2_of(Contributions(pension=D("400")), months=6)
    assert half == D("0.14") * D("1759.73")


def test_claim_codes(editions: None) -> None:
    on = constants_for(PAY, "ON")
    income = AnnualIncome(D("60000"), D("0"), D("0"))

    def k1(claim: ClaimInput) -> Decimal:
        inputs = line(td1=TD1Input(federal=claim))
        return basic_tax(inputs, on, Contributions(), income, Trace()).k1

    assert k1(ClaimInput("FED", "0", D("0"), D("0"))) == 0
    assert k1(ClaimInput("FED", "1", D("16452"), D("16452"))) == D("2303.28")
    assert k1(ClaimInput("FED", "X", D("25000"), D("25000"))) == D("3500.00")
    # No TD1: the default claim is the BPAF (phased out at high income).
    high = AnnualIncome(D("200000"), D("0"), D("0"))
    default = line(td1=TD1Input(federal=ClaimInput("FED", "1", D("16452"), D("16452"), True)))
    found = basic_tax(default, on, Contributions(), high, Trace())
    assert found.tc.quantize(Q) == D("16061.0070")


def test_k3_and_low_income_k4(editions: None) -> None:
    on = constants_for(PAY, "ON")
    inputs = line(deductions=Deductions(other_credits=D("1000")))
    low = basic_tax(inputs, on, Contributions(), AnnualIncome(D("1000"), D("0"), D("0")), Trace())
    assert low.k3 == D("140.00") and low.k4 == D("140.00")  # 0.14 × A < 0.14 × CEA
    assert low.t3 == 0  # floored


def test_ni_includes_hd(editions: None) -> None:
    on = constants_for(PAY, "ON")
    inputs = line(deductions=Deductions(prescribed_zone=D("5000")))
    found = basic_tax(
        inputs, on, Contributions(), AnnualIncome(D("50000"), D("0"), D("0")), Trace()
    )
    assert found.ni == D("55000")


def test_figures_follow_the_edition(editions: None) -> None:
    on = constants_for(PAY, "ON")
    other = replace(on, canada_employment_amount=D("2000"))
    found = basic_tax(
        line(), other, Contributions(), AnnualIncome(D("60000"), D("0"), D("0")), Trace()
    )
    assert found.k4 == D("280.00")
