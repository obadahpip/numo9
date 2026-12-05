"""G-08-T07 — step 5: federal tax with the small business deduction up to the business limit
(shared, reduced, short-year pro-ration) and the general rate on the rest — to the dollar."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.corptax.rates import period_rate
from numo9.corptax.steps import FederalSteps, LimitTerms, federal_steps

pytestmark = pytest.mark.django_db
D = Decimal


def federal(
    income: str, *, ccpc: bool = True, terms: LimitTerms | None = None, year: int = 2026
) -> FederalSteps:
    start, end = dt.date(year, 1, 1), dt.date(year, 12, 31)
    return federal_steps(
        D(income),
        ccpc=ccpc,
        small=period_rate("CA", "small_business", start, end),
        general=period_rate("CA", "general", start, end),
        terms=terms or LimitTerms(),
    )


def test_t2_fixture_federal_tax() -> None:
    steps = federal("170000.00")
    assert (steps.limit, steps.small_income, steps.general_income) == (
        D("500000.00"),
        D("170000.00"),
        D("0.00"),
    )
    assert steps.total == D("15300.00")
    body = steps.as_dict()
    assert body["small_business"]["rate"] == "9" and body["total"] == "15300.00"


def test_above_the_limit_is_taxed_at_the_general_rate() -> None:
    steps = federal("600000.00")
    assert (steps.small_tax, steps.general_tax, steps.total) == (
        D("45000.00"),
        D("15000.00"),
        D("60000.00"),
    )


def test_non_ccpc_has_no_small_business_deduction() -> None:
    steps = federal("170000.00", ccpc=False)
    assert (steps.limit, steps.small_income, steps.total) == (D("0.00"), D("0.00"), D("25500.00"))


def test_short_year_pro_rates_the_limit_by_days() -> None:
    steps = federal("300000.00", terms=LimitTerms(days=184, is_short=True))
    assert steps.limit == D("252054.79")  # 500,000 × 184 / 365
    assert steps.small_tax == D("22684.93") and steps.general_tax == D("7191.78")
    assert steps.total == D("29876.71")
    assert steps.as_dict()["terms"]["fraction"] == "184/365"
    leap = federal("600000.00", terms=LimitTerms(days=366, is_short=False))
    assert leap.limit == D("500000.00")


def test_shared_and_reduced_limit() -> None:
    assert federal("600000.00", terms=LimitTerms(share=D("40"))).limit == D("200000.00")
    reduced = federal("600000.00", terms=LimitTerms(reduction=D("25")))
    assert reduced.limit == D("375000.00")
    assert reduced.total == D("33750.00") + D("33750.00")  # 375,000 × 9 % + 225,000 × 15 %
    assert federal("0.00").total == D("0.00")
