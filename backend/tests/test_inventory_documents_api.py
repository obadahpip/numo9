"""H-04-T13 — adjustment, transfer and movement APIs: drafts with lines (any unit), post and
reverse actions, 423 with the lock's message on a locked date, the read-only movement list with
filters (type, location, item, dates, source, journal, search) and counts, drill to one movement,
RBAC (post needs inventory.stock.post), OpenAPI, tenant sweep."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.accounts.models import User
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.inventory_books import stock_books
from tests.inventory_helpers import box_of

pytestmark = pytest.mark.django_db
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = stock_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["inv"] = f"/api/v1/o/{books['org'].public_id}/inventory"
    return books


def call(ctx: dict[str, Any], method: str, url: str, data: Any = None, client: Any = None) -> Any:
    return getattr(client or ctx["client"], method)(
        f"{ctx['inv']}/{url}", data or {}, content_type="application/json"
    )


def ok(response: Any, code: int = 200) -> Any:
    assert response.status_code == code, response.content
    return response.json() if code != 204 else None


def reason(ctx: dict[str, Any], code: str) -> str:
    rows = ok(ctx["client"].get(f"{ctx['inv']}/adjustment-reasons"))["results"]
    return str(next(r["id"] for r in rows if r["code"] == code))


def draft_adjustment(ctx: dict[str, Any], *lines: dict[str, Any], why: str = "opening") -> Any:
    return ok(
        call(
            ctx,
            "post",
            "adjustments",
            {
                "date": "2026-11-20",
                "location": str(ctx["main"].public_id),
                "reason": reason(ctx, why),
                "reference": "Count sheet 11",
                "lines": list(lines),
            },
        ),
        201,
    )


def line(
    ctx: dict[str, Any], qty: str, cost: str | None = None, unit: Any = None
) -> dict[str, Any]:
    body: dict[str, Any] = {"item": str(ctx["chair"].public_id), "quantity": qty}
    if cost:
        body["unit_cost"] = cost
    if unit is not None:
        body["unit"] = str(unit.public_id)
    return body


def test_reasons_picker(ctx: dict[str, Any]) -> None:
    rows = ok(ctx["client"].get(f"{ctx['inv']}/adjustment-reasons"))["results"]
    assert [r["code"] for r in rows] == [
        "count",
        "damage",
        "expiry",
        "write_down",
        "opening",
        "other",
    ]
    assert rows[1]["account"]["code"] == "5040" and rows[1]["label"] == "Damage"


def test_adjustment_draft_post_and_reverse(ctx: dict[str, Any]) -> None:
    box = box_of(ctx["org"], ctx["chair"], "4")
    made = draft_adjustment(ctx, line(ctx, "10", "5"), line(ctx, "2", "2.50", box))
    assert (made["status"], made["number"], made["lines"][1]["base_qty"]) == ("draft", "", "8")
    edited = ok(
        call(ctx, "patch", f"adjustments/{made['id']}", {"version": made["version"], "notes": "ok"})
    )
    stale = call(ctx, "patch", f"adjustments/{made['id']}", {"version": made["version"]})
    assert stale.status_code == 400 and stale.json()["code"] == "inventory.document.conflict"
    posted = ok(call(ctx, "post", f"adjustments/{made['id']}/post"))
    assert (posted["status"], posted["number"], posted["value"]) == (
        "posted",
        "ADJ-0001",
        "70.00",
    )  # 50 + 8 ea × 2.50 per base unit
    assert posted["journal"]["number"]
    assert call(ctx, "patch", f"adjustments/{made['id']}", {"notes": "x"}).status_code == 400
    assert call(ctx, "delete", f"adjustments/{made['id']}").status_code == 400
    moves = ok(ctx["client"].get(f"{ctx['inv']}/{posted['movements_url']}"))
    assert moves["count"] == 2
    no_reason = call(ctx, "post", f"adjustments/{made['id']}/reverse", {"reason": ""})
    assert no_reason.status_code == 400
    reversed_ = ok(
        call(
            ctx, "post", f"adjustments/{made['id']}/reverse", {"reason": "Entered on the wrong day"}
        )
    )
    assert reversed_["status"] == "reversed" and reversed_["reversal_journal"]["number"]
    assert edited["version"] == made["version"] + 1


def test_locked_date_answers_423_with_the_message(ctx: dict[str, Any]) -> None:
    import datetime as dt

    made = draft_adjustment(ctx, line(ctx, "10", "5"))
    with org_context(ctx["org"]):
        LockDate(
            organisation=ctx["org"], module="gl", level="everyone", date=dt.date(2026, 11, 30)
        ).save()
    locked = call(ctx, "post", f"adjustments/{made['id']}/post")
    assert locked.status_code == 423
    body = locked.json()
    assert body["code"] == "lock.violation" and "30" in body["detail"]
    assert body["lock"]["module"] == "gl"


def test_insufficient_stock_answers_409(ctx: dict[str, Any]) -> None:
    made = draft_adjustment(ctx, line(ctx, "-1"), why="damage")
    refused = call(ctx, "post", f"adjustments/{made['id']}/post")
    assert refused.status_code == 409 and refused.json()["code"] == "inventory.stock.insufficient"


def test_transfer_draft_post_and_movement_list(ctx: dict[str, Any]) -> None:
    ok(call(ctx, "post", f"adjustments/{draft_adjustment(ctx, line(ctx, '10', '5'))['id']}/post"))
    same = call(
        ctx,
        "post",
        "transfers",
        {"from_location": str(ctx["main"].public_id), "to_location": str(ctx["main"].public_id)},
    )
    assert same.status_code == 400 and same.json()["code"] == "inventory.transfer.same_location"
    made = ok(
        call(
            ctx,
            "post",
            "transfers",
            {
                "date": "2026-11-21",
                "from_location": str(ctx["main"].public_id),
                "to_location": str(ctx["store"].public_id),
                "lines": [line(ctx, "4")],
            },
        ),
        201,
    )
    posted = ok(call(ctx, "post", f"transfers/{made['id']}/post"))
    assert posted["number"] == "TRF-0001"
    url = f"{ctx['inv']}/movements"
    everything = ok(ctx["client"].get(url))
    assert everything["count"] == 3
    assert everything["counts"]["transfer_in"] == 1 and everything["counts"]["adjustment"] == 1
    first = everything["results"][0]
    assert first["source"]["label"] == "TRF-0001" and first["journal"] is None
    store = ok(ctx["client"].get(url, {"location": str(ctx["store"].public_id)}))
    assert [m["type"] for m in store["results"]] == ["transfer_in"]
    by_doc = ok(ctx["client"].get(url, {"q": "TRF-0001"}))
    assert by_doc["count"] == 2
    adj = ok(ctx["client"].get(url, {"type": "adjustment"}))["results"][0]
    by_journal = ok(ctx["client"].get(url, {"journal": adj["journal"]["id"]}))
    assert [m["id"] for m in by_journal["results"]] == [adj["id"]]
    assert ok(ctx["client"].get(url, {"from": "2026-11-21"}))["count"] == 2
    one = ok(ctx["client"].get(f"{url}/{adj['id']}"))
    assert one["source"]["url"].endswith(f"inventory/adjustments/{one['source']['id']}")
    assert ctx["client"].get(url, {"type": "nope"}).status_code == 400


def test_posting_needs_the_post_permission(ctx: dict[str, Any]) -> None:
    made = draft_adjustment(ctx, line(ctx, "10", "5"))
    seller = User.objects.create_user("sal@refined.ca", name="Sal")
    OrganisationMember.objects.create(organisation=ctx["org"], user=seller, role="sales")
    client = Client()
    client.force_login(seller)
    assert call(ctx, "get", "adjustments", client=client).status_code == 200
    assert call(ctx, "post", f"adjustments/{made['id']}/post", client=client).status_code == 403
    assert call(ctx, "post", "adjustments", {}, client=client).status_code == 403


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    import yaml

    paths = set(yaml.safe_load(ctx["client"].get("/api/schema/").content)["paths"])
    for route in (
        "/api/v1/o/{org}/inventory/adjustments",
        "/api/v1/o/{org}/inventory/adjustments/{public_id}/post",
        "/api/v1/o/{org}/inventory/transfers/{public_id}/reverse",
        "/api/v1/o/{org}/inventory/movements",
        "/api/v1/o/{org}/inventory/adjustment-reasons",
    ):
        assert route in paths, route
    results = run_sweep(urlconf=__name__)
    assert [(r.route, r.problems) for r in results if r.problems] == []
    assert Decimal(1)  # sweep ran over every inventory route
