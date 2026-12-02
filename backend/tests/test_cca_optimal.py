"""I-03-T13 — "Optimal to zero tax": claim = min(max, NI before CCA) in the class order.
NI 500 → claim 500, NI 0."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from numo9.assets.cca_claims import impact, optimal, optimal_claims, optimal_for_class
from numo9.assets.models import CCAPool

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500

D = Decimal


def pools(*maxes: str) -> list[CCAPool]:
    return [
        CCAPool(class_no=str(8 + i), max_cca=D(m), claim=D("0"), sort_key=i)
        for i, m in enumerate(maxes)
    ]


@pytest.mark.django_db
def test_ni_500_claims_500_and_ni_after_is_zero() -> None:
    books = org_with_chart()
    ni_500(books)
    full_claim_pools(books)
    claims = optimal(books, 2026)
    assert claims == {"8": D("500.00"), "10": D("0.00")}
    result = impact(books, 2026, claims)
    assert (result.claim, result.ni_after_cca, result.carry_forward) == (
        D("500.00"),
        D("0.00"),
        D("0.00"),
    )
    # The selected class order decides which class claims first.
    assert optimal(books, 2026, order=["10", "8"]) == {"10": D("500.00"), "8": D("0.00")}


def test_no_income_claims_nothing_and_big_income_claims_the_maximum() -> None:
    assert optimal_claims(D("-200"), pools("1000", "800")) == {"8": D("0"), "9": D("0")}
    assert optimal_claims(D("0"), pools("1000")) == {"8": D("0")}
    assert optimal_claims(D("5000"), pools("1000", "800")) == {"8": D("1000"), "9": D("800")}
    assert optimal_claims(D("1200"), pools("1000", "800")) == {"8": D("1000"), "9": D("200")}


def test_row_button_takes_what_the_other_rows_leave() -> None:
    rows = pools("1000", "800")
    assert optimal_for_class(D("500"), rows, "9", {"8": D("300")}) == D("200.00")
    assert optimal_for_class(D("500"), rows, "9", {"8": D("1000")}) == D("0.00")
    assert optimal_for_class(D("5000"), rows, "8", {"9": D("0")}) == D("1000.00")


@given(
    ni=st.decimals(min_value=-(10**6), max_value=10**7, places=2),
    maxes=st.lists(st.decimals(min_value=0, max_value=10**6, places=2), min_size=1, max_size=5),
)
def test_optimal_never_exceeds_max_and_reaches_zero_when_it_can(
    ni: Decimal, maxes: list[Decimal]
) -> None:
    rows = [CCAPool(class_no=str(8 + i), max_cca=m, sort_key=i) for i, m in enumerate(maxes)]
    claims = optimal_claims(ni, rows)
    assert all(D("0") <= claims[p.class_no] <= p.max_cca for p in rows)
    total = sum(claims.values(), D("0"))
    assert total == min(max(D("0"), ni), sum(maxes, D("0")))
