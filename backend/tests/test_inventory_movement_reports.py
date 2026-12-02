"""H-07-T07 — stock movement summary and detail report definitions (K-01).

Acceptance: totals = Σ movements. On the H-04 tie-out fixture (all on 15 Jun 2026: receipts of 40
chairs @ 57.95 and 6 tables @ 310, 2 chairs damaged, 2 tables transferred Main → Montréal, an
adjustment of 1 table at Montréal reversed): the summary's columns per item and location, closing
= opening + the period's columns, totals = Σ movement quantities and values; a later period opens
with the closing; the detail lists every movement with an item section and total, its grand total
= Σ movements; dates reversed are refused; the API runs both."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum
from django.test import Client

from numo9.inventory.fixtures import load_fixture
from numo9.inventory.models import StockMovement
from numo9.reports.engine import ReportError, registry
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember

pytestmark = pytest.mark.django_db
D = Decimal
JUNE = {"date_from": dt.date(2026, 6, 1), "date_to": dt.date(2026, 6, 30)}


@pytest.fixture
def org() -> Any:
    return load_fixture()


def summary(org: Any, **params: Any) -> Any:
    return registry.get("stock_movement_summary").run(org, {**JUNE, **params})


def by_label(result: Any) -> dict[str, list[Any]]:
    return {row.label: row.values for row in result.rows}


def test_summary_columns_and_totals_equal_movements(org: Any) -> None:
    result = summary(org)
    rows = by_label(result)
    # opening, receipts, issues, adjustments, transfers, assemblies, closing, closing value
    assert rows["CH-100 · Oak dining chair"] == [0, 40, 0, -2, 0, 0, 38, D("2202.10")]
    assert rows["TB-200 · Maple table"] == [0, 6, 0, 0, 0, 0, 6, D("1860.00")]
    for values in rows.values():
        assert values[6] == sum(values[:6])
    with org_context(org):
        moved = StockMovement.objects.aggregate(q=Sum("base_qty"), v=Sum("total_cost"))
    (total,) = result.totals
    assert total.values[6] == moved["q"] == D(44) and total.values[7] == moved["v"]
    by_location = by_label(summary(org, group_by="location"))
    assert by_location["MAIN · Main"][4] == -2 and by_location["MTL · Montréal Store"][4] == 2
    assert by_location["MTL · Montréal Store"][3] == 0  # the reversed adjustment nets to 0


def test_later_period_opens_with_the_closing(org: Any) -> None:
    july = summary(org, date_from=dt.date(2026, 7, 1), date_to=dt.date(2026, 7, 31))
    assert by_label(july)["CH-100 · Oak dining chair"] == [38, 0, 0, 0, 0, 0, 38, D("2202.10")]
    with pytest.raises(ReportError):
        summary(org, date_from=dt.date(2026, 7, 1), date_to=dt.date(2026, 6, 1))


def test_detail_lists_every_movement_with_totals(org: Any) -> None:
    result = registry.get("stock_movement_detail").run(org, JUNE)
    with org_context(org):
        count = StockMovement.objects.count()
        value = StockMovement.objects.aggregate(v=Sum("total_cost"))["v"]
    movement_rows = [r for r in result.rows if r.kind == "row"]
    assert len(movement_rows) == count
    sections = [r.label for r in result.rows if r.kind == "section"]
    assert sections == ["CH-100 · Oak dining chair", "TB-200 · Maple table"]
    chair_total = next(r for r in result.rows if r.label == "Total CH-100")
    assert chair_total.values == [D(38), None, D("2202.10")]
    first = movement_rows[0]
    assert first.label.startswith("2026-06-15 · Receipt · MAIN")
    assert first.values == [D(40), D("57.95"), D("2318.00")]
    assert result.totals[0].values == [D(44), None, value]
    only_tables = registry.get("stock_movement_detail").run(org, {**JUNE, "item": "tb-200"})
    assert {r.label for r in only_tables.rows if r.kind == "section"} == {"TB-200 · Maple table"}


def test_api_runs_both(org: Any) -> None:
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    client = Client()
    client.force_login(owner)
    base = f"/api/v1/o/{org.public_id}/reports"
    june = {"date_from": "2026-06-01", "date_to": "2026-06-30"}
    body = client.get(f"{base}/stock-movement-summary/run", june).json()
    assert body["totals"][0]["values"][6] == "44.00"
    assert body["header"]["period_label"].startswith("1 Jun 2026")
    detail = client.get(f"{base}/stock-movement-detail/run", {**june, "preset": "custom"})
    assert detail.status_code == 200 and detail.json()["totals"][0]["values"][0] == "44.00"
