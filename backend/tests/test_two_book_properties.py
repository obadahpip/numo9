"""K-07 property tests of the two books, over random sets of journals posted by the real posting
engine (``post_journal``: validation, the C-03 policy and the K-07-T03 tax-book rule):

- K-07-T09 — the trial balance of each book is zero: TB(accounting) = 0 and TB(tax) = 0;
- K-07-T10 — accounting NI − Σ(tax-only lines on P&L, debit − credit) + Σ(accounting-only lines on
  P&L, debit − credit) = tax NI, with the net incomes read from the income statement report.

A journal is one of: an ordinary journal (every line in both books), an accounting-only entry
(``book = accounting`` — a provision the tax book never sees), a tax adjustment journal (every
line in the tax book, never a bank account, P&L lines with their Schedule 1 category) or a
mixed journal (both + accounting lines, each balancing on its own).

The acceptance count is 1,000 examples per property: ``NUMO9_TWO_BOOK_PROPERTY_EXAMPLES=1000``
(passed when written); the default run does 100 so the suite stays quick.
"""

from __future__ import annotations

import datetime as dt
import os
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.ledger import balances
from numo9.ledger.models import Account, Book, JournalCategory
from numo9.ledger.services import post_journal
from numo9.ledger.trial_balance import trial_balance
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db

EXAMPLES = int(os.environ.get("NUMO9_TWO_BOOK_PROPERTY_EXAMPLES", "100"))
DAY = dt.date(2026, 3, 31)
ZERO = Decimal("0.00")

#: Accounts by key: (code, name, subtype). ``pl`` marks revenue / expense accounts.
CHART = {
    "cash": ("1000", "Chequing", "bank"),
    "ar": ("1200", "Accounts receivable", "current_asset"),
    "equipment": ("1700", "Equipment", "fixed_asset"),
    "accum": ("1710", "Accumulated amortization", "accumulated_amortisation"),
    "reserve": ("2400", "Warranty reserve", "current_liability"),
    "sales": ("4000", "Sales", "revenue"),
    "meals": ("6200", "Meals and entertainment", "operating_expense"),
    "amort": ("6400", "Amortization", "amortisation"),
}
NON_BANK = [key for key in CHART if key != "cash"]
#: A Schedule 1 category for each P&L account of a tax adjustment.
CATEGORY = {"sales": "other_addition", "meals": "meals_entertainment", "amort": "amortization"}

amounts = st.decimals(min_value="0.01", max_value="5000.00", places=2)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Two Books Ltd")


@pytest.fixture(autouse=True)
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


@pytest.fixture
def acc(org: Organisation) -> dict[str, Account]:
    return {key: account(org, code, name, subtype=sub) for key, (code, name, sub) in CHART.items()}


Line = tuple[str, Decimal, Decimal, str]  # account key, debit, credit, book


@st.composite
def balanced(draw: st.DrawFn, keys: list[str], book: str) -> list[Line]:
    """1–3 debits and 1–2 credits of the same total, on ``keys``, all in ``book``."""
    debits = draw(st.lists(amounts, min_size=1, max_size=3))
    total = sum(debits, ZERO)
    parts = draw(st.integers(1, 2))
    first = total if parts == 1 else draw(st.decimals(min_value="0.00", max_value=total, places=2))
    credits = [first] if parts == 1 else [first, total - first]
    pick = st.sampled_from(keys)
    lines = [(draw(pick), amount, ZERO, book) for amount in debits]
    lines += [(draw(pick), ZERO, amount, book) for amount in credits if amount > 0]
    return lines


@st.composite
def journal(draw: st.DrawFn) -> tuple[str, list[Line]]:
    kind = draw(st.sampled_from(["ordinary", "accounting_only", "tax_adjustment", "mixed"]))
    keys = list(CHART)
    if kind == "ordinary":
        return kind, draw(balanced(keys, Book.BOTH))
    if kind == "accounting_only":
        return kind, draw(balanced(keys, Book.ACCOUNTING))
    if kind == "tax_adjustment":
        return kind, draw(balanced(NON_BANK, Book.TAX))
    return kind, draw(balanced(keys, Book.BOTH)) + draw(balanced(keys, Book.ACCOUNTING))


def post_all(acc: dict[str, Account], journals: list[tuple[str, list[Line]]]) -> None:
    for kind, lines in journals:
        specs = [
            LineSpec(
                acc[key],
                debit=debit,
                credit=credit,
                book=book,
                tax_category=CATEGORY.get(key) if kind == "tax_adjustment" else None,
            )
            for key, debit, credit, book in lines
        ]
        journal_type = (
            JournalCategory.TAX_ADJUSTMENT if kind == "tax_adjustment" else JournalCategory.GENERAL
        )
        post_journal(
            JournalSpec(date=DAY, lines=specs, journal_type=journal_type, narration=kind),
            user=None,
        )


class _Rollback(Exception):
    """Undo each example's postings."""


PROPERTY = settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)


def in_rollback(test: Any) -> None:
    try:
        with transaction.atomic():
            test()
            raise _Rollback
    except _Rollback:
        pass


@PROPERTY
@given(journals=st.lists(journal(), min_size=1, max_size=4))
def test_property_each_book_trial_balance_is_zero(
    acc: dict[str, Account], journals: list[tuple[str, list[Line]]]
) -> None:
    """K-07-T09: TB(accounting) = 0 and TB(tax) = 0."""

    def check() -> None:
        post_all(acc, journals)
        for book in balances.BOOKS:
            tb = trial_balance(book, include_zero=True)
            assert tb.total_balance == 0 and tb.total_debit == tb.total_credit and tb.balanced
            assert sum(balances.balances(book).values(), ZERO) == ZERO

    in_rollback(check)


def report_net_income(book: str) -> Decimal:
    """Net income of ``book`` for the year, from the income statement report (K-02)."""
    from numo9.reports.parameters import DateRange
    from numo9.reports.statements import net_income, pnl_figures

    span = DateRange(dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    return net_income(pnl_figures([span], book))[0]


def one_book_pl(acc: dict[str, Account], book: str) -> Decimal:
    """Σ(debit − credit) of the lines of ``book`` only, on revenue and expense accounts."""
    pl = [a.pk for a in acc.values() if a.type in ("revenue", "expense")]
    return sum(balances.balances(book, accounts=pl, one_book_only=True).values(), ZERO)


@PROPERTY
@given(journals=st.lists(journal(), min_size=1, max_size=4))
def test_property_accounting_ni_less_adjustments_is_tax_ni(
    acc: dict[str, Account], journals: list[tuple[str, list[Line]]]
) -> None:
    """K-07-T10: accounting NI − Σ(tax adjustments affecting P&L) + Σ(accounting-only) = tax NI."""

    def check() -> None:
        post_all(acc, journals)
        accounting, tax = report_net_income(Book.ACCOUNTING), report_net_income(Book.TAX)
        tax_adjustments = one_book_pl(acc, Book.TAX)
        accounting_only = one_book_pl(acc, Book.ACCOUNTING)
        assert accounting - tax_adjustments + accounting_only == tax

    in_rollback(check)
