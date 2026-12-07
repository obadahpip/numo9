"""P-05-T09 — dashboard / notification: a dispute needs a response. Acceptance: the notification
within one job cycle.

Covers: Stripe opens a dispute on Birch Lane's 1,130.00 payment; the next run of the beat job
(``numo9.payments.dispute_alerts``, every 15 minutes) tells the owner — in the app and by email,
mandatory — with the deadline, days left and the link to the dispute; the next runs tell nobody
again; a dispute already under review isn't announced; the job is scheduled every 15 minutes; the
dashboard tile "disputes" lists it (count, days left, link) and is in the widget library under
accounting.online_payments.read.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from django.conf import settings
from django.test import override_settings
from django.utils import timezone

from numo9.notifications.models import EmailMessage, Notification
from numo9.payments.dispute_alerts import alert_disputes, disputes_tile
from numo9.payments.events import record_event
from numo9.payments.models import PaymentDispute
from numo9.payments.processing import process_event
from numo9.payments.tasks import dispute_alerts_task
from numo9.tenancy.context import org_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, connect_event
from tests.refund_helpers import paid_online, stripe_dispute

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def open_dispute(books: dict[str, Any], due: dt.datetime, **fields: Any) -> None:
    row, _new = record_event(
        connect_event(
            "charge.dispute.created",
            stripe_dispute(books, evidence_details={"due_by": int(due.timestamp())}, **fields),
            account=books["gateway"].stripe_account_id,
        )
    )
    process_event(row.pk)


def test_the_owner_is_told_within_one_job_cycle() -> None:
    books = paid_online()
    now = timezone.now()
    open_dispute(books, now + dt.timedelta(days=6, hours=1))
    assert dispute_alerts_task() == 1  # the next run of the job
    org, owner = books["org"], books["owner"]
    with org_context(org):
        [note] = Notification.objects.filter(
            recipient=owner, title_key="notifications.dispute.needs_response"
        )
        assert note.body_params["days"] == 7 or note.body_params["days"] == 6
        dispute = PaymentDispute.objects.get()
        assert (
            note.link == f"/o/{org.public_id}/sales/refunds-disputes/disputes/{dispute.public_id}"
        )
        assert dispute.notified_at is not None
        assert EmailMessage.objects.filter(to_email=owner.email).exists()
    assert alert_disputes() == 0  # told once
    schedule = settings.CELERY_BEAT_SCHEDULE["numo9.payments.dispute_alerts"]
    assert schedule["task"] == "numo9.payments.dispute_alerts"
    assert str(schedule["schedule"]._orig_minute) == "*/15"
    tile = disputes_tile(org)
    assert tile["count"] == 1 and tile["items"][0]["amount"] == "1130.00"
    assert tile["items"][0]["days_left"] in (6, 7) and tile["href"].endswith(
        "/sales/refunds-disputes"
    )


def test_a_dispute_under_review_is_not_announced() -> None:
    books = paid_online()
    open_dispute(books, timezone.now() + dt.timedelta(days=3), status="under_review")
    assert alert_disputes() == 0
    assert disputes_tile(books["org"])["count"] == 0


def test_the_widget_is_in_the_library() -> None:
    from numo9.dashboard.widgets import LIBRARY

    assert LIBRARY["disputes"].feature == "accounting.online_payments.read"
