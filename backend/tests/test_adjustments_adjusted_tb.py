"""K-10-T03 — the adjusted trial balance query: TB + draft adjustments per account.

Acceptance: adjusted = TB + adjustments on every line (property test over random posted journals
and random draft adjustments). Also: opening / debits / credits / closing from posted lines only,
closing = the C-02 trial balance, an adjustment's book (both counts in each book, accounting or
tax only in its own), posted and discarded adjustments and those dated after the period never in
the adjustment columns, the AJE chips per row, sorting by code, accounts with nothing left out,
other organisations never counted.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.adjustments.adjusted_tb import adjusted_trial_balance
from numo9.adjustments.models import AdjustmentStatus
from numo9.ledger.models import Account
from numo9.ledger.services import post_journal
from numo9.ledger.trial_balance import trial_balance
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.adjustment_helpers import YEAR_END, chart, make_adjustment, teardown_postings
from tests.journal_helpers import pay

pytestmark = pytest.mark.django_db
D = Decimal
START = dt.date(2026, 1, 1)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Refined Interiors Inc.")


@pytest.fixture(autouse=True)
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


@pytest.fixture
def acc(org: Organisation) -> dict[str, Account]:
    return chart(org)


def by_code(result: Any) -> dict[str, Any]:
    return {row.code: row for row in result.rows}


def test_teardown_books_with_two_adjustments(org: Organisation, acc: dict[str, Account]) -> None:
    teardown_postings(acc)
    aje1 = make_adjustment(org, [(acc["petty"], "994.17", ""), (acc["shareholder"], "", "994.17")])
    aje2 = make_adjustment(org, [(acc["prepaid"], "120.00", ""), (acc["fees"], "", "120.00")])
    result = adjusted_trial_balance("accounting", START, YEAR_END)
    rows = by_code(result)
    assert list(rows) == ["1000", "1400", "2400", "5515", "5590", "5920"]
    petty = rows["1000"]
    assert (petty.opening, petty.debit, petty.credit, petty.closing) == (
        D("0"),
        D("0"),
        D("994.17"),
        D("-994.17"),
    )
    assert (petty.adjustment_debit, petty.adjusted) == (D("994.17"), D("0.00"))
    assert [ref.label for ref in petty.adjustments] == ["AJE-1"]
    assert rows["5590"].adjusted == D("180.00")
    assert [ref.label for ref in rows["5590"].adjustments] == ["AJE-2"]
    assert rows["5515"].adjustments == ()
    assert [ref.public_id for ref in result.adjustments] == [
        str(aje1.public_id),
        str(aje2.public_id),
    ]
    totals = result.column_totals()
    assert totals[2:4] == [D("994.17"), D("994.17")]  # movement
    assert totals[4:6] == [D("994.17"), D("994.17")]  # closing
    assert totals[6:8] == [D("1114.17"), D("1114.17")]  # adjustments
    assert totals[8:10] == [D("994.17"), D("994.17")]  # adjusted
    assert result.balanced


def test_opening_and_movement_split_at_date_from(acc: dict[str, Account]) -> None:
    teardown_postings(acc)
    result = adjusted_trial_balance("accounting", dt.date(2026, 6, 10), YEAR_END)
    petty = by_code(result)["1000"]
    assert (petty.opening, petty.credit, petty.closing) == (
        D("-417.22"),
        D("576.95"),
        D("-994.17"),
    )
    assert petty.values()[:6] == [D("0"), D("417.22"), D("0"), D("576.95"), D("0"), D("994.17")]


def test_closing_is_the_trial_balance(acc: dict[str, Account]) -> None:
    teardown_postings(acc)
    tb = {row.code: row.balance for row in trial_balance("accounting", as_of=YEAR_END).rows}
    result = adjusted_trial_balance("accounting", START, YEAR_END)
    assert {row.code: row.closing for row in result.rows} == tb


def test_adjustment_books(org: Organisation, acc: dict[str, Account]) -> None:
    make_adjustment(org, [(acc["prepaid"], "10.00", ""), (acc["fees"], "", "10.00")], book="both")
    make_adjustment(
        org, [(acc["prepaid"], "20.00", ""), (acc["fees"], "", "20.00")], book="accounting"
    )
    make_adjustment(
        org,
        [(acc["prepaid"], "40.00", ""), (acc["fees"], "", "40.00")],
        book="tax",
        journal_type="tax_adjustment",
    )
    accounting = by_code(adjusted_trial_balance("accounting", START, YEAR_END))["1400"]
    tax = by_code(adjusted_trial_balance("tax", START, YEAR_END))["1400"]
    assert accounting.adjustment_debit == D("30.00")
    assert [r.label for r in accounting.adjustments] == ["AJE-1", "AJE-2"]
    assert tax.adjustment_debit == D("50.00")
    assert [r.label for r in tax.adjustments] == ["AJE-1", "AJE-3"]


def test_only_drafts_up_to_date_to(org: Organisation, acc: dict[str, Account]) -> None:
    make_adjustment(org, [(acc["prepaid"], "1.00", ""), (acc["fees"], "", "1.00")])
    discarded = make_adjustment(org, [(acc["prepaid"], "2.00", ""), (acc["fees"], "", "2.00")])
    discarded.status = AdjustmentStatus.DISCARDED
    discarded.save()
    make_adjustment(
        org,
        [(acc["prepaid"], "4.00", ""), (acc["fees"], "", "4.00")],
        date=dt.date(2027, 1, 31),
    )
    row = by_code(adjusted_trial_balance("accounting", START, YEAR_END))["1400"]
    assert row.adjustment_debit == D("1.00")
    assert [r.label for r in row.adjustments] == ["AJE-1"]


def test_posted_adjustment_counts_once(org: Organisation, acc: dict[str, Account]) -> None:
    """A posted adjustment's journal is in the movement and the adjustment leaves the columns."""
    item = make_adjustment(org, [(acc["prepaid"], "5.00", ""), (acc["fees"], "", "5.00")])
    entry = post_journal(pay(acc["prepaid"], acc["fees"], "5.00", YEAR_END))
    item.status, item.journal = AdjustmentStatus.POSTED, entry
    item.save()
    row = by_code(adjusted_trial_balance("accounting", START, YEAR_END))["1400"]
    assert (row.debit, row.adjustment_debit, row.adjusted) == (D("5.00"), D("0"), D("5.00"))


def test_accounts_without_anything_left_out(acc: dict[str, Account]) -> None:
    post_journal(pay(acc["fees"], acc["petty"], "5.00", dt.date(2026, 3, 1)))
    post_journal(pay(acc["petty"], acc["fees"], "5.00", dt.date(2026, 3, 2)))
    assert set(by_code(adjusted_trial_balance("accounting", START, YEAR_END))) == {"1000", "5590"}
    # nothing in the period and a zero opening balance: the accounts are left out
    assert (
        adjusted_trial_balance("accounting", dt.date(2027, 1, 1), dt.date(2027, 1, 31)).rows == ()
    )


def test_other_organisations_never_count(acc: dict[str, Account]) -> None:
    teardown_postings(acc)
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert adjusted_trial_balance("accounting", START, YEAR_END).rows == ()


def test_book_and_dates_checked(acc: dict[str, Account]) -> None:
    from numo9.ledger.balances import UnknownBook

    with pytest.raises(UnknownBook):
        adjusted_trial_balance("both", START, YEAR_END)
    with pytest.raises(ValueError, match="ends before"):
        adjusted_trial_balance("accounting", YEAR_END, START)


# ---- property: adjusted = TB + adjustments per line (acceptance) ------------------------------

KEYS = ("petty", "prepaid", "shareholder", "advertising", "fees", "travel")
amounts = st.integers(min_value=1, max_value=10**9).map(lambda n: Decimal(n) / 100)


@st.composite
def entries(draw: st.DrawFn) -> list[list[tuple[str, Decimal]]]:
    """0–3 balanced entries as (account key, signed amount: + debit, − credit) lines."""
    out = []
    for _ in range(draw(st.integers(0, 3))):
        debits = draw(st.lists(st.tuples(st.sampled_from(KEYS), amounts), min_size=1, max_size=3))
        total = sum((amount for _, amount in debits), Decimal("0"))
        out.append([*debits, (draw(st.sampled_from(KEYS)), -total)])
    return out


PROPERTY = settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)


class _Rollback(Exception):
    """Undo each example."""


@PROPERTY
@given(
    posted=entries(),
    drafts=entries(),
    books=st.lists(st.sampled_from(["both", "accounting"]), min_size=3, max_size=3),
)
def test_property_adjusted_is_tb_plus_adjustments(
    org: Organisation,
    acc: dict[str, Account],
    posted: list[list[tuple[str, Decimal]]],
    drafts: list[list[tuple[str, Decimal]]],
    books: list[str],
) -> None:
    try:
        with transaction.atomic():
            for lines in posted:
                post_journal(
                    JournalSpec(
                        date=dt.date(2026, 6, 1),
                        lines=tuple(
                            LineSpec(acc[k], debit=a) if a > 0 else LineSpec(acc[k], credit=-a)
                            for k, a in lines
                        ),
                    )
                )
            expected: dict[str, Decimal] = {}
            for i, lines in enumerate(drafts):
                make_adjustment(
                    org,
                    [(acc[k], str(a), "") if a > 0 else (acc[k], "", str(-a)) for k, a in lines],
                    book=books[i],
                )
                if books[i] in ("both", "accounting"):
                    for k, a in lines:
                        expected[acc[k].code] = expected.get(acc[k].code, D("0")) + a
            tb = {r.code: r.balance for r in trial_balance("accounting", as_of=YEAR_END).rows}
            result = adjusted_trial_balance("accounting", START, YEAR_END)
            for row in result.rows:
                assert row.closing == tb.get(row.code, D("0"))
                assert row.adjustment == expected.get(row.code, D("0"))
                assert row.adjusted == row.closing + row.adjustment
            totals = result.column_totals()
            for i in range(0, 10, 2):
                assert totals[i] - totals[i + 1] == sum(
                    (r.values()[i] - r.values()[i + 1] for r in result.rows), D("0")
                )
            assert totals[8] == totals[9]  # every draft balances → adjusted balances
            assert result.balanced
            raise _Rollback
    except _Rollback:
        pass
