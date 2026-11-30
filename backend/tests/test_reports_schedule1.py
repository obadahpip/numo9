"""K-07-T12 — Schedule 1-style net income reconciliation: accounting NI → additions →
deductions → tax NI, the book-tax differences grouped by Schedule 1 category.

Fixture (year-end, C-06-T10) + a December tax adjustment adding back half of 800.00 meals:
additions — meals and entertainment 400.00 (line 121), accounting-only entries 3,000.00 (book
amortization, no category); deductions — capital cost allowance 4,500.00 (line 403);
25,000.00 + 3,400.00 − 4,500.00 = 23,900.00 = the tax book's net income.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger import year_end_fixture
from numo9.ledger.models import Account, Book, JournalCategory
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports.book_reconciliation import schedule1
from numo9.tenancy.context import org_context

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Any:
    organisation = year_end_fixture.load()
    with org_context(organisation):
        accounts = year_end_fixture._accounts()
        meals = (
            Account.objects.filter(type="expense")
            .exclude(pk__in=[a.pk for a in accounts.values()])
            .order_by("code")
            .first()
        )
        assert meals is not None
        post_journal(
            JournalSpec(
                date=dt.date(2026, 12, 31),
                journal_type=JournalCategory.TAX_ADJUSTMENT,
                narration="50 % of meals",
                lines=[
                    LineSpec(accounts["assets"], debit=D("400.00"), book=Book.TAX),
                    LineSpec(
                        meals, credit=D("400.00"), book=Book.TAX, tax_category="meals_entertainment"
                    ),
                ],
            ),
            user=None,
        )
    return organisation


def test_schedule1_groups_differences_by_category(org: Any) -> None:
    with org_context(org):
        result = schedule1(org, date_from=START, date_to=END)
    additions = {line.key: line for line in result.additions}
    deductions = {line.key: line for line in result.deductions}
    assert set(additions) == {"meals_entertainment", "accounting_only"}
    assert additions["meals_entertainment"].amount == D("400.00")
    assert additions["meals_entertainment"].schedule1_line == "121"
    assert additions["accounting_only"].amount == D("3000.00")
    assert additions["accounting_only"].label == "Accounting-only entries (no category)"
    assert set(deductions) == {"cca"} and deductions["cca"].amount == D("4500.00")
    assert deductions["cca"].schedule1_line == "403"
    (journal,) = deductions["cca"].causes
    assert journal.entry.journal_type == "tax_adjustment" and journal.category.key == "cca"
    assert result.accounting_net_income == D("25000.00")
    assert (result.total_additions, result.total_deductions) == (D("3400.00"), D("4500.00"))
    assert result.tax_net_income == result.computed_tax_net_income == D("23900.00")
    assert result.difference == 0
    body = result.as_dict()
    assert body["reconciled"] is True and body["additions"][0]["journals"]


def test_no_differences_means_tax_ni_equals_accounting_ni(org: Any) -> None:
    with org_context(org):
        result = schedule1(org, date_from=START, date_to=dt.date(2026, 6, 30))
    assert result.additions == [] and result.deductions == []
    assert result.tax_net_income == result.accounting_net_income and result.difference == 0
