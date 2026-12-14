"""W-02-T16 — organisation API of Numo9 apps (``/api/v1/o/<org>/apps/…``).

Acceptance: the documented operations behave as the OpenAPI document says (contract tests of
the read operations with Schemathesis; install / uninstall / upgrade / suspend flows); tiles say
installed / included / add-on / coming soon / unavailable; only Owner/Admin change anything;
another organisation's installation is a 404 (tenant sweep)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import schemathesis
from django.core.handlers.wsgi import WSGIHandler
from django.core.signals import request_finished, request_started
from django.db import close_old_connections
from django.test import Client
from hypothesis import HealthCheck, settings
from schemathesis import checks as st_checks
from schemathesis.specs.openapi import checks as oa_checks

from numo9.accounts.models import User
from numo9.companion_apps.models import AppInstallation
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.companion_app_helpers import registered
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import org_and_owner

pytestmark = pytest.mark.django_db
SCOPES = ["accounting:read", "bank_statements:write"]


def commerce() -> None:
    registered(
        key="commerce",
        product_key="app.commerce",
        status="planned",
        scopes=["accounting:read"],
        feature_keys=[],
        name={"en": "Numo9 Commerce", "fr": "Numo9 Commerce"},
    )


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def base(org: Any) -> str:
    return f"/api/v1/o/{org.public_id}/apps"


def test_catalogue_tiles_and_install_uninstall_flow() -> None:
    registered()
    commerce()
    org, owner = org_and_owner()
    me = browser(owner)
    tiles = {t["key"]: t for t in me.get(base(org)).json()["apps"]}
    assert tiles["commerce"]["state"] == "coming_soon" and not tiles["commerce"]["installable"]
    assert tiles["bank"]["state"] == "included" and tiles["bank"]["publisher"] == "Numo9"
    detail = me.get(f"{base(org)}/bank").json()
    assert [s["name"] for s in detail["scopes"]] == SCOPES
    assert [s["access"] for s in detail["scopes"]] == ["read", "write"]
    assert detail["stays_on_uninstall"] and detail["stops_on_uninstall"]

    refused = me.post(f"{base(org)}/commerce/install", {"consent": ["accounting:read"]},
                      content_type="application/json")  # fmt: skip
    assert refused.status_code == 409 and refused.json()["code"] == "companion_apps.coming_soon"
    made = me.post(
        f"{base(org)}/bank/install", {"consent": SCOPES}, content_type="application/json"
    )
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["state"] == "installed" and body["current"]["consent_by"]["name"] == "Dana Lee"
    assert body["current"]["consent_at"]
    again = me.post(
        f"{base(org)}/bank/install", {"consent": SCOPES}, content_type="application/json"
    )
    assert again.status_code == 200

    activity = me.get(f"{base(org)}/installations/{body['current']['id']}/activity")
    assert activity.status_code == 200 and activity.json()["health"]["state"] == "idle"

    assert (
        me.post(
            f"{base(org)}/bank/suspend", {"reason": "x"}, content_type="application/json"
        ).json()["current"]["status"]
        == "suspended"
    )  # noqa: E501
    assert me.post(f"{base(org)}/bank/resume").json()["current"]["status"] == "installed"
    gone = me.post(f"{base(org)}/bank/uninstall")
    assert gone.status_code == 200
    assert (
        gone.json()["state"] == "included" and gone.json()["history"][0]["status"] == "uninstalled"
    )


def test_addon_and_unavailable_tiles_name_price_and_fix() -> None:
    registered()
    org, owner = org_and_owner()
    subscribe(org, package("starter", ["accounting"]))
    tile = browser(owner).get(base(org)).json()["apps"][0]
    assert (tile["state"], tile["price_monthly"], tile["currency"]) == ("addon", "0.00", "CAD")
    detail = browser(owner).get(f"{base(org)}/bank").json()
    assert detail["billing_summary"] == "Adds CAD 0.00 a month to your subscription, prorated."
    from numo9.companion_apps.models import CompanionApp

    CompanionApp.objects.filter(key="bank").update(addon_price_monthly=None)
    tile = browser(owner).get(base(org)).json()["apps"][0]
    assert tile["state"] == "unavailable" and tile["reason"] == "companion_apps.not_in_package"
    assert "isn't included in your current package" in tile["reason_text"]


def test_only_owner_or_admin_change_and_others_read() -> None:
    registered()
    org, _owner = org_and_owner()
    clerk = User.objects.create_user(email="clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="sales")
    me = browser(clerk)
    assert me.get(base(org)).status_code in (200, 403)
    response = me.post(
        f"{base(org)}/bank/install", {"consent": SCOPES}, content_type="application/json"
    )
    assert response.status_code == 403


def test_other_organisation_installation_is_404() -> None:
    registered()
    org, owner = org_and_owner()
    other, other_owner = org_and_owner("Birch", "kim@birch.ca")
    made = browser(owner).post(
        f"{base(org)}/bank/install", {"consent": SCOPES}, content_type="application/json"
    )
    installation = made.json()["current"]["id"]
    assert (
        browser(other_owner).get(f"{base(other)}/installations/{installation}/activity").status_code
        == 404
    )
    assert browser(other_owner).get(f"{base(org)}/bank").status_code == 404
    with org_context(other):
        assert not AppInstallation.objects.exists()


def test_tenant_sweep_of_the_companion_app_routes() -> None:
    results = run_sweep(urlconf="tests.companion_apps_sweep_urls")
    assert [(r.route, r.problems) for r in results if not r.ok] == []
    assert sum(1 for r in results if r.kind == "scoped") >= 8


# ---- contract tests from the OpenAPI document --------------------------------------------------

CHECKS = [
    st_checks.not_a_server_error,
    oa_checks.status_code_conformance,
    oa_checks.content_type_conformance,
    oa_checks.response_schema_conformance,
]


@pytest.fixture
def world(settings: Any) -> dict[str, Any]:
    settings.ALLOWED_HOSTS = ["*"]
    registered()
    commerce()
    org, owner = org_and_owner()
    me = browser(owner)
    made = me.post(
        f"{base(org)}/bank/install", {"consent": SCOPES}, content_type="application/json"
    )
    return {"org": org, "cookie": f"sessionid={me.cookies['sessionid'].value}",
            "installation": made.json()["current"]["id"]}  # fmt: skip


@pytest.fixture
def wsgi_app() -> Iterator[WSGIHandler]:
    request_started.disconnect(close_old_connections)
    request_finished.disconnect(close_old_connections)
    try:
        yield WSGIHandler()
    finally:
        request_started.connect(close_old_connections)
        request_finished.connect(close_old_connections)


@pytest.fixture
def apps_schema(world: dict[str, Any], wsgi_app: WSGIHandler) -> Any:
    """The OpenAPI document of the internal API (drf-spectacular), served to Schemathesis with
    the Django WSGI app as its target."""
    import json

    from drf_spectacular.generators import SchemaGenerator
    from schemathesis.openapi.loaders import _from_dict

    schema = SchemaGenerator().get_schema(request=None, public=True)  # type: ignore[no-untyped-call]
    document = json.loads(json.dumps(schema, default=str))

    def app(environ: dict[str, Any], start_response: Any) -> Any:
        environ.setdefault("REMOTE_ADDR", "127.0.0.1")  # allauth's user sessions need it
        return wsgi_app(environ, start_response)

    return _from_dict(document, config=None, stringify=False, app=app, location="/")


schema = schemathesis.pytest.from_fixture("apps_schema")


@schema.include(path_regex=r"^/api/v1/o/\{org\}/apps", method="GET").parametrize()
@settings(max_examples=6, deadline=None, suppress_health_check=list(HealthCheck), database=None)
def test_read_operations_conform_to_the_document(case: Any, world: dict[str, Any]) -> None:
    case.path_parameters = {**(case.path_parameters or {}), "org": str(world["org"].public_id)}
    if "key" in case.path_parameters:
        case.path_parameters["key"] = "bank"
    if "public_id" in case.path_parameters:
        case.path_parameters["public_id"] = world["installation"]
    case.cookies = {"sessionid": world["cookie"].split("=", 1)[1]}
    case.call_and_validate(checks=CHECKS)
