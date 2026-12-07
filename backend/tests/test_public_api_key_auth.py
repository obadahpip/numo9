"""W-01-T05 — API-key authentication: a valid key authenticates as its organisation (tenant
context from the credential, never the URL or a header), a revoked key is refused **immediately**
(401 on the very next call), expired / tampered / unknown / wrong-mode keys answer 401 with the
same problem body, ``last_used_at`` is refreshed at most once a minute, and audit events written
during the call carry ``meta.api_client``."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.test import Client
from django.utils import timezone

from numo9.audit.context import _from_request
from numo9.public_api import keys
from numo9.public_api.models import ApiKey
from numo9.tenancy.context import org_context
from tests.public_api_helpers import bearer, issue_key, org_and_owner

pytestmark = pytest.mark.django_db

URL = "/api/public/v1/credential"


def _unauthorised(response: Any) -> None:
    assert response.status_code == 401, response.content
    assert response["Content-Type"] == "application/problem+json"
    assert response["WWW-Authenticate"] == 'Bearer realm="numo9"'
    assert response.json()["code"] == "unauthenticated"


def test_valid_key_authenticates_as_its_organisation() -> None:
    org, owner = org_and_owner()
    other, _ = org_and_owner("Other Co.", "eve@other.ca")
    key, plain = issue_key(org, ["accounting:read"], created_by=owner, name="Shop sync")
    # A header naming another organisation changes nothing: the key names the tenant.
    response = Client().get(URL, headers={**bearer(plain), "X-Numo9-Org": str(other.public_id)})
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["organisation"]["id"] == str(org.public_id)
    assert (body["kind"], body["id"], body["name"], body["scopes"], body["mode"]) == (
        "api_key",
        str(key.public_id),
        "Shop sync",
        ["accounting:read"],
        "live",
    )


def test_missing_credential_is_401() -> None:
    _unauthorised(Client().get(URL))
    _unauthorised(Client().get(URL, headers={"Authorization": "Basic abc"}))


def test_revoked_key_is_refused_immediately() -> None:
    org, owner = org_and_owner()
    key, plain = issue_key(org)
    client = Client()
    assert client.get(URL, headers=bearer(plain)).status_code == 200
    with org_context(org):
        key.revoke(by=owner)
    _unauthorised(client.get(URL, headers=bearer(plain)))


def test_expired_tampered_unknown_and_malformed_keys() -> None:
    org, _ = org_and_owner()
    _expired, expired_plain = issue_key(org, expires_at=timezone.now() - timedelta(seconds=1))
    _unauthorised(Client().get(URL, headers=bearer(expired_plain)))
    _key, plain = issue_key(org)
    tampered = plain[:-1] + ("A" if plain[-1] != "A" else "B")
    _unauthorised(Client().get(URL, headers=bearer(tampered)))
    unknown = keys.generate().plain
    _unauthorised(Client().get(URL, headers=bearer(unknown)))
    _unauthorised(Client().get(URL, headers=bearer("n9_live_bad")))
    # The same secret under the other mode's prefix is not the key.
    _unauthorised(Client().get(URL, headers=bearer(plain.replace("n9_live_", "n9_test_"))))


def test_test_key_refused_outside_a_sandbox() -> None:
    org, _ = org_and_owner()
    _key, plain = issue_key(org, mode="test")
    _unauthorised(Client().get(URL, headers=bearer(plain)))


def test_last_used_at_refreshed_at_most_once_a_minute() -> None:
    org, _ = org_and_owner()
    key, plain = issue_key(org)
    assert key.last_used_at is None
    Client().get(URL, headers=bearer(plain))
    first = ApiKey._base_manager.get(pk=key.pk).last_used_at
    assert first is not None
    Client().get(URL, headers=bearer(plain))
    assert ApiKey._base_manager.get(pk=key.pk).last_used_at == first
    ApiKey._base_manager.filter(pk=key.pk).update(last_used_at=first - timedelta(minutes=2))
    Client().get(URL, headers=bearer(plain))
    later = ApiKey._base_manager.get(pk=key.pk).last_used_at
    assert later is not None and later > first


def test_audit_actor_carries_the_api_client() -> None:
    org, owner = org_and_owner()
    key, _plain = issue_key(org, created_by=owner, name="Shop sync")

    class Req:
        META = {"REMOTE_ADDR": "203.0.113.9"}
        user = owner
        request_id = "abcdef123456"
        api_client = {"kind": "api_key", "id": str(key.public_id), "name": "Shop sync"}

    actor = _from_request(Req())  # type: ignore[arg-type]
    assert actor.user == owner
    assert actor.meta["api_client"] == {
        "kind": "api_key",
        "id": str(key.public_id),
        "name": "Shop sync",
    }
