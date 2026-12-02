"""Confirming a capture item (E-05-T10, T12, T14): the person's values become a **draft** record.

Nothing is created from a document until a person confirms (E-05 business rule): ``confirm`` takes
the values shown on the review screen — as proposed or corrected — and makes a draft bill (or, from
E-05-T14, an expense claim or a fixed asset) with the document attached; it never posts, submits
or approves anything.

**Duplicate check before create (T10, E-02 rules)** — ``duplicates(...)``:

- the supplier invoice number is already used on a live bill of the same supplier
  (``purchases.uniqueness.number_conflict``, E-02-T02) → **blocked**: ``CaptureDuplicate`` names
  that bill with a link to it; nothing is created;
- a look-alike — same supplier, total within ±1 %, date within ±10 days
  (``purchases.duplicates``, E-02-T03) → ``CaptureDuplicate`` with ``suspects`` unless the person
  said it is a different bill (``acknowledge_similar``).

Every confirmation is audited (``capture.item.confirmed``) and logs which fields the person changed
(``ExtractedField.corrected``), never their values.
"""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit.service import record
from numo9.documents.formatting import format_date
from numo9.files.models import DocumentStatus

from .models import CreatedKind, ExtractionJob, JobStatus, ReviewStatus

logger = logging.getLogger("numo9.capture")
CENT = Decimal("0.01")


class CaptureError(ValidationError):
    """A refused confirmation; ``code`` is stable (``capture.*``)."""

    status = 400


class CaptureConflict(CaptureError):
    status = 409


class CaptureDuplicate(CaptureConflict):
    """Blocked by the duplicate check (T10): ``existing`` (a used invoice number) or
    ``suspects`` (look-alikes to acknowledge)."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        existing: dict[str, Any] | None = None,
        suspects: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message, code=code)
        self.existing = existing
        self.suspects = suspects or []


def bill_link(bill: Any) -> dict[str, Any]:
    return {
        "id": str(bill.public_id),
        "number": bill.number,
        "supplier_invoice_no": bill.supplier_invoice_no,
        "date": bill.date.isoformat(),
        "total": f"{bill.total:.2f}",
        "status": bill.status,
        "url": f"/o/{bill.organisation.public_id}/purchases/bills/{bill.public_id}",
    }


def duplicates(
    supplier: Any, invoice_number: str, day: dt.date | None, total: Decimal | None
) -> dict[str, Any]:
    """``{"existing": bill link or None, "suspects": [...]}`` for a bill about to be made."""
    from numo9.purchases.duplicates import suspects_for
    from numo9.purchases.models import Bill
    from numo9.purchases.uniqueness import number_conflict

    out: dict[str, Any] = {"existing": None, "suspects": []}
    if supplier is None:
        return out
    taken = number_conflict(supplier, invoice_number)
    if taken is not None:
        out["existing"] = bill_link(taken)
    if day is not None and total is not None:
        probe = Bill(organisation=supplier.organisation, contact=supplier, date=day, total=total)
        out["suspects"] = suspects_for(probe, total)
    return out


def check_duplicates(
    supplier: Any,
    invoice_number: str,
    day: dt.date | None,
    total: Decimal | None,
    *,
    acknowledge_similar: bool = False,
) -> dict[str, Any]:
    found = duplicates(supplier, invoice_number, day, total)
    existing = found["existing"]
    if existing is not None:
        raise CaptureDuplicate(
            _("Invoice %(number)s from %(supplier)s is already on %(bill)s (%(date)s).")
            % {
                "number": invoice_number,
                "supplier": supplier.display_name,
                "bill": existing["number"] or _("a draft bill"),
                "date": format_date(dt.date.fromisoformat(existing["date"])),
            },
            code="capture.duplicate.number",
            existing=existing,
        )
    if found["suspects"] and not acknowledge_similar:
        raise CaptureDuplicate(
            _("This looks like a bill already entered. Open it, or confirm it's a different bill."),
            code="capture.duplicate.similar",
            suspects=found["suspects"],
        )
    return found


# ---- confirm -------------------------------------------------------------------------------


def _locked(job: ExtractionJob) -> ExtractionJob:
    locked: ExtractionJob = (
        ExtractionJob.objects.select_for_update().select_related("document").get(pk=job.pk)
    )
    if locked.review_status != ReviewStatus.PENDING:
        raise CaptureConflict(
            _("This item was already %(status)s.")
            % {"status": locked.get_review_status_display().lower()},
            code="capture.item.not_pending",
        )
    if locked.status in (JobStatus.QUEUED, JobStatus.RUNNING):
        raise CaptureConflict(
            _("The document is still being read. Try again in a moment."),
            code="capture.item.reading",
        )
    if locked.document.status != DocumentStatus.CLEAN or locked.document.deleted_at is not None:
        raise CaptureConflict(
            _("The file isn't available: it was removed or quarantined."),
            code="capture.item.document_unavailable",
        )
    return locked


def _money(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    return Decimal(str(value)).quantize(CENT)


def bill_lines(values: dict[str, Any]) -> list[dict[str, Any]]:
    """The bill's lines: the proposed item lines when they add up to the subtotal, else one line
    for the subtotal (tax exclusive) with the account and tax code chosen."""
    subtotal = _money(values.get("subtotal"))
    total = _money(values.get("total"))
    account = values.get("account")
    tax_code = values.get("tax_code")
    lines = values.get("lines") or []
    amounts = [_money(line.get("amount")) for line in lines]
    if subtotal is None and total is not None:
        subtotal = total if tax_code is None else None
    known = [a for a in amounts if a is not None]
    if subtotal is not None and lines and len(known) == len(amounts) and sum(known) == subtotal:
        return [
            {
                "description": str(line.get("description") or "")[:500],
                "quantity": "1",
                "unit_price": str(amount),
                "account": account,
                "tax_code": tax_code,
            }
            for line, amount in zip(lines, amounts, strict=True)
        ]
    description = str(values.get("description") or values.get("supplier_name") or "")[:500]
    return [
        {
            "description": description,
            "quantity": "1",
            "unit_price": str(subtotal if subtotal is not None else (total or Decimal("0"))),
            "account": account,
            "tax_code": tax_code,
        }
    ]


def create_bill(job: ExtractionJob, values: dict[str, Any], user: Any) -> Any:
    """A draft bill from the values, through the bill API's own rules (E-02)."""
    from numo9.purchases.api import BillSerializer, _attach, _person, _resolve, _save
    from numo9.purchases.models import Bill

    payload = {
        "supplier": values["supplier"],
        "date": values["date"],
        "due_date": values.get("due_date"),
        "supplier_invoice_no": values.get("invoice_number") or "",
        "currency": values.get("currency") or "",
        "tax_mode": "exclusive",
        "lines": bill_lines(values),
        "notes": "",
    }
    incoming = BillSerializer(data=payload)
    if not incoming.is_valid():
        raise CaptureError(
            _("The bill can't be made from these values: %(errors)s")
            % {"errors": "; ".join(f"{k}: {v}" for k, v in incoming.errors.items())},
            code="capture.bill.invalid",
        )
    data = dict(incoming.validated_data)
    records = _resolve(data)
    draft = Bill(organisation=job.organisation, created_by=_person(user))
    bill = _save(draft, data, records)
    _attach(bill, job.document.public_id, user)
    return bill


def learn_from(supplier: Any, values: dict[str, Any]) -> None:
    """The supplier's hint learns the account and tax code the person kept (T12)."""
    from numo9.ledger.models import Account
    from numo9.tax.models import TaxCode

    from .hints import learn

    account = (
        Account.objects.filter(public_id=values["account"]).first()
        if values.get("account")
        else None
    )
    tax_code = (
        TaxCode.objects.filter(public_id=values["tax_code"]).first()
        if values.get("tax_code")
        else None
    )
    learn(supplier, account, tax_code)


def log_corrections(job: ExtractionJob, values: dict[str, Any]) -> list[str]:
    """Mark the proposed fields the person changed (T07/T18 accuracy log; T12 hints): ``values``
    is the value the person kept for each field name of the form."""
    changed = []
    for field in job.fields.all():
        if field.name not in values:
            continue
        kept = "" if values[field.name] is None else str(values[field.name])
        field.corrected_value = kept
        field.corrected = _normalised(kept) != _normalised(field.value)
        field.save(update_fields=["corrected_value", "corrected", "updated_at"])
        if field.corrected:
            changed.append(field.name)
    return changed


def _normalised(text: str) -> str:
    try:
        return f"{Decimal(text):.2f}"
    except ArithmeticError:
        return " ".join(text.split()).casefold()


def confirm(
    job: ExtractionJob,
    kind: str,
    values: dict[str, Any],
    user: Any,
    *,
    acknowledge_similar: bool = False,
) -> tuple[ExtractionJob, Any]:
    """Create the draft (module docstring) and close the item. Returns (job, the record)."""
    with transaction.atomic():
        job = _locked(job)
        if kind == CreatedKind.BILL:
            supplier = values.get("supplier_contact")
            if supplier is None:
                raise CaptureError(_("Choose the supplier."), code="capture.bill.supplier")
            check_duplicates(
                supplier,
                values.get("invoice_number") or "",
                values.get("date"),
                _money(values.get("total")),
                acknowledge_similar=acknowledge_similar,
            )
            created = create_bill(job, values, user)
            learn_from(supplier, values)
        else:
            raise CaptureError(
                _("Choose what to create: a bill, an expense claim or a fixed asset."),
                code="capture.kind.invalid",
            )
        changed = log_corrections(job, values.get("fields", {}))
        if values.get("date"):
            from .periods import tag

            job.document_date = values["date"]
            tag(job.document, values["date"], force=True)
        job.review_status = ReviewStatus.CONFIRMED
        job.created_kind = kind
        job.created_object_id = created.public_id
        job.confirmed_by = user if getattr(user, "is_authenticated", False) else None
        job.confirmed_at = timezone.now()
        job.save()
        record(
            "capture.item.confirmed",
            obj=job.document,
            meta={"kind": kind, "record": str(created.public_id), "corrected": changed},
        )
    logger.info(
        "capture.item.confirmed",
        extra={"capture": job.as_log(), "kind": kind, "corrected": len(changed)},
    )
    return job, created
