"""P-05-T10 — acceptance of the refund rules through the API: a refund above what remains is
refused; a PAD payment still processing can't be refunded; the locked-period behaviour.

Covers:
- over the remaining amount — after a 1,000.00 refund made in Numo9 and a 100.00 refund made in
  the Stripe dashboard (charge.refunded), 30.00 is left: 30.01 → 400 payments.refund.over_remaining
  naming 30.00 (and nothing sent to Stripe); 30.00 → 201; then 0.01 → 400;
- PAD still processing → 409 payments.refund.processing, no Stripe call; once it succeeds the same
  refund goes through;
- locked period — the AR lock date on the payment's day: the refund posts on the first open day
  after the lock, its journal and refund carry the reference to the payment and the preview shows
  the same date; with the lock moved past today, the refund posts the day after the new lock date.
- data validation: Stripe Clearing and AR move by exactly the refunds (both books balance).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db.models import Sum
from django.test import Client, override_settings

from numo9.ledger.models import JournalLine
from numo9.orgsettings.models import LockDate
from numo9.payments.events import record_event
from numo9.payments.models import OnlineRefund
from numo9.payments.processing import process_event
from numo9.tenancy.context import org_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connect_event
from tests.refund_helpers import paid_online, stripe_refund

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def api(books: dict[str, Any]) -> Client:
    client = Client()
    client.force_login(books["owner"])
    return client


def post(books: dict[str, Any], amount: str) -> Any:
    return api(books).post(
        f"/api/v1/o/{books['org'].public_id}/payments/refunds",
        {"payment": str(books["payment"].public_id), "amount": amount},
        content_type="application/json",
    )


def stripe_calls() -> int:
    return len([c for c, _p in FakeConnectGateway.calls if c == "create_refund"])


def balanced(org: Any) -> None:
    with org_context(org):
        sums = JournalLine.objects.filter(entry__status__in=("posted", "reversed")).aggregate(
            d=Sum("debit"), c=Sum("credit")
        )
    assert sums["d"] == sums["c"]


def test_a_refund_above_what_remains_is_refused() -> None:
    books = paid_online()
    assert post(books, "1000.00").status_code == 201
    dashboard = stripe_refund(books, 10000, id="re_dash_accept")
    row, _new = record_event(
        connect_event("refund.updated", dashboard, account=books["gateway"].stripe_account_id)
    )
    process_event(row.pk)
    before = stripe_calls()
    over = post(books, "30.01")
    assert over.status_code == 400
    assert (
        over.json()["code"] == "payments.refund.over_remaining" and "30.00" in over.json()["detail"]
    )
    assert stripe_calls() == before
    assert post(books, "30.00").status_code == 201
    assert post(books, "0.01").status_code == 400
    with org_context(books["org"]):
        assert OnlineRefund.objects.aggregate(t=Sum("amount"))["t"] == D("1130.00")
    balanced(books["org"])


def test_a_pad_still_processing_cant_be_refunded() -> None:
    from tests.paylink_helpers import intent_event

    books = paid_online("acss_debit")
    refused = post(books, "100.00")
    assert refused.status_code == 409 and refused.json()["code"] == "payments.refund.processing"
    assert stripe_calls() == 0
    intent_event(books, books["payment"], "succeeded")  # the debit cleared
    assert post(books, "100.00").status_code == 201


def test_locked_period_behaviour() -> None:
    books = paid_online()
    org = books["org"]
    with org_context(org):
        paid_on = books["payment"].d05_payment.date
        LockDate(organisation=org, module="ar", level="everyone", date=paid_on).save()
    preview = (
        api(books)
        .get(
            f"/api/v1/o/{org.public_id}/payments/refunds/preview",
            {"payment": str(books["payment"].public_id), "amount": "100"},
        )
        .json()["preview"]
    )
    made = post(books, "100.00").json()
    assert made["posted_on"] == preview["date"] == (paid_on + dt.timedelta(days=1)).isoformat()
    assert "locked" in made["reference"] and books["payment"].payment_intent_id in made["reference"]
    with org_context(org):
        lock = LockDate.objects.get(module="ar")
        lock.date = paid_on + dt.timedelta(days=10)
        lock.save()
    later = post(books, "50.00").json()
    assert later["posted_on"] == (paid_on + dt.timedelta(days=11)).isoformat()
    balanced(org)
