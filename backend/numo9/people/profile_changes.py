"""Profile changes from employee self-service (M-06-T05).

- **Immediate** — ``update_profile(worker, values, user)``: telephone, home address (lines, city,
  province, postal code — Canada Post format, first letter of the province), emergency contact
  (name, relationship, telephone), preferred name and language. Saved on the worker at once; the
  ``AuditedModel`` diff records old → new and ``people.self_service.profile_updated`` names the
  fields (M-06 card: "address change audited").
- **Bank** — ``request_bank(worker, user, institution, transit, account, document=None)``: the
  M-04 direct-deposit capture (``direct_deposit.submit``, source self-service — the worker's own
  linked user only — numbers encrypted, a pending submission superseded). With the organisation's
  ``approve_bank_changes`` (default) it waits for HR: a ``ProfileChangeRequest`` (kind ``bank``)
  pointing at the submission; a void cheque or bank letter is required
  (``people.profile_change.document_required``). Without approval the numbers are copied onto the
  worker at once (``people.direct_deposit.applied_without_review``).
- **TD1** — ``request_td1(worker, user, jurisdiction, tax_year, total_claim_amount, **fields)``:
  the federal form or the province of employment's; with ``approve_td1_changes`` (default) a
  pending request holds the figures, otherwise ``td1.capture`` records the form at once.
- **Effective from the next run** — ``next_unprocessed_day(worker)``: the day after the latest pay
  date of the worker's runs that are past draft (calculated, submitted, approved, posted, paid —
  voided runs don't count); a TD1 form starts that day (no earlier than 1 January of its year;
  a year whose runs are all processed is refused — ``people.profile_change.year_processed``), so
  runs already processed keep the old figures and the next run picks the new ones up
  (``td1.claim_for(worker, pay_date)``). Bank details are applied when approved and used by the
  next direct-deposit file built; a file already built isn't changed.
- **HR decides** — ``decide(request, user, decision, reason="")``: approve (bank → the M-04
  ``verify``, by someone other than the submitter, with the document; TD1 → the form captured from
  the later of the stored date and the next unprocessed day) or reject (reason required; bank →
  the M-04 ``reject``). Nobody decides their own request (``approval.self_approval``). The
  employee is notified (``people.profile_change_decided``, A-07).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.service import record
from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from . import direct_deposit, pii, td1, worker_users
from .models import (
    DirectDepositStatus,
    PayMethod,
    PeopleError,
    Worker,
)
from .selfservice_models import ChangeKind, ChangeStatus, ProfileChangeRequest

IMMEDIATE_FIELDS = (
    "preferred_name",
    "language",
    "phone",
    "address_line1",
    "address_line2",
    "city",
    "province",
    "postal_code",
    "emergency_contact_name",
    "emergency_contact_relationship",
    "emergency_contact_phone",
)
TD1_FIELDS = frozenset({"additional_tax", "multiple_employers", "non_resident", "exempt"})
DECIDED = "people.profile_change_decided"

register_event(
    DECIDED, NotificationCategory.APPROVALS, title_key="notifications.people.change_decided"
)
register_text(
    "notifications.people.change_decided",
    _("Your %(change)s change was %(decision)s"),
    _("%(person)s %(decision)s it. %(reason)s"),
)


def _refuse(field: str, message: Any, code: str, **params: Any) -> PeopleError:
    return PeopleError.on(field, message, code, **params)


# ---- immediate -----------------------------------------------------------------------------------


@transaction.atomic
def update_profile(worker: Worker, values: dict[str, Any], user: Any) -> Worker:
    worker_users.assert_own(worker, user)
    worker = Worker.objects.select_for_update().get(pk=worker.pk)
    changed = []
    for name in IMMEDIATE_FIELDS:
        if name in values and getattr(worker, name) != (values[name] or ""):
            setattr(worker, name, values[name] or "")
            changed.append(name)
    if not changed:
        return worker
    worker.full_clean()
    worker.save()
    record(
        "people.self_service.profile_updated",
        obj=worker,
        meta={"fields": changed},
        actor=user,
    )
    return worker


# ---- effective date ------------------------------------------------------------------------------


def next_unprocessed_day(worker: Worker) -> dt.date | None:
    """The day after the latest pay date of the worker's processed runs (None: none processed)."""
    from numo9.payroll.run_models import PayRunLine, PayRunStatus

    latest = (
        PayRunLine.objects.filter(worker=worker, run__deleted_at__isnull=True)
        .exclude(run__status__in=[PayRunStatus.DRAFT, PayRunStatus.VOIDED])
        .aggregate(last=Max("run__pay_date"))["last"]
    )
    return latest + dt.timedelta(days=1) if latest is not None else None


def effective_day(worker: Worker, tax_year: int | None = None) -> dt.date:
    """When a change applies: the next unprocessed day, within ``tax_year`` when given."""
    day = next_unprocessed_day(worker)
    if tax_year is None:
        return day or timezone.localdate()
    start, end = dt.date(tax_year, 1, 1), dt.date(tax_year, 12, 31)
    if day is not None and day > end:
        raise _refuse(
            "tax_year",
            _("Every %(year)s pay run is already processed: send your TD1 for the next year."),
            "people.profile_change.year_processed",
            year=tax_year,
        )
    return max(day or start, start)


# ---- bank ----------------------------------------------------------------------------------------


def _pending(worker: Worker, kind: str) -> ProfileChangeRequest | None:
    found: ProfileChangeRequest | None = ProfileChangeRequest.objects.filter(
        worker=worker, kind=kind, status=ChangeStatus.PENDING, deleted_at__isnull=True
    ).first()
    return found


def _withdraw(worker: Worker, kind: str) -> None:
    """A newer request of the same kind replaces a pending one (rejected as withdrawn)."""
    previous = _pending(worker, kind)
    if previous is not None:
        previous.status = ChangeStatus.REJECTED
        previous.rejection_reason = str(_("Replaced by a newer request."))
        previous.save(update_fields=["status", "rejection_reason", "updated_at"])


@transaction.atomic
def request_bank(
    worker: Worker,
    user: Any,
    institution: str,
    transit: str,
    account: str,
    document: Any = None,
) -> ProfileChangeRequest:
    approval = worker_users.settings_for(worker.organisation).approve_bank_changes
    if approval and document is None:
        raise _refuse(
            "document",
            _("Attach a photo of a void cheque or a bank letter: HR checks it before the change."),
            "people.profile_change.document_required",
        )
    submission = direct_deposit.submit(
        worker, institution, transit, account, user, document=document
    )  # source self-service: the worker's own linked user only (M-06-T02)
    _withdraw(worker, ChangeKind.BANK)
    row = ProfileChangeRequest(
        organisation_id=worker.organisation_id,
        worker=worker,
        kind=ChangeKind.BANK,
        payload={"account": direct_deposit.masked(submission)},
        direct_deposit=submission,
        effective_from=effective_day(worker),
        requested_by=user,
        created_by=user,
    )
    if not approval:
        _apply_bank_now(worker, submission, user)
        row.status = ChangeStatus.APPLIED
        row.reviewed_at = timezone.now()
    row.save()
    return row


def _apply_bank_now(worker: Worker, submission: Any, user: Any) -> None:
    worker = Worker.objects.select_for_update().get(pk=worker.pk)
    bank = pii.plain_bank(submission)
    pii.set_bank(worker, bank.institution, bank.transit, bank.account)
    worker.pay_method = PayMethod.DIRECT_DEPOSIT
    worker.full_clean()
    worker.save()
    submission.status = DirectDepositStatus.VERIFIED
    submission.reviewed_at = timezone.now()
    submission.save(update_fields=["status", "reviewed_at", "updated_at"])
    record(
        "people.direct_deposit.applied_without_review",
        obj=worker,
        meta={"submission": str(submission.public_id), "source": submission.source},
        actor=user,
    )


# ---- TD1 -----------------------------------------------------------------------------------------


@transaction.atomic
def request_td1(
    worker: Worker,
    user: Any,
    jurisdiction: str,
    tax_year: int,
    total_claim_amount: Decimal | str | int,
    **fields: Any,
) -> ProfileChangeRequest:
    from numo9.payroll.jurisdictions import FEDERAL

    from .provinces import current_province

    worker_users.assert_own(worker, user)
    unknown = set(fields) - TD1_FIELDS
    if unknown:
        raise TypeError(f"request_td1() got unexpected fields: {sorted(unknown)}")
    if jurisdiction not in (FEDERAL, current_province(worker)):
        raise _refuse(
            "jurisdiction",
            _("Send the federal TD1 or the one of your province of employment."),
            "people.profile_change.jurisdiction",
        )
    total = Decimal(str(total_claim_amount))
    if total < 0:
        raise _refuse(
            "total_claim_amount",
            _("Enter the total claim amount (0 or more)."),
            "people.profile_change.amount",
        )
    start = effective_day(worker, int(tax_year))
    payload = {
        "jurisdiction": jurisdiction,
        "tax_year": int(tax_year),
        "total_claim_amount": f"{total:.2f}",
        **{
            k: (f"{Decimal(str(v)):.2f}" if k == "additional_tax" else bool(v))
            for k, v in fields.items()
        },
    }
    _withdraw(worker, ChangeKind.TD1)
    row = ProfileChangeRequest(
        organisation_id=worker.organisation_id,
        worker=worker,
        kind=ChangeKind.TD1,
        payload=payload,
        effective_from=start,
        requested_by=user,
        created_by=user,
    )
    if not worker_users.settings_for(worker.organisation).approve_td1_changes:
        row.td1_claim = _capture(worker, payload, start, user)
        row.status = ChangeStatus.APPLIED
        row.reviewed_at = timezone.now()
    row.save()
    return row


def _capture(worker: Worker, payload: dict[str, Any], start: dt.date, user: Any) -> Any:
    extra: dict[str, Any] = {k: payload[k] for k in TD1_FIELDS if k in payload}
    if "additional_tax" in extra:
        extra["additional_tax"] = Decimal(extra["additional_tax"])
    return td1.capture(
        worker,
        payload["jurisdiction"],
        payload["tax_year"],
        payload["total_claim_amount"],
        user=user,
        effective_from=start,
        source="self_service",
        **extra,
    )


# ---- HR decides ----------------------------------------------------------------------------------


@transaction.atomic
def decide(
    request: ProfileChangeRequest, user: Any, decision: str, reason: str = ""
) -> ProfileChangeRequest:
    from numo9.i18n.errors import SELF_APPROVAL, api_error

    request = ProfileChangeRequest.objects.select_for_update().get(pk=request.pk)
    if request.status != ChangeStatus.PENDING:
        raise _refuse(
            "status",
            _("This change was already decided."),
            "people.profile_change.decided",
        )
    if user.pk == request.requested_by_id or worker_users.user_of(request.worker) == user:
        raise api_error(SELF_APPROVAL, record=str(_("profile change")))
    reason = (reason or "").strip()
    if decision == "reject":
        if not reason:
            raise _refuse(
                "reason",
                _("Say why the change is rejected: the employee reads it."),
                "people.profile_change.reason_required",
            )
        if request.direct_deposit is not None:
            submission = request.direct_deposit
            if submission.status == DirectDepositStatus.PENDING:
                direct_deposit.reject(submission, user, reason)
        request.status = ChangeStatus.REJECTED
        request.rejection_reason = reason[:300]
    elif decision == "approve":
        if request.kind == ChangeKind.BANK:
            if request.direct_deposit is None:
                raise _refuse("status", _("Nothing to apply."), "people.profile_change.empty")
            direct_deposit.verify(request.direct_deposit, user)
        else:
            start = max(
                request.effective_from, effective_day(request.worker, request.payload["tax_year"])
            )
            request.effective_from = start
            request.td1_claim = _capture(request.worker, request.payload, start, user)
        request.status = ChangeStatus.APPLIED
    else:
        raise _refuse("decision", _("Approve or reject."), "people.profile_change.decision")
    request.reviewed_by = user
    request.reviewed_at = timezone.now()
    request.save()
    _notify(request, user)
    return request


def _notify(request: ProfileChangeRequest, user: Any) -> None:
    from numo9.notifications.services import notify

    employee = worker_users.user_of(request.worker)
    if employee is None:
        return
    data = {
        "change": str(ChangeKind(request.kind).label).lower(),
        "decision": str(_("approved") if request.status == ChangeStatus.APPLIED else _("rejected")),
        "person": user.name or user.email,
        "reason": request.rejection_reason,
    }
    link = f"/o/{request.organisation.public_id}/me/profile"
    transaction.on_commit(
        lambda: notify(
            DECIDED, [employee], organisation=request.organisation, params=data, link=link
        )
    )


__all__ = [
    "decide",
    "effective_day",
    "next_unprocessed_day",
    "request_bank",
    "request_td1",
    "update_profile",
]
