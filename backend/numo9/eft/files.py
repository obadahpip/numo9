"""Writing and reading stored EFT files (N-06-T08) — shared by every source (payroll today).

``write(originator, payments, *, source_type, source_id, due_date, user, …)`` — inside one
transaction: take the originator's next file creation number (row lock, N-06-T06), build the
CPA 005 file (values checked first, N-06-T05), **re-parse it with the validator** (N-06-T07: a
file that doesn't validate is never stored), store it encrypted with its name and SHA-256, and
audit ``eft.file.generated`` (originator, number, payments, total, checksum — never an account
number). Refusals raise ``EFTRefused`` with a code and, for bad values, every ``problem``.

``read(file, user)`` — the clear bytes for a download; counts it and audits
``eft.file.downloaded``. ``supersede(old, new, reason)`` marks a file replaced.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit import service as audit
from numo9.tenancy.context import org_context

from . import cpa005, originators, sequence, validator
from .models import EFTFile, EFTFileStatus, EFTOriginator


class EFTRefused(Exception):
    """A file that can't be written: ``code``, a message and the ``problems`` found."""

    def __init__(
        self,
        message: Any,
        code: str,
        params: dict[str, Any] | None = None,
        problems: Sequence[dict[str, Any]] = (),
    ) -> None:
        self.message = message
        self.code = code
        self.params = params or {}
        self.problems = list(problems)
        super().__init__(self.text())

    def text(self) -> str:
        message = str(self.message)
        return message % self.params if self.params else message

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "detail": self.text(), "problems": self.problems}


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def file_name(prefix: str, due_date: dt.date, number: int) -> str:
    return f"{prefix}-{due_date:%Y%m%d}-{number:04d}.txt"


def write(
    originator: EFTOriginator,
    payments: Sequence[cpa005.Payment],
    *,
    source_type: str,
    source_id: str,
    due_date: dt.date,
    user: Any = None,
    pay_run: Any = None,
    excluded: Sequence[dict[str, Any]] = (),
    prefix: str = "EFT",
    today: dt.date | None = None,
) -> EFTFile:
    """Number, build, validate, store and audit one file (module docstring). Runs in the
    caller's transaction when there is one."""
    person = _person(user)
    created = today or timezone.localdate()
    settings = originators.plain(originator)
    with transaction.atomic():
        number = sequence.allocate(originator)
        try:
            content = cpa005.build_file(settings, number, created, payments)
        except cpa005.InvalidInput as error:
            raise EFTRefused(
                _("The file can't be created: %(count)s value(s) don't fit the bank format."),
                "eft.file.invalid_values",
                {"count": len(error.problems)},
                [p.as_dict() for p in error.problems],
            ) from error
        except cpa005.BuildError as error:
            raise EFTRefused(
                _("The file can't be created: %(reason)s."),
                error.code,
                {"reason": str(error)},
            ) from error
        problems = validator.validate(content)
        if problems:  # the builder and the validator disagree: never store such a file
            raise EFTRefused(
                _("The file didn't pass validation and wasn't saved."),
                "eft.file.failed_validation",
                problems=[p.as_dict() for p in problems],
            )
        total = sum((Decimal(p.amount) for p in payments if p.kind == "C"), Decimal("0.00"))
        row = EFTFile(
            organisation=originator.organisation,
            originator=originator,
            source_type=source_type,
            source_id=source_id,
            pay_run=pay_run,
            file_creation_number=number,
            creation_date=created,
            due_date=due_date,
            file_name=file_name(prefix, due_date, number),
            content=content.decode("ascii"),
            sha256=hashlib.sha256(content).hexdigest(),
            payment_count=len(payments),
            total=total,
            excluded=list(excluded),
            created_by=person,
        )
        row.save()
        audit.record(
            "eft.file.generated",
            obj=row,
            meta={
                "originator": originator.name,
                "file": row.file_name,
                "file_creation_number": number,
                "source_type": source_type,
                "source_id": source_id,
                "payments": row.payment_count,
                "total": f"{total:.2f}",
                "due_date": due_date.isoformat(),
                "sha256": row.sha256,
                "excluded": len(row.excluded),
            },
            actor=person,
        )
        return row


def supersede(old: EFTFile, new: EFTFile, reason: str, user: Any = None) -> EFTFile:
    old.status = EFTFileStatus.SUPERSEDED
    old.superseded_by = new
    old.superseded_reason = reason[:300]
    old.superseded_at = timezone.now()
    old.save(
        update_fields=[
            "status",
            "superseded_by",
            "superseded_reason",
            "superseded_at",
            "updated_at",
        ]
    )
    audit.record(
        "eft.file.superseded",
        obj=old,
        changes={"status": [EFTFileStatus.GENERATED, EFTFileStatus.SUPERSEDED]},
        meta={"file": old.file_name, "replaced_by": new.file_name, "reason": old.superseded_reason},
        actor=_person(user),
    )
    return old


def read(row: EFTFile, user: Any = None) -> bytes:
    """The file's clear bytes for a download (counted and audited)."""
    content = (row.content or "").encode("ascii")
    with org_context(row.organisation), transaction.atomic():
        EFTFile.objects.filter(pk=row.pk).update(
            download_count=F("download_count") + 1, last_downloaded_at=timezone.now()
        )
        audit.record(
            "eft.file.downloaded",
            obj=row,
            meta={"file": row.file_name, "sha256": row.sha256, "status": row.status},
            actor=_person(user),
        )
    return content
