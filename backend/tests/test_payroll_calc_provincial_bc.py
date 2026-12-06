"""N-04-T14 — British Columbia specifics: tax reduction (S).

Acceptance (unit, fixtures): BC lines match hand-worked CRA T4127 Option 1 examples with the
seeded January 2026 edition — S = lesser of T4 and 575 for A ≤ 25,570; lesser of T4 and
575 − (A − 25,570) × 3.56 % above it (0 from about 41,722); T2 = T4 − S. (The seeded BC brackets
— 5.06 % to 49,279, then 7.7 % with KP 1,301 — and BPA 12,932 are the 2025 figures carried
forward, flagged in the edition; the formula reads whatever the edition holds.)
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
BPA = D("12932")
K1P = D("0.0506") * BPA  # 654.3592


def k2p(periods: int, c: str, ei: str) -> Decimal:
    """0.0506 × (min(P × C × 0.0495 ÷ 0.0595, 3,519.45) + min(P × EI, 1,123.07))."""
    pension = min(periods * D(c) * D("0.0495") / D("0.0595"), D("3519.45"))
    return D("0.0506") * (pension + min(periods * D(ei), D("1123.07")))


def test_below_threshold_reduction_is_the_basic_amount(seeded: Constants) -> None:
    constants = seeded[("BC", JANUARY)]
    # Claim code 0 (TCP 0) so that T4 exceeds the reduction. A 25,000 ≤ 25,570:
    # T4 = 0.0506 × 25,000 − 0 − 0 − 0.0506 × (26 × 49.20 × 0.0495 ÷ 0.0595 + 26 × 15.67)
    #    = 1,265 − 74.4644 = 1,190.5356
    result, trace = run(
        constants, calc_input("BC", tcp=D(0)), contributions("49.20", "15.67"), a="25000"
    )
    t4 = D("0.0506") * 25000 - k2p(26, "49.20", "15.67")
    assert result.details["T4"] == t4 and cents(t4) == D("1190.54")
    # S = min(1,190.5356, 575) = 575
    assert result.details["S"] == D("575")
    assert entry(trace, "S").working == "min(1,190.54, 575.00)"
    # T2 = 1,190.5356 − 575 = 615.5356 → ÷ 26 = 23.674… → 23.67
    assert result.t2 == t4 - 575 and result.per_period == D("23.67")


def test_reduction_limited_to_t4(seeded: Constants) -> None:
    constants = seeded[("BC", JANUARY)]
    # A 24,000, BPA claimed: T4 = 1,214.40 − 654.3592 − 0.0506 × (1,014.6751 + 391.30) = 488.8985
    result, _t = run(
        constants, calc_input("BC", tcp=BPA), contributions("46.91", "15.05"), a="24000"
    )
    t4 = D("0.0506") * 24000 - K1P - k2p(26, "46.91", "15.05")
    assert result.details["T4"] == t4 and cents(t4) == D("488.90")
    # S = min(488.8985, 575) = T4 → T2 = 0
    assert result.details["S"] == t4
    assert (result.t2, result.per_period) == (D(0), D(0))


def test_reduction_phases_out_above_the_threshold(seeded: Constants) -> None:
    constants = seeded[("BC", JANUARY)]
    # A 30,000: T4 = 1,518 − 654.3592 − 0.0506 × (26 × 59.31 × 0.0495 ÷ 0.0595 + 26 × 18.81)
    #   = 1,518 − 654.3592 − 89.6607 = 773.9801
    result, trace = run(
        constants, calc_input("BC", tcp=BPA), contributions("59.31", "18.81"), a="30000"
    )
    t4 = D("0.0506") * 30000 - K1P - k2p(26, "59.31", "18.81")
    assert result.details["T4"] == t4 and cents(t4) == D("773.98")
    # S = min(773.9801, 575 − (30,000 − 25,570) × 0.0356 = 575 − 157.708 = 417.292) = 417.292
    assert result.details["S"] == D("417.292")
    assert entry(trace, "S").working == (
        "min(773.98, max(0, 575.00 − (30,000.00 − 25,570.00) × 0.0356))"
    )
    # T2 = 773.9801 − 417.292 = 356.6881 → ÷ 26 = 13.718… → 13.72
    assert result.per_period == D("13.72")


def test_no_reduction_at_higher_income(seeded: Constants) -> None:
    constants = seeded[("BC", JANUARY)]
    # A 58,000 → second bracket: V 0.077, KP 1,301
    # T4 = 0.077 × 58,000 − 1,301 − 654.3592 − 0.0506 × 3,774.9116 (191.0105) = 2,319.6303
    # S: 575 − (58,000 − 25,570) × 0.0356 < 0 → 0; T2 = T4 → ÷ 26 = 89.216… → 89.22
    result, _t = run(constants, calc_input("BC", tcp=BPA))
    t4 = D("0.077") * 58000 - 1301 - K1P - k2p(26, "129.30", "37.62")
    assert result.details["T4"] == t4 and result.details["S"] == D(0)
    assert result.per_period == D("89.22")


def test_missing_bc_figure_is_named(seeded: Constants) -> None:
    constants = seeded[("BC", JANUARY)]
    figures = dict(constants.provincial)
    del figures["tax_reduction_threshold"]
    with pytest.raises(PayrollError) as raised:
        run(replace(constants, provincial=figures), calc_input("BC", tcp=BPA))
    assert "BC tax_reduction_threshold" in str(raised.value)


def test_bc_has_no_ontario_items(seeded: Constants) -> None:
    result, _t = run(seeded[("BC", JANUARY)], calc_input("BC", tcp=BPA), a="250000")
    assert "V1" not in result.details and "V2" not in result.details
    assert result.details["S"] == D(0)
