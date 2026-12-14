"""W-02-T09 — token scope enforcement for installation tokens.

Acceptance (generated sweep): every public endpoint × every scope the installation was not
granted → 403; suspended / switched-off installations are refused (403) within one request; an
app whose product lapses answers 402."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from oauth2_provider.models import AccessToken

from numo9.companion_apps.models import AppInstallation, CompanionApp, InstallStatus
from numo9.public_api import oauth
from numo9.public_api.guards import endpoint_scope_map
from numo9.public_api.models import GrantKind
from numo9.public_api.scopes import SCOPES
from numo9.public_api.sweep import _values
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import build_path
from tests.companion_app_helpers import app_token, call, install_app, registered
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db


def test_scope_map_covers_every_public_endpoint_with_a_known_scope() -> None:
    rows = endpoint_scope_map()
    assert len(rows) > 40
    assert all(row.scope in SCOPES for row in rows), [r for r in rows if r.scope not in SCOPES]
    assert {r.scope for r in rows} >= {"accounting:read", "accounting:write", "payroll:read"}


def _installation_with(org, owner, scopes: list[str]) -> str:  # type: ignore[no-untyped-def]
    """An installation of Numo9 Bank whose client holds ``scopes``; returns a token of it."""
    app = CompanionApp.objects.get(key="bank")
    with org_context(org):
        client, _ = oauth.register(
            org,
            name="Sweep install",
            grant=GrantKind.CLIENT_CREDENTIALS,
            scopes=scopes,
            created_by=owner,
        )
        AppInstallation(
            organisation=org,
            app=app,
            app_version=app.latest_approved(),
            granted_scopes=scopes,
            oauth_client=client,
            oauth_application=client.application,
        ).save()
    token = AccessToken.objects.create(
        application=client.application,
        token=f"sweep-{uuid.uuid4().hex}",
        expires=timezone.now() + timedelta(hours=1),
        scope=" ".join(SCOPES),  # asks for everything: the client's scopes cap it
    )
    return str(token.token)


def _multipart(row: object) -> bool:
    from rest_framework.parsers import MultiPartParser

    parsers = getattr(row.endpoint.view_class, "parser_classes", [])  # type: ignore[attr-defined]
    return any(issubclass(p, MultiPartParser) for p in parsers)


def test_generated_sweep_every_endpoint_times_every_non_granted_scope_is_403() -> None:
    registered()
    rows = endpoint_scope_map()
    checked = 0
    for n, missing in enumerate(sorted(SCOPES)):
        org, owner = org_and_owner(f"Sweep {n}", f"sweep{n}@numo9.ca")
        token = _installation_with(org, owner, sorted(set(SCOPES) - {missing}))
        for row in (r for r in rows if r.scope == missing):
            path = build_path(row.endpoint, _values(row.endpoint, None))
            assert path is not None, row.route
            json_body = row.method in ("POST", "PUT", "PATCH") and not _multipart(row)
            response = call(token, row.method, path, {} if json_body else None)
            assert response.status_code == 403, (row.method, path, missing, response.content)
            assert response.json()["code"] == "scope_missing", (row.method, path)
            checked += 1
        with org_context(org):
            AppInstallation.objects.all().update(status=InstallStatus.UNINSTALLED)
    assert checked == len(rows)


def test_suspended_and_switched_off_are_refused_within_one_request() -> None:
    registered()
    org, owner = org_and_owner()
    installation = install_app(org, owner)
    token = app_token(installation)
    assert call(token, "get", "/api/public/v1/accounts").status_code == 200
    with org_context(org):
        installation.status = InstallStatus.SUSPENDED
        installation.save()
    response = call(token, "get", "/api/public/v1/accounts")
    assert response.status_code == 403 and response.json()["code"] == "companion_apps.suspended"
    with org_context(org):
        installation.status = InstallStatus.INSTALLED
        installation.save()
    assert call(token, "get", "/api/public/v1/accounts").status_code == 200
    app = installation.app
    app.disabled_at = timezone.now()
    app.save()
    assert call(token, "get", "/api/public/v1/accounts").status_code == 403
    app.disabled_at = None
    app.save()
    version = installation.app_version
    version.disabled_at = timezone.now()
    version.save()
    assert call(token, "get", "/api/public/v1/accounts").status_code == 403


def test_lapsed_app_product_is_402() -> None:
    registered()
    org, owner = org_and_owner()
    subscribe(org, package("growth", ["accounting", "app.bank"]))
    installation = install_app(org, owner)
    token = app_token(installation)
    assert call(token, "get", "/api/public/v1/accounts").status_code == 200
    from numo9.packages.models import Package, PackageProduct

    PackageProduct.objects.filter(
        package=Package.objects.get(code="growth"), product__code="app.bank"
    ).delete()
    response = call(token, "get", "/api/public/v1/accounts")
    assert response.status_code == 402, response.content
    assert response.json()["code"] == "product_not_in_package"
    assert response.json()["product"] == "app.bank"


def test_ordinary_oauth_clients_and_keys_are_untouched() -> None:
    from tests.public_api_helpers import bearer, issue_key

    org, _owner = org_and_owner()
    _key, plain = issue_key(org, ["accounting:read"])
    from django.test import Client

    assert Client().get("/api/public/v1/accounts", headers=bearer(plain)).status_code == 200
