"""Maintaining the rates (G-08-T17): the platform owner adds and confirms rows; a practice proposes
overrides that the platform owner accepts or rejects.

- ``add_rate(values, user=…, end_previous=True)`` — a new effective-dated row. With
  ``end_previous`` the row of the same jurisdiction and type that is open on the new first day is
  ended the day before (a rate change is a new row, never an edit); any other overlap is refused
  (``tax.corporate.rate_overlap``); a business limit only on a small-business row
  (``tax.corporate.limit_on_general``). Audited ``corptax.rate.added``. A row effective next year
  changes no computation of this year — the computation reads the rows in force on the year's days.
- ``confirm_rate(row, user=…)`` — the client confirmed the seeded value (``client_confirmed``),
  audited ``corptax.rate.confirmed``.
- ``propose(organisation, values, user=…)`` — a pending ``RateProposal`` from the organisation's
  rates screen (the practice the user acts for, when there is one); audited.
- ``decide(proposal, accept=…, note=…, user=…)`` — accepted: the rate is added (``add_rate``) and
  linked; rejected: the note is kept (required, ``tax.corporate.note_required``). Only a pending
  proposal (``tax.corporate.proposal_decided``).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import CorporateTaxRate, CorptaxError, ProposalStatus, RateProposal, RateType
from .rates import check_overlap

FIELDS = ("jurisdiction", "rate_type", "rate", "business_limit", "effective_from", "effective_to")


def check_values(values: dict[str, Any]) -> None:
    if values.get("business_limit") is not None and values["rate_type"] != RateType.SMALL_BUSINESS:
        raise CorptaxError.on(
            "business_limit",
            _("Only a small business rate has a business limit."),
            "tax.corporate.limit_on_general",
        )
    if not Decimal(0) <= Decimal(values["rate"]) <= Decimal(100):
        raise CorptaxError.on("rate", _("Enter a rate from 0 to 100."), "tax.corporate.rate_range")
    end = values.get("effective_to")
    if end is not None and end < values["effective_from"]:
        raise CorptaxError.on(
            "effective_to",
            _("The last day can't be before the first."),
            "tax.corporate.dates_ordered",
        )


def add_rate(
    values: dict[str, Any], *, user: Any = None, end_previous: bool = True
) -> CorporateTaxRate:
    from django.db import transaction

    from numo9.audit import service as audit

    check_values(values)
    start: dt.date = values["effective_from"]
    with transaction.atomic():
        if end_previous:
            open_row = (
                CorporateTaxRate.objects.select_for_update()
                .filter(
                    jurisdiction=values["jurisdiction"],
                    rate_type=values["rate_type"],
                    effective_from__lt=start,
                )
                .overlapping(start, start)
                .first()
            )
            if open_row is not None:
                open_row.effective_to = start - dt.timedelta(days=1)
                open_row.save(update_fields=["effective_to", "updated_at"])
        row = CorporateTaxRate(
            **{name: values.get(name) for name in FIELDS},
            source=values.get("source", ""),
            note=values.get("note", ""),
        )
        check_overlap(row)
        row.save()
        audit.record(
            "corptax.rate.added",
            obj=row,
            organisation=None,
            meta={name: str(values.get(name)) for name in FIELDS},
            actor=user if getattr(user, "is_authenticated", False) else None,
        )
        return row


def confirm_rate(row: CorporateTaxRate, *, user: Any = None) -> CorporateTaxRate:
    from numo9.audit import service as audit

    row.client_confirmed = True
    row.save(update_fields=["client_confirmed", "updated_at"])
    audit.record(
        "corptax.rate.confirmed",
        obj=row,
        organisation=None,
        actor=user if getattr(user, "is_authenticated", False) else None,
    )
    return row


def practice_of(organisation: Any, user: Any) -> Any:
    """The practice serving ``organisation`` that ``user`` is a member of, if any."""
    from numo9.tenancy.models import PracticeAssignment, PracticeMember

    if not getattr(user, "is_authenticated", False):
        return None
    practices = PracticeMember.objects.filter(user=user).values_list("practice_id", flat=True)
    found = (
        PracticeAssignment.objects.filter(
            organisation=organisation, practice_id__in=list(practices)
        )
        .select_related("practice")
        .first()
    )
    return found.practice if found is not None else None


def propose(organisation: Any, values: dict[str, Any], *, user: Any = None) -> RateProposal:
    check_values(values)
    if not str(values.get("note", "")).strip():
        raise CorptaxError.on(
            "note", _("Say why (the source of the rate)."), "tax.corporate.note_required"
        )
    with org_context(organisation):
        row = RateProposal(
            organisation=organisation,
            practice=practice_of(organisation, user),
            **{name: values.get(name) for name in FIELDS},
            note=values["note"],
        )
        if getattr(user, "is_authenticated", False):
            row.created_by = user
        row.save()
        return row


def decide(
    proposal: RateProposal, *, accept: bool, note: str = "", user: Any = None
) -> RateProposal:
    from django.db import transaction
    from django.utils import timezone

    if proposal.status != ProposalStatus.PENDING:
        raise CorptaxError.on(
            "status",
            _("This proposal was already decided."),
            "tax.corporate.proposal_decided",
        )
    if not accept and not note.strip():
        raise CorptaxError.on(
            "note", _("Say why the proposal is rejected."), "tax.corporate.note_required"
        )
    with transaction.atomic(), org_context(proposal.organisation):
        if accept:
            proposal.rate_row = add_rate(
                {
                    **{name: getattr(proposal, name) for name in FIELDS},
                    "source": _("Proposed by %(org)s") % {"org": proposal.organisation.name},
                    "note": proposal.note,
                },
                user=user,
            )
        proposal.status = ProposalStatus.ACCEPTED if accept else ProposalStatus.REJECTED
        proposal.decided_at = timezone.now()
        proposal.decided_by = user if getattr(user, "is_authenticated", False) else None
        proposal.decision_note = note
        proposal.save()
        return proposal


__all__ = ["add_rate", "confirm_rate", "decide", "propose"]
