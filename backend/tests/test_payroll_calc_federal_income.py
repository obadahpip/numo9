"""N-04-T09 — federal annual taxable income A = P × (I − F − F2 − F5A − U1) − HD − F1.

Acceptance (unit): matches the T4127 formula on worked cases — Ontario bi-weekly salary, pre-tax
RRSP and union dues with prescribed-zone and authorised deductions, the CPP2 part of F5, the QPP
enhancement share for Quebec, F5A on a bonus (B1), no pensionable earnings, a negative A floored
at 0, and a missing base rate named.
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
from numo9.payroll.models import PayrollError
from numo9.payroll.statutory.dto import CalcInput, Contributions, Deductions, GrossBases
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.federal import annual_income
from numo9.payroll.statutory.trace import Trace

D = Decimal
PAY = dt.date(2026, 6, 12)


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def line(pay: str = "2615.38", province: str = "ON", **fields: Any) -> CalcInput:
    amount = D(pay)
    gross = GrossBases(
        taxable_federal=amount,
        taxable_provincial=amount,
        pensionable=amount,
        insurable=amount,
        bonus=D(fields.pop("bonus", "0")),
    )
    return CalcInput(
        pay_date=PAY,
        province=province,
        quebec=province == "QC",
        periods=fields.pop("periods", 26),
        gross=gross,
        **fields,
    )


def income(inputs: CalcInput, paid: Contributions) -> tuple[Decimal, Trace]:
    constants = constants_for(PAY, inputs.province)
    trace = Trace(constants.edition_id, constants.edition_name)
    return annual_income(inputs, constants, paid, trace).a, trace


def test_ontario_bi_weekly_salary(editions: None) -> None:
    # F5 = 147.61 × 0.01 ÷ 0.0595 = 24.808403…; A = 26 × (2,615.38 − 24.808403…)
    a, trace = income(line(), Contributions(pension=D("147.61")))
    assert a.quantize(D("0.0001")) == D("67354.8615")
    assert D(str(trace.value("F5"))).quantize(D("0.000001")) == D("24.808403")
    assert trace.value("F5A") == trace.value("F5")


def test_engine_feeds_its_own_cpp_into_a(editions: None) -> None:
    result = calculate_line(line(), constants_for(PAY, "ON"))
    assert result.contributions.pension == D("147.61")
    assert result.federal.a.quantize(D("0.0001")) == D("67354.8615")


def test_deductions_reduce_a(editions: None) -> None:
    inputs = line(
        deductions=Deductions(
            rpp_rrsp=D("100.00"),
            union_dues=D("20.00"),
            prescribed_zone=D("4015"),
            authorised=D("1200"),
        )
    )
    a, trace = income(inputs, Contributions(pension=D("147.61")))
    # 26 × (2,615.38 − 100 − 20 − 24.808403…) − 4,015 − 1,200
    assert a.quantize(D("0.0001")) == D("59019.8615")
    assert (trace.value("HD"), trace.value("F1"), trace.value("U1")) == (
        D("4015"),
        D("1200"),
        D("20.00"),
    )


def test_support_payments_f2(editions: None) -> None:
    with_f2 = income(line(deductions=Deductions(alimony=D("50"))), Contributions())[0]
    without = income(line(), Contributions())[0]
    assert without - with_f2 == D("1300")  # 26 × 50


def test_quebec_uses_the_qpp_enhancement_share(editions: None) -> None:
    a, trace = income(line(province="QC"), Contributions(plan="QPP", pension=D("156.29")))
    # F5Q = 156.29 × 0.01 ÷ 0.063
    assert D(str(trace.value("F5"))).quantize(D("0.000001")) == D("24.807937")
    assert a.quantize(D("0.0001")) == D("67354.8737")


def test_cpp2_is_part_of_f5_and_f5a_excludes_the_bonus(editions: None) -> None:
    paid = Contributions(pension=D("147.61"), pension2=D("56.00"))
    _a, trace = income(line("3000.00", bonus="1000.00"), paid)
    assert D(str(trace.value("F5"))).quantize(D("0.000001")) == D("80.808403")
    # F5A = F5 × (3,000 − 1,000) ÷ 3,000
    assert D(str(trace.value("F5A"))).quantize(D("0.000001")) == D("53.872269")


def test_no_pensionable_earnings(editions: None) -> None:
    inputs = replace(line(), gross=GrossBases(taxable_federal=D("1000")))
    a, trace = income(inputs, Contributions())
    assert (a, trace.value("F5A")) == (D("26000"), D("0"))


def test_negative_a_is_zero(editions: None) -> None:
    a, _t = income(line("500.00", deductions=Deductions(authorised=D("50000"))), Contributions())
    assert a == 0


def test_missing_base_rate_is_named(editions: None) -> None:
    constants = constants_for(PAY, "ON")
    broken = replace(constants, pension=replace(constants.pension, base_rate=None))
    with pytest.raises(PayrollError) as caught:
        annual_income(line(), broken, Contributions(pension=D("1")), Trace())
    assert "CPP base_rate" in str(caught.value)
