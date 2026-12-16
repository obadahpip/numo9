"""H-09-T08 — API /api/v1/o/<org>/inventory/analytics/rankings (+ CSV / XLSX export of the
underlying rows), feature key ``inventory.analytics``.

Acceptance: 402 without the entitlement (the Inventory product); the export's rows sum to the
widget (per item and in total, CSV and XLSX). Also: the rankings body (period, comparison, as of,
totals, ABC, rows with movement and n/a margins), top / bottom and limit, filters by public id,
refusals (400 naming the field), the drill-down lines, the ABC settings (manage permission),
permissions, OpenAPI and the tenant sweep."""

from __future__ import annotations

import csv
import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.inventory.analytics_api import preset_period
from numo9.inventory.analytics_facts import rebuild
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.analytics_helpers import ranking_books

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
D = Decimal
NOV = {"from": "2026-11-01", "to": "2026-11-30"}


@pytest.fixture(scope="module")
def shared(django_db_setup: Any, django_db_blocker: Any) -> Any:
    """The ranking fixture, built once for the module and rolled back at the end."""
    from django.db import transaction

    with django_db_blocker.unblock():
        atomic = transaction.atomic()
        atomic.__enter__()
        try:
            books = ranking_books()
            rebuild(books["org"])
            yield books
        finally:
            transaction.set_rollback(True)
            atomic.__exit__(None, None, None)


@pytest.fixture
def ctx(shared: dict[str, Any]) -> dict[str, Any]:
    client = Client()
    client.force_login(shared["owner"])
    return {**shared, "client": client, "base": f"/api/v1/o/{shared['org'].public_id}/inventory"}


def get(ctx: dict[str, Any], url: str, client: Any = None, **params: Any) -> Any:
    return (client or ctx["client"]).get(f"{ctx['base']}/{url}", {**NOV, **params})


def ok(response: Any) -> Any:
    assert response.status_code == 200, response.content
    return response.json()


@pytest.mark.urls(__name__)
def test_rankings_body(ctx: dict[str, Any]) -> None:
    body = ok(get(ctx, "analytics/rankings"))
    assert body["metric"] == "revenue" and body["preset"] == "custom"
    assert body["period"] == {"from": "2026-11-01", "to": "2026-11-30"}
    assert body["previous"] == {"from": "2026-10-02", "to": "2026-10-31"}
    assert body["as_of"] is not None
    assert body["totals"] == {"items": 5, "qty": "43", "revenue": "1040.00", "cogs": "201.00"}
    got = [
        (r["item"]["code"], r["rank"], r["movement"], r["value"], r["abc"]) for r in body["rows"]
    ]
    assert got == [
        ("CH-100", 1, 1, "500.00", "A"),
        ("INST", 2, 2, "200.00", "A"),
        ("TB-200", 3, 0, "150.00", "A"),
        ("PT-500", 4, None, "100.00", "B"),
        ("LMP-30", 5, -4, "90.00", "B"),
    ]  # fmt: skip
    install = body["rows"][1]
    assert install["margin"] is None and install["margin_pct"] is None and install["cogs"] is None
    chair = body["rows"][0]
    assert (chair["cogs"], chair["margin"], chair["margin_pct"]) == ("125.00", "375.00", "75.0")
    assert chair["item"]["id"] == str(ctx["chair"].public_id)
    assert body["abc"]["thresholds"] == {"a": "80.00", "b": "15.00", "c": "5.00"}
    assert body["abc"]["summary"]["A"] == {"items": 3, "revenue": "850.00", "share": "81.7"}


@pytest.mark.urls(__name__)
def test_metric_direction_limit_and_filters(ctx: dict[str, Any]) -> None:
    margin = ok(get(ctx, "analytics/rankings", metric="margin"))
    assert [r["item"]["code"] for r in margin["rows"]] == ["CH-100", "TB-200", "LMP-30"]
    bottom = ok(get(ctx, "analytics/rankings", direction="bottom", limit=2))
    assert [(r["item"]["code"], r["rank"]) for r in bottom["rows"]] == [
        ("LMP-30", 5),
        ("PT-500", 4),
    ]
    bc = ok(get(ctx, "analytics/rankings", customer=str(ctx["customers"]["BC"].public_id)))
    assert [r["item"]["code"] for r in bc["rows"]] == ["CH-100", "PT-500", "LMP-30"]
    furniture = ok(get(ctx, "analytics/rankings", category=str(ctx["furniture"].public_id)))
    assert [r["item"]["code"] for r in furniture["rows"]] == ["CH-100", "TB-200"]
    services = ok(get(ctx, "analytics/rankings", item_type="service"))
    assert [r["item"]["code"] for r in services["rows"]] == ["INST"]


@pytest.mark.urls(__name__)
@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"metric": "profit"}, "metric"),
        ({"from": "2026-12-01"}, "to"),  # ends before it starts
        ({"from": "nope"}, "from"),
        ({"limit": "0"}, "limit"),
        ({"limit": "51"}, "limit"),
        ({"direction": "middle"}, "direction"),
        ({"item_type": "gift"}, "item_type"),
        ({"customer": "00000000-0000-0000-0000-000000000000"}, "customer"),
        ({"category": "not-a-uuid"}, "category"),
    ],
)
def test_refusals_name_the_field(ctx: dict[str, Any], params: dict[str, str], field: str) -> None:
    response = get(ctx, "analytics/rankings", **params)
    assert response.status_code == 400 and response.json()["field"] == field


@pytest.mark.urls(__name__)
def test_preset_period(ctx: dict[str, Any]) -> None:
    org, day = ctx["org"], dt.date(2026, 11, 18)
    assert preset_period(org, "this_month", day) == (dt.date(2026, 11, 1), day)
    assert preset_period(org, "last_month", day) == (dt.date(2026, 10, 1), dt.date(2026, 10, 31))
    assert preset_period(org, "this_quarter", day) == (dt.date(2026, 10, 1), day)
    assert preset_period(org, "last_quarter", day) == (dt.date(2026, 7, 1), dt.date(2026, 9, 30))
    assert preset_period(org, "last_12_months", day) == (dt.date(2025, 12, 1), day)
    assert preset_period(org, "last_90_days", day) == (dt.date(2026, 8, 21), day)
    assert preset_period(org, "ytd", day)[1] == day
    response = ctx["client"].get(f"{ctx['base']}/analytics/rankings", {"preset": "this_month"})
    assert response.status_code == 200 and response.json()["preset"] == "this_month"


def _csv_rows(content: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))


@pytest.mark.urls(__name__)
@pytest.mark.data_validation
def test_export_rows_sum_to_the_widget(ctx: dict[str, Any]) -> None:
    widget = ok(get(ctx, "analytics/rankings", limit=3))
    shown = {r["item"]["code"]: D(r["revenue"]) for r in widget["rows"]}
    response = get(ctx, "analytics/rankings/export", limit=3, type="csv")
    assert response.status_code == 200 and response["Content-Type"].startswith("text/csv")
    assert (
        'filename="best-sellers-revenue-2026-11-01-2026-11-30.csv"'
        in response["Content-Disposition"]
    )
    exported: dict[str, Decimal] = {}
    quantities: dict[str, Decimal] = {}
    for row in _csv_rows(response.content):
        exported[row["Item code"]] = exported.get(row["Item code"], D(0)) + D(row["Revenue"])
        quantities[row["Item code"]] = quantities.get(row["Item code"], D(0)) + D(row["Quantity"])
    assert exported == shown  # per item, so in total too
    assert sum(exported.values()) == D("850.00")
    assert quantities["TB-200"] == D("1")  # 2 sold − 1 credited: the credit-note row is exported
    xlsx = get(ctx, "analytics/rankings/export", limit=3, type="xlsx")
    from openpyxl import load_workbook

    sheet = load_workbook(io.BytesIO(xlsx.content)).worksheets[0]
    values = list(sheet.iter_rows(min_row=2, values_only=True))
    assert round(sum(D(str(v[8])) for v in values), 2) == D("850.00")
    assert get(ctx, "analytics/rankings/export", type="pdf").status_code == 400


@pytest.mark.urls(__name__)
def test_lines_behind_one_figure(ctx: dict[str, Any]) -> None:
    body = ok(get(ctx, "analytics/rankings/lines", item=str(ctx["table"].public_id)))
    assert body["totals"] == {"qty": "1", "revenue": "150.00"} and body["count"] == 2
    kinds = [(x["kind"], x["revenue"], x["cogs"]) for x in body["lines"]]
    assert kinds == [("invoice", "300.00", "80.00"), ("credit_note", "-150.00", "-40.00")]
    assert body["lines"][0]["href"].endswith(f"/sales/invoices/{ctx['nov_on'].public_id}")
    install = ok(get(ctx, "analytics/rankings/lines", item=str(ctx["install"].public_id)))
    assert install["lines"][0]["margin"] is None  # n/a
    assert get(ctx, "analytics/rankings/lines").status_code == 400


@pytest.mark.urls(__name__)
def test_abc_settings_and_permissions(ctx: dict[str, Any]) -> None:
    url = f"{ctx['base']}/analytics/settings"
    abc = ("abc_a", "abc_b", "abc_c")  # H-10 adds the movement thresholds to the same body
    assert {k: v for k, v in ok(ctx["client"].get(url)).items() if k in abc} == {
        "abc_a": "80.00", "abc_b": "15.00", "abc_c": "5.00"}  # fmt: skip
    bad = ctx["client"].put(url, {"abc_a": "90", "abc_b": "10"}, content_type="application/json")
    assert bad.status_code == 400 and bad.json()["code"] == "inventory.analytics.abc_thresholds"
    clerk = User.objects.create_user("clerk@maple.ca", name="Pat Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="sales")
    browser = Client()
    browser.force_login(clerk)
    assert browser.get(url).status_code == 200  # sales reads inventory analytics
    change = {"abc_a": "70", "abc_b": "20"}
    assert browser.put(url, change, content_type="application/json").status_code == 403
    done = ctx["client"].put(url, change, content_type="application/json")
    assert {k: v for k, v in ok(done).items() if k in abc} == {
        "abc_a": "70.00", "abc_b": "20.00", "abc_c": "10.00"}  # fmt: skip
    body = ok(get(ctx, "analytics/rankings"))
    assert [r["abc"] for r in body["rows"]] == ["A", "A", "A", "B", "C"]  # 67.3 % before table
    payroll = User.objects.create_user("payroll@maple.ca", name="Lee Payroll")
    OrganisationMember.objects.create(organisation=ctx["org"], user=payroll, role="payroll")
    browser.force_login(payroll)
    assert get(ctx, "analytics/rankings", client=browser).status_code == 403


@pytest.mark.urls(__name__)
def test_without_inventory_the_402_names_inventory(ctx: dict[str, Any]) -> None:
    from rest_framework.test import APIClient

    from tests.entitlement_helpers import package, subscribe

    api = APIClient()
    api.force_authenticate(ctx["owner"])
    subscribe(ctx["org"], package("accounting_only", ["accounting"], "Accounting only"))
    for url in ("rankings", "rankings/export", "rankings/lines", "settings", "freshness"):
        response = api.get(f"{ctx['base']}/analytics/{url}", NOV)
        assert response.status_code == 402, url
        assert response.data["product"] == "inventory"
    assert api.post(f"{ctx['base']}/analytics/refresh").status_code == 402


@pytest.mark.urls(__name__)
def test_another_organisations_analytics_are_a_404(ctx: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    response = ctx["client"].get(f"/api/v1/o/{other.public_id}/inventory/analytics/rankings")
    assert response.status_code == 404


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    from numo9.tenancy.sweep import run_sweep

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    routes = (
        "analytics/rankings", "analytics/rankings/export", "analytics/rankings/lines",
        "analytics/settings", "analytics/freshness", "analytics/refresh",
        "items/{public_id}/analytics",
    )  # fmt: skip
    for route in routes:
        assert f"/api/v1/o/{{org}}/inventory/{route}" in paths, route
    results = run_sweep(urlconf=__name__)
    mine = [
        r
        for r in results
        if "analytics" in r.route
        and "analytics/movement" not in r.route  # H-10's routes
        and "analytics/margins" not in r.route  # H-12's margins (test_inventory_pricing_api)
    ]
    assert len(mine) == len(routes)
    assert [(r.route, r.problems) for r in mine if r.problems] == []


@pytest.mark.urls(__name__)
def test_rankings_trend_for_the_mobile_sparkline(ctx: dict[str, Any]) -> None:
    """Y-02-T40: ``trend=1`` adds 12 monthly points per row ending with the period's month; the
    period's month (a whole month, no filter) equals the row's own figures."""
    plain = ok(get(ctx, "analytics/rankings"))
    assert all("trend" not in row for row in plain["rows"])
    body = ok(get(ctx, "analytics/rankings", trend="1"))
    assert [r["item"]["code"] for r in body["rows"]] == [r["item"]["code"] for r in plain["rows"]]
    for row in body["rows"]:
        trend = row["trend"]
        assert [p["month"] for p in trend][-1] == "2026-11" and len(trend) == 12
        assert trend[0]["month"] == "2025-12"
        assert trend[-1]["revenue"] == row["revenue"]
        assert trend[-1]["qty"] == row["qty"]
        if row["margin"] is not None and trend[-1]["margin"] is not None:
            assert trend[-1]["margin"] == row["margin"]
    assert any(p["margin"] is not None for r in body["rows"] for p in r["trend"])
