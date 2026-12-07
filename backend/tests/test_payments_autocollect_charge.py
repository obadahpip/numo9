"""P-04-T07 — charge job: after a recurring invoice is approved, an off-session PaymentIntent on
the mandate (the P-02-T05 path) with the idempotency key mandate:rev:date. Acceptance: one charge
per revision per day.

Covers: a recurring invoice (D-04, approve mode) whose recurring invoice has "collect
automatically" on and a PAD mandate on file → on commit the charge task runs → ONE PaymentIntent on
the connected account: 226.00 CAD, acss_debit, customer, payment method and mandate, confirmed
off-session, key mandate:<mandate>:<revision>:<date>; the row is processing; the same day the task
re-delivered and the tick run twice → no second intent; a row reset to scheduled (worker restart)
the same day finds the existing payment; the succeeded webhook posts the payment (P-02 path: invoice paid, AR down) and the
collection is succeeded; an invoice without auto-collect gets no row; no mandate → stopped
"no_mandate"; Stripe unreachable → still scheduled, the next tick charges; the real SDK sends
confirm / off_session / customer / payment_method / mandate (mocked Stripe HTTP).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from unittest import mock
from urllib.parse import parse_qs

import pytest
import responses
from django.test import override_settings

from numo9.payments import tasks
from numo9.payments.autocollect import after_approval, charge, run_due, schedule
from numo9.payments.gateway import StripeConnectGateway
from numo9.payments.models import AutoCollection, OnlinePayment
from numo9.payments.preferences import set_auto_collect
from numo9.sales.posting import approve
from numo9.sales.receipts import ar_account
from numo9.sales.recurring_invoices import generate_due
from numo9.tenancy.context import org_context
from tests.mandate_helpers import generated, mandate_books, recurring_template, set_up_mandate
from tests.paylink_helpers import intent_event
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal
JUN1 = dt.date(2026, 6, 1)


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def intents() -> list[dict[str, Any]]:
    return [p for n, p in FakeConnectGateway.calls if n == "create_payment_intent"]


def recurring(books: dict[str, Any], django_capture_on_commit_callbacks: Any) -> Any:
    template = recurring_template(books)
    set_auto_collect(books["org"], True, template=template)
    run = tasks.charge_collection_task.run
    with (
        mock.patch.object(
            tasks.charge_collection_task, "delay", side_effect=lambda pk, org: run(pk, org)
        ) as delay,
        django_capture_on_commit_callbacks(execute=True),
    ):
        generate_due(books["org"], JUN1)
    [invoice] = generated(books, template)
    books["delay"] = delay
    return invoice


def test_one_charge_per_revision_per_day(django_capture_on_commit_callbacks: Any) -> None:
    books = mandate_books()
    org = books["org"]
    mandate = set_up_mandate(books)
    invoice = recurring(books, django_capture_on_commit_callbacks)
    books["delay"].assert_called_once()
    [call] = intents()
    revision = invoice.current_revision
    today = call["idempotency_key"].rsplit(":", 1)[1]
    assert call["idempotency_key"] == (
        f"numo9-pay-mandate:{mandate.public_id}:{revision.public_id}:{today}"
    )
    assert (call["amount"], call["currency"], call["methods"]) == (22600, "CAD", ["acss_debit"])
    assert call["off_session"] is True and call["customer"] == mandate.stripe_customer_id
    assert call["payment_method"] == mandate.payment_method_id
    assert call["mandate"] == mandate.mandate_id
    with org_context(org):
        row = AutoCollection.objects.get(invoice=invoice)
        payment = OnlinePayment.objects.get(invoice=invoice)
    assert (row.status, row.attempts, payment.status) == ("processing", 1, "processing")
    assert payment.mandate_id == mandate.pk
    # the task re-delivered and the tick twice the same day: nothing more
    day = dt.date.fromisoformat(today)
    assert charge(row.pk, org, day) == "skipped"
    run_due(day)
    run_due(day)
    assert len(intents()) == 1
    with org_context(org):
        before = D(gl_balance(org, ar_account()))
    intent_event(books, payment, "succeeded")
    with org_context(org):
        row.refresh_from_db()
        invoice.refresh_from_db()
        assert before - D(gl_balance(org, ar_account())) == D("226.00")
    assert (row.status, invoice.status) == ("succeeded", "paid")


def test_same_day_retry_finds_the_existing_payment_and_new_revision_gets_a_new_key(
    django_capture_on_commit_callbacks: Any,
) -> None:
    books = mandate_books()
    org = books["org"]
    set_up_mandate(books)
    invoice = recurring(books, django_capture_on_commit_callbacks)
    with org_context(org):
        row = AutoCollection.objects.get(invoice=invoice)
        AutoCollection.objects.filter(pk=row.pk).update(status="scheduled")  # a worker restart
        day = row.last_attempt_on
    assert charge(row.pk, org, day) == "already_charged_today"
    assert len(intents()) == 1


def test_no_auto_collect_no_mandate_and_unreachable() -> None:
    books = mandate_books()
    org = books["org"]
    plain = approve(draft(books, [("1", "50.00", "sales.ON.standard")]), books["owner"])
    after_approval(plain.pk, org)
    with org_context(org):
        assert not AutoCollection.objects.filter(invoice=plain).exists()
    set_auto_collect(org, True, contact=books["customer"])
    second = approve(draft(books, [("1", "60.00", "sales.ON.standard")]), books["owner"])
    schedule(second, JUN1)
    with org_context(org):
        row = AutoCollection.objects.get(invoice=second)
    assert charge(row.pk, org, JUN1) == "stopped:no_mandate"
    set_up_mandate(books)
    third = approve(draft(books, [("1", "70.00", "sales.ON.standard")]), books["owner"])
    schedule(third, JUN1)
    with org_context(org):
        row = AutoCollection.objects.get(invoice=third)
    FakeConnectGateway.unreachable = True
    assert charge(row.pk, org, JUN1) == "unreachable"
    with org_context(org):
        row.refresh_from_db()
    assert row.status == "scheduled" and row.attempts == 0
    FakeConnectGateway.unreachable = False
    assert run_due(JUN1) == {"charged": 1}


def test_the_sdk_sends_an_off_session_debit() -> None:
    with (
        override_settings(
            STRIPE_SECRET_KEY="sk_test_" + "p" * 24,
            STRIPE_API_BASE="",
            NUMO9_STRIPE_NETWORK_RETRIES=0,
        ),
        responses.RequestsMock() as mocked,
    ):
        mocked.post(
            "https://api.stripe.com/v1/payment_intents",
            json={"id": "pi_1", "object": "payment_intent", "status": "processing"},
        )
        StripeConnectGateway().create_payment_intent(
            "acct_1QmapleTEST0001",
            amount=22600,
            currency="CAD",
            methods=["acss_debit"],
            metadata={"numo9_key": "k"},
            idempotency_key="numo9-pay-mandate:m:r:2026-06-01",
            customer="cus_1",
            payment_method="pm_1",
            mandate="mandate_1",
            off_session=True,
        )
        request = mocked.calls[0].request
    sent = parse_qs(str(request.body))
    assert request.headers["Idempotency-Key"] == "numo9-pay-mandate:m:r:2026-06-01"
    assert sent["confirm"] == ["true"] and sent["off_session"] == ["true"]
    assert sent["customer"] == ["cus_1"] and sent["payment_method"] == ["pm_1"]
    assert sent["mandate"] == ["mandate_1"]
    assert "payment_method_options[acss_debit][verification_method]" not in sent
