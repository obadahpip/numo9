"""I-05-T07 — reversing a disposal while its period is open: the journal reversed, the asset, its
NBV and the class pool's UCC restored."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_posting import post_claims
from numo9.assets.disposals import (
    DisposalRefused,
    DisposalRequest,
    can_reverse,
    post_disposal,
    reverse_disposal,
)
from numo9.assets.models import AssetStatus, CCAPool, DisposalStatus, FixedAsset
from numo9.assets.reconciliation import reconcile
from numo9.assets.runs import post_run, rollback_run
from numo9.ledger.balances import balances
from numo9.ledger.models import JournalEntry
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import ni_500
from .depreciation_helpers import lock
from .test_assets_disposal_post import DAY, TODAY, books

pytestmark = pytest.mark.django_db
D = Decimal
REASON = "Buyer cancelled the sale"


def both_books(org: Any) -> tuple[dict[int, D], dict[int, D]]:
    with org_context(org):
        return balances("accounting", organisation=org), balances("tax", organisation=org)


def test_undo_restores_the_books_the_asset_and_the_ucc() -> None:
    from numo9.audit.models import AuditEvent

    org, desk = books()
    before = both_books(org)
    disposal = post_disposal(
        org, desk, DisposalRequest(disposal_date=DAY, proceeds=D("8000.00")), today=TODAY
    )
    assert both_books(org) != before
    assert can_reverse(disposal) == (True, "")
    reversed_ = reverse_disposal(disposal, reason=REASON)
    assert both_books(org) == before  # every account of both books back where it was
    with org_context(org):
        asset = FixedAsset.objects.get(pk=desk.pk)
        fed = CCAPool.objects.get(tax_year=2026, class_no="8")
        reversal = JournalEntry.objects.get(pk=reversed_.reversal_journal_id)
        original = JournalEntry.objects.get(pk=disposal.journal_id)
        event = AuditEvent.objects.get(
            action="assets.disposal.reversed", object_id=str(disposal.public_id)
        )
    assert asset.status == AssetStatus.REGISTERED
    assert (fed.dispositions, fed.closing_ucc, fed.ucc_before_cca) == (
        D("0.00"),
        D("9000.00"),
        D("9000.00"),
    )
    assert reversed_.status == DisposalStatus.REVERSED and reversed_.reversal_reason == REASON
    assert reversal.reversal_of_id == original.pk and reversal.date == DAY
    assert original.status == "reversed"
    assert event.meta["reason"] == REASON
    tied = reconcile(org, TODAY)
    assert tied.balanced and tied.register_cost == D("10000.00")
    # NBV restored: the next run charges September to November as if nothing happened.
    november = post_run(org, dt.date(2026, 11, 30), today=TODAY)
    assert november.run.total == D("357.14")
    assert reconcile(org, TODAY).balanced
    # The asset can be disposed of again (in December now).
    again = post_disposal(
        org, desk, DisposalRequest(disposal_date=dt.date(2026, 12, 5)), today=TODAY
    )
    assert again.catch_up == D("119.05")


def test_partial_disposal_with_a_later_run_needs_the_run_rolled_back() -> None:
    org, desk = books()
    partial = post_disposal(
        org,
        desk,
        DisposalRequest(disposal_date=DAY, proceeds=D("3000.00"), cost_pct=D("40")),
        today=TODAY,
    )
    december = post_run(org, dt.date(2026, 12, 31), today=TODAY)
    with pytest.raises(DisposalRefused) as refused:
        reverse_disposal(partial, reason=REASON)
    assert refused.value.code == "assets.disposal.after_run"
    assert "31 Dec 2026" in refused.value.messages[0]
    rollback_run(december.run, reason="Disposal entered wrongly")
    reverse_disposal(partial, reason=REASON)
    with org_context(org):
        assert FixedAsset.objects.get(pk=desk.pk).status == AssetStatus.REGISTERED
    # The rest is the whole asset again: December charges 10,000 / 84 (on the path) = 119.05.
    assert post_run(org, dt.date(2026, 12, 31), today=TODAY).run.total == D("476.19")
    assert reconcile(org, TODAY).balanced


def test_refusals_reason_lock_order_status_and_posted_claim() -> None:
    org, desk = books()
    first = post_disposal(
        org, desk, DisposalRequest(disposal_date=DAY, cost_pct=D("50")), today=TODAY
    )
    second = post_disposal(
        org, desk, DisposalRequest(disposal_date=dt.date(2026, 11, 25)), today=TODAY
    )
    with pytest.raises(DisposalRefused) as short:
        reverse_disposal(second, reason="oops")
    assert short.value.error_dict["reason"][0].code == "assets.disposal.reason_required"
    with pytest.raises(DisposalRefused) as order:
        reverse_disposal(first, reason=REASON)
    assert order.value.code == "assets.disposal.not_latest"
    assert can_reverse(first)[0] is False
    lock(org, dt.date(2026, 11, 30))
    assert can_reverse(second)[1].startswith("GL locked to 30 Nov 2026")
    with pytest.raises(DisposalRefused) as locked:
        reverse_disposal(second, reason=REASON)
    assert locked.value.code == "assets.disposal.locked"
    with org_context(org):
        assert FixedAsset.objects.get(pk=desk.pk).status == AssetStatus.DISPOSED


def test_posted_claim_and_reversed_twice_are_refused() -> None:
    org, desk = books("Claimed Ltd.")
    ni_500(org)
    disposal = post_disposal(
        org, desk, DisposalRequest(disposal_date=DAY, proceeds=D("8000.00")), today=TODAY
    )
    with org_context(org):
        fed = CCAPool.objects.get(tax_year=2026, class_no="8")
        fed.max_cca, fed.claim = D("200.00"), D("200.00")
        fed.save()
    post_claims(org, 2026)
    assert can_reverse(disposal)[0] is False
    with pytest.raises(DisposalRefused) as claimed:
        reverse_disposal(disposal, reason=REASON)
    assert claimed.value.code == "assets.disposal.cca_posted"
    other = org_with_chart("Twice Ltd.")
    from .depreciation_helpers import registered_asset

    chair = registered_asset(other, name="Chair")
    done = post_disposal(other, chair, DisposalRequest(disposal_date=DAY), today=TODAY)
    reverse_disposal(done, reason=REASON)
    with pytest.raises(DisposalRefused) as twice:
        reverse_disposal(done, reason=REASON)
    assert twice.value.code == "assets.disposal.not_posted"
