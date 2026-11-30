"""H-01-T12 — ``GET /api/v1/o/<org>/inventory/prices/resolve``: the price of an item for the line
with its source label and the line defaults (description, account, tax code), as the document
grid asks when an item is picked; a micro-benchmark keeps it fast (p95 < 50 ms here, few queries).
"""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from numo9.items.models import ContactPriceList, CustomerItemPrice, Item, PriceList, PriceListItem
from numo9.tenancy.context import org_context
from tests.contact_helpers import contact
from tests.journal_helpers import people
from tests.sales_helpers import sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    org = books["org"]
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    with org_context(org):
        chair = Item(
            organisation=org,
            code="CH-100",
            name="Oak chair",
            description="Oak dining chair, natural finish",
            sales_price=Decimal("150"),
            purchase_price=Decimal("80"),
            sales_account=books["revenue"],
        )
        chair.save()
        cafe = contact(org, "Maple Café")
        wholesale = PriceList(organisation=org, name="Wholesale")
        wholesale.save()
        ContactPriceList(organisation=org, contact=cafe, price_list=wholesale).save()
        for min_qty, price in (("1", "130"), ("10", "120")):
            PriceListItem(
                organisation=org,
                price_list=wholesale,
                item=chair,
                min_qty=Decimal(min_qty),
                price=Decimal(price),
            ).save()
    url = f"/api/v1/o/{org.public_id}/inventory/prices/resolve"
    return {**books, "client": client, "url": url, "chair": chair, "cafe": cafe}


def get(ctx: dict[str, Any], **params: Any) -> Any:
    return ctx["client"].get(ctx["url"], params)


def test_resolves_price_source_and_line_defaults(ctx: dict[str, Any]) -> None:
    chair, cafe = str(ctx["chair"].public_id), str(ctx["cafe"].public_id)
    body = get(ctx, item=chair).json()
    assert body["price"]["price"] == "150.0000" and body["price"]["source"] == "base"
    assert body["description"] == "Oak dining chair, natural finish"
    assert body["account"]["code"] == ctx["revenue"].code
    assert body["item"]["is_service"] is False
    listed = get(ctx, item=chair, contact=cafe, qty="12", date="2027-03-01").json()["price"]
    assert (listed["price"], listed["source"], listed["label"]) == (
        "120.0000",
        "contact_list",
        "Wholesale price list, from 10",
    )
    with org_context(ctx["org"]):
        CustomerItemPrice(
            organisation=ctx["org"], contact=ctx["cafe"], item=ctx["chair"], price=Decimal("99")
        ).save()
    assert get(ctx, item=chair, contact=cafe).json()["price"]["label"] == "Customer price"
    cost = get(ctx, item=chair, side="purchase").json()["price"]
    assert (cost["price"], cost["source"]) == ("80.0000", "base")


def test_refusals(ctx: dict[str, Any]) -> None:
    assert get(ctx).json() == {"item": ["This field is required."]}
    assert get(ctx, item="nope").status_code == 400
    chair = str(ctx["chair"].public_id)
    assert get(ctx, item=chair, qty="two").json() == {"qty": ["Enter a number."]}
    assert get(ctx, item=chair, date="7/11").status_code == 400
    assert get(ctx, item=chair, side="both").status_code == 400


def test_fast_and_few_queries(ctx: dict[str, Any]) -> None:
    params = {
        "item": str(ctx["chair"].public_id),
        "contact": str(ctx["cafe"].public_id),
        "qty": "10",
    }
    get(ctx, **params)  # warm up (session, entitlements cache)
    with CaptureQueriesContext(connection) as queries:
        assert get(ctx, **params).status_code == 200
    resolver_queries = [q for q in queries.captured_queries if "items_" in q["sql"]]
    assert len(resolver_queries) <= 6
    # The resolution itself (the budget the grid waits on): p95 under 50 ms. The HTTP round trip
    # adds sign-in, tenancy and permission checks shared by every endpoint; on a loaded test
    # machine it gets a looser bound.
    from numo9.items.pricing import resolve_price

    def p95(run: Any) -> float:
        timings = []
        for _ in range(40):
            start = time.perf_counter()
            run()
            timings.append(time.perf_counter() - start)
        return sorted(timings)[int(len(timings) * 0.95) - 1]

    with org_context(ctx["org"]):
        service = p95(lambda: resolve_price(ctx["chair"], contact=ctx["cafe"], qty=Decimal("10")))
    assert service < 0.05, f"resolver p95 {service * 1000:.1f} ms"
    http = p95(lambda: get(ctx, **params))
    assert http < 0.5, f"endpoint p95 {http * 1000:.1f} ms"
