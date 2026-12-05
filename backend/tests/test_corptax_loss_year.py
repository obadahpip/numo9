"""G-08-T13 — loss-year flow: tax 0, the loss is added to the carry-forward table; later years
apply it oldest first and the table follows reconfirmations."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_models import LossCarryForward
from numo9.assets.cca_posting import post_claims
from numo9.corptax.provision import ConfirmRefused, confirm
from numo9.corptax.versions import compute
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500
from .corptax_helpers import journal

pytestmark = pytest.mark.django_db
D = Decimal


def row(org: Any, year: int) -> LossCarryForward | None:
    with org_context(org):
        found: LossCarryForward | None = LossCarryForward.objects.filter(tax_year=year).first()
        return found


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    ni_500(books)
    full_claim_pools(books)
    return books


def test_full_cca_fixture_carry_forward_1300_tax_0(org: Any) -> None:
    post_claims(org, 2026)
    version = compute(org, 2026)
    assert version.net_income_for_tax == D("-1300.00")
    assert (version.taxable_income, version.total_tax, version.loss_created) == (
        D("0.00"),
        D("0.00"),
        D("1300.00"),
    )
    assert version.steps["instalments"]["required"] is False
    confirmed = confirm(org, 2026, number=1, attested=True)
    assert confirmed.provision_journal is None  # tax 0: nothing to provide
    found = row(org, 2026)
    assert found is not None
    assert (found.amount_created, found.applied, found.remaining) == (
        D("1300.00"),
        D("0.00"),
        D("1300.00"),
    )


def test_unposted_claim_loss_is_added_by_g08(org: Any) -> None:
    assert row(org, 2026) is None
    compute(org, 2026)
    confirm(org, 2026, number=1, attested=True)
    found = row(org, 2026)
    assert found is not None and found.amount_created == D("1300.00")
    assert found.claim_set_id is None


def test_next_year_applies_the_loss_and_reconfirm_gives_it_back(org: Any) -> None:
    post_claims(org, 2026)
    compute(org, 2026)
    confirm(org, 2026, number=1, attested=True)
    journal(
        org,
        [("1010", "10000.00", "0", "both"), ("4000", "0", "10000.00", "both")],
        date=dt.date(2027, 6, 30),
    )
    from numo9.corptax.models import CorporateTaxRate

    for code in ("ON",):  # 2027 Ontario rows are open-ended in the seed; nothing to add
        assert CorporateTaxRate.objects.filter(
            jurisdiction=code, effective_to__isnull=True
        ).exists()
    year2 = compute(org, 2027)
    assert year2.steps["loss"]["allocation"] == [{"loss_year": 2026, "amount": "1300.00"}]
    assert year2.taxable_income == D("8700.00")
    confirm(org, 2027, number=1, attested=True)
    found = row(org, 2026)
    assert found is not None and (found.applied, found.remaining) == (D("1300.00"), D("0.00"))
    # 2026 can't shrink below what 2027 applied
    with pytest.raises(ConfirmRefused) as error:
        from numo9.corptax.losses import record_loss_year
        from numo9.corptax.versions import computation_of, latest

        computation = computation_of(org, 2026)
        assert computation is not None
        version = latest(computation)
        assert version is not None
        with org_context(org):
            version.loss_created = D("1000.00")
            record_loss_year(computation, version)
    assert error.value.code == "tax.corporate.loss_applied"
    # reconfirm 2027 applying less: the difference goes back to the table
    again = compute(org, 2027, loss_to_apply=D("300.00"))
    assert again.taxable_income == D("9700.00")
    assert again.steps["loss"]["available"][0]["remaining"] == "1300.00"  # own application back
    confirm(org, 2027, number=2, attested=True)
    found = row(org, 2026)
    assert found is not None and (found.applied, found.remaining) == (D("300.00"), D("1000.00"))
