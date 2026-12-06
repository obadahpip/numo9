"""W-01-T12 — read resources: organisation, accounts, tax codes, tracking — with the shared
pagination and filters, 404 for unknown ids, scopes per resource (tax codes need tax:read), and
the OpenAPI 3.1 document listing them (contract tests: tests/test_public_api_contract.py)."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Account
from numo9.tax.models import TaxCode
from numo9.tenancy.context import org_context
from tests.public_api_helpers import bearer, issue_key
from tests.sales_helpers import sales_books

pytestmark = pytest.mark.django_db

BASE = "/api/public/v1"


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    _key, plain = issue_key(books["org"], ["accounting:read", "tax:read"])
    return {**books, "plain": plain}


def get(ctx: dict[str, Any], path: str, **params: Any) -> Any:
    return Client().get(f"{BASE}{path}", params, headers=bearer(ctx["plain"]))


def test_organisation(ctx: dict[str, Any]) -> None:
    body = get(ctx, "/organisation").json()
    assert body["id"] == str(ctx["org"].public_id)
    assert body["base_currency"] == "CAD" and body["province"] == "ON"
    assert set(body["fiscal_year_end"]) == {"month", "day"} and body["sandbox"] is False


def test_accounts_list_filters_and_detail(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        total = Account.objects.filter(deleted_at__isnull=True).count()
        revenue = Account.objects.filter(type="revenue").count()
    body = get(ctx, "/accounts", limit=200).json()
    assert len(body["data"]) == total and body["has_more"] is False
    first = body["data"][0]
    assert {"id", "code", "name", "type", "subtype", "status", "gifi_code"} <= set(first)
    assert len(get(ctx, "/accounts", type="revenue", limit=200).json()["data"]) == revenue
    assert get(ctx, "/accounts", type="nonsense").status_code == 400
    page = get(ctx, "/accounts", limit=5).json()
    assert len(page["data"]) == 5 and page["has_more"] is True
    detail = get(ctx, f"/accounts/{first['id']}").json()
    assert detail == first
    missing = get(ctx, "/accounts/7d0c1c1e-0000-4000-8000-000000000000")
    assert missing.status_code == 404 and missing.json()["code"] == "not_found"


def test_tax_codes(ctx: dict[str, Any]) -> None:
    body = get(ctx, "/tax-codes", limit=200).json()
    codes = {row["code"]: row for row in body["data"]}
    hst = codes["sales.ON.standard"]
    assert hst["rate"] == "13" and hst["side"] == "sales"
    assert [c["rate"] for c in hst["components"]] == ["13"]
    with org_context(ctx["org"]):
        stored = TaxCode.objects.get(public_id=hst["id"])
    assert get(ctx, f"/tax-codes/{stored.public_id}").json()["code"] == "sales.ON.standard"
    purchases = get(ctx, "/tax-codes", side="purchase", limit=200).json()["data"]
    assert purchases and {row["side"] for row in purchases} == {"purchase"}


def test_tax_codes_need_the_tax_scope(ctx: dict[str, Any]) -> None:
    _key, plain = issue_key(ctx["org"], ["accounting:read"])
    response = Client().get(f"{BASE}/tax-codes", headers=bearer(plain))
    assert response.status_code == 403 and response.json()["code"] == "scope_missing"


def test_tracking_lists_categories_in_use(ctx: dict[str, Any]) -> None:
    from numo9.ledger.services import post_journal
    from tests.journal_helpers import pay

    assert get(ctx, "/tracking").json() == {"data": []}
    with org_context(ctx["org"]):
        bank = Account.objects.filter(subtype="bank").first()
        expense = Account.objects.filter(type="expense").first()
        assert bank is not None and expense is not None
        post_journal(pay(expense, bank, "50.00", tracking={"region": "east"}))
        post_journal(pay(expense, bank, "20.00", tracking={"region": "east"}))
    body = get(ctx, "/tracking").json()
    assert body["data"] == [
        {"category": "region", "options": [{"value": "east", "label": "east", "lines": 2}]}
    ]


def test_openapi_document_lists_the_resources() -> None:
    response = Client().get(f"{BASE}/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["openapi"] == "3.1.0"
    for path in ("/organisation", "/accounts", "/accounts/{public_id}", "/tax-codes", "/tracking"):
        assert f"{BASE}{path}" in schema["paths"]
    accounts = schema["paths"][f"{BASE}/accounts"]["get"]
    assert {"402", "403", "429"} <= set(accounts["responses"])
    assert set(schema["components"]["securitySchemes"]) == {"bearer", "oauth2"}
