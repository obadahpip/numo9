"""H-09-T13 — property test: after any sequence of invoices, revisions (quantity and date, across
the period boundary), voids and credit notes (with returns), the rankings of a period equal a
recomputation from the documents' current revisions — per item quantity, revenue and COGS, and
the ranking order (revenue descending, then code).

The recomputation reads the documents directly (an invoice's rows are its current revision): an
invoice counts on its date; a void one also counts negated on its void date; a credit note counts
negated on its own date; COGS = quantity × the item's only receipt cost (one cost per item, so
average and FIFO agree). It never reads the fact table or the stock movements."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest
from django.db import transaction
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st

from numo9.inventory.analytics_rankings import RankingQuery, rankings
from numo9.sales.models import CreditNote, Invoice
from numo9.tenancy.context import org_context
from tests.analytics_helpers import analytics_books, credit, revised, sell, voided

pytestmark = pytest.mark.django_db
D = Decimal
PERIOD = (dt.date(2026, 10, 1), dt.date(2026, 12, 31))
FIRST = dt.date(2026, 9, 20)  # documents fall from 20 Sep to 9 Jan: some outside the period
ITEMS = ("chair", "table", "install")
COST = {"chair": D("5"), "table": D("40"), "install": None}  # install is a service: no cost

day = st.integers(min_value=0, max_value=111).map(lambda n: FIRST + dt.timedelta(days=n))
sell_op = st.tuples(
    st.just("sell"),
    st.sampled_from(ITEMS),
    st.integers(min_value=1, max_value=9),
    st.integers(min_value=1, max_value=99),
    day,
)
revise_op = st.tuples(
    st.just("revise"), st.integers(0, 5), st.integers(min_value=1, max_value=9), day
)
void_op = st.tuples(st.just("void"), st.integers(0, 5), st.integers(0, 20))
credit_op = st.tuples(
    st.just("credit"), st.integers(0, 5), st.integers(min_value=1, max_value=4), st.booleans()
)
operations = st.lists(st.one_of(sell_op, revise_op, void_op, credit_op), min_size=1, max_size=5)


def _play(books: dict[str, Any], ops: list[tuple[Any, ...]]) -> None:
    invoices: list[tuple[Invoice, str]] = []
    for op in ops:
        if op[0] == "sell":
            _, key, qty, price, when = op
            invoices.append((sell(books, [(key, str(qty), str(price))], when), key))
            continue
        live = [(inv, key) for inv, key in invoices if inv.status != "void"]
        if not live:
            continue
        invoice, key = live[op[1] % len(live)]
        if op[0] == "revise":
            revised(books, invoice, quantities={0: str(op[2])}, day=op[3])
        elif op[0] == "void":
            if invoice.amount_paid:
                continue
            voided(books, invoice, invoice.date + dt.timedelta(days=op[2]))
            with org_context(books["org"]):
                invoice.refresh_from_db()
        else:
            _, _, qty, back = op
            with org_context(books["org"]):
                line = invoice.lines.get()
            when = invoice.date + dt.timedelta(days=3)
            credit(
                books, [(key, str(qty), str(line.unit_price))], when, invoice=invoice, returned=back
            )


def _expected(books: dict[str, Any]) -> dict[int, dict[str, Decimal]]:
    """Per item: quantity, revenue and COGS of the period, from the documents themselves."""
    start, end = PERIOD
    by_pk = {books[key].pk: key for key in ITEMS}
    out: dict[int, dict[str, Decimal]] = defaultdict(
        lambda: {"qty": D(0), "revenue": D("0.00"), "cogs": D("0.00")}
    )

    def add(item_id: int, when: dt.date, qty: Decimal, revenue: Decimal, cost: bool) -> None:
        if not start <= when <= end:
            return
        unit = COST[by_pk[item_id]]
        row = out[item_id]
        row["qty"] += qty
        row["revenue"] += revenue
        if unit is not None and cost:
            row["cogs"] += qty * unit

    with org_context(books["org"]):
        for invoice in Invoice.objects.exclude(status__in=("draft", "awaiting_approval")):
            for line in invoice.lines.all():
                qty, net = D(line.base_qty), D(line.net)
                add(line.item_id, invoice.date, qty, net, True)
                if invoice.status == "void":
                    add(line.item_id, invoice.void_entry.date, -qty, -net, True)
        for note in CreditNote.objects.exclude(status__in=("draft", "awaiting_approval")):
            returned = set(
                note.lines.filter(stock_return__isnull=False).values_list("pk", flat=True)
            )
            for line in note.lines.all():
                add(line.item_id, note.date, -D(line.base_qty), -D(line.net), line.pk in returned)
    return dict(out)


@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(operations)
@example(  # a revision moving an invoice into the period, a void outside it, a credit note
    [
        ("sell", "chair", 3, 20, dt.date(2026, 9, 28)),
        ("revise", 0, 5, dt.date(2026, 10, 3)),
        ("sell", "table", 1, 150, dt.date(2026, 12, 30)),
        ("void", 1, 3),
        ("credit", 0, 2, True),
    ]
)
def test_rankings_equal_recomputation_from_current_revisions(ops: list[tuple[Any, ...]]) -> None:
    with transaction.atomic():  # each example in its own savepoint, rolled back
        books = analytics_books("Property Supply Inc.", with_people=False)
        _play(books, ops)
        expected = _expected(books)
        result = rankings(books["org"], RankingQuery(*PERIOD))
        got = {
            row.item_id: {
                "qty": row.qty,
                "revenue": row.revenue,
                "cogs": row.cogs if row.cogs is not None else D("0.00"),
            }
            for row in result.rows
        }
        assert got == expected
        order = sorted(
            expected,
            key=lambda pk: (-expected[pk]["revenue"], books[_key(books, pk)].code, pk),
        )
        assert [row.item_id for row in result.rows] == order
        transaction.set_rollback(True)


def _key(books: dict[str, Any], pk: int) -> str:
    return next(key for key in ITEMS if books[key].pk == pk)
