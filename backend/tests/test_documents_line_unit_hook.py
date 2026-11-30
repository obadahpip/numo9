"""H-02-T08 — the line calculation hook: every document line computes its base quantity and
price per base unit from the entered unit on save (``numo9.documents.lines.apply_units``), keeps
the rounding residual, and the line APIs take and return the unit.

Acceptance: a line of 2 box @ 60.00 (1 box = 12 ea) → base 24 ea, 5.00 per each; the money stays
2 × 60.00 = 120.00.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.test import Client

from numo9.items.models import Item, Unit, UnitConversion
from numo9.purchases.models import BillLine
from numo9.sales.models import InvoiceLine
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill, bill_books
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db


def unit(org: Any, code: str) -> Unit:
    with org_context(org):
        found: Unit = Unit.objects.get(code=code, deleted_at__isnull=True)
        return found


def chair(org: Any, **fields: Any) -> Item:
    """CH-100, held in each, 1 box = 12 ea and 1 case = 2 box."""
    with org_context(org):
        item = Item(organisation=org, code="CH-100", name="Oak dining chair", **fields)
        item.save()
        for source, target, factor in (("box", "ea", "12"), ("case", "box", "2")):
            UnitConversion(
                organisation=org,
                item=item,
                from_unit=unit(org, source),
                to_unit=unit(org, target),
                factor=Decimal(factor),
            ).save()
        return item


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    books["chair"] = chair(books["org"])
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["api"] = f"/api/v1/o/{books['org'].public_id}"
    return books


def bill_line(books: dict[str, Any], quantity: str, price: str, **fields: Any) -> BillLine:
    made = bill(books, [(quantity, price)])
    with org_context(books["org"]):
        line = made.lines.get()
        for name, value in fields.items():
            setattr(line, name, value)
        line.save()
        line.refresh_from_db()
        return line


# ---- acceptance ---------------------------------------------------------------------------------


def test_two_boxes_at_sixty_are_twenty_four_each_at_five(books: dict[str, Any]) -> None:
    org = books["org"]
    line = bill_line(books, "2", "60.00", item=books["chair"], entered_unit=unit(org, "box"))
    assert line.base_qty == Decimal("24")
    assert line.base_unit_price == Decimal("5.00")
    assert line.base_qty_residual == 0
    # The money is in the entered unit: 2 box × 60.00.
    from numo9.purchases.bills import recalculate

    with org_context(org):
        recalculate(line.document)
        line.refresh_from_db()
    assert line.net == Decimal("120.00")


def test_a_case_goes_through_the_chain(books: dict[str, Any]) -> None:
    org = books["org"]
    line = bill_line(books, "1", "96.00", item=books["chair"], entered_unit=unit(org, "case"))
    assert (line.base_qty, line.base_unit_price) == (Decimal("24"), Decimal("4"))


def test_the_rounding_residual_is_kept(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        item = books["chair"]
        item.base_unit = unit(org, "box")  # held in boxes, sold by the each
        item.quantity_precision = 2
        item.save()
    line = bill_line(books, "1", "5.00", item=item, entered_unit=unit(org, "ea"))
    assert line.base_qty == Decimal("0.08")  # 1/12 box, to 2 decimals
    assert line.base_qty_residual == Decimal("0.003333333333")
    assert line.base_unit_price == Decimal("60")


def test_a_line_without_a_unit_takes_the_items_purchase_unit(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        books["chair"].purchase_unit = unit(org, "box")
        books["chair"].save()
    line = bill_line(books, "3", "60.00", item=books["chair"])
    assert line.entered_unit == unit(org, "box")
    assert line.base_qty == Decimal("36")


def test_a_line_without_an_item_has_no_base_quantity(books: dict[str, Any]) -> None:
    org = books["org"]
    line = bill_line(books, "2", "10.00", entered_unit=unit(org, "h"))
    assert line.entered_unit == unit(org, "h")
    assert (line.base_qty, line.base_unit_price) == (None, None)


def test_a_unit_without_a_path_is_refused(books: dict[str, Any]) -> None:
    org = books["org"]
    with pytest.raises(ValidationError) as refused:
        bill_line(books, "2", "10.00", item=books["chair"], entered_unit=unit(org, "kg"))
    error = refused.value.error_dict["entered_unit"][0]
    assert error.code == "inventory.unit.no_conversion"
    assert "kg" in error.message
    assert "ea" in error.message


def test_changing_the_quantity_recomputes_with_update_fields(books: dict[str, Any]) -> None:
    org = books["org"]
    line = bill_line(books, "2", "60.00", item=books["chair"], entered_unit=unit(org, "box"))
    with org_context(org):
        line.quantity = Decimal("3")
        line.save(update_fields=["quantity"])
        line.refresh_from_db()
    assert line.base_qty == Decimal("36")


def test_a_fractional_each_is_flagged(books: dict[str, Any]) -> None:
    from numo9.documents.lines import fractional_base_warning

    org = books["org"]
    line = bill_line(books, "2.5", "4.00", item=books["chair"], entered_unit=unit(org, "ea"))
    with org_context(org):
        warning = fractional_base_warning(line)
    assert warning is not None
    assert "2.5 ea" in warning
    whole = bill_line(books, "2", "4.00", item=books["chair"], entered_unit=unit(org, "ea"))
    with org_context(org):
        assert fractional_base_warning(whole) is None


def test_sales_lines_take_the_items_sales_unit() -> None:
    books = sales_books()
    org = books["org"]
    item = chair(org)
    with org_context(org):
        item.sales_unit = unit(org, "box")
        item.save()
    invoice = draft(books, [("2", "60.00", "sales.ON.standard")])
    with org_context(org):
        line = invoice.lines.get()
        line.item = item
        line.save()
        line.refresh_from_db()
    assert line.entered_unit == unit(org, "box")
    assert (line.base_qty, line.base_unit_price) == (Decimal("24"), Decimal("5"))


def test_copying_an_invoice_keeps_the_unit() -> None:
    from numo9.sales.copying import copy_document

    books = sales_books()
    org = books["org"]
    item = chair(org)
    invoice = draft(books, [("2", "60.00", "sales.ON.standard")])
    with org_context(org):
        line = invoice.lines.get()
        line.item, line.entered_unit = item, unit(org, "box")
        line.save()
    copy = copy_document(invoice, "invoice", date=dt.date(2026, 7, 1))
    with org_context(org):
        copied = InvoiceLine.objects.get(document=copy)
    assert copied.entered_unit == unit(org, "box")
    assert copied.base_qty == Decimal("24")


# ---- the line APIs ------------------------------------------------------------------------------


def _bill_body(books: dict[str, Any], **line: Any) -> dict[str, Any]:
    with org_context(books["org"]):
        tax = code_for("purchase.ON.standard", "purchase", DAY, books["org"])
    return {
        "supplier": str(books["supplier"].public_id),
        "date": DAY.isoformat(),
        "supplier_invoice_no": "CS-2001",
        "lines": [
            {
                "item": str(books["chair"].public_id),
                "description": "Oak dining chair",
                "quantity": "2",
                "unit_price": "60.00",
                "account": str(books["expense"].public_id),
                "tax_code": str(tax.public_id),
                **line,
            }
        ],
    }


def test_the_bills_api_takes_and_returns_the_unit(books: dict[str, Any]) -> None:
    box = unit(books["org"], "box")
    made = books["client"].post(
        f"{books['api']}/bills",
        _bill_body(books, unit=str(box.public_id)),
        content_type="application/json",
    )
    assert made.status_code == 201, made.json()
    row = made.json()["lines"][0]
    assert row["unit"]["code"] == "box"
    assert (row["base_qty"], row["base_unit"]["code"]) == ("24", "ea")
    assert row["base_unit_price"] == "5.000000"
    assert row["net"] == "120.00"
    assert row["unit_warning"] is None


def test_the_bills_api_refuses_a_unit_without_a_path_on_its_line(books: dict[str, Any]) -> None:
    kg = unit(books["org"], "kg")
    refused = books["client"].post(
        f"{books['api']}/bills",
        _bill_body(books, unit=str(kg.public_id)),
        content_type="application/json",
    )
    assert refused.status_code == 400
    message = refused.json()["lines"]["0"]["unit"][0]
    assert "kg" in message
    assert "Units" in message


def test_the_bills_api_refuses_an_unknown_unit(books: dict[str, Any]) -> None:
    refused = books["client"].post(
        f"{books['api']}/bills",
        _bill_body(books, unit="00000000-0000-4000-8000-000000000000"),
        content_type="application/json",
    )
    assert refused.status_code == 400
    assert "unit" in refused.json()["lines"]["0"]


def test_the_purchase_order_api_takes_an_item_and_unit(books: dict[str, Any]) -> None:
    box = unit(books["org"], "box")
    line: dict[str, str] = {
        "item": str(books["chair"].public_id),
        "unit": str(box.public_id),
        "description": "Oak dining chair",
        "quantity": "2",
        "unit_price": "60.00",
        "account": str(books["expense"].public_id),
    }
    body: dict[str, Any] = {
        "supplier": str(books["supplier"].public_id),
        "date": "2026-06-15",
        "tax_mode": "no_tax",
        "lines": [
            {
                "item": str(books["chair"].public_id),
                "unit": str(box.public_id),
                "description": "Oak dining chair",
                "quantity": "2",
                "unit_price": "60.00",
                "account": str(books["expense"].public_id),
            }
        ],
    }
    made = books["client"].post(
        f"{books['api']}/purchase-orders", body, content_type="application/json"
    )
    assert made.status_code == 201, made.json()
    row = made.json()["lines"][0]
    assert (row["item"]["code"], row["unit"]["code"], row["base_qty"]) == ("CH-100", "box", "24")
    # An edit that leaves item and unit out keeps them.
    order = made.json()
    edit = {**body, "version": order["version"]}
    edit["lines"] = [
        {k: v for k, v in line.items() if k not in ("item", "unit")}
        | {"id": row["id"], "quantity": "3"}
    ]
    changed = books["client"].patch(
        f"{books['api']}/purchase-orders/{order['id']}", edit, content_type="application/json"
    )
    assert changed.status_code == 200, changed.json()
    again = changed.json()["lines"][0]
    assert (again["unit"]["code"], again["base_qty"]) == ("box", "36")


def test_the_invoices_api_takes_and_returns_the_unit() -> None:
    books = sales_books()
    org = books["org"]
    item = chair(org)
    from tests.purchase_helpers import member

    owner = member(org, "owner@example.ca", "owner")
    client = Client()
    client.force_login(owner)
    with org_context(org):
        tax = code_for("sales.ON.standard", "sales", DAY, org)
    made = client.post(
        f"/api/v1/o/{org.public_id}/invoices",
        {
            "customer": str(books["customers"]["ON"].public_id),
            "date": DAY.isoformat(),
            "lines": [
                {
                    "item": str(item.public_id),
                    "unit": str(unit(org, "case").public_id),
                    "description": "Oak dining chair",
                    "quantity": "1",
                    "unit_price": "96.00",
                    "account": str(books["revenue"].public_id),
                    "tax_code": str(tax.public_id),
                }
            ],
        },
        content_type="application/json",
    )
    assert made.status_code == 201, made.json()
    row = made.json()["lines"][0]
    assert (row["unit"]["code"], row["base_qty"], row["base_unit_price"]) == (
        "case",
        "24",
        "4.000000",
    )
