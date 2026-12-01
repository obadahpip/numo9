"""H-04-T08 — invoice approval issues tracked stock: an issue movement per tracked line from the
default location at the costing service's cost, and one journal Dr COGS / Cr Inventory linked to
the invoice's revision. Sell 4 → Dr COGS 20 / Cr Inventory 20 (cost 5.00). Services move no
stock; an issue beyond on hand refuses the approval (nothing posted)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.accounts import cogs_account, grni_account, inventory_account
from numo9.inventory.locations import default_location
from numo9.inventory.models import MovementType, StockLevel, StockMovement
from numo9.inventory.movements import MovementLine, MovementService
from numo9.inventory.stock import InsufficientStock
from numo9.items.models import Item
from numo9.sales.models import Invoice
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.inventory_books import balance
from tests.inventory_helpers import tracked_item
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    org = books["org"]
    books["chair"] = tracked_item(org, purchase_price=Decimal("5"))
    with org_context(org):
        books["service"] = Item(organisation=org, code="SV-1", name="Delivery", type="service")
        books["service"].save()
        books["inventory"] = inventory_account(books["chair"])
        books["cogs"] = cogs_account(books["chair"])
        books["main"] = default_location(org)
    return books


def stock_in(books: dict[str, Any], qty: str = "10") -> None:
    with org_context(books["org"]):
        MovementService.record(
            [
                MovementLine(
                    books["chair"],
                    books["main"],
                    Decimal(qty),
                    MovementType.RECEIPT,
                    unit_cost=Decimal("5"),
                    contra_account=grni_account(books["org"]),
                )
            ],
            date=DAY,
            source_type="tests.opening",
            source_id="1",
            user=books["owner"],
        )


def invoice_with(books: dict[str, Any], *items: tuple[Any, str]) -> Invoice:
    made = draft(books, [(qty, "20.00", "sales.ON.standard") for _, qty in items])
    with org_context(books["org"]):
        for line, (item, _) in zip(made.lines.order_by("position"), items, strict=True):
            line.item = item
            line.save()
    return made


def on_hand(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        return Decimal(StockLevel.objects.get(item=books["chair"]).qty_on_hand)


def test_sell_four_posts_cogs_and_issues_stock(books: dict[str, Any]) -> None:
    stock_in(books)
    invoice = approve(
        invoice_with(books, (books["chair"], "4"), (books["service"], "1")), books["owner"]
    )
    assert on_hand(books) == 6
    with org_context(books["org"]):
        [issue] = StockMovement.objects.filter(type="issue")
        revision = invoice.current_revision
        assert revision is not None
    assert (issue.base_qty, issue.unit_cost, issue.total_cost) == (
        Decimal("-4"),
        Decimal("5"),
        Decimal("-20.00"),
    )
    assert (issue.source_type, issue.source_id) == (
        "sales.invoice_revision",
        str(revision.public_id),
    )
    entry = issue.journal_entry
    assert entry.source_type == "sales.invoice_revision" and entry.date == invoice.date
    assert balance(books["cogs"], entry) == Decimal("20.00")
    assert balance(books["inventory"], entry) == Decimal("-20.00")


def test_insufficient_stock_refuses_the_approval(books: dict[str, Any]) -> None:
    stock_in(books, "2")
    invoice = invoice_with(books, (books["chair"], "4"))
    with pytest.raises(InsufficientStock):
        approve(invoice, books["owner"])
    with org_context(books["org"]):
        invoice.refresh_from_db()
        assert invoice.status == "draft" and invoice.number == ""
    assert on_hand(books) == 2


def test_the_api_answers_insufficient_stock_with_409(books: dict[str, Any]) -> None:
    from django.test import Client

    stock_in(books, "2")
    invoice = invoice_with(books, (books["chair"], "4"))
    client = Client()
    client.force_login(books["owner"])
    response = client.post(
        f"/api/v1/o/{books['org'].public_id}/invoices/{invoice.public_id}/approve",
        {},
        content_type="application/json",
    )
    assert response.status_code == 409, response.content
    assert response.json()["code"] == "inventory.stock.insufficient"
    assert "Only 2 units of" in response.json()["detail"]
