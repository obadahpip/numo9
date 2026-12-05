"""FN-05-T09 — tax-book support: the report services read ``book``; not-deductible penalty interest
(FN-04 flag) is suggested as a draft K-07 tax-adjustment journal.

Acceptance (integration, K-07 merged): accounting vs tax interest differ exactly by the
adjustments. 75.00 of not-deductible supplier interest in July 2026 → the suggestion lists the bill
and the journal lines; the draft is a tax-adjustment journal, tax book only (Dr Retained earnings /
Cr penalty account, category fines and penalties), audited, created once per period (a second call
returns it); before posting both books show the same interest; after posting, the tax book's
interest expense (interest report, credit-terms report) is the accounting book's less exactly 75.00
and the Schedule 1 reconciliation lists it under fines and penalties.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.audit.models import AuditEvent
from numo9.contacts.supplier_statements import add_line, create_manual_statement
from numo9.finance.reports.credit_terms import PAID, credit_terms_report
from numo9.finance.reports.interest import EXPENSE, interest_report
from numo9.finance.reports.tax_adjustments import (
    SuggestionRefused,
    create_penalty_draft,
    penalty_suggestion,
)
from numo9.finance.supplier_interest import record_from_statement
from numo9.ledger.models import JournalCategory, JournalStatus
from numo9.ledger.services import post_entry
from numo9.reports.book_reconciliation import schedule1
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill_books

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 7, 1), dt.date(2026, 7, 31)


def test_penalty_interest_draft_and_both_books() -> None:
    books = bill_books()
    org = books["org"]
    with org_context(org):
        statement = create_manual_statement(books["supplier"], END)
        penalty = add_line(statement, dt.date(2026, 7, 20), D("75.00"), reference="PEN-7")
        ordinary = add_line(statement, dt.date(2026, 7, 22), D("12.00"), reference="FC-8")
    record_from_statement(penalty, books["owner"], non_deductible=True)
    record_from_statement(ordinary, books["owner"])

    suggestion = penalty_suggestion(org, START, END)
    assert suggestion.amount == D("75.00") and suggestion.existing is None
    assert [row["amount"] for row in suggestion.rows] == [D("75.00")]
    assert [line["book"] for line in suggestion.lines] == ["tax", "tax"]
    assert suggestion.lines[1]["tax_category"] == "fines_penalties"

    before = {book: interest_report(org, START, END, book) for book in ("accounting", "tax")}
    assert before["accounting"].accrued(EXPENSE) == before["tax"].accrued(EXPENSE) == D("87.00")

    entry, created = create_penalty_draft(org, START, END, user=books["owner"])
    assert created and entry.status == JournalStatus.DRAFT
    assert entry.journal_type == JournalCategory.TAX_ADJUSTMENT and entry.date == END
    with org_context(org):
        lines = list(entry.lines.order_by("line_no").values("book", "debit", "credit"))
        assert AuditEvent.objects.filter(action="finance.tax_adjustment.drafted").count() == 1
    assert lines == [
        {"book": "tax", "debit": D("75.00"), "credit": D("0.00")},
        {"book": "tax", "debit": D("0.00"), "credit": D("75.00")},
    ]
    again, created_again = create_penalty_draft(org, START, END, user=books["owner"])
    assert again.pk == entry.pk and created_again is False
    assert penalty_suggestion(org, START, END).existing.pk == entry.pk
    # a draft changes nothing in either book
    assert interest_report(org, START, END, "tax").accrued(EXPENSE) == D("87.00")

    post_entry(entry, user=books["owner"])
    accounting = interest_report(org, START, END, "accounting")
    tax = interest_report(org, START, END, "tax")
    assert accounting.accrued(EXPENSE) == D("87.00")
    assert tax.accrued(EXPENSE) == D("12.00")
    assert accounting.accrued(EXPENSE) - tax.accrued(EXPENSE) == suggestion.amount
    adjustments = [row for row in tax.rows if row.key.startswith("tax_adjustments")]
    assert [row.accrued for row in adjustments] == [D("-75.00")]
    for report in (accounting, tax):
        assert report.difference(EXPENSE) == D("0.00")
    terms = credit_terms_report(org, START, END, "tax").row(PAID)
    assert (terms.gl, terms.one_book, terms.difference) == (D("12.00"), D("-75.00"), D("0.00"))
    with org_context(org):
        found = schedule1(org, date_from=START, date_to=END)
    additions = {line.key: line.amount for line in found.additions}
    assert additions.get("fines_penalties") == D("75.00")


def test_nothing_to_adjust_is_refused() -> None:
    books = bill_books()
    with pytest.raises(SuggestionRefused) as refused:
        create_penalty_draft(books["org"], START, END)
    assert refused.value.code == "finance.tax_adjustment.nothing"
