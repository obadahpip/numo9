"""G-09-T15 — provider route: initiate via the P-06 registry with the obligation's data, persist
the provider reference, status submitted; errors mapped to sentences. Acceptance: a stub payment
reaches submitted."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.taxpayments.history import timeline
from numo9.taxpayments.models import TaxPaymentError
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.provider_route import send
from numo9.taxproviders.models import ProviderCall, StubSettings, TrackedPayment
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.taxpayment_helpers import obligation
from tests.taxprovider_helpers import route

pytestmark = pytest.mark.django_db


def stub_org(**controls: Any) -> Organisation:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    route(org, "provider", "stub")
    with org_context(org):
        StubSettings.objects.update_or_create(
            organisation=org, defaults={"forced_outcome": "pending", **controls}
        )
    return org


def test_stub_payment_reaches_submitted() -> None:
    org = stub_org()
    pay = start_payment(obligation(org)).payment
    sent = send(pay)
    assert (sent.status, sent.route, sent.provider_key) == ("submitted", "provider", "stub")
    assert sent.provider_ref.startswith("STUB-") and sent.submitted_at is not None
    assert [(e.from_status, e.to_status, e.source) for e in timeline(sent)] == [
        ("", "initiated", "system"),
        ("initiated", "submitted", "provider"),
    ]
    with org_context(org):
        call = ProviderCall.objects.get(operation="initiate")
        assert call.idempotency_key == pay.idempotency_key
        # the program account is logged redacted (the BN is SIN-shaped for the scrubber)
        assert call.request["obligation"]["program_account"].endswith("RT0001")
        assert call.request["amount_cents"] == 123456
        tracked = TrackedPayment.objects.get(ref=sent.provider_ref)
        assert tracked.idempotency_key == pay.idempotency_key  # the poller will follow it


def test_errors_are_mapped_and_the_payment_can_be_sent_again() -> None:
    org = stub_org(fail_on_nth=1)
    pay = start_payment(obligation(org)).payment
    with pytest.raises(TaxPaymentError) as error:
        send(pay)
    item = error.value.error_dict["provider"][0]
    assert item.code == "taxpayments.provider.unavailable"
    assert "Nothing was charged" in item.messages[0]
    pay.refresh_from_db()
    assert pay.status == "initiated"
    again = send(pay)  # the outage was the 1st initiate only; the same key is reused
    assert again.status == "submitted"


def test_refused_by_the_provider_fails_the_payment(monkeypatch: pytest.MonkeyPatch) -> None:
    from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
    from numo9.taxproviders.interface import ProviderRefused

    def refuse(self: Any, request: Any, key: str) -> Any:
        raise ProviderRefused("Program account not registered with the agency")

    monkeypatch.setattr(StubTaxPaymentProvider, "initiate", refuse)
    org = stub_org()
    failed = send(start_payment(obligation(org)).payment)
    assert (failed.status, failed.failure_reason) == (
        "failed",
        "Program account not registered with the agency",
    )


def test_assisted_only_and_not_initiated_refused() -> None:
    org = Organisation.objects.create(name="Assisted Co.")
    pay = start_payment(obligation(org)).payment
    with pytest.raises(TaxPaymentError) as error:
        send(pay)
    assert error.value.error_dict["route"][0].code == "taxpayments.provider.assisted"
    waiting = start_payment(obligation(org, natural_key="k2"), status="awaiting_approval").payment
    with pytest.raises(TaxPaymentError) as status:
        send(waiting)
    assert status.value.error_dict["status"][0].code == "taxpayments.provider.status"
