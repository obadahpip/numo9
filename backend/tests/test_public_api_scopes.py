"""W-01-T07 — scopes = products (gap-48): a payroll scope on an organisation whose package has
no Payroll answers **402** ``product_not_in_package`` (naming the product and the packages that
include it), a missing scope **403** ``scope_missing``, a package downgrade takes effect on the
next call, a read-only organisation refuses writes with 402, delegated OAuth tokens are also
limited by the person's own permissions, and every public route that needs a credential
declares a known scope."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

from numo9.catalogue.drf import CORE, declared_feature
from numo9.entitlements.models import SubscriptionStatus
from numo9.public_api.auth import Principal
from numo9.public_api.drf import declared_scope
from numo9.public_api.permissions_drf import PublicApiPermission
from numo9.public_api.scopes import SCOPES
from numo9.public_api.views import PublicAPIView
from numo9.rbac.drf import AUTHENTICATED, PUBLIC, declared_permission
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember, OrganisationRole
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import bearer, issue_key, org_and_owner

pytestmark = pytest.mark.django_db

PAYROLL = "/api/public/v1/_probe/payroll"
ACCOUNTING = "/api/public/v1/_probe/accounting"


def _status(response: Any, status: int, code: str | None = None) -> dict[str, Any]:
    assert response.status_code == status, response.content
    body: dict[str, Any] = response.json()
    if code:
        assert response["Content-Type"] == "application/problem+json"
        assert body["code"] == code
    return body


@pytest.mark.urls("tests.public_api_scope_urls")
def test_gap_48_payroll_scope_on_non_payroll_org_is_402() -> None:
    org, _ = org_and_owner()
    package("w01_essentials", ["accounting"], name="Essentials")
    package("w01_complete", ["accounting", "payroll"], name="Complete")
    from numo9.packages.models import Package

    subscribe(org, Package.objects.get(code="w01_essentials"))
    _key, plain = issue_key(org, ["payroll:read", "accounting:read"])
    body = _status(Client().get(PAYROLL, headers=bearer(plain)), 402, "product_not_in_package")
    assert body["product"] == "payroll" and body["product_name"] == "Payroll"
    assert "Payroll" in body["detail"]
    assert {"code": "w01_complete", "name": "Complete"} in body["packages"]
    assert {p["code"] for p in body["packages"]}.isdisjoint({"w01_essentials"})
    # The accounting scope of the same key works.
    _status(Client().get(ACCOUNTING, headers=bearer(plain)), 200)


@pytest.mark.urls("tests.public_api_scope_urls")
def test_missing_scope_is_403_before_the_product() -> None:
    org, _ = org_and_owner()
    _key, plain = issue_key(org, ["accounting:read"])
    body = _status(Client().get(PAYROLL, headers=bearer(plain)), 403, "scope_missing")
    assert "payroll:read" in body["detail"]
    body = _status(
        Client().post(ACCOUNTING, {}, content_type="application/json", headers=bearer(plain)),
        403,
        "scope_missing",
    )
    assert "accounting:write" in body["detail"]


@pytest.mark.urls("tests.public_api_scope_urls")
def test_package_downgrade_takes_effect_on_the_next_call() -> None:
    """Writes of a dropped product are refused at once; reading keeps working exactly as in the
    UI (read retention of products the organisation had, ADR-0004 / U-03-T05)."""
    inventory = "/api/public/v1/_probe/inventory"
    org, _ = org_and_owner()
    bigger = package("w01_bigger", ["accounting", "inventory"], name="Bigger")
    essentials = package("w01_essentials", ["accounting"], name="Essentials")
    subscription = subscribe(org, bigger)
    _key, plain = issue_key(org, ["inventory:read", "inventory:write"])

    def write() -> Any:
        return Client().post(inventory, {}, content_type="application/json", headers=bearer(plain))

    _status(write(), 201)
    with org_context(org):
        subscription.package = essentials
        subscription.save()
    _status(write(), 402, "product_not_in_package")
    _status(Client().get(inventory, headers=bearer(plain)), 200)  # kept for reading


@pytest.mark.urls("tests.public_api_scope_urls")
def test_read_only_organisation_reads_but_cannot_write() -> None:
    org, _ = org_and_owner()
    subscribe(org, package("w01_acc", ["accounting"]), status=SubscriptionStatus.READ_ONLY)
    _key, plain = issue_key(org, ["accounting:read", "accounting:write"])
    _status(Client().get(ACCOUNTING, headers=bearer(plain)), 200)
    _status(
        Client().post(ACCOUNTING, {}, content_type="application/json", headers=bearer(plain)),
        402,
        "organisation_read_only",
    )


def test_delegated_token_limited_by_the_persons_permissions() -> None:
    org, owner = org_and_owner()
    from numo9.accounts.models import User

    employee = User.objects.create_user(email="emp@maple.ca", name="Emp")
    OrganisationMember.objects.create(
        organisation=org, user=employee, role=OrganisationRole.EMPLOYEE
    )
    permission = PublicApiPermission()

    def principal(user: Any) -> Principal:
        return Principal(
            kind="oauth",
            id="x",
            name="App",
            organisation=org,
            scopes=frozenset({"accounting:read"}),
            user=user,
            delegated=True,
        )

    assert permission.check_delegated(principal(owner), "contacts.contacts.view")
    with pytest.raises(Exception) as refused:
        permission.check_delegated(principal(employee), "contacts.contacts.view")
    assert getattr(refused.value, "status_code", None) == 403


@pytest.mark.urls("tests.public_api_scope_urls")
def test_undeclared_scope_is_refused() -> None:
    org, _ = org_and_owner()
    _key, plain = issue_key(org)
    _status(Client().get("/api/public/v1/_probe/undeclared", headers=bearer(plain)), 403)


def _public_views() -> list[tuple[str, type, str]]:
    found: list[tuple[str, type, str]] = []

    def walk(patterns: list[Any], prefix: str) -> None:
        for entry in patterns:
            route = prefix + str(entry.pattern)
            if isinstance(entry, URLResolver):
                walk(entry.url_patterns, route)
            elif isinstance(entry, URLPattern) and route.startswith("api/public/v1/"):
                cls = getattr(entry.callback, "view_class", None) or getattr(
                    entry.callback, "cls", None
                )
                if isinstance(cls, type) and issubclass(cls, PublicAPIView):
                    for method in ("get", "post", "put", "patch", "delete"):
                        if hasattr(cls, method):
                            found.append((route, cls, method))

    walk(get_resolver().url_patterns, "")
    return found


def test_every_public_route_declares_a_known_scope_and_feature() -> None:
    views = _public_views()
    assert views
    for route, cls, method in views:
        permission = declared_permission(cls, method)
        assert permission, f"{method.upper()} /{route}: no permission declaration"
        feature = declared_feature(cls, method)
        assert feature, f"{method.upper()} /{route}: no feature declaration"
        if permission in (PUBLIC, AUTHENTICATED):
            assert feature == CORE, f"{method.upper()} /{route}: open route with a feature key"
            continue
        scope = declared_scope(cls, method)
        assert scope in SCOPES, f"{method.upper()} /{route}: scope {scope!r} not in the catalogue"
