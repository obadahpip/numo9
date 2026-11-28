"""K-03-T02 — the aging bucket engine: configurable buckets (default Current, 1–30, 31–60, 61–90,
Over 90; any increasing whole-day edges), by due date or by invoice date, the bucket boundaries
(day 0, 1, 30, 31, 90, 91), credits negative in their bucket, rows and totals equal to the sum of
the open items; on the historical receivables fixture the 1–30 bucket holds exactly invoice A."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.reports.aging import age, age_side, buckets_from, days_of, parse_edges
from numo9.reports.engine import ReportError
from numo9.reports.open_items import OpenDocument
from numo9.tenancy.context import org_context
from tests.ar_aging_helpers import AS_AT, historical_books

D = Decimal
ON = dt.date(2026, 6, 30)


def item(due_days_ago: int | None, amount: str, contact: int = 1, dated: int = 40) -> OpenDocument:
    due = None if due_days_ago is None else ON - dt.timedelta(days=due_days_ago)
    return OpenDocument(
        "receivables",
        "invoice",
        contact,
        f"INV-{due_days_ago}-{amount}",
        "r",
        ON - dt.timedelta(days=dated),
        due,
        D(amount),
        D(amount),
    )


def test_default_and_custom_buckets() -> None:
    keys = [b.key for b in buckets_from()]
    assert keys == ["current", "1_30", "31_60", "61_90", "over_90"]
    assert [b.label for b in buckets_from()] == [
        "Current",
        "1–30 days",
        "31–60 days",
        "61–90 days",
        "Over 90 days",
    ]
    assert [b.key for b in buckets_from((15, 30))] == ["current", "1_15", "16_30", "over_30"]
    assert parse_edges(" 15, 45 ") == (15, 45) and parse_edges("") == (30, 60, 90)
    for bad in ((), (30, 30), (60, 30), (0, 30), tuple(range(1, 20))):
        with pytest.raises(ReportError) as error:
            buckets_from(bad)
        assert error.value.code == "reports.aging.edges"
    with pytest.raises(ReportError):
        parse_edges("thirty")


def test_boundaries_by_due_date() -> None:
    items = [
        item(-5, "1"),  # due in 5 days → current
        item(0, "2"),  # due today → current
        item(1, "4"),
        item(30, "8"),
        item(31, "16"),
        item(90, "32"),
        item(91, "64"),
        item(None, "-128"),  # a credit without a due date → current, negative
    ]
    aging = age(items, ON)
    row = aging.rows[1]
    assert row.amounts == {
        "current": D("-125"),
        "1_30": D("12"),
        "31_60": D("16"),
        "61_90": D("32"),
        "over_90": D("64"),
    }
    assert row.counts == {"current": 3, "1_30": 2, "31_60": 1, "61_90": 1, "over_90": 1}
    assert row.total == sum((i.outstanding for i in items), D("0")) == aging.total


def test_by_invoice_date_and_custom_buckets() -> None:
    items = [item(None, "10", dated=0), item(None, "20", dated=10), item(5, "40", dated=20)]
    aging = age(items, ON, "invoice_date", buckets_from((15,)))
    assert aging.rows[1].amounts == {"current": D("10"), "1_15": D("20"), "over_15": D("40")}
    assert days_of(items[2], ON, "invoice_date") == 20
    assert days_of(items[2], ON, "due_date") == 5
    with pytest.raises(ReportError) as error:
        age(items, ON, "posting_date")
    assert error.value.code == "reports.aging.basis"


def test_totals_and_counts_across_contacts() -> None:
    aging = age([item(10, "5", 1), item(10, "7", 2), item(45, "11", 2)], ON)
    assert aging.totals()["1_30"] == D("12") and aging.counts()["1_30"] == 2
    assert aging.total == D("23") and sorted(aging.rows) == [1, 2]


@pytest.mark.django_db
def test_historical_fixture_buckets() -> None:
    books: dict[str, Any] = historical_books()
    with org_context(books["org"]):
        aging = age_side(books["org"], "receivables", AS_AT)
    on, bc = aging.rows[books["on"].pk], aging.rows[books["bc"].pk]
    assert aging.counts()["1_30"] == 1  # invoice A: due 31 May, 30 days past due on 30 June
    assert [a.item.document for a in on.items if a.bucket == "1_30"] == [books["a"].number]
    assert on.amounts["1_30"] == D("63.00")
    # B is not yet due (1 July); the prepayment and the credit note have no due date.
    assert on.amounts["current"] == D("1017.00") - D("40.00") - D("56.50")
    assert bc.amounts["61_90"] == D("224.00")  # C: 77 days past due
    assert aging.total == D("1207.50")
    by_date = age_side(books["org"], "receivables", AS_AT, basis="invoice_date")
    assert by_date.rows[books["bc"].pk].amounts["over_90"] == D("224.00")  # dated 15 March
