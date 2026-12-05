"""G-08-T08 — step 6: provincial tax per allocation (small and general rates, each province's own
business limit)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.corptax.rates import period_rate
from numo9.corptax.steps import LimitTerms, ProvincialSteps, provincial_steps

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


def provincial(
    income: str, allocations: list[tuple[str, str]], *, ccpc: bool = True
) -> ProvincialSteps:
    pairs = [(p, D(v)) for p, v in allocations]
    rates = {
        p: (period_rate(p, "small_business", START, END), period_rate(p, "general", START, END))
        for p, _v in pairs
    }
    return provincial_steps(
        D(income), ccpc=ccpc, allocations=pairs, rates=rates, terms=LimitTerms()
    )


def test_ontario_only_with_the_july_rate_change() -> None:
    steps = provincial("170000.00", [("ON", "100")])
    (on,) = steps.provinces
    assert (on.allocated_income, on.small_income, on.general_income) == (
        D("170000.00"),
        D("170000.00"),
        D("0.00"),
    )
    assert on.total == steps.total == D("4583.01")
    assert on.as_dict()["small_business"]["rate"] == "2.6959"


def test_multi_province_fixture() -> None:
    steps = provincial("170000.00", [("ON", "70"), ("QC", "30")])
    on, qc = steps.provinces
    assert (on.allocated_income, qc.allocated_income) == (D("119000.00"), D("51000.00"))
    assert (on.total, qc.total) == (D("3208.11"), D("1632.00"))
    assert steps.total == D("4840.11")


def test_each_province_uses_its_own_limit() -> None:
    steps = provincial("700000.00", [("ON", "50"), ("NS", "50")])
    on, ns = steps.provinces
    assert (on.small_income, on.general_income) == (D("250000.00"), D("100000.00"))
    assert (on.small_tax, on.general_tax) == (D("6739.73"), D("11500.00"))
    assert (ns.limit, ns.small_income, ns.general_income) == (
        D("700000.00"),
        D("350000.00"),
        D("0.00"),
    )
    assert ns.small_tax == D("5250.00")
    assert steps.total == D("23489.73")
    (sk,) = provincial("600000.00", [("SK", "100")]).provinces
    assert (sk.small_income, sk.total) == (D("600000.00"), D("6000.00"))


def test_rounding_cent_goes_to_the_last_province_and_non_ccpc() -> None:
    steps = provincial("100.01", [("ON", "33.33"), ("QC", "33.33"), ("AB", "33.34")])
    assert sum((p.allocated_income for p in steps.provinces), D(0)) == D("100.01")
    non = provincial("170000.00", [("ON", "70"), ("QC", "30")], ccpc=False)
    on, qc = non.provinces
    assert (on.small_income, on.general_tax, qc.general_tax) == (
        D("0.00"),
        D("13685.00"),
        D("5865.00"),
    )
