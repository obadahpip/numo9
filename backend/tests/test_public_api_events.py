"""W-01-T21 — the webhook event catalogue and its publish API on the transactional outbox: every
listed event that has a producer on this branch is written in the transaction of its business
change — it exists **iff** that transaction commits — once per key, with ids, numbers, amounts
and statuses only."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from django.test import Client

from numo9.banking.services import create_bank_account
from numo9.jobs.models import OutboxEvent
from numo9.public_api import events
from numo9.public_api.events import (
    EVENT_TYPES,
    SUBSCRIBABLE,
    OutsideTransaction,
    UnknownEventType,
    publish,
)
from numo9.sales.posting import approve, void
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db

PLAN_EVENTS = {
    "invoice.posted",
    "invoice.revised",
    "invoice.voided",
    "payment.received",
    "payment.refunded",
    "bill.approved",
    "stock.moved",
    "payrun.posted",
    "tax_payment.confirmed",
    "contact.updated",
}
FORBIDDEN = ("sin", "account_number", "transit", "institution", "address", "street")


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    return books


def stored(org: Any, event_type: str) -> list[OutboxEvent]:
    with org_context(org):
        return list(OutboxEvent.objects.filter(event_type=event_type).order_by("pk"))


def assert_no_sensitive(payload: Any) -> None:
    text = repr(payload).lower()
    for word in FORBIDDEN:
        assert f"'{word}" not in text, word


def test_catalogue_is_the_plan_list_plus_test_event() -> None:
    assert set(SUBSCRIBABLE) == PLAN_EVENTS
    assert set(EVENT_TYPES) == PLAN_EVENTS | {"webhook.test"}
    for event in EVENT_TYPES.values():
        assert event.fields and str(event.label) and str(event.description)
        assert not any(word in name for name in event.fields for word in FORBIDDEN)


def test_publish_refuses_unknown_type_and_runs_only_in_a_transaction(
    books: dict[str, Any],
) -> None:
    org = books["org"]
    with transaction.atomic(), pytest.raises(UnknownEventType):
        publish(org, "invoice.deleted", key="x", aggregate=("sales.invoice", "1"), payload={})
    # pytest-django wraps each test in a transaction: leave it to see "outside".
    connection = transaction.get_connection()
    saved = connection.in_atomic_block
    connection.in_atomic_block = False
    try:
        with pytest.raises(OutsideTransaction):
            publish(
                org, "contact.updated", key="y", aggregate=("contacts.contact", "1"), payload={}
            )
    finally:
        connection.in_atomic_block = saved
    assert stored(org, "contact.updated") == []


def test_invoice_posted_written_iff_the_approval_commits(books: dict[str, Any]) -> None:
    org = books["org"]
    invoice = approve(draft(books, [("10", "100.00", "sales.ON.standard")]), books["owner"])
    (event,) = stored(org, "invoice.posted")
    assert event.key == f"invoice.posted:{invoice.public_id}"
    assert (event.aggregate_type, event.aggregate_id) == ("sales.invoice", str(invoice.public_id))
    assert event.payload["number"] == invoice.number
    assert event.payload["total"] == "1130.00" and event.payload["tax_total"] == "130.00"
    assert event.payload["status"] == "approved"
    assert_no_sensitive(event.payload)

    # The same approval rolled back by a later failure in its transaction leaves no event.
    other = draft(books, [("1", "50.00", "sales.ON.standard")])

    class Boom(Exception):
        pass

    with pytest.raises(Boom), transaction.atomic():
        approve(other, books["owner"])
        assert len(stored(org, "invoice.posted")) == 2  # visible inside the transaction
        raise Boom
    assert [e.key for e in stored(org, "invoice.posted")] == [event.key]


def test_publish_is_idempotent_per_key(books: dict[str, Any]) -> None:
    org = books["org"]
    invoice = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    with org_context(org), transaction.atomic():
        again = events.invoice_posted(invoice)
    (event,) = stored(org, "invoice.posted")
    assert again.pk == event.pk


def test_void_payment_and_refund_events(books: dict[str, Any]) -> None:
    org = books["org"]
    bank = create_bank_account(org, type="chequing", display_name="TD Chequing")
    first = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    second = approve(draft(books, [("2", "100.00", "sales.ON.standard")]), books["owner"])
    void(first, books["owner"], reason="Entered twice")
    (voided,) = stored(org, "invoice.voided")
    assert voided.payload["invoice"] == str(first.public_id)
    assert voided.payload["status"] == "void"

    payment = receive_payment(
        second.contact,
        bank,
        dt.date(2026, 6, 20),
        Decimal("300.00"),
        books["owner"],
        allocations=[(second, Decimal("226.00"))],
        reference="EFT 4471",
    )
    (received,) = stored(org, "payment.received")
    assert received.payload["payment"] == str(payment.public_id)
    assert received.payload["amount"] == "300.00"
    assert received.payload["unallocated"] == "74.00"
    assert received.payload["allocations"] == [
        {"invoice": str(second.public_id), "amount": "226.00"}
    ]
    assert_no_sensitive(received.payload)

    from numo9.sales.models import CustomerCredit
    from numo9.sales.receipts import refund_credit

    with org_context(org):
        credit = CustomerCredit.objects.get(payment=payment)
    refund = refund_credit(credit, bank, dt.date(2026, 6, 25), Decimal("74.00"), books["owner"])
    (refunded,) = stored(org, "payment.refunded")
    assert refunded.payload["refund"] == str(refund.public_id)
    assert refunded.payload["payment"] == str(payment.public_id)
    assert refunded.payload["amount"] == "74.00"


def test_bill_approved_event() -> None:
    from numo9.purchases.bill_posting import approve as approve_bill
    from tests.bill_helpers import bill, bill_books

    books = bill_books()
    approved = approve_bill(
        bill(books, [("2", "40.00")], supplier_invoice_no="INV-88"), books["owner"]
    )
    (event,) = stored(books["org"], "bill.approved")
    assert event.payload["bill"] == str(approved.public_id)
    assert event.payload["number"] == approved.number
    assert event.payload["total"] == f"{approved.total:.2f}"
    assert event.payload["status"] == approved.status


def test_stock_moved_event() -> None:
    from numo9.inventory.models import MovementType
    from tests.movement_helpers import move, movement_books

    books = movement_books()
    move(books, dt.date(2026, 6, 1), ("table", "main", "4", MovementType.RECEIPT), cost="80.00")
    found = [
        e
        for e in stored(books["org"], "stock.moved")
        if e.payload["source_type"] == "tests.movement"
    ]
    (event,) = found
    (row,) = event.payload["movements"]
    assert row["item"] == str(books["table"].public_id)
    assert Decimal(row["quantity"]) == Decimal("4")
    assert row["type"] == MovementType.RECEIPT


def test_payrun_posted_event_carries_totals_only() -> None:
    from numo9.payroll.posting import post
    from tests.payroll_run_helpers import approved_run, chart_org, payroll_team

    org = chart_org()
    team = payroll_team(org)
    result = post(approved_run(org, team), team["dana"])
    (event,) = stored(org, "payrun.posted")
    assert event.payload["payrun"] == str(result.run.public_id)
    assert event.payload["workers"] == 2
    assert event.payload["gross"] == f"{result.run.gross:.2f}"
    assert event.payload["journal"] == str(result.journal.public_id)
    assert_no_sensitive(event.payload)
    assert "worker" not in repr(event.payload).lower().replace("workers", "")


def test_contact_updated_from_the_public_api_and_not_on_a_no_op(books: dict[str, Any]) -> None:
    org = books["org"]
    _key, plain = issue_key(org, ["accounting:read", "accounting:write"], created_by=books["owner"])
    client = Client()
    body = {
        "display_name": "Harbour Café",
        "roles": ["customer"],
        "legal_name": "Harbour Café Inc.",
    }
    url = "/api/public/v1/contacts/external/crm-77"
    first = client.put(url, data=body, content_type="application/json", headers=bearer(plain))
    assert first.status_code == 201
    again = client.put(url, data=body, content_type="application/json", headers=bearer(plain))
    assert again.status_code == 200
    changed = client.put(
        url,
        data={**body, "legal_name": "Harbour Café Ltd."},
        content_type="application/json",
        headers=bearer(plain),
    )
    assert changed.status_code == 200
    rows = stored(org, "contact.updated")
    assert [r.payload["change"] for r in rows] == ["created", "updated"]
    assert rows[1].payload["changed"] == ["legal_name"]
    assert rows[0].payload["external_id"] == "crm-77"


def test_tax_payment_seam(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org), transaction.atomic():
        events.tax_payment_confirmed(
            org,
            tax_payment_id="7b0e8f5e-0000-4000-8000-000000000001",
            obligation="gst_hst",
            amount=Decimal("1234.56"),
            route="provider",
            confirmed_at=dt.datetime(2026, 10, 30, 15, 0, tzinfo=dt.UTC),
            period_start=dt.date(2026, 7, 1),
            period_end=dt.date(2026, 9, 30),
        )
    (event,) = stored(org, "tax_payment.confirmed")
    assert event.payload["amount"] == "1234.56"
