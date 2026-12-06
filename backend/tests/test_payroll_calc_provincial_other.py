"""N-04-T15 — other province specifics as data (MB, NS, NL, YT, PE, AB, NB, SK).

Acceptance (unit, fixtures): hand-worked CRA T4127 Option 1 examples with the seeded January
2026 edition —

- Manitoba *BPAMB*: 15,780 phased out between net income 200,000 and 400,000;
- Yukon *BPAYT*: 16,452 → 14,829 between 181,440 and 258,482 (the federal shape), with *K4P*;
- Alberta *K5P* = ((K1P + K2P) − 4,896) × 0.25;
- *LCP* (MB 15 % max 1,800; NB / NS 20 % max 2,000; SK 17.5 % max 875);
- NS, NL, PE: T4127 January 2026 has no surtax, low-income reduction or income-tested basic
  amount for them — the seeded edition carries none, and an edition that does carry such figures
  (``surtax_*``, ``low_income_*``) gets them applied with no code change.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from numo9.payroll.statutory.dto import FederalTax, cents
from numo9.payroll.statutory.provincial import provincial_tax
from numo9.payroll.statutory.trace import Trace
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
#: K2P at both maxima: min(…, 3,519.45) + min(…, 1,123.07) = 4,642.52
MAXED = D("3519.45") + D("1123.07")
SPECIFIC = {"V1", "V2", "S", "LCP", "K5P", "BPAP"}


def test_manitoba_basic_amount_phased_out(seeded: Constants) -> None:
    constants = seeded[("MB", JANUARY)]
    # NI 300,000: BPAMB = 15,780 − (300,000 − 200,000) × (15,780 − 0) ÷ (400,000 − 200,000)
    #   = 7,890.00
    result, trace = run(
        constants,
        calc_input("MB", periods=12, tcp=D("15780")),
        contributions("400.00", "120.00"),
        a="300000",
    )
    d = result.details
    assert d["BPAP"] == D("7890.00") and d["TCP"] == D("7890.00")
    assert entry(trace, "TCP").working == "BPAP 7,890.00 (claim 15,780.00)"
    # T4 = 0.174 × 300,000 − 5,567 − 0.108 × 7,890 − 0.108 × 4,642.52
    #    = 52,200 − 5,567 − 852.12 − 501.39216 = 45,279.48784 → ÷ 12 = 3,773.29
    assert d["K1P"] == D("852.12")
    assert d["T4"] == D("45279.48784") and result.per_period == D("3773.29")
    # NI 450,000 ≥ 400,000: BPAMB = 0 → K1P 0
    top, _t = run(
        constants,
        calc_input("MB", periods=12, tcp=D("15780")),
        contributions("400.00", "120.00"),
        a="450000",
    )
    assert (top.details["BPAP"], top.details["K1P"]) == (D(0), D(0))
    # T4 = 0.174 × 450,000 − 5,567 − 501.39216 = 72,231.60784 → ÷ 12 = 6,019.30
    assert top.per_period == D("6019.30")
    # NI at or below 200,000: the full amount (no change to the generic example)
    low, _t = run(constants, calc_input("MB", tcp=D("15780")))
    assert low.details["BPAP"] == D("15780") and low.per_period == D("167.93")


def test_manitoba_phase_out_uses_the_federal_ni(seeded: Constants) -> None:
    constants = seeded[("MB", JANUARY)]
    trace = Trace(constants.edition_id, constants.edition_name)
    # A 190,000 but NI 250,000 (A + prescribed-zone deduction HD): BPAMB from NI
    # = 15,780 − 50,000 × 15,780 ÷ 200,000 = 11,835.00
    result = provincial_tax(
        calc_input("MB", periods=12, tcp=D("15780")),
        constants,
        contributions("400.00", "120.00"),
        FederalTax(a=D("190000"), ni=D("250000")),
        trace,
    )
    assert result.details["NI"] == D("250000") and result.details["TCP"] == D("11835.00")


def test_a_claim_other_than_the_basic_amount_is_kept(seeded: Constants) -> None:
    constants = seeded[("MB", JANUARY)]
    result, _t = run(
        constants,
        calc_input("MB", periods=12, tcp=D("21000")),
        contributions("400.00", "120.00"),
        a="300000",
    )
    assert result.details["TCP"] == D("21000") and "BPAP" not in result.details


def test_yukon_basic_amount_follows_the_federal_shape(seeded: Constants) -> None:
    constants = seeded[("YT", JANUARY)]
    # NI 200,000: BPAYT = 16,452 − (200,000 − 181,440) × (16,452 − 14,829) ÷ (258,482 − 181,440)
    #   = 16,452 − 18,560 × 1,623 ÷ 77,042 = 16,452 − 390.99 = 16,061.01
    result, _t = run(
        constants,
        calc_input("YT", periods=12, tcp=D("16452"), defaulted=True),
        contributions("400.00", "120.00"),
        a="200000",
    )
    d = result.details
    assert d["BPAP"] == D("16061.01")
    # bracket 181,440 – 500,000: V 0.128, KP 7,193
    # T4 = 0.128 × 200,000 − 7,193 − 0.064 × 16,061.01 − 0.064 × 4,642.52 − 0.064 × 1,501
    #    = 25,600 − 7,193 − 1,027.90464 − 297.12128 − 96.064 = 16,985.91008 → ÷ 12 = 1,415.49
    assert (d["K1P"], d["K2P"], d["K4P"]) == (D("1027.90464"), D("297.12128"), D("96.064"))
    assert d["T4"] == D("16985.91008") and result.per_period == D("1415.49")
    # NI past 258,482: the minimum 14,829
    top, _t = run(
        constants,
        calc_input("YT", periods=12, tcp=D("16452")),
        contributions("400.00", "120.00"),
        a="300000",
    )
    assert top.details["BPAP"] == D("14829")


def test_alberta_supplemental_credit(seeded: Constants) -> None:
    constants = seeded[("AB", JANUARY)]
    # TD1AB claim 70,000 (large credits): K1P = 0.08 × 70,000 = 5,600;
    # K2P = 0.08 × 3,774.9116 = 301.9929 (generic scenario)
    # K5P = ((5,600 + 301.9929) − 4,896) × 0.25 = 251.4982
    result, trace = run(constants, calc_input("AB", tcp=D("70000")), a="120000")
    d = result.details
    k2p = d["K2P"]
    assert d["K5P"] == (D("5600") + k2p - D("4896")) * D("0.25")
    assert cents(d["K5P"]) == D("251.50")
    assert entry(trace, "K5P").working == "max(0, (5,600.00 + 301.99 − 4,896.00) × 0.25)"
    # A 120,000 → bracket 61,200 – 154,259: V 0.10, KP 1,224
    # T4 = 12,000 − 1,224 − 5,600 − 301.9929 − 251.4982 = 4,622.5088 → ÷ 26 = 177.789 → 177.79
    assert d["T4"] == D("12000") - 1224 - 5600 - k2p - d["K5P"]
    assert result.per_period == D("177.79")
    # With the basic amount only, K1P + K2P = 2,123.51 < 4,896 → K5P = 0
    basic, _t = run(constants, calc_input("AB", tcp=D("22769")))
    assert basic.details["K5P"] == D(0)


@pytest.mark.parametrize(
    ("province", "shares", "lcp", "per"),
    [
        # SK: min(875, 0.175 × 3,000 = 525) = 525; T2 = 3,738.0793 − 525 = 3,213.0793 → 123.58
        ("SK", "3000", "525.000", "123.58"),
        # SK: min(875, 0.175 × 10,000 = 1,750) = 875; T2 = 2,863.0793 → 110.12
        ("SK", "10000", "875", "110.12"),
        # MB: min(1,800, 0.15 × 5,000 = 750) = 750; T2 = 4,366.0695 − 750 = 3,616.0695 → 139.08
        ("MB", "5000", "750.00", "139.08"),
        # NB: min(2,000, 0.20 × 20,000) = 2,000; T2 = 4,145.9343 − 2,000 = 2,145.9343 → 82.54
        ("NB", "20000", "2000", "82.54"),
        # NS: min(2,000, 0.20 × 1,000 = 200) = 200; T2 = 5,427.8877 − 200 = 5,227.8877 → 201.07
        ("NS", "1000", "200.00", "201.07"),
    ],
)
def test_labour_sponsored_funds_credit(
    seeded: Constants, province: str, shares: str, lcp: str, per: str
) -> None:
    constants = seeded[(province, JANUARY)]
    result, _t = run(
        constants,
        calc_input(
            province,
            tcp=constants.provincial_bpa,
            extra={"lsvcc_provincial": D(shares)},
        ),
    )
    assert result.details["LCP"] == D(lcp)
    assert result.t2 == result.details["T4"] - D(lcp)
    assert result.per_period == D(per)


def test_lcp_falls_back_to_the_federal_lsvcc_amount(seeded: Constants) -> None:
    constants = seeded[("SK", JANUARY)]
    inputs = calc_input("SK", tcp=D("19491"))
    inputs = replace(inputs, deductions=replace(inputs.deductions, lsvcc=D("3000")))
    result, _t = run(constants, inputs)
    assert result.details["LCP"] == D("525.000")


def test_no_lcp_where_the_province_has_none(seeded: Constants) -> None:
    constants = seeded[("AB", JANUARY)]
    result, _t = run(
        constants, calc_input("AB", tcp=D("22769"), extra={"lsvcc_provincial": D("5000")})
    )
    assert "LCP" not in result.details


@pytest.mark.parametrize("province", ["NS", "NL", "PE"])
def test_seeded_edition_has_no_items_for_ns_nl_pe(seeded: Constants, province: str) -> None:
    constants = seeded[(province, JANUARY)]
    result, _t = run(constants, calc_input(province, tcp=constants.provincial_bpa), a="250000")
    assert not SPECIFIC & set(result.details)
    assert result.t2 == result.details["T4"]


def test_a_surtax_in_the_edition_applies_to_any_province(seeded: Constants) -> None:
    constants = seeded[("PE", JANUARY)]
    figures = {
        **constants.provincial,
        "surtax_threshold_1": D("4000"),
        "surtax_rate_1": D("0.10"),
    }
    result, _t = run(replace(constants, provincial=figures), calc_input("PE", tcp=D("14250")))
    # PE generic T4 4,777.2334 (T12 example); V1 = 0.10 × (4,777.2334 − 4,000) = 77.7233
    # T2 = 4,854.9567 → ÷ 26 = 186.729… → 186.73
    assert result.details["V1"] == D("0.10") * (result.details["T4"] - 4000)
    assert result.per_period == D("186.73")


def test_a_low_income_reduction_in_the_edition_applies(seeded: Constants) -> None:
    constants = seeded[("NS", JANUARY)]
    figures = {
        **constants.provincial,
        "low_income_reduction": D("300"),
        "low_income_threshold": D("15000"),
        "low_income_rate": D("0.05"),
    }
    # A 18,000, C 35.00, EI 11.28: T4 = 0.0879 × 18,000 − 0.0879 × 11,744 − 0.0879 ×
    #   (26 × 35 × 0.0495 ÷ 0.0595 + 26 × 11.28) = 1,582.20 − 1,032.2976 − 92.3248 = 457.5776
    # S = min(457.5776, 300 − (18,000 − 15,000) × 0.05 = 150) = 150 → T2 = 307.5776 → 11.83
    result, _t = run(
        replace(constants, provincial=figures),
        calc_input("NS", tcp=D("11744")),
        contributions("35.00", "11.28"),
        a="18000",
    )
    assert cents(result.details["T4"]) == D("457.58")
    assert result.details["S"] == D("150.00")
    assert result.per_period == D("11.83")
