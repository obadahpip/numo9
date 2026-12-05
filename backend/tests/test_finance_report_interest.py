"""FN-05-T04 — interest by loan and period (accrued vs paid; per book).

Acceptance: total = GL interest accounts per book. On the FN-03 fixture the car loan's accrued
interest is its payments' interest + the 31 Mar accrual and its paid interest the payments'
interest; a manual journal to the interest account shows as "Other entries"; a tax-adjustment
journal on the interest account is in the tax book only — in each book the expense total equals
the GL movement of the interest accounts, and the two books differ by exactly the adjustment;
by month, the month rows add up to the loan; FN-04 supplier interest bills are attributed to the
"Supplier interest (credit terms)" row.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum

from numo9.contacts.supplier_statements import add_line, create_manual_statement
from numo9.finance.fixtures import load_fixture
from numo9.finance.models import Loan, LoanPosting, PostingKind
from numo9.finance.reports.interest import EXPENSE, INCOME, interest_report
from numo9.finance.supplier_interest import record_from_statement
from numo9.ledger.models import Account, Book, JournalCategory
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill_books

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 11, 1), dt.date(2027, 3, 31)


def _rows(report: Any) -> dict[str, Any]:
    return {row.key.split(":")[0] if not row.key.startswith("loan:") else "loan": row
            for row in report.rows if row.section == EXPENSE}  # fmt: skip


def _post(org: Any, lines: list[LineSpec], **fields: Any) -> None:
    with org_context(org):
        post_journal(JournalSpec(date=dt.date(2027, 3, 15), lines=lines, **fields), user=None)


def test_accrued_and_paid_tie_to_the_gl_in_both_books() -> None:
    org = load_fixture()
    with org_context(org):
        loan = Loan.objects.get()
        paid = LoanPosting.objects.filter(loan=loan, kind=PostingKind.PAYMENT).aggregate(
            t=Sum("interest")
        )["t"]
        accrued = LoanPosting.objects.get(loan=loan, kind=PostingKind.ACCRUAL).interest
        bank = Account.objects.get(code="1010")
        retained = Account.objects.filter(subtype="retained_earnings").order_by("code").first()
        assert retained is not None
    report = interest_report(org, START, END)
    rows = _rows(report)
    assert set(rows) == {"loan"}
    assert rows["loan"].accrued == paid + accrued and rows["loan"].paid == paid
    assert rows["loan"].outstanding == accrued
    assert report.accrued(EXPENSE) == report.gl_expense and report.difference(EXPENSE) == 0
    assert report.accrued(INCOME) == report.gl_income == D("0.00")

    # a manual journal to the interest account: "Other entries", still tied to the GL
    manual = [LineSpec(loan.interest_account, debit=D("10.00")), LineSpec(bank, credit=D("10.00"))]
    _post(org, manual)
    # a tax adjustment removing 25.00 of interest from the tax book only
    _post(
        org,
        [
            LineSpec(retained, debit=D("25.00"), book=Book.TAX),
            LineSpec(loan.interest_account, credit=D("25.00"), book=Book.TAX,
                     tax_category="fines_penalties"),
        ],
        journal_type=JournalCategory.TAX_ADJUSTMENT,
    )  # fmt: skip
    accounting = interest_report(org, START, END, "accounting")
    tax = interest_report(org, START, END, "tax")
    a, t = _rows(accounting), _rows(tax)
    assert a["other"].accrued == D("10.00") and "tax_adjustments" not in a
    assert t["tax_adjustments"].accrued == D("-25.00") and t["other"].accrued == D("10.00")
    for report in (accounting, tax):
        assert report.accrued(EXPENSE) == report.gl_expense
        assert report.difference(EXPENSE) == D("0.00")
    assert tax.accrued(EXPENSE) - accounting.accrued(EXPENSE) == D("-25.00")
    assert t["loan"].accrued == a["loan"].accrued and t["loan"].paid == a["loan"].paid


def test_by_month_rows_add_up_to_the_loan() -> None:
    org = load_fixture()
    by_loan = interest_report(org, START, END)
    by_month = interest_report(org, START, END, by="month")
    loan, monthly = _rows(by_loan)["loan"], _rows(by_month)["loan"]
    assert [m.strftime("%Y-%m") for m in sorted(monthly.months)] == [
        "2026-11", "2026-12", "2027-01", "2027-02", "2027-03",
    ]  # fmt: skip
    assert sum((v[0] for v in monthly.months.values()), D("0")) == loan.accrued
    assert sum((v[1] for v in monthly.months.values()), D("0")) == loan.paid
    assert monthly.months[dt.date(2026, 11, 1)] == [D("0.00"), D("0.00")]
    assert by_month.accrued(EXPENSE) == by_loan.accrued(EXPENSE)


def test_supplier_interest_is_its_own_row() -> None:
    books = bill_books()
    org = books["org"]
    with org_context(org):
        statement = create_manual_statement(books["supplier"], dt.date(2026, 11, 30))
        penalty = add_line(statement, dt.date(2026, 11, 20), D("75.00"), reference="PEN-7")
    record_from_statement(penalty, books["owner"], non_deductible=True)
    report = interest_report(org, START, END)
    rows = _rows(report)
    assert rows["supplier_interest"].accrued == D("75.00")
    assert rows["supplier_interest"].paid is None
    assert report.gl_expense == D("75.00") and report.difference(EXPENSE) == 0
