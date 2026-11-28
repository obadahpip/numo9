"""K-03-T01 — the open-item query: the receivables open as at a date from the current invoice
revisions, the allocations dated up to the date, credit notes and customer credits (the historical
fixture of ``ar_aging_helpers``); a payment after the as-at date leaves the invoice open; the same
query answers for any contact subset and agrees with the statements' receivables source; a
payables source plugs into the same query."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.reports.open_items import (
    OpenDocument,
    balances,
    open_items,
    register_source,
    unregister_source,
)
from numo9.sales.current import RECEIVABLES as STATEMENT_SOURCE
from numo9.tenancy.context import org_context
from tests.ar_aging_helpers import AS_AT, historical_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    return historical_books()


def by_document(items: list[OpenDocument]) -> dict[str, Decimal]:
    return {item.document: item.outstanding for item in items}


def test_open_items_as_at_the_end_of_june(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        items = open_items(books["org"], "receivables", AS_AT)
    a, b, c, note = books["a"], books["b"], books["c"], books["note"]
    assert b.current_revision is not None
    revised = b.current_revision.number_display
    assert revised.endswith("-1")
    assert by_document(items) == {
        a.number: D("63.00"),  # 113.00 less the 50.00 of 20 June; the July payment is later
        revised: D("1017.00"),  # the current revision, not the original 1,130.00
        c.number: D("224.00"),
        "Prepayment": D("-40.00"),
        note.number: D("-56.50"),  # applied to B only on 5 July
    }
    assert books["d"].number not in by_document(items)  # dated after the as-at date
    assert sum((i.outstanding for i in items), D("0")) == D("1207.50")
    kinds = {i.document: i.kind for i in items}
    assert kinds[note.number] == "credit_note" and kinds["Prepayment"] == "prepayment"
    invoice_b = next(i for i in items if i.document == revised)
    assert (invoice_b.original, invoice_b.due_date) == (D("1017.00"), dt.date(2026, 7, 1))


def test_later_dates_and_earlier_dates(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        july = by_document(open_items(org, "receivables", dt.date(2026, 7, 31)))
        may = by_document(open_items(org, "receivables", dt.date(2026, 5, 31)))
    assert books["a"].number not in july  # paid in full on 10 July
    assert july[books["b"].current_revision.number_display] == D("997.00")  # 20.00 applied
    assert july[books["note"].number] == D("-36.50")
    assert july[books["d"].number] == D("339.00")
    assert may == {books["a"].number: D("113.00"), books["c"].number: D("224.00")}


def test_contact_subset_and_statement_agreement(books: dict[str, Any]) -> None:
    org, on, bc = books["org"], books["on"], books["bc"]
    with org_context(org):
        everyone = open_items(org, "receivables", AS_AT)
        only_bc = open_items(org, "receivables", AS_AT, contacts=[bc.pk])
        assert [i.document for i in only_bc] == [books["c"].number]
        totals = balances(everyone)
        for who in (on, bc):
            statement = STATEMENT_SOURCE.open_items(who, AS_AT)
            assert totals[who.pk] == sum((s.outstanding for s in statement), D("0"))
            assert sorted(s.outstanding for s in statement) == sorted(
                i.outstanding for i in everyone if i.contact_id == who.pk
            )


def test_a_payables_source_uses_the_same_query(books: dict[str, Any]) -> None:
    class Bills:
        side = "payables"

        def open_documents(self, organisation: Any, as_at: Any, contacts: Any) -> list[Any]:
            return [
                OpenDocument("payables", "bill", 7, "BILL-1", "x", as_at, as_at, D("5"), D("5")),
                OpenDocument("payables", "bill", 7, "BILL-0", "y", as_at, as_at, D("1"), D("0")),
            ]

    source = Bills()
    register_source(source)  # type: ignore[arg-type]
    try:
        with org_context(books["org"]):
            found = open_items(books["org"], "payables", AS_AT)
        assert [i.document for i in found] == ["BILL-1"]  # nothing outstanding is left out
    finally:
        unregister_source(source)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        open_items(books["org"], "other", AS_AT)  # type: ignore[arg-type]
