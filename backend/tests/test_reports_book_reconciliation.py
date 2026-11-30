"""K-07-T11 — the Book Reconciliation: by account, accounting balance, accounting-only and
tax-only entries, tax balance and the journals that caused each difference; it nets to 0.00
against the two income statements.

Data validation on the year-end fixture (C-06-T10): amortization 3,000.00 accounting-only, CCA
4,500.00 tax-only; accounting NI 25,000.00, tax NI 23,500.00.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger import year_end_fixture
from numo9.ledger.models import Book
from numo9.reports.book_reconciliation import book_reconciliation
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context

pytestmark = pytest.mark.django_db
D = Decimal
START, END = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Any:
    return year_end_fixture.load()


def by_code(result: Any) -> dict[str, Any]:
    return {row.account.code: row for row in result.accounts}


def test_reconciliation_by_account_with_causing_journals(org: Any) -> None:
    with org_context(org):
        result = book_reconciliation(org, date_from=START, date_to=END)
        accounts = year_end_fixture._accounts()
    rows = by_code(result)
    amort, cca, assets = (accounts[k].code for k in ("amortization", "cca", "assets"))
    assert set(rows) == {amort, cca, assets}
    assert (rows[amort].accounting, rows[amort].accounting_only) == (D("3000.00"), D("3000.00"))
    assert (rows[amort].tax_only, rows[amort].tax) == (D("0.00"), D("0.00"))
    assert (rows[cca].accounting, rows[cca].tax_only, rows[cca].tax) == (
        D("0.00"),
        D("4500.00"),
        D("4500.00"),
    )
    assert rows[assets].accounting_only == D("-3000.00")
    assert rows[assets].tax_only == D("-4500.00")
    assert all(row.difference == 0 for row in result.accounts)
    (cause,) = rows[cca].causes
    assert cause.book == "tax" and cause.amount == D("4500.00") and cause.category.key == "cca"
    assert cause.entry.journal_type == "tax_adjustment"
    (cause,) = rows[amort].causes
    assert cause.book == "accounting" and cause.entry.date == dt.date(2026, 12, 20)
    assert {c.book for c in rows[assets].causes} == {"accounting", "tax"}
    # Nets to 0 against the two P&Ls.
    summary = result.summary
    assert summary.accounting_net_income == year_end_fixture.EXPECTED[Book.ACCOUNTING]
    assert summary.tax_net_income == year_end_fixture.EXPECTED[Book.TAX]
    assert summary.adjustments == D("-1500.00") and summary.difference == 0
    assert result.reconciled
    body = result.as_dict()
    assert body["summary"]["reconciled"] is True and body["summary"]["difference"] == "0.00"
    assert body["accounts"][0]["causes"][0]["number"]


def test_include_all_lists_accounts_without_difference(org: Any) -> None:
    with org_context(org):
        result = book_reconciliation(org, date_from=START, date_to=END, include_all=True)
    assert len(result.accounts) > 3
    assert all(row.difference == 0 for row in result.accounts)


def test_period_excludes_earlier_pl_differences(org: Any) -> None:
    with org_context(org):
        result = book_reconciliation(
            org, date_from=dt.date(2026, 1, 1), date_to=dt.date(2026, 6, 30)
        )
    assert result.accounts == [] and result.summary.difference == 0


def test_the_report_runs_with_summary_totals_and_no_alert(org: Any) -> None:
    report = registry.get("book_reconciliation")
    result = report.run(org, {"date_from": "2026-01-01", "date_to": "2026-12-31"})
    body = result.as_dict()
    assert [c["key"] for c in body["columns"]] == [
        "accounting",
        "accounting_only",
        "tax_only",
        "tax",
    ]
    totals = {row["key"]: row["values"] for row in body["totals"]}
    assert totals["accounting_net_income"][0] == "25000.00"
    assert totals["tax_net_income"][3] == "23500.00"
    assert totals["difference"][3] == "0.00"
    assert body["alerts"] == []
    assert body["rows"][0]["key"] == "section:pl"
