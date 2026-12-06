"""N-04-T11 — federal T1 (LCF, Quebec abatement) and the federal tax per pay.

Acceptance (unit, fixtures): T1 = T3 − LCF (− 16.5 % × T3 in Quebec), 0 when negative, per pay
T1 ÷ P rounded half up, + L. Also: TD1 exempt (code E), contractor, a missing LCF figure named,
the result's federal_tax item, and the run calculator writing it on a real line.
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
from numo9.payroll.statutory.dto import (
    CalcInput,
    ClaimInput,
    Deductions,
    Exemptions,
    GrossBases,
    TD1Input,
)
from numo9.payroll.statutory.engine import calculate_line
from numo9.people import td1

D = Decimal
PAY = dt.date(2026, 6, 12)
Q = D("0.0001")


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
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


def test_ontario_bi_weekly_federal_tax(editions: None) -> None:
    result = calculate_line(line(), constants_for(PAY, "ON"))
    f = result.federal
    assert f.t1 == f.t3 and f.lcf == 0 and f.abatement == 0
    assert f.per_period == D("264.93")  # 6,888.1556 ÷ 26 = 264.9291
    assert ("statutory", "federal_tax", D("264.93")) in result.items()


def test_quebec_abatement(editions: None) -> None:
    f = calculate_line(line(province="QC"), constants_for(PAY, "QC")).federal
    assert f.t3.quantize(Q) == D("6847.0244")
    assert f.abatement.quantize(Q) == D("1129.7590")  # 16.5 % × T3
    assert f.t1.quantize(Q) == D("5717.2654")
    assert f.per_period == D("219.89")


def test_lcf_reduces_t1(editions: None) -> None:
    base = calculate_line(line(), constants_for(PAY, "ON")).federal
    small = calculate_line(line(deductions=Deductions(lsvcc=D("200"))), constants_for(PAY, "ON"))
    assert small.federal.lcf == D("30.00")  # 15 % × 200
    assert small.federal.t1 == base.t1 - D("30.00")
    big = calculate_line(line(deductions=Deductions(lsvcc=D("10000"))), constants_for(PAY, "ON"))
    assert big.federal.lcf == D("750")  # the maximum


def test_missing_lcf_figure_is_named(editions: None) -> None:
    on = constants_for(PAY, "ON")
    misc = {k: v for k, v in on.federal_misc.items() if k != "lcf_rate"}
    with pytest.raises(PayrollError) as caught:
        calculate_line(line(deductions=Deductions(lsvcc=D("200"))), replace(on, federal_misc=misc))
    assert "lcf_rate" in str(caught.value)


def test_additional_tax_and_td1_exempt(editions: None) -> None:
    on = constants_for(PAY, "ON")
    extra = calculate_line(line(td1=TD1Input(additional_tax=D("25.00"))), on).federal
    assert (extra.per_period, extra.additional, extra.total) == (
        D("264.93"),
        D("25.00"),
        D("289.93"),
    )
    exempt = TD1Input(federal=ClaimInput("FED", "E", D("16452"), D("16452"), exempt=True))
    found = calculate_line(line(td1=exempt), on)
    assert found.federal.per_period == 0
    entry = found.trace.get("T1_per_period")
    assert entry is not None and entry.note == "payroll.calc.td1_exempt"
    assert found.contributions.pension == D("147.61")  # CPP / EI still deducted


def test_low_income_pays_no_tax_and_contractor_none(editions: None) -> None:
    on = constants_for(PAY, "ON")
    low = calculate_line(line("500.00"), on).federal
    assert (low.t3, low.t1, low.per_period) == (D("0"), D("0"), D("0"))
    contractor = Exemptions(withhold_pension=False, withhold_ei=False, withhold_tax=False)
    none = calculate_line(line(exemptions=contractor), on)
    assert none.federal.total == 0 and none.items() == []


@pytest.mark.parametrize(
    ("pay", "periods"), [("1200.00", 52), ("5000.00", 12), ("10000.00", 26), ("30000.00", 24)]
)
def test_per_period_is_t1_over_p_rounded(editions: None, pay: str, periods: int) -> None:
    from numo9.payroll.statutory.dto import cents

    f = calculate_line(line(pay, periods=periods), constants_for(PAY, "ON")).federal
    assert f.per_period == cents(f.t1 / periods) and f.per_period >= 0


def test_run_calculator_writes_federal_tax(editions: None) -> None:
    from numo9.payroll.models import PayRunLine
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import calculate
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from tests.payroll_run_helpers import PERIOD, employee, schedule

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    employee(org, sched, "Maya", "Chen", date_of_birth=dt.date(1990, 3, 15))
    pay_run = create_regular_run(sched, *PERIOD)
    calculate(pay_run)
    with org_context(org):
        row = PayRunLine.objects.get(run=pay_run)
        items = {i.code: i.amount for i in row.items.all()}
    # Pay date 11 December 2026 (July edition), Ontario, salary 68,000 bi-weekly = 2,615.38.
    assert items["salary"] == D("2615.38")
    assert (items["cpp"], items["ei"], items["federal_tax"]) == (
        D("147.61"),
        D("42.63"),
        D("264.93"),
    )
    assert row.trace["federal"]["per_period"] == "264.93"
    # With the provincial engine (N-04-T12/T13) the Ontario tax is deducted as well.
    assert items["provincial_tax"] > 0
    assert row.net == (
        D("2615.38") - D("147.61") - D("42.63") - D("264.93") - items["provincial_tax"]
    )
