"""D-06-T05 — refunding a credit note to the bank: posts Dr accounts receivable (the customer's
credit) / Cr the bank, dated; no more than the note has left; the bank and AR lock dates refuse;
a draft or void note can't be refunded; the statement shows the refund on its own date and the
AR control check holds."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.banking.services import create_bank_account
from numo9.ledger.models import JournalLine
from numo9.orgsettings.locks import LockedPeriod
from numo9.orgsettings.models import LockDate
from numo9.sales.credit_notes import CreditNoteRefused, refund_credit_note
from numo9.sales.current import RECEIVABLES
from numo9.sales.ledger_check import ledger_check
from numo9.sales.models import CreditNote
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.credit_note_helpers import credit_note, posted_credit_note
from tests.journal_helpers import people
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db
D = Decimal
LATER = DAY + dt.timedelta(days=5)


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books["owner"] = people(books["org"])["owner"]
    books["bank"] = create_bank_account(books["org"], type="chequing", display_name="TD Chequing")
    books["customer"] = books["customers"]["ON"]
    # money in the bank (F-07: a refund can't overdraw it without a reason)
    receive_payment(books["customers"]["BC"], books["bank"], DAY, D("1000.00"), books["owner"])
    books["note"] = posted_credit_note(books, "100.00", books["owner"])  # 113.00
    return books


def balance(books: dict[str, Any], **filters: Any) -> Decimal:
    with org_context(books["org"]):
        sums = JournalLine.objects.filter(**filters).aggregate(d=Sum("debit"), c=Sum("credit"))
    return (sums["d"] or D(0)) - (sums["c"] or D(0))


def test_refund_posts_dr_ar_cr_bank(books: dict[str, Any]) -> None:
    note, bank = books["note"], books["bank"]
    assert balance(books, account__system_role="ar", contact=books["customer"]) == D("-113.00")
    refund = refund_credit_note(note, bank, LATER, D("40.00"), books["owner"], reference="Chq 7")
    assert refund.journal_entry is not None
    with org_context(books["org"]):
        rows = [
            (line.account_id, line.debit, line.credit, line.contact_id)
            for line in refund.journal_entry.lines.order_by("-debit")
        ]
        note = CreditNote.objects.get(pk=note.pk)
        ar = JournalLine.objects.filter(entry=refund.journal_entry, debit__gt=0).first()
        assert ar is not None and ar.account.system_role == "ar"
    assert rows == [
        (ar.account_id, D("40.00"), D("0.00"), books["customer"].pk),
        (bank.gl_account_id, D("0.00"), D("40.00"), None),
    ]
    assert refund.journal_entry.date == LATER
    assert (note.amount_refunded, note.remaining, note.status) == (
        D("40.00"),
        D("73.00"),
        "partially_applied",
    )
    assert balance(books, account__system_role="ar", contact=books["customer"]) == D("-73.00")
    assert balance(books, account=bank.gl_account) == D("960.00")
    assert ledger_check(books["org"]) == []


def test_no_more_than_the_note_has_left(books: dict[str, Any]) -> None:
    note = books["note"]
    with pytest.raises(CreditNoteRefused) as over:
        refund_credit_note(note, books["bank"], LATER, D("113.01"), books["owner"])
    assert over.value.code == "sales.credit_note.over_refund"
    with pytest.raises(CreditNoteRefused):
        refund_credit_note(note, books["bank"], LATER, D("0.00"), books["owner"])
    refund_credit_note(note, books["bank"], LATER, D("113.00"), books["owner"])
    with org_context(books["org"]):
        note.refresh_from_db()
        assert (note.remaining, note.status) == (D("0.00"), "applied")
    with pytest.raises(CreditNoteRefused) as spent:
        refund_credit_note(note, books["bank"], LATER, D("0.01"), books["owner"])
    assert spent.value.code == "sales.credit_note.not_open"


def test_a_draft_or_an_earlier_date_is_refused(books: dict[str, Any]) -> None:
    unposted = credit_note(books, [("1", "10.00", "sales.ON.standard")])
    with pytest.raises(CreditNoteRefused) as draft:
        refund_credit_note(unposted, books["bank"], LATER, D("1.00"), books["owner"])
    assert draft.value.code == "sales.credit_note.not_open"
    with pytest.raises(CreditNoteRefused) as early:
        refund_credit_note(
            books["note"], books["bank"], DAY - dt.timedelta(days=1), D("1.00"), books["owner"]
        )
    assert early.value.code == "sales.credit_note.refund_before_note"


@pytest.mark.parametrize("module", ["bank", "ar"])
def test_lock_dates_refuse_and_change_nothing(books: dict[str, Any], module: str) -> None:
    with org_context(books["org"]):
        LockDate(organisation=books["org"], module=module, level="everyone", date=LATER).save()
    with pytest.raises(LockedPeriod):
        refund_credit_note(books["note"], books["bank"], LATER, D("10.00"), books["owner"])
    with org_context(books["org"]):
        note = CreditNote.objects.get(pk=books["note"].pk)
        assert (note.amount_refunded, note.refunds.count()) == (D("0.00"), 0)


def test_the_statement_shows_the_refund_on_its_date(books: dict[str, Any]) -> None:
    refund_credit_note(books["note"], books["bank"], LATER, D("13.00"), books["owner"])
    with org_context(books["org"]):
        moves = RECEIVABLES.activity(books["customer"], DAY, LATER)
        before = RECEIVABLES.open_items(books["customer"], DAY)
        after = RECEIVABLES.open_items(books["customer"], LATER)
    number = books["note"].number
    assert sorted((m.date, m.amount) for m in moves) == [(DAY, D("-113.00")), (LATER, D("13.00"))]
    assert [(i.document, i.outstanding) for i in before] == [(number, D("-113.00"))]
    assert [(i.document, i.outstanding) for i in after] == [(number, D("-100.00"))]
