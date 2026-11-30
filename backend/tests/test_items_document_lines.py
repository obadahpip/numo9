"""H-01-T20 — items on document lines, server side of the grid integration: a bill line keeps the
catalog item picked on it (bills API ``item``, returned on the line), an unknown item is refused
on its line, and the price resolver answers the line defaults the grid fills (description,
account, price with its source)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.items.models import Item
from numo9.orgsettings.models import TaxRegistration
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    books = bill_books()
    client = Client()
    client.force_login(books["owner"])
    with org_context(books["org"]):
        tax = code_for("purchase.ON.standard", "purchase", DAY, books["org"])
        TaxRegistration(
            organisation=books["org"],
            type="rt",
            number="123456782RT0001",
            effective_from=dt.date(2020, 1, 1),
        ).save()
        tiles = Item(
            organisation=books["org"],
            code="TL-1",
            name="Porcelain tiles",
            type="untracked",
            purchase_price=Decimal("45"),
            purchase_account=books["expense"],
        )
        tiles.save()
    org = books["org"].public_id
    return {
        **books,
        "client": client,
        "base": f"/api/v1/o/{org}/bills",
        "resolve": f"/api/v1/o/{org}/inventory/prices/resolve",
        "tax": tax,
        "tiles": tiles,
    }


def line(books: dict[str, Any], **over: Any) -> dict[str, Any]:
    return {
        "item": str(books["tiles"].public_id),
        "description": "Porcelain tiles",
        "quantity": "10",
        "unit_price": "45.00",
        "account": str(books["expense"].public_id),
        "tax_code": str(books["tax"].public_id),
        **over,
    }


def create(books: dict[str, Any], lines: list[dict[str, Any]]) -> Any:
    return books["client"].post(
        books["base"],
        {
            "supplier": str(books["supplier"].public_id),
            "date": DAY.isoformat(),
            "supplier_invoice_no": "CS-2001",
            "lines": lines,
        },
        content_type="application/json",
    )


def test_a_bill_line_keeps_its_item(books: dict[str, Any]) -> None:
    made = create(books, [line(books), line(books, item=None, description="Delivery")])
    assert made.status_code == 201, made.json()
    lines = made.json()["lines"]
    assert lines[0]["item"] == {
        "id": str(books["tiles"].public_id),
        "code": "TL-1",
        "name": "Porcelain tiles",
    }
    assert lines[1]["item"] is None
    again = books["client"].get(f"{books['base']}/{made.json()['id']}").json()
    assert again["lines"][0]["item"]["code"] == "TL-1"


def test_an_unknown_item_is_refused_on_its_line(books: dict[str, Any]) -> None:
    refused = create(books, [line(books, item="00000000-0000-4000-8000-000000000000")])
    assert refused.status_code == 400
    assert "item" in refused.json()["lines"]["0"]


def test_the_resolver_answers_the_purchase_line_defaults(books: dict[str, Any]) -> None:
    answer = books["client"].get(
        books["resolve"], {"item": str(books["tiles"].public_id), "side": "purchase"}
    )
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["description"] == "Porcelain tiles"
    assert body["account"]["id"] == str(books["expense"].public_id)
    assert (body["price"]["price"], body["price"]["source"]) == ("45.0000", "base")
    assert body["item"]["is_tracked"] is False
    with org_context(books["org"]):
        assert Item.objects.get(pk=books["tiles"].pk).code == "TL-1"
