"""H-12-T09: Movement & cover's "Create markdown scenario" (H-10 action, stub replaced) opens a
draft price scenario holding the picked dead / slow items — once each — with the default markdown,
never applied."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.inventory import analytics_actions as actions
from numo9.inventory.pricing_markdown import ScenarioMarkdown
from numo9.inventory.pricing_models import PriceScenario
from numo9.items.models import PriceListItem
from numo9.tenancy.context import org_context
from tests.movement_helpers import class_books
from tests.pricing_helpers import retail_list

pytestmark = pytest.mark.django_db

D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = class_books()
    books["retail"] = retail_list(books, {"rug": "300.00", "table": "900.00"})
    return books


def test_the_dead_stock_action_opens_a_scenario_with_its_items(books: dict[str, Any]) -> None:
    assert isinstance(actions.markdown_provider(), ScenarioMarkdown)
    org = books["org"]
    client = Client()
    client.force_login(books["owner"])
    pair = {"location": str(books["main"].public_id)}
    items = [
        {"item": str(books["rug"].public_id), **pair},
        {"item": str(books["table"].public_id), **pair},
        {"item": str(books["table"].public_id), "location": str(books["store"].public_id)},
    ]
    response = client.post(
        f"/api/v1/o/{org.public_id}/inventory/analytics/movement/markdown",
        {"items": items},
        content_type="application/json",
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["lines"] == 2  # the table once, whatever its locations
    assert body["href"] == f"/o/{org.public_id}/inventory/pricing/scenarios/{body['id']}"
    with org_context(org):
        scenario = PriceScenario.objects.get(public_id=body["id"])
        lines = {line.item.code: line for line in scenario.lines.select_related("item")}
        assert (scenario.status, scenario.source, scenario.price_list) == (
            "draft", "markdown", books["retail"],
        )  # fmt: skip
        assert scenario.name.startswith("Markdown ") and scenario.created_by == books["owner"]
        assert set(lines) == {"RUG-8", "TB-200"}
        rug = lines["RUG-8"]
        assert (rug.change_type, rug.change_value, rug.rounding, rug.elasticity) == (
            "pct", D("-20"), "99", D(0),
        )  # fmt: skip
        assert (rug.current_price, rug.projected_price) == (D("300"), D("239.99"))
        assert scenario.totals["lines"] == 2 and scenario.projected_on is not None
        # A markdown scenario is a draft: the live prices are as they were.
        assert set(
            PriceListItem.objects.filter(price_list=books["retail"]).values_list("price", flat=True)
        ) == {D("300"), D("900")}
