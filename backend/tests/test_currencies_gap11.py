"""R-01-T11 — gap-11: multi-currency is part of the Accounting product (Xero: CAD only on the
plan). Backend half; the Playwright half is frontend/e2e/gap-11.spec.ts.

An organisation on the smallest package with Accounting (Starter = Accounting only) turns on a
foreign currency, enters a rate and resolves it; a package without Accounting gets the explicit
402 naming the Accounting product, never a redirect.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.catalogue.models import FeatureKey
from numo9.currencies.models import FeedRate
from numo9.entitlements.engine import resolve_entitlements
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole
from tests.entitlement_helpers import package, subscribe

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Leaf Supply Ltd.")


@pytest.fixture
def owner(org: Organisation) -> APIClient:
    user = User.objects.create_user(email="dana@maple.ca", password="x" * 12, name="Dana Lee")
    OrganisationMember.objects.create(organisation=org, user=user, role=OrganisationRole.OWNER)
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.mark.gap("gap-11")
def test_multi_currency_keys_belong_to_accounting() -> None:
    keys = FeatureKey.objects.filter(key__startswith="accounting.multi_currency.")
    assert {(k.key, k.product.code) for k in keys} == {
        ("accounting.multi_currency.read", "accounting"),
        ("accounting.multi_currency.write", "accounting"),
    }


@pytest.mark.gap("gap-11")
def test_accounting_only_package_uses_multi_currency(org: Organisation, owner: APIClient) -> None:
    subscribe(org, package("starter", ["accounting"], "Starter"))
    features = resolve_entitlements(org).features
    assert {"accounting.multi_currency.read", "accounting.multi_currency.write"} <= set(features)
    FeedRate.objects.create(date=dt.date(2026, 11, 3), currency="USD", rate=Decimal("1.3684"))
    base = f"/api/v1/o/{org.public_id}"
    assert owner.post(f"{base}/currencies", {"code": "USD"}, format="json").status_code == 201
    saved = owner.post(
        f"{base}/exchange-rates",
        {"currency": "USD", "date": "2026-11-04", "rate": "1.37", "reason": "Bank statement"},
        format="json",
    )
    assert saved.status_code == 201
    resolved = owner.get(
        f"{base}/exchange-rates/resolve", {"currency": "USD", "date": "2026-11-04"}
    )
    assert resolved.status_code == 200 and resolved.json()["rate"] == "1.37"


@pytest.mark.gap("gap-11")
def test_without_accounting_the_402_names_accounting(org: Organisation, owner: APIClient) -> None:
    package("starter", ["accounting"], "Starter")
    subscribe(org, package("tax_only", ["tax"], "Tax only"))
    response = owner.get(f"/api/v1/o/{org.public_id}/currencies")
    assert response.status_code == 402 and not response.has_header("Location")
    assert response.data["code"] == "entitlement.feature_not_in_package"
    assert response.data["product"] == "accounting"
    assert {"code": "starter", "name": "Starter"} in response.data["packages"]
