"""G-09-T22 — cancel: allowed when scheduled / initiated (and submitted when the provider
allows); reverses nothing (nothing was posted). Acceptance: cancelling a confirmed payment is
refused."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import override_settings
from freezegun import freeze_time

from numo9.ledger.models import JournalEntry
from numo9.taxpayments.cancel import cancel
from numo9.taxpayments.models import TaxPaymentError
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.provider_route import send
from numo9.taxpayments.scheduling import schedule_payment
from numo9.taxpayments.status_updates import confirm
from numo9.taxproviders.models import StubSettings
from numo9.tenancy.context import org_context
from tests.eft_helpers import originator
from tests.taxpayment_flow_helpers import ready
from tests.taxprovider_helpers import route

pytestmark = pytest.mark.django_db


def journals(org: Any) -> int:
    with org_context(org):
        return JournalEntry.objects.filter(source_type="taxpayments.payment").count()


def test_cancel_confirmed_is_refused() -> None:
    ctx = ready()
    pay = confirm(
        start_payment(ctx["obl"]).payment, "4418015300", payment_date=dt.date(2026, 10, 20)
    )
    with pytest.raises(TaxPaymentError) as error:
        cancel(pay, ctx["owner"])
    assert error.value.error_dict["status"][0].code == "taxpayments.cancel.final"
    assert journals(ctx["org"]) == 1  # the confirmed journal stays


def test_scheduled_and_initiated_cancel_at_once_nothing_posted() -> None:
    with freeze_time("2026-10-20 15:00:00"):
        ctx = ready()
        scheduled = schedule_payment(ctx["obl"], ctx["owner"], dt.date(2026, 10, 30)).payment
        assert cancel(scheduled, ctx["owner"], "Paid by cheque").status == "cancelled"
        initiated = start_payment(ctx["obl"]).payment  # not sent yet: no provider reference
        assert cancel(initiated, ctx["owner"]).status == "cancelled"
    assert journals(ctx["org"]) == 0


def test_submitted_cancelled_when_the_provider_allows() -> None:
    ctx = ready()
    pay = send(start_payment(ctx["obl"]).payment)
    assert pay.status == "submitted"
    done = cancel(pay, ctx["owner"])  # the sandbox may cancel before its outcome
    assert done.status == "cancelled" and journals(ctx["org"]) == 0


def test_provider_refusal_is_shown() -> None:
    ctx = ready()
    with org_context(ctx["org"]):
        StubSettings.objects.filter(organisation=ctx["org"]).update(refuse_cancel=True)
    pay = send(start_payment(ctx["obl"]).payment)
    with pytest.raises(TaxPaymentError) as error:
        cancel(pay, ctx["owner"])
    item = error.value.error_dict["status"][0]
    assert item.code == "taxpayments.cancel.refused" and "refuses" in item.messages[0]
    with org_context(ctx["org"]):
        pay.refresh_from_db()
    assert pay.status == "submitted"


@override_settings(NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES=True)
def test_bank_file_withdrawn_before_download() -> None:
    with freeze_time("2026-10-20 15:00:00", tick=True):
        ctx = ready(route_kind="none")
        route(
            ctx["org"],
            "bank_file",
            bank_file_format="cpa005",
            bank_file_originator=originator(ctx["org"]),
            source_account=ctx["bank"],
        )
        pay = send(start_payment(ctx["obl"], payment_date=dt.date(2026, 10, 20)).payment)
        assert pay.status == "initiated"
        assert cancel(pay, ctx["owner"]).status == "cancelled"
