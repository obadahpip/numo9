"""N-04-T13 — Ontario specifics: surtax (V1), tax reduction (S), Ontario Health Premium (V2).

Acceptance (unit, fixtures): Ontario lines match hand-worked CRA T4127 Option 1 examples with
the seeded January 2026 edition — ON brackets 5.05 / 9.15 / 11.16 / 12.16 / 13.16 %, BPA 12,989,
surtax 20 % over 5,818 and 36 % over 7,446, tax reduction 300 (+ 554 per dependant), health
premium tiers 20,000 / 36,000 / 48,000 / 72,000 / 200,000. T2 = T4 + V1 + V2 − S; S is limited
to T4 + V1 and never reduces V2.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from numo9.payroll.models import PayrollError
from numo9.payroll.statutory.dto import cents
from tests.payroll_provincial_helpers import (
    JANUARY,
    Constants,
    calc_input,
    contributions,
    entry,
    run,
    seeded,
)

__all__ = ["seeded"]
pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

D = Decimal
BPA = D("12989")
K1P = D("0.0505") * BPA  # 655.9445


def k2p(periods: int, c: str, ei: str) -> Decimal:
    """0.0505 × (min(P × C × 0.0495 ÷ 0.0595, 3,519.45) + min(P × EI, 1,123.07))."""
    pension = min(periods * D(c) * D("0.0495") / D("0.0595"), D("3519.45"))
    return D("0.0505") * (pension + min(periods * D(ei), D("1123.07")))


def test_mid_income_health_premium_no_surtax_no_reduction(seeded: Constants) -> None:
    constants = seeded[("ON", JANUARY)]
    result, trace = run(constants, calc_input("ON", tcp=BPA))
    d = result.details
    # A 58,000 → second bracket: V 0.0915, KP 2,210
    # T4 = 0.0915 × 58,000 − 2,210 − 655.9445 − 0.0505 × 3,774.9116 (190.6330) = 2,250.4225
    assert (d["V"], d["KP"]) == (D("0.0915"), D("2210"))
    t4 = D("0.0915") * 58000 - 2210 - K1P - k2p(26, "129.30", "37.62")
    assert d["T4"] == t4 and cents(t4) == D("2250.42")
    # V1: T4 2,250.42 ≤ 5,818 → 0
    assert d["V1"] == D(0)
    # V2: 48,000 < A ≤ 72,000 → min(600, 450 + 0.25 × (58,000 − 48,000) = 2,950) = 600
    assert d["V2"] == D("600")
    assert entry(trace, "V2").working == "min(600.00, 450.00 + 0.25 × (58,000.00 − 48,000.00))"
    # S: 2 × 300 − 2,250.42 < 0 → 0
    assert d["S"] == D(0)
    # T2 = 2,250.4225 + 0 + 600 − 0 = 2,850.4225 → ÷ 26 = 109.631… → 109.63
    assert result.t2 == t4 + 600
    assert result.per_period == D("109.63")


def test_low_income_tax_reduction_and_dependants(seeded: Constants) -> None:
    constants = seeded[("ON", JANUARY)]
    contribs = contributions("46.91", "15.05")
    result, _t = run(constants, calc_input("ON", tcp=BPA), contribs, a="24000")
    d = result.details
    # T4 = 0.0505 × 24,000 − 0 − 655.9445 − 0.0505 × (26 × 46.91 × 0.0495 ÷ 0.0595 + 26 × 15.05)
    #    = 1,212 − 655.9445 − 71.0017 = 485.0538
    t4 = D("0.0505") * 24000 - K1P - k2p(26, "46.91", "15.05")
    assert d["T4"] == t4 and cents(t4) == D("485.05")
    # V2: 20,000 < A ≤ 36,000 → min(300, 0.06 × 4,000 = 240) = 240
    assert d["V2"] == D("240.00")
    # S = min(485.0538, 2 × 300 − 485.0538 = 114.9462) = 114.9462
    assert d["S"] == 600 - t4 and cents(d["S"]) == D("114.95")
    # T2 = 485.0538 + 240 − 114.9462 = 610.1076 → ÷ 26 = 23.465… → 23.47
    assert result.per_period == D("23.47")

    # One dependant: Y = 1 × 554; S = min(485.0538, 2 × (300 + 554) − 485.0538 = 1,222.9462)
    # = 485.0538 — the whole T4; V2 is not reduced: T2 = 240 → ÷ 26 = 9.23
    one, _t = run(
        constants,
        calc_input("ON", tcp=BPA, extra={"on_tax_reduction_dependants": D("1")}),
        contribs,
        a="24000",
    )
    assert one.details["Y"] == D("554")
    assert one.details["S"] == t4
    assert one.t2 == D("240.00") and one.per_period == D("9.23")


def test_high_income_surtax_and_maximum_premium(seeded: Constants) -> None:
    constants = seeded[("ON", JANUARY)]
    result, trace = run(
        constants,
        calc_input("ON", periods=12, tcp=BPA),
        contributions("400.00", "120.00"),
        a="250000",
    )
    d = result.details
    # A 250,000 → top bracket: V 0.1316, KP 8,076; K2P at both maxima:
    # 0.0505 × (3,519.45 + 1,123.07) = 234.44726
    assert d["K2P"] == D("234.44726")
    # T4 = 0.1316 × 250,000 − 8,076 − 655.9445 − 234.44726 = 23,933.60824
    assert d["T4"] == D("23933.60824")
    # V1 = 0.20 × (23,933.60824 − 5,818) + 0.36 × (23,933.60824 − 7,446)
    #    = 3,623.121648 + 5,935.5389664 = 9,558.6606144
    assert d["V1"] == D("9558.6606144")
    assert entry(trace, "V1").working == (
        "0.2 × max(0, 23,933.61 − 5,818.00) + 0.36 × max(0, 23,933.61 − 7,446.00)"
    )
    # V2: A > 200,000 → min(900, 750 + 0.25 × 50,000) = 900; S = 0 (T4 + V1 far above 600)
    assert (d["V2"], d["S"]) == (D("900"), D(0))
    # T2 = 23,933.60824 + 9,558.6606144 + 900 = 34,392.2688544 → ÷ 12 = 2,866.0224 → 2,866.02
    assert result.t2 == D("34392.2688544")
    assert result.per_period == D("2866.02")


def test_reduction_wipes_out_small_tax_but_not_below_zero(seeded: Constants) -> None:
    constants = seeded[("ON", JANUARY)]
    # A 16,000: T4 = 808 − 655.9445 − 0.0505 × (26 × 30 × 0.0495 ÷ 0.0595 + 26 × 10) = 106.1557;
    # S = min(106.1557, 600 − 106.1557) = 106.1557; V2 = 0 (A ≤ 20,000) → T2 = 0
    result, _t = run(
        constants, calc_input("ON", tcp=BPA), contributions("30.00", "10.00"), a="16000"
    )
    assert result.details["S"] == result.details["T4"]
    assert (result.details["V2"], result.t2, result.per_period) == (D(0), D(0), D(0))


@pytest.mark.parametrize(
    ("a", "premium"),
    [
        ("20000", "0"),  # at the first threshold: nothing
        ("25000", "300"),  # min(300, 0.06 × 5,000 = 300)
        ("36000", "300"),  # still tier 1: min(300, 0.06 × 16,000)
        ("36500", "330"),  # min(450, 300 + 0.06 × 500)
        ("50000", "600"),  # min(600, 450 + 0.25 × 2,000 = 950)
        ("48400", "550"),  # min(600, 450 + 0.25 × 400)
        ("73000", "750"),  # min(750, 600 + 0.25 × 1,000)
        ("72200", "650"),  # min(750, 600 + 0.25 × 200)
        ("200000", "750"),  # tier 4 up to and including 200,000
        ("200400", "850"),  # min(900, 750 + 0.25 × 400)
        ("1000000", "900"),
    ],
)
def test_health_premium_tiers(seeded: Constants, a: str, premium: str) -> None:
    result, _t = run(seeded[("ON", JANUARY)], calc_input("ON", tcp=BPA), a=a)
    assert result.details["V2"] == D(premium)


@pytest.mark.parametrize(
    ("t4", "v1"),
    [
        ("5818", "0"),
        ("6818", "200"),  # 0.20 × 1,000
        ("7446", "325.6"),  # 0.20 × 1,628
        ("8446", "885.6"),  # 0.20 × 2,628 + 0.36 × 1,000
    ],
)
def test_surtax_thresholds(seeded: Constants, t4: str, v1: str) -> None:
    from numo9.payroll.statutory.provincial import specifics
    from numo9.payroll.statutory.provincial.common import Work
    from numo9.payroll.statutory.trace import Trace
    from tests.payroll_provincial_helpers import federal

    constants = seeded[("ON", JANUARY)]
    work = Work(calc_input("ON"), constants, contributions(), federal("0"), Trace())
    assert specifics.surtax(work, D(t4)) == D(v1)


def test_missing_ontario_figure_is_named(seeded: Constants) -> None:
    constants = seeded[("ON", JANUARY)]
    figures = dict(constants.provincial)
    del figures["tax_reduction_basic"]
    with pytest.raises(PayrollError) as raised:
        run(replace(constants, provincial=figures), calc_input("ON", tcp=BPA))
    assert raised.value.error_dict["edition"][0].code == "payroll.constants.missing"
    assert "ON tax_reduction_basic" in str(raised.value)


def test_other_provinces_have_no_ontario_items(seeded: Constants) -> None:
    result, trace = run(seeded[("AB", JANUARY)], calc_input("AB", tcp=D("22769")), a="250000")
    assert not {"V1", "V2", "S"} & set(result.details)
    assert trace.get("V2", "provincial") is None
