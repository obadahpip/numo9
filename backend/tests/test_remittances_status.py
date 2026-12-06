"""N-07-T08 — remittance status machine, the hourly job and the 7 / 3 / 1-day reminders.

Acceptance: reminder sent once per threshold (integration: the job run on each day around the
due date, twice a day, sends 7, 3, 1 and the overdue notice once each, in the app, to the
owners, admins and payroll members). Also: the status targets (open while the period runs, due,
overdue, paid, back to due when a run posted after payment leaves a balance, open with nothing to
remit), one audit event per move and the hooks, the job's counts, no reminder for a paid
remittance, a missed day sends only the latest milestone, the beat entry.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from freezegun import freeze_time

from numo9.audit.models import AuditEvent
from numo9.notifications.models import Notification
from numo9.payroll.models import PayRunLine
from numo9.payroll.posting import post
from numo9.remittances import status
from numo9.remittances.aggregation import refresh
from numo9.remittances.models import Remittance, RemittanceReminder
from numo9.remittances.status import due_milestone, run_daily, sync, target
from numo9.tenancy.context import org_context
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile

pytestmark = pytest.mark.django_db

D = dt.date
NOON_TORONTO = "17:00:00"  # 12:00 in Toronto (EST, UTC−5)


def at(day: dt.date, hour: str = NOON_TORONTO) -> str:
    return f"{day.isoformat()} {hour}"


@pytest.fixture
def ctx() -> dict[str, Any]:
    with freeze_time(at(D(2026, 12, 6)), tick=True):
        org = chart_org()
        org.time_zone = "America/Toronto"
        org.save()
        team = payroll_team(org)
        profile(org, "regular")
        post(approved_run(org, team), team["dana"])
        remittance = refresh(org, PAY_DATE)  # December 2026, due Fri Jan 15, 2027
    assert remittance is not None
    return {"org": org, "team": team, "rem": remittance}


def reload(rem: Remittance) -> Remittance:
    with org_context(rem.organisation):
        found: Remittance = Remittance.objects.get(pk=rem.pk)
        return found


def test_targets(ctx: dict[str, Any]) -> None:
    rem = ctx["rem"]
    assert rem.status == "open" and rem.due_date == D(2027, 1, 15)
    assert target(rem, D(2026, 12, 31)) == "open"  # the period is still running
    assert target(rem, D(2027, 1, 1)) == "due"
    assert target(rem, D(2027, 1, 15)) == "due"  # due today: not late yet
    assert target(rem, D(2027, 1, 16)) == "overdue"
    rem.paid_amount = rem.amount
    assert target(rem, D(2027, 1, 16)) == "paid"
    rem.paid_amount = rem.amount - Decimal("0.01")
    assert target(rem, D(2027, 1, 10)) == "due"  # a cent short is not paid
    rem.amount = rem.paid_amount = Decimal("0.00")
    assert target(rem, D(2027, 1, 20)) == "open"  # nothing to remit


def test_sync_records_each_move_and_calls_the_hooks(ctx: dict[str, Any]) -> None:
    rem, seen = ctx["rem"], []
    status.STATUS_HOOKS.append(lambda r, before, after: seen.append((before, after)))
    try:
        with org_context(rem.organisation):
            sync(rem, D(2027, 1, 4))
            sync(rem, D(2027, 1, 4))  # no change, no event
            sync(rem, D(2027, 1, 18))
            Remittance.objects.filter(pk=rem.pk).update(paid_amount=rem.amount)
            rem = Remittance.objects.get(pk=rem.pk)
            sync(rem, D(2027, 1, 18), actor=ctx["team"]["dana"])
    finally:
        status.STATUS_HOOKS.pop()
    assert seen == [("open", "due"), ("due", "overdue"), ("overdue", "paid")]
    with org_context(rem.organisation):
        events = list(
            AuditEvent.objects.filter(
                object_id=str(rem.public_id),
                action__in=[f"remittances.remittance.{s}" for s in ("due", "overdue", "paid")],
            )
            .order_by("id")
            .values_list("action", "changes", "actor_user")
        )
    assert events == [
        ("remittances.remittance.due", {"status": ["open", "due"]}, None),
        ("remittances.remittance.overdue", {"status": ["due", "overdue"]}, None),
        ("remittances.remittance.paid", {"status": ["overdue", "paid"]}, ctx["team"]["dana"].pk),
    ]
    with org_context(rem.organisation):
        paid_event = AuditEvent.objects.filter(action="remittances.remittance.paid").first()
    assert paid_event is not None and paid_event.meta == {
        "period": "2026-12-01 – 2026-12-31",
        "due_date": "2027-01-15",
        "amount": "1541.90",
        "balance": "0.00",
    }


def test_a_run_after_payment_brings_it_back_to_due(ctx: dict[str, Any]) -> None:
    from tests.remittance_helpers import posted_run

    rem, org, team = ctx["rem"], ctx["org"], ctx["team"]
    with org_context(org):
        Remittance.objects.filter(pk=rem.pk).update(paid_amount=rem.amount)
    with freeze_time(at(D(2027, 1, 5)), tick=True):
        rem = refresh(org, PAY_DATE)
        assert rem is not None and rem.status == "paid"
        with org_context(org):
            worker = PayRunLine.objects.filter(run__run_type="regular").first().worker  # type: ignore[union-attr]
        posted_run(
            org,
            team,
            [(worker, [("earning", "bonus", "500.00"), ("statutory", "income_tax", "120.00")])],
            pay_date=D(2026, 12, 30),
        )
        rem = refresh(org, PAY_DATE)
    assert rem is not None
    assert (rem.status, rem.balance, rem.recalculated_after_payment) == (
        "due",
        Decimal("120.00"),
        True,
    )


def test_reminders_once_per_threshold(ctx: dict[str, Any]) -> None:
    """The job runs twice a day from Jan 1 to Jan 20, 2027 (due Fri Jan 15)."""
    org, rem = ctx["org"], ctx["rem"]
    sent: list[tuple[str, tuple[int, ...]]] = []
    day = D(2027, 1, 1)
    while day <= D(2027, 1, 20):
        for hour in ("14:00:00", "22:00:00"):
            with freeze_time(at(day, hour)):
                run_daily()
        with org_context(org):
            milestones = tuple(
                RemittanceReminder.objects.filter(remittance=rem)
                .order_by("-milestone")
                .values_list("milestone", flat=True)
            )
        if not sent or sent[-1][1] != milestones:
            sent.append((day.isoformat(), milestones))
        day += dt.timedelta(days=1)
    assert sent == [
        ("2027-01-01", ()),
        ("2027-01-08", (7,)),
        ("2027-01-12", (7, 3)),
        ("2027-01-14", (7, 3, 1)),
        ("2027-01-16", (7, 3, 1, 0)),
    ]
    assert reload(rem).status == "overdue"
    with org_context(org):
        notes = list(
            Notification.objects.filter(organisation=org)
            .order_by("id")
            .values_list("recipient__name", "title_key")
        )
        rows = list(
            RemittanceReminder.objects.order_by("-milestone").values_list("recipients", flat=True)
        )
    people = ["Dana Lee", "Omar Haddad", "Sam Patel", "Noor Ali"]  # payroll, owner, 2 admins
    assert notes == [
        *[(p, "notifications.remittances.due") for p in people] * 3,
        *[(p, "notifications.remittances.overdue") for p in people],
    ]
    assert rows == [4, 4, 4, 4]


def test_job_counts_missed_days_and_paid(ctx: dict[str, Any]) -> None:
    org, rem = ctx["org"], ctx["rem"]
    with freeze_time(at(D(2027, 1, 13))):  # nothing ran before: only the 3-day reminder
        assert run_daily() == {
            "checked": 1,
            "moved": 1,
            "reminder_7": 0,
            "reminder_3": 1,
            "reminder_1": 0,
            "reminder_0": 0,
        }
    with org_context(org):
        assert list(RemittanceReminder.objects.values_list("milestone", flat=True)) == [3]
        Remittance.objects.filter(pk=rem.pk).update(paid_amount=rem.amount)
    with freeze_time(at(D(2027, 1, 14))):
        assert run_daily()["reminder_1"] == 0  # paid: synced, no reminder
    assert reload(rem).status == "paid"
    with freeze_time(at(D(2027, 1, 20))):
        assert run_daily()["checked"] == 0  # settled remittances are skipped
    assert due_milestone(reload(rem), D(2027, 1, 20)) is None


def test_beat_entry() -> None:
    entry = settings.CELERY_BEAT_SCHEDULE[status.JOB]
    assert entry["task"] == "numo9.remittances.daily"
