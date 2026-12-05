"""L-02-T02 — ledger query service of the sheets' ledger functions.

Acceptance: matches the TB on the fixture (every account, both books, several dates). Also:
movements = difference of balances, the "both" book = common lines only, one grouped query per
book, accounts loaded on demand, other organisations never counted, code ranges.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator

import pytest

from numo9.ledger.models import Book
from numo9.ledger.trial_balance import trial_balance
from numo9.sheets.ledger import Chart, LedgerQueries, code_in_range
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account, post_for_test
from tests.sheet_ledger_helpers import YEAR_END, D, Ledger, build_ledger

pytestmark = pytest.mark.django_db

DATES = (dt.date(2026, 1, 1), dt.date(2026, 3, 31), dt.date(2026, 9, 1), YEAR_END, None)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Bakery Inc.")


@pytest.fixture(autouse=True)
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


@pytest.fixture
def ledger(org: Organisation) -> Ledger:
    return build_ledger(org)


@pytest.mark.parametrize("book", [Book.ACCOUNTING, Book.TAX])
def test_balances_match_the_trial_balance(ledger: Ledger, book: str) -> None:
    queries = LedgerQueries(ledger.organisation)
    ids = [a.pk for a in ledger.acc.values()]
    for day in DATES:
        tb = {row.account_id: row.balance for row in trial_balance(book, as_of=day).rows}
        for pk in ids:
            assert queries.balance(book, [pk], day or dt.date(9999, 12, 31)) == tb.get(pk, D(0))
        total = queries.balance(book, ids, day or dt.date(9999, 12, 31))
        assert total == D("0.00")  # a ledger balances in each book


def test_movements_are_differences_of_balances(ledger: Ledger) -> None:
    queries = LedgerQueries(ledger.organisation)
    cash = ledger.acc["cash"].pk
    year = queries.movement(Book.ACCOUNTING, [cash], dt.date(2026, 1, 1), YEAR_END)
    assert year == D("11300.00") - D("2400.00") - D("315.40") - D("6000.00")
    q3 = queries.movement(Book.ACCOUNTING, [cash], dt.date(2026, 7, 1), dt.date(2026, 9, 30))
    assert q3 == D("-6000.00")  # the reversed sale nets to zero
    one_day = queries.movement(Book.ACCOUNTING, [cash], dt.date(2026, 3, 15), dt.date(2026, 3, 15))
    assert one_day == D("11300.00")
    assert queries.movement(
        Book.ACCOUNTING, [cash], dt.date(2026, 3, 16), YEAR_END
    ) == queries.balance(Book.ACCOUNTING, [cash], YEAR_END) - queries.balance(
        Book.ACCOUNTING, [cash], dt.date(2026, 3, 15)
    )


def test_books_and_the_common_lines(ledger: Ledger) -> None:
    queries = LedgerQueries(ledger.organisation)
    amort = ledger.acc["amort"].pk
    assert queries.balance("accounting", [amort], YEAR_END) == D("1000.00")
    assert queries.balance("tax", [amort], YEAR_END) == D("1500.00")
    assert queries.balance("both", [amort], YEAR_END) == D("0.00")
    sales = ledger.acc["sales"].pk
    assert queries.balance("both", [sales], YEAR_END) == D("-10000.00")


def test_one_grouped_query_per_book_then_memory(
    ledger: Ledger, django_assert_num_queries: object
) -> None:
    queries = LedgerQueries(ledger.organisation)
    ids = [a.pk for a in ledger.acc.values()]
    with django_assert_num_queries(2):  # type: ignore[operator]
        queries.prefetch("accounting", ids)
        queries.prefetch("tax", ids)
    with django_assert_num_queries(0):  # type: ignore[operator]
        for day in DATES[:-1]:
            assert day is not None
            queries.balance("accounting", ids, day)
            queries.movement("tax", ids[:3], dt.date(2026, 1, 1), day)
    assert queries.queries == 2


def test_an_account_not_prefetched_is_loaded_on_demand(ledger: Ledger) -> None:
    queries = LedgerQueries(ledger.organisation)
    queries.prefetch("accounting", [ledger.acc["cash"].pk])
    assert queries.balance("accounting", [ledger.acc["rent"].pk], YEAR_END) == D("2400.00")
    assert queries.queries == 2


def test_other_organisations_never_count(ledger: Ledger) -> None:
    other = Organisation.objects.create(name="Birch Garage")
    with org_context(other):
        rent = account(other, "5000", "Rent")
        cash = account(other, "1000", "Bank", subtype="bank")
        from numo9.ledger.validation import JournalSpec, LineSpec

        post_for_test(
            JournalSpec(
                date=dt.date(2026, 5, 1),
                lines=[LineSpec(rent, debit=D("77.00")), LineSpec(cash, credit=D("77.00"))],
            )
        )
    queries = LedgerQueries(ledger.organisation)
    assert queries.balance("accounting", [rent.pk], YEAR_END) == D("0.00")
    assert queries.balance("accounting", [ledger.acc["rent"].pk], YEAR_END) == D("2400.00")


def test_chart_codes_and_ranges(ledger: Ledger) -> None:
    chart = Chart(ledger.organisation)
    found = chart.code(" 5000 ")
    assert found is not None and found.id == ledger.acc["rent"].pk
    assert chart.code("9999") is None
    assert [a.code for a in chart.within("5000", "6999")] == ["5000", "5100", "6400"]
    assert [a.code for a in chart.within("6999", "5000")] == ["5000", "5100", "6400"]
    assert code_in_range("900", "1000", "1999") is False  # numbers, not text
    assert code_in_range("SUSP-1", "susp-0", "SUSP-9") is True
