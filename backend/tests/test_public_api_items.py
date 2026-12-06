"""W-01-T14 — items through the public API: services and untracked goods with the accounting
scopes, tracked stock only with ``inventory:*`` and the Inventory product (403 / 402 otherwise,
hidden from lists), account provisioning confirmed with ``provision_accounts``, the item locks as
409 problems, ETag / If-Match on PATCH."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.items.models import Item
from numo9.packages.models import Package
from numo9.tenancy.context import org_context
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import sales_books

pytestmark = pytest.mark.django_db

BASE = "/api/public/v1/items"
EVERYTHING = ["accounting:read", "accounting:write", "inventory:read", "inventory:write"]


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    _key, plain = issue_key(books["org"], EVERYTHING)
    _acc, accounting_only = issue_key(books["org"], ["accounting:read", "accounting:write"])
    return {**books, "plain": plain, "accounting_only": accounting_only}


def call(plain: str, verb: str, path: str = "", body: Any = None, **headers: str) -> Any:
    kwargs: dict[str, Any] = {"headers": {**bearer(plain), **headers}}
    if body is not None:
        kwargs.update(data=body, content_type="application/json")
    return getattr(Client(), verb)(f"{BASE}{path}", **kwargs)


def test_service_item_create_read_patch(ctx: dict[str, Any]) -> None:
    created = call(
        ctx["accounting_only"],
        "post",
        body={
            "code": "CONSULT",
            "name": "Consulting hour",
            "type": "service",
            "sales_price": "150.00",
        },
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert (body["code"], body["type"], body["sales_price"]) == ("CONSULT", "service", "150.00")
    tag = created["ETag"]
    changed = call(
        ctx["accounting_only"],
        "patch",
        f"/{body['id']}",
        {"sales_price": "160"},
        **{"If-Match": tag},
    )
    assert changed.status_code == 200 and changed.json()["sales_price"] == "160.00"
    stale = call(
        ctx["accounting_only"], "patch", f"/{body['id']}", {"name": "x"}, **{"If-Match": tag}
    )
    assert stale.status_code == 412
    missing = call(ctx["accounting_only"], "post", body={"type": "service"})
    assert missing.status_code == 400 and set(missing.json()["errors"]) == {"code", "name"}


def test_tracked_item_needs_inventory_scope_and_accounts(ctx: dict[str, Any]) -> None:
    tracked = {"code": "CHAIR", "name": "Oak chair", "type": "tracked", "purchase_price": "80"}
    no_scope = call(ctx["accounting_only"], "post", body=tracked)
    assert no_scope.status_code == 403 and no_scope.json()["code"] == "scope_missing"
    first = call(ctx["plain"], "post", body=tracked)
    if first.status_code == 400:  # Numo9 would create the inventory / COGS accounts: confirm
        assert first.json()["code"] == "inventory.item.accounts_needed"
        assert first.json()["accounts"]
        first = call(ctx["plain"], "post", body={**tracked, "provision_accounts": True})
    assert first.status_code == 201, first.content
    item = first.json()
    assert item["inventory_account_id"] and item["cogs_account_id"]
    # Reading it, or listing tracked stock, needs inventory:read; the plain list hides it.
    assert call(ctx["accounting_only"], "get", f"/{item['id']}").status_code == 403
    assert call(ctx["accounting_only"], "get", "?type=tracked").status_code == 403
    hidden = call(ctx["accounting_only"], "get").json()["data"]
    assert item["id"] not in {row["id"] for row in hidden}
    shown = call(ctx["plain"], "get").json()["data"]
    assert item["id"] in {row["id"] for row in shown}


def test_tracked_item_without_inventory_product_is_402(ctx: dict[str, Any]) -> None:
    package("w01_books", ["accounting", "tax"], name="Books")
    subscribe(ctx["org"], Package.objects.get(code="w01_books"))
    response = call(
        ctx["plain"],
        "post",
        body={"code": "LAMP", "name": "Lamp", "type": "tracked", "provision_accounts": True},
    )
    assert response.status_code == 402 and response.json()["code"] == "product_not_in_package"
    with org_context(ctx["org"]):
        assert not Item.objects.filter(code="LAMP").exists()
    service = call(ctx["plain"], "post", body={"code": "FIX", "name": "Repair", "type": "service"})
    assert service.status_code == 201
