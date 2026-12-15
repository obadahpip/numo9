"""W-02-T17 — console API of the companion-app registry and its permissions.

Acceptance (role matrix): organisation users and practice staff get 404 on every platform
endpoint; platform support (no ``platform.apps.manage``) 403; the Platform owner registers,
lints, approves, changes status and switches apps off; a third-party manifest is refused."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.companion_apps.models import AppStatus, AppVersion, CompanionApp, VersionStatus
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.companion_app_helpers import install_app, manifest, registered
from tests.public_api_helpers import org_and_owner
from tests.test_platform_guard import platform_user
from tests.workspace_helpers import practice, user

pytestmark = pytest.mark.django_db
BASE = "/api/v1/platform/companion-apps"
ROUTES = [
    ("get", BASE),
    ("post", BASE),
    ("post", f"{BASE}/lint"),
    ("get", f"{BASE}/bank"),
    ("patch", f"{BASE}/bank"),
    ("post", f"{BASE}/bank/kill"),
    ("get", f"{BASE}/bank/installations"),
    ("post", f"{BASE}/bank/versions/1.0.0/approve"),
    ("post", f"{BASE}/bank/versions/1.0.0/kill"),
]


def send(client: Client, method: str, path: str, data: Any = None) -> Any:
    if method == "get":
        return client.get(path)
    return getattr(client, method)(path, data or {}, content_type="application/json")


def test_role_matrix_org_and_practice_users_get_404() -> None:
    registered()
    owner = user("owner@refined.ca")
    OrganisationMember.objects.create(
        organisation=Organisation.objects.create(name="Refined"), user=owner, role="owner"
    )
    admin = user("admin@cpa.ca")
    practice("Abuodeh CPA", admin)
    support = platform_user("support@numo9.ca", "platform_support")
    for person in (owner, admin):
        browser = Client()
        browser.force_login(person)
        for method, path in ROUTES:
            assert send(browser, method, path).status_code == 404, (person, method, path)
    for method, path in ROUTES:
        assert send(support, method, path).status_code == 403, (method, path)
        assert send(Client(), method, path).status_code in (401, 403)


def test_platform_owner_registers_lints_and_approves() -> None:
    staff = platform_user("owner@numo9.ca")
    bad = send(staff, "post", f"{BASE}/lint", {"manifest": manifest(publisher="acme")}).json()
    assert bad["problems"][0]["code"] == "companion_apps.manifest.third_party"
    assert send(staff, "post", f"{BASE}/lint", {"manifest": manifest()}).json() == {"problems": []}
    refused = send(staff, "post", BASE, {"manifest": manifest(publisher="acme")})
    assert refused.status_code == 400
    assert refused.json()["detail"] == "Only Numo9-owned apps can be registered."
    assert not CompanionApp.objects.exists()

    made = send(staff, "post", BASE, {"manifest": manifest()})
    assert made.status_code == 201, made.content
    assert made.json()["versions"][0]["status"] == VersionStatus.DRAFT
    approved = send(staff, "post", f"{BASE}/bank/versions/1.0.0/approve")
    assert approved.status_code == 200, approved.content
    body = approved.json()
    assert body["status"] == AppStatus.AVAILABLE and body["latest_version"] == "1.0.0"
    assert body["versions"][0]["approved_by"]["name"]
    assert send(staff, "patch", f"{BASE}/bank", {"status": "planned"}).json()["status"] == "planned"
    listing = send(staff, "get", BASE).json()["apps"]
    assert [a["key"] for a in listing] == ["bank"] and listing[0]["publisher"] == "Numo9"


def test_kill_switches_and_installations_from_the_console() -> None:
    registered()
    org, owner = org_and_owner()
    install_app(org, owner)
    staff = platform_user("owner@numo9.ca")
    off = send(staff, "post", f"{BASE}/bank/kill", {"on": False, "reason": "Incident"}).json()
    assert off["disabled"] is True and off["disabled_reason"] == "Incident"
    assert send(staff, "post", f"{BASE}/bank/kill", {"on": True}).json()["disabled"] is False
    send(staff, "post", f"{BASE}/bank/versions/1.0.0/kill", {"on": False})
    assert AppVersion.objects.get(app__key="bank").is_disabled
    rows = send(staff, "get", f"{BASE}/bank/installations").json()
    assert rows["active"] == 1
    assert rows["installations"][0]["organisation"]["name"] == "Maple & Pine Supply Co."
    assert send(staff, "get", BASE).json()["apps"][0]["installations"] == 1
