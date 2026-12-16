"""Y-01-T33 — audit attribution of the Numo9 app (A-04).

Acceptance: the audit log shows "via Numo9 iOS 1.0.0" for an edit made from the app. Also: the
entry records ``channel = mobile``, the device id and the app version; the app's sign-in is
attributed too; a web request that copies the ``X-Client`` header is not attributed to the app;
a web edit has no "via".
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.audit.presenter import via_label
from numo9.mobile.auth import client_id
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import PASSWORD, make_user
from tests.mobile_helpers import X_CLIENT_IOS, App, signed_in_app, token_request

pytestmark = pytest.mark.django_db

CREATED = "contacts.contact.created"
CONTACT = {"display_name": "Maple Leaf Supply Ltd.", "roles": ["supplier"]}


@pytest.fixture
def org() -> Organisation:
    organisation = Organisation.objects.create(name="Maple Bakery Inc.")
    OrganisationMember.objects.create(organisation=organisation, user=make_user(), role="owner")
    return organisation


def _web(**extra: Any) -> Client:
    browser = Client(**extra)
    browser.force_login(User.objects.get(email="dana@maple.ca"))
    return browser


def _contacts(org: Organisation) -> str:
    return f"/api/v1/o/{org.public_id}/contacts"


def _created_event(org: Organisation, browser: Any) -> dict[str, Any]:
    rows = browser.get(f"/api/v1/o/{org.public_id}/audit/events", {"action": CREATED}).json()[
        "results"
    ]
    assert rows, "no audit row for the new contact"
    row: dict[str, Any] = rows[0]
    return row


def test_mobile_edit_reads_via_numo9_ios(org: Organisation) -> None:
    app, device = signed_in_app()
    created = app.post(_contacts(org), CONTACT)
    assert created.status_code == 201, created.content

    web = _web()
    row = _created_event(org, web)
    assert row["actor"]["via"] == "via Numo9 iOS 1.0.0"
    assert row["actor"]["user"]["email"] == "dana@maple.ca"
    assert row["meta"]["client"] == {
        "channel": "mobile",
        "platform": "ios",
        "app_version": "1.0.0",
        "device_id": device["id"],
    }
    french = web.get(
        f"/api/v1/o/{org.public_id}/audit/events",
        {"action": CREATED},
        HTTP_ACCEPT_LANGUAGE="fr-CA",
    )
    assert french.json()["results"][0]["actor"]["via"].startswith("via Numo9 iOS")


def test_android_and_sign_in_are_attributed() -> None:
    make_user()
    response = token_request(
        {
            "grant_type": "password",
            "client_id": client_id(),
            "username": "dana@maple.ca",
            "password": PASSWORD,
        },
        HTTP_X_CLIENT="numo9-mobile/1.4.2 (android)",
    )
    assert response.status_code == 200
    event = AuditEvent.platform_events.get(action="auth.login.succeeded")
    assert event.meta["client"]["platform"] == "android"
    assert via_label(event.meta) == "via Numo9 Android 1.4.2"


def test_web_requests_are_not_attributed_to_the_app(org: Organisation) -> None:
    web = _web(HTTP_X_CLIENT=X_CLIENT_IOS)  # a browser copying the app's header
    assert web.post(_contacts(org), CONTACT, content_type="application/json").status_code == 201
    row = _created_event(org, web)
    assert row["actor"]["via"] is None
    assert "client" not in row["meta"]


def test_app_without_the_header_is_not_labelled(org: Organisation) -> None:
    from tests.mobile_helpers import tokens

    app = App(tokens()["access_token"], x_client=None)
    assert app.post(_contacts(org), CONTACT).status_code == 201
    with org_context(org):
        event = AuditEvent.objects.get(action=CREATED)
    assert "client" not in event.meta
