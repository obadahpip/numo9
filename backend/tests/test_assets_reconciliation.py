"""I-01-T13: register ↔ GL reconciliation by asset type — differences and offending lines."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets import reconciliation as recon_module
from numo9.assets.from_bill import create_from_bill_line
from numo9.assets.reconciliation import reconcile, reconciliation_json
from numo9.assets.register import register_asset
from numo9.tenancy.context import org_context

from .asset_helpers import asset_books, posted_asset_bill, posted_journal

pytestmark = pytest.mark.django_db
D = Decimal
AS_OF = dt.date(2026, 12, 31)


@pytest.fixture
def books() -> dict[str, Any]:
    found: dict[str, Any] = asset_books()
    return found


def first_line(bill: Any) -> Any:
    with org_context(bill.organisation):
        return bill.lines.get()


def furniture_row(result: Any) -> Any:
    return next(r for r in result.rows if r.asset_type == "Furniture and fixtures")


def test_register_ties_to_the_gl_on_the_fixture(books: dict[str, Any]) -> None:
    bill = posted_asset_bill(books, [("1", "48200.00")], tax="purchase.ON.standard")
    create_from_bill_line(first_line(bill), books["owner"], count=2, register=True)
    result = reconcile(books["org"], AS_OF)
    row = furniture_row(result)
    assert (row.register_cost, row.gl_cost, row.cost_difference) == (
        D("48200.00"),
        D("48200.00"),
        D("0.00"),
    )
    assert row.assets == 2 and row.offending == () and row.balanced
    assert result.difference == D("0.00") and result.balanced
    body = reconciliation_json(result)
    assert (body["register_cost"], body["gl_cost"], body["difference"]) == (
        "48200.00",
        "48200.00",
        "0.00",
    )
    assert len(body["rows"]) == 6  # the six default asset types


def test_difference_names_the_offending_journal_lines(books: dict[str, Any]) -> None:
    bill = posted_asset_bill(books, [("1", "10000.00")])
    create_from_bill_line(first_line(bill), books["owner"], register=True)
    stray = posted_journal(
        books["org"],
        [("1620", "750.00", "0"), ("1010", "0", "750.00")],
        narration="Shelving, not registered",
    )
    result = reconcile(books["org"], AS_OF)
    row = furniture_row(result)
    assert row.cost_difference == D("-750.00")
    assert [(o.entry_id, o.debit, o.account_code) for o in row.offending] == [
        (str(stray.public_id), D("750.00"), "1620")
    ]
    assert row.offending[0].description == "Shelving, not registered"
    assert not result.balanced and result.difference == D("-750.00")
    # Registering an asset for the journal line explains it.
    from .asset_helpers import fixed_asset

    with org_context(books["org"]):
        debit = stray.lines.get(account__code="1620")
    from numo9.assets.models import CCAClass

    asset = fixed_asset(
        books["org"],
        books["furniture"],
        cost=D("750.00"),
        purchase_date=dt.date(2026, 6, 20),
        in_service_date=dt.date(2026, 6, 20),
        cca_class=CCAClass.objects.on(dt.date(2026, 6, 20)).get(class_no="8"),
    )
    register_asset(asset, journal_entry=stray, line_id=debit.id)
    assert reconcile(books["org"], AS_OF).balanced


def test_accumulated_amortization_and_dates(books: dict[str, Any]) -> None:
    from numo9.assets.models import CCAClass

    from .asset_helpers import fixed_asset

    # An asset brought in at conversion: cost and accumulated amortization by an opening journal.
    posted_journal(
        books["org"],
        [("1620", "8000.00", "0"), ("1621", "0", "3000.00"), ("3000", "0", "5000.00")],
        date=dt.date(2026, 1, 1),
    )
    old = fixed_asset(
        books["org"],
        books["furniture"],
        cost=D("8000.00"),
        opening_accum_dep=D("3000.00"),
        purchase_date=dt.date(2023, 1, 1),
        in_service_date=dt.date(2023, 1, 1),
        cca_class=CCAClass.objects.on(dt.date(2023, 1, 1)).get(class_no="8"),
    )
    register_asset(old)
    row = furniture_row(reconcile(books["org"], AS_OF))
    assert (row.register_accum, row.gl_accum, row.accum_difference) == (
        D("3000.00"),
        D("3000.00"),
        D("0.00"),
    )
    assert row.balanced
    # Before the opening journal's date the GL has nothing but the asset was already bought.
    early = furniture_row(reconcile(books["org"], dt.date(2025, 12, 31)))
    assert early.cost_difference == D("8000.00") and early.offending == ()
    # Drafts are not in the register.
    fixed_asset(books["org"], books["furniture"], cost=D("99.00"), number="FA-0500")
    assert furniture_row(reconcile(books["org"], AS_OF)).register_cost == D("8000.00")


def test_an_accumulated_source_adds_to_the_register(books: dict[str, Any]) -> None:
    entry = posted_journal(
        books["org"], [("6500", "120.00", "0"), ("1621", "0", "120.00")], date=dt.date(2026, 7, 31)
    )

    def runs(organisation: Any, as_of: dt.date) -> tuple[dict[int, Decimal], set[int]]:
        return {books["furniture"].pk: D("120.00")}, {entry.pk}

    recon_module.register_accumulated_source(runs)
    try:
        row = furniture_row(reconcile(books["org"], AS_OF))
    finally:
        recon_module.ACCUMULATED_SOURCES.remove(runs)
    assert (row.register_accum, row.gl_accum) == (D("120.00"), D("120.00"))
    without = furniture_row(reconcile(books["org"], AS_OF))
    assert without.accum_difference == D("-120.00")
    assert [o.entry_id for o in without.offending] == [str(entry.public_id)]
