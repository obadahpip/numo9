"""P-01-T04 — ``OrgPaymentGateway`` + ``StripeConnectGateway``. Acceptance: a test-mode account is
created and stored.

The real ``stripe`` SDK is exercised against mocked Stripe HTTP (``responses``; recorded-shape
account objects in ``fixtures/stripe_connect``) — no live Stripe is reachable here, so these tests
prove the requests Numo9 sends and what it stores, not Stripe itself:

- ``connect`` creates an Express account (country CA, capabilities card_payments / transfers /
  acss_debit_payments, business name, owner metadata, Idempotency-Key ``numo9-connect-<row>``),
  stores ``acct_…`` with its status (onboarding, requirements) in test mode;
- connecting again (double click, second tab) returns the same row without calling Stripe; a
  creation retried after Stripe was unreachable resends the same idempotency key;
- embedded onboarding (Account Session with the onboarding component), hosted Account Link,
  Express login link, ``refresh`` (onboarding → active) and the Standard OAuth alternative;
- Stripe errors: a refusal is ``GatewayError`` (reachable), a 5xx or connection error is
  ``reachable=False``; no gateway configured → 503 ``payments.unavailable``.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from urllib.parse import parse_qs

import pytest
import responses
from django.test import override_settings

from numo9.payments.errors import GatewayError, PaymentsUnavailable
from numo9.payments.gateway import StripeConnectGateway, get_gateway
from numo9.payments.models import PaymentGatewayAccount
from numo9.payments.onboarding import (
    active_gateway,
    connect,
    connect_standard,
    dashboard_link,
    onboarding_link,
    onboarding_session,
    refresh,
)
from numo9.tenancy.models import Organisation, Practice
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, fixture, owned_org

pytestmark = pytest.mark.django_db
API = "https://api.stripe.com"
KEY = "sk_test_" + "x" * 24  # a test placeholder (not a key)


@pytest.fixture
def stripe_http() -> Iterator[responses.RequestsMock]:
    with (
        override_settings(
            STRIPE_SECRET_KEY=KEY,
            NUMO9_CONNECT_GATEWAY="",
            STRIPE_API_BASE="",
            NUMO9_STRIPE_NETWORK_RETRIES=0,
        ),
        responses.RequestsMock(assert_all_requests_are_fired=False) as mock,
    ):
        yield mock


def form(call: responses.Call) -> dict[str, list[str]]:
    body = call.request.body
    text = body.decode() if isinstance(body, bytes) else str(body or "")
    return parse_qs(text)


def test_connect_creates_and_stores_a_test_mode_express_account(
    stripe_http: responses.RequestsMock,
) -> None:
    org, owner = owned_org()
    stripe_http.post(f"{API}/v1/accounts", json=fixture("account_new"))
    row = connect(org, owner)
    assert len(stripe_http.calls) == 1
    call = stripe_http.calls[0]
    sent = form(call)
    assert sent["type"] == ["express"] and sent["country"] == ["CA"]
    for capability in ("card_payments", "transfers", "acss_debit_payments"):
        assert sent[f"capabilities[{capability}][requested]"] == ["true"]
    assert sent["business_profile[name]"] == ["Maple & Pine Supply Co."]
    assert sent["metadata[numo9_owner]"] == [str(org.public_id)]
    assert sent["metadata[numo9_owner_kind]"] == ["organisation"]
    assert sent["email"] == [owner.email]
    assert call.request.headers["Idempotency-Key"] == f"numo9-connect-{row.public_id}"
    assert call.request.headers["Authorization"] == f"Bearer {KEY}"
    assert "Stripe-Account" not in call.request.headers  # created on the platform
    stored = PaymentGatewayAccount.objects.get(pk=row.pk)
    assert stored.stripe_account_id == "acct_1QmapleTEST0001"
    assert (stored.mode, stored.topology, stored.status) == ("test", "express", "onboarding")
    assert "individual.dob.day" in stored.currently_due
    assert stored.capabilities["card_payments"] == "inactive"
    assert stored.created_by == owner and stored.status_synced_at is not None
    assert active_gateway(organisation=org) == stored


def test_connecting_again_returns_the_same_account(stripe_http: responses.RequestsMock) -> None:
    org, owner = owned_org()
    stripe_http.post(f"{API}/v1/accounts", json=fixture("account_new"))
    first = connect(org, owner)
    second = connect(org, owner)
    assert first.pk == second.pk and len(stripe_http.calls) == 1
    assert PaymentGatewayAccount.objects.filter(organisation=org).count() == 1


def test_a_retried_creation_resends_the_same_idempotency_key() -> None:
    org, owner = owned_org()
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        FakeConnectGateway.unreachable = True
        with pytest.raises(GatewayError) as failed:
            connect(org, owner)
        assert failed.value.reachable is False and failed.value.status_code == 503
        row = PaymentGatewayAccount.objects.get(organisation=org)
        assert row.stripe_account_id == ""
        FakeConnectGateway.unreachable = False
        again = connect(org, owner)
    keys = [params["idempotency_key"] for name, params in FakeConnectGateway.calls]
    assert keys == [f"numo9-connect-{row.public_id}"] * 2
    assert again.pk == row.pk and again.stripe_account_id.startswith("acct_")


def test_onboarding_session_link_login_and_refresh(stripe_http: responses.RequestsMock) -> None:
    org, owner = owned_org()
    stripe_http.post(f"{API}/v1/accounts", json=fixture("account_new"))
    row = connect(org, owner)
    stripe_http.post(
        f"{API}/v1/account_sessions",
        json={"object": "account_session", "client_secret": "accs_secret_abc", "expires_at": 1},
    )
    assert onboarding_session(row) == "accs_secret_abc"
    sent = form(stripe_http.calls[-1])
    assert sent["account"] == ["acct_1QmapleTEST0001"]
    assert sent["components[account_onboarding][enabled]"] == ["true"]
    stripe_http.post(
        f"{API}/v1/account_links",
        json={"object": "account_link", "url": "https://connect.stripe.com/setup/e/x"},
    )
    url = onboarding_link(row, refresh_url="https://app/r", return_url="https://app/done")
    assert url == "https://connect.stripe.com/setup/e/x"
    assert form(stripe_http.calls[-1])["type"] == ["account_onboarding"]
    stripe_http.post(
        f"{API}/v1/accounts/acct_1QmapleTEST0001/login_links",
        json={"object": "login_link", "url": "https://connect.stripe.com/express/x"},
    )
    assert dashboard_link(row) == "https://connect.stripe.com/express/x"
    stripe_http.get(f"{API}/v1/accounts/acct_1QmapleTEST0001", json=fixture("account_active"))
    refreshed = refresh(row)
    assert refreshed.status == "active" and refreshed.charges_enabled and refreshed.payouts_enabled
    assert refreshed.currently_due == []


def test_standard_account_by_oauth(stripe_http: responses.RequestsMock) -> None:
    org, owner = owned_org()
    stripe_http.post(
        "https://connect.stripe.com/oauth/token",
        json={
            "stripe_user_id": "acct_1QstdTEST00002",
            "token_type": "bearer",
            "scope": "read_write",
        },
    )
    stripe_http.get(
        f"{API}/v1/accounts/acct_1QstdTEST00002",
        json=fixture("account_active") | {"id": "acct_1QstdTEST00002", "type": "standard"},
    )
    row = connect_standard(org, "ac_code123", owner)
    assert form(stripe_http.calls[0])["code"] == ["ac_code123"]
    assert (row.topology, row.stripe_account_id, row.status) == (
        "standard",
        "acct_1QstdTEST00002",
        "active",
    )


def test_a_practice_connects_the_same_way(stripe_http: responses.RequestsMock) -> None:
    practice = Practice.objects.create(name="Lakeshore CPA")
    stripe_http.post(
        f"{API}/v1/accounts", json=fixture("account_new") | {"id": "acct_1QpracticeT0001"}
    )
    row = connect(practice, None, email="admin@lakeshore.ca")
    assert row.practice == practice and row.organisation is None
    assert form(stripe_http.calls[0])["metadata[numo9_owner_kind]"] == ["practice"]
    assert active_gateway(practice=practice) == row


def test_stripe_errors(stripe_http: responses.RequestsMock) -> None:
    gateway = StripeConnectGateway()
    stripe_http.get(
        f"{API}/v1/accounts/acct_missing",
        status=404,
        json={"error": {"type": "invalid_request_error", "message": "No such account"}},
    )
    with pytest.raises(GatewayError) as refused:
        gateway.retrieve_account("acct_missing")
    assert refused.value.reachable and "No such account" in refused.value.reason
    assert refused.value.status_code == 502
    stripe_http.get(
        f"{API}/v1/accounts/acct_down",
        status=500,
        json={"error": {"type": "api_error", "message": "Internal"}},
    )
    with pytest.raises(GatewayError) as down:
        gateway.retrieve_account("acct_down")
    assert down.value.reachable is False


def test_no_gateway_configured_is_503() -> None:
    with (
        override_settings(STRIPE_SECRET_KEY="", NUMO9_CONNECT_GATEWAY=""),
        pytest.raises(PaymentsUnavailable) as error,
    ):
        get_gateway()
    assert error.value.status_code == 503
    assert json.loads(json.dumps(error.value.get_codes())) == "payments.unavailable"


def test_the_owner_must_be_an_organisation_or_a_practice() -> None:
    with pytest.raises(TypeError):
        active_gateway()
    with pytest.raises(TypeError):
        active_gateway(organisation=Organisation(), practice=Practice())
