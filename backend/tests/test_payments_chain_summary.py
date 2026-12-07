"""D-08-T08 (API part) — the invoice page's chain pay link: status, URL, QR preview, views.
Acceptance (with the vitest of ChainPayLink): the link shown can be copied — it is the URL the
emails and the PDF carry, and its QR preview decodes to it.

Covers: GET online-payments answers chain {status active, url = the chain URL, qr_svg decoding to
it, views}; revoking the chain link → "revoked" (no URL), POST …/links/chain → a new active link
(audited); turned off for the invoice → "not_included"; paid → "paid"; Stripe disconnected →
"unavailable"; a draft → "none"; employee 403 on the POST.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.audit.models import AuditEvent
from numo9.payments.chain import chain_link, chain_url
from numo9.payments.disconnect import disconnect
from numo9.payments.preferences import set_pay_link
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.entitlement_helpers import package, subscribe
from tests.paylink_helpers import DAY, invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.qr_decode import decode, matrix_from_svg, strip_quiet_zone
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal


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


def chain(ctx: dict[str, Any], url: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = ctx["client"].get(url or ctx["url"]).json()["chain"]
    return body


def test_active_link_url_qr_and_revoke_reissue(ctx: dict[str, Any]) -> None:
    link = chain_link(ctx["invoice"])
    assert link is not None
    shown = chain(ctx)
    assert shown["status"] == "active" and shown["url"] == chain_url(link)
    assert decode(strip_quiet_zone(matrix_from_svg(shown["qr_svg"]))) == shown["url"]
    assert shown["views"] == 0
    revoked = ctx["client"].post(f"{ctx['url']}/links/{link.public_id}/revoke")
    assert revoked.status_code == 200
    assert chain(ctx) == {
        "status": "revoked",
        "url": None,
        "qr_svg": None,
        "views": 0,
        "last_viewed_at": None,
    }
    again = ctx["client"].post(f"{ctx['url']}/links/chain").json()["chain"]
    assert again["status"] == "active" and again["url"] not in (None, shown["url"])
    with org_context(ctx["org"]):
        assert AuditEvent.objects.filter(
            action="payments.paylink.created", meta__chain=True
        ).exists()


def test_other_states(ctx: dict[str, Any]) -> None:
    org, invoice = ctx["org"], ctx["invoice"]
    set_pay_link(org, False, invoice=invoice)
    assert chain(ctx)["status"] == "not_included"
    set_pay_link(org, None, invoice=invoice)
    with org_context(org):
        receive_payment(
            ctx["customer"],
            ctx["bank"],
            DAY,
            D("1130.00"),
            None,
            allocations=[(invoice, D("1130.00"))],
        )
    assert chain(ctx)["status"] == "paid"
    other = draft(ctx, [("1", "10.00", "sales.ON.standard")])
    draft_url = f"/api/v1/o/{org.public_id}/invoices/{other.public_id}/online-payments"
    assert chain(ctx, draft_url)["status"] == "none"
    disconnect(ctx["gateway"], ctx["owner"])
    assert chain(ctx, draft_url)["status"] == "unavailable"


def test_employee_cannot_issue(ctx: dict[str, Any]) -> None:
    from numo9.accounts.models import User
    from numo9.tenancy.models import OrganisationMember

    clerk = User.objects.create_user("clerk@maple.ca", name="Clerk")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    other = Client()
    other.force_login(clerk)
    assert other.post(f"{ctx['url']}/links/chain").status_code == 403
