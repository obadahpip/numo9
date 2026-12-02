"""H-07-T06 — inventory valuation report in the K-01 engine: as at a date, grouped by item /
category / location, the costing method shown, totals tied to the GL with a tie-out footer.

Acceptance: on the H-04 tie-out fixture (receipt, adjustment, transfer, reversal through the real
services) the total stock value = GL inventory balance (difference 0.00, no alert); an injected
manual journal to Inventory shows the difference and an error alert; the as-at date excludes later
movements; grouping by category and location keeps the total; a location filter drops the GL rows;
the API runs it (no book parameter) and its exports carry the same rows."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.inventory.fixtures import load_fixture
from numo9.inventory.models import Location
from numo9.items.models import Item, ItemCategory
from numo9.reports.engine import ReportError, registry
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember

pytestmark = pytest.mark.django_db
D = Decimal
DAY = dt.date(2026, 6, 15)
# 38 chairs @ 57.95 + 6 tables @ 310 (2 of them at Montréal).
TOTAL = D("2202.10") + D("1860.00")


def run(org: Any, **params: Any) -> Any:
    return registry.get("inventory_valuation").run(org, {"as_of": DAY, **params})


def values(result: Any) -> dict[str, list[Any]]:
    return {row.key: row.values for row in [*result.rows, *result.totals]}


def test_total_ties_to_the_gl_with_footer() -> None:
    org = load_fixture()
    result = run(org)
    assert result.rows[0].kind == "text" and "Moving average" in result.rows[0].label
    with org_context(org):
        chair = Item.objects.get(code="CH-100")
        table = Item.objects.get(code="TB-200")
    found = values(result)
    assert found[f"item:{chair.public_id}"] == [D(38), D("57.95"), D("2202.10")]
    assert found[f"item:{table.public_id}"] == [D(6), D(310), D("1860.00")]
    assert [r.label for r in result.totals] == [
        "Total stock value",
        "GL inventory balance",
        "Difference (stock value − GL)",
    ]
    assert found["total"] == [D(44), None, TOTAL]
    assert found["gl"][2] == TOTAL and found["difference"][2] == D("0.00")
    assert result.alerts == []
    assert result.rows[1].label.endswith("— Moving average")


def test_injected_mismatch_shows_the_difference_and_an_error() -> None:
    org = load_fixture(inject_mismatch=True)
    result = run(org, as_of=dt.date(2026, 12, 31))
    found = values(result)
    assert found["difference"][2] == -D("0.01")
    (alert,) = result.alerts
    assert alert["level"] == "error" and alert["code"] == "inventory.valuation.gl_difference"


def test_as_at_date_groupings_and_location_filter() -> None:
    org = load_fixture()
    assert values(run(org, as_of=DAY - dt.timedelta(days=1)))["total"] == [D(0), None, D("0.00")]
    with org_context(org):
        seating = ItemCategory(organisation=org, name="Seating")
        seating.save()
        Item.objects.filter(code="CH-100").update(category=seating)
        store = Location.objects.get(code="MTL")
    by_category = run(org, group_by="category")
    assert {r.label: r.values[2] for r in by_category.rows[1:]} == {
        "Seating": D("2202.10"),
        "Uncategorised": D("1860.00"),
    }
    by_location = run(org, group_by="location")
    assert {r.label: r.values[0] for r in by_location.rows[1:]} == {
        "MAIN · Main": D(42),
        "MTL · Montréal Store": D(2),
    }
    assert values(by_location)["total"][2] == TOTAL
    only_store = run(org, location=str(store.public_id))
    assert [r.key for r in only_store.totals] == ["total"]
    assert only_store.totals[0].values == [D(2), None, D("620.00")]
    assert run(org, location="mtl").totals[0].values[2] == D("620.00")  # by code
    with pytest.raises(ReportError):
        run(org, location="NOPE")


def test_api_run_and_exports_match() -> None:
    org = load_fixture()
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    client = Client()
    client.force_login(owner)
    base = f"/api/v1/o/{org.public_id}/reports"
    catalogue = client.get(base).json()
    entry = next(
        r for c in catalogue["categories"] for r in c["reports"] if r["id"] == "inventory_valuation"
    )
    assert entry["category"] == "inventory"
    assert "book" not in {p["name"] for p in entry["params"]}
    body = client.get(f"{base}/inventory-valuation/run", {"as_of": "2026-06-15"}).json()
    assert body["totals"][0]["values"] == ["44.00", None, f"{TOTAL:.2f}"]
    assert body["totals"][2]["values"][2] == "0.00"
    csv = client.get(f"{base}/inventory-valuation/export", {"as_of": "2026-06-15", "file": "csv"})
    assert csv.status_code == 200
    text = csv.content.decode("utf-8-sig")
    assert "Total stock value" in text and "4062.10" in text and "GL inventory balance" in text
