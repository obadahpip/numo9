"""Pay-run approval (N-02-T08): approval limits (A-03), routing, notifications (A-07).

- ``submit_for_approval(run, user)`` — calculated → submitted (``runs.submit``: not stale, no
  negative net pay); records the step with the people who may approve the run's **approval
  amount** (gross + employer cost) and notifies them — never the preparer.
- ``approve(run, user)`` — submitted → approved when ``user`` didn't prepare the run (creator or
  submitter: ``approval.self_approval``) and the amount is within their **pay-run approval limit**
  (A-03 ``assert_can_approve``: the lowest of their own and their roles' limits; no limit, no
  approval). **Over the limit, the run is routed**: it stays submitted, the step "sent to the
  next approver" is recorded with the people whose limit covers it (the preparer and the refused
  user left out), they are notified, and ``ApprovalLimitExceeded`` (403
  ``approval.limit_exceeded``, message naming them: "You can approve pay runs up to 20,000.00 …
  Ask Omar Haddad to approve it.") is raised **after** the routing commits. The preparer hears
  the approval.
- ``send_back(run, user, reason)`` — submitted / approved → calculated with the reason; the
  preparer hears it.
- ``approval_status(run, user)`` — for the screen's limit indicator: the amount, the user's
  limit, whether it covers the amount, whether they prepared the run, and who may approve.

Who may approve is always read from the database at the moment of the action (a limit changed
mid-approval applies when they commit).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction

from numo9.rbac.approvals import (
    ApprovalLimitExceeded,
    Approver,
    assert_can_approve,
    effective_limit,
    eligible_approvers,
)
from numo9.rbac.models import ApprovalDocumentType
from numo9.tenancy.context import org_context

from . import notifications
from . import runs as machine
from .audit import record
from .models import ApprovalAction, PayRun, PayRunApproval, PayRunStatus

DOC_TYPE = ApprovalDocumentType.PAY_RUN


def _approvers(approvers: list[Approver]) -> list[dict[str, str]]:
    return [{"id": a.public_id, "name": a.name, "limit": f"{a.limit:.2f}"} for a in approvers]


def _step(run: PayRun, action: str, actor: Any, **fields: Any) -> PayRunApproval:
    from numo9.audit.on_behalf import acting_for

    person = machine.person(actor)
    step = PayRunApproval(
        organisation_id=run.organisation_id,
        run=run,
        action=action,
        actor=person,
        amount=run.approval_amount,
        # N-10-T04: practice staff act on behalf of their practice.
        practice=acting_for(person, run.organisation_id),
        **fields,
    )
    step.save()
    return step


def next_approvers(run: PayRun, *, besides: Any = None) -> list[Approver]:
    """People with access whose pay-run limit covers the amount and who may approve pay runs
    there (``payroll.runs.approve`` — a practice payroll specialist only when the organisation
    delegated approval, N-10-T02); never the preparer."""
    exclude = [*notifications.preparers(run), besides]
    found = eligible_approvers(
        DOC_TYPE, run.approval_amount, organisation=run.organisation, exclude=exclude
    )
    return may_approve(run, found)


def may_approve(run: PayRun, found: list[Approver]) -> list[Approver]:
    """``found`` without the people who may not approve pay runs in the organisation."""
    from numo9.accounts.models import User
    from numo9.rbac.resolver import has_perm

    from .permissions import RUNS_APPROVE

    people = User.objects.in_bulk([a.user_id for a in found])
    return [
        a
        for a in found
        if a.user_id in people and has_perm(people[a.user_id], run.organisation, RUNS_APPROVE.key)
    ]


def _users(approvers: list[Approver]) -> list[Any]:
    from numo9.accounts.models import User

    return list(User.objects.filter(pk__in=[a.user_id for a in approvers]))


def submit_for_approval(run: PayRun, user: Any) -> PayRun:
    with org_context(run.organisation), transaction.atomic():
        submitted = machine.submit(run, user)
        approvers = next_approvers(submitted)
        _step(submitted, ApprovalAction.SUBMITTED, user, approvers=_approvers(approvers))
        notifications.on_commit(
            notifications.SUBMITTED,
            _users(approvers),
            submitted,
            notifications.params(submitted, user),
        )
        return submitted


def approve(run: PayRun, user: Any) -> PayRun:
    """Approve within the limit, else route to the next approvers (module docstring)."""
    refused: ApprovalLimitExceeded | None = None
    with org_context(run.organisation), transaction.atomic():
        current = machine.locked(run)
        machine.assert_transition(current, PayRunStatus.APPROVED)
        machine.assert_not_preparer(user, current)
        amount = current.approval_amount
        try:
            limit = assert_can_approve(
                machine.person(user),
                DOC_TYPE,
                amount,
                organisation=current.organisation,
                exclude=notifications.preparers(current),
            )
        except ApprovalLimitExceeded as error:
            approvers = may_approve(current, list(error.next_approvers))
            # Name only people who may approve pay runs here (N-10-T02).
            refused = ApprovalLimitExceeded(
                doc_type=error.doc_type,
                amount=error.amount,
                limit=error.limit,
                next_approvers=approvers,
            )
            _step(
                current,
                ApprovalAction.ROUTED,
                user,
                limit=error.limit,
                approvers=_approvers(approvers),
            )
            record(
                current,
                "routed",
                current.status,
                machine.person(user),
                limit=f"{error.limit:.2f}" if error.limit is not None else None,
                approvers=[a.name for a in approvers],
            )
            notifications.on_commit(
                notifications.ROUTED,
                _users(approvers),
                current,
                notifications.params(
                    current,
                    user,
                    limit=_money(error.limit) if error.limit is not None else "0.00",
                ),
            )
        else:
            approved = machine.approve(current, user, limit=limit)
            _step(approved, ApprovalAction.APPROVED, user, limit=limit)
            notifications.on_commit(
                notifications.APPROVED,
                notifications.preparers(approved, besides=machine.person(user)),
                approved,
                notifications.params(approved, user),
            )
            return approved
    raise refused  # the routing above is committed; the approver is told who may approve


def _money(value: Decimal) -> str:
    from numo9.documents.formatting import format_money

    return format_money(value)


def send_back(run: PayRun, user: Any, reason: str) -> PayRun:
    with org_context(run.organisation), transaction.atomic():
        returned = machine.send_back(run, user, reason)
        text = " ".join((reason or "").split())
        _step(returned, ApprovalAction.SENT_BACK, user, reason=text)
        recipients = notifications.preparers(returned, besides=machine.person(user))
        # send_back clears the submitter: tell the person who submitted it too.
        last = (
            PayRunApproval.objects.filter(run=returned, action=ApprovalAction.SUBMITTED)
            .order_by("-created_at", "-id")
            .first()
        )
        submitter = last.actor if last is not None else None
        if submitter is not None and submitter not in (*recipients, machine.person(user)):
            recipients.append(submitter)
        notifications.on_commit(
            notifications.SENT_BACK,
            recipients,
            returned,
            notifications.params(returned, user, reason=text),
        )
        return returned


def approval_status(run: PayRun, user: Any) -> dict[str, Any]:
    """The limit indicator of the approve step (module docstring)."""
    with org_context(run.organisation):
        amount = run.approval_amount
        limit = effective_limit(machine.person(user), DOC_TYPE, organisation=run.organisation)
        approvers = next_approvers(run, besides=machine.person(user))
        return {
            "amount": f"{amount:.2f}",
            "limit": None if limit is None else f"{limit:.2f}",
            "within_limit": limit is not None and amount <= limit,
            "is_preparer": machine.is_preparer(machine.person(user), run),
            "next_approvers": _approvers(approvers),
        }
