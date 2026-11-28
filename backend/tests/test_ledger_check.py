"""D-05-T12 — data validation: the AR control account = Σ open current revisions − credits, on
the 50 fixture invoices (D-03a-T18) with payments (partial, full, over), a prepayment, a credit
applied and refunded, a credit note and a revision; ``manage.py ledger_check`` passes, and a
books inconsistency is reported naming the customer."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import CommandError, call_command

from numo9.banking.services import create_bank_account
from numo9.sales.fixtures import build_invoice_fixtures
from numo9.sales.ledger_check import ar_control, check_ar_control, ledger_check
from numo9.sales.models import CustomerCredit, Invoice, InvoiceRevision
from numo9.sales.receipts import apply_credit, receive_payment, refund_credit
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from tests.credit_note_helpers import posted_credit_note
from tests.journal_helpers import people
from tests.sales_helpers import sales_books

pytestmark = [pytest.mark.django_db, pytest.mark.data_validation]
D = Decimal
DAY = dt.date(2026, 7, 15)


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books["owner"] = people(books["org"])["owner"]
    books["bank"] = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    books["invoices"] = build_invoice_fixtures(books["org"], books["owner"])
    return books


def posted(books: dict[str, Any]) -> list[Invoice]:
    with org_context(books["org"]):
        return [
            Invoice._base_manager.get(pk=invoice.pk)
            for invoice in books["invoices"]
            if invoice.status == "approved"
        ]


def activity(books: dict[str, Any]) -> None:
    """Payments, credits, refunds, a credit note and a revision on the fixture invoices."""
    owner, bank = books["owner"], books["bank"]
    open_ = posted(books)
    first, second, third, fourth = (open_[i] for i in (0, 1, 2, 3))
    receive_payment(first.contact, bank, DAY, D(first.total) / 2, owner)  # partial
    receive_payment(second.contact, bank, DAY, D("100000.00"), owner)  # pays all + overpayment
    receive_payment(third.contact, bank, DAY, D(third.total), owner, allocations=[])  # prepayment
    with org_context(books["org"]):
        credit = CustomerCredit.objects.filter(contact=third.contact).get()
        target = Invoice._base_manager.get(pk=third.pk)
    apply_credit(credit, target, D(target.total) / 4, owner)
    refund_credit(credit, bank, DAY, D("1.00"), owner)
    posted_credit_note(books, "10.00", owner, contact=fourth.contact)
    with org_context(books["org"]):
        draft_ = build_revision(Invoice._base_manager.get(pk=fourth.pk))
    draft_.lines[0]["quantity"] = D(draft_.lines[0]["quantity"]) + 1
    draft_.reason = "One more"
    revise(fourth, draft_, owner)


def test_ar_control_equals_open_current_revisions_less_credits(books: dict[str, Any]) -> None:
    assert ledger_check(books["org"]) == []  # the fixtures alone
    activity(books)
    assert ledger_check(books["org"]) == []
    rows = ar_control(books["org"])
    assert any(row.credits > 0 for row in rows.values())  # the overpayment and the prepayment
    assert any(row.credit_notes > 0 for row in rows.values())
    assert sum((row.ledger for row in rows.values()), D(0)) == sum(
        (row.expected for row in rows.values()), D(0)
    )
    call_command("ledger_check", org=str(books["org"].public_id))


def test_an_inconsistency_is_reported_naming_the_customer(books: dict[str, Any]) -> None:
    activity(books)
    with org_context(books["org"]):  # a revision's total that its journal doesn't carry
        invoice = Invoice._base_manager.get(pk=posted(books)[5].pk)
        InvoiceRevision._base_manager.filter(invoice=invoice, superseded_at__isnull=True).update(
            total=invoice.total + 1
        )
        name = invoice.contact.display_name
    failures = check_ar_control(books["org"])
    assert [(f["check"], f["contact"]) for f in failures] == [
        ("ar_control", name),
        ("ar_control_total", ""),
    ]
    assert D(failures[0]["expected"]) == D(failures[0]["actual"]) + 1
    with pytest.raises(CommandError):
        call_command("ledger_check", org=str(books["org"].public_id))
