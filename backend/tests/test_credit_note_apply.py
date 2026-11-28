"""D-06-T04 — applying a credit note to one or more invoices: each amount ≤ the invoice's open
balance at its current revision, the total ≤ what the note has left; over-application is
refused and applies nothing; the invoices' statuses and the note's follow; nothing moves in the
GL and the AR control check holds; an application can be removed."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.banking.services import create_bank_account
from numo9.ledger.models import JournalEntry
from numo9.sales.allocations import open_balance
from numo9.sales.credit_notes import (
    CreditNoteRefused,
    apply_credit_note,
    refund_credit_note,
    unapply_credit_note,
)
from numo9.sales.ledger_check import ledger_check
from numo9.sales.models import CreditApplication, CreditNote, Invoice
from numo9.sales.posting import approve
from numo9.sales.receipts import receive_payment
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tenancy.context import org_context
from tests.credit_note_helpers import credit_note, posted_credit_note
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books["owner"] = people(books["org"])["owner"]
    books["note"] = posted_credit_note(books, "200.00", books["owner"])  # 226.00
    return books


def invoice(books: dict[str, Any], price: str = "100.00", province: str = "ON") -> Invoice:
    return approve(
        draft(books, [("1", price, f"sales.{province}.standard")], province=province),
        books["owner"],
    )


def fresh(books: dict[str, Any], *rows: Any) -> list[Any]:
    with org_context(books["org"]):
        return [type(row)._base_manager.get(pk=row.pk) for row in rows]


def test_apply_to_two_invoices_in_one_go(books: dict[str, Any]) -> None:
    first, second = invoice(books), invoice(books, "200.00")  # 113.00, 226.00
    journals = JournalEntry._base_manager.count()
    made = apply_credit_note(
        books["note"], [(first, D("113.00")), (second, D("100.00"))], books["owner"]
    )
    assert [a.amount for a in made] == [D("113.00"), D("100.00")]
    first, second, note = fresh(books, first, second, books["note"])
    with org_context(books["org"]):
        assert (open_balance(first), open_balance(second)) == (D("0.00"), D("126.00"))
    assert (first.status, second.status) == ("paid", "partially_paid")
    assert (note.amount_applied, note.remaining, note.status) == (
        D("213.00"),
        D("13.00"),
        "partially_applied",
    )
    assert JournalEntry._base_manager.count() == journals  # nothing moves in the GL
    assert ledger_check(books["org"]) == []


def nothing_applied(books: dict[str, Any]) -> None:
    (note,) = fresh(books, books["note"])
    with org_context(books["org"]):
        assert not CreditApplication.objects.exists()
    assert (note.amount_applied, note.status) == (D("0.00"), "approved")


def test_over_the_invoice_is_refused(books: dict[str, Any]) -> None:
    first, second = invoice(books), invoice(books)
    with pytest.raises(CreditNoteRefused) as over:
        apply_credit_note(
            books["note"], [(first, D("100.00")), (second, D("113.01"))], books["owner"]
        )
    assert over.value.code == "sales.credit_note.over_invoice"
    nothing_applied(books)
    with pytest.raises(CreditNoteRefused) as twice:  # the same invoice twice counts together
        apply_credit_note(
            books["note"], [(first, D("100.00")), (first, D("13.01"))], books["owner"]
        )
    assert twice.value.code == "sales.credit_note.over_invoice"
    nothing_applied(books)


def test_over_what_the_note_has_left_is_refused(books: dict[str, Any]) -> None:
    owed = invoice(books, "1000.00")  # 1,130.00
    with pytest.raises(CreditNoteRefused) as over:
        apply_credit_note(books["note"], [(owed, D("226.01"))], books["owner"])
    assert over.value.code == "sales.credit_note.over_credit"
    nothing_applied(books)
    bank = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    receive_payment(books["customers"]["BC"], bank, DAY, D("500.00"), books["owner"])
    refund_credit_note(books["note"], bank, DAY, D("26.00"), books["owner"])
    with pytest.raises(CreditNoteRefused):  # the refund is used too
        apply_credit_note(books["note"], [(owed, D("200.01"))], books["owner"])
    apply_credit_note(books["note"], [(owed, D("200.00"))], books["owner"])
    (note,) = fresh(books, books["note"])
    assert (note.remaining, note.status) == (D("0.00"), "applied")
    with pytest.raises(CreditNoteRefused) as spent:
        apply_credit_note(note, [(owed, D("0.01"))], books["owner"])
    assert spent.value.code == "sales.credit_note.not_open"


def test_limits_follow_the_current_revision(books: dict[str, Any]) -> None:
    owed = invoice(books)  # 113.00
    with org_context(books["org"]):
        opened = build_revision(Invoice._base_manager.get(pk=owed.pk))
    opened.lines[0]["quantity"] = D("2")
    opened.reason = "Two units"
    revise(owed, opened, books["owner"])  # 226.00
    apply_credit_note(books["note"], [(owed, D("226.00"))], books["owner"])
    (owed,) = fresh(books, owed)
    assert owed.status == "paid"
    assert ledger_check(books["org"]) == []


def test_wrong_invoices_and_amounts_are_refused(books: dict[str, Any]) -> None:
    other = invoice(books, province="BC")
    with pytest.raises(CreditNoteRefused) as wrong:
        apply_credit_note(books["note"], [(other, D("1.00"))], books["owner"])
    assert wrong.value.code == "sales.credit_note.wrong_invoice"
    draft_invoice = draft(books, [("1", "10.00", "sales.ON.standard")])
    with pytest.raises(CreditNoteRefused):
        apply_credit_note(books["note"], [(draft_invoice, D("1.00"))], books["owner"])
    with pytest.raises(CreditNoteRefused) as zero:
        apply_credit_note(books["note"], [(invoice(books), D("0.00"))], books["owner"])
    assert zero.value.code == "sales.credit_note.not_positive"
    unposted = credit_note(books, [("1", "10.00", "sales.ON.standard")])
    with pytest.raises(CreditNoteRefused) as not_open:
        apply_credit_note(unposted, [(invoice(books), D("1.00"))], books["owner"])
    assert not_open.value.code == "sales.credit_note.not_open"
    nothing_applied(books)


def test_unapply_gives_it_back(books: dict[str, Any]) -> None:
    owed = invoice(books)
    (made,) = apply_credit_note(books["note"], [(owed, D("113.00"))], books["owner"])
    unapply_credit_note(made, books["owner"])
    owed, note = fresh(books, owed, books["note"])
    with org_context(books["org"]):
        assert open_balance(owed) == D("113.00")
        live = CreditApplication.objects.filter(reversed_at__isnull=True).aggregate(
            total=Sum("amount")
        )["total"]
    assert (owed.status, note.status, note.remaining, live) == (
        "approved",
        "approved",
        D("226.00"),
        None,
    )
    assert isinstance(note, CreditNote) and ledger_check(books["org"]) == []
