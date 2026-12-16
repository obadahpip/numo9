"""Employee self-service notifications (Y-03-T23): what the employee is told, in the app and on
their phone (push goes with every in-app event, Y-01-T26), each with a link to the self-service
page that shows it — the mobile app opens the matching screen from the same link
(``mobile/src/links/parse.ts``):

- ``self_service.pay_stub_ready`` — a stub of a generation is ready (N-05):
  ``/o/<org>/me/pay?stub=<line>``;
- ``self_service.slip_issued`` — the year's slips are issued (N-08):
  ``/o/<org>/me/slips?slip=<issue>``;
- ``self_service.claim_approved`` / ``claim_rejected`` (with the reason) /
  ``claim_reimbursed`` (its reimbursement bill is paid) — E-04: ``/o/<org>/me/claims?claim=<id>``;
- ``self_service.timesheet_reminder`` — Friday, time of this week still to submit:
  ``/o/<org>/me/timesheets?week=<monday>``;
- ``leave.request_approved`` / ``leave.request_rejected`` (M-03, ``numo9.leave.routing``) — the
  employee's copy links to ``/o/<org>/me/leave?request=<id>``.

**Once.** A stub, a slip issue, a reimbursement and a week's reminder are told once per person:
a notification with the same message and link already in their inbox is not sent again (a
retried job, a second ``finish``, a bill paid, reopened and paid again). A claim decision is told
at each decision (a claim rejected, sent again and rejected again is told twice).

Only people linked to the worker (``worker_users.user_of``) are told about pay and slips; the
claimant about their claim; the time entries' person about their week.
"""

from __future__ import annotations

import datetime as dt
from functools import partial
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import IN_APP, register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

C = NotificationCategory

STUB_READY = "self_service.pay_stub_ready"
SLIP_ISSUED = "self_service.slip_issued"
CLAIM_APPROVED = "self_service.claim_approved"
CLAIM_REJECTED = "self_service.claim_rejected"
CLAIM_REIMBURSED = "self_service.claim_reimbursed"
TIMESHEET_REMINDER = "self_service.timesheet_reminder"
REMINDER_JOB = "numo9.people.timesheet_reminders"

# Pay stubs and slips are emailed already (N-05-T05, N-08): in the app (and phone) only.
register_event(
    STUB_READY, C.SYSTEM, title_key="notifications.self_service.stub_ready", channels=(IN_APP,)
)
register_event(
    SLIP_ISSUED, C.SYSTEM, title_key="notifications.self_service.slip_issued", channels=(IN_APP,)
)
register_event(CLAIM_APPROVED, C.APPROVALS, title_key="notifications.self_service.claim_approved")
register_event(CLAIM_REJECTED, C.APPROVALS, title_key="notifications.self_service.claim_rejected")
register_event(
    CLAIM_REIMBURSED,
    C.SYSTEM,
    title_key="notifications.self_service.claim_reimbursed",
    channels=(IN_APP,),
)
register_event(
    TIMESHEET_REMINDER,
    C.REMINDERS,
    title_key="notifications.self_service.timesheet_reminder",
    channels=(IN_APP,),
)
register_text(
    "notifications.self_service.stub_ready",
    _("Your pay stub is ready"),
    _("Pay date %(pay_date)s. Open it to see your pay and deductions."),
)
register_text(
    "notifications.self_service.slip_issued",
    _("Your %(tax_year)s tax slips are ready"),
    _("%(slips)s issued by %(organisation)s."),
)
register_text(
    "notifications.self_service.claim_approved",
    _("Your expense claim %(number)s was approved"),
    _("%(person)s approved it. The reimbursement is on its way."),
)
register_text(
    "notifications.self_service.claim_rejected",
    _("Your expense claim %(number)s was rejected"),
    _("%(person)s rejected it: %(reason)s"),
)
register_text(
    "notifications.self_service.claim_reimbursed",
    _("Your expense claim %(number)s was reimbursed"),
    _("Paid on %(date)s."),
)
register_text(
    "notifications.self_service.timesheet_reminder",
    _("Submit your timesheet for the week of %(week)s"),
    _("%(hours)s h are still to submit."),
)


# ---- links ---------------------------------------------------------------------------------------


def stub_link(organisation: Any, line: Any) -> str:
    return f"/o/{organisation.public_id}/me/pay?stub={line.public_id}"


def slip_link(organisation: Any, issue: Any) -> str:
    return f"/o/{organisation.public_id}/me/slips?slip={issue.public_id}"


def claim_link(claim: Any) -> str:
    return f"/o/{claim.organisation.public_id}/me/claims?claim={claim.public_id}"


def leave_link(request: Any) -> str:
    return f"/o/{request.organisation.public_id}/me/leave?request={request.public_id}"


def timesheet_link(organisation: Any, monday: dt.date) -> str:
    return f"/o/{organisation.public_id}/me/timesheets?week={monday.isoformat()}"


# ---- sending -------------------------------------------------------------------------------------


def _told(user: Any, organisation: Any, title_key: str, link: str) -> bool:
    from numo9.notifications.models import Notification
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        return bool(
            Notification.objects.filter(recipient=user, title_key=title_key, link=link).exists()
        )


def _send(
    event: str, user: Any, organisation: Any, params: dict[str, Any], link: str, once: bool
) -> bool:
    from numo9.notifications.events import get_event
    from numo9.notifications.services import notify

    if user is None:
        return False
    if once and _told(user, organisation, get_event(event).title_key, link):
        return False
    notify(event, [user], organisation=organisation, params=params, link=link)
    return True


def _later(*args: Any) -> None:
    transaction.on_commit(partial(_send, *args))


# ---- pay stubs and slips -------------------------------------------------------------------------


def stubs_ready(batch: Any) -> int:
    """Tell each employee of the generation whose current stub is ready (once per stub)."""
    from numo9.payroll.models import PayStub, PayStubStatus
    from numo9.tenancy.context import org_context

    from .worker_users import user_of

    sent = 0
    organisation = batch.organisation
    with org_context(organisation):
        stubs = list(
            PayStub.objects.filter(batch=batch, status=PayStubStatus.READY, is_current=True)
            .select_related("line", "run", "worker")
            .order_by("pk")
        )
        for stub in stubs:
            user = user_of(stub.worker)
            sent += _send(
                STUB_READY,
                user,
                organisation,
                {"pay_date": stub.run.pay_date.isoformat()},
                stub_link(organisation, stub.line),
                True,
            )
    return sent


def slips_issued(rows: list[Any]) -> int:
    """Tell each employee about the slips just issued to them (one message per person)."""
    from .worker_users import user_of

    by_worker: dict[int, list[Any]] = {}
    for row in rows:
        by_worker.setdefault(row.worker_id, []).append(row)
    sent = 0
    for issued in by_worker.values():
        first = issued[0]
        organisation = first.organisation
        labels = sorted({str(r.get_slip_type_display()) for r in issued})
        sent += _send(
            SLIP_ISSUED,
            user_of(first.worker),
            organisation,
            {
                "tax_year": str(first.slip_year.tax_year),
                "slips": ", ".join(labels),
                "organisation": organisation.name,
            },
            slip_link(organisation, first),
            True,
        )
    return sent


# ---- expense claims ------------------------------------------------------------------------------


def claim_decided(claim: Any) -> None:
    """On commit: the claimant is told the decision (never the person who decided)."""
    if claim.claimant_id is None or claim.claimant_id == claim.decided_by_id:
        return
    approved = claim.status == "approved"
    person = claim.decided_by
    name = (getattr(person, "name", "") or getattr(person, "email", "")) if person else ""
    _later(
        CLAIM_APPROVED if approved else CLAIM_REJECTED,
        claim.claimant,
        claim.organisation,
        {
            "number": claim.number,
            "title": claim.title,
            "person": name,
            "reason": claim.rejection_reason,
        },
        claim_link(claim),
        False,
    )


def claim_reimbursed(bill: Any) -> None:
    """On commit, when the reimbursement bill of a claim is paid: the claimant is told once."""
    from numo9.purchases.models import BillPayment, BillPaymentStatus, ExpenseClaim

    claim = (
        ExpenseClaim._base_manager.filter(bill_id=bill.pk, deleted_at__isnull=True)
        .select_related("claimant", "organisation")
        .first()
    )
    if claim is None:
        return
    paid_on = (
        BillPayment._base_manager.filter(bill_id=bill.pk, status=BillPaymentStatus.POSTED)
        .order_by("-date")
        .values_list("date", flat=True)
        .first()
    )
    _later(
        CLAIM_REIMBURSED,
        claim.claimant,
        claim.organisation,
        {"number": claim.number, "date": (paid_on or dt.date.today()).isoformat()},
        claim_link(claim),
        True,
    )


def on_bill_saved(sender: Any, instance: Any, **kwargs: Any) -> None:
    """``post_save`` of a bill: paid (its status saved as Paid) → the claim's reimbursement."""
    fields = kwargs.get("update_fields")
    if fields is not None and "status" not in fields:
        return
    if instance.status != "paid" or kwargs.get("raw"):
        return
    claim_reimbursed(instance)


# ---- timesheets ----------------------------------------------------------------------------------


def remind_timesheets(today: dt.date | None = None) -> int:
    """The Friday reminder: each self-service person with time of this week still in draft (or
    sent back) is reminded once for the week."""
    from collections import defaultdict

    from django.utils import timezone

    from numo9.tenancy.context import org_context
    from numo9.timesheets.models import TimeEntry

    from .selfservice_models import WorkerUser

    day = today or timezone.localdate()
    monday = day - dt.timedelta(days=day.weekday())
    rows = (
        TimeEntry._base_manager.filter(
            deleted_at__isnull=True,
            date__gte=monday,
            date__lte=monday + dt.timedelta(days=6),
            status__in=("draft", "rejected"),
            timer_started_at__isnull=True,
        )
        .select_related("organisation", "user")
        .order_by("organisation_id", "user_id")
    )
    minutes: dict[tuple[int, int], int] = defaultdict(int)
    people: dict[tuple[int, int], tuple[Any, Any]] = {}
    for entry in rows:
        key = (entry.organisation_id, entry.user_id)
        minutes[key] += int(entry.minutes or 0)
        people[key] = (entry.organisation, entry.user)
    linked = set(
        WorkerUser._base_manager.filter(
            deleted_at__isnull=True, user_id__in={k[1] for k in people}
        ).values_list("organisation_id", "user_id")
    )
    sent = 0
    for key, (organisation, user) in people.items():
        if key not in linked or not user.is_active:
            continue
        total = minutes[key]
        with org_context(organisation):
            sent += _send(
                TIMESHEET_REMINDER,
                user,
                organisation,
                {"week": monday.isoformat(), "hours": f"{total // 60}:{total % 60:02d}"},
                timesheet_link(organisation, monday),
                True,
            )
    return sent


__all__ = [
    "CLAIM_APPROVED",
    "CLAIM_REIMBURSED",
    "CLAIM_REJECTED",
    "SLIP_ISSUED",
    "STUB_READY",
    "TIMESHEET_REMINDER",
    "claim_decided",
    "claim_reimbursed",
    "leave_link",
    "on_bill_saved",
    "remind_timesheets",
    "slips_issued",
    "stubs_ready",
]
