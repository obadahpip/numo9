"""G-09-T16 — status updates from the P-06 poller / webhook → confirmed with the confirmation
number, or failed with the reason. Acceptance: a stub confirmation moves the payment to
confirmed."""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client, override_settings
from freezegun import freeze_time

from numo9.taxpayments.history import timeline
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.provider_route import send
from numo9.taxpayments.status_updates import AFTER_CONFIRMED
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.models import StubSettings
from numo9.taxproviders.poller import poll_due
from numo9.taxproviders.webhooks import HEADER, sign
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.taxpayment_helpers import obligation
from tests.taxprovider_helpers import route

pytestmark = pytest.mark.django_db


def sent_payment(**controls: Any) -> Any:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    route(org, "provider", "stub")
    with org_context(org):
        StubSettings.objects.update_or_create(
            organisation=org, defaults={"forced_outcome": "pending", **controls}
        )
    return send(start_payment(obligation(org)).payment)


def reload(payment: Any) -> Any:
    with org_context(payment.organisation):
        payment.refresh_from_db()
    return payment


def test_stub_confirm_moves_the_payment_to_confirmed(monkeypatch: pytest.MonkeyPatch) -> None:
    confirmed: list[Any] = []
    monkeypatch.setattr("numo9.taxpayments.status_updates.AFTER_CONFIRMED", [confirmed.append])
    with freeze_time("2026-10-20 15:00:00", tick=True):
        pay = sent_payment()
        with org_context(pay.organisation):
            StubTaxPaymentProvider().force(pay.provider_ref, "confirm")  # the control panel
    with freeze_time("2026-10-20 15:05:30", tick=True):
        assert poll_due()["changed"] == 1
    pay = reload(pay)
    assert pay.status == "confirmed" and len(pay.confirmation_no) == 10
    assert pay.payment_date is not None and pay.confirmed_at is not None
    assert [(e.to_status, e.source) for e in timeline(pay)][-1] == ("confirmed", "poller")
    assert [p.pk for p in confirmed] == [pay.pk]  # the posting hook (T17) runs once


def test_failed_with_reason_via_poller() -> None:
    with freeze_time("2026-10-20 15:00:00", tick=True):
        pay = sent_payment()
        with org_context(pay.organisation):
            StubTaxPaymentProvider().force(pay.provider_ref, "fail")
    with freeze_time("2026-10-20 15:05:30", tick=True):
        poll_due()
    pay = reload(pay)
    assert (pay.status, pay.failure_reason) == (
        "failed",
        "Rejected by the sandbox (forced outcome).",
    )


@override_settings(NUMO9_TAXPAY_WEBHOOK_SECRET_STUB="whsec_test")  # noqa: S106 (test fixture)
def test_webhook_confirmation_and_replay_after_poll() -> None:
    pay = sent_payment()
    body = json.dumps(
        {"id": "evt_1", "ref": pay.provider_ref, "status": "accepted", "confirmation_no": "4418"}
    ).encode()
    response = Client().post(
        "/api/v1/taxpayments/providers/stub/webhook",
        data=body,
        content_type="application/json",
        headers={HEADER: sign(body, "whsec_test")},
    )
    assert response.json()["status"] == "applied"
    pay = reload(pay)
    assert (pay.status, pay.confirmation_no) == ("confirmed", "4418")
    assert timeline(pay)[-1].source == "webhook"
    events = len(timeline(pay))
    with org_context(pay.organisation):
        StubTaxPaymentProvider().force(pay.provider_ref, "confirm")
    poll_due()  # a later poll of the same payment: final, nothing changes
    assert len(timeline(reload(pay))) == events


def test_hooks_list_exists() -> None:
    assert isinstance(AFTER_CONFIRMED, list)
