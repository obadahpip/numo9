"""Y-02-T50 — sync acceptance (backend half): an invoice created in the app is revised on the web,
and the app's own endpoints show the revision.

1. The app (first-party OAuth bearer token of ``numo9-mobile``, ``X-Client``, ``X-Numo9-Org``)
   resolves the tax code, creates the invoice with an ``Idempotency-Key`` exactly as the send
   queue's ``invoice-draft`` job does, then approves it (online-only action) → number ``N``.
2. The owner revises it on the WEB (session cookie, ``If-Match`` with the detail's ``ETag``) —
   the D-03b revision API the web editor uses.
3. The app's detail endpoint now answers revision 1, ``N-1``, the new total; the list's
   ``revised`` tab (the app's "Revised" filter) counts and lists it, the row marked revised.

The app half (101 → 101-1 on screen after a pull to refresh or an ``invoice.revised`` push) is
``mobile/src/features/sales/__tests__/syncAcceptance.test.tsx``."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.test import Client

from numo9.tenancy.models import Organisation, OrganisationMember
from tests.auth_helpers import make_user
from tests.mobile_helpers import App, tokens
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db

EMAIL = "dana@refined.ca"


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    org: Organisation = books["org"]
    owner = make_user(EMAIL)
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    web = Client()
    web.force_login(owner)  # the web app's session
    app = App(tokens(EMAIL)["access_token"])  # the phone: bearer + X-Client
    return {
        **books,
        "app": app,
        "web": web,
        "base": f"/api/v1/o/{org.public_id}/invoices",
        "org_header": {"HTTP_X_NUMO9_ORG": str(org.public_id)},
    }


def _app_post(ctx: dict[str, Any], path: str, body: dict[str, Any], **headers: str) -> Any:
    return ctx["app"].post(path, body, **ctx["org_header"], **headers)


def _app_get(ctx: dict[str, Any], path: str, **params: str) -> Any:
    return ctx["app"].get(path, data=params, **ctx["org_header"])


def _create_and_approve_in_the_app(ctx: dict[str, Any]) -> dict[str, Any]:
    org = f"/api/v1/o/{ctx['org'].public_id}"
    resolved = _app_post(
        ctx,
        f"{org}/tax/resolve",
        {
            "side": "sales",
            "date": DAY.isoformat(),
            "contact": str(ctx["customers"]["ON"].public_id),
            "lines": [{"account": str(ctx["revenue"].public_id), "item": None}],
        },
    )
    assert resolved.status_code == 200, resolved.content
    code = resolved.json()["lines"][0]["tax_code"]["id"]
    body = {
        "customer": str(ctx["customers"]["ON"].public_id),
        "date": DAY.isoformat(),
        "due_date": None,
        "reference": "",
        "lines": [
            {
                "item": None,
                "description": "Brake service",
                "quantity": "10",
                "unit_price": "100.00",
                "discount_type": "none",
                "discount_value": "0",
                "account": str(ctx["revenue"].public_id),
                "tax_code": code,
            }
        ],
    }
    key = f"invoice-draft-{uuid.uuid4()}"
    created = _app_post(ctx, ctx["base"], body, HTTP_IDEMPOTENCY_KEY=key)
    assert created.status_code == 201, created.content
    # The send queue retries with the same key: the same invoice, never a second one.
    replay = _app_post(ctx, ctx["base"], body, HTTP_IDEMPOTENCY_KEY=key)
    assert replay.status_code in (200, 201) and replay.json()["id"] == created.json()["id"]
    invoice_id = created.json()["id"]
    approved = _app_post(ctx, f"{ctx['base']}/{invoice_id}/approve", {})
    assert approved.status_code == 200, approved.content
    return dict(approved.json())


def test_created_in_the_app_revised_on_the_web_shows_n_dash_1_in_the_app(
    ctx: dict[str, Any],
) -> None:
    invoice = _create_and_approve_in_the_app(ctx)
    number = invoice["number"]
    url = f"{ctx['base']}/{invoice['id']}"
    before = _app_get(ctx, url)
    assert before.status_code == 200
    assert (before.json()["number_display"], before.json()["revision"]) == (number, 0)
    assert before.json()["total"] == "1130.00"

    # The web revises it: session auth, If-Match = the detail's ETag (the web editor's path).
    web_detail = ctx["web"].get(url)
    lines = [
        {
            "description": line["description"],
            "quantity": "9",
            "unit_price": line["unit_price"],
            "account": line["account"]["id"],
            "tax_code": line["tax_code"]["id"],
        }
        for line in web_detail.json()["lines"]
    ]
    revised = ctx["web"].post(
        f"{url}/revisions",
        {"reason": "Nine hours, not ten", "lines": lines},
        content_type="application/json",
        headers={"If-Match": web_detail["ETag"]},
    )
    assert revised.status_code == 201, revised.content
    assert "HTTP_AUTHORIZATION" not in revised.wsgi_request.META  # really the session path

    # The app, on its next sync (refresh or invoice.revised push), reads N-1.
    after = _app_get(ctx, url)
    assert after.status_code == 200
    detail = after.json()
    assert (detail["number_display"], detail["revision"]) == (f"{number}-1", 1)
    assert detail["total"] == "1017.00"
    assert after["ETag"] != before["ETag"]

    listed = _app_get(ctx, ctx["base"], tab="revised").json()
    assert listed["count"] == 1
    (row,) = listed["results"]
    assert (row["id"], row["number_display"], row["revised"]) == (
        invoice["id"],
        f"{number}-1",
        True,
    )
    tabs = {tab["key"]: tab["count"] for tab in listed["tabs"]}
    assert tabs["revised"] == 1
    everything = _app_get(ctx, ctx["base"]).json()
    assert next(r for r in everything["results"] if r["id"] == invoice["id"])["revised"] is True
