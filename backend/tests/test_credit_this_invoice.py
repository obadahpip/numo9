"""D-06-T02 — "Credit this invoice": a draft credit note with the lines of the invoice's current
revision (never a superseded one), the same customer, currency and tax; totals equal the
revision's; approving and applying it closes the invoice; a draft or void invoice is refused."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.audit.models import AuditEvent
from numo9.sales.credit_notes import CreditNoteRefused, apply_credit_note, approve, credit_invoice
from numo9.sales.ledger_check import ledger_check
from numo9.sales.models import Invoice, InvoiceLine
from numo9.sales.posting import approve as approve_invoice
from numo9.sales.posting import void
from numo9.sales.revise import revise
from numo9.sales.revisions import build_revision
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import DAY, draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal
LINE = ("description", "quantity", "unit_price", "discount_type", "discount_value",
        "account_id", "tax_code_id", "tracking")  # fmt: skip


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    invoice = draft(
        books,
        [("10", "100.00", "sales.ON.standard"), ("2", "25.00", "sales.zero_rated")],
        reference="PO 88",
    )
    books["invoice"] = approve_invoice(invoice, books["owner"])
    return books


def lines(document: Any) -> list[tuple[Any, ...]]:
    return [
        tuple(getattr(line, name) for name in LINE)
        for line in document.lines.order_by("position", "pk")
    ]


def test_lines_equal_the_current_revision(books: dict[str, Any]) -> None:
    invoice = books["invoice"]
    with org_context(books["org"]):
        opened = build_revision(Invoice._base_manager.get(pk=invoice.pk))
    opened.lines[0]["quantity"] = D("9")
    opened.lines[0]["description"] = "Nine hours"
    opened.reason = "Nine hours, not ten"
    revision = revise(invoice, opened, books["owner"])
    note = credit_invoice(invoice, books["owner"], date=dt.date(2026, 7, 1))
    with org_context(books["org"]):
        invoice = Invoice._base_manager.get(pk=invoice.pk)
        assert note.status == "draft" and note.number == ""
        assert (note.invoice_id, note.contact_id, note.currency, note.tax_mode) == (
            invoice.pk,
            invoice.contact_id,
            invoice.currency,
            invoice.tax_mode,
        )
        assert note.reference == revision.number_display == f"{invoice.number}-1"
        assert note.date == dt.date(2026, 7, 1)
        assert lines(note) == lines(invoice)
        assert note.lines.first().quantity == D("9")  # type: ignore[union-attr]
        assert (note.subtotal, note.tax_total, note.total) == (
            invoice.subtotal,
            invoice.tax_total,
            revision.total,
        )
        event = AuditEvent.objects.get(action="sales.credit_note.copied")
        assert event.meta["from"] == f"invoice {revision.number_display}"
    approve(note, books["owner"])
    apply_credit_note(note, [(invoice, revision.total)], books["owner"])
    with org_context(books["org"]):
        invoice.refresh_from_db()
        note.refresh_from_db()
    assert (invoice.status, note.status) == ("paid", "applied")
    assert ledger_check(books["org"]) == []


def test_a_draft_or_void_invoice_is_refused(books: dict[str, Any]) -> None:
    with pytest.raises(CreditNoteRefused) as unposted:
        credit_invoice(draft(books, [("1", "10.00", "sales.ON.standard")]), books["owner"])
    assert unposted.value.code == "sales.credit_note.invoice_not_posted"
    void(books["invoice"], books["owner"], date=DAY, reason="Wrong customer")
    with pytest.raises(CreditNoteRefused):
        credit_invoice(books["invoice"], books["owner"])


def test_untouched_invoice_copies_its_lines(books: dict[str, Any]) -> None:
    note = credit_invoice(books["invoice"], books["owner"])
    with org_context(books["org"]):
        assert lines(note) == lines(books["invoice"])
        assert InvoiceLine.objects.filter(document=books["invoice"]).count() == 2
        assert note.total == books["invoice"].total
        assert code_for("sales.ON.standard", "sales", DAY, books["org"]).pk in {
            line[6] for line in lines(note)
        }
