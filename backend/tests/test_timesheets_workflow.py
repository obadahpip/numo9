"""J-02-T06 — submit → approve / reject; unapprove; approver ≠ submitter: self-approval is
impossible, whatever the role. Approved time is recorded once."""

from __future__ import annotations

from typing import Any

import pytest
from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.timesheets.models import TimeEntry, TimeEntryStatus, TimesheetError
from numo9.timesheets.workflow import (
    TimesheetRefused,
    approve,
    reject,
    reopen_rejected,
    submit,
    unapprove,
)
from tests.timesheet_helpers import MONDAY, books, entry, member

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    ctx = books()
    ctx["reviewer"] = member(ctx["org"], "riley@maple.ca", "Riley Ng", "admin")
    return ctx


def fresh(item: TimeEntry) -> TimeEntry:
    with org_context(item.organisation):
        found: TimeEntry = TimeEntry.objects.get(pk=item.pk)
        return found


def test_submit_then_approve(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    mine = entry(ctx["alex"], ctx["reno"], minutes=90, created_by=ctx["alex"])
    done = submit(org, [mine], ctx["alex"])
    assert [e.pk for e in done.done] == [mine.pk]
    row = fresh(mine)
    assert row.status == TimeEntryStatus.SUBMITTED and row.submitted_by == ctx["alex"]
    approved = approve(org, [mine], ctx["owner"])
    assert len(approved.done) == 1 and approved.skipped == []
    row = fresh(mine)
    assert row.status == TimeEntryStatus.APPROVED and row.decided_by == ctx["owner"]


def test_self_approval_is_impossible(ctx: dict[str, Any]) -> None:
    org, owner = ctx["org"], ctx["owner"]
    # The owner has every permission, but not over their own time…
    own = entry(owner, ctx["reno"], created_by=owner)
    submit(org, [own], owner)
    outcome = approve(org, [own], owner)
    assert outcome.done == [] and outcome.skipped[0]["code"] == "timesheets.entry.self_approval"
    assert fresh(own).status == TimeEntryStatus.SUBMITTED
    # …nor over time they entered or submitted for someone else.
    entered = entry(ctx["alex"], ctx["reno"], minutes=30, created_by=owner)
    submit(org, [entered], owner)
    assert approve(org, [entered], owner).skipped[0]["code"] == "timesheets.entry.self_approval"
    assert reject(org, [entered], owner, "No").done == []
    assert len(approve(org, [own, entered], ctx["reviewer"]).done) == 2


def test_approval_needs_the_permission(ctx: dict[str, Any]) -> None:
    item = entry(ctx["alex"], ctx["reno"], created_by=ctx["alex"])
    submit(ctx["org"], [item], ctx["alex"])
    with pytest.raises(TimesheetRefused) as refused:
        approve(ctx["org"], [item], ctx["jo"])  # an employee
    assert refused.value.code == "timesheets.entry.no_permission"


def test_approved_time_is_recorded_once(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    item = entry(ctx["alex"], ctx["reno"], created_by=ctx["alex"])
    submit(org, [item], ctx["alex"])
    approve(org, [item], ctx["owner"])
    stamp = fresh(item).decided_at
    again = approve(org, [item], ctx["reviewer"])
    assert again.done == [] and again.skipped[0]["code"] == "timesheets.entry.already_approved"
    row = fresh(item)
    assert row.decided_by == ctx["owner"] and row.decided_at == stamp
    resubmitted = submit(org, [item], ctx["alex"])  # duplicate submission
    assert resubmitted.skipped[0]["code"] == "timesheets.entry.already_submitted"
    assert fresh(item).status == TimeEntryStatus.APPROVED


def test_reject_needs_a_reason_and_returns_to_draft_on_edit(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    item = entry(ctx["alex"], ctx["reno"], created_by=ctx["alex"])
    submit(org, [item], ctx["alex"])
    with pytest.raises(TimesheetRefused) as refused:
        reject(org, [item], ctx["owner"], "  ")
    assert refused.value.code == "timesheets.entry.reason_required"
    reject(org, [item], ctx["owner"], reasons={str(item.public_id): "Wrong day: the 26th."})
    row = fresh(item)
    assert row.status == TimeEntryStatus.REJECTED
    assert row.rejection_reason == "Wrong day: the 26th."
    with org_context(org):
        reopen_rejected(row)
        row.minutes = 45
        row.save()
    row = fresh(item)
    assert row.status == TimeEntryStatus.DRAFT and row.rejection_reason == "Wrong day: the 26th."
    submit(org, [row], ctx["alex"])
    assert fresh(item).rejection_reason == ""  # cleared when sent again


def test_unapprove_to_edit_after_approval(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    item = entry(ctx["alex"], ctx["reno"], created_by=ctx["alex"])
    submit(org, [item], ctx["alex"])
    approve(org, [item], ctx["owner"])
    row = fresh(item)
    with org_context(org):
        row.minutes = 120
        with pytest.raises(TimesheetError):
            row.save()
    with pytest.raises(TimesheetRefused):
        unapprove(org, [item], ctx["alex"])  # an employee can't
    done = unapprove(org, [item], ctx["reviewer"])
    assert len(done.done) == 1
    row = fresh(item)
    assert row.status == TimeEntryStatus.DRAFT and row.decided_by is None
    with org_context(org):
        row.minutes = 120
        row.save()


def test_billed_time_cant_be_unapproved(ctx: dict[str, Any]) -> None:
    item = entry(ctx["alex"], ctx["reno"], created_by=ctx["alex"])
    with org_context(ctx["org"]):
        item.status = TimeEntryStatus.BILLED
        item.save()
    outcome = unapprove(ctx["org"], [item], ctx["owner"])
    assert outcome.skipped[0]["code"] == "timesheets.entry.billed"


def test_running_timers_are_not_submitted(ctx: dict[str, Any]) -> None:
    timer = entry(ctx["alex"], ctx["reno"], minutes=None, timer_started_at=timezone.now())
    outcome = submit(ctx["org"], [timer], ctx["alex"])
    assert outcome.skipped[0]["code"] == "timesheets.entry.running"


def test_bulk_approve_mixed(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    many = [entry(ctx["alex"], ctx["reno"], MONDAY, 10, created_by=ctx["alex"]) for _ in range(5)]
    draft = entry(ctx["jo"], ctx["reno"], MONDAY, 10, created_by=ctx["jo"])
    submit(org, many, ctx["alex"])
    outcome = approve(org, [*many, draft], ctx["owner"])
    assert len(outcome.done) == 5
    assert [s["code"] for s in outcome.skipped] == ["timesheets.entry.not_submitted"]
