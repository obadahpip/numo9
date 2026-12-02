"""J-03-T09 — unbilled WIP report (K-01 engine, ``unbilled-wip``). Data validation: every row is
the sum of its unbilled items and the total equals every unbilled item (the picker's own items:
approved billable time and flagged expenses on no invoice); billing an entry takes it out,
releasing it brings it back; group by project or customer; the currency, project, customer and
date parameters; the reports API and its permission."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from numo9.timesheets.billing import billable_items, pull
from numo9.timesheets.billing_sync import release_invoice
from numo9.timesheets.models import ReleaseReason
from tests.billable_helpers import MONDAY, approved_time, billing_books, draft_invoice
from tests.expense_helpers import add_line, make_claim

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def ctx() -> dict[str, Any]:
    """RENO-24 (ON customer): 2:00 + 0:20 at 100.00 and 3:00 at 120.00, a 172.00 claim expense;
    FIT-07 (BC customer): 1:30 at the person's rate (none: 0.00); a non-billable entry."""
    books = billing_books()
    books["t1"] = approved_time(books["alex"], books["reno"], 120, task=books["demolition"])
    books["t2"] = approved_time(books["alex"], books["reno"], 20, MONDAY + dt.timedelta(days=1))
    books["t3"] = approved_time(books["jo"], books["reno"], 180, task=books["cabinets"])
    books["fit_time"] = approved_time(books["jo"], books["fit"], 90)
    approved_time(books["jo"], books["reno"], 60, billable=False)
    claim = make_claim(
        books["org"],
        books["alex"],
        status="approved",
        number="EXP-0001",
        submitted_at=timezone.now(),
    )
    books["lumber"] = add_line(
        claim,
        merchant="Home Depot",
        amount=D("172.00"),
        project=books["reno"],
        billable=True,
        billable_customer=books["customers"]["ON"],
        date=MONDAY,
    )
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    return books


def run(ctx: dict[str, Any], **params: Any) -> Any:
    return registry.get("unbilled-wip").run(ctx["org"], params)


def items_total(ctx: dict[str, Any]) -> Decimal:
    """Σ of every unbilled item through the picker, for each customer."""
    total = D("0")
    for province in ("ON", "BC"):
        invoice = draft_invoice(ctx, province=province)
        total += sum((i.cost for i in billable_items(invoice)), D("0"))
        with org_context(ctx["org"]):
            invoice.soft_delete()
    return total


def test_totals_equal_the_unbilled_items(ctx: dict[str, Any]) -> None:
    result = run(ctx)
    rows = {row.label: row.values for row in result.rows}
    assert rows == {
        # 140 min at 100.00 = 233.33, 180 min at 120.00 = 360.00; claim 172.00
        "RENO-24 · Kitchen renovation": [D("5.33"), D("593.33"), D("172.00"), D("765.33")],
        "FIT-07 · Store fit-out": [D("1.50"), D("0.00"), D("0.00"), D("0.00")],
    }
    (total,) = result.totals
    assert total.values == [D("6.83"), D("593.33"), D("172.00"), D("765.33")]
    assert total.values[3] == items_total(ctx)  # totals = unbilled entries


def test_billing_takes_entries_out_and_releasing_brings_them_back(ctx: dict[str, Any]) -> None:
    invoice = draft_invoice(ctx)
    pull(invoice, [f"time:{ctx['t3'].public_id}", f"claim_line:{ctx['lumber'].public_id}"])
    (total,) = run(ctx).totals
    assert total.values == [D("3.83"), D("233.33"), D("0.00"), D("233.33")]
    assert total.values[3] == items_total(ctx)
    with org_context(ctx["org"]):
        from django.db import transaction

        with transaction.atomic():
            release_invoice(invoice, ReleaseReason.INVOICE_DELETED)
    assert run(ctx).totals[0].values[3] == D("765.33") == items_total(ctx)


def test_group_by_customer_and_parameters(ctx: dict[str, Any]) -> None:
    by_customer = run(ctx, group_by="customer")
    assert [(r.label, r.values[3]) for r in by_customer.rows] == [
        ("BC Customer Ltd", D("0.00")),
        ("ON Customer Ltd", D("765.33")),
    ]
    assert by_customer.totals[0].values == run(ctx).totals[0].values
    assert [r.label for r in run(ctx, project="reno-24").rows] == ["RENO-24 · Kitchen renovation"]
    assert [r.label for r in run(ctx, customer="bc cust").rows] == ["FIT-07 · Store fit-out"]
    assert run(ctx, date_to="2026-11-22").rows == []
    assert run(ctx, date_to=MONDAY.isoformat()).totals[0].values[0] == D("6.50")  # not 0:20 Tue
    usd = run(ctx, currency="usd")
    assert usd.rows == [] and usd.totals[0].values == [D("0.00")] * 4


def test_through_the_reports_api(ctx: dict[str, Any]) -> None:
    base = f"/api/v1/o/{ctx['org'].public_id}/reports"
    body = ctx["client"].get(f"{base}/unbilled-wip/run").json()
    assert [c["key"] for c in body["columns"]] == ["hours", "time", "expenses", "total"]
    assert body["totals"][0]["values"] == ["6.83", "593.33", "172.00", "765.33"]
    catalogue = ctx["client"].get(base).json()
    found = [r for c in catalogue["categories"] for r in c["reports"] if r["id"] == "unbilled-wip"]
    assert found and found[0]["feature"] == "accounting.project_time.read"
    employee = Client()
    employee.force_login(ctx["alex"])
    assert employee.get(f"{base}/unbilled-wip/run").status_code == 403
