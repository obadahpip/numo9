"""Direct-deposit capture flow (M-04-T07).

1. **Submit** — ``submit(worker, institution, transit, account, user, source, document=None)``:
   the employee in self-service (``self_service`` — only the worker's own linked user, M-06
   ``worker_users.assert_own``) or HR / payroll (``hr``) enters the three bank
   numbers (validated like the worker's: 3 / 5 / 7–12 digits) and attaches a void cheque or bank
   letter (an A-06 document of the organisation, virus-scanned; quarantined files refused). The
   numbers are encrypted (S-03 ``EncryptedField`` through ``numo9.people.pii``); a pending
   submission of the same worker is superseded. The worker's own bank details don't change yet.
2. **Verify** — ``verify(submission, user)``: by a signed-in user **other than the submitter**
   (payroll-diversion fraud guard — ``people.direct_deposit.self_verify``), with a document
   attached (``people.direct_deposit.no_document``): the numbers are copied onto the worker, the
   pay method becomes direct deposit, and the open onboarding checklist task ``direct_deposit``
   (M-04-T03) is completed. Or **reject** — ``reject(submission, user, reason)`` (reason required).
3. ``status(worker)`` — ``none`` / ``pending`` / ``verified`` (the worker's details are those of
   a verified submission) / ``unverified`` (details entered without a verified submission, e.g. by
   the M-01 profile). ``masked(submission)`` / ``pii.bank_masked(worker)`` are what HR sees
   (``•••• 4521``) — never the numbers.

Audit: the AuditedModel diffs record the encrypted fields as ``{"masked": true}`` and the actions
``people.direct_deposit.submitted`` / ``.verified`` / ``.rejected`` carry the source, the status
and the reviewer — never a bank number.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.service import record
from numo9.security.scrubbing import scrub_text

from . import pii
from .models import (
    DirectDepositSource,
    DirectDepositStatus,
    DirectDepositSubmission,
    PayMethod,
    PeopleError,
    Worker,
)

RECORD_TYPE = "people.DirectDepositSubmission"
NONE, PENDING, VERIFIED, UNVERIFIED = "none", "pending", "verified", "unverified"


def _signed_in(user: Any, field: str = "submitted_by") -> Any:
    if not getattr(user, "is_authenticated", False):
        raise PeopleError.on(
            field,
            _("Sign in to change direct-deposit details."),
            "people.direct_deposit.user_required",
        )
    return user


def pending_of(worker: Worker) -> DirectDepositSubmission | None:
    found: DirectDepositSubmission | None = DirectDepositSubmission.objects.filter(
        worker=worker, status=DirectDepositStatus.PENDING, deleted_at__isnull=True
    ).first()
    return found


def documents(submission: DirectDepositSubmission) -> list[Any]:
    from numo9.files.attachments import attachments_of

    return [a.document for a in attachments_of(RECORD_TYPE, submission.public_id)]


@transaction.atomic
def submit(
    worker: Worker,
    institution: str,
    transit: str,
    account: str,
    user: Any,
    source: str = DirectDepositSource.SELF_SERVICE,
    document: Any = None,
) -> DirectDepositSubmission:
    from numo9.files.attachments import attach

    _signed_in(user)
    if source not in DirectDepositSource.values:
        raise PeopleError.on("source", _("Unknown source."), "people.direct_deposit.source")
    if source == DirectDepositSource.SELF_SERVICE:
        from .worker_users import assert_own

        assert_own(worker, user)  # the worker's own linked user (M-06-T02), never by email
    row = DirectDepositSubmission(
        organisation_id=worker.organisation_id,
        worker=worker,
        source=source,
        submitted_by=user,
        created_by=user,
    )
    pii.set_bank(row, institution, transit, account)
    previous = pending_of(worker)
    if previous is not None:  # rolled back with the rest if the new details are refused
        previous.status = DirectDepositStatus.SUPERSEDED
        previous.save(update_fields=["status", "updated_at"])
    row.full_clean()
    row.save()
    if document is not None:
        attach(document, RECORD_TYPE, row.public_id, user=user)
    record(
        "people.direct_deposit.submitted",
        obj=worker,
        meta={"submission": str(row.public_id), "source": source, "document": document is not None},
        actor=user,
    )
    return row


@transaction.atomic
def attach_document(submission: DirectDepositSubmission, document: Any, user: Any) -> Any:
    from numo9.files.attachments import attach

    _signed_in(user)
    if submission.status != DirectDepositStatus.PENDING:
        raise _not_pending(submission)
    return attach(document, RECORD_TYPE, submission.public_id, user=user)


def _not_pending(submission: DirectDepositSubmission) -> PeopleError:
    return PeopleError.on(
        "status",
        _("This submission is %(status)s: only a pending one can change."),
        "people.direct_deposit.not_pending",
        status=submission.get_status_display().lower(),
    )


@transaction.atomic
def verify(submission: DirectDepositSubmission, user: Any) -> DirectDepositSubmission:
    _signed_in(user, "reviewed_by")
    submission = DirectDepositSubmission.objects.select_for_update().get(pk=submission.pk)
    if submission.status != DirectDepositStatus.PENDING:
        raise _not_pending(submission)
    if submission.submitted_by_id == user.pk:
        raise PeopleError.on(
            "reviewed_by",
            _("Someone other than the person who entered the details must verify them."),
            "people.direct_deposit.self_verify",
        )
    if not documents(submission):
        raise PeopleError.on(
            "document",
            _("Attach the void cheque or bank letter before verifying."),
            "people.direct_deposit.no_document",
        )
    worker = Worker.objects.select_for_update().get(pk=submission.worker_id)
    bank = pii.plain_bank(submission)
    pii.set_bank(worker, bank.institution, bank.transit, bank.account)
    worker.pay_method = PayMethod.DIRECT_DEPOSIT
    worker.full_clean()
    worker.save()
    submission.status = DirectDepositStatus.VERIFIED
    submission.reviewed_by = user
    submission.reviewed_at = timezone.now()
    submission.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
    record(
        "people.direct_deposit.verified",
        obj=worker,
        meta={"submission": str(submission.public_id), "source": submission.source},
        actor=user,
    )
    _complete_checklist_task(worker, user)
    return submission


@transaction.atomic
def reject(submission: DirectDepositSubmission, user: Any, reason: str) -> DirectDepositSubmission:
    _signed_in(user, "reviewed_by")
    if submission.status != DirectDepositStatus.PENDING:
        raise _not_pending(submission)
    clean = scrub_text((reason or "").strip())[:300]
    if not clean:
        raise PeopleError.on(
            "rejection_reason",
            _("Say why the details are rejected: the employee sees it."),
            "people.direct_deposit.reason_required",
        )
    submission.status = DirectDepositStatus.REJECTED
    submission.rejection_reason = clean
    submission.reviewed_by = user
    submission.reviewed_at = timezone.now()
    submission.save(
        update_fields=["status", "rejection_reason", "reviewed_by", "reviewed_at", "updated_at"]
    )
    record(
        "people.direct_deposit.rejected",
        obj=submission.worker,
        meta={"submission": str(submission.public_id), "reason": clean},
        actor=user,
    )
    return submission


def status(worker: Worker) -> str:
    if pending_of(worker) is not None:
        return PENDING
    if not pii.has_bank(worker):
        return NONE
    current = pii.plain_bank(worker)
    verified = DirectDepositSubmission.objects.filter(
        worker=worker, status=DirectDepositStatus.VERIFIED, deleted_at__isnull=True
    ).order_by("-reviewed_at")
    latest = verified.first()
    if latest is not None and pii.plain_bank(latest) == current:
        return VERIFIED
    return UNVERIFIED


def masked(submission: DirectDepositSubmission) -> str:
    return pii.submission_masked(submission)


def _complete_checklist_task(worker: Worker, user: Any) -> None:
    """Complete the open onboarding task ``direct_deposit`` (M-04-T03), if any."""
    from .checklist_models import ItemStatus, WorkerChecklistItem
    from .checklists import complete_item

    for item in WorkerChecklistItem.objects.filter(
        checklist__worker=worker,
        checklist__kind="onboarding",
        code="direct_deposit",
        status=ItemStatus.OPEN,
        deleted_at__isnull=True,
    ):
        complete_item(item, user, note=str(_("Direct-deposit details verified.")))
