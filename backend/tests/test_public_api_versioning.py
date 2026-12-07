"""W-01-T34 — version headers: every public API response (success, problem, unknown path)
carries ``Numo9-Api-Version: 1``; with a deprecation scheduled, ``Deprecation`` (RFC 9745),
``Sunset`` (RFC 8594) and ``Link rel="deprecation"`` appear from the deprecation date; after the
sunset v1 answers 410 ``api_version_sunset`` except the root and the OpenAPI document; a sunset
under 12 months is refused."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, override_settings
from freezegun import freeze_time

from numo9.public_api.versioning import schedule
from tests.public_api_helpers import bearer, issue_key, org_and_owner

pytestmark = pytest.mark.django_db
API = "/api/public/v1"
PLAN = {"1": {"deprecated_at": "2027-06-01T00:00:00Z", "sunset": "2028-06-01T00:00:00Z"}}


@pytest.fixture
def plain() -> str:
    org, owner = org_and_owner()
    return issue_key(org, ["accounting:read"], created_by=owner)[1]


def test_version_header_on_every_response(plain: str) -> None:
    client = Client()
    for response in (
        client.get(f"{API}/"),
        client.get(f"{API}/credential", headers=bearer(plain)),
        client.get(f"{API}/organisation"),  # 401 problem
        client.get(f"{API}/no-such-thing", headers=bearer(plain)),  # 404 problem
        client.get(f"{API}/payroll-runs-unknown"),
    ):
        assert response["Numo9-Api-Version"] == "1", response.status_code
        assert "Deprecation" not in response and "Sunset" not in response


@override_settings(NUMO9_PUBLIC_API_DEPRECATION=PLAN)
def test_deprecation_and_sunset_headers_from_the_deprecation_date(plain: str) -> None:
    client = Client()
    with freeze_time("2027-05-31T23:59:00Z"):
        before = client.get(f"{API}/credential", headers=bearer(plain))
    assert "Deprecation" not in before
    with freeze_time("2027-07-01T12:00:00Z"):
        during = client.get(f"{API}/credential", headers=bearer(plain))
    assert during.status_code == 200
    assert during["Deprecation"] == f"@{int(dt.datetime(2027, 6, 1, tzinfo=dt.UTC).timestamp())}"
    assert during["Sunset"] == "Thu, 01 Jun 2028 00:00:00 GMT"
    assert during["Link"] == '<http://testserver/developers/changelog>; rel="deprecation"'


@override_settings(NUMO9_PUBLIC_API_DEPRECATION=PLAN)
def test_after_sunset_410_except_root_and_document(plain: str) -> None:
    client = Client()
    with freeze_time("2028-06-02T00:00:00Z"):
        gone = client.get(f"{API}/credential", headers=bearer(plain))
        root = client.get(f"{API}/")
        document = client.get(f"{API}/openapi.json")
    assert gone.status_code == 410
    body: dict[str, Any] = gone.json()
    assert body["code"] == "api_version_sunset" and "2028-06-01" in body["detail"]
    assert gone["Content-Type"].startswith("application/problem+json")
    assert gone["Sunset"] == "Thu, 01 Jun 2028 00:00:00 GMT"
    assert root.status_code == 200 and document.status_code == 200


@override_settings(
    NUMO9_PUBLIC_API_DEPRECATION={
        "1": {"deprecated_at": "2027-06-01T00:00:00Z", "sunset": "2027-12-01T00:00:00Z"}
    }
)
def test_less_than_12_months_notice_refused() -> None:
    with pytest.raises(ImproperlyConfigured):
        schedule()
