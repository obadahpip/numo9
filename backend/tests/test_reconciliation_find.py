"""F-05-T06 — Find & match: search open invoices, bills and unreconciled transactions; matching
a deposit to open invoices creates the payment through the D-05 payment service.

Acceptance (integration): a deposit matched to 3 invoices creates 3 allocations (one payment,
the invoices Paid, AR down by the deposit). Also: two customers → two payments; invoices plus an
existing transaction; totals checked before anything is written; a bill matched to a withdrawal
is paid through the bill payment service (E-06-T02) — without one registered, paying is refused,
writing nothing."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.models import ReconciliationMatch, StatementLine
from numo9.banking.reconciliation.find import find_and_match, find_candidates
from numo9.ledger.models import Account, JournalLine, SystemRole
from numo9.sales.allocations import open_balance
from numo9.sales.models import CustomerPayment, Invoice, InvoiceStatus
from numo9.tenancy.context import org_context
from tests.payment_helpers import posted_bill
from tests.reconciliation_helpers import DAY, books, invoice, ledger_ref, line, money, refused

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


def _ar(made: dict[str, Any]) -> D:
    with org_context(made["org"]):
        ar = Account.objects.get(system_role=SystemRole.AR)
        rows = JournalLine.objects.filter(account=ar)
        return sum((r.debit - r.credit for r in rows), D("0"))


def test_deposit_matched_to_three_invoices_creates_three_allocations(made: dict[str, Any]) -> None:
    owed = [
        invoice(made, price, due=DAY + dt.timedelta(days=n))
        for n, price in enumerate(("100.00", "200.00", "300.00"))
    ]  # 113.00, 226.00, 339.00
    deposit = line(made, "678.00", "MOBILE DEPOSIT", reference="DEP-778")
    before = _ar(made)
    found = find_candidates(made["bank"], kinds=["invoice"])
    assert [row["open_balance"] for row in found.invoices] == ["113.00", "226.00", "339.00"]
    with org_context(made["org"]):
        plan = [(i.public_id, open_balance(i)) for i in owed]
    made_match = find_and_match([deposit], invoices=plan, user=made["owner"])
    assert made_match.source == "find" and made_match.kind == "one_to_one"
    with org_context(made["org"]):
        (payment,) = CustomerPayment.objects.all()
        assert payment.amount == D("678.00") and payment.reference == "DEP-778"
        assert payment.allocations.count() == 3
        assert {i.status for i in Invoice.objects.filter(pk__in=[o.pk for o in owed])} == {
            InvoiceStatus.PAID
        }
        assert StatementLine.objects.get(pk=deposit.pk).reconciled
        (item,) = made_match.ledger_items.all()
        assert item.entry_id == payment.journal_entry_id and item.amount == D("678.00")
    assert before - _ar(made) == D("678.00")


def test_two_customers_and_an_existing_transaction(made: dict[str, Any]) -> None:
    on = invoice(made, "100.00")  # 113.00
    bc = invoice(made, "100.00", province="BC")  # BC invoice
    with org_context(made["org"]):
        bc_owed = open_balance(bc)
    interest = money(made, "receive", "1.50")
    total = D("113.00") + bc_owed + D("1.50")
    deposit = line(made, str(total), "DEPOSIT")
    made_match = find_and_match(
        [deposit],
        invoices=[(on, D("113.00")), (bc, bc_owed)],
        ledger_refs=[ledger_ref(made, interest)],
        user=made["owner"],
    )
    assert made_match.kind == "one_to_many"
    with org_context(made["org"]):
        assert CustomerPayment.objects.count() == 2
        assert made_match.ledger_items.count() == 3


def test_totals_checked_before_writing(made: dict[str, Any]) -> None:
    owed = invoice(made, "100.00")
    deposit = line(made, "100.00", "DEPOSIT")
    with refused("banking.reconcile.difference", 422):
        find_and_match([deposit], invoices=[(owed, D("113.00"))], user=made["owner"])
    with refused("banking.reconcile.target_amount_invalid"):
        find_and_match([deposit], invoices=[(owed, D("0"))], user=made["owner"])
    with org_context(made["org"]):
        assert CustomerPayment.objects.count() == ReconciliationMatch.objects.count() == 0


def test_search_text_amount_and_ledger(made: dict[str, Any]) -> None:
    owed = invoice(made, "100.00")
    money(made, "spend", "42.17", reference="Petro-Canada")
    money(made, "spend", "10.00", reference="Coffee")
    by_number = find_candidates(made["bank"], q=owed.number, kinds=["invoice"])
    assert [row["number"] for row in by_number.invoices] == [owed.number]
    assert find_candidates(made["bank"], q="ON Customer").invoices[0]["id"] == str(owed.public_id)
    assert find_candidates(made["bank"], amount=D("99.00"), kinds=["invoice"]).invoices == []
    ledger = find_candidates(made["bank"], q="petro", kinds=["ledger"]).ledger
    assert [c.amount for c in ledger] == [D("-42.17")]
    signed = find_candidates(made["bank"], amount=D("-10.00"), kinds=["ledger"]).ledger
    assert [c.texts for c in signed] == [("Coffee",)]
    body = find_candidates(made["bank"]).as_dict()
    assert set(body) == {"invoices", "bills", "ledger_lines"}


def _bill_line(made: dict[str, Any], bill: Any) -> StatementLine:
    made["bank"].is_reconciled_tracking = True
    with org_context(made["org"]):
        made["bank"].save()
        line: StatementLine = StatementLine.objects.create(
            organisation=made["org"],
            bank_account=made["bank"],
            date=DAY,
            amount=-bill.amount_due,
            description="CHQ 001",
            fingerprint="chq-001",
        )
        return line


def test_bill_matched_creates_the_bill_payment() -> None:
    """E-06-T02 registers the bill payment service: a withdrawal matched to an open bill pays it
    (Dr AP / Cr bank) and joins the match."""
    from numo9.purchases.models import Bill, BillPayment, BillStatus
    from tests.payment_helpers import fund, payment_books

    made = payment_books()
    fund(made)
    bill = posted_bill(made, "250.00", "SUP-1")
    found = find_candidates(made["bank"], kinds=["bill"])
    assert [(row["number"], row["payable"]) for row in found.bills] == [(bill.number, True)]
    stmt = _bill_line(made, bill)
    match = find_and_match([stmt], bills=[(bill, bill.amount_due)], user=made["owner"])
    assert match.source == "find"
    with org_context(made["org"]):
        payment = BillPayment.objects.get(bill=bill)
        assert payment.amount == D("250.00") and payment.reference
        assert Bill.objects.get(pk=bill.pk).status == BillStatus.PAID


def test_bills_found_but_payment_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    from numo9.banking.reconciliation import find
    from tests.payment_helpers import payment_books

    monkeypatch.setattr(find, "BILL_PAYERS", [])
    made = payment_books()
    bill = posted_bill(made, "250.00", "SUP-1")
    found = find_candidates(made["bank"], kinds=["bill"])
    assert [(row["number"], row["payable"]) for row in found.bills] == [(bill.number, False)]
    stmt = _bill_line(made, bill)
    with refused("banking.reconcile.bill_payment_unavailable", 422):
        find_and_match([stmt], bills=[(bill, bill.amount_due)], user=made["owner"])
    with org_context(made["org"]):
        assert ReconciliationMatch.objects.count() == 0
