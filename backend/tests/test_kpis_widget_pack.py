"""H-13-T10 — K-05 widget "Management KPIs" (``management_kpis``) and the K-06 management-pack
section hook (``numo9.kpis.pack``).

Acceptance: the widget renders (in the library, answered by the dashboard API with the evaluation
service's figures; settings validated; gated 402 without Inventory) and the pack section is
available (``SECTIONS["kpis.inventory"]`` builds rows with units, compare, status and formula; a
gate instead of rows without the product)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.dashboard.data import widget_data
from numo9.dashboard.widgets import LIBRARY, BadSetting
from numo9.kpis.models import KpiDefinition, KpiThreshold
from numo9.kpis.pack import SECTIONS
from numo9.tenancy.context import org_context
from tests.entitlement_helpers import package, subscribe
from tests.kpi_helpers import kpi_books, map_cost

pytestmark = pytest.mark.django_db
END_OF_OCTOBER = dt.date(2026, 10, 31)
FIVE = ["dio", "gmroi", "gross_margin_pct", "inventory_turnover", "sell_through_pct"]


@pytest.fixture
def books() -> dict[str, Any]:
    books = kpi_books()
    map_cost(books, "fixed", account="premises")
    map_cost(books, "fixed", subtype="amortisation")
    map_cost(books, "variable", account="freight")
    return books


def test_widget_in_the_library_with_validated_settings() -> None:
    widget = LIBRARY["management_kpis"]
    assert widget.feature == "inventory.analytics.read"
    assert str(widget.name) == "Management KPIs"
    assert widget.clean_settings({}) == {"group": "inventory", "period": "mtd"}
    keys = ["kpi.inventory.dio", "kpi.inventory.gmroi"]
    assert widget.clean_settings({"period": "ytd", "kpis": keys})["kpis"] == keys
    for bad in (
        {"period": "week"},
        {"group": "payroll"},
        {"kpis": ["kpi.inventory.nope"]},
        {"kpis": [f"kpi.inventory.{k}" for k in FIVE]},
    ):
        with pytest.raises(BadSetting):
            widget.clean_settings(bad)


def test_widget_figures_month_to_date(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        KpiThreshold.objects.create(
            organisation=org,
            kpi=KpiDefinition.objects.get(key="kpi.inventory.stockout_rate_pct"),
            target=Decimal(5),
            alert=Decimal(10),
        )
    body = widget_data("management_kpis", org, books["owner"], {}, today=END_OF_OCTOBER)
    assert body["period"]["from"] == "2026-10-01" and body["period"]["to"] == "2026-10-31"
    assert body["compare"]["from"] == "2026-08-31" and body["compare"]["to"] == "2026-09-30"
    rows = [(k["key"].rsplit(".", 1)[1], k["value"], k["status"]) for k in body["kpis"]]
    assert rows == [  # in the group's order
        ("gross_margin_pct", "91.5", None),
        ("inventory_turnover", "2.03", None),
        ("dio", "15.2", None),
        ("stockout_rate_pct", "12.8", "alert"),
    ]
    assert body["href"].endswith("/reports/kpis?group=inventory&preset=this_month")
    chosen = widget_data(
        "management_kpis",
        org,
        books["owner"],
        {"kpis": ["kpi.inventory.break_even_units"]},
        today=END_OF_OCTOBER,
    )
    assert [(k["value"], k["default_formula"]) for k in chosen["kpis"]] == [("6", True)]


def test_dashboard_api_answers_and_gates(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/dashboard/widgets/management_kpis"
    answer = client.get(url)
    assert answer.status_code == 200 and answer.json()["widget"] == "management_kpis"
    assert len(answer.json()["kpis"]) == 4


def test_gated_without_inventory(books: dict[str, Any]) -> None:
    package("inventory", ["accounting", "inventory"], "Inventory plus")
    subscribe(books["org"], package("starter", ["accounting", "tax"], "Starter"))
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/dashboard/widgets/management_kpis"
    gated = client.get(url)
    assert gated.status_code == 402 and gated.json()["code"] == "dashboard.widget.gated"
    section = SECTIONS["kpis.inventory"].build(books["org"], dt.date(2026, 10, 1), END_OF_OCTOBER)
    assert section["available"] is False and section["gate"]["product"] == "inventory"
    assert section["rows"] == []


def test_management_pack_section_hook(books: dict[str, Any]) -> None:
    section = SECTIONS["kpis.inventory"]
    body = section.build(books["org"], dt.date(2026, 10, 1), END_OF_OCTOBER)
    assert (body["key"], body["available"]) == ("kpis.inventory", True)
    assert body["title"] == "Management KPIs — Inventory"
    assert body["columns"] == ["KPI", "Period", "Compare", "Change", "Status", "Formula"]
    rows = {r["key"].rsplit(".", 1)[1]: r for r in body["rows"]}
    assert len(rows) == 9
    margin = rows["gross_margin_pct"]
    assert (margin["section"], margin["value"], margin["compare"]) == (
        "Profitability",
        "91.5 %",
        "n/a",
    )
    assert margin["formula"] == "Numo9 default · version 1"
    assert rows["dio"]["value"] == "15.2 days" and rows["break_even_units"]["value"] == "6"
