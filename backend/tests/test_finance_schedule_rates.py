"""FN-02-T04 — periodic-rate converter: (1 + j/m)^(m/p) − 1 in Decimal to 28 digits; the
semi-annual mortgage rate and every other fixture rate exact; simple and daily cases."""

from __future__ import annotations

from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.finance.schedule import (
    Compounding,
    PaymentFrequency,
    daily_rate,
    periodic_rate,
)
from tests import loan_reference_calculators as ref

LOANS = ref.FIXTURES


def fixture(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((LOANS / f"{name}.yaml").read_text(encoding="utf-8"))
    return data


def test_semi_annual_mortgage_rate_is_exact() -> None:
    data = fixture("mortgage_semi_annual")
    rate = periodic_rate(Decimal("0.0479"), Compounding.SEMI_ANNUAL, PaymentFrequency.MONTHLY)
    assert rate == Decimal(data["expected"]["periodic_rates"][0])
    assert str(rate) == "0.003952406455044746326861574681"
    assert len(rate.as_tuple().digits) == 28


@pytest.mark.parametrize("path", sorted(LOANS.glob("*.yaml")), ids=lambda p: p.stem)
def test_every_fixture_rate_is_exact(path: Path) -> None:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    terms = data["terms"]
    nominals = [terms["nominal_rate"]] + [
        e["nominal_rate"] for e in data["events"] if e["kind"] == "rate_change"
    ]
    if terms["payment_type"] == "line_of_credit":
        got = [daily_rate(Decimal(j)) for j in nominals]
    else:
        got = [
            periodic_rate(Decimal(j), terms["compounding"], terms["payment_frequency"])
            for j in nominals
        ]
    assert got == [Decimal(r) for r in data["expected"]["periodic_rates"]]


@pytest.mark.parametrize(
    ("j", "compounding", "frequency", "expected"),
    [
        ("0.0699", "monthly", "monthly", "0.005825"),  # m = p: j/m exactly
        ("0.0825", "monthly", "quarterly", "0.020767121826171875"),  # whole power, exact
        ("0.06", "annual", "annual", "0.06"),
        ("0.12", "simple", "monthly", "0.01"),  # simple: j/p
        ("0.13", "simple", "weekly", "0.0025"),
        ("0.0365", "simple", "bi_weekly", "0.001403846153846153846153846154"),
        ("0", "semi_annual", "monthly", "0"),
        ("0.05", "annual", "monthly", "0.004074123783648301605419602672"),  # 1.05^(1/12) − 1
        ("0.05", "semi_annual", "bi_weekly", "0.001901236800867836319446242087"),
        ("0.0745", "daily", "monthly", "0.006227007529397016393267924725"),
    ],
)
def test_conversions(j: str, compounding: str, frequency: str, expected: str) -> None:
    assert periodic_rate(Decimal(j), compounding, frequency) == Decimal(expected)


@pytest.mark.parametrize("compounding", [c.value for c in Compounding])
@pytest.mark.parametrize("frequency", [f.value for f in PaymentFrequency])
def test_matches_the_independent_reference_root(compounding: str, frequency: str) -> None:
    """Every compounding × frequency pair equals calculator A of the fixtures (exact rationals,
    integer Newton roots) rounded to 28 digits."""
    for j in ("0.0001", "0.0479", "0.0699", "0.125", "0.2499"):
        expected = ref.rate_a(j, compounding, frequency)
        assert Fraction(periodic_rate(j, compounding, frequency)) == expected, j


def test_fractional_powers_against_an_independent_root() -> None:
    """(1 + i)^p must give back (1 + j/m)^m to the precision held."""
    for comp in ("semi_annual", "annual", "daily"):
        for freq in ("weekly", "bi_weekly", "semi_monthly", "monthly"):
            i = periodic_rate("0.0479", comp, freq)
            m = Compounding(comp).per_year
            p = PaymentFrequency(freq).per_year
            assert m is not None
            with localcontext() as ctx:
                ctx.prec = 60
                assert abs((1 + i) ** p - (1 + Decimal("0.0479") / m) ** m) < Decimal("1e-24")


def test_daily_rate_is_actual_over_365() -> None:
    assert daily_rate(Decimal("0.0745")) == Decimal("0.0002041095890410958904109589041")
    assert daily_rate(Decimal("0.073")) == Decimal("0.0002")
    assert daily_rate("0") == 0


def test_result_does_not_depend_on_the_callers_context() -> None:
    expected = periodic_rate("0.0479", "semi_annual", "monthly")
    with localcontext() as ctx:
        ctx.prec = 6
        assert periodic_rate("0.0479", "semi_annual", "monthly") == expected
        assert periodic_rate("0.0715", "monthly", "monthly") == Decimal(
            "0.005958333333333333333333333333"
        )


def test_bad_input_is_refused_plainly() -> None:
    with pytest.raises(ValueError, match="can't be negative"):
        periodic_rate("-0.01", "monthly", "monthly")
    with pytest.raises(TypeError, match="not a float"):
        periodic_rate(0.05, "monthly", "monthly")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must be a number"):
        periodic_rate("NaN", "monthly", "monthly")
    with pytest.raises(ValueError):
        periodic_rate("0.05", "fortnightly", "monthly")
    with pytest.raises(ValueError):
        periodic_rate("0.05", "monthly", "daily")


def test_enums_cover_the_card() -> None:
    assert {c.value for c in Compounding} == {"monthly", "semi_annual", "annual", "daily", "simple"}
    assert [f.per_year for f in PaymentFrequency] == [52, 26, 24, 12, 4, 1]
    assert Compounding.SIMPLE.per_year is None
