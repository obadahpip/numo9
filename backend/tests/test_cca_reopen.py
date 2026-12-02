"""I-03-T17 — reopen with a reason: the tax-adjustment journal is reversed (the tax book is
restored), the loss carry-forward removed, G-08 marked stale, an audit row kept."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_feed import cca_claims_changed, is_stale
from numo9.assets.cca_posting import CCARefused, post_claims, reopen_claims
from numo9.assets.models import CCAPool, ClaimStatus, LossCarryForward
from numo9.ledger.balances import balances
from numo9.ledger.models import Book
from numo9.ledger.period_close import net_income
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, ni_500
from .depreciation_helpers import lock

pytestmark = pytest.mark.django_db
D = Decimal
REASON = "Client asked to keep UCC for next year"


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    ni_500(books)
    full_claim_pools(books)
    return books


def tb(org: Any, book: str) -> dict[int, Decimal]:
    with org_context(org):
        return balances(book, organisation=org)


def test_reopen_restores_the_tax_book_and_keeps_an_audit_row(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    tax_before, accounting_before = tb(org, Book.TAX), tb(org, Book.ACCOUNTING)
    posted = post_claims(org, 2026)
    assert tb(org, Book.TAX) != tax_before
    reopened = reopen_claims(org, 2026, reason=REASON)
    assert reopened.status == ClaimStatus.REOPENED and reopened.editable
    assert reopened.reversal_journal is not None and reopened.reopen_reason == REASON
    assert reopened.reversal_journal.reversal_of_id == posted.journal_id
    assert reopened.reversal_journal.date == dt.date(2026, 12, 31)
    # Restored: the tax book is what it was; the accounting book never moved.
    assert tb(org, Book.TAX) == tax_before
    assert tb(org, Book.ACCOUNTING) == accounting_before
    with org_context(org):
        assert net_income(org, Book.TAX, dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == D("500")
        assert not LossCarryForward.objects.exists()
        event = AuditEvent.objects.get(
            action="assets.cca_claim.reopened", object_id=str(reopened.public_id)
        )
    assert event.meta["reason"] == REASON and event.meta["reversal"]
    # Editable again, and it posts again with the new claim.
    with org_context(org):
        for pool in CCAPool.objects.filter(tax_year=2026):
            pool.claim = D("500.00") if pool.class_no == "8" else D("0.00")
            pool.save()
    again = post_claims(org, 2026)
    assert again.status == ClaimStatus.POSTED and again.claim_total == D("500.00")


def test_g08_is_marked_stale_on_post_and_reopen(org: Any) -> None:
    seen: list[tuple[int, int, str]] = []

    def listener(**kwargs: Any) -> None:
        seen.append((kwargs["tax_year"], kwargs["feed_version"], kwargs["reason"]))

    cca_claims_changed.connect(listener)
    try:
        posted = post_claims(org, 2026)
        computed_with = posted.feed_version  # what G-08 would store after computing
        assert not is_stale(org, 2026, computed_with)
        assert is_stale(org, 2026, None)
        reopened = reopen_claims(org, 2026, reason=REASON)
    finally:
        cca_claims_changed.disconnect(listener)
    assert seen == [(2026, 1, "posted"), (2026, 2, "reopened")]
    assert reopened.feed_version == 2 and reopened.changed_at is not None
    assert is_stale(org, 2026, computed_with)
    assert not is_stale(org, 2025, None)  # no claims that year


def test_refusals(org: Any) -> None:
    with pytest.raises(CCARefused) as not_posted:
        reopen_claims(org, 2026, reason=REASON)
    assert not_posted.value.code == "tax.cca.not_posted"
    post_claims(org, 2026)
    with pytest.raises(CCARefused) as short:
        reopen_claims(org, 2026, reason="because")
    assert short.value.code == "tax.cca.reason_required"
    lock(org, dt.date(2026, 12, 31), module="tax")
    with pytest.raises(CCARefused) as locked:
        reopen_claims(org, 2026, reason=REASON)
    assert locked.value.code == "tax.cca.locked"
    assert locked.value.messages[0].startswith("Sales tax locked to 31 Dec 2026")
    with org_context(org):
        from numo9.orgsettings.models import LockDate

        LockDate.objects.all().delete()
        row = LossCarryForward.objects.get()
        row.applied = D("100.00")
        row.save()
    with pytest.raises(CCARefused) as applied:
        reopen_claims(org, 2026, reason=REASON)
    assert applied.value.code == "tax.cca.loss_applied"
