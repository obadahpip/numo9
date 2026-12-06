"""W-01-T10 — ``Idempotency-Key`` on POST: a repeated POST returns the same response (status,
body, Location) with ``Idempotent-Replayed: true`` and creates nothing new; the same key with a
different body is 422; a key still being processed is 409; keys are per credential; a 400 is
replayed, a 5xx is not stored; bad keys are refused; records expire after 24 hours."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.test import Client, override_settings
from django.utils import timezone

from numo9.public_api import idempotency
from numo9.public_api.models import IdempotencyRecord
from numo9.tenancy.context import org_context
from tests.public_api_helpers import bearer, issue_key, org_and_owner
from tests.testapp.models import Widget

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.public_api_idempotency_urls")]

URL = "/api/public/v1/widgets"


def post(plain: str, body: dict[str, Any], key: str | None = "order-42") -> Any:
    headers = bearer(plain)
    if key is not None:
        headers["Idempotency-Key"] = key
    return Client(raise_request_exception=False).post(
        URL, body, content_type="application/json", headers=headers
    )


def widgets(org: Any) -> int:
    with org_context(org):
        return Widget.objects.count()


def test_repeat_post_returns_the_same_response_without_a_duplicate() -> None:
    org, _ = org_and_owner()
    _key, plain = issue_key(org)
    first = post(plain, {"label": "Blue"})
    assert first.status_code == 201 and "Idempotent-Replayed" not in first
    again = post(plain, {"label": "Blue"})
    assert again.status_code == 201
    assert again.json() == first.json() and again["Location"] == first["Location"]
    assert again["Idempotent-Replayed"] == "true"
    assert widgets(org) == 1
    # No key: every POST runs.
    post(plain, {"label": "Blue"}, key=None)
    assert widgets(org) == 2


def test_same_key_different_request_is_422_and_in_progress_is_409() -> None:
    org, _ = org_and_owner()
    _key, plain = issue_key(org)
    post(plain, {"label": "Blue"})
    reused = post(plain, {"label": "Red"})
    assert reused.status_code == 422 and reused.json()["code"] == "idempotency_key_reused"
    with org_context(org):
        IdempotencyRecord.objects.create(
            organisation=org,
            credential_id=str(_key.public_id),
            key="running",
            method="POST",
            path=URL,
            request_hash=idempotency.fingerprint("POST", URL, {"label": "Green"}),
            expires_at=timezone.now() + timedelta(hours=1),
        )
    busy = post(plain, {"label": "Green"}, key="running")
    assert busy.status_code == 409 and busy.json()["code"] == "idempotency_in_progress"
    assert widgets(org) == 1


def test_keys_are_per_credential() -> None:
    org, _ = org_and_owner()
    _a, first = issue_key(org)
    _b, second = issue_key(org)
    assert post(first, {"label": "Blue"}).status_code == 201
    assert post(second, {"label": "Blue"}).status_code == 201
    assert widgets(org) == 2


def test_validation_error_is_replayed_but_server_error_is_not_stored() -> None:
    org, _ = org_and_owner()
    _key, plain = issue_key(org)
    bad = post(plain, {"label": ""}, key="bad-1")
    assert bad.status_code == 400
    replay = post(plain, {"label": ""}, key="bad-1")
    assert replay.status_code == 400 and replay["Idempotent-Replayed"] == "true"
    assert replay["Content-Type"] == "application/problem+json"
    with override_settings(DEBUG=False):
        crash = post(plain, {"label": "crash"}, key="crash-1")
    assert crash.status_code == 500
    with org_context(org):
        assert not IdempotencyRecord.objects.filter(key="crash-1").exists()


def test_invalid_key_and_expiry() -> None:
    org, _ = org_and_owner()
    key, plain = issue_key(org)
    assert post(plain, {"label": "Blue"}, key="has space").status_code == 400
    assert post(plain, {"label": "Blue"}, key="x" * 256).json()["code"] == (
        "idempotency_key_invalid"
    )
    assert post(plain, {"label": "Blue"}, key="old").status_code == 201
    with org_context(org):
        IdempotencyRecord.objects.filter(key="old").update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
    assert post(plain, {"label": "Blue"}, key="old").status_code == 201  # runs again
    assert widgets(org) == 2
    with org_context(org):
        IdempotencyRecord.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert idempotency.purge_expired(org) == 1
