"""The direct-deposit file of a posted pay run (N-06-T08).

Who is paid by the file — one deposit per run line whose:

- **net pay** is more than zero (no net pay: left out, ``no_net_pay``);
- worker's **pay method** is direct deposit (cheque: left out, ``cheque``);
- worker's **bank details are verified** (M-04-T07 ``direct_deposit.status`` = ``verified``).
  A direct-deposit employee whose details are missing, pending or not verified **blocks** the
  file (``eft.payroll.bank_not_verified``, naming them): leaving them out would silently not
  pay them. Fix the details, or pay that employee by cheque, then create the file.

So the file's total = Σ net pay of the direct-deposit lines (the "Total = Σ net DD" acceptance).
Split deposits (two accounts) aren't supported yet: one account per employee (phase plan edge
case: default single).

- ``preview(run, originator=None)`` — what the file would hold, without bank numbers: count,
  total, due date (the pay date), who is left out and why, what blocks it, the originators to
  choose from, the current file if one exists.
- ``generate(run, originator, user, *, regenerate=False, reason="")`` — only a **posted** (or
  paid) run (``eft.payroll.not_posted``); a payroll originator of the organisation that is active
  (``eft.payroll.originator``). Under a row lock on the run: a run that already has a file gets
  it back (``created`` False) unless ``regenerate`` with a reason replaces it (the old file is
  kept, marked replaced; the new one takes a new file creation number). Bank details are
  decrypted here only, to build the payments, and never leave this function in clear; the file
  is stored encrypted (``numo9.eft.files``) and audited.

Each deposit: transaction code of the originator (200 payroll deposit), amount = the line's net,
due date = the pay date, payee = the worker's legal name, cross reference
``<run number>-<employee number>`` (to match returned items), sundry ``PAY <pay date>``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from . import cpa005, files
from .files import EFTRefused
from .models import EFTFile, EFTFileStatus, EFTOriginator, OriginatorPurpose

SOURCE_TYPE = "payroll.payrun"
ZERO = Decimal("0.00")

#: Why a run line is not in the file.
EXCLUSION_LABELS: dict[str, Any] = {
    "cheque": _("Paid by cheque"),
    "no_net_pay": _("No net pay"),
}


@dataclass(frozen=True)
class Result:
    file: EFTFile
    created: bool


def _lines(run: Any) -> list[Any]:
    return list(
        run.lines.select_related("worker")
        .filter(deleted_at__isnull=True)
        .order_by("worker__legal_last_name", "worker__legal_first_name", "id")
    )


def sort_lines(run: Any) -> tuple[list[Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """(lines paid by the file, lines left out with the reason, lines that block it)."""
    from numo9.people import direct_deposit
    from numo9.people.models import PayMethod

    paid: list[Any] = []
    excluded: list[dict[str, Any]] = []
    blocking: list[dict[str, Any]] = []
    for line in _lines(run):
        worker = line.worker
        who = {
            "worker": str(worker.public_id),
            "name": worker.legal_name,
            "net": f"{Decimal(line.net):.2f}",
        }
        if Decimal(line.net) <= ZERO:
            excluded.append({**who, "reason": "no_net_pay"})
        elif worker.pay_method != PayMethod.DIRECT_DEPOSIT:
            excluded.append({**who, "reason": "cheque"})
        elif (state := direct_deposit.status(worker)) != direct_deposit.VERIFIED:
            blocking.append({**who, "reason": f"bank_{state}"})
        else:
            paid.append(line)
    return paid, excluded, blocking


def labelled(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    labels = {
        **EXCLUSION_LABELS,
        "bank_none": _("No bank details"),
        "bank_pending": _("Bank details waiting for verification"),
        "bank_unverified": _("Bank details not verified"),
    }
    return [{**row, "reason_label": str(labels.get(row["reason"], row["reason"]))} for row in rows]


def current_file(run: Any) -> EFTFile | None:
    """The run's generated (not replaced) file, if any."""
    with org_context(run.organisation):
        found: EFTFile | None = (
            EFTFile.objects.filter(
                source_type=SOURCE_TYPE,
                source_id=str(run.public_id),
                status=EFTFileStatus.GENERATED,
                deleted_at__isnull=True,
            )
            .select_related("originator", "created_by")
            .first()
        )
        return found


def _check_run(run: Any) -> None:
    from numo9.payroll.models import POSTED_STATUSES

    if run.status not in POSTED_STATUSES:
        raise EFTRefused(
            _("Post %(run)s first: the direct-deposit file pays a posted run's net pay."),
            "eft.payroll.not_posted",
            {"run": str(run)},
        )


def _check_originator(run: Any, originator: EFTOriginator | None) -> EFTOriginator:
    if (
        originator is None
        or originator.organisation_id != run.organisation_id
        or originator.deleted_at is not None
        or not originator.active
        or originator.purpose != OriginatorPurpose.PAYROLL
    ):
        raise EFTRefused(
            _("Choose an active payroll EFT originator (the bank that sends the deposits)."),
            "eft.payroll.originator",
        )
    return originator


def _blocked(blocking: list[dict[str, Any]]) -> EFTRefused:
    return EFTRefused(
        _(
            "Verify the bank details of %(names)s, or pay them by cheque, before creating the "
            "direct-deposit file."
        ),
        "eft.payroll.bank_not_verified",
        {"names": ", ".join(row["name"] for row in blocking)},
        labelled(blocking),
    )


def payments(run: Any, lines: list[Any]) -> list[cpa005.Payment]:
    """The deposits of ``lines`` — the only place payroll bank details are decrypted."""
    from numo9.people import pii

    out: list[cpa005.Payment] = []
    for line in lines:
        worker = line.worker
        bank = pii.plain_bank(worker)
        number = worker.employee_number or str(worker.pk)
        out.append(
            cpa005.Payment(
                amount=Decimal(line.net),
                due_date=run.pay_date,
                institution=bank.institution,
                transit=bank.transit,
                account=bank.account,
                payee_name=worker.legal_name,
                cross_reference=f"{run.number}-{number}"[:19],
                sundry=f"PAY {run.pay_date:%Y%m%d}",
            )
        )
    return out


def preview(run: Any, originator: EFTOriginator | None = None) -> dict[str, Any]:
    """What the file would hold (module docstring) — no bank numbers."""
    from numo9.payroll.models import POSTED_STATUSES

    from . import originators as originator_service
    from .serializers import file_summary

    with org_context(run.organisation):
        paid, excluded, blocking = sort_lines(run)
        choices = originator_service.active_for(run.organisation, OriginatorPurpose.PAYROLL)
        chosen = originator or (choices[0] if choices else None)
        current = current_file(run)
        total = sum((Decimal(line.net) for line in paid), ZERO)
        return {
            "run": {"id": str(run.public_id), "number": run.number, "status": run.status},
            "posted": run.status in POSTED_STATUSES,
            "due_date": run.pay_date.isoformat(),
            "count": len(paid),
            "total": f"{total:.2f}",
            "excluded": labelled(excluded),
            "blocking": labelled(blocking),
            "originators": [originator_service.masked(o) for o in choices],
            "originator": str(chosen.public_id) if chosen else None,
            "next_file_number": _peek(chosen),
            "file": file_summary(current) if current else None,
        }


def _peek(originator: EFTOriginator | None) -> int | None:
    from . import sequence

    return sequence.peek(originator) if originator is not None else None


def generate(
    run: Any,
    originator: EFTOriginator | None,
    user: Any = None,
    *,
    regenerate: bool = False,
    reason: str = "",
    today: dt.date | None = None,
) -> Result:
    """Create (or get back) the run's direct-deposit file (module docstring)."""
    from numo9.payroll import runs as machine

    with org_context(run.organisation), transaction.atomic():
        locked = machine.locked(run)
        _check_run(locked)
        existing = current_file(locked)
        if existing is not None and not regenerate:
            return Result(existing, False)
        clean = " ".join((reason or "").split())
        if existing is not None and not clean:
            raise EFTRefused(
                _(
                    "Say why the direct-deposit file is created again (for example, the bank "
                    "rejected it)."
                ),
                "eft.payroll.reason_required",
            )
        chosen = _check_originator(locked, originator)
        paid, excluded, blocking = sort_lines(locked)
        if blocking:
            raise _blocked(blocking)
        if not paid:
            raise EFTRefused(
                _("No one in %(run)s is paid by direct deposit: there is no file to create."),
                "eft.payroll.nothing_to_pay",
                {"run": str(locked)},
            )
        if existing is not None:
            # Free the source for the new file first (one generated file per run).
            EFTFile.objects.filter(pk=existing.pk).update(
                status=EFTFileStatus.SUPERSEDED,
                superseded_reason=clean[:300],
                superseded_at=timezone.now(),
            )
        made = files.write(
            chosen,
            payments(locked, paid),
            source_type=SOURCE_TYPE,
            source_id=str(locked.public_id),
            due_date=locked.pay_date,
            user=user,
            pay_run=locked,
            excluded=excluded,
            prefix=f"PAYROLL-{locked.number}",
            today=today,
        )
        if existing is not None:
            existing.status = EFTFileStatus.GENERATED  # supersede() records the change
            files.supersede(existing, made, clean, user)
        return Result(made, True)
