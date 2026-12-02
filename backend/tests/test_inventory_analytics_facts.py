"""H-09-T04 — the fact builder: rows from the current invoice revisions, credit notes and COGS
movements, updated incrementally when a document posts, is revised or voided.

Acceptance (integration tie-out): for a fixture period, Σ fact revenue (+ revenue of lines
without an item) = the revenue the sales journals posted to the general ledger, and Σ fact COGS =
the COGS the stock journals posted — with a revision moving an invoice into the period, a revised
quantity, a document discount, a service, untracked goods, a free-text line, a credit note with a
return, a void inside and a void outside the period. The incremental rows equal a full rebuild."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.analytics_facts import build_rows, rebuild, summarize, tieout
from numo9.inventory.analytics_models import FactKind, SalesItemFact
from numo9.tenancy.context import org_context
from tests.analytics_helpers import analytics_books, credit, revised, sell, voided

pytestmark = pytest.mark.django_db
D = Decimal
Q2 = (dt.date(2026, 4, 1), dt.date(2026, 6, 30))
Q3 = (dt.date(2026, 7, 1), dt.date(2026, 9, 30))
Q4 = (dt.date(2026, 10, 1), dt.date(2026, 12, 31))


def _fixture() -> dict[str, Any]:
    books = analytics_books()
    first = sell(books, [("chair", "3", "20")], dt.date(2026, 6, 28))
    revised(books, first, quantities={0: "4"}, day=dt.date(2026, 7, 2))  # crosses into Q3
    books["first"] = first
    second = sell(
        books,
        [("chair", "10", "20"), ("install", "2", "50"), (None, "1", "30")],
        dt.date(2026, 7, 10),
        discount_type="percent",
        discount_value=D("5"),
    )
    books["second"] = second
    third = sell(books, [("table", "2", "150"), ("lamp", "5", "30")], dt.date(2026, 8, 5))
    revised(books, third, quantities={0: "3"})
    fourth = sell(books, [("lamp", "4", "30")], dt.date(2026, 9, 10))
    voided(books, fourth, dt.date(2026, 10, 2))  # void outside the period
    fifth = sell(books, [("chair", "1", "20")], dt.date(2026, 9, 20))
    voided(books, fifth)  # void on its own date
    credit(
        books,
        [("chair", "2", "20"), ("stain", "1", "10")],
        dt.date(2026, 9, 15),
        invoice=second,
    )
    sell(books, [("stain", "3", "10")], dt.date(2026, 9, 30))
    sell(books, [("chair", "5", "20")], dt.date(2026, 10, 5))
    return books


@pytest.fixture(scope="module")
def books(django_db_setup: Any, django_db_blocker: Any) -> Any:
    """Built once for the module (approvals are slow) and rolled back at the end."""
    from django.db import transaction

    with django_db_blocker.unblock():
        atomic = transaction.atomic()
        atomic.__enter__()
        try:
            yield _fixture()
        finally:
            transaction.set_rollback(True)
            atomic.__exit__(None, None, None)


def _stored(org: Any, period: tuple[dt.date, dt.date] | None = None) -> list[SalesItemFact]:
    with org_context(org):
        rows = SalesItemFact.objects.all()
        if period:
            rows = rows.filter(date__gte=period[0], date__lte=period[1])
        return list(rows)


def _key(row: SalesItemFact) -> tuple[Any, ...]:
    return (
        row.date, row.kind, row.item_id, row.location_id, row.customer_id, row.category_id,
        row.price_list_id, row.item_type, D(row.qty_base), D(row.revenue_base), D(row.cogs_base),
        row.document_type, str(row.document_id), str(row.revision_id), str(row.line_id),
        row.document_number,
    )  # fmt: skip


@pytest.mark.data_validation
@pytest.mark.parametrize("period", [Q2, Q3, Q4], ids=["Q2", "Q3", "Q4"])
def test_fact_totals_tie_to_gl_revenue_and_cogs(books: dict[str, Any], period: Any) -> None:
    result = tieout(books["org"], *period)
    assert result.revenue_difference == 0, result
    assert result.cogs_difference == 0, result


def test_q3_tieout_figures(books: dict[str, Any]) -> None:
    result = tieout(books["org"], *Q3)
    # chair 80 + 190 − 40, install 95, table 450, lamp 150 + 120, stain 30 − 10
    assert result.fact_revenue == D("1065.00")
    assert result.unattributed_revenue == D("28.50")  # the free-text line after the 5 % discount
    assert result.gl_revenue == D("1093.50")
    assert result.fact_cogs == result.gl_cogs == D("288.00")  # 60 + 120 + 108


def test_per_item_figures_for_the_period(books: dict[str, Any]) -> None:
    figures = summarize(_stored(books["org"], Q3))
    chair, table, lamp = books["chair"], books["table"], books["lamp"]
    assert figures[chair.pk] == {"qty": D("12"), "revenue": D("230.00"), "cogs": D("60.00")}
    assert figures[table.pk] == {"qty": D("3"), "revenue": D("450.00"), "cogs": D("120.00")}
    assert figures[lamp.pk] == {"qty": D("9"), "revenue": D("270.00"), "cogs": D("108.00")}
    assert figures[books["install"].pk] == {"qty": D("2"), "revenue": D("95.00"), "cogs": 0}
    assert figures[books["stain"].pk] == {"qty": D("2"), "revenue": D("20.00"), "cogs": 0}


def test_only_the_current_revision_counts(books: dict[str, Any]) -> None:
    first = books["first"]
    with org_context(books["org"]):
        first.refresh_from_db()
        rows = list(SalesItemFact.objects.filter(document_id=first.public_id))
    assert [(r.kind, r.date, r.qty_base, r.revision_id) for r in rows] == [
        (FactKind.INVOICE, dt.date(2026, 7, 2), D("4"), first.current_revision.public_id)
    ]
    assert rows[0].document_number.endswith("-1")
    assert rows[0].location_id == books["main"].pk
    assert rows[0].category_id == books["furniture"].pk


def test_void_and_credit_note_rows(books: dict[str, Any]) -> None:
    rows = _stored(books["org"])
    voids = sorted((r.date, r.qty_base) for r in rows if r.kind == FactKind.VOID)
    assert voids == [(dt.date(2026, 9, 20), D("-1")), (dt.date(2026, 10, 2), D("-4"))]
    notes = sorted(
        ((r.item_id, r.qty_base, r.revenue_base, r.cogs_base) for r in rows
         if r.kind == FactKind.CREDIT_NOTE),
        key=lambda t: t[0],
    )  # fmt: skip
    assert notes == sorted(
        [
            (books["chair"].pk, D("-2"), D("-40.00"), D("-10.00")),  # returned at 5.00
            (books["stain"].pk, D("-1"), D("-10.00"), D("0.00")),  # untracked: no COGS
        ],
        key=lambda t: t[0],
    )


def test_incremental_rows_equal_a_full_rebuild(books: dict[str, Any]) -> None:
    org = books["org"]
    incremental = sorted(_key(r) for r in _stored(org))
    assert incremental == sorted(_key(r) for r in build_rows(org))
    first = rebuild(org)
    again = rebuild(org)  # idempotent
    assert first.rows == again.rows == len(incremental)
    assert sorted(_key(r) for r in _stored(org)) == incremental
