"""Amendment flow (N-08-T19): changing a slip after the XML was generated.

While the slip year is **open**, a slip is corrected in place (it hasn't been filed) and a slip that
shouldn't exist is removed. Once the year is **generated** (the original return exists) a slip is
never edited:

- ``change_slip(slip, boxes=…, details=…, reason=…)`` creates an **amended** slip (report type A)
  that replaces the current one (``replaces``; the old slip stays as history, not current) with the
  new amounts and fields and the reason, moves the year to **amended** and saves the amended
  Summary (N-08-T10 / T13);
- ``cancel_slip(slip, reason=…)`` creates a **cancelled** slip (C) replacing it (written in the XML
  with the amounts it cancels);
- ``file_amendments(slip_year, slip_type)`` writes the amended return — T619 and Summary with
  report type A, only the A / C slips no filing carries yet (``numo9.yearend.filings``) — and
  validates it when the CRA schema bundle of the year is installed (N-08-T15; otherwise the
  filing stays "not validated");
- ``history(slip)`` — the chain of a holder's slips, original first, each with the filings that
  carried it (reference, report type, date, validation).

A reviewed year is locked: reopen it to correct a slip in place (``yearend.slip_year.reviewed``).
Every change is audited by the models (A-04). Codes: ``yearend.slip.not_current``,
``yearend.slip.reason`` (a reason is required after generation), ``yearend.slip.unchanged``.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .audit import event
from .filings import generate_filing
from .models import (
    ReportType,
    Slip,
    SlipFiling,
    SlipYear,
    SlipYearStatus,
    YearendError,
)
from .summaries import save_summary

FILED = frozenset({SlipYearStatus.GENERATED, SlipYearStatus.AMENDED})


def _user(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _current(slip: Slip) -> Slip:
    locked: Slip = Slip.objects.select_for_update().get(pk=slip.pk)
    if not locked.is_current or locked.deleted_at is not None:
        raise YearendError.on(
            "slip",
            _("This slip has been replaced: change the current one."),
            "yearend.slip.not_current",
        )
    return locked


def _year(slip: Slip) -> SlipYear:
    year: SlipYear = SlipYear.objects.select_for_update().get(pk=slip.slip_year_id)
    if year.status == SlipYearStatus.REVIEWED:
        raise YearendError.on(
            "status",
            _("The year is reviewed: reopen it to correct a slip."),
            "yearend.slip_year.reviewed",
        )
    return year


def _reason(reason: str) -> str:
    text = " ".join((reason or "").split())
    if not text:
        raise YearendError.on(
            "reason",
            _("Say why the slip is amended or cancelled."),
            "yearend.slip.reason",
        )
    return text


def _mark_replaced(slip: Slip) -> None:
    slip.is_current = False
    slip.save(update_fields=["is_current", "updated_at"])


def _after_change(year: SlipYear, slip_type: str, user: Any) -> None:
    if year.status == SlipYearStatus.GENERATED:
        year.transition(SlipYearStatus.AMENDED, user)
    save_summary(year, slip_type)


@transaction.atomic
def change_slip(
    slip: Slip,
    *,
    boxes: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
    reason: str = "",
    user: Any = None,
) -> Slip:
    """Correct a slip (module docstring); returns the slip that is now current."""
    with org_context(slip.organisation):
        current = _current(slip)
        year = _year(current)
        new_boxes = dict(current.boxes) if boxes is None else boxes
        new_details = dict(current.details) if details is None else {**current.details, **details}
        if year.status not in FILED:
            current.boxes, current.details = new_boxes, new_details
            if reason:
                current.reason = reason[:500]
            current.save()
            save_summary(year, current.slip_type)
            return current
        why = _reason(reason)
        amended = Slip(
            organisation=current.organisation,
            slip_year=year,
            slip_type=current.slip_type,
            report_type=ReportType.AMENDED,
            worker_id=current.worker_id,
            contact_id=current.contact_id,
            recipient_id=current.recipient_id,
            province=current.province,
            boxes=new_boxes,
            details=new_details,
            sources=list(current.sources),
            replaces=current,
            reason=why[:500],
            created_by=_user(user),
        )
        amended.clean()  # refusals (zero amounts, unknown boxes) before anything changes
        if amended.boxes == current.boxes and amended.details == current.details:
            raise YearendError.on(
                "boxes",
                _("Nothing changed on the slip."),
                "yearend.slip.unchanged",
            )
        _mark_replaced(current)
        amended.save()
        _after_change(year, current.slip_type, user)
        changed = sorted(
            code
            for code in set(current.boxes) | set(amended.boxes)
            if current.boxes.get(code) != amended.boxes.get(code)
        )
        event(
            "yearend.slip.amended",
            amended,
            meta={"replaces": str(current.public_id), "boxes": changed, "reason": why[:500]},
            user=user,
        )
        return amended


@transaction.atomic
def cancel_slip(slip: Slip, *, reason: str = "", user: Any = None) -> Slip | None:
    """Cancel a filed slip (a cancelled slip replaces it) or remove an unfiled one (None)."""
    with org_context(slip.organisation):
        current = _current(slip)
        year = _year(current)
        if year.status not in FILED:
            _mark_replaced(current)
            current.soft_delete()
            save_summary(year, current.slip_type)
            return None
        why = _reason(reason)
        cancelled = Slip(
            organisation=current.organisation,
            slip_year=year,
            slip_type=current.slip_type,
            report_type=ReportType.CANCELLED,
            worker_id=current.worker_id,
            contact_id=current.contact_id,
            recipient_id=current.recipient_id,
            province=current.province,
            boxes={},
            details=dict(current.details),
            replaces=current,
            reason=why[:500],
            created_by=_user(user),
        )
        _mark_replaced(current)
        cancelled.save()
        _after_change(year, current.slip_type, user)
        event(
            "yearend.slip.cancelled",
            cancelled,
            meta={"replaces": str(current.public_id), "reason": why[:500]},
            user=user,
        )
        return cancelled


def file_amendments(
    slip_year: SlipYear, slip_type: str, *, user: Any = None, note: str = ""
) -> SlipFiling:
    """Write the amended return and validate it when the CRA bundle is installed."""
    from . import xsd
    from .validation import validate_filing

    filing = generate_filing(slip_year, slip_type, ReportType.AMENDED, user=user, note=note)
    # not validated while the CRA schema of the year is not installed (the hub says so)
    with contextlib.suppress(xsd.SchemaBundleMissing):
        validate_filing(filing)
    return filing


@dataclass
class HistoryEntry:
    slip: Slip
    filings: list[SlipFiling] = field(default_factory=list)


def history(slip: Slip) -> list[HistoryEntry]:
    """The holder's chain of slips (original first) with the filings that carried each one."""
    with org_context(slip.organisation):
        first = slip
        while first.replaces_id is not None:
            first = Slip._base_manager.get(pk=first.replaces_id)
        chain = [first]
        while True:
            following = Slip._base_manager.filter(replaces_id=chain[-1].pk).first()
            if following is None:
                break
            chain.append(following)
        filings = list(
            SlipFiling.objects.filter(
                slip_year_id=slip.slip_year_id, deleted_at__isnull=True
            ).order_by("created_at")
        )
        entries = []
        for item in chain:
            key = str(item.public_id)
            carried = [f for f in filings if any(str(s.get("id")) == key for s in f.slips or [])]
            entries.append(HistoryEntry(item, carried))
        return entries
