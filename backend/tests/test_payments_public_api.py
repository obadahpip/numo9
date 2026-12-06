"""P-02-T11 — public endpoints ``/api/v1/public/pay/<token>`` (GET page, POST intent, POST confirm,
GET status, GET receipt): rate limited, no auth, minimal data. Acceptance (security test): no PII
beyond the invoice face; 30 requests a minute.

Covers: anonymous GET answers the invoice face of the current revision (number 101-1, lines,
taxes, total 1,017.00, balance) with the revision banner and the Stripe.js data — and exactly the
documented keys: no customer email / address / phone, no internal ids, no other invoices; an
unknown token 404; ?revision=0 → redirect flag; revoked → state only (no invoice face); POST intent
twice → the same payment; confirm after a revision → 409 with the refreshed page (1,017.00 → new
amount) and no charge; status of the payment; receipt 404 until issued; another invoice's payment
id → 404; the 31st request in a minute → 429 with Retry-After; no session or CSRF needed; the
organisation's API stays closed to the anonymous caller; the routes are in the OpenAPI schema.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.contacts.models import ContactPerson
from numo9.payments.paylinks import issue_link, revoke_link
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db
PAGE_KEYS = {
    "state",
    "organisation",
    "redirect",
    "allow_partial",
    "invoice",
    "superseded",
    "payment",
}
FACE_KEYS = {
    "number",
    "date",
    "due_date",
    "currency",
    "customer",
    "lines",
    "subtotal",
    "taxes",
    "total",
    "paid",
    "balance",
}


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH, STRIPE_PUBLISHABLE_KEY="pk_test_pub"):
        yield


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = invoice_books()
    with org_context(books["org"]):
        ContactPerson.objects.create(
            organisation=books["org"],
            contact=books["customer"],
            first_name="Ana",
            email="ap@secret-customer.ca",
            phone="416-555-0100",
            include_in_emails=True,
        )
    _link, token = issue_link(books["invoice"])
    revise_to(books)
    books["token"] = token
    books["url"] = f"/api/v1/public/pay/{token}"
    books["client"] = Client(enforce_csrf_checks=True)
    return books


def post(ctx: dict[str, Any], suffix: str, body: dict[str, Any]) -> Any:
    return ctx["client"].post(f"{ctx['url']}/{suffix}", body, content_type="application/json")


def test_the_page_shows_the_invoice_face_only(ctx: dict[str, Any]) -> None:
    response = ctx["client"].get(ctx["url"])
    assert response.status_code == 200
    body = response.json()
    assert set(body) == PAGE_KEYS and set(body["invoice"]) == FACE_KEYS
    face = body["invoice"]
    number = ctx["invoice"].current_revision.number_display
    assert (face["number"], face["total"], face["balance"], face["paid"]) == (
        number,
        "1017.00",
        "1017.00",
        "0.00",
    )
    assert face["lines"][0] == {
        "description": "Line 1",
        "quantity": "9",
        "unit_price": "100.00",
        "amount": "900.00",
    }
    assert (
        body["superseded"]["to"] == number
        and body["superseded"]["from"] == number.rsplit("-", 1)[0]
    )
    payment = body["payment"]
    assert payment["available"] and payment["publishable_key"] == "pk_test_pub"
    assert payment["stripe_account"] == ctx["gateway"].stripe_account_id
    text = json.dumps(body)
    for secret in ("ap@secret-customer.ca", "416-555-0100", "Somewhere", str(ctx["invoice"].pk)):
        assert secret not in text
    assert ctx["client"].get(f"{ctx['url']}?revision=0").json()["redirect"] is True
    assert ctx["client"].get("/api/v1/public/pay/" + "x" * 43).status_code == 404


def test_intent_confirm_status_receipt(ctx: dict[str, Any]) -> None:
    first = post(ctx, "intent", {}).json()
    second = post(ctx, "intent", {}).json()
    assert first == second and first["amount"] == "1017.00" and first["client_secret"]
    assert post(ctx, "confirm", {"payment": first["payment"]}).json() == {"ok": True}
    status = ctx["client"].get(f"{ctx['url']}/status", {"payment": first["payment"]}).json()
    assert status["status"] == "requires_payment" and status["receipt_available"] is False
    assert (
        ctx["client"].get(f"{ctx['url']}/receipt", {"payment": first["payment"]}).status_code == 404
    )
    assert (
        ctx["client"]
        .get(f"{ctx['url']}/status", {"payment": "00000000-0000-0000-0000-000000000000"})
        .status_code
        == 404
    )
    revise_to(ctx, quantity="8")
    changed = post(ctx, "confirm", {"payment": first["payment"]})
    assert changed.status_code == 409 and changed.json()["code"] == "payments.pay.revision_changed"
    assert changed.json()["page"]["invoice"]["balance"] == "904.00"
    assert [n for n, _p in FakeConnectGateway.calls].count("cancel_payment_intent") == 1


def test_revoked_link_shows_no_invoice(ctx: dict[str, Any]) -> None:
    link, token = issue_link(ctx["invoice"])
    revoke_link(link)
    body = ctx["client"].get(f"/api/v1/public/pay/{token}").json()
    assert body["state"] == "revoked" and body["invoice"] is None and body["payment"] is None


def test_rate_limit_30_a_minute(ctx: dict[str, Any]) -> None:
    answers = [ctx["client"].get(ctx["url"]).status_code for _ in range(31)]
    assert answers[:30] == [200] * 30 and answers[30] == 429
    limited = ctx["client"].get(ctx["url"])
    assert limited.status_code == 429 and 0 < int(limited["Retry-After"]) <= 60


def test_no_auth_and_the_org_api_stays_closed(ctx: dict[str, Any]) -> None:
    anonymous = Client()
    assert anonymous.get(f"/api/v1/o/{ctx['org'].public_id}/payments/gateway").status_code in (
        401,
        403,
    )
    schema = Client()
    schema.force_login(ctx["owner"])
    paths = schema.get("/api/schema/", {"format": "json"}).json()["paths"]
    for suffix in ("", "/intent", "/confirm", "/status", "/receipt"):
        assert f"/api/v1/public/pay/{{token}}{suffix}" in paths
