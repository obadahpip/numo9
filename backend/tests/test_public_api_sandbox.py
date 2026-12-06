"""W-01-T29 — a developer's sandbox organisation from the U-07 demo seed, with a test-mode key:
created in under 10 seconds (a clone of the prebuilt demo template), the developer is its owner,
the n9_test_ key works there with sample data and nowhere else, live keys never work there, one
sandbox per developer, created from Settings › Developers."""

from __future__ import annotations

import time
from typing import Any

import pytest
from django.test import Client

from numo9.demo.cloning import template_for
from numo9.public_api.models import ApiKey, KeyMode
from numo9.public_api.sandbox import create_sandbox, is_sandbox
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.public_api_helpers import bearer, issue_key, org_and_owner

pytestmark = pytest.mark.django_db
API = "/api/public/v1"


@pytest.fixture
def developer() -> dict[str, Any]:
    org, owner = org_and_owner()
    template_for()  # the platform's prebuilt demo template (built once, like in production)
    return {"org": org, "user": owner}


def test_sandbox_created_in_under_10_seconds_with_a_test_key(developer: dict[str, Any]) -> None:
    started = time.monotonic()
    made = create_sandbox(developer["user"], developer["org"])
    elapsed = time.monotonic() - started
    print(f"sandbox created in {elapsed:.2f} s")
    assert elapsed < 10, f"sandbox took {elapsed:.2f} s"
    sandbox = made.organisation
    assert made.created and sandbox.is_demo and is_sandbox(sandbox)
    assert not is_sandbox(developer["org"])
    assert OrganisationMember.objects.filter(
        organisation=sandbox, user=developer["user"], role="owner"
    ).exists()
    assert made.plain_key is not None and made.plain_key.startswith("n9_test_")
    assert made.key.mode == KeyMode.TEST

    client = Client()
    me = client.get(f"{API}/credential", headers=bearer(made.plain_key))
    assert me.status_code == 200, me.content
    assert me.json()["mode"] == "test"
    assert me.json()["organisation"]["id"] == str(sandbox.public_id)
    contacts = client.get(f"{API}/contacts", headers=bearer(made.plain_key))
    assert contacts.status_code == 200 and contacts.json()["data"]  # the demo's sample data

    # a live key never works on a sandbox
    with org_context(sandbox):
        _live, live_plain = ApiKey.issue(
            sandbox, name="Live", scopes=["accounting:read"], mode=KeyMode.LIVE
        )
    assert client.get(f"{API}/credential", headers=bearer(live_plain)).status_code == 401
    # and a test key never works on a real organisation
    _test, test_plain = issue_key(developer["org"], ["accounting:read"], mode=KeyMode.TEST)
    assert client.get(f"{API}/credential", headers=bearer(test_plain)).status_code == 401


def test_one_sandbox_per_developer(developer: dict[str, Any]) -> None:
    first = create_sandbox(developer["user"], developer["org"])
    again = create_sandbox(developer["user"], developer["org"])
    assert not again.created and again.organisation.pk == first.organisation.pk
    assert again.plain_key is None  # keys are shown once


def test_sandbox_from_settings(developer: dict[str, Any]) -> None:
    browser = Client()
    browser.force_login(developer["user"])
    url = f"/api/v1/o/{developer['org'].public_id}/developers/sandbox"
    assert browser.get(url).status_code == 404
    made = browser.post(url)
    assert made.status_code == 201, made.content
    assert made.json()["key"].startswith("n9_test_")
    again = browser.post(url)
    assert again.status_code == 200 and again.json()["key"] is None
    assert again.json()["organisation"] == made.json()["organisation"]
    assert browser.get(url).json()["organisation"]["id"] == made.json()["organisation"]["id"]
