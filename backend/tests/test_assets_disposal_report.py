"""I-05-T11 — the disposal schedule in the K-01 engine (accounting book, tax book, side by side):
totals tie to the GL's disposal journals; PDF / XLSX through the engine's exports."""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.assets.disposal_report import tie_out
from numo9.assets.disposals import DisposalRequest, post_disposal, reverse_disposal
from numo9.reports.engine import registry

from .asset_helpers import default_type, org_with_chart, posted_journal
from .depreciation_helpers import registered_asset
from .purchase_helpers import member

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = dt.date(2026, 12, 31)
FROM, TO = dt.date(2026, 1, 1), dt.date(2026, 12, 31)


@pytest.fixture
def ctx() -> dict[str, Any]:
    """A loss sale of the desk, 40 % of the chairs scrapped, the van sold above cost (capital
    gain), and a reversed disposal of the shelf (left out)."""
    org = org_with_chart()
    desk = registered_asset(org)
    chairs = registered_asset(org, name="Chairs", cost=D("2400.00"), useful_life_months=24)
    van = registered_asset(
        org, default_type(org, "vehicles"), name="Van", cost=D("30000.00"), cca_class_no="10"
    )
    shelf = registered_asset(org, name="Shelf", cost=D("500.00"))
    posted_journal(
        org, [("1620", "12900.00", "0"), ("1640", "30000.00", "0"), ("1010", "0", "42900.00")]
    )
    post_disposal(
        org, desk, DisposalRequest(dt.date(2026, 11, 20), proceeds=D("8000.00")), today=TODAY
    )
    post_disposal(
        org,
        chairs,
        DisposalRequest(dt.date(2026, 10, 5), kind="scrap", cost_pct=D("40")),
        today=TODAY,
    )
    post_disposal(
        org, van, DisposalRequest(dt.date(2026, 12, 1), proceeds=D("33000.00")), today=TODAY
    )
    gone = post_disposal(org, shelf, DisposalRequest(dt.date(2026, 9, 1)), today=TODAY)
    reverse_disposal(gone, reason="Shelf still in the shop")
    client = APIClient()
    client.force_authenticate(member(org, "owner@maple.ca", "owner"))
    return {
        "org": org,
        "api": client,
        "report": f"/api/v1/o/{org.public_id}/reports/asset-disposals",
    }


def run(ctx: dict[str, Any], book: str) -> Any:
    report = registry.get("asset_disposals")
    return report.run(ctx["org"], {"date_from": FROM, "date_to": TO, "book": book})


def test_accounting_book_rows_totals_tie_to_the_gl(ctx: dict[str, Any]) -> None:
    result = run(ctx, "accounting")
    labels = [row.label for row in result.rows]
    assert len(labels) == 3  # the reversed shelf is left out
    assert labels[0].startswith("FA-0002 Chairs — 2026-10-05 · Scrap · Class 8")
    assert [c.key for c in result.columns] == [
        "proceeds",
        "cost",
        "written_off",
        "carrying",
        "gain",
    ]
    totals = result.totals[0].values
    rows = {row.label.split(" —")[0]: row.values for row in result.rows}
    assert rows["FA-0001 Reception desk and shelving"] == [
        D("8000.00"),
        D("10000.00"),
        D("595.24"),
        D("9404.76"),
        D("-1404.76"),
    ]
    assert totals == [sum((r[i] for r in rows.values()), D(0)) for i in range(5)]
    assert result.alerts == []  # every column ties to the disposal journals in the GL
    gl = tie_out(ctx["org"], FROM, TO, "accounting")
    assert [gl[key] for key in ("proceeds", "cost", "written_off", "carrying", "gain")] == totals


def test_tax_book_disposition_and_capital_gain_tie_to_the_gl(ctx: dict[str, Any]) -> None:
    result = run(ctx, "tax")
    assert [c.label for c in result.columns][3] == "Disposition (UCC reduction)"
    rows = {row.label.split(" —")[0]: row.values for row in result.rows}
    assert rows["FA-0003 Van"] == [  # sold above cost: disposition = cost, capital gain 3,000
        D("33000.00"),
        D("30000.00"),
        D("0.00"),
        D("30000.00"),
        D("3000.00"),
    ]
    assert rows["FA-0002 Chairs"] == [D("0.00"), D("960.00"), D("960.00"), D("0.00"), D("0.00")]
    assert result.alerts == []


def test_side_by_side_shows_the_book_tax_difference_per_disposal(ctx: dict[str, Any]) -> None:
    result = run(ctx, "side_by_side")
    assert len(result.columns) == 15
    van = next(row for row in result.rows if row.label.startswith("FA-0003 Van"))
    gain_accounting, gain_adjustment, gain_tax = van.values[12:15]
    assert gain_tax == D("3000.00")
    assert gain_adjustment == gain_tax - gain_accounting


def test_exports_through_the_engine(ctx: dict[str, Any]) -> None:
    import pypdf
    from openpyxl import load_workbook

    api, path = ctx["api"], ctx["report"]
    query = {"date_from": "2026-01-01", "date_to": "2026-12-31"}
    ran = api.get(f"{path}/run", query)
    assert ran.status_code == 200, ran.data
    total = ran.data["totals"][0]["values"]
    xlsx = api.get(f"{path}/export", {**query, "file": "xlsx"})
    assert xlsx.status_code == 200
    sheet = list(load_workbook(io.BytesIO(xlsx.content)).active.iter_rows(values_only=True))
    assert sum(1 for r in sheet if str(r[0]).startswith("FA-")) == 3
    assert str(next(r for r in sheet if r[0] == "Total")[5]).startswith("=SUM(")
    pdf = api.get(f"{path}/export", {**query, "file": "pdf"})
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    text = "".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf.content)).pages)
    assert "Asset disposals" in text
    assert total[0] == "41000.00"  # 8,000 + 0 + 33,000
    bad = api.get(f"{path}/run", {"date_from": "2026-12-31", "date_to": "2026-01-01"})
    assert bad.status_code == 400
