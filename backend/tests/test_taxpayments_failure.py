"""G-09-T23 — failure handling: failed → the obligation is owing again, people are notified, the
assisted route is suggested. Acceptance: a failed stub payment → owing + a notification."""

from __future__ import annotations

from decimal import Decimal

import pytest
from freezegun import freeze_time

from numo9.notifications.models import Notification
from numo9.taxpayments.models import TaxObligation
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.provider_route import send
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.poller import poll_due
from numo9.tenancy.context import org_context
from tests.taxpayment_flow_helpers import ready

pytestmark = pytest.mark.django_db


def test_failed_stub_payment_owing_again_with_notification() -> None:
    with freeze_time("2026-10-20 15:00:00", tick=True):
        ctx = ready()
        org = ctx["org"]
        pay = send(start_payment(ctx["obl"]).payment)
        with org_context(org):
            obl = TaxObligation.objects.get(pk=ctx["obl"].pk)
            StubTaxPaymentProvider().force(pay.provider_ref, "fail")
    with freeze_time("2026-10-20 15:06:00", tick=True):
        poll_due()
    with org_context(org):
        pay.refresh_from_db()
        obl.refresh_from_db()
        note = Notification.objects.get(title_key="notifications.tax.failed")
    assert pay.status == "failed"
    assert (obl.status, obl.balance, obl.amount_paid) == (
        "owing",
        Decimal("1234.56"),
        Decimal("0.00"),
    )
    assert note.recipient == ctx["owner"]
    assert note.body_params["reason"] == "Rejected by the sandbox (forced outcome)."
    next_step = pay.details["next_step"]
    assert next_step["route"] == "assisted" and next_step["link"].startswith(
        "https://www.canada.ca"
    )
    assert next_step["amount"] == "1234.56"
    retry = start_payment(obl)  # a new attempt may start
    assert retry.created and retry.payment.attempt_no == 2
