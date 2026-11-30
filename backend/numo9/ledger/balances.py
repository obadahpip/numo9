"""Book-aware ledger queries (K-07-T05, ADR-0008 §1): the one place the books are read.

Every report and every check that reads posted lines goes through here, so the book rule is
written once:

- ``line_books(book)`` — the line books that make up a report book: the **accounting** book is
  the lines with ``book`` ∈ {both, accounting}, the **tax** book the lines with ``book`` ∈ {both,
  tax}. Anything else raises ``UnknownBook``;
- ``only_in(book)`` — the lines of **one** book only (``book = accounting`` or ``book = tax``):
  the book-tax differences the reconciliation explains (K-07-T11);
- ``posted_lines(book, …)`` — the posted (and reversed: a reversal posts its own mirror entry, so
  the pair nets to zero) lines of a book, optionally dated ``date_from``…``date_to`` (the line's
  own copy of its entry's date, index ``(organisation, account, date, book)``), of some accounts,
  of one organisation outside the tenant context (``organisation=``);
- ``balances(book, as_of=…, date_from=…, accounts=…)`` → ``{account_id: net}`` (debit − credit);
- ``totals(book, …)`` → ``{account_id: (debits, credits)}``;
- ``period_movements(ranges, book=…)`` / ``balances_at(dates, book=…)`` — one grouped query for
  several columns (moved here from ``reports.aggregation``, K-01-T04, which re-exports them);
- ``retained_earnings(book, as_of)`` — the Retained earnings account's balance in a book: the
  year-end roll posts one closing journal per book (C-06-T04), so the one account carries two
  balances, one per book (K-07-T06, ADR-0008 §3).

Drafts and entries awaiting approval never count.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

from django.db.models import Case, DecimalField, F, Q, QuerySet, Sum, When
from django.db.models.functions import Coalesce

from .models import LOCKED_STATUSES, Book, JournalLine, LedgerError

ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=18, decimal_places=2)
#: The report books (``both`` is a line book, not a report book).
BOOKS: tuple[str, ...] = (Book.ACCOUNTING, Book.TAX)


class UnknownBook(LedgerError):
    """A book other than accounting / tax (``ledger.book.unknown``)."""


def line_books(book: str) -> list[str]:
    """The line books of report book ``book``: ``both`` + the book itself."""
    if book not in BOOKS:
        raise UnknownBook(
            "A book is accounting or tax, not %(book)s.",
            code="ledger.book.unknown",
            params={"book": repr(book)},
        )
    return [Book.BOTH, book]


def only_in(book: str) -> list[str]:
    """The lines of one book only — the book-tax differences."""
    line_books(book)
    return [book]


def posted_lines(
    book: str,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    accounts: Iterable[int] | None = None,
    organisation: Any = None,
    one_book_only: bool = False,
) -> QuerySet[JournalLine]:
    """Posted (and reversed) lines of ``book`` (module docstring)."""
    books = only_in(book) if one_book_only else line_books(book)
    if organisation is not None:
        rows = JournalLine._base_manager.filter(organisation=organisation)
    else:
        rows = JournalLine.objects.all()
    rows = rows.filter(book__in=books, entry__status__in=sorted(LOCKED_STATUSES))
    if date_from is not None:
        rows = rows.filter(date__gte=date_from)
    if date_to is not None:
        rows = rows.filter(date__lte=date_to)
    if accounts is not None:
        rows = rows.filter(account_id__in=list(accounts))
    return rows


def totals(
    book: str,
    *,
    as_of: dt.date | None = None,
    date_from: dt.date | None = None,
    accounts: Iterable[int] | None = None,
    organisation: Any = None,
    one_book_only: bool = False,
) -> dict[int, tuple[Decimal, Decimal]]:
    """``{account_id: (Σ debit, Σ credit)}`` of the book's posted lines."""
    rows = (
        posted_lines(
            book,
            date_from=date_from,
            date_to=as_of,
            accounts=accounts,
            organisation=organisation,
            one_book_only=one_book_only,
        )
        .values("account_id")
        .annotate(debit=Coalesce(Sum("debit"), ZERO), credit=Coalesce(Sum("credit"), ZERO))
        .order_by("account_id")
    )
    return {row["account_id"]: (row["debit"], row["credit"]) for row in rows}


def balances(
    book: str,
    *,
    as_of: dt.date | None = None,
    date_from: dt.date | None = None,
    accounts: Iterable[int] | None = None,
    organisation: Any = None,
    one_book_only: bool = False,
) -> dict[int, Decimal]:
    """``{account_id: debit − credit}`` of the book's posted lines (zero balances left out)."""
    found = totals(
        book,
        as_of=as_of,
        date_from=date_from,
        accounts=accounts,
        organisation=organisation,
        one_book_only=one_book_only,
    )
    return {pk: debit - credit for pk, (debit, credit) in found.items() if debit != credit}


def _net() -> Any:
    return F("debit") - F("credit")


def period_movements(
    ranges: Sequence[Any],
    *,
    book: str = Book.ACCOUNTING,
    tracking: Q | None = None,
    accounts: Iterable[int] | None = None,
) -> dict[int, list[Decimal]]:
    """``{account_id: [net movement per range]}`` — ranges have ``start`` and ``end``."""
    if not ranges:
        return {}
    first = min(r.start for r in ranges)
    last = max(r.end for r in ranges)
    sums = {
        f"p{i}": Coalesce(
            Sum(
                Case(
                    When(Q(date__gte=r.start, date__lte=r.end), then=_net()),
                    default=ZERO,
                    output_field=MONEY,
                )
            ),
            ZERO,
            output_field=MONEY,
        )
        for i, r in enumerate(ranges)
    }
    rows = posted_lines(book, date_from=first, date_to=last, accounts=accounts)
    if tracking is not None:
        rows = rows.filter(tracking)
    found: Any = rows.values("account_id").annotate(**sums)
    return {row["account_id"]: [row[f"p{i}"] for i in range(len(ranges))] for row in found}


def balances_at(
    dates: Sequence[dt.date],
    *,
    book: str = Book.ACCOUNTING,
    tracking: Q | None = None,
    accounts: Iterable[int] | None = None,
) -> dict[int, list[Decimal]]:
    """``{account_id: [balance at each date]}`` — everything dated on or before each date."""
    if not dates:
        return {}
    sums = {
        f"b{i}": Coalesce(
            Sum(Case(When(date__lte=day, then=_net()), default=ZERO, output_field=MONEY)),
            ZERO,
            output_field=MONEY,
        )
        for i, day in enumerate(dates)
    }
    rows = posted_lines(book, date_to=max(dates), accounts=accounts)
    if tracking is not None:
        rows = rows.filter(tracking)
    found: Any = rows.values("account_id").annotate(**sums)
    return {row["account_id"]: [row[f"b{i}"] for i in range(len(dates))] for row in found}


def retained_earnings(book: str, as_of: dt.date, *, organisation: Any = None) -> Decimal:
    """The Retained earnings account's credit balance in ``book`` on ``as_of`` (K-07-T06):
    opening balances, the year-end rolls of that book and anything else posted to it.
    ``0.00`` when the chart has no Retained earnings account."""
    from .models import Account, SystemRole

    query = Account._base_manager.filter(system_role=SystemRole.RETAINED_EARNINGS)
    if organisation is not None:
        query = query.filter(organisation=organisation)
    else:
        query = Account.objects.filter(system_role=SystemRole.RETAINED_EARNINGS)
    account = query.order_by("pk").first()
    if account is None:
        return ZERO
    net = balances(book, as_of=as_of, accounts=[account.pk], organisation=organisation)
    return -net.get(account.pk, ZERO)
