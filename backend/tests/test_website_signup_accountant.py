"""Q-01-T15 — accountant sign-up funnel of the website: account → practice name + province →
verify email (A-02). Acceptance: completes; the practice is created free (no subscription, no
trial, no organisation)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.core import mail
from django.test import Client

from numo9.accounts.models import User
from numo9.entitlements.models import Subscription, TrialRegistry
from numo9.founding.models import AcquisitionAttribution
from numo9.tenancy.models import OrganisationMember, PracticeMember, PracticeRole

pytestmark = pytest.mark.django_db

API = "/_allauth/browser/v1"
PASSWORD = "correct horse battery 42"  # noqa: S105 — test credential


def signup(body: dict[str, Any]) -> Any:
    return Client().post(f"{API}/auth/signup", json.dumps(body), content_type="application/json")


def funnel(**overrides: str) -> dict[str, str]:
    body = {
        "path": "accountant",
        "name": "Dana Lee",
        "email": "dana@mapleleafcpa.ca",
        "password": PASSWORD,
        "practice_name": "Maple Leaf CPA",
        "province": "ON",
        "locale": "en-ca",
        "utm_source": "website",
    }
    body.update(overrides)
    return body


def test_funnel_creates_a_free_practice_with_its_province_and_sends_verification() -> None:
    response = signup(funnel())
    assert response.status_code == 401  # pending email verification (step 3)
    pending = [f["id"] for f in response.json()["data"]["flows"] if f.get("is_pending")]
    assert pending == ["verify_email"]
    user = User.objects.get(email="dana@mapleleafcpa.ca")
    member = PracticeMember.objects.get(user=user)
    assert member.role == PracticeRole.PRACTICE_ADMIN
    assert member.practice.name == "Maple Leaf CPA"
    assert member.practice.province == "ON"
    # free: no organisation, no subscription, no trial
    assert not OrganisationMember.objects.filter(user=user).exists()
    assert not Subscription.objects.unscoped(reason="test").exists()
    assert not TrialRegistry.objects.exists()
    attribution = AcquisitionAttribution.objects.get(practice=member.practice)
    assert attribution.utm_source == "website"
    assert len(mail.outbox) == 1 and "/verify/" in mail.outbox[0].body


def test_province_is_optional_for_the_app_signup_page() -> None:
    body = funnel()
    body.pop("province")
    assert signup(body).status_code == 401
    assert PracticeMember.objects.get().practice.province == ""


def test_unknown_province_is_refused_on_its_field() -> None:
    response = signup(funnel(province="ZZ"))
    assert response.status_code == 400
    assert {e.get("param") for e in response.json()["errors"]} == {"province"}
    assert not User.objects.exists()
