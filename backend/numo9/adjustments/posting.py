"""Posting proposed adjustments (K-10-T05): Post selected → manual journals through C-02/C-04.

``post_selected(adjustments, user=…)`` takes each selected adjustment, in number order, in its
own transaction (one refusal never stops the others; a refused one leaves nothing behind):

1. it must still be a **draft** (``adjustments.not_draft``) and not already waiting for approval
   (``adjustments.awaiting_approval``);
2. ``validate_adjustment`` (K-10-T04): balanced, accounts active, K-07 book rules;
3. its manual journal is written as a **draft** (``ledger.services.save_draft`` — re-using the
   draft journal of an earlier attempt, e.g. one sent back by the approver) and linked to it;
4. **approval** (C-04): when the journal's amount is at or above the organisation's approval
   threshold it is **submitted for approval** (``submit_for_approval``) — the adjustment stays a
   draft (and stays in the adjusted trial balance's adjustment columns) until an approver approves
   the journal, which posts it; otherwise it is **posted** at once (``post_entry``): lock dates
   and closed periods (C-02-T07), the K-07 book rules, the cash guard — every posting rule;
5. when its journal posts — now or on approval — the ``POSTED_HOOKS`` entry ``mark_posted`` marks
   the adjustment **Posted** with its journal and time, in the posting's transaction: it leaves
   the adjustment columns and its journal is in the trial balance's movement.

Each adjustment's outcome is ``posted`` (with the journal), ``submitted`` (with the journal,
awaiting approval) or ``refused`` (with every problem: ``code`` + ``message``).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import APIException

from numo9.ledger.approvals import approval_required, journal_total, submit_for_approval
from numo9.ledger.models import JournalEntry, JournalStatus, JournalType, LedgerError
from numo9.ledger.services import post_entry, save_draft
from numo9.tenancy.context import org_context

from .models import AdjustmentStatus, ProposedAdjustment
from .validation import SOURCE_TYPE, journal_spec, validate_adjustment

POSTED = "posted"
SUBMITTED = "submitted"
REFUSED = "refused"


class AdjustmentRefused(LedgerError):
    """The adjustment can't be posted in its state (``code`` names why)."""


@dataclass
class PostOutcome:
    adjustment: ProposedAdjustment
    outcome: str
    journal: JournalEntry | None = None
    problems: list[dict[str, str]] = field(default_factory=list)


def _problems(error: Exception) -> list[dict[str, str]]:
    if isinstance(error, ValidationError):
        return [
            {"code": item.code or "adjustments.refused", "message": " ".join(item.messages)}
            for item in error.error_list
        ]
    if isinstance(error, APIException):
        detail: Any = error.detail
        code = getattr(error, "code", None) or (error.get_codes() if detail else None)
        if isinstance(detail, dict):
            code = str(detail.get("code") or code)
            detail = detail.get("detail", detail)
        return [{"code": str(code or "adjustments.refused"), "message": str(detail)}]
    raise error


def _locked(adjustment: ProposedAdjustment) -> ProposedAdjustment:
    found: ProposedAdjustment = ProposedAdjustment._base_manager.select_for_update().get(
        pk=adjustment.pk
    )
    return found


def _post_one(adjustment: ProposedAdjustment, user: Any) -> PostOutcome:
    adjustment = _locked(adjustment)
    if adjustment.status != AdjustmentStatus.DRAFT:
        raise AdjustmentRefused(
            _("%(adjustment)s is %(status)s: only draft adjustments can be posted."),
            code="adjustments.not_draft",
            params={
                "adjustment": adjustment.label,
                "status": AdjustmentStatus(adjustment.status).label,
            },
        )
    previous = adjustment.journal
    if previous is not None and previous.status == JournalStatus.AWAITING_APPROVAL:
        raise AdjustmentRefused(
            _("%(adjustment)s is already waiting for approval."),
            code="adjustments.awaiting_approval",
            params={"adjustment": adjustment.label},
        )
    validate_adjustment(adjustment)
    reuse = previous if previous is not None and previous.status == JournalStatus.DRAFT else None
    entry = save_draft(
        journal_spec(adjustment), entry=reuse, organisation=adjustment.organisation, user=user
    )
    adjustment.journal = entry
    adjustment.save()
    if approval_required(adjustment.organisation, journal_total(entry)):
        submitted = submit_for_approval(entry, user)
        return PostOutcome(adjustment, SUBMITTED, submitted)
    posted = post_entry(entry, user=user)
    adjustment.refresh_from_db()
    return PostOutcome(adjustment, POSTED, posted)


def post_selected(adjustments: Iterable[ProposedAdjustment], *, user: Any) -> list[PostOutcome]:
    """Post or submit each adjustment (module docstring); one outcome per adjustment."""
    outcomes = []
    for adjustment in sorted(adjustments, key=lambda item: item.number):
        try:
            with org_context(adjustment.organisation), transaction.atomic():
                outcomes.append(_post_one(adjustment, user))
        except (ValidationError, APIException) as error:
            adjustment.refresh_from_db()
            outcomes.append(PostOutcome(adjustment, REFUSED, problems=_problems(error)))
    return outcomes


def mark_posted(
    posted: JournalEntry, checked: Any, spec: Any, organisation: Any, person: Any
) -> None:
    """``POSTED_HOOKS``: an adjustment's journal posted (directly or on approval) → the adjustment
    is Posted. Reversals carry the original's source and are ignored."""
    if posted.source_type != SOURCE_TYPE or posted.reversal_of_id is not None:
        return
    if posted.type == JournalType.REVERSAL:
        return
    found = (
        ProposedAdjustment._base_manager.select_for_update()
        .filter(organisation=organisation, public_id=posted.source_id)
        .first()
    )
    if found is None or found.status != AdjustmentStatus.DRAFT:
        return
    found.status = AdjustmentStatus.POSTED
    found.journal = posted
    found.posted_at = timezone.now()
    found.save()
