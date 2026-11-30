"""H-01-T19 — bulk % change of a price list: the preview shows old and new prices (rounded to
the cent) and changes nothing; applying saves them in one audit batch whose events keep old and
new; prices whose validity ended stay as history; only the items given change when some are;
silly percentages are refused; the tenant sweep covers the route."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client
from django.urls import include, path

from numo9.audit.models import AuditEvent
from numo9.items.models import Item, PriceList, PriceListItem
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import run_sweep
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db

urlpatterns = [path("api/v1/", include("numo9.items.urls"))]


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    client = Client()
    client.force_login(people(org)["owner"])
    with org_context(org):
        chair = Item(organisation=org, code="CH-100", name="Oak chair")
        chair.save()
        table = Item(organisation=org, code="TB-200", name="Oak table")
        table.save()
        wholesale = PriceList(organisation=org, name="Wholesale")
        wholesale.save()
        entries = {}
        for key, item, price, qty, start, end in (
            ("chair", chair, "120", "1", None, None),
            ("chair10", chair, "110.15", "10", None, None),
            ("table", table, "499.99", "1", None, None),
            ("old", table, "450", "5", dt.date(2020, 1, 1), dt.date(2020, 12, 31)),
        ):
            entry = PriceListItem(
                organisation=org,
                price_list=wholesale,
                item=item,
                price=Decimal(price),
                min_qty=Decimal(qty),
                valid_from=start,
                valid_to=end,
            )
            entry.save()
            entries[key] = entry
    return {
        "org": org,
        "client": client,
        "url": f"/api/v1/o/{org.public_id}/inventory/price-lists/{wholesale.public_id}/bulk-change",
        "chair": chair,
        "entries": entries,
    }


def post(ctx: dict[str, Any], body: dict[str, Any]) -> Any:
    return ctx["client"].post(ctx["url"], body, content_type="application/json")


def prices(ctx: dict[str, Any]) -> dict[str, Decimal]:
    with org_context(ctx["org"]):
        return {k: PriceListItem.objects.get(pk=e.pk).price for k, e in ctx["entries"].items()}


def test_preview_changes_nothing(ctx: dict[str, Any]) -> None:
    before = prices(ctx)
    response = post(ctx, {"percent": "5"})
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["applied"] is False and body["count"] == 3
    rows = {
        (r["item"]["code"], r["min_qty"]): (r["old_price"], r["new_price"]) for r in body["results"]
    }
    assert rows == {
        ("CH-100", "1"): ("120.0000", "126.0000"),
        ("CH-100", "10"): ("110.1500", "115.6600"),
        ("TB-200", "1"): ("499.9900", "524.9900"),
    }
    assert prices(ctx) == before


def test_apply_saves_in_one_audit_batch(ctx: dict[str, Any]) -> None:
    response = post(ctx, {"percent": "-10", "apply": True})
    assert response.status_code == 200 and response.json()["applied"] is True
    after = prices(ctx)
    assert after["chair"] == Decimal("108.0000")
    assert after["table"] == Decimal("449.9900")
    assert after["old"] == Decimal("450.0000")  # an ended price stays as history
    with org_context(ctx["org"]):
        events = list(
            AuditEvent.objects.filter(action="items.pricelistitem.updated").order_by("id")
        )
        summary = AuditEvent.objects.get(action="audit.batch")
    assert len(events) == 3 and len({e.batch_id for e in events}) == 1
    assert events[0].batch_id == summary.batch_id
    assert events[0].changes["price"] == ["120.0000", "108.0000"]
    assert "changed by -10 %" in summary.object_label


def test_only_the_items_given(ctx: dict[str, Any]) -> None:
    body = post(ctx, {"percent": "5", "items": [str(ctx["chair"].public_id)], "apply": True}).json()
    assert {r["item"]["code"] for r in body["results"]} == {"CH-100"}
    assert prices(ctx)["table"] == Decimal("499.9900")


@pytest.mark.parametrize("percent", ["0", "150", "-101"])
def test_silly_percentages_refused(ctx: dict[str, Any], percent: str) -> None:
    response = post(ctx, {"percent": percent})
    assert response.status_code == 400
    assert "between -100 % and +100 %" in response.json()["percent"][0]


@pytest.mark.tenant_isolation
def test_tenant_sweep_over_the_bulk_change_route() -> None:
    results = run_sweep(urlconf=__name__)
    assert any("bulk-change" in r.route for r in results)
    problems = [(r.route, r.problems) for r in results if r.problems]
    assert problems == []
