"""H-07-T17 — deliverable acceptance (Project_Phases.md, H-07): **alert when on-hand < reorder
point**; **valuation ties to GL**; **suggestions create POs**.

One organisation goes through the real services end to end: a reorder rule (point 20, qty 48,
max 120) on the chair at Main; a goods receipt of 30 on an approved PO; issues bring on hand to 14
— the alert opens on commit (one, however many issues follow); the suggestion orders up to the max
level; "Create draft POs" through the API makes the supplier's draft PO, which is approved and
received — the alert resolves on commit, the valuation report equals the GL inventory balance
(difference 0.00) and a stock take of Main posts its variance and still ties to the GL."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.inventory import stocktake as service
from numo9.inventory.models import LowStockAlert, StockLevel
from numo9.inventory.tieout import differences
from numo9.purchases.approvals import approve
from numo9.purchases.models import PurchaseOrder
from numo9.purchases.receipts import receive
from numo9.reports.engine import registry
from numo9.tenancy.context import org_context
from tests.bill_helpers import bill_books
from tests.inventory_books import stock_books
from tests.purchase_helpers import po
from tests.reorder_helpers import rule, supplier
from tests.tracking_helpers import record

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    org = books["org"]
    from numo9.inventory.accounts import cogs_account, grni_account
    from numo9.inventory.locations import default_location
    from tests.inventory_helpers import tracked_item

    chair = tracked_item(org, purchase_price=D("5"))
    with org_context(org):
        books.update(
            chair=chair,
            main=default_location(org),
            grni=grni_account(org),
            cogs=cogs_account(chair),
        )
    supplier(books, chair, last_cost=D("5.00"))
    books["rule"] = rule(books, chair, reorder_point=D(20), reorder_qty=D(48), max_level=D(120))
    return books


def received(books: dict[str, Any], order: Any, day: dt.date | None = None) -> None:
    order = approve(order, books["owner"])
    with org_context(books["org"]):
        lines = [(line, Decimal(line.quantity)) for line in order.lines.all()]
    receive(order, books["owner"], lines, date=day)


def alerts(books: dict[str, Any]) -> list[tuple[str, Decimal]]:
    with org_context(books["org"]):
        return list(LowStockAlert.objects.order_by("pk").values_list("status", "qty"))


def on_hand(books: dict[str, Any]) -> Decimal:
    with org_context(books["org"]):
        return Decimal(StockLevel.objects.get(item=books["chair"]).qty_on_hand)


def test_alert_valuation_and_suggested_purchase_orders(
    books: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    org = books["org"]
    first = po(books, [("30", "5.00")])
    with org_context(org):
        line = first.lines.get()
        line.item = books["chair"]
        line.save()
    with django_capture_on_commit_callbacks(execute=True):
        received(books, first, dt.date(2026, 11, 1))
    assert on_hand(books) == 30 and alerts(books) == []
    # Issues (sales) bring the chair below its reorder point: one alert, opened on commit.
    for qty in ("-10", "-6", "-2"):
        with django_capture_on_commit_callbacks(execute=True):
            record(books, "chair", qty, cost=None)
    assert on_hand(books) == 12
    assert alerts(books) == [("open", D(14))]  # opened when 14 < 20, not again at 12

    # Suggestions create POs (API): 120 − (12 + 0) = 108 from the preferred supplier.
    client = Client()
    client.force_login(books["owner"])
    inv = f"/api/v1/o/{org.public_id}/inventory"
    suggested = client.get(f"{inv}/reorder/suggestions").json()
    (group,) = suggested["groups"]
    (row,) = group["rows"]
    assert (row["qty"], group["supplier"]["name"]) == ("108", "Cedar Supply Co.")
    made = client.post(
        f"{inv}/reorder/purchase-orders",
        {"lines": [{"rule": row["rule"]}]},
        content_type="application/json",
    )
    assert made.status_code == 201, made.content
    (order,) = made.json()["orders"]
    with org_context(org):
        draft = PurchaseOrder.objects.get(public_id=order["id"])
        assert (draft.status, draft.contact.display_name) == ("draft", "Cedar Supply Co.")
        assert [(ln.item_id, ln.quantity) for ln in draft.lines.all()] == [
            (books["chair"].pk, D(108))
        ]
    # On order counts against the suggestion once approved; receiving resolves the alert.
    assert client.get(f"{inv}/reorder/suggestions").json()["count"] == 1  # still a draft
    with django_capture_on_commit_callbacks(execute=True):
        received(books, draft)
    assert on_hand(books) == 120
    assert alerts(books)[0][0] == "resolved"
    assert client.get(f"{inv}/reorder/suggestions").json()["count"] == 0

    # Valuation ties to the GL.
    today = dt.date.today()
    valuation = registry.get("inventory_valuation").run(org, {"as_of": today})
    totals = {r.key: r.values[2] for r in valuation.totals}
    assert totals["total"] == totals["gl"] and totals["difference"] == D("0.00")
    assert valuation.alerts == [] and differences(org) == []

    # A stock take posts its variance as a count adjustment and the books still tie out.
    take = service.start(service.create(org, books["main"], books["owner"]), books["owner"])
    with org_context(org):
        (counted,) = take.lines.all()
    service.count(take, books["clerk"], [(counted, "118")])
    take = service.submit(take, books["clerk"])
    with django_capture_on_commit_callbacks(execute=True):
        approved = service.approve(take, books["owner"])
    assert approved.adjustment is not None and on_hand(books) == 118
    after = registry.get("inventory_valuation").run(org, {"as_of": today})
    assert after.totals[2].values[2] == D("0.00") and differences(org) == []


def test_reorder_point_zero_never_alerts() -> None:
    books = stock_books()
    rule(books, books["chair"], reorder_point=D(0), reorder_qty=D(10))
    record(books, "chair", "5")
    from numo9.inventory.reorder import nightly

    assert nightly()["opened"] == 0
