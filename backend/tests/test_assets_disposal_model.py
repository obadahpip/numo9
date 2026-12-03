"""I-05-T02 — AssetDisposal: the posted disposal of (part of) an asset, with the database rules
that keep its accounting and tax figures consistent."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.assets.models import AssetDisposal, DisposalStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .asset_helpers import org_with_chart, posted_journal
from .depreciation_helpers import registered_asset

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    return org_with_chart()


def disposal(org: Any, asset: Any = None, **values: Any) -> AssetDisposal:
    """A sale of the whole desk (10,000.00, accumulated 595.24) for 9,600.00 — gain 195.24."""
    asset = asset or registered_asset(org)
    entry = values.pop("journal", None) or posted_journal(
        org, [("1010", "1.00", "0"), ("1620", "0", "1.00")], date=dt.date(2026, 11, 20)
    )
    fields: dict[str, Any] = {
        "asset": asset,
        "asset_type": asset.asset_type,
        "disposal_date": dt.date(2026, 11, 20),
        "kind": "sale",
        "proceeds": D("9600.00"),
        "cost_before": D("10000.00"),
        "cost_disposed": D("10000.00"),
        "catch_up": D("595.24"),
        "catch_up_from": dt.date(2026, 7, 1),
        "catch_up_months": 5,
        "accum_before": D("595.24"),
        "accum_disposed": D("595.24"),
        "nbv_disposed": D("9404.76"),
        "gain_loss": D("195.24"),
        "tax_year": 2026,
        "cca_class_no": "8",
        "capital_cost": D("10000.00"),
        "tax_disposition": D("9600.00"),
        "journal": entry,
        **values,
    }
    with org_context(org):
        row = AssetDisposal(organisation=org, **fields)
        row.save()
    return row


def refused(org: Any, **values: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        disposal(org, **values)


def test_a_disposal_saves_with_its_figures(org: Any) -> None:
    row = disposal(org)
    with org_context(org):
        stored = AssetDisposal.objects.get(pk=row.pk)
    assert stored.status == DisposalStatus.POSTED
    assert stored.is_full and stored.is_gain and not stored.has_capital_gain
    assert stored.nbv_disposed == D("9404.76") and stored.gain_loss == D("195.24")
    assert str(stored).startswith("Disposal of FA-0001")


def test_figures_must_add_up(org: Any) -> None:
    refused(org, nbv_disposed=D("9404.75"))  # cost − accumulated removed
    refused(org, gain_loss=D("195.25"))  # proceeds − NBV
    refused(org, accum_disposed=D("600.00"))  # more than there was
    refused(org, cost_disposed=D("10000.01"))  # more than the cost carried
    refused(org, cost_pct=D("0"))
    refused(org, cost_pct=D("100.01"))
    refused(org, kind="donated")
    refused(org, cca_class_no="eight")


def test_disposition_is_never_above_proceeds_or_capital_cost(org: Any) -> None:
    refused(org, tax_disposition=D("9600.01"))  # above the proceeds
    refused(  # proceeds 12,000 above the capital cost 10,000: disposition at most 10,000
        org,
        proceeds=D("12000.00"),
        gain_loss=D("2595.24"),
        tax_disposition=D("12000.00"),
    )
    row = disposal(
        org,
        proceeds=D("12000.00"),
        gain_loss=D("2595.24"),
        tax_disposition=D("10000.00"),
        capital_gain=D("2000.00"),
    )
    assert row.has_capital_gain


def test_foreign_proceeds_come_with_currency_and_rate(org: Any) -> None:
    refused(org, currency="USD", foreign_proceeds=D("7000.00"))  # no rate
    refused(org, foreign_proceeds=D("7000.00"), exchange_rate=D("1.3714"))  # no currency
    row = disposal(
        org, currency="USD", foreign_proceeds=D("7000.00"), exchange_rate=D("1.3714285714")
    )
    assert row.currency == "USD"


def test_one_full_posted_disposal_per_asset_and_one_link(org: Any) -> None:
    first = disposal(org)
    refused(org, asset=first.asset)  # the asset is already fully disposed of
    # Partial disposals of another asset are many.
    chair = registered_asset(org, name="Chairs")
    disposal(org, asset=chair, cost_pct=D("40.00"))
    disposal(org, asset=chair, cost_pct=D("50.00"))
    # A reversed full disposal frees the asset for a new one.
    with org_context(org):
        first.status = DisposalStatus.REVERSED
        first.reversal_journal = first.journal
        first.reversal_reason = "Sale fell through"
        first.save()
    disposal(org, asset=first.asset)


def test_reversed_needs_its_reversal_and_reason(org: Any) -> None:
    row = disposal(org)
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        row.status = DisposalStatus.REVERSED
        row.reversal_journal = row.journal
        row.save()


def test_tenant_scoped_and_audited(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    row = disposal(org)
    with org_context(Organisation.objects.create(name="Other Co.")):
        assert not AssetDisposal.objects.filter(pk=row.pk).exists()
    with org_context(org):
        assert AuditEvent.objects.filter(
            action="assets.assetdisposal.created", object_id=str(row.public_id)
        ).exists()
