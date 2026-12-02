"""H-06-T08 — traceability queries: forward (batch → documents, customers) and backward
(serial → receipt, supplier).

Acceptance (integration, real documents): stain batch L-2311 and saw serials received on an
approved purchase order (goods receipt, the batches / serials chosen for the PO lines), an invoice
selling 24 of the stain (first-expiry-first-out) and serial SN-042 (chosen for the invoice line),
a transfer of 6 to the Montréal store. The batch trace names the goods receipt and Cedar Supply
Co. backward and the invoice with its customer and the transfer forward, the recall list
(customers with quantities) and the quantity per location; the serial trace goes back to the
receipt and its supplier and forward to the customer. Reversals net out of the sums."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory import sources
from numo9.inventory.locations import default_location
from numo9.inventory.models import LineTracking
from numo9.inventory.movements import MovementService
from numo9.inventory.sales_hooks import movements_of
from numo9.inventory.trace import batch_trace, serial_trace
from numo9.inventory.tracking import Tracking
from numo9.ledger.models import Account
from numo9.purchases.approvals import approve as approve_po
from numo9.purchases.receipts import receive
from numo9.sales.posting import approve as approve_invoice
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.inventory_helpers import location, tracked_item
from tests.journal_helpers import people
from tests.purchase_helpers import member, po
from tests.sales_helpers import DAY, draft, sales_books
from tests.tracking_helpers import batch, batches, serial, serials, transfer, with_mode

pytestmark = pytest.mark.django_db
D = Decimal


def choose(books: dict[str, Any], source_type: str, line: Any, tracking: Tracking) -> None:
    with org_context(books["org"]):
        LineTracking(
            organisation=books["org"],
            source_type=source_type,
            source_line_id=str(line.public_id),
            tracking=tracking.as_json(),
        ).save()


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    org = books["org"]
    books.update(people(org))
    books["supplier"] = contact(org, "Cedar Supply Co.", roles=["supplier"])
    books["buyer"] = member(org, "buyer@refined.ca", "admin", "100000")
    with org_context(org):
        books["main"] = default_location(org)
        books["expense"] = Account.objects.filter(type="expense").order_by("code").first()
    books["store"] = location(org, "MTL", "Montréal Store")
    books["stain"] = with_mode(tracked_item(org, "PT-500", name="Wood stain 500 mL"), "batch")
    books["saw"] = with_mode(tracked_item(org, "SAW-9", name="Mitre saw"), "serial")
    # Received on a purchase order from Cedar Supply Co.
    order = po(books, [("60", "5.00"), ("2", "400.00")], date=DAY)
    with org_context(org):
        stain_line, saw_line = order.lines.order_by("position")
        stain_line.item, saw_line.item = books["stain"], books["saw"]
        stain_line.save()
        saw_line.save()
    order = approve_po(order, books["buyer"])
    choose(
        books,
        sources.GOODS_RECEIPT,
        stain_line,
        batches(("L-2311", "60", "2026-06-01", "2027-06-01")),
    )
    choose(books, sources.GOODS_RECEIPT, saw_line, serials("SN-042", "SN-043"))
    with org_context(org):
        stain_line.refresh_from_db()
        saw_line.refresh_from_db()
    books["receipt"] = receive(
        order, books["buyer"], [(stain_line, D(60)), (saw_line, D(2))], date=DAY
    )
    # Sold on an invoice to the Ontario customer.
    invoice = draft(books, [("24", "20.00", "sales.ON.standard"), ("1", "650.00", "")])
    with org_context(org):
        first, second = invoice.lines.order_by("position")
        first.item, second.item = books["stain"], books["saw"]
        first.save()
        second.save()
    choose(books, sources.INVOICE_REVISION, second, serials("SN-042"))
    books["invoice"] = approve_invoice(invoice, books["owner"])
    transfer(books, "stain", "6", batches(("L-2311", "6")), day=dt.date(2026, 6, 20))
    return books


def test_batch_trace_forward_and_backward(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        found = batch_trace(batch(books, "L-2311"), dt.date(2026, 6, 30))
    assert found["batch"]["number"] == "L-2311"
    assert found["batch"]["on_hand"] == "36"
    assert [(lv["location"]["code"], lv["qty"]) for lv in found["batch"]["levels"]] == [
        ("MAIN", "30"),
        ("MTL", "6"),
    ]
    assert found["received"] == "60"
    (receipt,) = found["backward"]
    assert receipt["type"] == "receipt" and receipt["qty"] == "60"
    assert receipt["contact"]["name"] == "Cedar Supply Co."
    assert receipt["source"]["type"] == sources.GOODS_RECEIPT
    assert receipt["source"]["url"].endswith(
        f"purchases/orders/{books['receipt'].receipt.purchase_order.public_id}"
    )
    assert found["suppliers"] == [
        {"id": str(books["supplier"].public_id), "name": "Cedar Supply Co.", "qty": "60"}
    ]
    sale, moved = found["forward"]
    assert (sale["type"], sale["qty"], sale["contact"]["name"]) == (
        "issue",
        "-24",
        "ON Customer Ltd",
    )
    assert sale["source"]["label"].startswith("Invoice")
    assert (
        moved["type"],
        moved["qty"],
        moved["location"]["code"],
        moved["to_location"]["code"],
    ) == (
        "transfer_out",
        "6",
        "MAIN",
        "MTL",
    )
    assert [(c["name"], c["qty"]) for c in found["customers"]] == [("ON Customer Ltd", "24")]


def test_serial_trace_back_to_the_receipt_and_supplier(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        found = serial_trace(serial(books, "SN-042"))
    assert found["serial"]["status"] == "issued" and found["serial"]["location"] is None
    origin = found["origin"]
    assert origin["type"] == "receipt" and origin["contact"]["name"] == "Cedar Supply Co."
    assert [r["type"] for r in found["chain"]] == ["receipt", "issue"]
    assert [(c["name"], c["qty"]) for c in found["customers"]] == [("ON Customer Ltd", "1")]
    with org_context(books["org"]):
        still = serial_trace(serial(books, "SN-043"))
    assert still["serial"]["location"]["code"] == "MAIN" and still["forward"] == []


def test_reversals_net_out(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        sale = movements_of(
            sources.INVOICE_REVISION, books["invoice"].current_revision.public_id, books["org"]
        )
        MovementService.reverse(sale, date=DAY, reason="Invoice voided", user=books["owner"])
        found = batch_trace(batch(books, "L-2311"), dt.date(2026, 6, 30))
    flags = [(r["type"], r["qty"], r["is_reversal"], r["reversed"]) for r in found["forward"]]
    assert ("issue", "-24", False, True) in flags and ("issue", "24", True, False) in flags
    assert found["customers"] == []
    assert found["batch"]["on_hand"] == "60"
    with org_context(books["org"]):
        assert serial(books, "SN-042").status == "in_stock"  # the saw came back too
