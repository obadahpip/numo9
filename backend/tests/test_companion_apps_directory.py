"""W-02-T24 (backend) — the accountant directory's "Numo9 apps" column and filter (V-01).

Acceptance: filtering ``app=commerce`` returns the organisations with Commerce installed; the
facet counts and labels name the app; uninstalling drops the organisation from the filter."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.companion_apps.models import AppStatus, CompanionApp
from numo9.companion_apps.registry import set_status
from numo9.companion_apps.services import uninstall
from numo9.workspace.summary import refresh_organisation
from tests.companion_app_helpers import install_app, registered
from tests.workspace_helpers import client_org, practice, user

pytestmark = pytest.mark.django_db


def directory(admin: Any, **query: Any) -> dict[str, Any]:
    browser = Client()
    browser.force_login(admin)
    response = browser.get("/api/v1/practice/orgs", query)
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


def test_filter_returns_organisations_with_commerce_installed() -> None:
    registered(
        key="commerce",
        product_key="app.commerce",
        scopes=["accounting:read"],
        feature_keys=[],
        name={"en": "Numo9 Commerce", "fr": "Numo9 Commerce"},
    )
    set_status(CompanionApp.objects.get(key="commerce"), AppStatus.AVAILABLE)
    admin = user("admin@cpa.ca", "Admin")
    firm = practice("Abuodeh CPA", admin)
    owner_a, owner_b = user("a@shop.ca", "A"), user("b@shop.ca", "B")
    shop = client_org(firm, "Spruce Shop", owner=owner_a)
    other = client_org(firm, "Birch Books", owner=owner_b)
    install_app(shop, owner_a, "commerce")
    for organisation in (shop, other):
        refresh_organisation(organisation)  # on-commit refresh doesn't run inside the test txn

    body = directory(admin, app="commerce", columns="apps")
    assert [row["name"] for row in body["results"]] == ["Spruce Shop"]
    assert body["results"][0]["apps"] == ["commerce"]
    facet = {item["value"]: item for item in directory(admin)["facets"]["app"]}
    assert facet["commerce"]["count"] == 1 and facet["commerce"]["label"] == "Numo9 Commerce"

    uninstall(shop, "commerce", user=owner_a)
    refresh_organisation(shop)
    assert directory(admin, app="commerce")["results"] == []
