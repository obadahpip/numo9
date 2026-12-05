"""Writing proposed adjustments (K-10-T06): create, edit and discard drafts.

- ``save_adjustment(organisation, data, adjustment=None, user=…)`` — a new draft (with the next
  AJE number) or the draft's new header and lines. ``data``: ``date``, ``description``, ``book``,
  ``journal_type``, ``lines`` (``account`` — an ``Account`` of the organisation —, ``debit``,
  ``credit``, ``description``, ``tax_category`` — a ``TaxAdjustmentCategory`` or None). The
  structure is checked (amounts ≥ 0 with two decimals, accounts of the organisation, a known
  category); the posting rules are **not** (``validation.problems`` lists them for the screen):
  an unbalanced draft may be kept, it can't be posted (K-10-T04/T05);
- ``discard(adjustment)`` — Draft → Discarded (number kept, never reused). A draft whose journal
  is awaiting approval can't be edited or discarded (``adjustments.awaiting_approval``): the
  approver decides first, or the author withdraws it (C-04);
- posted and discarded adjustments never change (``adjustments.not_draft``).
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalStatus
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .models import AdjustmentStatus, ProposedAdjustment, ProposedAdjustmentLine
from .posting import AdjustmentRefused

ZERO = Decimal("0.00")
MAX_LINES = 200


def _editable(adjustment: ProposedAdjustment) -> ProposedAdjustment:
    locked: ProposedAdjustment = ProposedAdjustment._base_manager.select_for_update().get(
        pk=adjustment.pk
    )
    if locked.status != AdjustmentStatus.DRAFT:
        raise AdjustmentRefused(
            _("%(adjustment)s is %(status)s: it can't be changed."),
            code="adjustments.not_draft",
            params={
                "adjustment": locked.label,
                "status": AdjustmentStatus(locked.status).label,
            },
        )
    journal = locked.journal
    if journal is not None and journal.status == JournalStatus.AWAITING_APPROVAL:
        raise AdjustmentRefused(
            _(
                "%(adjustment)s is waiting for approval: it can be changed once the approver "
                "sends it back or it is withdrawn."
            ),
            code="adjustments.awaiting_approval",
            params={"adjustment": locked.label},
        )
    return locked


def save_adjustment(
    organisation: Organisation,
    data: dict[str, Any],
    *,
    adjustment: ProposedAdjustment | None = None,
    user: Any = None,
) -> ProposedAdjustment:
    """Create a draft or replace a draft's header and lines (module docstring)."""
    person = user if getattr(user, "is_authenticated", False) else None
    lines: Sequence[dict[str, Any]] = data.get("lines") or []
    if len(lines) > MAX_LINES:
        raise AdjustmentRefused(
            _("An adjustment has at most %(max)d lines."),
            code="adjustments.too_many_lines",
            params={"max": MAX_LINES},
        )
    with org_context(organisation), transaction.atomic():
        if adjustment is None:
            adjustment = ProposedAdjustment(
                organisation=organisation,
                number=ProposedAdjustment.next_number(organisation),
                created_by=person,
            )
        else:
            adjustment = _editable(adjustment)
        adjustment.date = data["date"]
        adjustment.description = data.get("description") or ""
        adjustment.book = data["book"]
        adjustment.journal_type = data["journal_type"]
        adjustment.save()
        ProposedAdjustmentLine._base_manager.filter(adjustment=adjustment).delete()
        ProposedAdjustmentLine._base_manager.bulk_create(
            [
                ProposedAdjustmentLine(
                    organisation=organisation,
                    adjustment=adjustment,
                    line_no=number,
                    account=line["account"],
                    debit=line.get("debit") or ZERO,
                    credit=line.get("credit") or ZERO,
                    description=line.get("description") or "",
                    tax_category=line.get("tax_category"),
                    created_by=person,
                )
                for number, line in enumerate(lines, start=1)
            ]
        )
        return adjustment


def discard(adjustment: ProposedAdjustment) -> ProposedAdjustment:
    """Draft → Discarded (module docstring)."""
    with org_context(adjustment.organisation), transaction.atomic():
        locked = _editable(adjustment)
        locked.status = AdjustmentStatus.DISCARDED
        locked.discarded_at = timezone.now()
        locked.save()
        return locked
