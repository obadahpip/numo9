"""O-05-T02 — the portal's access guard: organisation members with portal access open
``/portal/<org>``; anyone else (a member whose portal access is off, another organisation's owner,
the practice's accountant who did not start "view as client", a stranger) gets the 404 of an
unknown organisation. The organisation switcher lists only portal memberships."""

from __future__ import annotations

import pytest

from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.portal_helpers import browser, portal_world

pytestmark = pytest.mark.django_db


def test_member_with_portal_access_opens_the_session() -> None:
    w = portal_world()
    answer = browser(w["owner"]).get(f"/api/v1/o/{w['org'].public_id}/portal/session")
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["organisation"]["name"] == "Maple & Pine Supply Co."
    assert body["person"] == {
        "id": str(w["owner"].public_id),
        "name": "Ana Ruiz",
        "role": "owner",
        "role_label": "Owner",
        "locale": "en-ca",
    }
    assert body["practices"] == [{"id": str(w["practice"].public_id), "name": "Lakeview CPA"}]
    assert body["view_as"] is None
    assert body["state"]["mode"] == "full"
    sales = browser(w["sales"]).get(f"/api/v1/o/{w['org'].public_id}/portal/session")
    assert sales.status_code == 200 and sales.json()["person"]["role"] == "sales"


def test_everyone_else_gets_404() -> None:
    w = portal_world()
    url = f"/api/v1/o/{w['org'].public_id}/portal/session"
    OrganisationMember.objects.filter(user=w["sales"]).update(portal_access=False)
    assert browser(w["sales"]).get(url).status_code == 404  # member, portal off
    assert browser(w["other_owner"]).get(url).status_code == 404  # another organisation
    assert browser(w["accountant"]).get(url).status_code == 404  # practice, not viewing as
    assert (
        browser(w["owner"])
        .get(url.replace(str(w["org"].public_id), str(w["other"].public_id)))
        .status_code
        == 404
    )
    from django.test import Client

    assert Client().get(url).status_code in (401, 403, 404)  # signed out: never the data


def test_switcher_lists_portal_memberships_only() -> None:
    w = portal_world()
    OrganisationMember.objects.create(organisation=w["other"], user=w["owner"], role="admin")
    rows = browser(w["owner"]).get("/api/v1/me/portal-organisations").json()
    assert [(r["name"], r["role"], r["role_label"]) for r in rows] == [
        ("Birch Dental", "admin", "Admin"),
        ("Maple & Pine Supply Co.", "owner", "Owner"),
    ]
    OrganisationMember.objects.filter(organisation=w["other"], user=w["owner"]).update(
        portal_access=False
    )
    rows = browser(w["owner"]).get("/api/v1/me/portal-organisations").json()
    assert [r["name"] for r in rows] == ["Maple & Pine Supply Co."]
    assert browser(w["accountant"]).get("/api/v1/me/portal-organisations").json() == []


def test_tenant_sweep_of_the_portal_routes() -> None:
    results = run_sweep(urlconf="tests.portal_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    assert any(r.kind == "scoped" for r in results)


def test_language_per_user() -> None:
    from numo9.audit.models import AuditEvent
    from numo9.tenancy.context import org_context

    w = portal_world()
    url = f"/api/v1/o/{w['org'].public_id}/portal/language"
    client = browser(w["sales"])
    assert client.put(url, {"locale": "xx"}, content_type="application/json").status_code == 400
    done = client.put(url, {"locale": "fr-ca"}, content_type="application/json")
    assert done.status_code == 200 and done.json() == {"locale": "fr-ca"}
    w["sales"].refresh_from_db()
    assert w["sales"].locale == "fr-ca"
    session = client.get(f"/api/v1/o/{w['org'].public_id}/portal/session")
    assert session.json()["person"]["locale"] == "fr-ca"
    assert session.json()["person"]["role_label"] == "Ventes"  # the session answers in French
    with org_context(w["org"]):
        assert AuditEvent.objects.filter(action="accounts.user.locale_changed").exists()
