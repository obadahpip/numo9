"""E-03-T06 — using a supplier credit: applied to two bills in one go (each ≤ the bill's open
balance, the total ≤ what the credit has left), which reduces the bills' balances and moves their
status; refusals change nothing; a refund received into a bank account posts Dr bank / Cr AP and
is limited to what is left."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.services import create_bank_account
from numo9.ledger.models import JournalLine, SystemRole
from numo9.purchases.bill_posting import BillRefused, void
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.purchases.models import (
    Bill,
    BillStatus,
    SupplierCredit,
    SupplierCreditApplication,
    SupplierCreditStatus,
)
from numo9.purchases.supplier_credits import (
    SupplierCreditRefused,
    apply_to_bills,
    approve,
    open_bills,
    refund,
)
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill
from tests.test_supplier_credit_posting import books as books  # noqa: F401  (the fixture)
from tests.test_supplier_credit_posting import credit

pytestmark = pytest.mark.django_db
D = Decimal


def posted_bill(books: dict[str, Any], price: str, number: str, **fields: Any) -> Bill:
    return approve_bill(
        bill(books, [("1", price)], supplier_invoice_no=number, **fields), books["owner"]
    )


def approved_credit(books: dict[str, Any], price: str, **fields: Any) -> SupplierCredit:
    return approve(
        credit(books, [("1", price)], tax="", tax_mode="no_tax", **fields), books["owner"]
    )


def test_apply_to_two_bills_reduces_their_balances(books: dict[str, Any]) -> None:
    first = posted_bill(books, "300.00", "A-1")
    second = posted_bill(books, "200.00", "A-2")
    note = approved_credit(books, "400.00")
    with org_context(books["org"]):
        assert [b.pk for b in open_bills(note)] == [first.pk, second.pk]
    made = apply_to_bills(note, [(first, D("300.00")), (second, D("50.00"))], books["owner"])
    assert len(made) == 2
    with org_context(books["org"]):
        first.refresh_from_db()
        second.refresh_from_db()
        note.refresh_from_db()
        assert (first.amount_due, first.status) == (D("0.00"), BillStatus.PAID)
        assert (second.amount_due, second.status) == (D("150.00"), BillStatus.PARTIALLY_PAID)
        assert note.amount_applied == D("350.00") and note.remaining == D("50.00")
        assert note.status == SupplierCreditStatus.PARTIALLY_APPLIED
        assert SupplierCreditApplication.objects.filter(credit=note).count() == 2
        assert [b.pk for b in open_bills(note)] == [second.pk]
    # applying the rest uses the credit up
    apply_to_bills(note, [(second, D("50.00"))], books["owner"])
    with org_context(books["org"]):
        note.refresh_from_db()
        assert note.status == SupplierCreditStatus.APPLIED and note.remaining == D("0.00")


def test_refusals_change_nothing(books: dict[str, Any]) -> None:
    first = posted_bill(books, "100.00", "B-1")
    second = posted_bill(books, "100.00", "B-2")
    note = approved_credit(books, "150.00")
    cases = [
        ([(first, D("100.01"))], "purchases.supplier_credit.over_bill"),
        ([(first, D("100.00")), (second, D("60.00"))], "purchases.supplier_credit.over_credit"),
        ([(first, D("0"))], "purchases.supplier_credit.not_positive"),
        ([], "purchases.supplier_credit.no_bills"),
        ([(first, D("10")), (first, D("10"))], "purchases.supplier_credit.repeated_bill"),
    ]
    for plan, code in cases:
        with pytest.raises(SupplierCreditRefused) as error:
            apply_to_bills(note, plan, books["owner"])
        assert error.value.code == code
    other = posted_bill(books, "50.00", "B-3", supplier="other")
    with pytest.raises(SupplierCreditRefused) as error:
        apply_to_bills(note, [(first, D("10")), (other, D("10"))], books["owner"])
    assert error.value.code == "purchases.supplier_credit.wrong_supplier"
    draft = bill(books, [("1", "40.00")], supplier_invoice_no="B-4")
    with pytest.raises(SupplierCreditRefused) as error:
        apply_to_bills(note, [(draft, D("10"))], books["owner"])
    assert error.value.code == "purchases.supplier_credit.bill_not_open"
    with pytest.raises(SupplierCreditRefused) as error:
        apply_to_bills(note, [(first, D("10"))], books["owner"], date=DAY - dt.timedelta(days=1))
    assert error.value.code == "purchases.supplier_credit.before_credit"
    unapproved = credit(books, [("1", "10.00")], tax="", tax_mode="no_tax")
    with pytest.raises(SupplierCreditRefused) as error:
        apply_to_bills(unapproved, [(first, D("5"))], books["owner"])
    assert error.value.code == "purchases.supplier_credit.not_usable"
    with org_context(books["org"]):
        first.refresh_from_db()
        note.refresh_from_db()
        assert first.amount_credited == D("0") and first.status == BillStatus.AWAITING_PAYMENT
        assert note.amount_applied == D("0") and note.status == SupplierCreditStatus.APPROVED
        assert not SupplierCreditApplication.objects.exists()


def test_a_credited_bill_cant_be_voided(books: dict[str, Any]) -> None:
    target = posted_bill(books, "100.00", "V-1")
    apply_to_bills(approved_credit(books, "20.00"), [(target, D("20.00"))], books["owner"])
    with pytest.raises(BillRefused) as error:
        void(target, books["owner"])
    assert error.value.code == "purchases.bill.not_voidable"


def test_refund_posts_bank_and_ap(books: dict[str, Any]) -> None:
    bank = create_bank_account(books["org"], type="chequing", display_name="RBC Chequing")
    note = approved_credit(books, "80.00")
    later = DAY + dt.timedelta(days=5)
    done = refund(note, bank, later, D("30.00"), books["owner"], reference="  EFT  123 ")
    with org_context(books["org"]):
        note.refresh_from_db()
        assert note.amount_refunded == D("30.00") and note.remaining == D("50.00")
        assert note.status == SupplierCreditStatus.PARTIALLY_APPLIED
        assert done.reference == "EFT 123" and done.journal_entry is not None
        entry = done.journal_entry
        assert entry.date == later and entry.source_type == "purchases.supplier_credit_refund"
        lines = {
            (line.account.system_role or line.account_id): (
                line.debit,
                line.credit,
                line.contact_id,
            )
            for line in JournalLine.objects.filter(entry=entry).select_related("account")
        }
        assert lines[bank.gl_account_id] == (D("30.00"), D("0"), None)
        assert lines[SystemRole.AP] == (D("0"), D("30.00"), books["supplier"].pk)
    for amount in ("50.01", "0"):
        with pytest.raises(SupplierCreditRefused) as error:
            refund(note, bank, later, D(amount), books["owner"])
        assert error.value.code == "purchases.supplier_credit.over_refund"
    refund(note, bank, later, D("50.00"), books["owner"])
    with org_context(books["org"]):
        note.refresh_from_db()
        assert note.status == SupplierCreditStatus.APPLIED
    with pytest.raises(SupplierCreditRefused) as error:
        refund(note, bank, later, D("1.00"), books["owner"])
    assert error.value.code == "purchases.supplier_credit.not_usable"
