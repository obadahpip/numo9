"""W-01-T09 — rate limits per credential and per organisation (S-06 token buckets): every
response carries ``RateLimit-Limit`` / ``-Remaining`` / ``-Reset`` / ``-Policy``; beyond the
limit **429** ``rate_limited`` problem+json with ``Retry-After``; the organisation's bucket is
shared by its credentials and not by other organisations; a package can set its own limit."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client

from numo9.scale.ratelimit import MemoryBuckets, set_buckets
from tests.entitlement_helpers import package, subscribe
from tests.public_api_helpers import bearer, issue_key, org_and_owner

pytestmark = pytest.mark.django_db

URL = "/api/public/v1/credential"


@pytest.fixture(autouse=True)
def fresh_buckets() -> Iterator[MemoryBuckets]:
    store = MemoryBuckets()
    set_buckets(store)
    yield store
    set_buckets(None)


def _get(plain: str) -> Any:
    return Client().get(URL, headers=bearer(plain))


def test_headers_on_every_response_and_429_beyond_the_key_limit(settings: Any) -> None:
    settings.NUMO9_PUBLIC_API_KEY_RATE_PER_MINUTE = 60
    settings.NUMO9_PUBLIC_API_KEY_BURST = 3
    org, _ = org_and_owner()
    _key, plain = issue_key(org)
    remaining = []
    for _ in range(3):
        response = _get(plain)
        assert response.status_code == 200
        assert response["RateLimit-Limit"] == "60"
        assert response["RateLimit-Policy"] == "60;w=60;burst=3"
        assert int(response["RateLimit-Reset"]) >= 1
        remaining.append(int(response["RateLimit-Remaining"]))
    assert remaining == [2, 1, 0]
    limited = _get(plain)
    assert limited.status_code == 429
    assert limited["Content-Type"] == "application/problem+json"
    body = limited.json()
    assert body["code"] == "rate_limited" and body["retry_after"] == 1
    assert limited["Retry-After"] == "1" and limited["RateLimit-Remaining"] == "0"
    # Another key of the same organisation has its own bucket.
    _other, other_plain = issue_key(org)
    assert _get(other_plain).status_code == 200


def test_organisation_bucket_shared_by_its_credentials_only(settings: Any) -> None:
    settings.NUMO9_PUBLIC_API_ORG_RATE_PER_MINUTE = 60
    settings.NUMO9_PUBLIC_API_ORG_BURST = 2
    org, _ = org_and_owner()
    other, _ = org_and_owner("Other Co.", "eve@other.ca")
    _a, first = issue_key(org)
    _b, second = issue_key(org)
    _c, outsider = issue_key(other)
    assert _get(first).status_code == 200
    assert _get(second).status_code == 200
    assert _get(first).status_code == 429
    assert _get(second).status_code == 429
    assert _get(outsider).status_code == 200


def test_package_limit_and_switch_off(settings: Any) -> None:
    org, _ = org_and_owner()
    plan = package("w01_api", ["accounting"])
    plan.limits = {"public_api_requests_per_minute": 120, "public_api_burst": 1}
    plan.save()
    subscribe(org, plan)
    _key, plain = issue_key(org)
    first = _get(plain)
    assert first.status_code == 200 and first["RateLimit-Policy"] == "120;w=60;burst=1"
    assert _get(plain).status_code == 429
    settings.NUMO9_PUBLIC_API_RATE_LIMIT_ENABLED = False
    off = _get(plain)
    assert off.status_code == 200 and "RateLimit-Limit" not in off


def test_store_down_lets_calls_through() -> None:
    class Broken:
        def take(self, *args: Any) -> Any:
            raise ConnectionError("redis down")

    set_buckets(Broken())
    org, _ = org_and_owner()
    _key, plain = issue_key(org)
    assert _get(plain).status_code == 200
