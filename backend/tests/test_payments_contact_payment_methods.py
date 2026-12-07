"""P-04-T10 (API part) — the contact's "Payment method on file" and the invoice's collection.

Covers: GET payment-methods → available, methods (PAD, card), the mandates shown (method, status,
bank, last 4 — no Stripe or bank ids), the contact's auto-collect setting and its collections;
POST setup-link → a setup link (URL once; emailed unless email=false) listed as setup_pending;
POST …/<id>/remove → detached at Stripe, "removed", the contact's auto-collect turned off, audited;
the payment_method.detached event that follows changes nothing more; the invoice's online-payments
summary shows its collection; employee 403 on the actions; tenant sweep of the routes.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.audit.models import AuditEvent
from numo9.notifications.models import EmailMessage
from numo9.payments.autocollect import schedule
from numo9.payments.preferences import collects, set_auto_collect
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.mandate_helpers import deliver, mandate_books, set_up_mandate
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def test_panel_setup_link_and_remove() -> None:
    books = mandate_books()
    org, customer = books["org"], books["customer"]
    subscribe(org, package("essentials", ["accounting"]))
    mandate = set_up_mandate(books)
    set_auto_collect(org, True, contact=customer)
    invoice = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    schedule(invoice, dt.date(2026, 6, 1))
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{org.public_id}/contacts/{customer.public_id}/payment-methods"
    body = client.get(url).json()
    assert body["available"] is True and body["methods"] == ["acss_debit", "card"]
    [shown] = body["mandates"]
    assert (shown["method"], shown["status"], shown["bank_name"], shown["display_last4"]) == (
        "acss_debit",
        "active",
        "Td Canada Trust",
        "6789",
    )
    assert mandate.payment_method_id not in str(body) and "cus_" not in str(body)
    assert body["auto_collect"]["effective"] is True
    assert body["collections"][0]["status"] == "scheduled"
    made = client.post(f"{url}/setup-link", {"email": False}, content_type="application/json")
    assert made.status_code == 201 and "/mandate/" in made.json()["url"]
    assert [m["status"] for m in made.json()["mandates"]] == ["setup_pending", "active"]
    with org_context(org):
        assert not EmailMessage.objects.filter(kind="payments.mandate_setup").exists()
    removed = client.post(f"{url}/{mandate.public_id}/remove").json()
    statuses = {m["id"]: m["status"] for m in removed["mandates"]}
    assert statuses[str(mandate.public_id)] == "removed"
    assert (
        "detach_payment_method",
        {
            "account": books["gateway"].stripe_account_id,
            "payment_method": mandate.payment_method_id,
        },
    ) in FakeConnectGateway.calls
    assert removed["auto_collect"]["effective"] is False and not collects(invoice)
    with org_context(org):
        assert AuditEvent.objects.filter(action="payments.mandate.removed").count() == 1
    deliver(books, "payment_method.detached", {"id": mandate.payment_method_id})
    with org_context(org):
        mandate.refresh_from_db()
        assert AuditEvent.objects.filter(action="payments.mandate.revoked").count() == 0
    assert mandate.status == "removed"
    invoice_url = f"/api/v1/o/{org.public_id}/invoices/{invoice.public_id}/online-payments"
    assert client.get(invoice_url).json()["collection"]["status"] == "scheduled"


def test_employee_cannot_act() -> None:
    from numo9.accounts.models import User
    from numo9.tenancy.models import OrganisationMember

    books = mandate_books()
    org = books["org"]
    subscribe(org, package("essentials", ["accounting"]))
    clerk = User.objects.create_user("clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="employee")
    client = Client()
    client.force_login(clerk)
    url = f"/api/v1/o/{org.public_id}/contacts/{books['customer'].public_id}/payment-methods"
    assert client.post(f"{url}/setup-link", {}, content_type="application/json").status_code == 403


def test_tenant_sweep() -> None:
    results = run_sweep(urlconf="tests.payments_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
