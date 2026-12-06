"""P-01-T06 — Connect webhook endpoint ``/webhooks/stripe/connect/``, ``ConnectEvent`` and the
Celery dispatcher. Acceptance: a replayed event is processed once.

Signatures are real: every request is signed with HMAC-SHA256 over the exact body (the way
Stripe and ``stripe listen`` / ``stripe events resend`` sign them), and the endpoint verifies them
with the stripe library. Covers: no secret / no header / forged / tampered / old (outside the
5-minute tolerance) signature → 400 and nothing stored; a valid event is stored once (matched to
the gateway of its account), queued once at commit, answered 200; replaying the same signed
delivery three times stores one row, queues one task and the handler runs once; processing the
same row again is skipped; an event of an unknown account is stored and ignored; a failing
handler records attempts and a scrubbed error and is retried by the task; the replay command;
the endpoint needs no session or CSRF.
"""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any
from unittest import mock

import pytest
from django.core.management import call_command
from django.test import Client, override_settings

from numo9.payments import processing, tasks
from numo9.payments.models import ConnectEvent, PaymentGatewayAccount
from numo9.payments.processing import EventFailed, process_event, register_handler
from numo9.tenancy.context import current_org
from numo9.tenancy.models import Organisation
from tests.payments_helpers import connect_event, sign

pytestmark = pytest.mark.django_db
SECRET = "whsec_" + "t3st" * 8
URL = "/webhooks/stripe/connect/"
SEEN: list[tuple[str, Any]] = []


@pytest.fixture(autouse=True)
def secret() -> Iterator[None]:
    SEEN.clear()
    with override_settings(STRIPE_CONNECT_WEBHOOK_SECRET=SECRET):
        yield


@pytest.fixture
def handler() -> Iterator[None]:
    @register_handler("test.thing_happened")
    def _record(event: ConnectEvent) -> None:
        SEEN.append((event.event_id, current_org()))

    yield
    processing._handlers.pop("test.thing_happened", None)


@pytest.fixture
def gateway() -> PaymentGatewayAccount:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    return PaymentGatewayAccount.objects.create(
        organisation=org, stripe_account_id="acct_1QmapleTEST0001"
    )


def post(body: bytes, signature: str | None, client: Client | None = None) -> Any:
    headers = {} if signature is None else {"Stripe-Signature": signature}
    return (client or Client(enforce_csrf_checks=True)).post(
        URL, body, content_type="application/json", headers=headers
    )


def body_of(event: dict[str, Any]) -> bytes:
    return json.dumps(event).encode()


def test_refusals_store_nothing(gateway: PaymentGatewayAccount) -> None:
    body = body_of(connect_event("account.updated", {"id": "acct_1QmapleTEST0001"}))
    assert post(body, None).json() == {"error": "no_signature"}
    assert post(body, sign(body, "whsec_" + "w" * 32)).json() == {"error": "bad_signature"}
    tampered = body.replace(b"account.updated", b"payout.paid")
    assert post(tampered, sign(body, SECRET)).status_code == 400
    old = sign(body, SECRET, timestamp=int(time.time()) - 3600)
    assert post(body, old).json() == {"error": "bad_signature"}
    assert post(b"not json", sign(b"not json", SECRET)).json() == {"error": "bad_signature"}
    no_id = body_of({"type": "account.updated", "created": 1})
    assert post(no_id, sign(no_id, SECRET)).json() == {"error": "bad_event"}
    with override_settings(STRIPE_CONNECT_WEBHOOK_SECRET=""):
        assert post(body, sign(body, SECRET)).json() == {"error": "not_configured"}
    assert ConnectEvent.objects.count() == 0


def test_a_signed_event_is_stored_and_queued_once(
    gateway: PaymentGatewayAccount, django_capture_on_commit_callbacks: Any
) -> None:
    event = connect_event("account.updated", {"id": "acct_1QmapleTEST0001"})
    body = body_of(event)
    with (
        mock.patch.object(tasks.process_connect_event, "delay") as delay,
        django_capture_on_commit_callbacks(execute=True),
    ):
        response = post(body, sign(body, SECRET))
    assert response.status_code == 200 and response.json() == {
        "received": True,
        "duplicate": False,
    }
    row = ConnectEvent.objects.get()
    assert (row.event_id, row.type, row.account, row.gateway) == (
        event["id"],
        "account.updated",
        "acct_1QmapleTEST0001",
        gateway,
    )
    assert row.payload == event and row.processed_at is None
    delay.assert_called_once_with(row.pk)


def test_a_replayed_event_is_processed_once(
    gateway: PaymentGatewayAccount, handler: None, django_capture_on_commit_callbacks: Any
) -> None:
    event = connect_event("test.thing_happened", {"id": "obj_1"})
    body = body_of(event)
    signature = sign(body, SECRET)
    queued: list[int] = []
    with (
        mock.patch.object(tasks.process_connect_event, "delay", side_effect=queued.append),
        django_capture_on_commit_callbacks(execute=True),
    ):
        answers = [post(body, signature).json() for _ in range(3)]
        resent = body_of(event)  # Stripe CLI "events resend": same id, new signature
        answers.append(post(resent, sign(resent, SECRET)).json())
    assert [a["duplicate"] for a in answers] == [False, True, True, True]
    assert ConnectEvent.objects.count() == 1 and len(queued) == 1
    for pk in queued * 3:  # the task delivered more than once
        process_event(pk)
    assert len(SEEN) == 1  # once …
    assert SEEN[0] == (event["id"], gateway.organisation)  # … in the org's tenant context
    row = ConnectEvent.objects.get()
    assert row.processed_at is not None and row.attempts == 1
    assert process_event(row.pk) == "skipped"


def test_events_without_handler_or_of_unknown_accounts(gateway: PaymentGatewayAccount) -> None:
    from numo9.payments.events import record_event

    known, _ = record_event(connect_event("charge.updated", {"id": "ch_1"}))
    assert process_event(known.pk) == "ignored"
    stranger, _ = record_event(connect_event("account.updated", {}, account="acct_1Qstranger00001"))
    assert stranger.gateway is None and process_event(stranger.pk) == "unknown"
    assert ConnectEvent.objects.filter(processed_at__isnull=False).count() == 2


def test_a_failing_handler_is_recorded_and_retried(gateway: PaymentGatewayAccount) -> None:
    from numo9.payments.events import record_event

    @register_handler("test.broken")
    def _broken(event: ConnectEvent) -> None:
        raise RuntimeError("card sk_test_" + "q" * 20 + " exploded")

    try:
        row, _ = record_event(connect_event("test.broken", {}))
        with pytest.raises(EventFailed):
            process_event(row.pk)
        row.refresh_from_db()
        assert row.processed_at is None and row.attempts == 1
        assert "RuntimeError" in row.error and "sk_test_q" not in row.error
        with (
            mock.patch.object(
                tasks.process_connect_event, "retry", side_effect=RuntimeError
            ) as retry,
            pytest.raises(RuntimeError),
        ):
            tasks.process_connect_event.run(row.pk)
        assert retry.called
    finally:
        processing._handlers.pop("test.broken", None)


def test_the_events_command(gateway: PaymentGatewayAccount, handler: None) -> None:
    from io import StringIO

    from numo9.payments.events import record_event

    row, _ = record_event(connect_event("test.thing_happened", {}))
    out = StringIO()
    with mock.patch.object(tasks.process_connect_event, "delay") as delay:
        call_command("connect_events", retry=True, stdout=out)
    delay.assert_called_once_with(row.pk)
    assert "1 event(s) queued" in out.getvalue()
    out = StringIO()
    call_command("connect_events", event=row.event_id, stdout=out)
    assert ": processed" in out.getvalue()
    out = StringIO()
    call_command("connect_events", event=row.event_id, stdout=out)
    assert ": skipped" in out.getvalue()


def test_no_session_or_csrf_needed(gateway: PaymentGatewayAccount) -> None:
    body = body_of(connect_event("charge.updated", {}))
    with mock.patch.object(tasks.process_connect_event, "delay"):
        assert post(body, sign(body, SECRET), Client(enforce_csrf_checks=True)).status_code == 200
    assert Client().get(URL).status_code == 405
