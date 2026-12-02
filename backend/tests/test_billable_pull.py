"""J-03-T04 — the pull service: the invoice customer's billable items (approved billable time,
flagged expenses of posted bills and approved claims) and the grouping fixtures — one line per
entry, per task, per day and one summary line give the expected lines (hours × rate for one rate,
1 × the sum for mixed rates, mark-up on expenses only); the running total of a dry run equals the
lines added; entries become Billed and linked; refusals (draft only, another customer, already
billed, not approved, another currency)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.sales.models import InvoiceStatus
from numo9.tenancy.context import org_context
from numo9.timesheets.billing import (
    BillingRefused,
    billable_items,
    plan_total,
    pull,
)
from numo9.timesheets.models import BillableLink, TimeEntryStatus
from tests.billable_helpers import MONDAY, approved_time, billing_books, draft_invoice

pytestmark = pytest.mark.django_db
D = Decimal
TUESDAY = MONDAY + dt.timedelta(days=1)


@pytest.fixture
def books() -> dict[str, Any]:
    """RENO-24 time: Alex demolition 2:00 Mon + 1:30 Tue at 100.00 (the project rate), Jo
    cabinets 3:00 Mon at 120.00 (the task rate), Alex 0:20 Tue without a task; FIT-07 (another
    customer) 1:00; a non-billable and a submitted entry that are never offered."""
    books = billing_books()
    reno, alex, jo = books["reno"], books["alex"], books["jo"]
    books["t1"] = approved_time(alex, reno, 120, MONDAY, task=books["demolition"], notes="Tear-out")
    books["t2"] = approved_time(alex, reno, 90, TUESDAY, task=books["demolition"])
    books["t3"] = approved_time(jo, reno, 180, MONDAY, task=books["cabinets"])
    books["t4"] = approved_time(alex, reno, 20, TUESDAY)
    books["other"] = approved_time(alex, books["fit"], 60)
    books["unbillable"] = approved_time(jo, reno, 60, TUESDAY, billable=False)
    books["invoice"] = draft_invoice(books)
    return books


def keys(*entries: Any) -> list[str]:
    return [f"time:{e.public_id}" for e in entries]


def time_keys(books: dict[str, Any]) -> list[str]:
    return keys(books["t1"], books["t2"], books["t3"], books["t4"])


def lines_of(result: Any) -> list[tuple[str, Decimal, Decimal]]:
    return [(line.description, line.quantity, line.unit_price) for line in result.lines]


def test_the_customers_billable_items(books: dict[str, Any]) -> None:
    items = billable_items(books["invoice"])
    assert [i.key for i in items] == time_keys(books)  # not FIT-07, not unbillable
    first = items[0]
    assert (first.quantity, first.rate, first.cost, first.currency) == (
        D("2.0000"),
        D("100"),
        D("200.00"),
        "CAD",
    )
    assert all(i.addable for i in items)
    assert [i.cost for i in items] == [D("200.00"), D("150.00"), D("360.00"), D("33.33")]


def test_one_line_per_entry(books: dict[str, Any]) -> None:
    result = pull(books["invoice"], time_keys(books), dry_run=True)
    assert [(q, p) for _d, q, p in lines_of(result)] == [
        (D("2.0000"), D("100.0000")),
        (D("1.5000"), D("100.0000")),
        (D("3.0000"), D("120.0000")),
        (D("0.3333"), D("100.0000")),
    ]
    assert lines_of(result)[0][0] == "RENO-24 · Demolition — Alex Morin, 23 Nov 2026: Tear-out"
    assert result.total == D("743.33")


def test_one_line_per_task(books: dict[str, Any]) -> None:
    result = pull(books["invoice"], time_keys(books), grouping="task", dry_run=True)
    assert lines_of(result) == [
        ("RENO-24 · Demolition — 3:30 h", D("3.5000"), D("100.0000")),
        ("RENO-24 · Cabinets — 3:00 h", D("3.0000"), D("120.0000")),
        ("RENO-24 · General — 0:20 h", D("0.3333"), D("100.0000")),
    ]
    assert result.total == D("743.33")


def test_one_line_per_day_mixed_rates_are_one_times_the_sum(books: dict[str, Any]) -> None:
    result = pull(books["invoice"], time_keys(books), grouping="day", dry_run=True)
    assert lines_of(result) == [
        # Monday mixes 100.00 and 120.00: 1 × (200.00 + 360.00)
        ("RENO-24 — time on 23 Nov 2026 (5:00 h)", D("1"), D("560.00")),
        ("RENO-24 — time on 24 Nov 2026 (1:50 h)", D("1.8333"), D("100.0000")),
    ]
    assert result.total == D("743.33")


def test_one_summary_line(books: dict[str, Any]) -> None:
    result = pull(books["invoice"], time_keys(books), grouping="summary", dry_run=True)
    assert lines_of(result) == [
        ("RENO-24 — time, 23 Nov 2026 to 24 Nov 2026 (6:50 h)", D("1"), D("743.33")),
    ]


def test_the_pull_adds_the_lines_links_and_bills_the_entries(books: dict[str, Any]) -> None:
    preview = pull(books["invoice"], time_keys(books), grouping="task", dry_run=True)
    result = pull(books["invoice"], time_keys(books), grouping="task", user=books["owner"])
    invoice = result.invoice
    with org_context(books["org"]):
        invoice.refresh_from_db()
        lines = list(invoice.lines.order_by("position"))
        assert len(lines) == 4  # the typed line + 3
        added = lines[1:]
        # running total (dry run) = the lines added
        assert sum((line.net for line in added), D("0")) == preview.total == D("743.33")
        assert [line.project for line in added] == [books["reno"]] * 3
        assert all(line.billable_key and line.account == books["revenue"] for line in added)
        assert all(line.tax_code is not None for line in added)
        assert invoice.subtotal == D("793.33")
        links = BillableLink.objects.filter(invoice=invoice).order_by("pk")
        assert links.count() == 4
        assert {link.invoice_line_id for link in links} == {line.pk for line in added}
        assert all(link.line_key == link.invoice_line.billable_key for link in links)
        assert [link.amount for link in links] == [
            D("200.00"),
            D("150.00"),
            D("360.00"),
            D("33.33"),
        ]
        for name in ("t1", "t2", "t3", "t4"):
            books[name].refresh_from_db()
            assert books[name].status == TimeEntryStatus.BILLED
    # billed entries are excluded from the next pull
    assert billable_items(draft_invoice(books)) == []


def test_partial_pull_leaves_the_rest_billable(books: dict[str, Any]) -> None:
    pull(books["invoice"], keys(books["t1"]))
    assert [i.key for i in billable_items(books["invoice"])] == keys(
        books["t2"], books["t3"], books["t4"]
    )


def test_refusals(books: dict[str, Any]) -> None:
    with pytest.raises(BillingRefused) as other:
        pull(books["invoice"], keys(books["other"]))
    assert other.value.code == "billable.contact_mismatch"
    with pytest.raises(BillingRefused) as unbillable:
        pull(books["invoice"], keys(books["unbillable"]))
    assert unbillable.value.code == "billable.not_billable"
    with pytest.raises(BillingRefused) as nothing:
        pull(books["invoice"], [])
    assert nothing.value.code == "billable.no_items"
    with pytest.raises(BillingRefused) as unknown:
        pull(books["invoice"], ["time:00000000-0000-0000-0000-000000000000"])
    assert unknown.value.code == "billable.unknown_item"
    with pytest.raises(BillingRefused) as grouping:
        pull(books["invoice"], keys(books["t1"]), grouping="week")
    assert grouping.value.code == "billable.grouping"
    pull(books["invoice"], keys(books["t1"]))
    with pytest.raises(BillingRefused) as billed:
        pull(draft_invoice(books), keys(books["t1"]))
    assert billed.value.code == "billable.already_billed"
    assert billed.value.params == {"items": keys(books["t1"])}


def test_only_a_draft_invoice(books: dict[str, Any]) -> None:
    from numo9.sales.posting import approve

    approved = approve(books["invoice"], books["owner"])
    assert approved.status == InvoiceStatus.APPROVED
    with pytest.raises(BillingRefused) as refused:
        pull(approved, keys(books["t1"]))
    assert refused.value.code == "billable.invoice_not_draft"


def test_another_currency_is_listed_but_not_addable(books: dict[str, Any]) -> None:
    usd = draft_invoice(books, currency="USD")
    items = billable_items(usd)
    assert items and not any(i.addable for i in items)
    assert items[0].problems[0][0] == "billable.currency_mismatch"
    with pytest.raises(BillingRefused) as refused:
        pull(usd, keys(books["t1"]))
    assert refused.value.code == "billable.currency_mismatch"


def test_expenses_with_mark_up(books: dict[str, Any]) -> None:
    from django.utils import timezone

    from numo9.purchases.models import ExpenseClaimLine
    from tests.expense_helpers import add_line, make_claim

    claim = make_claim(
        books["org"],
        books["alex"],
        status="approved",
        number="EXP-0001",
        submitted_at=timezone.now(),
    )
    lumber = add_line(
        claim,
        merchant="Home Depot",
        description="Lumber",
        amount=D("172.00"),
        project=books["reno"],
        billable=True,
        billable_customer=books["customers"]["ON"],
    )
    paint = add_line(
        claim,
        merchant="Benjamin Moore",
        amount=D("40.00"),
        project=books["reno"],
        billable=True,
        billable_customer=books["customers"]["ON"],
    )
    items = billable_items(books["invoice"], kinds=("expenses",))
    assert [i.key for i in items] == [
        f"claim_line:{lumber.public_id}",
        f"claim_line:{paint.public_id}",
    ]
    assert [i.cost for i in items] == [D("172.00"), D("40.00")]  # no tax code: all expense
    each = pull(books["invoice"], [i.key for i in items], markup_pct=D("10"), dry_run=True)
    assert lines_of(each) == [
        ("RENO-24 — Home Depot — Lumber (+10 %)", D("1"), D("189.20")),
        ("RENO-24 — Benjamin Moore (+10 %)", D("1"), D("44.00")),
    ]
    mixed = pull(
        books["invoice"],
        [*keys(books["t1"]), *(i.key for i in items)],
        grouping="summary",
        markup_pct=D("10"),
        dry_run=True,
    )
    assert lines_of(mixed) == [
        ("RENO-24 — time, 23 Nov 2026 (2:00 h)", D("2.0000"), D("100.0000")),
        ("RENO-24 — expenses (+10 %)", D("1"), D("233.20")),
    ]
    assert plan_total(mixed.lines) == D("433.20")
    with org_context(books["org"]):
        assert ExpenseClaimLine.objects.filter(billable=True).count() == 2
