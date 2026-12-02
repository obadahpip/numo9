"""H-09-T10 (API side) — the item's Analytics tab: GET …/inventory/items/<id>/analytics answers
the item's rank by revenue, quantity and margin over the last 90 days among the items sold, its
ABC class and its revenue / quantity / margin per month over the last 12 months (margin n/a for
items without cost)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

from tests.analytics_helpers import ranking_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = ranking_books()
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    return books


def tab(books: dict[str, Any], key: str) -> Any:
    url = f"/api/v1/o/{books['org'].public_id}/inventory/items/{books[key].public_id}/analytics"
    with freeze_time("2026-11-30 17:00:00"):  # noon in Toronto
        response = books["client"].get(url)
    assert response.status_code == 200, response.content
    return response.json()


def test_a_tracked_items_ranks_and_trend(books: dict[str, Any]) -> None:
    body = tab(books, "chair")
    assert body["period"] == {"from": "2026-09-02", "to": "2026-11-30"}
    assert body["has_cost"] is True and body["abc"] == "A"
    # Oct + Nov: chair 700, lamp 390, table 300, install 250, stain 100 (nothing 90 days before)
    assert body["ranks"]["revenue"] == {
        "rank": 1, "of": 5, "movement": None, "previous_rank": None, "value": "700.00"
    }  # fmt: skip
    assert body["ranks"]["qty"]["rank"] == 1 and body["ranks"]["qty"]["value"] == "35"
    assert (body["ranks"]["margin"]["rank"], body["ranks"]["margin"]["of"]) == (1, 3)
    assert [m["month"] for m in body["trend"]][:1] == ["2025-12"] and len(body["trend"]) == 12
    assert body["trend"][-2:] == [
        {"month": "2026-10", "qty": "10", "revenue": "200.00", "margin": "150.00"},
        {"month": "2026-11", "qty": "25", "revenue": "500.00", "margin": "375.00"},
    ]
    assert body["trend"][0] == {"month": "2025-12", "qty": "0", "revenue": "0.00", "margin": "0.00"}


def test_a_service_has_no_margin_rank(books: dict[str, Any]) -> None:
    body = tab(books, "install")
    assert body["has_cost"] is False
    assert body["ranks"]["revenue"]["rank"] == 4
    assert body["ranks"]["margin"]["rank"] is None and body["ranks"]["margin"]["of"] == 3
    assert body["trend"][-1]["margin"] is None
