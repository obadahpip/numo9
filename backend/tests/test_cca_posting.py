"""I-03-T14 — posting the claim: one tax-adjustment journal in the tax book (CCA booked, book
amortization in the tax book reversed), one transaction, refused by the Sales tax / GL lock; the
accounting book's trial balance never changes."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.cca_posting import CCARefused, cca_accounts, post_claims
from numo9.assets.models import CCAClaimSet, ClaimStatus
from numo9.ledger.balances import balances
from numo9.ledger.models import Book, JournalCategory, JournalLine
from numo9.ledger.period_close import net_income
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, journal, ni_500, pool
from .depreciation_helpers import lock

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    ni_500(books)
    full_claim_pools(books)
    return books


def tb(org: Any, book: str) -> dict[int, Decimal]:
    with org_context(org):
        return balances(book, organisation=org)


def tax_ni(org: Any) -> Decimal:
    with org_context(org):
        return net_income(org, Book.TAX, START, END)


def test_full_claim_posts_to_the_tax_book_only(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    accounting_before = tb(org, Book.ACCOUNTING)
    assert tax_ni(org) == D("500.00")
    claims = post_claims(org, 2026)
    assert claims.status == ClaimStatus.POSTED and claims.journal is not None
    assert (claims.claim_total, claims.amortization_reversed) == (D("1800.00"), D("0.00"))
    assert (claims.ni_before_cca, claims.ni_after_cca) == (D("500.00"), D("-1300.00"))
    entry = claims.journal
    assert entry.journal_type == JournalCategory.TAX_ADJUSTMENT and entry.date == END
    assert entry.source_type == "assets.cca_claim" and entry.source_id == str(claims.public_id)
    with org_context(org):
        lines = list(JournalLine.objects.filter(entry=entry).select_related("account"))
    assert {line.book for line in lines} == {Book.TAX}
    expense, accumulated = cca_accounts(org)
    assert (expense.code, accumulated.code) == ("6520", "1790")
    by_account: dict[str, Decimal] = {}
    for row in lines:
        by_account[row.account.code] = (
            by_account.get(row.account.code, D(0)) + row.debit - row.credit
        )
    assert by_account == {"6520": D("1800.00"), "1790": D("-1800.00")}
    assert sum(1 for row in lines if row.account.code == "6520") == 2  # one pair per class
    # Accounting book unchanged; tax book NI changes by −claim (no amortization in it).
    assert tb(org, Book.ACCOUNTING) == accounting_before
    assert tax_ni(org) == D("-1300.00")
    with org_context(org):
        assert AuditEvent.objects.filter(
            action="assets.cca_claim.posted", object_id=str(claims.public_id)
        ).exists()


def test_book_amortization_in_the_tax_book_is_reversed(org: Any) -> None:
    # Amortization in both books (a manual journal) and accounting-only (an I-02 run).
    journal(org, [("6500", "300.00", "0"), ("1621", "0", "300.00")])
    journal(org, [("6500", "400.00", "0"), ("1621", "0", "400.00")], book="accounting")
    accounting_before = tb(org, Book.ACCOUNTING)
    before = tax_ni(org)
    assert before == D("200.00")
    claims = post_claims(org, 2026)
    assert claims.amortization_reversed == D("300.00") and claims.ni_before_cca == D("500.00")
    # Tax NI changes by −(claim − book amortization in the tax book) = −1,500.00.
    assert tax_ni(org) - before == -(D("1800.00") - D("300.00"))
    assert tax_ni(org) == claims.ni_after_cca == D("-1300.00")
    assert tb(org, Book.ACCOUNTING) == accounting_before
    with org_context(org):
        rows = JournalLine.objects.filter(entry=claims.journal, account__code__in=["6500", "1621"])
        amounts = {
            (r.account.code, r.debit, r.credit, getattr(r.tax_category, "key", None)) for r in rows
        }
    assert amounts == {
        ("6500", D("0.00"), D("300.00"), "amortization"),
        ("1621", D("300.00"), D("0.00"), None),
    }
    # The tax trial balance still balances.
    assert sum(tb(org, Book.TAX).values(), D(0)) == 0


@pytest.mark.parametrize(("module", "label"), [("tax", "Sales tax"), ("gl", "General ledger")])
def test_locks_refuse_and_nothing_is_written(org: Any, module: str, label: str) -> None:
    lock(org, END, module=module)
    with pytest.raises(CCARefused) as refused:
        post_claims(org, 2026)
    assert refused.value.code == "tax.cca.locked"
    assert refused.value.messages[0].startswith(f"{label} locked to 31 Dec 2026")
    with org_context(org):
        # Everything rolled back, the draft claim set the posting would have created too.
        assert not CCAClaimSet.objects.filter(status=ClaimStatus.POSTED).exists()
        assert not JournalLine.objects.filter(entry__source_type="assets.cca_claim").exists()
    # A lock before the year end doesn't stop it.
    with org_context(org):
        from numo9.orgsettings.models import LockDate

        LockDate.objects.all().delete()
    lock(org, dt.date(2026, 12, 30), module=module)
    assert post_claims(org, 2026).status == ClaimStatus.POSTED


def test_already_posted_and_nothing_to_post(org: Any) -> None:
    post_claims(org, 2026)
    with pytest.raises(CCARefused) as twice:
        post_claims(org, 2026)
    assert twice.value.code == "tax.cca.already_posted"
    empty = org_with_chart("Empty Ltd.")
    pool(empty, 2026, "8", max_cca="1000.00", claim="0.00")
    with pytest.raises(CCARefused) as nothing:
        post_claims(empty, 2026)
    assert nothing.value.code == "tax.cca.nothing_to_post"


def test_partial_claim_posts_only_the_claim(org: Any) -> None:
    with org_context(org):
        from numo9.assets.models import CCAPool

        for row in CCAPool.objects.filter(tax_year=2026):
            row.claim = D("500.00") if row.class_no == "8" else D("0.00")
            row.save()
    claims = post_claims(org, 2026)
    assert claims.claim_total == D("500.00") and claims.ni_after_cca == D("0.00")
    assert tax_ni(org) == D("0.00")
