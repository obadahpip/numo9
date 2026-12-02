"""I-03-T12 — impact service: NI before CCA from the tax book (K-07), NI after, loss created or
increased, carry-forward. NI 500, claim 1,800 → (1,300), carry-forward 1,300."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from numo9.assets.cca_claims import impact, impact_of
from numo9.assets.models import CCAPool

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, journal, ni_500

D = Decimal


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    ni_500(books)
    return books


@pytest.mark.django_db
def test_full_claim_turns_500_into_a_1300_loss_carried_forward(org: Any) -> None:
    full_claim_pools(org)
    result = impact(org, 2026)
    assert (result.ni_before_cca, result.max_cca, result.claim) == (
        D("500.00"),
        D("1800.00"),
        D("1800.00"),
    )
    assert result.ni_after_cca == D("-1300.00")
    assert (result.loss_created, result.loss_increased, result.carry_forward) == (
        D("1300.00"),
        D("0.00"),
        D("1300.00"),
    )
    assert result.loss_effect == "creates"
    assert result.ucc_carried_forward == D("10866.67") and result.unclaimed == D("0.00")
    assert result.claims == (("8", D("1000.00")), ("10", D("800.00")))


@pytest.mark.django_db
def test_live_claims_nothing_saved(org: Any) -> None:
    full_claim_pools(org)
    result = impact(org, 2026, {"8": D("500"), "10": D("0")})
    assert (result.claim, result.ni_after_cca, result.carry_forward) == (
        D("500.00"),
        D("0.00"),
        D("0.00"),
    )
    assert result.loss_effect == "none" and result.unclaimed == D("1300.00")
    assert impact(org, 2026).claim == D("1800.00")  # the pools are unchanged


@pytest.mark.django_db
def test_tax_book_only_accounting_amortization_ignored_both_added_back(org: Any) -> None:
    full_claim_pools(org)
    # Book amortization of an I-02 run: accounting book only — not in the tax book at all.
    journal(org, [("6500", "400.00", "0"), ("1621", "0", "400.00")], book="accounting")
    # Amortization posted to both books (a manual journal): in the tax book, added back.
    journal(org, [("6500", "300.00", "0"), ("1621", "0", "300.00")])
    # Outside the tax year: ignored.
    journal(
        org,
        [("1010", "999.00", "0"), ("4000", "0", "999.00")],
        date=dt.date(2027, 1, 1),
    )
    result = impact(org, 2026)
    assert result.net_income == D("200.00")
    assert result.book_amortization == D("300.00")
    assert result.ni_before_cca == D("500.00")


@pytest.mark.django_db
def test_loss_year_claim_increases_the_loss() -> None:
    books = org_with_chart("Loss Year Ltd.")
    journal(books, [("6080", "200.00", "0"), ("1010", "0", "200.00")])
    full_claim_pools(books)
    result = impact(books, 2026)
    assert (result.ni_before_cca, result.ni_after_cca) == (D("-200.00"), D("-2000.00"))
    assert (result.loss_before, result.loss_created, result.loss_increased) == (
        D("200.00"),
        D("0.00"),
        D("1800.00"),
    )
    assert result.carry_forward == D("2000.00") and result.loss_effect == "increases"


money = st.decimals(min_value=-(10**7), max_value=10**7, places=2)


@given(
    ni=money,
    maxes=st.lists(st.decimals(min_value=0, max_value=10**6, places=2), max_size=4),
    share=st.fractions(min_value=0, max_value=1),
)
def test_identities(ni: Decimal, maxes: list[Decimal], share: Any) -> None:
    pools = [
        CCAPool(class_no=str(8 + i), max_cca=m, claim=(m * share.numerator / share.denominator))
        for i, m in enumerate(maxes)
    ]
    f = impact_of(ni, pools)
    assert f["ni_after_cca"] == f["ni_before_cca"] - f["claim"]
    assert f["carry_forward"] == max(D("0"), -f["ni_after_cca"])
    assert f["loss_created"] + f["loss_increased"] == f["loss_after"] - f["loss_before"]
    assert f["loss_created"] == 0 or f["loss_increased"] == 0
    assert 0 <= f["loss_after"] - f["loss_before"] <= f["claim"]
