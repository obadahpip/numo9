"""I-03-T11 — claim validation 0 ≤ claim ≤ max (1,801 on max 1,800 refused) and "claim maximum even
if it creates or increases a loss" setting every claim to its maximum (Hypothesis)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.assets.cca_posting import ClaimsInvalid, ensure_claim_set, save_claims
from numo9.assets.models import CCAClaimSet, CCAPool
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import pool

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    pool(books, 2026, "8", additions="10000.00", adjustments="-5000.00", max_cca="1000.00")
    pool(books, 2026, "10", opening_ucc="2666.67", opening_source="entered", max_cca="800.00")
    ensure_claim_set(books, 2026)
    return books


def version(org: Any) -> int:
    with org_context(org):
        return int(CCAClaimSet.objects.get(tax_year=2026).version)


def claims(org: Any) -> dict[str, D]:
    with org_context(org):
        return {p.class_no: p.claim for p in CCAPool.objects.filter(tax_year=2026)}


def test_1801_on_a_1800_maximum_is_refused() -> None:
    books = org_with_chart("Max 1800 Ltd.")
    pool(books, 2026, "8", max_cca="1800.00")
    ensure_claim_set(books, 2026)
    with pytest.raises(ClaimsInvalid) as refused:
        save_claims(books, 2026, {"8": D("1801.00")}, version=version(books))
    assert refused.value.error_dict["8"][0].code == "tax.cca.claim_range"
    assert claims(books) == {"8": D("0.00")}
    save_claims(books, 2026, {"8": D("1800.00")}, version=version(books))
    assert claims(books) == {"8": D("1800.00")}


@settings(max_examples=40, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    eight=st.decimals(min_value=D("-50"), max_value=D("1050"), places=2),
    ten=st.decimals(min_value=D("-50"), max_value=D("850"), places=2),
)
def test_a_claim_is_saved_only_within_0_and_its_maximum(org: Any, eight: D, ten: D) -> None:
    before = claims(org)
    valid = D(0) <= eight <= D("1000") and D(0) <= ten <= D("800")
    try:
        save_claims(org, 2026, {"8": eight, "10": ten}, version=version(org))
    except ClaimsInvalid as refused:
        assert not valid
        bad = {
            key
            for key, ok in (("8", D(0) <= eight <= D("1000")), ("10", D(0) <= ten <= D("800")))
            if not ok
        }
        assert set(refused.error_dict) == bad  # every bad class reported at once
        assert claims(org) == before  # nothing saved
    else:
        assert valid
        assert claims(org) == {"8": eight, "10": ten}


@settings(max_examples=25, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    eight=st.decimals(min_value=D("0"), max_value=D("1000"), places=2),
    ten=st.decimals(min_value=D("0"), max_value=D("800"), places=2),
)
def test_maximum_even_if_loss_sets_every_claim_to_its_maximum(org: Any, eight: D, ten: D) -> None:
    save_claims(
        org, 2026, {"8": eight, "10": ten}, version=version(org), claim_max_even_if_loss=True
    )
    assert claims(org) == {"8": D("1000.00"), "10": D("800.00")}
    # While it stays on, what is typed is overridden; turned off, the typed claims are kept.
    save_claims(org, 2026, {"8": D("0")}, version=version(org))
    assert claims(org) == {"8": D("1000.00"), "10": D("800.00")}
    save_claims(
        org, 2026, {"8": eight, "10": ten}, version=version(org), claim_max_even_if_loss=False
    )
    assert claims(org) == {"8": eight, "10": ten}
