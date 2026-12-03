"""FN-04-T08 — supplier interest: recorded from a supplier statement line or accrued per the
supplier's terms, posted Dr interest expense (penalty account when not deductible) / Cr AP.

Acceptance (integration): supplier interest posts to the configured account; the not-deductible
flag is stored (and listed for the K-07 tax-adjustment suggestion). Also: a statement line is
recorded once, an interest line matching one of our documents is refused; accrual uses the
bill's overdue balance day by day (a partial payment, the holdback left out) and the bill's or
the supplier's term, one bill per supplier, the next accrual starts where the last ended, interest
bills never accrue interest, preview writes nothing.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.services import create_bank_account
from numo9.contacts.models import Contact, PaymentTerm
from numo9.contacts.supplier_statements import add_line, create_manual_statement
from numo9.finance.credit_accounts import CreditTermsRefused
from numo9.finance.models import SupplierInterest
from numo9.finance.supplier_interest import (
    accrue,
    non_deductible_interest,
    preview_accrual,
    record_from_statement,
)
from numo9.ledger.models import Account, JournalLine
from numo9.purchases.bill_payments import pay_bill
from numo9.purchases.bill_posting import approve
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill, bill_books
from tests.payment_helpers import fund

pytestmark = pytest.mark.django_db
D = Decimal
DUE = dt.date(2026, 10, 16)


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    org = books["org"]
    with org_context(org):
        books["term"] = PaymentTerm.objects.create(
            organisation=org,
            name_i18n={"en-ca": "Net 30, 2 % a month"},
            days=30,
            late_interest_pct=D("2"),
            late_interest_period="month",
            late_interest_grace_days=10,
        )
        books["interest"] = Account.objects.get(code="6050")  # the template's Interest expense
    books["bank"] = create_bank_account(org, type="chequing", display_name="TD Chequing")
    fund(books)
    return books


def posted(books: dict[str, Any], price: str, *, supplier: str = "supplier", **fields: Any) -> Any:
    made = bill(books, [("1", price)], supplier=supplier, due_date=DUE, **fields)
    with org_context(books["org"]):
        made.terms = fields.get("terms", books["term"])
        made.save(update_fields=["terms"])
    return approve(made, books["owner"])


def journal(bill_: Any) -> dict[str, Decimal]:
    out: dict[str, Decimal] = {}
    with org_context(bill_.organisation):
        for row in JournalLine.objects.filter(entry=bill_.journal_entry).select_related("account"):
            key = row.account.system_role or row.account.code
            out[key] = out.get(key, D("0")) + row.debit - row.credit
    return out


def test_record_from_a_statement_line(books: dict[str, Any]) -> None:
    org = books["org"]
    ours = posted(books, "1000.00", supplier_invoice_no="CS-1001")
    with org_context(org):
        statement = create_manual_statement(books["supplier"], dt.date(2026, 11, 30))
        add_line(statement, ours.date, D("1000.00"), invoice_number="CS-1001")
        interest = add_line(
            statement,
            dt.date(2026, 11, 30),
            D("36.00"),
            reference="FC-2211",
            description="Finance charge on overdue balance",
        )
        matched = statement.lines.get(invoice_number="CS-1001")
    record = record_from_statement(interest, books["owner"])
    with org_context(org):
        record.refresh_from_db()
        made = record.bill
        assert (made.status, made.date, made.supplier_invoice_no, made.total) == (
            "awaiting_payment",
            dt.date(2026, 11, 30),
            "FC-2211",
            D("36.00"),
        )
        (line,) = made.lines.all()
        assert line.tax_code is not None
        assert (line.account_id, line.tax_code.code, line.description) == (
            books["interest"].pk,
            "purchase.exempt",
            "Finance charge on overdue balance",
        )
        assert (record.source, record.non_deductible, record.statement_line_id) == (
            "statement",
            False,
            interest.pk,
        )
    assert journal(made) == {"6050": D("36.00"), "ap": D("-36.00")}  # Dr expense / Cr AP
    with pytest.raises(CreditTermsRefused) as again:
        record_from_statement(interest, books["owner"])
    assert again.value.code == "finance.supplier_interest.recorded"
    with pytest.raises(CreditTermsRefused) as known:
        record_from_statement(matched, books["owner"])
    assert known.value.code == "finance.supplier_interest.matched"
    with org_context(org):  # the same number on another line: also already in the books
        twin = add_line(statement, dt.date(2026, 11, 30), D("5.00"), invoice_number="CS-1001")
    with pytest.raises(CreditTermsRefused):
        record_from_statement(twin, books["owner"])


def test_a_penalty_is_flagged_and_listed_for_the_tax_adjustment(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        statement = create_manual_statement(books["supplier"], dt.date(2026, 11, 30))
        penalty = add_line(statement, dt.date(2026, 11, 20), D("75.00"), reference="PEN-7")
        ordinary = add_line(statement, dt.date(2026, 11, 25), D("12.00"), reference="FC-8")
    record = record_from_statement(penalty, books["owner"], non_deductible=True)
    record_from_statement(ordinary, books["owner"])
    with org_context(org):
        assert SupplierInterest.objects.get(pk=record.pk).non_deductible is True
    found = non_deductible_interest(org, dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert found.total == D("75.00")
    assert [(row["supplier"], row["amount"]) for row in found.rows] == [
        ("Cedar Supply Co.", D("75.00"))
    ]
    assert non_deductible_interest(org, dt.date(2026, 12, 1), dt.date(2026, 12, 31)).total == 0


def test_accrue_per_terms_with_a_partial_payment(books: dict[str, Any]) -> None:
    org = books["org"]
    first = posted(books, "2000.00", supplier_invoice_no="CS-2001")
    second = posted(books, "500.00", supplier_invoice_no="CS-2002")
    with org_context(org):  # the other supplier: no rate on the bill, its purchase term has one
        Contact.objects.filter(pk=books["other"].pk).update(purchase_payment_term=books["term"])
    third = posted(books, "300.00", supplier="other", terms=None, supplier_invoice_no="MH-1")
    pay_bill(first, books["bank"], DUE + dt.timedelta(days=15), D("500.00"), books["owner"])
    as_at = DUE + dt.timedelta(days=30)
    shown = preview_accrual(org, as_at)
    with org_context(org):
        assert not SupplierInterest.objects.exists()
    totals = {c.contact_id: (c.total, [line.amount for line in c.lines]) for c in shown}
    # 2,000 for 15 days + 1,500 for 15 days at 24 % a year = 19.73 + 14.79 = 34.52; 500 → 9.86
    assert totals == {
        books["supplier"].pk: (D("44.38"), [D("34.52"), D("9.86")]),
        books["other"].pk: (D("5.92"), [D("5.92")]),
    }
    made = accrue(org, as_at, books["owner"])
    assert len(made) == 3 and len({r.bill_id for r in made}) == 2  # one bill per supplier
    with org_context(org):
        interest_bill = SupplierInterest.objects.get(for_bill=first).bill
        assert interest_bill.total == D("44.38")
        assert interest_bill.supplier_invoice_no == f"INT-{as_at.isoformat()}-CAD"
    assert journal(interest_bill) == {"6050": D("44.38"), "ap": D("-44.38")}
    assert accrue(org, as_at, books["owner"]) == []  # the same days: nothing new
    later = {
        line.bill_id: line
        for c in preview_accrual(org, as_at + dt.timedelta(days=10))
        for line in c.lines
    }
    assert later[first.pk].calculation.start == as_at
    assert later[first.pk].amount == D("9.86")  # 1,500 × 24 % × 10 / 365
    assert interest_bill.pk not in later  # interest bills never accrue interest
    assert third.pk in later and second.pk in later


def test_no_interest_expense_account_is_refused(books: dict[str, Any]) -> None:
    org = books["org"]
    posted(books, "1000.00", supplier_invoice_no="CS-9")
    with org_context(org):
        Account.objects.filter(code="6050").update(gifi_id=None)
    with pytest.raises(CreditTermsRefused) as refused:
        accrue(org, DUE + dt.timedelta(days=30))
    assert refused.value.code == "finance.credit_terms.no_account"
