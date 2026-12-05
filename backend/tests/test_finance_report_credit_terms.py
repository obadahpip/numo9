"""FN-05-T06 — credit-terms report (from FN-04 analytics).

Acceptance: totals = GL discount / interest accounts. Two bills on 2/10 net 30 (1,130.00 with HST),
one paid inside the window (22.60 captured), one after (22.60 missed), and a 75.00 not-deductible
supplier interest: the discounts-received row ties to the discount account (difference 0.00, the
tax share included), the interest row to interest expense + penalties; a tax adjustment removing the
penalty from the tax book shows as a one-book line of the tax book — the difference stays 0.00 in
both books and the accounting book is unchanged.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.contacts.models import PaymentTerm
from numo9.contacts.supplier_statements import add_line, create_manual_statement
from numo9.finance.credit_accounts import PENALTY, account_for
from numo9.finance.reports.credit_terms import (
    ALLOWED,
    CHARGED,
    PAID,
    RECEIVED,
    credit_terms_report,
)
from numo9.finance.supplier_interest import record_from_statement
from numo9.ledger.models import Account, Book, JournalCategory
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill
from tests.payment_helpers import fund, payment_books

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 6, 1), dt.date(2026, 7, 31)


def _books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    org = books["org"]
    with org_context(org):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    for ref, day, amount in (("q", dt.date(2026, 6, 24), "1107.40"),
                             ("r", dt.date(2026, 7, 10), "1130.00")):  # fmt: skip
        made = approve_bill(
            bill(books, [("1", "1000.00")], tax="purchase.ON.standard",
                 supplier_invoice_no=f"CT-{ref}", terms=term),
            books["owner"],
        )  # fmt: skip
        bill_payments.pay_bill(made, books["bank"], day, D(amount))
    with org_context(org):
        statement = create_manual_statement(books["supplier"], dt.date(2026, 7, 31))
        penalty = add_line(statement, dt.date(2026, 7, 20), D("75.00"), reference="PEN-7")
    record_from_statement(penalty, books["owner"], non_deductible=True)
    return books


def test_rows_tie_to_the_gl_accounts() -> None:
    books = _books()
    org = books["org"]
    report = credit_terms_report(org, START, END)
    received = report.row(RECEIVED)
    assert (received.count, received.amount, received.missed) == (1, D("22.60"), D("22.60"))
    assert received.gl + received.tax_share == D("22.60")
    assert received.difference == D("0.00") and received.one_book == D("0.00")
    assert received.accounts
    assert report.captured_share == D("50")
    interest = report.row(PAID)
    assert (interest.amount, interest.non_deductible, interest.gl) == (D("75.00"),) * 3
    assert interest.difference == D("0.00")
    for key in (ALLOWED, CHARGED):
        row = report.row(key)
        assert row.amount == row.gl == row.difference == D("0.00")


def test_tax_adjustment_is_a_one_book_line_of_the_tax_book() -> None:
    books = _books()
    org = books["org"]
    with org_context(org):
        penalty = account_for(org, PENALTY)
        retained = Account.objects.filter(subtype="retained_earnings").order_by("code").first()
        assert penalty is not None and retained is not None
        post_journal(
            JournalSpec(
                date=dt.date(2026, 7, 31),
                journal_type=JournalCategory.TAX_ADJUSTMENT,
                narration="Not-deductible penalty",
                lines=[
                    LineSpec(retained, debit=D("75.00"), book=Book.TAX),
                    LineSpec(penalty, credit=D("75.00"), book=Book.TAX,
                             tax_category="fines_penalties"),
                ],
            ),
            user=None,
        )  # fmt: skip
    accounting = credit_terms_report(org, START, END, "accounting").row(PAID)
    tax = credit_terms_report(org, START, END, "tax").row(PAID)
    assert (accounting.gl, accounting.one_book, accounting.difference) == (
        D("75.00"),
        D("0.00"),
        D("0.00"),
    )
    assert (tax.gl, tax.one_book, tax.difference) == (D("0.00"), D("-75.00"), D("0.00"))
