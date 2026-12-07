"""Q-02-T03 — public lead endpoint ``POST /api/public/v1/leads/``.

Acceptance: bot submission rejected (honeypot → nothing stored; CAPTCHA refused → 400); 10 a
minute per client address (the 11th → 429 with Retry-After). Plus validation by type, CASL
consent stamping and the source fields.
"""

from __future__ import annotations

import datetime as dt
from typing import Any
from unittest import mock

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from numo9.audit.models import AuditEvent
from numo9.leads import consent
from numo9.leads.models import Lead
from numo9.security import captcha

pytestmark = pytest.mark.django_db

URL = "/api/public/v1/leads/"
SECRET = "test-captcha-secret"  # noqa: S105 — test value
POST = "numo9.security.captcha.requests.post"


def _contact(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": "contact",
        "name": "Dana Lee",
        "email": "Dana@MapleLeafCPA.ca",
        "province": "ON",
        "message": "We'd like to move 40 clients.",
        "website": "",
    }
    body.update(overrides)
    return body


def _post(body: dict[str, Any], ip: str = "203.0.113.7") -> Any:
    return APIClient().post(URL, body, format="json", REMOTE_ADDR=ip)


def test_contact_lead_is_stored_with_source_and_audited() -> None:
    response = _post(
        _contact(
            utm_source="google",
            utm_medium="cpc",
            utm_campaign="launch",
            referral_code="CPA-BC",
            referrer="https://www.example.com/list?email=a@b.ca",
            landing_path="/en/pricing?utm_source=google",
            locale="fr-CA",
        )
    )
    assert response.status_code == 202, response.content
    assert response.json() == {"status": "received"}
    lead = Lead.objects.get()
    assert (lead.type, lead.name, lead.email, lead.province) == (
        "contact",
        "Dana Lee",
        "dana@mapleleafcpa.ca",
        "ON",
    )
    assert (lead.utm_source, lead.utm_medium, lead.utm_campaign) == ("google", "cpc", "launch")
    assert lead.referral_code == "CPA-BC"
    assert lead.referrer == "https://www.example.com/list"  # query strings never stored
    assert lead.landing_path == "/en/pricing"
    assert lead.locale == "fr-ca"
    assert not lead.consent_marketing and lead.consent_at is None
    event = AuditEvent._base_manager.get(action="leads.lead.received")
    assert event.organisation_id is None
    assert event.meta["type"] == "contact" and event.meta["source"] == "google / cpc"
    assert "dana" not in str(event.meta).lower()  # no personal data in the audit entry


def test_honeypot_bot_gets_the_same_answer_and_nothing_is_stored() -> None:
    response = _post(_contact(website="https://spam.example"))
    assert response.status_code == 202
    assert response.json() == {"status": "received"}
    assert Lead.objects.count() == 0
    assert not AuditEvent._base_manager.filter(action="leads.lead.received").exists()


@override_settings(
    NUMO9_CAPTCHA_VERIFIER="numo9.security.captcha.turnstile", NUMO9_CAPTCHA_SECRET=SECRET
)
def test_captcha_required_and_verified_when_configured() -> None:
    answer = mock.Mock(status_code=200)
    answer.json.return_value = {"success": False, "error-codes": ["invalid-input-response"]}
    with mock.patch(POST, return_value=answer) as post:
        missing = _post(_contact())
        refused = _post(_contact(captcha="bot-token"))
    assert missing.status_code == 400 and missing.json()["code"] == "leads.captcha_failed"
    assert refused.status_code == 400 and refused.json()["code"] == "leads.captcha_failed"
    assert post.call_count == 1  # no token → no provider call
    _url, kwargs = post.call_args.args, post.call_args.kwargs
    assert _url == (captcha.TURNSTILE_URL,)
    assert kwargs["data"] == {
        "secret": SECRET,
        "response": "bot-token",
        "remoteip": "203.0.113.7",
    }
    assert Lead.objects.count() == 0
    answer.json.return_value = {"success": True}
    with mock.patch(POST, return_value=answer):
        accepted = _post(_contact(captcha="good-token"))
    assert accepted.status_code == 202
    assert Lead.objects.count() == 1


@override_settings(
    NUMO9_CAPTCHA_VERIFIER="numo9.security.captcha.hcaptcha", NUMO9_CAPTCHA_SECRET=SECRET
)
def test_hcaptcha_provider_outage_counts_as_not_verified() -> None:
    with mock.patch(POST, side_effect=OSError("down")):
        response = _post(_contact(captcha="token"))
    assert response.status_code == 400
    assert Lead.objects.count() == 0


def test_ten_a_minute_per_address_then_429() -> None:
    for i in range(10):
        assert _post(_contact(email=f"p{i}@example.ca")).status_code == 202
    blocked = _post(_contact(email="p11@example.ca"))
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "leads.rate_limited"
    assert 1 <= int(blocked["Retry-After"]) <= 60
    assert Lead.objects.count() == 10
    # another address is not affected
    assert _post(_contact(email="other@example.ca"), ip="198.51.100.9").status_code == 202


def test_invalid_submissions_count_towards_the_limit() -> None:
    for _ in range(10):
        assert _post({"type": "contact"}).status_code == 400
    assert _post(_contact()).status_code == 429


def test_rate_window_resets_after_a_minute() -> None:
    base = 1_800_000_000.0  # start of a minute
    with mock.patch("numo9.leads.spam._now", return_value=base):
        for i in range(10):
            _post(_contact(email=f"w{i}@example.ca"))
        assert _post(_contact()).status_code == 429
    with mock.patch("numo9.leads.spam._now", return_value=base + 60):
        assert _post(_contact()).status_code == 202


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({"type": "contact", "email": "a@b.ca"}, {"name", "message"}),
        ({"type": "demo", "email": "a@b.ca"}, {"name", "company", "province"}),
        ({"type": "partner", "email": "a@b.ca", "name": "P"}, {"company", "province"}),
        ({"type": "newsletter", "email": "a@b.ca"}, {"consent_newsletter"}),
        ({"type": "contact", "name": "x", "message": "y"}, {"email"}),
        ({"type": "phone", "email": "a@b.ca"}, {"type"}),
    ],
)
def test_required_fields_by_type(body: dict[str, Any], fields: set[str]) -> None:
    response = _post(body)
    assert response.status_code == 400
    assert set(response.json()) >= fields
    assert Lead.objects.count() == 0


def test_field_rules() -> None:
    yesterday = (timezone.localdate() - dt.timedelta(days=1)).isoformat()
    response = _post(
        _contact(
            type="demo",
            company="Birch Lane",
            phone="call me",
            preferred_date=yesterday,
            landing_path="https://evil.example/",
            consent_text_version="1999-v0",
            province="ZZ",
        )
    )
    assert response.status_code == 400
    body = response.json()
    assert {"phone", "preferred_date", "landing_path", "consent_text_version", "province"} <= set(
        body
    )


def test_demo_keeps_preferred_time_other_types_drop_it() -> None:
    tomorrow = timezone.localdate() + dt.timedelta(days=1)
    _post(
        _contact(
            type="demo",
            company="Birch Lane Bakery Ltd.",
            province="QC",
            phone="+1 (514) 555-0101",
            preferred_time="afternoon",
            preferred_date=tomorrow.isoformat(),
        )
    )
    _post(_contact(email="b@example.ca", preferred_time="morning"))
    demo, contact = Lead.objects.order_by("id")
    assert (demo.preferred_time, demo.preferred_date, demo.phone) == (
        "afternoon",
        tomorrow,
        "+1 (514) 555-0101",
    )
    assert (contact.preferred_time, contact.preferred_date) == ("", None)


def test_newsletter_consent_is_stamped_with_time_and_version() -> None:
    before = timezone.now()
    response = _post(
        {
            "type": "newsletter",
            "email": "alex@example.ca",
            "consent_newsletter": True,
            "consent_text_version": consent.CURRENT_VERSION,
        }
    )
    assert response.status_code == 202, response.content
    lead = Lead.objects.get()
    assert lead.consent_newsletter and not lead.consent_marketing
    assert lead.consent_at is not None and lead.consent_at >= before
    assert lead.consent_text_version == consent.CURRENT_VERSION


def test_optional_marketing_consent_defaults_to_current_version() -> None:
    _post(_contact(consent_marketing=True))
    lead = Lead.objects.get()
    assert lead.consent_marketing and lead.consent_text_version == consent.CURRENT_VERSION


def test_get_is_not_allowed() -> None:
    assert APIClient().get(URL).status_code == 405


def test_french_error_messages() -> None:
    response = APIClient().post(
        URL, {"type": "contact", "email": "a@b.ca"}, format="json", HTTP_ACCEPT_LANGUAGE="fr-CA"
    )
    assert response.status_code == 400
    assert "obligatoire" in str(response.json()["name"]).lower()


@override_settings(NUMO9_CAPTCHA_SECRET=SECRET)
def test_captcha_verifiers_unit() -> None:
    ok = mock.Mock(status_code=200)
    ok.json.return_value = {"success": True}
    with mock.patch(POST, return_value=ok) as post:
        assert captcha.hcaptcha("t", None) is True
        assert post.call_args.args == (captcha.HCAPTCHA_URL,)
        assert "remoteip" not in post.call_args.kwargs["data"]
        assert captcha.turnstile("", "203.0.113.1") is False  # empty token: no call
        assert post.call_count == 1
    broken = mock.Mock(status_code=500)
    with mock.patch(POST, return_value=broken):
        assert captcha.turnstile("t", None) is False
    with override_settings(NUMO9_CAPTCHA_SECRET=""):
        assert captcha.turnstile("t", None) is False


def test_rate_limit_message_in_french() -> None:
    client = APIClient()
    for _ in range(10):
        client.post(URL, {}, format="json", REMOTE_ADDR="192.0.2.50")
    response = client.post(
        URL, {}, format="json", REMOTE_ADDR="192.0.2.50", HTTP_ACCEPT_LANGUAGE="fr-CA"
    )
    assert response.status_code == 429
    assert response.json()["detail"].startswith("Trop de messages")
