"""D-03b-T09 — payment re-allocation on revision: allocations stay; when what is paid is more
than the revised total the excess moves to a customer credit (D-05 ``CustomerCredit``): invoice
101 paid 1,130.00, revised to 1,017.00 → Paid, a credit of 113.00 applicable to the next invoice;
a credit or a credit note used on the invoice has the excess back; AR = Σ open current revisions
− credits throughout; a revision that raises the total re-opens the balance."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.banking.services import create_bank_account
from numo9.ledger.models import JournalLine
from numo9.sales.allocations import AllocationRefused, allocate, open_balance
from numo9.sales.credit_notes import apply_credit_note
from numo9.sales.ledger_check import ledger_check
from numo9.sales.models import (
    CreditNote,
    CustomerCredit,
    CustomerPayment,
    Invoice,
    PaymentAllocation,
)
from numo9.sales.posting import approve
from numo9.sales.receipts import apply_credit, receive_payment
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from tests.credit_note_helpers import posted_credit_note
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    books["bank"] = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    books["customer"] = books["customers"]["ON"]
    books["invoice"] = approve(
        draft(books, [("10", "100.00", "sales.ON.standard")]), books["owner"]
    )  # 1,000.00 + HST 130.00 = 1,130.00
    return books


def revised(books: dict[str, Any], quantity: str) -> Any:
    with org_context(books["org"]):
        invoice = Invoice._base_manager.get(pk=books["invoice"].pk)
        opened = build_revision(invoice)
    opened.lines[0]["quantity"] = D(quantity)
    opened.reason = f"{quantity} hours"
    return revise(invoice, opened, books["owner"])


def state(books: dict[str, Any]) -> tuple[Invoice, Decimal]:
    with org_context(books["org"]):
        invoice = Invoice._base_manager.get(pk=books["invoice"].pk)
        net = JournalLine.objects.filter(
            account__system_role="ar", contact=books["customer"]
        ).aggregate(net=Sum("debit") - Sum("credit"))["net"]
        return invoice, D(net or 0)


def test_paid_1130_revised_1017_moves_113_to_credit(books: dict[str, Any]) -> None:
    paid = receive_payment(books["customer"], books["bank"], DAY, D("1130.00"), books["owner"])
    revision = revised(books, "9")  # 1,017.00
    invoice, ar = state(books)
    with org_context(books["org"]):
        (credit,) = CustomerCredit.objects.filter(contact=books["customer"])
        live = PaymentAllocation.objects.filter(invoice=invoice, reversed_at__isnull=True)
        assert [(a.payment_id, a.amount) for a in live] == [(paid.pk, D("1017.00"))]
        assert PaymentAllocation.objects.filter(reversed_at__isnull=False).count() == 1
        assert (credit.source, credit.amount, credit.remaining) == (
            "revision",
            D("113.00"),
            D("113.00"),
        )
        assert (credit.payment, credit.revision) == (paid, revision)
        assert open_balance(invoice) == D("0.00")
    assert (invoice.status, invoice.amount_paid, invoice.total) == (
        "paid",
        D("1017.00"),
        D("1017.00"),
    )
    assert ar == D("-113.00")  # the customer's credit on AR
    assert ledger_check(books["org"]) == []
    # the credit is used like an overpayment, and the payment can't be allocated again
    nxt = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    with pytest.raises(AllocationRefused) as twice:
        allocate(paid, [(nxt, D("1.00"))], books["owner"])
    assert twice.value.code == "sales.allocation.over_source"
    apply_credit(credit, nxt, D("113.00"), books["owner"])
    with org_context(books["org"]):
        nxt.refresh_from_db()
    assert nxt.status == "paid" and ledger_check(books["org"]) == []


def test_partial_payment_above_the_new_total(books: dict[str, Any]) -> None:
    receive_payment(books["customer"], books["bank"], DAY, D("600.00"), books["owner"])
    revised(books, "5")  # 565.00
    invoice, ar = state(books)
    with org_context(books["org"]):
        assert CustomerCredit.objects.get().amount == D("35.00")
    assert (invoice.status, ar) == ("paid", D("-35.00"))
    revised(books, "6")  # 678.00: the credit stays, the invoice owes 113.00 again
    invoice, ar = state(books)
    with org_context(books["org"]):
        assert open_balance(invoice) == D("113.00")
        assert CustomerCredit.objects.get().remaining == D("35.00")
    assert (invoice.status, ar) == ("partially_paid", D("78.00"))
    assert ledger_check(books["org"]) == []


def test_below_paid_by_two_payments_releases_newest_first(books: dict[str, Any]) -> None:
    first = receive_payment(books["customer"], books["bank"], DAY, D("1000.00"), books["owner"])
    second = receive_payment(books["customer"], books["bank"], DAY, D("130.00"), books["owner"])
    revised(books, "8")  # 904.00: 226.00 to release — the 130.00 payment, then 96.00
    invoice, ar = state(books)
    with org_context(books["org"]):
        live = PaymentAllocation.objects.filter(invoice=invoice, reversed_at__isnull=True)
        assert [(a.payment_id, a.amount) for a in live] == [(first.pk, D("904.00"))]
        credits = sorted(
            (c.payment_id, c.amount) for c in CustomerCredit.objects.filter(source="revision")
        )
        assert credits == sorted([(first.pk, D("96.00")), (second.pk, D("130.00"))])
        assert {p.pk: p.unallocated for p in CustomerPayment.objects.all()} == {
            first.pk: D("96.00"),
            second.pk: D("130.00"),
        }
    assert ar == D("-226.00") and ledger_check(books["org"]) == []


def test_a_credit_and_a_credit_note_have_the_excess_back(books: dict[str, Any]) -> None:
    receive_payment(books["customer"], books["bank"], DAY, D("500.00"), books["owner"])
    note = posted_credit_note(books, "100.00", books["owner"])  # 113.00
    apply_credit_note(note, [(books["invoice"], D("113.00"))], books["owner"])
    # 500.00 paid by the payment (auto-allocated), 113.00 by the note: 613.00 covered
    revised(books, "5")  # 565.00 → 48.00 released from the payment (newest kind first)
    invoice, _ar = state(books)
    with org_context(books["org"]):
        assert CustomerCredit.objects.get().amount == D("48.00")
        note.refresh_from_db()
        assert note.remaining == D("0.00")
    assert invoice.status == "paid" and ledger_check(books["org"]) == []
    revised(books, "1")  # 113.00 → the payment's 452.00 released, the note keeps 113.00
    with org_context(books["org"]):
        assert sum(c.amount for c in CustomerCredit.objects.all()) == D("500.00")
        note.refresh_from_db()
        assert (note.remaining, note.status) == (D("0.00"), "applied")
    revised(books, "0.5")  # 56.50 → the note has 56.50 back
    invoice, _ar = state(books)
    with org_context(books["org"]):
        note = CreditNote.objects.get(pk=note.pk)
    assert (note.remaining, note.status) == (D("56.50"), "partially_applied")
    assert invoice.status == "paid" and ledger_check(books["org"]) == []


def test_a_customer_credit_used_on_the_invoice_has_it_back(books: dict[str, Any]) -> None:
    receive_payment(
        books["customer"], books["bank"], DAY, D("200.00"), books["owner"], allocations=[]
    )
    with org_context(books["org"]):
        credit = CustomerCredit.objects.get()
    apply_credit(credit, books["invoice"], D("200.00"), books["owner"])
    revised(books, "1")  # 113.00 → 87.00 back on the credit, no new credit
    with org_context(books["org"]):
        credit.refresh_from_db()
        assert CustomerCredit.objects.count() == 1 and credit.remaining == D("87.00")
    assert ledger_check(books["org"]) == []
