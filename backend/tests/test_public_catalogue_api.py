"""Q-01-T06 — Public catalogue API for the website: GET /api/public/v1/catalogue/.

Acceptance: packages, products, prices monthly/annual, feature matrix and founding remaining in one
public answer cached 60 s; the website's matrix JSON equals the in-app matrix JSON (gap-61).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from numo9.accounts.models import User
from numo9.catalogue.models import Product
from numo9.founding.models import FoundingCounter
from numo9.packages import catalogue_public
from numo9.packages.models import Package, PackagePrice, PackageProduct, PackageStatus
from numo9.tenancy.sweep import run_sweep

pytestmark = pytest.mark.django_db

URL = "/api/public/v1/catalogue/"


def make(code: str, *products: str, status: str = PackageStatus.ACTIVE, **fields: Any) -> Package:
    package = Package.objects.create(
        code=code, name_i18n={"en-CA": code.title(), "fr-CA": f"{code.title()} FR"}, **fields
    )
    for product in products:
        PackageProduct.objects.create(package=package, product=Product.objects.get(code=product))
    if status != PackageStatus.DRAFT:
        package.status = PackageStatus.ACTIVE
        package.save()
        if status == PackageStatus.RETIRED:
            package.status = status
            package.save()
    return package


def price(package: Package, interval: str, cents: int, days: int, end: int | None = None) -> None:
    today = timezone.localdate()
    PackagePrice.objects.create(
        package=package,
        interval=interval,
        amount_cents=cents,
        effective_from=today + timedelta(days),
        effective_to=today + timedelta(end) if end is not None else None,
    )


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    cache.clear()


@pytest.fixture
def catalogue() -> None:
    growth = make(
        "growth",
        "accounting",
        "tax",
        "payroll",
        sort=2,
        is_founding_eligible=True,
        limits={"max_org_users": 10},
    )
    price(growth, "month", 4900, -30)
    price(growth, "year", 49000, -30)
    starter = make("starter", "accounting", sort=1)
    price(starter, "month", 1900, -30, 10)
    price(starter, "month", 2400, 11)
    make("draft", "accounting", "inventory", status=PackageStatus.DRAFT)
    make("old", "accounting", status=PackageStatus.RETIRED)


def test_public_and_cached_60_seconds(catalogue: None) -> None:
    response = APIClient().get(URL)
    assert response.status_code == 200
    assert response["Cache-Control"] == "public, max-age=60"
    body = response.json()
    assert body["version"] == 1
    assert body["currency"] == "CAD" and body["tax_behaviour"] == "exclusive"
    assert body["as_of"] == timezone.localdate().isoformat()


def test_offered_packages_with_monthly_and_annual_prices(catalogue: None) -> None:
    body = APIClient().get(URL).json()
    assert [p["code"] for p in body["packages"]] == ["starter", "growth"]  # display order
    growth = body["packages"][1]
    assert [p["code"] for p in growth["products"]] == ["accounting", "tax", "payroll"]
    assert [p["code"] for p in growth["free_products"]] == ["practice", "portal"]
    assert growth["prices"]["month"]["amount_cents"] == 4900
    assert growth["prices"]["year"]["amount_cents"] == 49000
    assert growth["limits"] == {"max_org_users": 10}
    starter = body["packages"][0]
    assert starter["prices"]["year"] is None  # not sold yearly
    assert starter["prices"]["month"]["next"]["amount_cents"] == 2400  # scheduled change shown
    codes = {p["code"] for p in body["packages"]}
    assert "draft" not in codes and "old" not in codes  # retired removed, drafts never shown


def test_products_listed_with_kind_and_status(catalogue: None) -> None:
    products = {p["code"]: p for p in APIClient().get(URL).json()["products"]}
    assert {"accounting", "tax", "payroll", "inventory", "finance"} <= set(products)
    assert products["practice"]["kind"] == "free_set" and products["practice"]["billable"] is False
    assert products["payroll"] == {
        "code": "payroll",
        "name": products["payroll"]["name"],
        "kind": "main",
        "status": "active",
        "billable": True,
    }


@pytest.mark.gap("gap-61")
def test_website_matrix_equals_in_app_matrix(catalogue: None) -> None:
    """gap-61 (and gap-41, public part): the website feature matrix JSON is the in-app one."""
    public = APIClient().get(URL).json()["feature_matrix"]
    signed_in = APIClient()
    signed_in.force_authenticate(User.objects.create_user("dana@maple.ca", name="Dana Lee"))
    in_app = signed_in.get("/api/v1/catalogue/feature-matrix").json()
    assert public == in_app
    assert [p["code"] for p in public["packages"]] == ["starter", "growth"]
    payroll_rows = [row for row in public["features"] if row["product"] == "payroll"]
    assert payroll_rows and all(row["packages"] == ["growth"] for row in payroll_rows)


@pytest.mark.gap("gap-61")
def test_matrix_equals_in_app_in_french(catalogue: None) -> None:
    public = APIClient().get(URL, HTTP_ACCEPT_LANGUAGE="fr-CA").json()
    signed_in = APIClient()
    signed_in.force_authenticate(
        User.objects.create_user("lea@erable.ca", name="Léa Roy", locale="fr-ca")
    )
    in_app = signed_in.get("/api/v1/catalogue/feature-matrix", HTTP_ACCEPT_LANGUAGE="fr-CA").json()
    assert public["feature_matrix"]["packages"] == in_app["packages"]
    assert public["feature_matrix"]["packages"][1]["name"] == "Growth FR"
    assert public["packages"][1]["name"] == "Growth FR"


def test_founding_remaining_is_the_u08_counter(catalogue: None) -> None:
    FoundingCounter.objects.filter(pk=1).update(allocated=588)
    founding = APIClient().get(URL).json()["founding"]
    assert founding == {
        "total": 1000,
        "allocated": 588,
        "remaining": 412,
        "complete": False,
        "eligible_packages": ["growth"],
    }


def test_founding_complete(catalogue: None) -> None:
    FoundingCounter.objects.filter(pk=1).update(allocated=1000)
    founding = APIClient().get(URL).json()["founding"]
    assert founding["remaining"] == 0 and founding["complete"] is True


def test_cached_60_seconds_per_language(catalogue: None) -> None:
    client = APIClient()
    first = client.get(URL).json()
    Package.objects.filter(code="starter").update(status=PackageStatus.RETIRED)
    with mock.patch.object(
        catalogue_public, "catalogue_snapshot", side_effect=AssertionError("not cached")
    ):
        assert client.get(URL).json() == first  # served from the cache within the 60 s
    french = client.get(URL, HTTP_ACCEPT_LANGUAGE="fr-CA").json()  # own cache entry
    assert [p["code"] for p in french["packages"]] == ["growth"]
    with mock.patch.object(cache, "set", wraps=cache.set) as setter:
        cache.clear()  # what 60 s of expiry does
        fresh = client.get(URL).json()
    assert [p["code"] for p in fresh["packages"]] == ["growth"]  # retired: gone at revalidation
    timeouts = {args[0]: args[2] for args, _kwargs in setter.call_args_list}
    assert [t for key, t in timeouts.items() if key.startswith("packages:public-catalogue")] == [60]


def test_no_session_needed_and_no_internal_fields(catalogue: None) -> None:
    response = APIClient().get(URL, HTTP_COOKIE="sessionid=garbage")
    assert response.status_code == 200
    text = str(response.json())
    for internal in ("public_id", "stripe", "'id'", "created_at", "subscriber"):
        assert internal not in text


def test_empty_catalogue_still_answers() -> None:
    body = APIClient().get(URL).json()
    assert body["packages"] == []
    assert body["feature_matrix"]["packages"] == []
    assert body["founding"]["eligible_packages"] == []
    assert len(body["feature_matrix"]["features"]) > 50  # feature keys are seeded


def test_tenant_sweep_public_route_is_exempt() -> None:
    """Not organisation-scoped on purpose (same answer for everyone): on the exempt list."""
    results = run_sweep(urlconf="tests.website_sweep_urls")
    assert [r.route for r in results] == ["api/public/v1/catalogue/"]
    assert [r.problems for r in results if not r.ok] == []
    assert results[0].kind == "exempt"
