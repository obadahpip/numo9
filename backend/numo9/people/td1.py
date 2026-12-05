"""TD1 claims of workers (M-04).

Capture (M-04-T04):

- ``capture(worker, jurisdiction, tax_year, total_claim_amount, *, user, **fields)`` — records
  the TD1 of one jurisdiction and year (a new form, or the one already starting that day is
  updated); ``effective_from`` defaults to 1 January of the year. When the worker has both the
  federal TD1 and the provincial one (TP-1015.3 in Quebec) of their province of employment for the
  year, the open onboarding task ``td1`` (M-04-T03) is completed;
- ``attach_signed_form(claim, document, user)`` / ``signed_forms(claim)`` — the signed form is an
  A-06 document attached to the claim (virus-scanned; quarantined files refused by A-06);
- ``claims_of(worker, tax_year)`` — the live forms of a year, by jurisdiction and start date.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.payroll.jurisdictions import FEDERAL

from .models import PeopleError, Worker
from .td1_models import TD1Claim

RECORD_TYPE = "people.TD1Claim"
#: Fields ``capture`` accepts besides the amount.
CAPTURE_FIELDS = frozenset(
    {
        "effective_from",
        "lines",
        "additional_tax",
        "multiple_employers",
        "non_resident",
        "exempt",
        "prescribed_zone",
        "source",
        "signed_on",
    }
)


def claims_of(worker: Worker, tax_year: int) -> list[TD1Claim]:
    return list(
        TD1Claim.objects.filter(worker=worker, tax_year=tax_year, deleted_at__isnull=True).order_by(
            "jurisdiction", "effective_from"
        )
    )


@transaction.atomic
def capture(
    worker: Worker,
    jurisdiction: str,
    tax_year: int,
    total_claim_amount: Decimal | str | int,
    *,
    user: Any = None,
    **fields: Any,
) -> TD1Claim:
    unknown = set(fields) - CAPTURE_FIELDS
    if unknown:
        raise TypeError(f"capture() got unexpected fields: {sorted(unknown)}")
    start: dt.date = fields.pop("effective_from", None) or dt.date(int(tax_year), 1, 1)
    row = (
        TD1Claim.objects.select_for_update()
        .filter(
            worker=worker,
            jurisdiction=jurisdiction,
            tax_year=tax_year,
            effective_from=start,
            deleted_at__isnull=True,
        )
        .first()
    )
    if row is None:
        row = TD1Claim(
            organisation_id=worker.organisation_id,
            worker=worker,
            jurisdiction=jurisdiction,
            tax_year=tax_year,
            effective_from=start,
        )
        if getattr(user, "is_authenticated", False):
            row.created_by = user
    row.total_claim_amount = Decimal(str(total_claim_amount))
    for name, value in fields.items():
        setattr(row, name, value)
    row.save()
    _complete_checklist_task(worker, tax_year, user)
    return row


def attach_signed_form(claim: TD1Claim, document: Any, user: Any = None) -> Any:
    from numo9.files.attachments import attach

    if claim.deleted_at is not None:
        raise PeopleError.on(
            "claim",
            _("This TD1 was removed: attach the form to the current one."),
            "people.td1.removed",
        )
    return attach(document, RECORD_TYPE, claim.public_id, user=user)


def signed_forms(claim: TD1Claim) -> list[Any]:
    from numo9.files.attachments import attachments_of

    return [a.document for a in attachments_of(RECORD_TYPE, claim.public_id)]


def complete_for_year(worker: Worker, tax_year: int) -> bool:
    """Both forms of the year are on file: federal and the province of employment's."""
    from .provinces import current_province

    have = {c.jurisdiction for c in claims_of(worker, tax_year)}
    return FEDERAL in have and current_province(worker) in have


def _complete_checklist_task(worker: Worker, tax_year: int, user: Any) -> None:
    """Complete the open onboarding task ``td1`` (M-04-T03) once both forms are on file."""
    if not getattr(user, "is_authenticated", False) or not complete_for_year(worker, tax_year):
        return
    from .checklist_models import ItemStatus, WorkerChecklistItem
    from .checklists import complete_item

    for item in WorkerChecklistItem.objects.filter(
        checklist__worker=worker,
        checklist__kind="onboarding",
        code="td1",
        status=ItemStatus.OPEN,
        deleted_at__isnull=True,
    ):
        complete_item(item, user, note=str(_("Federal and provincial TD1 on file.")))
