"""Ledger aggregation for reports (K-01-T04): period balances by account, one query.

    with snapshot():
        movements = period_movements([june, may], book="accounting")
        closing = balances_at([dt.date(2026, 6, 30)], book="accounting")

- ``period_movements(ranges, book, tracking=…, accounts=…)`` → ``{account_id: [net per range]}``:
  the net movement (debits − credits) of each account in each date range — one grouped query
  with a conditional sum per range, over the lines dated from the earliest start to the latest
  end;
- ``balances_at(dates, book, …)`` → ``{account_id: [balance at each date]}``: the cumulative
  balance on each date (everything dated on or before it) — the balance sheet's figures;
- only **posted and reversed** entries count (a reversal posts its own entry, so the two net to
  zero); drafts and entries awaiting approval never do;
- lines are read by ``(organisation, account, date, book)`` — index
  ``ledger_line_account_date_idx`` on the line's own copy of its entry's date (migration
  ``ledger.0016``) — and the book filter is ``book ∈ (both, <book>)`` (K-01-T03). The queries
  themselves live in the book-aware layer ``numo9.ledger.balances`` (K-07-T05), shared with the
  trial balance, the year-end roll and the book reconciliation.

``snapshot()`` runs a report's queries in one **repeatable-read** transaction, so postings made
while a report runs (other connections) never mix into it: every query sees the same ledger.
Inside an existing transaction (a request already in one, the test suite) the isolation level
can't change any more; the block then runs in that transaction, which is already one snapshot
under PostgreSQL's default for a single statement and consistent with itself.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

from django.db import connection, transaction
from django.db.models import DecimalField, F

from .parameters import DateRange, book_filter, tracking_filter

ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=18, decimal_places=2)


@contextmanager
def snapshot() -> Iterator[None]:
    """Repeatable-read for the block (module docstring)."""
    if connection.in_atomic_block:
        yield
        return
    # The level must be set before the transaction's first query (the tenant context runs one
    # as the transaction opens), so it is the session's default for the block, then restored.
    with connection.cursor() as cursor:
        cursor.execute("SHOW default_transaction_isolation")
        previous = cursor.fetchone()[0]
        cursor.execute("SET default_transaction_isolation = 'repeatable read'")
    try:
        with transaction.atomic():
            yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('default_transaction_isolation', %s, false)", [previous]
            )


def _lines(
    book: str,
    tracking: dict[str, list[str]] | None,
    accounts: Iterable[int] | None,
) -> Any:
    """Posted lines of the book (``numo9.ledger.balances``, K-07-T05) with the tracking filter."""
    from numo9.ledger.balances import posted_lines

    book_filter(book)  # an unknown book is a report error (reports.book.unknown)
    return posted_lines(book, accounts=accounts).filter(tracking_filter(tracking))


def _net() -> Any:
    """Debit − credit of a line (for callers building their own sums, e.g. the direct cash
    flow)."""
    return F("debit") - F("credit")


def period_movements(
    ranges: Sequence[DateRange],
    *,
    book: str = "accounting",
    tracking: dict[str, list[str]] | None = None,
    accounts: Iterable[int] | None = None,
) -> dict[int, list[Decimal]]:
    from numo9.ledger import balances

    book_filter(book)
    return balances.period_movements(
        ranges, book=book, tracking=tracking_filter(tracking), accounts=accounts
    )


def balances_at(
    dates: Sequence[dt.date],
    *,
    book: str = "accounting",
    tracking: dict[str, list[str]] | None = None,
    accounts: Iterable[int] | None = None,
) -> dict[int, list[Decimal]]:
    from numo9.ledger import balances

    book_filter(book)
    return balances.balances_at(
        dates, book=book, tracking=tracking_filter(tracking), accounts=accounts
    )
