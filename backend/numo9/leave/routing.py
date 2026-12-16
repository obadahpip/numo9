"""Approval routing and notifications of leave requests (M-03-T09, A-07).

**Who approves** (``route(request)`` → ``Route``):

1. the employee's **manager** on the first day of leave — the M-02 "reports to" resolver
   (``people.assignments.reports_to``: the manager of the primary assignment that day) — when
   the manager has a Numo9 user and isn't the person asking;
2. otherwise **HR**: the people of the organisation (members and the staff of practices serving
   it) who hold ``hr.leave.approve`` — never the person asking.

On submit the request records ``routed_to`` (manager / hr) and ``approver`` (the manager's
user), and the approvers are notified (``leave.request_submitted``, in the app and by email per
their preferences — category Approvals). The decision notifies the employee and whoever submitted
for them (``leave.request_approved`` / ``leave.request_rejected``, with the reason) — rendered in
each reader's language at read time (A-07). Notifications go out when the transaction commits.

**Who may decide** (``assert_can_decide(request, user)``): the manager the request was sent to,
or anyone with ``hr.leave.approve`` (HR can always step in). **Nobody approves their own leave**:
the employee (their user), and whoever created or submitted the request, are refused with the
A-03 segregation-of-duties error ``approval.self_approval`` (403) — even with HR rights; their
request goes to someone else.

**Worker ↔ user.** ``user_for_worker`` is a thin wrapper over the explicit self-service link
(M-06-T02, ``numo9.people.worker_users.user_of``: the active user linked to the worker — set when
the employee accepts their self-service invitation or HR links them). A worker without a link has
no user: the request goes to HR and nobody is notified as the employee.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import partial
from typing import Any

from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from .models import LeaveError, LeaveRequest, RouteKind
from .permissions import LEAVE_APPROVE

SUBMITTED = "leave.request_submitted"
APPROVED = "leave.request_approved"
REJECTED = "leave.request_rejected"

register_event(SUBMITTED, NotificationCategory.APPROVALS, title_key="notifications.leave.submitted")
register_event(APPROVED, NotificationCategory.APPROVALS, title_key="notifications.leave.approved")
register_event(REJECTED, NotificationCategory.APPROVALS, title_key="notifications.leave.rejected")
register_text(
    "notifications.leave.submitted",
    _("%(employee)s asked for leave: %(policy)s, %(dates)s"),
    _("%(days)s working days, waiting for your approval. %(note)s"),
)
register_text(
    "notifications.leave.approved",
    _("Your leave was approved: %(policy)s, %(dates)s"),
    _("%(person)s approved %(days)s working days."),
)
register_text(
    "notifications.leave.rejected",
    _("Your leave was rejected: %(policy)s, %(dates)s"),
    _("%(person)s rejected the request: %(reason)s"),
)


# ---- worker ↔ user (seam for M-06) ---------------------------------------------------------------


def user_for_worker(worker: Any) -> Any:
    """The Numo9 user of a worker — the self-service link (``numo9.people.worker_users``)."""
    from numo9.people.worker_users import user_of

    return user_of(worker)


# ---- routing -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Route:
    kind: str  # RouteKind
    manager: Any = None  # the manager (a worker) when routed to them
    approvers: list[Any] = field(default_factory=list)  # users notified


def requesters(request: LeaveRequest) -> set[int]:
    """User ids that may not decide the request: the employee, its creator and submitter."""
    people = {request.created_by_id, request.submitted_by_id}
    employee = user_for_worker(request.worker)
    if employee is not None:
        people.add(employee.pk)
    return {pk for pk in people if pk is not None}


def hr_approvers(organisation: Any, exclude: set[int] | None = None) -> list[Any]:
    """People with access to the organisation who hold ``hr.leave.approve``."""
    from numo9.accounts.models import User
    from numo9.rbac.resolver import has_perm
    from numo9.tenancy.models import OrganisationMember, PracticeMember

    members = OrganisationMember.objects.filter(organisation=organisation).values("user_id")
    staff = PracticeMember.objects.filter(
        practice__assignments__organisation=organisation, practice__assignments__active=True
    ).values("user_id")
    people = (
        User.objects.filter(is_active=True)
        .filter(Q(pk__in=members) | Q(pk__in=staff))
        .exclude(pk__in=exclude or set())
        .order_by("name", "pk")
    )
    return [person for person in people if has_perm(person, organisation, LEAVE_APPROVE.key)]


def route(request: LeaveRequest) -> Route:
    from numo9.people.assignments import reports_to

    blocked = requesters(request)
    manager = reports_to(request.worker, request.start_date)
    manager_user = user_for_worker(manager)
    if manager_user is not None and manager_user.pk not in blocked:
        return Route(RouteKind.MANAGER, manager, [manager_user])
    return Route(RouteKind.HR, None, hr_approvers(request.organisation, blocked))


def apply_route(request: LeaveRequest) -> Route:
    """Set who the request being submitted waits for (the caller saves it) and notify them when
    the transaction commits."""
    found = route(request)
    request.routed_to = found.kind
    request.approver = found.approvers[0] if found.kind == RouteKind.MANAGER else None
    _notify(SUBMITTED, request, found.approvers, person=request.submitted_by)
    return found


# ---- who may decide ------------------------------------------------------------------------------


def assert_can_decide(request: LeaveRequest, user: Any) -> None:
    """Refuse a decision by the requester (self-approval) or by someone not entitled to it."""
    from numo9.rbac.duties import SelfApprovalRefused
    from numo9.rbac.resolver import has_perm

    if user is None or getattr(user, "pk", None) is None:
        return  # a system process (no person): callers with a person always pass them
    if user.pk in requesters(request):
        raise SelfApprovalRefused(str(LeaveRequest._meta.verbose_name), "worker")
    if request.approver_id == user.pk:
        return
    if has_perm(user, request.organisation, LEAVE_APPROVE.key):
        return
    raise LeaveError.on(
        "approver",
        _("This request waits for %(who)s: only they or HR can decide it.")
        % {"who": _name(request.approver) if request.approver_id else _("HR")},
        "leave.request.not_approver",
    )


def can_decide(request: LeaveRequest, user: Any) -> bool:
    from numo9.i18n.errors import CatalogueError

    try:
        assert_can_decide(request, user)
    except (LeaveError, CatalogueError):
        return False
    return True


def decided(request: LeaveRequest, user: Any) -> None:
    """Tell the employee (and the submitter) the decision (on commit)."""
    employee = user_for_worker(request.worker)
    deciding = getattr(user, "pk", None)
    others = [
        p
        for p in (request.submitted_by,)
        if p is not None and p.pk != deciding and (employee is None or p.pk != employee.pk)
    ]
    event = APPROVED if request.status == "approved" else REJECTED
    if employee is not None and employee.pk != deciding:
        # Y-03-T23: the employee's copy opens their self-service (web and app).
        from numo9.people.self_service_notices import leave_link

        _notify(event, request, [employee], person=user, link=leave_link(request))
    if others:
        _notify(event, request, others, person=user)


# ---- notifications -------------------------------------------------------------------------------


def _name(user: Any) -> str:
    return str(getattr(user, "name", "") or getattr(user, "email", "") or "")


def _link(request: LeaveRequest) -> str:
    return f"/o/{request.organisation.public_id}/people/leave/requests/{request.public_id}"


def params(request: LeaveRequest, person: Any = None) -> dict[str, Any]:
    start, end = request.start_date.isoformat(), request.end_date.isoformat()
    return {
        "employee": request.worker.display_name,
        "policy": request.policy.name,
        "dates": start if start == end else f"{start} – {end}",
        "days": f"{request.days.normalize():f}",
        "note": request.note,
        "person": _name(person),
        "reason": request.decision_reason,
    }


def _send(
    event: str, recipients: list[Any], organisation: Any, data: dict[str, Any], link: str
) -> None:
    from numo9.notifications.services import notify

    if recipients:
        notify(event, recipients, organisation=organisation, params=data, link=link)


def _notify(
    event: str,
    request: LeaveRequest,
    recipients: list[Any],
    person: Any = None,
    link: str | None = None,
) -> None:
    transaction.on_commit(
        partial(
            _send,
            event,
            list(recipients),
            request.organisation,
            params(request, person),
            link or _link(request),
        )
    )


__all__ = [
    "APPROVED",
    "REJECTED",
    "SUBMITTED",
    "Route",
    "apply_route",
    "assert_can_decide",
    "can_decide",
    "decided",
    "hr_approvers",
    "params",
    "requesters",
    "route",
    "user_for_worker",
]
