"""P-01-T17 — a practice's own Stripe Connect account (same service, owner = the practice), for
P-03. Acceptance: a practice can onboard.

Covers: a practice admin connects (Express account with the practice as owner, Account Session
secret, audit event in the practice), the account onboards (refresh → active, steps → methods);
a second connect returns the same account; the hosted link returns to /p/<practice>/settings/
payments; the practice's account is independent from a client organisation's; staff without
practice.payments.manage get 403; another practice → 404; no feature gate (practices are free);
refresh before connecting → 409.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.payments.models import PaymentGatewayAccount
from numo9.tenancy.models import Practice, PracticeMember
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connected_books

pytestmark = pytest.mark.django_db
BASE = "/api/v1/practice/payments/gateway"


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH, STRIPE_PUBLISHABLE_KEY="pk_test_1"):
        yield


def member(practice: Practice, email: str, role: str) -> Client:
    user = User.objects.create_user(email, password="x" * 12, name=email.split("@")[0])
    PracticeMember.objects.create(practice=practice, user=user, role=role)
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def ctx() -> dict[str, Any]:
    practice = Practice.objects.create(name="Lakeshore CPA")
    return {
        "practice": practice,
        "admin": member(practice, "pat@lakeshore.ca", "practice_admin"),
        "q": f"?practice={practice.public_id}",
    }


def test_a_practice_can_onboard(ctx: dict[str, Any]) -> None:
    admin, q, practice = ctx["admin"], ctx["q"], ctx["practice"]
    first = admin.get(f"{BASE}{q}").json()
    assert first["connected"] is False and first["steps"]["current"] == "connect"
    assert admin.post(f"{BASE}/refresh{q}").status_code == 409
    connected = admin.post(f"{BASE}/connect{q}")
    assert connected.status_code == 200
    body = connected.json()
    assert body["client_secret"].startswith("accs_secret_acct_")
    assert body["practice"]["name"] == "Lakeshore CPA" and body["gateway"]["status"] == "onboarding"
    gateway = PaymentGatewayAccount.objects.get(practice=practice)
    assert gateway.organisation is None and gateway.clearing_account is None
    create = [p for n, p in FakeConnectGateway.calls if n == "create_account"][0]
    assert create["metadata"]["numo9_owner_kind"] == "practice"
    assert create["business_name"] == "Lakeshore CPA"
    events = AuditEvent.objects.unscoped(reason="test: a practice's audit events")
    assert events.filter(action="payments.gateway.connected", practice=practice).count() == 1
    again = admin.post(f"{BASE}/connect{q}").json()
    assert again["gateway"]["account"] == body["gateway"]["account"]
    link = admin.post(f"{BASE}/onboarding-link{q}").json()
    assert link["url"].startswith("https://connect.stripe.com/")
    hosted = [p for n, p in FakeConnectGateway.calls if n == "create_account_link"][-1]
    assert hosted["return_url"].endswith(
        f"/p/{practice.public_id}/settings/payments?onboarding=done"
    )
    FakeConnectGateway.set_account("account_active", gateway.stripe_account_id)
    done = admin.post(f"{BASE}/refresh{q}").json()
    assert done["gateway"]["status"] == "active" and done["card"]["state"] == "active"
    assert done["steps"] == {"current": "methods", "done": ["connect", "verify"]}


def test_the_practice_account_is_separate_from_a_client_organisations(ctx: dict[str, Any]) -> None:
    books = connected_books()
    ctx["admin"].post(f"{BASE}/connect{ctx['q']}")
    accounts = set(PaymentGatewayAccount.objects.values_list("stripe_account_id", flat=True))
    assert len(accounts) == 2
    assert PaymentGatewayAccount.objects.get(organisation=books["org"]).practice is None


def test_permissions_and_isolation(ctx: dict[str, Any]) -> None:
    practice, q = ctx["practice"], ctx["q"]
    staff = member(practice, "acc@lakeshore.ca", "accountant")
    assert staff.get(f"{BASE}{q}").status_code == 403
    assert staff.post(f"{BASE}/connect{q}").status_code == 403
    other = Practice.objects.create(name="Other CPA")
    outsider = member(other, "boss@other.ca", "practice_admin")
    assert outsider.get(f"{BASE}{q}").status_code == 404
    assert Client().get(f"{BASE}{q}").status_code in (401, 403)
    assert not PaymentGatewayAccount.objects.filter(practice=practice).exists()
