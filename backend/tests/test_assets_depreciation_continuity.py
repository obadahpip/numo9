"""I-02-T10: the continuity report — cost and accumulated amortization rolled forward by asset
type and by asset; the closing columns equal the GL balances at the date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.continuity import continuity, continuity_json, default_from
from numo9.assets.from_bill import create_from_bill_line
from numo9.assets.reconciliation import reconcile
from numo9.assets.runs import post_run, rollback_run
from numo9.ledger.balances import balances
from numo9.tenancy.context import org_context

from .asset_helpers import account, asset_books, posted_asset_bill
from .depreciation_helpers import registered_asset

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 12, 2)


@pytest.fixture
def books() -> dict[str, Any]:
    found: dict[str, Any] = asset_books()
    return found


def bought(books: dict[str, Any], amount: str, day: dt.date, number: str) -> Any:
    bill = posted_asset_bill(books, [("1", amount)], date=day, number=number)
    with org_context(books["org"]):
        line = bill.lines.get()
    (asset,) = create_from_bill_line(line, books["owner"], register=True)
    return asset


def gl(org: Any, code: str, as_of: dt.date) -> Decimal:
    acc = account(org, code)
    with org_context(org):
        return balances("accounting", as_of=as_of, accounts=[acc.pk], organisation=org).get(
            acc.pk, D("0.00")
        )


def test_closing_columns_equal_the_gl_at_the_date(books: dict[str, Any]) -> None:
    org = books["org"]
    desk = bought(books, "12000.00", dt.date(2026, 3, 10), "INV-1")  # furniture: SL 120 months
    shelf = bought(books, "6000.00", dt.date(2026, 8, 5), "INV-2")
    post_run(org, dt.date(2026, 6, 30), today=TODAY)
    post_run(org, dt.date(2026, 9, 30), today=TODAY)
    post_run(org, dt.date(2026, 10, 31), today=TODAY)
    report = continuity(org, dt.date(2026, 7, 1), dt.date(2026, 10, 31))
    (furniture,) = report.rows
    assert furniture.name == "Furniture and fixtures"
    by_number = {a.number: a.roll for a in furniture.assets}
    desk_roll, shelf_roll = by_number[desk.number], by_number[shelf.number]
    # The desk: bought before July → opening cost; Mar…Jun charged before (4 × 100.00).
    assert (desk_roll.opening_cost, desk_roll.additions) == (D("12000.00"), D("0.00"))
    assert (desk_roll.opening_accum, desk_roll.charge) == (D("400.00"), D("400.00"))
    # The shelf: an addition of the period, Aug…Oct charged (3 × 50.00).
    assert (shelf_roll.opening_cost, shelf_roll.additions) == (D("0.00"), D("6000.00"))
    assert (shelf_roll.opening_accum, shelf_roll.charge) == (D("0.00"), D("150.00"))
    roll = furniture.roll
    assert roll.closing_cost == roll.opening_cost + roll.additions - roll.cost_disposals
    assert roll.closing_accum == roll.opening_accum + roll.charge - roll.accum_disposals
    assert roll.nbv == D("18000.00") - D("950.00")
    # Closing = GL at 31 Oct (1620 cost, 1621 accumulated, a credit balance).
    assert roll.closing_cost == gl(org, "1620", report.date_to) == D("18000.00")
    assert roll.closing_accum == -gl(org, "1621", report.date_to) == D("950.00")
    assert (furniture.cost_difference, furniture.accum_difference) == (D("0.00"), D("0.00"))
    assert report.ties
    body = continuity_json(report)
    assert body["totals"]["closing_accum"] == "950.00" and body["ties"] is True
    assert body["rows"][0]["count"] == 2 and len(body["rows"][0]["assets"]) == 2
    # The register ↔ GL reconciliation now counts the runs: balanced.
    assert reconcile(org, report.date_to).balanced


def test_rolled_back_runs_are_left_out_and_still_tie(books: dict[str, Any]) -> None:
    org = books["org"]
    bought(books, "12000.00", dt.date(2026, 3, 10), "INV-3")
    post_run(org, dt.date(2026, 9, 30), today=TODAY)
    october = post_run(org, dt.date(2026, 10, 31), today=TODAY).run
    rollback_run(october, reason="Re-run after correcting the life")
    report = continuity(org, dt.date(2026, 1, 1), dt.date(2026, 10, 31))
    assert report.total.charge == D("700.00")  # Mar…Sep
    assert report.total.closing_accum == -gl(org, "1621", report.date_to)
    assert report.ties


def test_untied_gl_shows_the_difference(books: dict[str, Any]) -> None:
    org = books["org"]
    registered_asset(org, purchase_date=dt.date(2026, 7, 1))  # never posted to the GL
    report = continuity(org, dt.date(2026, 1, 1), dt.date(2026, 11, 30))
    (row,) = report.rows
    assert row.cost_difference == D("10000.00") and not report.ties
    assert default_from(org, dt.date(2026, 11, 30)) == dt.date(2026, 1, 1)


# ---- I-02-T13: the K-01 report and its exports ---------------------------------------------------


def test_report_and_exports_show_the_screen_totals(books: dict[str, Any]) -> None:
    import io
    import re

    import pypdf
    from openpyxl import load_workbook
    from rest_framework.test import APIClient

    org = books["org"]
    bought(books, "12000.00", dt.date(2026, 3, 10), "INV-5")
    bought(books, "6000.00", dt.date(2026, 8, 5), "INV-6")
    post_run(org, dt.date(2026, 10, 31), today=TODAY)
    screen = continuity_json(continuity(org, dt.date(2026, 1, 1), dt.date(2026, 10, 31)))
    client = APIClient()
    client.force_authenticate(books["owner"])
    url = f"/api/v1/o/{org.public_id}/reports/fixed-asset-continuity"
    params = {"date_from": "2026-01-01", "date_to": "2026-10-31"}
    ran = client.get(f"{url}/run", params)
    assert ran.status_code == 200, ran.data
    body = ran.data
    totals = body["totals"][0]["values"]
    keys = [c["key"] for c in body["columns"]]
    assert dict(zip(keys, totals, strict=True)) == {k: screen["totals"][k] for k in keys}
    assert body["alerts"] == [] and body["header"]["period_label"]
    by_asset = client.get(f"{url}/run", {**params, "by": "asset"}).data
    assert len(by_asset["rows"]) == 2 and by_asset["totals"][0]["values"] == totals
    xlsx = client.get(f"{url}/export", {**params, "file": "xlsx"})
    assert xlsx.status_code == 200
    sheet = load_workbook(io.BytesIO(xlsx.content)).active
    rows = list(sheet.iter_rows(values_only=True))
    heading = next(i for i, r in enumerate(rows) if r[0] == "Furniture and fixtures")
    assert [D(str(v)).quantize(D("0.01")) for v in rows[heading][1:10]] == [
        D(v) for v in body["rows"][0]["values"]
    ]
    total = next(r for r in rows if r[0] == "Total")
    assert str(total[4]).startswith("=SUM(")  # closing cost: a formula over the rows
    pdf = client.get(f"{url}/export", {**params, "file": "pdf"})
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    text = "".join(page.extract_text() for page in pypdf.PdfReader(io.BytesIO(pdf.content)).pages)
    flat = re.sub(r"\s+", "", text)
    assert "Fixedassetcontinuity" in flat
    # The total row prints the screen's totals.
    assert screen["totals"]["closing_cost"] == "18000.00"
    assert screen["totals"]["closing_accum"] == "950.00"
    assert "Total$0.00$18,000.00$0.00$18,000.00$0.00$950.00$0.00$950.00$17,050.00" in flat


def test_report_warns_when_the_gl_differs(books: dict[str, Any]) -> None:
    from numo9.reports.engine import registry

    org = books["org"]
    registered_asset(org, purchase_date=dt.date(2026, 7, 1))
    result = registry.get("fixed_asset_continuity").run(
        org, {"date_from": "2026-01-01", "date_to": "2026-11-30"}
    )
    assert [a["code"] for a in result.alerts] == ["assets.continuity.gl_difference"]
