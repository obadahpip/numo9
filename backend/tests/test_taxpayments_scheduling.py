"""G-09-T20 — scheduling: scheduled_for date, a beat job initiates on the date (provider route)
or reminds (assisted), reminders 3 business days before and on the due date [EXTRA E1].
Acceptance: a scheduled stub payment initiates on its date, once (time machine)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.conf import settings
from freezegun import freeze_time

from numo9.notifications.models import Notification
from numo9.taxpayments.history import timeline
from numo9.taxpayments.models import TaxPaymentError, TaxPaymentReminder
from numo9.taxpayments.scheduling import JOB, business_days_before, run_due, schedule_payment
from numo9.taxpayments.tasks import scheduled_job
from numo9.tenancy.context import org_context
from tests.taxpayment_flow_helpers import ready

pytestmark = pytest.mark.django_db
D = dt.date


def reload(obj: Any) -> Any:
    with org_context(obj.organisation):
        obj.refresh_from_db()
    return obj


def test_scheduled_stub_payment_initiates_on_its_date_once() -> None:
    with freeze_time("2026-10-20 15:00:00"):
        ctx = ready()
        pay = schedule_payment(ctx["obl"], ctx["owner"], D(2026, 10, 30)).payment
        assert (pay.status, pay.scheduled_for) == ("scheduled", D(2026, 10, 30))
        assert run_due()["initiated"] == 0
    with freeze_time("2026-10-29 23:00:00"):  # 19:00 in Toronto, the 29th: not yet
        assert run_due()["initiated"] == 0
    with freeze_time("2026-10-30 14:00:00"):
        assert run_due()["initiated"] == 1
        assert run_due()["initiated"] == 0  # once
    pay = reload(pay)
    assert pay.status == "submitted" and pay.provider_ref.startswith("STUB-")
    assert [e.to_status for e in timeline(pay)] == ["scheduled", "initiated", "submitted"]


def test_assisted_route_reminds_on_the_date_and_due_reminders() -> None:
    with freeze_time("2026-10-20 15:00:00"):
        ctx = ready("Assisted Co.", route_kind="assisted")
        obl = ctx["obl"]  # due on the period's payment due date
        due = obl.due_date
        pay = schedule_payment(obl, ctx["owner"], due - dt.timedelta(days=1)).payment
    with freeze_time(dt.datetime.combine(due - dt.timedelta(days=1), dt.time(15))):
        counts = run_due()
        assert counts["reminded"] == 1 and counts["initiated"] == 0
        assert reload(pay).status == "scheduled"
    three = business_days_before(due, 3)
    with freeze_time(dt.datetime.combine(three, dt.time(15))):
        assert run_due()["due_reminders"] == 1
        assert run_due()["due_reminders"] == 0
    with freeze_time(dt.datetime.combine(due, dt.time(15))):
        assert run_due()["due_reminders"] == 1
    with org_context(ctx["org"]):
        milestones = sorted(TaxPaymentReminder.objects.values_list("milestone", flat=True))
        events = sorted(Notification.objects.values_list("title_key", flat=True))
    assert milestones == [-1, 0, 3]
    assert events == [
        "notifications.tax.due",
        "notifications.tax.due",
        "notifications.tax.scheduled",
    ]


def test_schedule_refusals_and_business_days() -> None:
    with freeze_time("2026-10-20 15:00:00"):
        ctx = ready()
        with pytest.raises(TaxPaymentError) as late:
            schedule_payment(ctx["obl"], ctx["owner"], ctx["obl"].due_date + dt.timedelta(days=1))
        assert late.value.error_dict["scheduled_for"][0].code == "taxpayments.schedule.date"
    assert business_days_before(D(2026, 11, 2), 3) == D(2026, 10, 28)  # Mon → Wed before


def test_beat_entry() -> None:
    entry = settings.CELERY_BEAT_SCHEDULE[JOB]
    assert entry["task"] == JOB == scheduled_job.name
