"""H-08-T11 — deliverable acceptance (Project_Phases.md, H-08; gap-18 BOM): **build 10 consumes
components per BOM, finished +10**.

One organisation goes through the public API end to end, as the BOM tab and the build dialog
(H-08-T08, T09) call it:

1. the bill of SET-5 Oak dining set (1 TB-200, 4 CH-100, 1 HW-12 with 5 % scrap, 0.25 GL-1 with
   2 % scrap, labour / overhead 25.00 per set absorbed into a labour account) is saved as a draft
   and activated; a bill of TB-200 using SET-5 is refused (A → B → A, naming the path);
2. the roll-up of 10 sets at Main is 4,503.11 of components + 250.00 labour = 4,753.11, and
   max-buildable is 12, limited by TB-200;
3. a build of 10 is saved and posted: the components on hand at Main drop by exactly the bill's
   needs (10 tables, 40 chairs, 10.5 kits, 2.55 L glue — scrap rounded up), SET-5 goes from 0 to
   +10 at 475.311 each, numbered BLD-0001, and GL inventory = valuation;
4. a build of 3 more is refused (409): TB-200 has 2 on hand, 3 needed — nothing moves;
5. the build of 10 is unbuilt: components back, SET-5 back to 0, still tied to the GL.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.inventory.models import StockLevel
from numo9.inventory.tieout import differences
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from tests.assembly_helpers import assembly_books, receive, stock_dining_set

pytestmark = [pytest.mark.django_db, pytest.mark.gap("gap-18")]
urlpatterns = [path("api/v1/", include("numo9.inventory.urls"))]
D = Decimal
PARTS = ("table", "chair", "kit", "glue")


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = assembly_books()
    stock_dining_set(books)  # 9 tables, 26 chairs, 3 kits, 96 glue at Main
    receive(books, "table", "3", "212.40")  # 12 tables
    receive(books, "chair", "26", "57.95")  # 52 chairs
    receive(books, "kit", "17", "3.10")  # 20 kits
    with org_context(books["org"]):
        books["labour"] = Account.objects.filter(code="5000").first() or books["cogs"]
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["inv"] = f"/api/v1/o/{books['org'].public_id}/inventory"
    return books


def api(ctx: dict[str, Any], method: str, url: str, data: Any = None, code: int = 200) -> Any:
    target = f"{ctx['inv']}/{url}"
    client = ctx["client"]
    if method == "get":
        response = client.get(target, data or {})
    else:
        response = getattr(client, method)(target, data or {}, content_type="application/json")
    assert response.status_code == code, response.content
    return response.json() if response.content else None


def uid(ctx: dict[str, Any], key: str) -> str:
    return str(ctx[key].public_id)


def on_hand(ctx: dict[str, Any]) -> dict[str, Decimal]:
    with org_context(ctx["org"]):
        return {
            key: D(
                StockLevel.objects.filter(item=ctx[key], location=ctx["main"])
                .values_list("qty_on_hand", flat=True)
                .first()
                or 0
            )
            for key in (*PARTS, "set")
        }


def tied(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        assert [(str(r.account), r.difference) for r in differences(ctx["org"])] == []


def test_build_ten_consumes_components_per_bom_and_finished_plus_ten(ctx: dict[str, Any]) -> None:
    # 1. The bill, activated; a cycle back to SET-5 is refused with the path.
    bom = api(
        ctx,
        "post",
        "boms",
        {
            "item": uid(ctx, "set"),
            "effective_from": "2026-11-01",
            "labour_cost": "25",
            "absorption_account": uid(ctx, "labour"),
            "lines": [
                {"component": uid(ctx, "table"), "qty": "1"},
                {"component": uid(ctx, "chair"), "qty": "4"},
                {"component": uid(ctx, "kit"), "qty": "1", "scrap_pct": "5"},
                {"component": uid(ctx, "glue"), "qty": "0.25", "scrap_pct": "2"},
            ],
        },
        201,
    )
    bom = api(ctx, "post", f"boms/{bom['id']}/activate")
    assert (bom["version"], bom["status"]) == (1, "active")
    cycle = api(
        ctx,
        "post",
        "boms",
        {"item": uid(ctx, "table"), "lines": [{"component": uid(ctx, "set"), "qty": "1"}]},
        400,
    )
    assert cycle["code"] == "inventory.bom.cycle"
    assert "TB-200" in cycle["detail"] and "SET-5" in cycle["detail"]

    # 2. Roll-up and max-buildable at Main.
    main = uid(ctx, "main")
    roll = api(ctx, "get", f"boms/{bom['id']}/roll-up", {"location": main, "quantity": "10"})
    assert (roll["components"], roll["labour"], roll["total"]) == ("4503.11", "250.00", "4753.11")
    most = api(ctx, "get", f"boms/{bom['id']}/max-buildable", {"location": main})
    assert most["quantity"] == "12" and most["limiting"]["code"] == "TB-200"

    # 3. Build 10: components consumed per the bill, finished goods +10.
    before = on_hand(ctx)
    assert before["set"] == 0
    draft = api(
        ctx,
        "post",
        "builds",
        {"item": uid(ctx, "set"), "quantity": "10", "location": main, "date": "2026-11-20"},
        201,
    )
    assert [(row["component"]["code"], row["needed"]) for row in draft["lines"]] == [
        ("TB-200", "10"),
        ("CH-100", "40"),
        ("HW-12", "10.5"),
        ("GL-1", "2.55"),
    ]
    posted = api(ctx, "post", f"builds/{draft['id']}/post")
    assert (posted["number"], posted["status"]) == ("BLD-0001", "posted")
    assert (posted["components_cost"], posted["labour_amount"], posted["total_cost"]) == (
        "4503.11",
        "250.00",
        "4753.11",
    )
    assert posted["unit_cost"] == "475.311"
    after = on_hand(ctx)
    consumed = {key: before[key] - after[key] for key in PARTS}
    assert consumed == {"table": D(10), "chair": D(40), "kit": D("10.5"), "glue": D("2.55")}
    assert after["set"] == D(10)
    tied(ctx)

    # 4. Three more: TB-200 is short — refused, nothing moves.
    more = api(
        ctx,
        "post",
        "builds",
        {"item": uid(ctx, "set"), "quantity": "3", "location": main, "date": "2026-11-20"},
        201,
    )
    refused = api(ctx, "post", f"builds/{more['id']}/post", code=409)
    assert refused["code"] == "inventory.build.insufficient"
    assert [(s["component"]["code"], s["on_hand"], s["needed"]) for s in refused["shortages"]] == [
        ("TB-200", "2", "3")
    ]
    assert on_hand(ctx) == after
    api(ctx, "delete", f"builds/{more['id']}", code=204)

    # 5. Unbuild the 10: components back, finished goods out, still tied.
    undone = api(
        ctx, "post", f"builds/{draft['id']}/unbuild", {"reason": "Built with the wrong finish"}
    )
    assert undone["status"] == "reversed" and undone["reversal_reason"]
    assert on_hand(ctx) == before
    tied(ctx)
    listed = api(ctx, "get", "builds", {"item": uid(ctx, "set")})
    assert [(b["number"], b["status"]) for b in listed["results"]] == [("BLD-0001", "reversed")]
