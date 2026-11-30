"""K-07-T13 — report cache keyed by (organisation, report, parameters, book, ledger version):
a repeated run is served from the cache; switching book never shows the other book's result; a
posting (engine or bulk), a chart change or another organisation's data never serve a stale one;
reports over documents are not cached.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.ledger import year_end_fixture
from numo9.ledger.models import Book, JournalCategory
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.reports import cache as report_cache
from numo9.reports.engine import registry
from numo9.reports.runner import report_body
from numo9.tenancy.context import org_context

pytestmark = pytest.mark.django_db
TODAY = dt.date(2026, 12, 31)
YEAR = {"date_from": "2026-01-01", "date_to": "2026-12-31"}


@pytest.fixture
def org() -> Any:
    from django.core.cache import cache

    from numo9.orgsettings.service import get_settings

    cache.clear()
    organisation = year_end_fixture.load()
    with org_context(organisation):
        get_settings(organisation)  # the row every real organisation has
    return organisation


def net_income(body: dict[str, Any]) -> str:
    return str(next(r for r in body["totals"] if r["key"] == "net_income")["values"][0])


def runs(monkeypatch: pytest.MonkeyPatch, report: Any) -> list[int]:
    count = [0]
    original = report.query

    def counted(organisation: Any, params: dict[str, Any]) -> Any:
        count[0] += 1
        return original(organisation, params)

    monkeypatch.setattr(report, "query", counted)
    return count


def test_repeat_is_cached_and_the_book_is_part_of_the_key(
    org: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = registry.get("profit_and_loss")
    count = runs(monkeypatch, report)
    accounting = report_body(org, report, {**YEAR, "book": "accounting"}, today=TODAY)
    again = report_body(org, report, {**YEAR, "book": "accounting"}, today=TODAY)
    assert count[0] == 1 and again["rows"] == accounting["rows"]
    tax = report_body(org, report, {**YEAR, "book": "tax"}, today=TODAY)
    assert count[0] == 2
    assert (net_income(accounting), net_income(tax)) == ("25000.00", "23500.00")
    assert net_income(report_body(org, report, YEAR, today=TODAY)) == "25000.00"  # default book
    assert count[0] == 2
    assert again["header"] and again["params"]["book"] == "accounting"


def test_a_posting_changes_the_ledger_version(org: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    report = registry.get("profit_and_loss")
    count = runs(monkeypatch, report)
    with org_context(org):
        before = report_cache.ledger_version(org)
    assert net_income(report_body(org, report, {**YEAR, "book": "tax"}, today=TODAY)) == "23500.00"
    with org_context(org):
        accounts = year_end_fixture._accounts()
        post_journal(
            JournalSpec(
                date=dt.date(2026, 12, 31),
                journal_type=JournalCategory.TAX_ADJUSTMENT,
                lines=[
                    LineSpec(accounts["assets"], debit=Decimal("100.00"), book=Book.TAX),
                    LineSpec(
                        accounts["rent"],
                        credit=Decimal("100.00"),
                        book=Book.TAX,
                        tax_category="other_addition",
                    ),
                ],
            ),
            user=None,
        )
        assert report_cache.ledger_version(org) != before
    tax = report_body(org, report, {**YEAR, "book": "tax"}, today=TODAY)
    assert net_income(tax) == "23600.00" and count[0] == 2
    # The accounting book is unchanged in figures but re-read at the new version.
    assert net_income(report_body(org, report, YEAR, today=TODAY)) == "25000.00"


def test_bulk_status_change_and_chart_change_bust_the_cache(org: Any) -> None:
    from numo9.ledger.models import Account, JournalEntry

    with org_context(org):
        before = report_cache.ledger_version(org)
        assert report_cache.ledger_version(org) == before  # stable without a change
        entry = JournalEntry.objects.filter(status="posted").order_by("pk").first()
        assert entry is not None
        # A bulk update bypasses signals and keeps updated_at: the version still changes.
        JournalEntry.objects.filter(pk=entry.pk).update(status="reversed")
        assert report_cache.ledger_version(org) != before
        before = report_cache.ledger_version(org)
        account = Account.objects.order_by("code").first()
        assert account is not None
        account.name_i18n = {"en-ca": "Renamed"}
        account.save()
        assert report_cache.ledger_version(org) != before


def test_keys_differ_by_organisation_report_and_parameters(org: Any) -> None:
    from numo9.tenancy.models import Organisation

    other = Organisation.objects.create(name="Other Ltd")
    params = {"date_from": dt.date(2026, 1, 1), "book": "tax"}
    keys = {
        report_cache.cache_key(org, "profit_and_loss", params, "1"),
        report_cache.cache_key(other, "profit_and_loss", params, "1"),
        report_cache.cache_key(org, "balance_sheet", params, "1"),
        report_cache.cache_key(org, "profit_and_loss", {**params, "book": "accounting"}, "1"),
        report_cache.cache_key(org, "profit_and_loss", params, "2"),
    }
    assert len(keys) == 5
    assert ":tax:" in report_cache.cache_key(org, "profit_and_loss", params, "1")


def test_document_reports_are_not_cached() -> None:
    cached = {r.id for r in registry if r.cacheable}
    assert cached == {
        "trial_balance",
        "profit_and_loss",
        "balance_sheet",
        "retained_earnings",
        "book_reconciliation",
    }
    assert not registry.get("aged_receivables_summary").cacheable
