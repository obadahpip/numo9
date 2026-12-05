"""FN-05-T15 — acceptance: the finance reports tie to the GL in both books (Project_Phases.md,
FN-05 deliverable acceptance; business rules "loan continuity closing = GL liability per book;
interest = GL interest accounts per book; tax-book differences come only from tax-adjustment
journals").

Scenario A — the FN-03 loan fixture with two K-07 tax-adjustment journals (on the loan account and
on its interest account): for each book the continuity closing equals the loan account's balance
read straight from the posted lines, the interest report's expense total equals the interest
accounts' movement, the balance sheet's long-term row + current-portion row equal the same balance,
the shareholder report is empty, and the two books differ by exactly the adjustments.
Scenario B — not-deductible supplier interest with its suggested tax adjustment drafted and posted:
interest and credit-terms reports tie per book and differ by exactly the adjustment.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.contacts.supplier_statements import add_line, create_manual_statement
from numo9.finance.fixtures import load_fixture
from numo9.finance.models import Loan
from numo9.finance.reports.continuity import continuity
from numo9.finance.reports.credit_terms import PAID, credit_terms_report
from numo9.finance.reports.interest import EXPENSE, interest_report
from numo9.finance.reports.shareholder import shareholder_report
from numo9.finance.reports.tax_adjustments import create_penalty_draft
from numo9.finance.supplier_interest import record_from_statement
from numo9.ledger.models import Account, Book, JournalCategory, JournalLine
from numo9.ledger.services import post_entry, post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill_books

pytestmark = pytest.mark.django_db
D = Decimal
BOOKS = ("accounting", "tax")


def _gl(org: Any, account: Any, book: str, start: dt.date | None, end: dt.date) -> Decimal:
    """debit − credit of the account's posted lines in the book, read without the query layer."""
    books = {"accounting": ("both", "accounting"), "tax": ("both", "tax")}[book]
    with org_context(org):
        rows = JournalLine.objects.filter(
            account=account, book__in=books, entry__status__in=("posted", "reversed"),
            entry__date__lte=end,
        )  # fmt: skip
        if start is not None:
            rows = rows.filter(entry__date__gte=start)
        return sum((r.debit - r.credit for r in rows), D("0"))


def test_scenario_a_loans_tie_to_the_gl_in_both_books() -> None:
    org = load_fixture()
    start, end = dt.date(2026, 11, 1), dt.date(2027, 3, 31)
    with org_context(org):
        loan = Loan.objects.select_related("loan_account", "interest_account").get()
        retained = Account.objects.filter(subtype="retained_earnings").order_by("code").first()
        assert retained is not None
        for account, amount, category in (
            (loan.loan_account, D("100.00"), None),
            (loan.interest_account, D("40.00"), "fines_penalties"),
        ):
            post_journal(
                JournalSpec(
                    date=dt.date(2027, 3, 31),
                    journal_type=JournalCategory.TAX_ADJUSTMENT,
                    narration="K-07 adjustment",
                    lines=[
                        LineSpec(retained, debit=amount, book=Book.TAX),
                        LineSpec(account, credit=amount, book=Book.TAX, tax_category=category),
                    ],
                ),
                user=None,
            )
    found: dict[str, dict[str, Decimal]] = {}
    for book in BOOKS:
        roll = continuity(org, start, end, book).borrowed[0]
        gl_loan = -_gl(org, loan.loan_account, book, None, end)
        assert roll.closing == gl_loan, book
        assert roll.current + roll.long_term == roll.closing
        interest = interest_report(org, start, end, book)
        gl_interest = sum(
            (_gl(org, a, book, start, end) for a in interest.accounts[EXPENSE]), D("0")
        )
        assert interest.accrued(EXPENSE) == gl_interest, book
        sheet = registry.get("balance_sheet").run(org, {"as_of": end.isoformat(), "book": book})
        rows = {r.key: r.values[0] for r in sheet.rows if r.values}
        code = loan.loan_account.code
        shown = (rows.get(f"account:{code}") or D("0")) + (
            rows.get(f"current_portion:{code}") or D("0")
        )
        assert shown == gl_loan, book
        assert shareholder_report(org, start, end, book).loans == []
        found[book] = {"loan": roll.closing, "interest": interest.accrued(EXPENSE)}
    assert found["tax"]["loan"] - found["accounting"]["loan"] == D("100.00")
    assert found["accounting"]["interest"] - found["tax"]["interest"] == D("40.00")


def test_scenario_b_penalty_interest_ties_and_differs_by_the_adjustment() -> None:
    books = bill_books()
    org = books["org"]
    start, end = dt.date(2026, 7, 1), dt.date(2026, 7, 31)
    with org_context(org):
        statement = create_manual_statement(books["supplier"], end)
        penalty = add_line(statement, dt.date(2026, 7, 20), D("75.00"), reference="PEN-7")
    record_from_statement(penalty, books["owner"], non_deductible=True)
    entry, _created = create_penalty_draft(org, start, end, user=books["owner"])
    post_entry(entry, user=books["owner"])
    totals = {}
    for book in BOOKS:
        interest = interest_report(org, start, end, book)
        gl = sum((_gl(org, a, book, start, end) for a in interest.accounts[EXPENSE]), D("0"))
        assert interest.accrued(EXPENSE) == gl and interest.difference(EXPENSE) == 0, book
        row = credit_terms_report(org, start, end, book).row(PAID)
        assert row.difference == D("0.00") and row.gl == gl, book
        totals[book] = gl
    assert totals == {"accounting": D("75.00"), "tax": D("0.00")}
