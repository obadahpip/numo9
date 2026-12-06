"""N-04-T17 — bonus / lump-sum (non-periodic) method for off-cycle runs (T4127 Option 1).

Acceptance (unit, fixture): the tax on a bonus is the annual tax with the bonus minus the annual
tax without it (federal and provincial separately), worked by hand below from the edition's
figures; CPP on a bonus paid on its own has no basic exemption; earlier bonuses of the year (B1)
raise the bracket; the run flag (``offcycle.calculation_flags``) chooses the method; the regular
pay the bonus is added to comes from the latest regular line, else the pay record.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import constants_for
from numo9.payroll.statutory.dto import (
    YTD,
    CalcInput,
    ClaimInput,
    GrossBases,
    RunFlags,
    TD1Input,
)
from numo9.payroll.statutory.engine import calculate_line
from numo9.payroll.statutory.trace import Trace
from numo9.people import td1

D = Decimal
PAY = dt.date(2026, 6, 12)
REGULAR = D("2615.38")  # 68,000 ÷ 26
BONUS_FLAGS = RunFlags(run_type="bonus", off_cycle=True, bonus_method=True)


@pytest.fixture
def editions(db: Any) -> None:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def bonus_line(amount: str = "5000", **fields: Any) -> CalcInput:
    b = D(amount)
    return CalcInput(
        pay_date=PAY,
        province=fields.pop("province", "ON"),
        periods=26,
        flags=fields.pop("flags", BONUS_FLAGS),
        gross=GrossBases(
            taxable_federal=b,
            taxable_provincial=b,
            pensionable=b,
            insurable=b,
            bonus=b,
            regular_taxable=REGULAR,
            regular_taxable_provincial=REGULAR,
        ),
        **fields,
    )


def test_bonus_paid_alone_ontario_hand_worked(editions: None) -> None:
    result = calculate_line(bonus_line(), constants_for(PAY, "ON"))
    c = result.contributions
    # CPP: no basic exemption on a bonus paid on its own — 5.95 % × 5,000 = 297.50.
    assert c.pension == D("297.50") and c.ei == D("81.50") and c.ei_employer == D("114.10")
    # Regular pay: C = 0.0595 × (2,615.38 − 134.61) = 147.61; F5A = 147.61 × 0.01 ÷ 0.0595;
    # A without = 26 × (2,615.38 − 24.8084) = 67,354.86 (20.5 % federal, 9.15 % ON brackets).
    f = result.federal
    a_without = result.trace.value("A_without")
    assert isinstance(a_without, Decimal) and a_without.quantize(D("0.01")) == D("67354.86")
    # F5B = F5 × B ÷ PI = 297.50 × 0.01 ÷ 0.0595 = 50.00 → A rises by 5,000 − 50 = 4,950.
    assert f.f5b.quantize(D("0.0001")) == D("50.0000")
    assert (f.a - a_without).quantize(D("0.01")) == D("4950.00")
    # Federal: 20.5 % × 4,950 = 1,014.75 (same bracket, same credits).
    assert f.bonus_tax == D("1014.75") and f.total == D("1014.75")
    # Ontario: 9.15 % × 4,950 = 452.925, + health premium 600 → 600 + 25 % × (72,304.86 −
    # 72,000) = 676.215 (+ 76.215); no surtax, no reduction at this income → 529.14.
    p = result.provincial
    assert p.bonus_tax == D("529.14") and p.total == D("529.14")
    assert ("statutory", "federal_tax", D("1014.75")) in result.items()
    assert ("statutory", "provincial_tax", D("529.14")) in result.items()
    exemption = result.trace.get("exemption", "cpp")
    assert exemption is not None and exemption.note == "payroll.calc.bonus_no_exemption"


def test_earlier_bonuses_raise_the_bracket(editions: None) -> None:
    result = calculate_line(bonus_line(ytd=YTD(non_periodic=D("50000"))), constants_for(PAY, "ON"))
    # A without = 67,354.86 + 50,000 = 117,354.86: federal 26 % bracket → 26 % × 4,950.
    assert result.federal.bonus_tax == D("1287.00")
    # Ontario 11.16 % bracket, both T4 above both surtax thresholds (20 % + 36 %), health premium
    # at its 750 ceiling: 0.1116 × 4,950 × 1.56 = 861.7752.
    assert result.provincial.bonus_tax == D("861.78")


def test_periodic_method_differs_and_the_flag_chooses(editions: None) -> None:
    on = constants_for(PAY, "ON")
    periodic = calculate_line(bonus_line(flags=RunFlags("correction", True, False)), on)
    bonus = calculate_line(bonus_line(), on)
    # Periodic: the 5,000 is annualised as if paid every pay (A = 26 × 5,000) and a 26th of the
    # annual tax is withheld — not the bonus method's difference.
    assert periodic.federal.a == D("130000") and periodic.federal.total == D("784.45")
    assert bonus.federal.total == D("1014.75")
    assert periodic.trace.get("A_without") is None and periodic.federal.bonus_tax == 0
    assert periodic.contributions.pension == D("289.49")  # 0.0595 × (5,000 − 134.61)


def test_quebec_bonus_uses_revenu_quebec_income(editions: None) -> None:
    qc = constants_for(PAY, "QC")
    line = bonus_line(province="QC", quebec=True)
    result = calculate_line(line, qc)
    assert result.provincial.code == "quebec_tax" and result.provincial.bonus_tax > 0
    assert result.contributions.plan == "QPP" and result.contributions.pension == D("315.00")
    b = result.trace.get("B_annual", "provincial")
    assert b is not None and isinstance(b.value, Decimal) and b.value > D("4900")
    # The Quebec abatement reduces the federal tax on the bonus too.
    on = calculate_line(bonus_line(), constants_for(PAY, "ON"))
    assert result.federal.bonus_tax < on.federal.bonus_tax


def test_td1_exempt_and_additional_tax(editions: None) -> None:
    on = constants_for(PAY, "ON")
    exempt = TD1Input(federal=ClaimInput("FED", "E", D("16452"), D("16452"), exempt=True))
    assert calculate_line(bonus_line(td1=exempt), on).federal.total == 0
    extra = calculate_line(bonus_line(td1=TD1Input(additional_tax=D("20.00"))), on).federal
    assert (extra.bonus_tax, extra.additional, extra.total) == (
        D("1014.75"),
        D("20.00"),
        D("1034.75"),
    )


def test_trace_round_trips_with_the_bonus_step(editions: None) -> None:
    result = calculate_line(bonus_line(), constants_for(PAY, "ON"))
    names = [e.variable for e in result.trace.step("bonus")]
    for name in ("B", "I", "B1", "F3", "F5B", "A_without", "A_with", "federal_tax_on_B"):
        assert name in names
    assert Trace.from_json(result.trace.to_json()) == result.trace
    stored = result.as_dict()
    assert stored["federal"]["bonus_tax"] == "1014.75"
    assert CalcInput.from_dict(stored["inputs"]) == result.inputs


def test_off_cycle_bonus_run_end_to_end(editions: None) -> None:
    from numo9.payroll.models import PayItemKind, PayRunLine
    from numo9.payroll.offcycle import create_off_cycle_run
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import add_item, calculate
    from numo9.payroll.statutory.ytd import ytd_for
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation
    from tests.payroll_run_helpers import employee, schedule

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen", date_of_birth=dt.date(1990, 3, 15))

    def bonus_run(day: dt.date, amount: str) -> Any:
        run = create_off_cycle_run(org, "bonus", day, workers=[maya], note="Bonus")
        with org_context(org):
            row = PayRunLine.objects.get(run=run)
            add_item(row, kind=PayItemKind.EARNING, code="bonus", amount=D(amount))
        return calculate(run)

    first = bonus_run(PAY, "5000.00")
    with org_context(org):
        row = PayRunLine.objects.get(run=first)
        items = {i.code: i.amount for i in row.items.all()}
    # No regular run yet: the pay record (68,000 ÷ 26) is the regular pay.
    assert (items["cpp"], items["ei"]) == (D("297.50"), D("81.50"))
    assert (items["federal_tax"], items["provincial_tax"]) == (D("1014.75"), D("529.14"))
    assert "payroll.calc.bonus_regular_estimate" in row.trace["warnings"]
    assert row.trace["federal"]["bonus_tax"] == "1014.75"
    # A regular run in between, then a second bonus: B1 = 5,000 and the regular line's pay.
    regular = create_regular_run(sched, dt.date(2026, 6, 14), dt.date(2026, 6, 27))
    calculate(regular)
    second = bonus_run(dt.date(2026, 7, 31), "1000.00")
    with org_context(org):
        row = PayRunLine.objects.get(run=second)
        ytd = ytd_for(maya, org, second.pay_date, before=second)
    assert ytd.non_periodic == D("5000.00") and ytd.f5b.quantize(D("0.01")) == D("50.00")
    assert D(row.trace["inputs"]["ytd"]["non_periodic"]) == D("5000")
    assert "payroll.calc.bonus_regular_estimate" not in row.trace["warnings"]
    assert D(row.trace["inputs"]["gross"]["regular_taxable"]) == REGULAR
