"""N-09-T07 — reminder 5 days after interruption (A-07, A-08 beat job); amended ROE.

Acceptance: reminder sent (integration: the hourly job run twice a day around an interruption
sends the "due" reminder once the earnings stopped, during the 5-day window, and the overdue
notice the day after the due date — once each, in the app, to the owners, admins and payroll
members, linking to the ROE). Also: a terminated worker without an ROE is reminded (link to the
new-ROE form) and the reminder isn't repeated when the ROE is then created for the same
interruption; a submitted ROE gets no reminder; amendments get none; a missed window sends only
the overdue notice; old terminations aren't chased; the beat entry. Workflow: mark ready refuses
an incomplete ROE; submit records the serial (format, uniqueness, ready first); amend copies the
blocks, 15C and 17/19 lines into a draft with block 2, one open amendment at a time, only from a
submitted ROE; submitting the amendment moves the original to amended.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from freezegun import freeze_time

from numo9.notifications.models import Notification
from numo9.roe import reminders
from numo9.roe.models import ROE, RoeError, ROEReminder, ROEStatus
from numo9.roe.reminders import run_daily
from numo9.roe.workflow import amend, back_to_draft, mark_ready, open_amendment, submit
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import payroll_team
from tests.roe_helpers import add_payment, make_roe, roe_org, roe_worker

pytestmark = pytest.mark.django_db

D = dt.date
PEOPLE = ["Dana Lee", "Omar Haddad", "Sam Patel", "Noor Ali"]  # payroll, owner, 2 admins


def at(day: dt.date, hour: str = "17:00:00") -> str:
    return f"{day.isoformat()} {hour}"


def code(error: RoeError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


@pytest.fixture
def org() -> Any:
    with freeze_time(at(D(2026, 11, 1))):
        org = roe_org()
        org.time_zone = "America/Toronto"
        org.save()
        payroll_team(org)
    return org


def milestones(org: Any) -> list[tuple[str, str]]:
    with org_context(org):
        return list(ROEReminder.objects.order_by("id").values_list("interruption_on", "milestone"))


def test_reminder_sent_once_per_milestone(org: Any) -> None:
    """Acceptance: last day paid Fri Nov 13, final period ends Fri Nov 20 → due Wed Nov 25."""
    with freeze_time(at(D(2026, 11, 10))):
        roe = make_roe(org)
    seen: list[tuple[str, tuple[str, ...]]] = []
    day = D(2026, 11, 10)
    while day <= D(2026, 11, 30):
        for hour in ("14:00:00", "23:30:00"):
            with freeze_time(at(day, hour)):
                run_daily()
        steps = tuple(m for _d, m in milestones(org))
        if not seen or seen[-1][1] != steps:
            seen.append((day.isoformat(), steps))
        day += dt.timedelta(days=1)
    assert seen == [
        ("2026-11-10", ()),
        ("2026-11-14", ("due",)),
        ("2026-11-26", ("due", "overdue")),
    ]
    with org_context(org):
        notes = list(
            Notification.objects.filter(organisation=org)
            .order_by("id")
            .values_list("recipient__name", "title_key", "link", "body_params")
        )
        rows = list(ROEReminder.objects.order_by("id").values_list("recipients", "roe_id"))
    assert [(n[0], n[1]) for n in notes] == [
        *[(p, "notifications.roe.due") for p in PEOPLE],
        *[(p, "notifications.roe.overdue") for p in PEOPLE],
    ]
    assert notes[0][2] == f"/o/{org.public_id}/payroll/roe/{roe.public_id}"
    assert notes[0][3] == {
        "worker": "Maya Chen",
        "interruption": "2026-11-13",
        "due_date": "2026-11-25",
    }
    assert rows == [(4, roe.pk), (4, roe.pk)]


def test_submitted_roe_and_amendments_get_no_reminder(org: Any) -> None:
    with freeze_time(at(D(2026, 11, 10))):
        roe = make_roe(org)
        mark_ready(roe)
        submit(roe, "W12345678")
        amendment = amend(roe)
    assert amendment.status == ROEStatus.DRAFT
    with freeze_time(at(D(2026, 11, 30))):
        assert run_daily() == {"checked": 0, "due": 0, "overdue": 0}


def test_missed_window_sends_overdue_only(org: Any) -> None:
    with freeze_time(at(D(2026, 11, 10))):
        make_roe(org)
    with freeze_time(at(D(2026, 11, 27))):
        assert run_daily() == {"checked": 1, "due": 0, "overdue": 1}
        assert run_daily() == {"checked": 1, "due": 0, "overdue": 0}
    assert [m for _d, m in milestones(org)] == ["overdue"]


def test_termination_without_roe_is_reminded_once(org: Any) -> None:
    with freeze_time(at(D(2026, 11, 1))):
        worker = roe_worker(org, termination_date=D(2026, 11, 13))
        old = roe_worker(org, legal_first_name="Old", termination_date=D(2026, 8, 1))
    with freeze_time(at(D(2026, 11, 14))):
        counts = run_daily()
    assert counts == {"checked": 1, "due": 1, "overdue": 0}  # the August one isn't chased
    with org_context(org):
        note = Notification.objects.filter(organisation=org).order_by("id").first()
    assert note is not None
    assert note.link == f"/o/{org.public_id}/payroll/roe/new?worker={worker.public_id}"
    assert note.body_params["due_date"] == "2026-11-18"
    # The ROE is then prepared for the same interruption: no second "due" reminder.
    with freeze_time(at(D(2026, 11, 15))):
        make_roe(org, worker=worker)
        assert run_daily() == {"checked": 1, "due": 0, "overdue": 0}
    assert old.pk  # used


def test_beat_entry() -> None:
    entry = settings.CELERY_BEAT_SCHEDULE["numo9.roe.daily"]
    assert entry["task"] == reminders.JOB == "numo9.roe.daily"


# ---- workflow ------------------------------------------------------------------------------------


def test_mark_ready_needs_a_valid_roe(org: Any) -> None:
    roe = make_roe(org, periods=None, insurable_earnings=None)
    with pytest.raises(RoeError) as caught:
        mark_ready(roe)
    assert code(caught.value) == "roe.incomplete"
    good = make_roe(org)
    assert mark_ready(good).status == ROEStatus.READY
    assert back_to_draft(good).status == ROEStatus.DRAFT


def test_submit_records_the_serial(org: Any) -> None:
    roe = make_roe(org)
    with pytest.raises(RoeError) as caught:
        submit(roe, "W12345678")
    assert code(caught.value) == "roe.transition"  # ready first
    mark_ready(roe)
    with pytest.raises(RoeError) as caught:
        submit(roe, "12345678")
    assert code(caught.value) == "roe.serial"
    submit(roe, " w1234 5678 ")
    roe.refresh_from_db()
    assert roe.status == ROEStatus.SUBMITTED
    assert roe.serial_number == "W12345678" and roe.submitted_at is not None
    other = make_roe(org)
    mark_ready(other)
    with pytest.raises(RoeError) as caught:
        submit(other, "W12345678")
    assert code(caught.value) == "roe.serial_taken"


def test_amended_roe(org: Any) -> None:
    roe = make_roe(org, payroll_reference="EMP-0042", comments="Seasonal layoff")
    add_payment(roe, "17A", "800.00", code="2")
    add_payment(roe, "17C", "4000.00", code="Y00")
    with pytest.raises(RoeError) as caught:
        amend(roe)
    assert code(caught.value) == "roe.amend_status"
    mark_ready(roe)
    submit(roe, "W12345678")

    amendment = amend(roe)
    assert amendment.status == ROEStatus.DRAFT and amendment.amends_id == roe.pk
    assert amendment.serial_number == "" and amendment.submitted_at is None
    assert (amendment.payroll_reference, amendment.comments) == ("EMP-0042", "Seasonal layoff")
    with org_context(org):
        assert amendment.pay_periods.count() == 14
        assert sorted(amendment.payments.values_list("block", "code")) == [
            ("17A", "2"),
            ("17C", "Y00"),
        ]
    assert open_amendment(roe) == amendment
    with pytest.raises(RoeError) as caught:
        amend(roe)
    assert code(caught.value) == "roe.amendment_open"

    # Correct the insurable hours on the amendment and submit it: the original is amended.
    with org_context(org):
        amendment.insurable_hours = Decimal("1072.50")
        amendment.save()
    mark_ready(amendment)
    submit(amendment, "W12345679")
    roe.refresh_from_db()
    amendment.refresh_from_db()
    assert roe.status == ROEStatus.AMENDED and amendment.status == ROEStatus.SUBMITTED
    with org_context(org):
        assert ROE.objects.filter(worker=roe.worker).count() == 2
    with pytest.raises(RoeError) as caught:
        amend(roe)  # the amended original can't be amended again; amend the latest one
    assert code(caught.value) == "roe.amend_status"
