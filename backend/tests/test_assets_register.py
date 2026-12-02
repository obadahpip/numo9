"""I-01-T10: "Register asset" — Draft → Registered, posting nothing, linked to the bill line or
journal line that posted its cost; the status change is audited."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.models import AssetsError, AssetStatus, CCAClass
from numo9.assets.register import register_asset
from numo9.audit.models import AuditEvent
from numo9.ledger.models import JournalEntry
from numo9.purchases.bill_posting import BillRefused, void
from numo9.tenancy.context import org_context

from .asset_helpers import asset_books, fixed_asset, posted_asset_bill, posted_journal

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    found: dict[str, Any] = asset_books()
    return found


def cca8() -> CCAClass:
    found: CCAClass = CCAClass.objects.on(dt.date(2026, 6, 15)).get(class_no="8")
    return found


def first_line(bill: Any) -> Any:
    with org_context(bill.organisation):
        return bill.lines.get()


def draft(books: dict[str, Any], **values: Any) -> Any:
    fields: dict[str, Any] = {
        "cost": Decimal("4000.00"),
        "purchase_date": dt.date(2026, 6, 15),
        "in_service_date": dt.date(2026, 6, 15),
        "cca_class": cca8(),
        **values,
    }
    return fixed_asset(books["org"], books["furniture"], **fields)


def test_asset_from_a_bill_links_back_both_ways_and_posts_nothing(books: dict[str, Any]) -> None:
    bill = posted_asset_bill(books, [("1", "4000.00")], tax="purchase.ON.standard")
    line = first_line(bill)
    asset = draft(books)
    entries_before = JournalEntry._base_manager.filter(organisation=books["org"]).count()
    done = register_asset(asset, books["owner"], bill_line=line)
    assert done.status == AssetStatus.REGISTERED
    assert done.source_bill_line == line and done.registered_by == books["owner"]
    assert done.registered_at is not None
    with org_context(books["org"]):
        assert list(line.fixed_assets.all()) == [done]
    # Nothing posted: the cost is already in the GL through the bill.
    assert JournalEntry._base_manager.filter(organisation=books["org"]).count() == entries_before


def test_registration_is_audited(books: dict[str, Any]) -> None:
    bill = posted_asset_bill(books, [("1", "4000.00")])
    done = register_asset(draft(books), books["owner"], bill_line=first_line(bill))
    with org_context(books["org"]):
        events = AuditEvent.objects.filter(object_id=str(done.public_id)).order_by("id")
        updated = events.get(action="assets.fixedasset.updated")
        named = events.get(action="assets.fixed_asset.registered")
    assert updated.changes["status"] == ["draft", "registered"]
    assert named.changes == {"status": ["draft", "registered"]}
    assert named.meta["kind"] == "bill" and named.meta["bill_number"] == bill.number
    assert named.actor_user_id == books["owner"].pk


def test_asset_from_a_journal_line(books: dict[str, Any]) -> None:
    entry = posted_journal(books["org"], [("1620", "2500.00", "0"), ("1010", "0", "2500.00")])
    with org_context(books["org"]):
        debit = entry.lines.get(account__code="1620")
        credit = entry.lines.get(account__code="1010")
    asset = draft(books, cost=Decimal("2500.00"))
    with pytest.raises(AssetsError) as refused:
        register_asset(asset, books["owner"], journal_entry=entry, line_id=credit.id)
    assert "source_entry" in refused.value.message_dict
    done = register_asset(asset, books["owner"], journal_entry=entry, line_id=debit.id)
    assert (done.source_entry, done.source_line_id) == (entry, debit.id)
    with org_context(books["org"]):
        assert list(entry.fixed_assets.all()) == [done]


def test_registration_rules_are_named_field_errors(books: dict[str, Any]) -> None:
    incomplete = draft(books, cost=Decimal("0"), in_service_date=None, cca_class=None)
    with pytest.raises(AssetsError) as refused:
        register_asset(incomplete, books["owner"])
    assert {"cost", "in_service_date", "cca_class"} <= set(refused.value.message_dict)
    incomplete.refresh_from_db()
    assert incomplete.status == AssetStatus.DRAFT
    # A manual asset without a source registers too (e.g. bought before the conversion).
    done = register_asset(draft(books), books["owner"])
    assert done.status == AssetStatus.REGISTERED
    with pytest.raises(AssetsError) as again:
        register_asset(done, books["owner"])
    assert again.value.error_dict["status"][0].code == "assets.asset.not_draft"


def codes(error: AssetsError) -> set[str]:
    return {e.code or "" for errors in error.error_dict.values() for e in errors}


def test_source_line_must_be_posted_on_the_cost_account_and_not_over_allocated(
    books: dict[str, Any],
) -> None:
    from tests.bill_helpers import bill

    pending = bill(books, [("1", "1000.00")], account=books["cost"], supplier_invoice_no="D-1")
    with pytest.raises(AssetsError) as refused:
        register_asset(draft(books, cost=Decimal("1000.00")), bill_line=first_line(pending))
    assert codes(refused.value) == {"assets.asset.source_bill_not_posted"}

    expense = posted_asset_bill(books, [("1", "900.00")], account=books["expense"], number="E-1")
    with pytest.raises(AssetsError) as wrong:
        register_asset(draft(books, cost=Decimal("900.00")), bill_line=first_line(expense))
    assert codes(wrong.value) == {"assets.asset.source_account"}

    # HST is claimable (registered): the line put 3,000.00 on 1620, net of the ITC.
    split = posted_asset_bill(books, [("1", "3000.00")], tax="purchase.ON.standard", number="S")
    line = first_line(split)
    register_asset(draft(books, cost=Decimal("2000.00")), bill_line=line)
    with pytest.raises(AssetsError) as over:
        register_asset(draft(books, cost=Decimal("1000.01")), bill_line=line)
    assert codes(over.value) == {"assets.asset.source_overallocated"}
    assert "1,000.00 at most" in over.value.messages[0]
    register_asset(draft(books, cost=Decimal("1000.00")), bill_line=line)


def test_bill_with_registered_assets_cant_be_voided(books: dict[str, Any]) -> None:
    bill = posted_asset_bill(books, [("1", "1500.00")])
    asset = register_asset(draft(books, cost=Decimal("1500.00")), bill_line=first_line(bill))
    with pytest.raises(BillRefused) as refused:
        void(bill, books["owner"], reason="Wrong supplier")
    assert refused.value.code == "purchases.bill.not_voidable"
    assert asset.number in refused.value.messages[0]
    # A draft asset doesn't block the void.
    other = posted_asset_bill(books, [("1", "700.00")], number="V-2")
    draft(books, cost=Decimal("700.00"), source_bill_line=first_line(other))
    assert void(other, books["owner"], reason="Duplicate").status == "void"
