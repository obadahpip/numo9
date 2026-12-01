"""H-04-T19 — audit hooks and search registration for adjustments and transfers: saving, posting
and reversing are in the audit log with their own actions and labels (in French too);
``?scope=stock`` lists the stock documents' history; the global search finds an adjustment by its
number and a transfer by its number, each opening its editor."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.utils import translation

from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label
from numo9.inventory.documents import post_adjustment, post_transfer, reverse_document
from numo9.search.models import SearchDocument
from numo9.tenancy.context import org_context
from tests.test_inventory_documents_posting import adjustment, transfer
from tests.test_inventory_documents_posting import books as posting_books

pytestmark = pytest.mark.django_db
books = posting_books


def actions(books: dict[str, Any], object_type: str) -> list[str]:
    with org_context(books["org"]):
        return list(
            AuditEvent.objects.filter(organisation=books["org"], object_type=object_type)
            .order_by("id")
            .values_list("action", flat=True)
        )


def test_posting_and_reversing_are_audited(books: dict[str, Any]) -> None:
    made = post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    reverse_document(made, books["owner"], reason="Entered twice")
    assert actions(books, "inventory.StockAdjustment") == [
        "inventory.stockadjustment.created",
        "inventory.stockadjustment.posted",
        "inventory.stockadjustment.reversed",
    ]
    post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    post_transfer(transfer(books, "2"), books["owner"])
    assert actions(books, "inventory.StockTransfer")[-1] == "inventory.stocktransfer.posted"
    assert action_label("inventory.stockadjustment.posted") == "Stock adjustment posted"
    with translation.override("fr-ca"):
        assert action_label("inventory.stocktransfer.reversed") == "Transfert de stock contrepassé"


def test_audit_scope_stock(books: dict[str, Any]) -> None:
    post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    client = Client()
    client.force_login(books["owner"])
    response = client.get(f"/api/v1/o/{books['org'].public_id}/audit/events", {"scope": "stock"})
    assert response.status_code == 200, response.content
    types = {r["record"]["type"] for r in response.json()["results"]}
    assert types == {"inventory.StockAdjustment"}


def test_search_finds_adjustments_and_transfers(books: dict[str, Any]) -> None:
    made = post_adjustment(adjustment(books, ("10", "5")), books["owner"])
    moved = post_transfer(transfer(books, "2"), books["owner"])
    with org_context(books["org"]):
        doc = SearchDocument.objects.get(object_id=str(made.public_id))
        assert doc.title == "ADJ-0001" and "Stock adjustment" in doc.subtitle
        assert doc.url.endswith(f"/inventory/adjustments/{made.public_id}")
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/search"
    found = client.get(url, {"q": "ADJ-0001"}).json()
    assert any(r["title"] == "ADJ-0001" for r in found["records"]), found
    by_number = client.get(url, {"q": "TRF-0001"}).json()
    assert any(r["url"].endswith(str(moved.public_id)) for r in by_number["records"]), by_number
