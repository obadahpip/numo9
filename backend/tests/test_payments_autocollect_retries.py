"""P-04-T08 — retry policy and failure notices (organisation + payer). Acceptance: retries at the
configured intervals; stops after the maximum.

Covers: with the default policy (2 retries, 3 days apart) a card that keeps being declined is tried
on Jun 1, Jun 4 and Jun 7 — never in between, and not on Jun 10 (stopped, retries_exhausted); each
failure notifies the owner and emails the payer ("We'll try again on …"; the last one carries the
pay link); a policy of 1 retry 5 days apart (set through the API, validated) → Jun 1, Jun 6, stop;
a PAD debit failing later (payment_intent.payment_failed) → retry scheduled, the P-02 PAD notice
not sent twice; a success on a retry → succeeded.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.notifications.models import EmailMessage, Notification
from numo9.payments.autocollect import run_due, schedule, today_of
from numo9.payments.models import AutoCollection, OnlinePayment
from numo9.payments.preferences import retry_policy, set_auto_collect
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.entitlement_helpers import package, subscribe
from tests.mandate_helpers import mandate_books, set_up_mandate
from tests.paylink_helpers import intent_event
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
JUN1 = dt.date(2026, 6, 1)


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def charges() -> int:
    return sum(1 for n, _p in FakeConnectGateway.calls if n == "create_payment_intent")


def collection(books: dict[str, Any], method: str = "card") -> AutoCollection:
    set_up_mandate(books, method)
    set_auto_collect(books["org"], True, contact=books["customer"])
    invoice = approve(draft(books, [("1", "100.00", "sales.ON.standard")]), books["owner"])
    row = schedule(invoice, JUN1)
    assert row is not None
    return row


def day(offset: int) -> dt.date:
    return JUN1 + dt.timedelta(days=offset)


def test_default_policy_three_attempts_then_stop() -> None:
    books = mandate_books()
    org = books["org"]
    row = collection(books)
    FakeConnectGateway.decline = "Your card was declined."
    tried = []
    for offset in range(0, 11):
        before = charges()
        run_due(day(offset))
        if charges() > before:
            tried.append(offset)
    assert tried == [0, 3, 6]
    with org_context(org):
        row.refresh_from_db()
        notices = Notification.objects.filter(title_key="notifications.payments.collection_failed")
        emails = list(EmailMessage.objects.filter(kind="payments.collection_failed").order_by("id"))
    assert (row.status, row.stop_reason, row.attempts) == ("stopped", "retries_exhausted", 3)
    assert row.last_error == "Your card was declined."
    assert notices.count() == 3 and len(emails) == 3
    assert "try again on" in emails[0].text_body and "/pay/" not in emails[0].text_body
    assert "won't try again" in emails[2].text_body and "/pay/" in emails[2].text_body


def test_policy_from_the_api_one_retry_five_days() -> None:
    books = mandate_books()
    org = books["org"]
    subscribe(org, package("essentials", ["accounting"]))
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{org.public_id}/payments/auto-collect-setting"
    bad = client.put(url, {"auto_collect": False, "retries": 9}, content_type="application/json")
    assert bad.status_code == 400
    body = client.put(
        url, {"auto_collect": False, "retries": 1, "retry_days": 5}, content_type="application/json"
    ).json()
    assert (body["retries"], body["retry_days"], body["effective"]) == (1, 5, False)
    assert retry_policy(org) == {"retries": 1, "retry_days": 5}
    assert client.get(url).json()["retries"] == 1
    collection(books)
    FakeConnectGateway.decline = "Insufficient funds."
    tried = []
    for offset in range(0, 12):
        before = charges()
        run_due(day(offset))
        if charges() > before:
            tried.append(offset)
    assert tried == [0, 5]


def test_failed_debit_then_success_on_the_retry() -> None:
    books = mandate_books()
    org = books["org"]
    row = collection(books, "acss_debit")
    run_due(JUN1)
    with org_context(org):
        payment = OnlinePayment.objects.get(invoice=row.invoice)
    intent_event(
        books, payment, "payment_failed", last_payment_error={"message": "NSF (insufficient funds)"}
    )
    with org_context(org):
        row.refresh_from_db()
        pad_notices = Notification.objects.filter(
            title_key="notifications.payments.pad_failed"
        ).count()
    failed_on = today_of(org)  # the debit is returned days later: the retry counts from then
    retry_on = failed_on + dt.timedelta(days=3)
    assert (row.status, row.next_attempt_on, row.attempts) == ("scheduled", retry_on, 1)
    assert row.last_error == "NSF (insufficient funds)" and pad_notices == 0
    run_due(retry_on - dt.timedelta(days=1))
    assert charges() == 1
    run_due(retry_on)
    with org_context(org):
        retry = OnlinePayment.objects.filter(invoice=row.invoice).order_by("-id").first()
    assert retry is not None and retry.pk != payment.pk
    intent_event(books, retry, "succeeded")
    with org_context(org):
        row.refresh_from_db()
    assert row.status == "succeeded"
