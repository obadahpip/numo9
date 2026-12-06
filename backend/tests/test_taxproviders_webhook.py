"""P-06-T14 — the provider webhook endpoint: signature verification (real HMAC over fixture
payloads) and dedupe. Acceptance: a replay is processed once."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from typing import Any

import pytest
from django.test import Client, override_settings

from numo9.taxproviders import service
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.models import (
    ProviderCall,
    ProviderWebhookEvent,
    StubSettings,
    TrackedPayment,
)
from numo9.taxproviders.service import STATUS_LISTENERS, StatusChange
from numo9.taxproviders.webhooks import HEADER, sign
from numo9.tenancy.context import org_context
from tests.item_helpers import rls_flags
from tests.taxprovider_helpers import org, request

pytestmark = pytest.mark.django_db
SECRET = "whsec_test_0123456789"  # noqa: S105 (test fixture)
URL = "/api/v1/taxpayments/providers/stub/webhook"


@pytest.fixture(autouse=True)
def secret() -> Iterator[None]:
    with override_settings(NUMO9_TAXPAY_WEBHOOK_SECRET_STUB=SECRET):
        yield


@pytest.fixture
def changes() -> Iterator[list[StatusChange]]:
    seen: list[StatusChange] = []
    STATUS_LISTENERS.append(seen.append)
    yield seen
    STATUS_LISTENERS.remove(seen.append)


@pytest.fixture
def payment() -> tuple[Any, str]:
    a = org()
    with org_context(a):
        StubSettings.objects.update_or_create(
            organisation=a, defaults={"forced_outcome": "pending"}
        )
    sent, _tracked = service.initiate(a, StubTaxPaymentProvider(), request(a), "k1")
    return a, sent.ref


def post(body: dict[str, Any], *, secret: str = SECRET, timestamp: int | None = None) -> Any:
    raw = json.dumps(body).encode()
    return Client().post(
        URL,
        data=raw,
        content_type="application/json",
        headers={HEADER: sign(raw, secret, timestamp)},
    )


def test_rls() -> None:
    assert rls_flags("taxproviders_providerwebhookevent") == (True, True)


def test_signed_event_applies_and_a_replay_is_processed_once(
    payment: tuple[Any, str], changes: list[StatusChange]
) -> None:
    a, ref = payment
    event = {"id": "evt_001", "ref": ref, "status": "accepted", "confirmation_no": "4418015300"}
    first = post(event)
    assert (first.status_code, first.json()) == (200, {"status": "applied", "event": "evt_001"})
    replay = post(event)
    assert (replay.status_code, replay.json()["status"]) == (200, "duplicate")
    with org_context(a):
        tracked = TrackedPayment.objects.get(ref=ref)
        assert (tracked.status, tracked.confirmation_no) == ("confirmed", "4418015300")
        assert ProviderWebhookEvent.objects.count() == 1
        assert ProviderWebhookEvent.objects.get().outcome == "applied"
        assert ProviderCall.objects.filter(operation="webhook").count() == 1
    assert [(c.status, c.source) for c in changes] == [("confirmed", "webhook")]
    late = post({"id": "evt_002", "ref": ref, "status": "rejected"})  # final never changes
    assert late.json()["status"] == "unchanged"
    with org_context(a):
        assert TrackedPayment.objects.get(ref=ref).status == "confirmed"


def test_unknown_status_needs_review(payment: tuple[Any, str]) -> None:
    a, ref = payment
    assert post({"id": "evt_x", "ref": ref, "status": "held_for_audit"}).json()["status"] == (
        "applied"
    )
    with org_context(a):
        assert TrackedPayment.objects.get(ref=ref).status == "needs_review"


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"secret": "wrong-secret"}, "taxproviders.webhook.signature"),
        ({"timestamp": int(time.time()) - 600}, "taxproviders.webhook.signature"),
    ],
)
def test_bad_or_stale_signature_is_refused(
    payment: tuple[Any, str], kwargs: dict[str, Any], code: str
) -> None:
    a, ref = payment
    response = post({"id": "evt_bad", "ref": ref, "status": "accepted"}, **kwargs)
    assert (response.status_code, response.json()["code"]) == (403, code)
    with org_context(a):
        assert not ProviderWebhookEvent.objects.exists()
        assert TrackedPayment.objects.get(ref=ref).status == "submitted"


def test_no_header_no_secret_bad_event_unknown_payment_and_provider(
    payment: tuple[Any, str],
) -> None:
    _a, ref = payment
    raw = json.dumps({"id": "e", "ref": ref, "status": "accepted"}).encode()
    assert Client().post(URL, data=raw, content_type="application/json").status_code == 403
    with override_settings(NUMO9_TAXPAY_WEBHOOK_SECRET_STUB=""):
        assert post({"id": "e", "ref": ref, "status": "accepted"}).status_code == 403
    assert post({"ref": ref, "status": "accepted"}).status_code == 400
    assert post({"id": "e2", "ref": "STUB-NOPE", "status": "accepted"}).status_code == 404
    raw = b"{}"
    response = Client().post(
        "/api/v1/taxpayments/providers/bank_file/webhook",
        data=raw,
        content_type="application/json",
        headers={HEADER: sign(raw, SECRET)},
    )
    assert response.status_code == 404  # the bank-file route has no webhooks


def test_tenant_sweep_classifies_the_webhook_exempt() -> None:
    from numo9.tenancy.sweep import run_sweep

    results = run_sweep(urlconf="tests.taxproviders_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
