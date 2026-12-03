"""I-05-T05 — the tax side of a disposal: disposition = lesser of proceeds and capital cost into
the CCA class pool of the disposal's tax year; capital gain flagged when proceeds exceed cost."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from numo9.assets.cca_posting import post_claims
from numo9.assets.disposals import (
    DisposalRefused,
    feed_pool,
    pool_effect,
    tax_figures,
    tax_year_of,
    unfeed_pool,
)
from numo9.assets.models import CCAClaimSet, CCAPool
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import claim_set, full_claim_pools, ni_500, pool

D = Decimal


@given(
    capital_cost=st.decimals(min_value=D("0.01"), max_value=D("1000000"), places=2),
    proceeds=st.decimals(min_value=D("0"), max_value=D("2000000"), places=2),
)
def test_disposition_is_the_lesser_and_the_gain_the_excess(capital_cost: D, proceeds: D) -> None:
    tax = tax_figures(capital_cost, proceeds)
    assert tax.disposition == min(capital_cost, proceeds)
    assert tax.capital_gain == max(D("0"), proceeds - capital_cost)
    assert tax.disposition + tax.capital_gain == proceeds  # every dollar is one or the other
    assert (tax.capital_gain > 0) is (proceeds > capital_cost)


@pytest.mark.django_db
def test_tax_year_follows_the_year_end() -> None:
    from numo9.orgsettings.service import get_settings

    org = org_with_chart()
    assert tax_year_of(org, dt.date(2026, 6, 15)) == 2026
    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = 3, 31
        settings.save()
    assert tax_year_of(org, dt.date(2026, 3, 31)) == 2026
    assert tax_year_of(org, dt.date(2026, 6, 15)) == 2027  # 1 Apr 2026 – 31 Mar 2027


@pytest.mark.django_db
def test_disposition_goes_into_the_class_pool_and_back_out() -> None:
    org = org_with_chart()
    pool(org, 2026, "8", opening_ucc="9000.00", closing_ucc="9000.00", opening_source="entered")
    effect = pool_effect(org, 2026, "8", D("2000.00"))
    assert (effect.ucc_before, effect.ucc_after, effect.exists) == (
        D("9000.00"),
        D("7000.00"),
        True,
    )
    fed = feed_pool(org, 2026, "8", D("2000.00"), reason="disposal_posted")
    assert (fed.dispositions, fed.closing_ucc, fed.ucc_before_cca) == (
        D("2000.00"),
        D("7000.00"),
        D("7000.00"),
    )
    unfeed_pool(org, 2026, "8", D("2000.00"))
    with org_context(org):
        back = CCAPool.objects.get(tax_year=2026, class_no="8")
    assert (back.dispositions, back.closing_ucc) == (D("0.00"), D("9000.00"))


@pytest.mark.django_db
def test_a_missing_pool_is_rolled_forward_then_computed_from_the_disposal() -> None:
    """Since I-03-T05 a pool that isn't entered is computed from the register: the posted
    disposal is what puts the disposition in it."""
    from numo9.assets.disposals import DisposalRequest, post_disposal

    from .asset_helpers import default_type
    from .depreciation_helpers import registered_asset

    org = org_with_chart()
    pool(org, 2025, "10", opening_ucc="5000.00", closing_ucc="5000.00")
    truck = registered_asset(
        org,
        default_type(org, "vehicles"),
        name="Truck",
        cost=D("8000.00"),
        cca_class_no="10",
        in_service_date=dt.date(2025, 3, 1),
    )
    assert pool_effect(org, 2026, "10", D("7000.00")).ucc_after == D("-2000.00")
    post_disposal(
        org,
        truck,
        DisposalRequest(dt.date(2026, 6, 30), proceeds=D("7000.00")),
        today=dt.date(2026, 12, 31),
    )
    with org_context(org):
        fed = CCAPool.objects.get(tax_year=2026, class_no="10")
    assert fed.opening_ucc == D("5000.00") and fed.opening_source == "rolled"
    assert fed.dispositions == D("7000.00") and fed.ucc_before_cca == D("-2000.00")
    assert not fed.entered
    # Feeding a class the register knows nothing about leaves an empty computed pool.
    empty = feed_pool(org, 2026, "50", D("300.00"), reason="disposal_posted")
    assert (empty.opening_ucc, empty.dispositions) == (D("0.00"), D("0.00"))


@pytest.mark.django_db
def test_a_draft_claim_is_marked_changed_a_posted_one_refuses() -> None:
    org = org_with_chart()
    pool(org, 2026, "8", opening_ucc="9000.00", closing_ucc="9000.00", opening_source="entered")
    draft = claim_set(org, 2026)
    feed_pool(org, 2026, "8", D("100.00"), reason="disposal_posted")
    with org_context(org):
        assert CCAClaimSet.objects.get(pk=draft.pk).feed_version == draft.feed_version + 1

    posted = org_with_chart("Posted Claim Ltd.")
    ni_500(posted)
    full_claim_pools(posted)
    post_claims(posted, 2026)
    with pytest.raises(DisposalRefused) as refused:
        feed_pool(posted, 2026, "8", D("100.00"), reason="disposal_posted")
    assert refused.value.code == "assets.disposal.cca_posted"
    assert "2026" in refused.value.messages[0]
    with org_context(posted):
        assert CCAPool.objects.get(tax_year=2026, class_no="8").dispositions == D("0.00")
