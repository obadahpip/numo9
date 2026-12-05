"""H-10-T07 — API /api/v1/o/<org>/inventory/analytics/movement with CSV / XLSX export, the
write-down and markdown actions, and the movement thresholds in the analytics settings.

Acceptance: OpenAPI paths; tenant sweep clean; 402 without the Inventory product. Also: the body
(period, snapshot, thresholds, counts per class, rows with every figure and the class), filters,
sorting and paging, refusals naming the field, the export of every matching row, write-down drafts
(201, not posted), the markdown action (a draft price scenario since H-12-T09), settings with
the manage permission."""

from __future__ import annotations

import csv
import io
import uuid
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.inventory.analytics_models import AnalyticsSettings
from numo9.inventory.models import StockAdjustment, StockDocumentStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.movement_helpers import class_books

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
WINDOW = {"as_at": "2026-10-31", "window": "30"}


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = class_books()
    client = Client()
    client.force_login(books["owner"])
    return {**books, "client": client, "base": f"/api/v1/o/{books['org'].public_id}/inventory"}


def get(
    ctx: dict[str, Any], url: str = "analytics/movement", client: Any = None, **params: Any
) -> Any:
    return (client or ctx["client"]).get(f"{ctx['base']}/{url}", {**WINDOW, **params})


def post(ctx: dict[str, Any], url: str, body: dict[str, Any], client: Any = None) -> Any:
    return (client or ctx["client"]).post(
        f"{ctx['base']}/analytics/movement/{url}", body, content_type="application/json"
    )


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.content
    return response.json()


def member(ctx: dict[str, Any], email: str, role: str) -> Client:
    user = User.objects.create_user(email, name=role.title())
    OrganisationMember.objects.create(organisation=ctx["org"], user=user, role=role)
    browser = Client()
    browser.force_login(user)
    return browser


def _codes(body: dict[str, Any]) -> list[tuple[str, str]]:
    return [(r["item"]["code"], r["location"]["code"]) for r in body["rows"]]


@pytest.mark.urls(__name__)
def test_movement_body(ctx: dict[str, Any]) -> None:
    body = ok(get(ctx))
    assert body["period"] == {"from": "2026-10-02", "to": "2026-10-31"}
    assert (body["window"], body["exclude_stockouts"], body["as_at"]) == (30, False, "2026-10-31")
    assert body["thresholds"] == {"dead_days": 180, "slow_cover_days": 180, "fast_cover_days": 30}
    assert body["counts"] == {
        "fast": 3, "normal": 1, "slow": 1, "dead": 1, "all": 6, "insufficient_history": 2,
    }  # fmt: skip
    assert body["snapshot"]["last_date"] == "2026-10-31"
    assert body["markdown_available"] is True  # price scenarios exist (H-12-T09)
    # Cover, longest first: no recent sales (∞) first, ties by item code.
    assert _codes(body) == [("RUG-8", "MAIN"), ("TB-200", "MAIN"), ("DSK-2", "MAIN"),
                            ("CH-100", "MAIN"), ("LMP-30", "MTL"), ("TB-200", "MTL")]  # fmt: skip
    chair = body["rows"][3]
    assert {k: chair[k] for k in ("on_hand", "velocity", "sigma", "cover_days", "sell_through",
                                  "turnover", "dio", "class", "reason", "last_sale")} == {
        "on_hand": "10", "velocity": "0.4000", "sigma": "1.1626", "cover_days": "25.0",
        "sell_through": "52.2", "turnover": "2.67", "dio": "11.3", "class": "fast",
        "reason": "fast.cover", "last_sale": "2026-10-22",
    }  # fmt: skip
    rug = body["rows"][0]
    assert (rug["cover_days"], rug["class"], rug["idle_days"]) == (None, "dead", 213)
    owed = body["rows"][5]
    assert (owed["back_order"], owed["insufficient_history"]) == (True, True)


@pytest.mark.urls(__name__)
def test_filters_sorting_and_paging(ctx: dict[str, Any]) -> None:
    dead = ok(get(ctx, **{"class": "dead"}))
    assert _codes(dead) == [("RUG-8", "MAIN")] and dead["counts"]["all"] == 6
    assert _codes(ok(get(ctx, q="oak", sort="item", direction="asc"))) == [
        ("CH-100", "MAIN"), ("TB-200", "MAIN"), ("TB-200", "MTL")]  # fmt: skip
    store = ok(get(ctx, location=str(ctx["store"].public_id)))
    assert {code for code, _ in _codes(store)} == {"LMP-30", "TB-200"}
    assert ok(get(ctx, insufficient="true"))["total"] == 2
    by_velocity = ok(get(ctx, sort="velocity", direction="asc"))
    assert [r["velocity"] for r in by_velocity["rows"]] == sorted(
        (r["velocity"] for r in by_velocity["rows"]), key=float
    )
    page = ok(get(ctx, limit="2", offset="2"))
    assert (page["total"], len(page["rows"]), _codes(page)[0]) == (6, 2, ("DSK-2", "MAIN"))
    excluded = ok(get(ctx, exclude_stockouts="true"))
    chair = next(r for r in excluded["rows"] if r["item"]["code"] == "CH-100")
    assert (chair["velocity"], chair["days"], chair["stockout_days"]) == ("0.4800", 25, 5)


@pytest.mark.urls(__name__)
@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"window": "45"}, "window"),
        ({"as_at": "2099-01-01"}, "as_at"),
        ({"as_at": "31/10/2026"}, "as_at"),
        ({"class": "zombie"}, "class"),
        ({"sort": "colour"}, "sort"),
        ({"direction": "up"}, "direction"),
        ({"location": str(uuid.uuid4())}, "location"),
        ({"exclude_stockouts": "maybe"}, "exclude_stockouts"),
        ({"limit": "0"}, "limit"),
    ],
)
def test_refusals_name_the_field(ctx: dict[str, Any], params: dict[str, str], field: str) -> None:
    response = get(ctx, **params)
    assert response.status_code == 400 and response.json()["field"] == field


@pytest.mark.urls(__name__)
def test_export_has_every_matching_row(ctx: dict[str, Any]) -> None:
    from openpyxl import load_workbook

    response = get(ctx, "analytics/movement/export", type="csv", limit="1")
    assert response.status_code == 200
    assert 'filename="movement-30d-2026-10-31.csv"' in response["Content-Disposition"]
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert rows[0][:3] == ["Item code", "Item", "Location"] and len(rows) == 7  # no paging
    rug = rows[1]
    assert (rug[0], rug[8], rug[14], rug[15]) == ("RUG-8", "No recent sales", "Dead", "No")
    book = load_workbook(io.BytesIO(get(ctx, "analytics/movement/export", type="xlsx").content))
    assert book.active.max_row == 7
    assert get(ctx, "analytics/movement/export", type="pdf").status_code == 400


@pytest.mark.urls(__name__)
def test_write_down_drafts_and_the_markdown_seam(ctx: dict[str, Any]) -> None:
    items = [
        {"item": str(ctx["rug"].public_id), "location": str(ctx["main"].public_id)},
        {"item": str(ctx["lamp"].public_id), "location": str(ctx["store"].public_id), "qty": "2"},
    ]
    body = ok(post(ctx, "write-downs", {"items": items, "date": "2026-11-02"}), 201)
    assert [(d["location"]["code"], d["estimated_value"], d["status"]) for d in body["drafts"]] == [
        ("MAIN", "45.00", "draft"), ("MTL", "10.00", "draft")]  # fmt: skip
    assert body["drafts"][0]["href"].endswith(f"/inventory/adjustments/{body['drafts'][0]['id']}")
    with org_context(ctx["org"]):
        assert set(StockAdjustment.objects.values_list("status", flat=True)) == {
            StockDocumentStatus.DRAFT
        }
    refused = post(ctx, "write-downs", {"items": [{**items[1], "qty": "99"}]})
    assert refused.status_code == 400 and refused.json()["field"] == "qty"
    unknown = post(ctx, "write-downs", {"items": [{**items[0], "item": str(uuid.uuid4())}]})
    assert unknown.status_code == 400 and unknown.json()["field"] == "items"
    payroll = member(ctx, "payroll@maple.ca", "payroll")
    assert post(ctx, "write-downs", {"items": items}, client=payroll).status_code == 403
    # H-12-T09: the action opens a draft price scenario holding the items.
    markdown = ok(post(ctx, "markdown", {"items": items}), 201)
    assert markdown["lines"] == 2
    assert markdown["href"].endswith(f"/inventory/pricing/scenarios/{markdown['id']}")


@pytest.mark.urls(__name__)
def test_settings_carry_the_movement_thresholds(ctx: dict[str, Any]) -> None:
    url = f"{ctx['base']}/analytics/settings"
    body = ok(ctx["client"].get(url))
    assert body.pop("id") is None  # no settings row until the first change
    assert body == {
        "abc_a": "80.00", "abc_b": "15.00", "abc_c": "5.00", "dead_days": 180,
        "slow_cover_days": 180, "fast_cover_days": 30, "window": 90, "exclude_stockouts": False,
    }  # fmt: skip
    change = {"dead_days": 60, "slow_cover_days": 60, "fast_cover_days": 20, "window": 30,
              "exclude_stockouts": True}  # fmt: skip
    sales = member(ctx, "clerk@maple.ca", "sales")
    assert sales.put(url, change, content_type="application/json").status_code == 403
    done = ok(ctx["client"].put(url, change, content_type="application/json"))
    assert {k: done[k] for k in change} == change and done["abc_a"] == "80.00"
    with org_context(ctx["org"]):
        saved = AnalyticsSettings.objects.get()
    assert done["id"] == str(saved.public_id)  # the record whose audit history the card opens
    defaults = ok(get(ctx, as_at="2026-10-31", window=""))
    assert (defaults["window"], defaults["exclude_stockouts"]) == (30, True)
    assert defaults["counts"]["dead"] == 2  # the table at Main, 60 days without a sale
    bad = ctx["client"].put(url, {"fast_cover_days": 90}, content_type="application/json")
    assert bad.status_code == 400 and bad.json()["field"] == "fast_cover_days"
    half = ctx["client"].put(url, {"abc_a": "70"}, content_type="application/json")
    assert half.status_code == 400 and half.json()["field"] == "abc_b"


@pytest.mark.urls(__name__)
def test_without_inventory_the_402_names_inventory(ctx: dict[str, Any]) -> None:
    from rest_framework.test import APIClient

    from tests.entitlement_helpers import package, subscribe

    api = APIClient()
    api.force_authenticate(ctx["owner"])
    subscribe(ctx["org"], package("accounting_only", ["accounting"], "Accounting only"))
    for url in ("movement", "movement/export"):
        response = api.get(f"{ctx['base']}/analytics/{url}", WINDOW)
        assert response.status_code == 402, url
        assert response.data["product"] == "inventory"
    for url in ("movement/write-downs", "movement/markdown"):
        response = api.post(f"{ctx['base']}/analytics/{url}", {"items": []}, format="json")
        assert response.status_code == 402, url


@pytest.mark.urls(__name__)
def test_another_organisations_movement_is_a_404(ctx: dict[str, Any]) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    response = ctx["client"].get(f"/api/v1/o/{other.public_id}/inventory/analytics/movement")
    assert response.status_code == 404


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    from numo9.tenancy.sweep import run_sweep

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    routes = (
        "analytics/movement", "analytics/movement/export", "analytics/movement/write-downs",
        "analytics/movement/markdown",
    )  # fmt: skip
    for route in routes:
        assert f"/api/v1/o/{{org}}/inventory/{route}" in paths, route
    results = run_sweep(urlconf=__name__)
    mine = [r for r in results if "analytics/movement" in r.route]
    assert len(mine) == len(routes)
    assert [(r.route, r.problems) for r in mine if r.problems] == []
