"""H-06-T10 — batch / serial APIs: batches (list, filters, detail, trace), FEFO suggestion,
serials (list, filters, detail, trace), batch settings, line tracking, stock document lines with
tracking; RBAC, OpenAPI, tenant sweep."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.inventory.models import LineTracking
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.tracking_helpers import batches, record, serials, tracking_books

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = tracking_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["inv"] = f"/api/v1/o/{books['org'].public_id}/inventory"
    today = dt.date.today()
    soon, later = today + dt.timedelta(days=10), today + dt.timedelta(days=200)
    past = today - dt.timedelta(days=2)
    record(
        books,
        "stain",
        "96",
        batches(
            ("L-2402", "70", None, later.isoformat()),
            ("L-2311", "20", None, soon.isoformat()),
            ("L-2310", "6", None, past.isoformat()),
        ),
        day=today - dt.timedelta(days=30),
    )
    record(books, "saw", "3", serials("SN-001", "SN-002", "SN-003"), day=today)
    record(books, "saw", "-1", serials("SN-002"), day=today)
    return books


def call(ctx: dict[str, Any], method: str, url: str, data: Any = None, client: Any = None) -> Any:
    target = f"{ctx['inv']}/{url}"
    if method in ("get", "delete"):
        return getattr(client or ctx["client"], method)(target, data or {})
    return getattr(client or ctx["client"], method)(
        target, data or {}, content_type="application/json"
    )


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json() if response.content else None


def test_batches_list_filters_and_detail(ctx: dict[str, Any]) -> None:
    stain = str(ctx["stain"].public_id)
    body = ok(call(ctx, "get", "batches", {"item": stain}))
    assert body["count"] == 3
    rows = {r["number"]: r for r in body["results"]}
    assert rows["L-2311"]["expiry_state"] == "soon" and rows["L-2310"]["expiry_state"] == "expired"
    assert rows["L-2402"]["on_hand"] == "70"
    assert [(lv["location"]["code"], lv["qty"]) for lv in rows["L-2402"]["levels"]] == [
        ("MAIN", "70")
    ]
    assert rows["L-2402"]["item"]["tracking_mode"] == "batch"
    expired = ok(call(ctx, "get", "batches", {"state": "expired"}))
    assert [r["number"] for r in expired["results"]] == ["L-2310"]
    assert [r["number"] for r in ok(call(ctx, "get", "batches", {"q": "2402"}))["results"]] == [
        "L-2402"
    ]
    store = ok(call(ctx, "get", "batches", {"location": str(ctx["store"].public_id)}))
    assert store["count"] == 0
    one = ok(call(ctx, "get", f"batches/{rows['L-2311']['id']}"))
    assert one["number"] == "L-2311"
    trace = ok(call(ctx, "get", f"batches/{rows['L-2311']['id']}/trace"))
    assert (trace["kind"], trace["received"]) == ("batch", "20")
    assert trace["backward"][0]["type"] == "receipt"
    assert call(ctx, "get", "batches", {"item": "nope"}).status_code == 400


def test_fefo_suggestion(ctx: dict[str, Any]) -> None:
    body = ok(
        call(
            ctx,
            "get",
            "batches/suggest",
            {
                "item": str(ctx["stain"].public_id),
                "location": str(ctx["main"].public_id),
                "qty": "30",
            },
        )
    )
    assert [(r["batch"]["number"], r["take"]) for r in body["rows"]] == [
        ("L-2311", "20"),
        ("L-2402", "10"),
    ]
    assert [r["batch"]["number"] for r in body["expired"]] == ["L-2310"]
    assert body["shortfall"] == "0" and body["expired_policy"] == "warn"
    bad = call(
        ctx,
        "get",
        "batches/suggest",
        {"item": str(ctx["stain"].public_id), "location": str(ctx["main"].public_id), "qty": "0"},
    )
    assert bad.status_code == 400


def test_serials_list_filters_detail_trace(ctx: dict[str, Any]) -> None:
    saw = str(ctx["saw"].public_id)
    body = ok(call(ctx, "get", "serials", {"item": saw}))
    assert [(r["number"], r["status"]) for r in body["results"]] == [
        ("SN-001", "in_stock"),
        ("SN-002", "issued"),
        ("SN-003", "in_stock"),
    ]
    in_stock = ok(
        call(
            ctx,
            "get",
            "serials",
            {"item": saw, "status": "in_stock", "location": str(ctx["main"].public_id)},
        )
    )
    assert [r["number"] for r in in_stock["results"]] == ["SN-001", "SN-003"]
    assert call(ctx, "get", "serials", {"status": "lost"}).status_code == 400
    sold = next(r for r in body["results"] if r["number"] == "SN-002")
    assert sold["location"] is None and sold["last_movement"]["type"] == "issue"
    trace = ok(call(ctx, "get", f"serials/{sold['id']}/trace"))
    assert [r["type"] for r in trace["chain"]] == ["receipt", "issue"]
    assert ok(call(ctx, "get", f"serials/{sold['id']}"))["status"] == "issued"


def test_tracking_settings_and_permissions(ctx: dict[str, Any]) -> None:
    assert ok(call(ctx, "get", "tracking-settings")) == {
        "expired_policy": "warn",
        "expiry_alert_days": 30,
        "soon_days": 30,
    }
    body = ok(
        call(ctx, "put", "tracking-settings", {"expired_policy": "block", "expiry_alert_days": 45})
    )
    assert (body["expired_policy"], body["expiry_alert_days"]) == ("block", 45)
    assert call(ctx, "put", "tracking-settings", {"expiry_alert_days": 400}).status_code == 400
    seller = User.objects.create_user("sal@refined.ca", name="Sal")
    OrganisationMember.objects.create(organisation=ctx["org"], user=seller, role="sales")
    client = Client()
    client.force_login(seller)
    assert call(ctx, "get", "tracking-settings", client=client).status_code == 200
    assert (
        call(ctx, "put", "tracking-settings", {"expired_policy": "warn"}, client=client).status_code
        == 403
    )


def test_line_tracking_put_get_delete(ctx: dict[str, Any]) -> None:
    line = "5f0c2a8e-0a4b-4c1e-9a54-7a1b3c4d5e6f"
    body = {
        "source_type": "purchases.goods_receipt",
        "source_line": line,
        "tracking": {"serials": ["SN-9"]},
    }
    ok(call(ctx, "put", "line-tracking", body))
    got = ok(
        call(
            ctx,
            "get",
            "line-tracking",
            {"source_type": "purchases.goods_receipt", "source_line": line},
        )
    )
    assert got["tracking"] == {"serials": ["SN-9"]}
    refused = call(ctx, "put", "line-tracking", {**body, "tracking": {}})
    assert refused.status_code == 400 and refused.json()["code"] == "inventory.tracking.invalid"
    assert call(ctx, "put", "line-tracking", {**body, "source_type": "x"}).status_code == 400
    ok(
        call(
            ctx, "delete", f"line-tracking?source_type=purchases.goods_receipt&source_line={line}"
        ),
        204,
    )
    with org_context(ctx["org"]):
        assert not LineTracking.objects.exists()


def test_stock_document_lines_carry_tracking(ctx: dict[str, Any]) -> None:
    reasons = ok(call(ctx, "get", "adjustment-reasons"))["results"]
    opening = next(r["id"] for r in reasons if r["code"] == "opening")
    line = {"item": str(ctx["saw"].public_id), "quantity": "2", "unit_cost": "410"}
    body = {
        "date": dt.date.today().isoformat(),
        "location": str(ctx["main"].public_id),
        "reason": opening,
    }
    draft = ok(call(ctx, "post", "adjustments", {**body, "lines": [line]}), 201)
    assert draft["lines"][0]["item"]["tracking_mode"] == "serial"
    refused = call(ctx, "post", f"adjustments/{draft['id']}/post")
    assert refused.status_code == 400
    assert refused.json()["code"] == "inventory.tracking.serials_required"
    fixed = ok(
        call(
            ctx,
            "patch",
            f"adjustments/{draft['id']}",
            {"lines": [{**line, "tracking": {"serials": [" SN-100 ", "SN-101"]}}]},
        )
    )
    assert fixed["lines"][0]["tracking"] == {"serials": ["SN-100", "SN-101"]}
    posted = ok(call(ctx, "post", f"adjustments/{draft['id']}/post"))
    assert posted["status"] == "posted"
    serial_rows = ok(call(ctx, "get", "serials", {"q": "SN-10"}))["results"]
    assert {r["number"] for r in serial_rows} == {"SN-100", "SN-101"}
    bad = call(ctx, "patch", f"adjustments/{draft['id']}", {"lines": [{**line, "tracking": ["x"]}]})
    assert bad.status_code in (400, 409)


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    for route in (
        "/api/v1/o/{org}/inventory/batches",
        "/api/v1/o/{org}/inventory/batches/suggest",
        "/api/v1/o/{org}/inventory/batches/{public_id}",
        "/api/v1/o/{org}/inventory/batches/{public_id}/trace",
        "/api/v1/o/{org}/inventory/serials",
        "/api/v1/o/{org}/inventory/serials/{public_id}",
        "/api/v1/o/{org}/inventory/serials/{public_id}/trace",
        "/api/v1/o/{org}/inventory/tracking-settings",
        "/api/v1/o/{org}/inventory/line-tracking",
    ):
        assert route in paths, route
    results = run_sweep(urlconf=__name__)
    assert [(r.route, r.problems) for r in results if r.problems] == []
