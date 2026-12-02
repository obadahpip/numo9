"""I-03-T06 — opening UCC roll-forward: year 2 opening = year 1 closing; an opening entered at
conversion is kept."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.django import TestCase

from numo9.assets.cca_claims import enter_opening, roll_forward, year_pools
from numo9.assets.models import AssetsError, ClaimStatus, OpeningSource
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .cca_helpers import claim_set, pool

D = Decimal


@pytest.fixture
def org() -> Any:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.mark.django_db
def test_year_two_opening_is_year_one_closing(org: Any) -> None:
    pool(
        org,
        2026,
        "8",
        additions="10000",
        adjustments="-5000",
        max_cca="1000",
        claim="1000",
        closing_ucc="9000.00",
    )
    pool(org, 2026, "10", opening_ucc="2666.67", max_cca="800", claim="800", closing_ucc="1866.67")
    pool(org, 2026, "50", closing_ucc="0.00")  # empty class: nothing to carry
    rows = roll_forward(org, 2027)
    assert [(r.class_no, r.opening_ucc, r.opening_source) for r in rows] == [
        ("8", D("9000.00"), OpeningSource.ROLLED),
        ("10", D("1866.67"), OpeningSource.ROLLED),
    ]
    # Idempotent: a second roll changes nothing.
    assert [(r.pk, r.opening_ucc) for r in roll_forward(org, 2027)] == [
        (r.pk, r.opening_ucc) for r in rows
    ]


@pytest.mark.django_db
def test_rolled_opening_follows_a_changed_closing_entered_opening_is_kept(org: Any) -> None:
    eight = pool(org, 2026, "8", closing_ucc="9000.00")
    pool(org, 2026, "10", closing_ucc="1866.67")
    roll_forward(org, 2027)
    enter_opening(org, 2027, "10", D("2000.00"))
    with org_context(org):
        eight.closing_ucc = D("10300.00")  # year 1 reopened, smaller claim
        eight.save()
    rows = {r.class_no: r for r in roll_forward(org, 2027)}
    assert rows["8"].opening_ucc == D("10300.00")
    assert (rows["10"].opening_ucc, rows["10"].opening_source) == (
        D("2000.00"),
        OpeningSource.ENTERED,
    )


@pytest.mark.django_db
def test_first_year_opening_entered_at_conversion(org: Any) -> None:
    entered = enter_opening(org, 2026, "10", D("2666.666"))
    assert entered.opening_ucc == D("2666.67") and entered.opening_source == "entered"
    assert [r.class_no for r in roll_forward(org, 2026)] == ["10"]  # nothing before it
    with pytest.raises(AssetsError):
        enter_opening(org, 2026, "ten", D("1"))


@pytest.mark.django_db
def test_posted_year_is_not_rolled_or_entered(org: Any) -> None:
    from .asset_helpers import org_with_chart, posted_journal

    books = org_with_chart("Posted Ltd.")
    pool(books, 2026, "8", closing_ucc="9000.00")
    claims = claim_set(books, 2027)
    entry = posted_journal(books, [("6500", "1.00", "0"), ("1621", "0", "1.00")])
    with org_context(books):
        claims.status, claims.journal = ClaimStatus.POSTED, entry
        claims.save()
    assert roll_forward(books, 2027) == []
    with pytest.raises(AssetsError) as refused:
        enter_opening(books, 2027, "8", D("1"))
    assert refused.value.error_dict["status"][0].code == "tax.cca.posted"


class UccContinuity(TestCase):
    """Property: across consecutive years each year's opening is the year before's closing."""

    @settings(max_examples=25, deadline=None)
    @given(
        closings=st.lists(
            st.decimals(min_value=1, max_value=10**7, places=2), min_size=1, max_size=4
        )
    )
    def test_opening_equals_previous_closing(self, closings: list[Decimal]) -> None:
        org = Organisation.objects.create(name="Continuity Ltd.")
        pool(org, 2020, "8", closing_ucc=closings[0])
        for offset, closing in enumerate(closings[1:], start=1):
            (row,) = roll_forward(org, 2020 + offset)
            with org_context(org):
                row.closing_ucc = closing
                row.save()
        for year in range(2021, 2020 + len(closings)):
            (now,) = year_pools(org, year)
            (before,) = year_pools(org, year - 1)
            assert now.opening_ucc == before.closing_ucc
