"""N-04-T16 — Quebec provincial income tax (Revenu Québec TP-1015.F, TP-1015.3 claims).

Acceptance (unit, fixtures): Quebec lines match hand-worked TP-1015.F examples with the seeded
January 2026 edition's Revenu Québec figures — brackets 14 % to 54,345, 19 % (K 2,717) to
108,680, 24 % (K 8,151) to 132,245, 25.75 % (K 10,465) above; basic personal amount 18,952;
deduction for workers 6 % up to 1,450; QPP 6.3 % with base 5.3 % (CSA = C × 0.01 ÷ 0.063 + QPP2).

    I = P × (G − F − H − CSA) − J − J1      H = min(0.06 × G, 1,450 ÷ P)
    Y = T × I − K − K1 − 0.14 × E           tax of the period = Y ÷ P (cents) + additional tax

The item code is ``quebec_tax`` (Revenu Québec), never ``provincial_tax``.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from numo9.payroll.models import PayrollError
from numo9.payroll.statutory.dto import CalcResult, Contributions, FederalTax, cents
from tests.payroll_provincial_helpers import (
    JANUARY,
    JULY,
    Constants,
    calc_input,
    entry,
    run,
    seeded,
)

__all__ = ["seeded"]

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

D = Decimal
E = D("18952")


def qpp(c: str, c2: str = "0") -> Contributions:
    return Contributions(plan="QPP", pension=D(c), pension2=D(c2))


def test_edition_carries_the_revenu_quebec_figures(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    assert constants.quebec and constants.pension.plan == "QPP"
    assert [(b.lower, b.rate, b.constant) for b in constants.provincial_brackets] == [
        (D(0), D("0.14"), D(0)),
        (D(54345), D("0.19"), D(2717)),
        (D(108680), D("0.24"), D(8151)),
        (D(132245), D("0.2575"), D(10465)),
    ]
    assert constants.provincial_bpa == E
    figures = constants.provincial
    assert (figures["worker_deduction_rate"], figures["worker_deduction_max"]) == (
        D("0.06"),
        D("1450"),
    )
    assert (constants.pension.rate, constants.pension.base_rate) == (D("0.063"), D("0.053"))


def test_biweekly_employee_hand_worked(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    # G 2,307.69 (60,000 a year), F 0, QPP C 136.90, QPP2 0, TP-1015.3 basic amount (E 18,952)
    result, trace = run(
        constants, calc_input("QC", tcp=E, taxable=D("2307.69")), qpp("136.90"), a="0"
    )
    d = result.details
    # H = min(0.06 × 2,307.69 = 138.4614, 1,450 ÷ 26 = 55.7692) = 55.7692
    assert d["H"] == D(1450) / 26
    # CSA = 136.90 × (0.063 − 0.053) ÷ 0.063 + 0 = 21.7302
    assert d["CSA"] == D("136.90") * D("0.010") / D("0.063")
    # I = 26 × (2,307.69 − 0 − 55.7692 − 21.7302) = 57,984.9559
    i = 26 * (D("2307.69") - d["H"] - d["CSA"])
    assert d["I"] == i and cents(i) == D("57984.96")
    # bracket 54,345 – 108,680: T 0.19, K 2,717
    assert (d["T"], d["K"]) == (D("0.19"), D("2717"))
    # Y = 0.19 × 57,984.9559 − 2,717 − 0 − 0.14 × 18,952 (2,653.28) = 5,646.8616
    assert d["Y"] == D("0.19") * i - 2717 - D("0.14") * E and cents(d["Y"]) == D("5646.86")
    # ÷ 26 = 217.187… → 217.19
    assert result.per_period == D("217.19") and result.total == D("217.19")
    assert (result.code, result.jurisdiction, result.t2) == ("quebec_tax", "QC", d["Y"])
    assert entry(trace, "Y").formula == "Revenu Québec TP-1015.F — Y (annual Quebec tax)"
    assert entry(trace, "H").working == "min(0.06 × 2,307.69, 1,450.00 ÷ 26)"
    assert [e.variable for e in trace.step("provincial")] == [
        "G",
        "F",
        "H",
        "CSA",
        "I",
        "T",
        "K",
        "E",
        "Y",
        "Y/P",
    ]


def test_monthly_high_earner_with_tp1015_3_claims(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    # G 12,000, RPP F 500, QPP C 373.28 + QPP2 34.67; TP-1015.3: J 1,000 (annual deductions),
    # K1 200 (credits authorised), additional tax 25.00 per pay
    inputs = calc_input(
        "QC",
        periods=12,
        tcp=E,
        taxable=D("12000"),
        rpp=D("500"),
        extra={
            "quebec_annual_deductions": D("1000"),
            "quebec_authorised_credits": D("200"),
            "quebec_additional_tax": D("25.00"),
        },
    )
    result, _t = run(constants, inputs, qpp("373.28", "34.67"), a="0")
    d = result.details
    # H = min(0.06 × 12,000 = 720, 1,450 ÷ 12 = 120.8333) = 120.8333
    assert d["H"] == D(1450) / 12
    # CSA = 373.28 × 0.01 ÷ 0.063 + 34.67 = 59.2508 + 34.67 = 93.9208
    assert d["CSA"] == D("373.28") * D("0.010") / D("0.063") + D("34.67")
    # I = 12 × (12,000 − 500 − 120.8333 − 93.9208) − 1,000 = 134,422.9505
    assert d["F"] == D("500") and d["J"] == D("1000")
    assert cents(d["I"]) == D("134422.95")
    # top bracket: T 0.2575, K 10,465
    # Y = 0.2575 × 134,422.9505 − 10,465 − 200 − 2,653.28 = 21,295.6297 → ÷ 12 = 1,774.64
    assert (d["T"], d["K"], d["K1"]) == (D("0.2575"), D("10465"), D("200"))
    assert cents(d["Y"]) == D("21295.63")
    assert result.per_period == D("1774.64")
    # + the additional tax of the TP-1015.3: item 1,799.64
    assert result.additional == D("25.00") and result.total == D("1799.64")
    assert d["L"] == D("25.00")


def test_weekly_and_low_income(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    # Weekly G 3,000, C 184.76: H = min(180, 1,450 ÷ 52 = 27.8846); CSA = 29.3270
    # I = 52 × (3,000 − 27.8846 − 29.3270) = 153,024.9968; Y = 0.2575 × I − 10,465 − 2,653.28
    #   = 26,285.6567 → ÷ 52 = 505.493… → 505.49
    weekly, _t = run(
        constants,
        calc_input("QC", periods=52, tcp=E, taxable=D("3000")),
        qpp("184.76"),
        a="0",
    )
    assert cents(weekly.details["I"]) == D("153025.00")
    assert weekly.per_period == D("505.49")
    # Bi-weekly G 700: H = min(42.00, 55.7692) = 42.00; I = 26 × (700 − 42 − 5.6603) = 16,960.83
    # Y = 0.14 × 16,960.83 − 0.14 × 18,952 < 0 → 0
    low, _t = run(constants, calc_input("QC", tcp=E, taxable=D("700")), qpp("35.66"), a="0")
    assert low.details["H"] == D("42.00")
    assert (low.details["Y"], low.total) == (D(0), D(0))


def test_quebec_reads_its_own_income_not_the_federal_a(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    a, _t = run(constants, calc_input("QC", tcp=E, taxable=D("2307.69")), qpp("136.90"), a="0")
    b, _t = run(constants, calc_input("QC", tcp=E, taxable=D("2307.69")), qpp("136.90"), a="999999")
    assert a.per_period == b.per_period == D("217.19")


def test_no_quebec_tax_when_not_withheld_or_exempt(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    contractor, trace = run(
        constants, calc_input("QC", tcp=E, taxable=D("2307.69"), withhold_tax=False), qpp("0")
    )
    assert contractor.total == D(0) and contractor.code == "quebec_tax"
    assert entry(trace, "Y").note == "payroll.calc.tax_not_withheld"
    exempt, trace = run(
        constants, calc_input("QC", tcp=E, taxable=D("2307.69"), exempt=True), qpp("136.90")
    )
    assert exempt.total == D(0)
    assert entry(trace, "Y").note == "payroll.calc.provincial_td1_exempt"


def test_defaulted_tp1015_3_flagged_and_july_edition(seeded: Constants) -> None:
    constants = seeded[("QC", JULY)]
    result, trace = run(
        constants,
        calc_input("QC", tcp=E, taxable=D("2307.69"), defaulted=True, pay_date=JULY),
        qpp("136.90"),
        a="0",
    )
    assert result.per_period == D("217.19")
    assert entry(trace, "E").note == "people.td1.missing"
    assert entry(trace, "Y").edition == "T4127 July 2026"


def test_missing_quebec_figure_is_named(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    figures = dict(constants.provincial)
    del figures["worker_deduction_max"]
    with pytest.raises(PayrollError) as raised:
        run(replace(constants, provincial=figures), calc_input("QC", tcp=E), qpp("1"), a="0")
    assert "QC worker_deduction_max" in str(raised.value)


def test_items_use_the_quebec_tax_code(seeded: Constants) -> None:
    constants = seeded[("QC", JANUARY)]
    inputs = calc_input("QC", tcp=E, taxable=D("2307.69"))
    result, _trace = run(constants, inputs, qpp("136.90"), a="0")
    line = CalcResult(
        inputs=inputs, contributions=qpp("136.90"), federal=FederalTax(), provincial=result
    )
    assert ("statutory", "quebec_tax", D("217.19")) in line.items()
    assert all(code != "provincial_tax" for _k, code, _a in line.items())
