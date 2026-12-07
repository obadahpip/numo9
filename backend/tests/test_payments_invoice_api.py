"""P-02-T15 (API part) — online payments and pay-link management on the organisation's invoice.

Covers: the list shows the invoice's online payments (status, masked method, the revision paid)
and the pending PAD amount; creating a link answers its URL once (the list shows only the hint);
revoking makes the public page say "revoked" (expired state); regenerating revokes the old token
and answers a new URL that works; audit events; 402 without the Accounting product; 403 without
sales.invoices.send for the link actions; tenant sweep of the routes.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.audit.models import AuditEvent
from numo9.payments.intents import prepare_intent
from numo9.payments.resolver import resolve
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.paylink_helpers import intent_event, invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = invoice_books()
    subscribe(books["org"], package("essentials", ["accounting"]))
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["url"] = (
        f"/api/v1/o/{books['org'].public_id}/invoices/{books['invoice'].public_id}/online-payments"
    )
    return books


def test_links_create_revoke_regenerate(ctx: dict[str, Any]) -> None:
    client, url = ctx["client"], ctx["url"]
    made = client.post(f"{url}/links", {"allow_partial": True}, content_type="application/json")
    assert made.status_code == 201
    body = made.json()
    token = body["url"].rsplit("/pay/", 1)[1]
    assert (
        body["link"]["hint"] == token[-4:]
        and body["link"]["active"]
        and body["link"]["allow_partial"]
    )
    listed = client.get(url).json()
    assert listed["available"] is True and token not in str(listed)
    assert resolve(token).payable
    link_id = body["link"]["id"]
    revoked = client.post(f"{url}/links/{link_id}/revoke").json()
    assert revoked["link"]["active"] is False and revoked["url"] is None
    page = Client().get(f"/api/v1/public/pay/{token}").json()
    assert page["state"] == "revoked" and page["invoice"] is None
    again = client.post(f"{url}/links", {}, content_type="application/json").json()
    fresh = client.post(f"{url}/links/{again['link']['id']}/regenerate").json()
    new_token = fresh["url"].rsplit("/pay/", 1)[1]
    assert resolve(again["url"].rsplit("/pay/", 1)[1]).state == "revoked"
    assert resolve(new_token).payable
    with org_context(ctx["org"]):
        actions = set(
            AuditEvent.objects.filter(action__startswith="payments.paylink.").values_list(
                "action", flat=True
            )
        )
    assert actions == {
        "payments.paylink.created",
        "payments.paylink.revoked",
        "payments.paylink.regenerated",
    }


def test_payments_and_pending(ctx: dict[str, Any]) -> None:
    made = ctx["client"].post(f"{ctx['url']}/links", {}, content_type="application/json").json()
    payment, _s = prepare_intent(resolve(made["url"].rsplit("/pay/", 1)[1]))
    intent_event(ctx, payment, "processing")
    body = ctx["client"].get(ctx["url"]).json()
    [row] = body["payments"]
    assert (row["status"], row["amount"], row["method_detail"]) == (
        "processing",
        "1130.00",
        "Td Canada Trust •••• 6789",
    )
    assert row["revision"] == ctx["invoice"].current_revision.number_display
    assert body["pending"] == {"count": 1, "amount": "1130.00"}


def test_gates_and_permissions(ctx: dict[str, Any]) -> None:
    from numo9.accounts.models import User
    from numo9.entitlements.models import Subscription
    from numo9.tenancy.models import OrganisationMember

    clerk = User.objects.create_user("clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    other = Client()
    other.force_login(clerk)
    assert other.post(f"{ctx['url']}/links", {}, content_type="application/json").status_code == 403
    with org_context(ctx["org"]):
        current = Subscription.objects.get()
        current.package = package("payroll_only", ["payroll"])
        current.save()
    assert ctx["client"].get(ctx["url"]).status_code == 402


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.payments_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
    assert len(results) == 32  # + P-03 shop / sales, P-05 refunds & disputes, D-08-T06 settings
