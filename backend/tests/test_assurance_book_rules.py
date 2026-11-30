"""K-07-T21 — exceptions rules (K-09) for the two books: BOOKS_OUT_OF_BALANCE and
TAX_LINE_NO_CATEGORY fire on injected fixtures and stay quiet on reconciled books."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from numo9.assurance.rules.base import evaluate, registry
from numo9.ledger import year_end_fixture
from numo9.ledger.models import Book
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from tests.ledger_helpers import post_for_test

pytestmark = pytest.mark.django_db
NOW = dt.datetime(2026, 12, 31, 12, tzinfo=ZoneInfo("America/Toronto"))


@pytest.fixture
def org() -> Any:
    return year_end_fixture.load()


def test_reconciled_books_have_no_findings(org: Any) -> None:
    assert evaluate(org, "BOOKS_OUT_OF_BALANCE", now=NOW) == []
    assert evaluate(org, "TAX_LINE_NO_CATEGORY", now=NOW) == []


def test_books_out_of_balance_fires_on_drift(org: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from numo9.reports import book_reconciliation as module

    original = module.book_reconciliation

    def drifted(*args: Any, **kwargs: Any) -> Any:
        result = original(*args, **kwargs)
        result.summary.tax_net_income += Decimal("12.50")
        return result

    monkeypatch.setattr(module, "book_reconciliation", drifted)
    (finding,) = evaluate(org, "BOOKS_OUT_OF_BALANCE", now=NOW)
    assert finding.subject_type == "tenancy.Organisation" and finding.amount == Decimal("12.50")
    assert finding.details["date_from"] == "2026-01-01"
    text = registry.get("BOOKS_OUT_OF_BALANCE").explain(finding.details)
    assert "12.50" in text and "book reconciliation" in text
    assert registry.get("BOOKS_OUT_OF_BALANCE").default_severity == "critical"


def test_tax_only_line_without_category(org: Any) -> None:
    with org_context(org):
        accounts = year_end_fixture._accounts()
        post_for_test(
            JournalSpec(
                date=dt.date(2026, 12, 30),
                narration="Imported tax adjustment",
                lines=[
                    LineSpec(accounts["rent"], debit=Decimal("250.00"), book=Book.TAX),
                    LineSpec(accounts["assets"], credit=Decimal("250.00"), book=Book.TAX),
                ],
            )
        )
    (finding,) = evaluate(org, "TAX_LINE_NO_CATEGORY", now=NOW)
    assert finding.subject_type == "ledger.JournalEntry"
    assert finding.details["lines"] == 1
    assert finding.details["accounts"] == accounts["rent"].code
    text = registry.get("TAX_LINE_NO_CATEGORY").explain(finding.details)
    assert "without a tax adjustment category" in text
