"""Ledger queries for the sheets' ledger functions (L-02-T02; spec: sheets-ledger-functions.md).

``LedgerQueries(organisation)`` answers the ledger functions of one evaluation (a tab read, a
refresh, a save) from memory:

- ``prefetch(book, account_ids)`` loads the posted (and reversed: a reversal posts its mirror, so
  the pair nets to zero) lines of those accounts in that book **grouped by account and date** —
  one grouped query per book (index ``(organisation, account, date, book)``) on the reporting
  replica (``numo9.replica.using_replica``, S-06-T10) — and keeps, per account, the dates and the
  running sum of debit − credit;
- ``balance(book, accounts, as_of)`` — Σ debit − credit of every line dated on or before
  ``as_of``; ``movement(book, accounts, date_from, date_to)`` — of the lines dated in the range
  (both ends included). Both are bisections on the running sums; an account not prefetched is
  loaded on demand (one query).

Books are the K-07 rule (``numo9.ledger.balances.line_books``): *accounting* = lines with book ∈
{both, accounting}, *tax* = {both, tax}; *both* = the lines common to the two books only (line
book ``both``). Drafts and entries awaiting approval never count — the same filter as the trial
balance (``numo9.ledger.balances.posted_lines``), so a balance here equals the account's row of
``numo9.ledger.trial_balance`` in the same book.

``Chart(organisation)`` — the live accounts (archived ones included: they keep balances) by id,
public id and code, and code ranges (``"5000:5999"``: compared as numbers when both ends and the
code are digits only, otherwise as text with case ignored).
"""

from __future__ import annotations

import bisect
import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.db.models.functions import Coalesce

from numo9.ledger.balances import ZERO, line_books
from numo9.ledger.models import LOCKED_STATUSES, Account, Book, JournalLine
from numo9.replica import using_replica

#: The book argument of the ledger functions.
FUNCTION_BOOKS = ("accounting", "tax", "both")


def books_of(book: str) -> list[str]:
    """The line books a function book reads."""
    if book == "both":
        return [Book.BOTH]
    return line_books(book)


@dataclass
class _Series:
    """One account's posted lines in one book: dates (ascending) and running sums."""

    dates: list[dt.date] = field(default_factory=list)
    running: list[Decimal] = field(default_factory=list)

    def upto(self, day: dt.date) -> Decimal:
        """Σ of the lines dated on or before ``day``."""
        at = bisect.bisect_right(self.dates, day)
        return self.running[at - 1] if at else ZERO

    def before(self, day: dt.date) -> Decimal:
        at = bisect.bisect_left(self.dates, day)
        return self.running[at - 1] if at else ZERO


class LedgerQueries:
    """Balances and movements of accounts for one evaluation (module docstring)."""

    def __init__(self, organisation: Any) -> None:
        self.organisation = organisation
        self._series: dict[str, dict[int, _Series]] = {}
        #: Grouped queries run (tests check "one query per book").
        self.queries = 0

    def prefetch(self, book: str, account_ids: Iterable[int]) -> None:
        loaded = self._series.setdefault(book, {})
        wanted = sorted({int(pk) for pk in account_ids} - set(loaded))
        if not wanted:
            return
        for pk in wanted:
            loaded[pk] = _Series()
        with using_replica():
            rows = (
                JournalLine._base_manager.filter(
                    organisation=self.organisation,
                    book__in=books_of(book),
                    entry__status__in=sorted(LOCKED_STATUSES),
                    account_id__in=wanted,
                )
                .values("account_id", "date")
                .annotate(debit=Coalesce(Sum("debit"), ZERO), credit=Coalesce(Sum("credit"), ZERO))
                .order_by("account_id", "date")
            )
            self.queries += 1
            for row in rows:
                series = loaded[row["account_id"]]
                last = series.running[-1] if series.running else ZERO
                # the date is filled by a trigger on insert; a missing one counts from the start
                series.dates.append(row["date"] or dt.date.min)
                series.running.append(last + row["debit"] - row["credit"])

    def _get(self, book: str, pk: int) -> _Series:
        found = self._series.get(book, {}).get(pk)
        if found is None:
            self.prefetch(book, [pk])
            found = self._series[book][pk]
        return found

    def balance(self, book: str, accounts: Iterable[int], as_of: dt.date) -> Decimal:
        accounts = list(accounts)
        self.prefetch(book, accounts)
        return sum((self._get(book, pk).upto(as_of) for pk in accounts), ZERO)

    def movement(
        self, book: str, accounts: Iterable[int], date_from: dt.date, date_to: dt.date
    ) -> Decimal:
        accounts = list(accounts)
        self.prefetch(book, accounts)
        total = ZERO
        for pk in accounts:
            series = self._get(book, pk)
            total += series.upto(date_to) - series.before(date_from)
        return total


@dataclass(frozen=True)
class ChartAccount:
    id: int
    public_id: str
    code: str
    name: str


def _key(code: str) -> tuple[int, Any]:
    text = code.strip()
    return (0, int(text)) if text.isdigit() else (1, text.casefold())


def code_in_range(code: str, low: str, high: str) -> bool:
    """Whether ``code`` is in ``low:high`` (inclusive; numbers when all three are digits)."""
    code, low, high = code.strip(), low.strip(), high.strip()
    if code.isdigit() and low.isdigit() and high.isdigit():
        a, b = sorted((int(low), int(high)))
        return a <= int(code) <= b
    a_text, b_text = sorted((low.casefold(), high.casefold()))
    return a_text <= code.casefold() <= b_text


class Chart:
    """The organisation's live accounts (module docstring); loaded once per evaluation."""

    def __init__(self, organisation: Any) -> None:
        self.organisation = organisation
        rows = Account._base_manager.filter(
            organisation=organisation, deleted_at__isnull=True
        ).only("pk", "public_id", "code", "name_i18n")
        self.accounts = [ChartAccount(a.pk, str(a.public_id), a.code, a.name) for a in rows]
        self.by_code = {a.code.strip().casefold(): a for a in self.accounts}
        self.by_public_id = {a.public_id: a for a in self.accounts}
        self.by_id = {a.id: a for a in self.accounts}

    def code(self, code: str) -> ChartAccount | None:
        return self.by_code.get(code.strip().casefold())

    def within(self, low: str, high: str) -> list[ChartAccount]:
        return sorted(
            (a for a in self.accounts if code_in_range(a.code, low, high)),
            key=lambda a: _key(a.code),
        )
