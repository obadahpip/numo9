"""P-03-T10 (API) — the practice's service sales: ``GET /api/v1/practice/service-sales``.
Acceptance: the list equals the records.

Covers: Lakeview CPA has two purchases — Maple & Pine's paid T2 package (invoice, engagement) and
an expired bookkeeping checkout; the admin lists both, newest first, with status, totals and the
links (practice invoice in the billing organisation, engagement, no client bill when the client's
setting is off); ?status= filters; Kim (accountant, not assigned to Maple & Pine) sees the sales
but no link into organisations she can't open; a stranger gets 404.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.test import Client, override_settings

from numo9.accounts.models import User
from numo9.orgsettings.service import get_settings
from numo9.payments.checkout import start_checkout
from numo9.payments.models import ServicePurchase
from numo9.practice import catalogue
from numo9.tenancy.context import org_context, practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.shop_helpers import DAY, ShopWorld, checkout_event

pytestmark = pytest.mark.django_db
URL = "/api/v1/practice/service-sales"


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    FakeConnectGateway.reset()
    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def browser(user: User) -> Client:
    client = Client()
    client.force_login(user)
    return client


def test_the_list_equals_the_records() -> None:
    w = ShopWorld()
    with org_context(w.maple):
        row = get_settings(w.maple)
        row.service_purchase_bills = False
        row.save()
    paid = start_checkout(w.year_end, w.maple, w.ana)
    checkout_event(w, paid)
    expired = start_checkout(w.bookkeeping, w.maple, w.ana)
    checkout_event(w, expired, "expired")
    q = f"?practice={w.firm.public_id}"
    body = browser(w.admin_user).get(URL + q).json()
    with practice_context(w.firm):
        records = list(ServicePurchase.objects.order_by("-created_at", "-id"))
    assert body["count"] == 2
    assert [r["id"] for r in body["sales"]] == [str(p.public_id) for p in records]
    by_id = {r["id"]: r for r in body["sales"]}
    done, gone = by_id[str(paid.public_id)], by_id[str(expired.public_id)]
    paid.refresh_from_db()
    assert (done["status"], done["total"], done["organisation"]["name"]) == (
        "fulfilled",
        "2090.50",
        "Maple & Pine Supply Co.",
    )
    assert done["invoice"]["number"] == paid.invoice_number
    assert done["invoice"]["href"] == (
        f"/o/{w.books.public_id}/sales/invoices/{paid.invoice.public_id}"  # type: ignore[union-attr]
    )
    assert done["engagement"]["href"].startswith(f"/p/{w.firm.public_id}/engagements/")
    assert done["bill"] == {"outcome": "disabled", "number": "", "href": None}
    assert (gone["status"], gone["invoice"], gone["engagement"]) == ("expired", None, None)
    only = browser(w.admin_user).get(URL + q + "&status=expired").json()
    assert [r["id"] for r in only["sales"]] == [str(expired.public_id)]
    kim = browser(w.kim).get(URL + q).json()
    assert kim["count"] == 2
    assert kim["sales"][-1]["invoice"]["href"] is None  # Kim can't open the billing organisation
    stranger = User.objects.create_user("x@example.ca", password="x" * 12, name="X")
    assert browser(stranger).get(URL + q).status_code == 404
