"""Warranty feature-adjustment register (T-05H-T35; Agreement 12.3, §11).

**Rule.** A request is a *warranty adjustment* when it refines an existing Schedule A module and
its effort is comparable to a task card — at most ``COMPARABLE_CARDS`` (2) task cards of
``task_card_hours`` (1.5 h, the plan's atomic-task estimate, Rule 2.2: 1–2 h) — otherwise it is a
*change request* under §11 (quoted and approved separately). ``proposal(entry)`` gives the
decision the rule points to with the comparison ("3.0 h = 2.0 task cards"); ``decide(entry, …)``
records the decision — going against the rule needs a reason — and audits it.

**Intake.** ``from_request(item)`` opens the register entry of a ticket of kind *warranty
adjustment* (the issue form, mirrored by the webhook) from the form's answers — module,
Schedule A item, current and wanted behaviour, requested by. ``export_rows()`` is the monthly
export (``manage.py warranty_register export``).
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import AdjustmentDecision, AdjustmentStatus, Kind, SupportRequest, WarrantyAdjustment

COMPARABLE_CARDS = Decimal("2")
_FORM_FIELD = re.compile(
    r"^###\s+(?P<label>[^\n]+)\n+(?P<value>(?:(?!^###)[\s\S])*?)(?=^###|\Z)", re.M
)
EXPORT_COLUMNS = (
    "number",
    "ticket",
    "requested_on",
    "title",
    "module",
    "schedule_a_item",
    "requested_by",
    "effort_hours",
    "task_cards",
    "proposal",
    "decision",
    "decision_reason",
    "decided_by",
    "decided_on",
    "target_release",
    "status",
    "delivered_on",
)


def cards(entry: WarrantyAdjustment) -> Decimal | None:
    if entry.effort_hours is None or not entry.task_card_hours:
        return None
    return (Decimal(entry.effort_hours) / Decimal(entry.task_card_hours)).quantize(Decimal("0.1"))


def proposal(entry: WarrantyAdjustment) -> tuple[str, str]:
    """(decision the 12.3 rule points to, why)."""
    if entry.refines_existing is None or entry.effort_hours is None:
        return (
            AdjustmentDecision.PENDING,
            "Estimate the effort and say whether it refines a module.",
        )
    size = cards(entry)
    comparison = f"{entry.effort_hours} h = {size} task card(s) of {entry.task_card_hours} h"
    if not entry.refines_existing:
        return AdjustmentDecision.CHANGE_REQUEST, (
            f"New behaviour, not a refinement of {entry.schedule_a_item} ({comparison}): "
            "change request under §11."
        )
    if size is not None and size <= COMPARABLE_CARDS:
        return AdjustmentDecision.ADJUSTMENT, (
            f"Refines {entry.schedule_a_item}; {comparison} — comparable to a task card (12.3)."
        )
    return AdjustmentDecision.CHANGE_REQUEST, (
        f"Refines {entry.schedule_a_item} but {comparison} is more than {COMPARABLE_CARDS} "
        "task cards: change request under §11."
    )


def _log(action: str, entry: WarrantyAdjustment, **meta: Any) -> None:
    from numo9.audit.service import record

    record(action, obj=entry, organisation=None, meta=meta)


@transaction.atomic
def triage(
    entry: WarrantyAdjustment,
    *,
    refines_existing: bool,
    effort_hours: Decimal,
    task_card_hours: Decimal | None = None,
) -> WarrantyAdjustment:
    entry.refines_existing = refines_existing
    entry.effort_hours = Decimal(effort_hours)
    if task_card_hours:
        entry.task_card_hours = Decimal(task_card_hours)
    entry.save()
    _log(
        "support.warranty.triaged",
        entry,
        effort_hours=str(entry.effort_hours),
        refines_existing=refines_existing,
        proposal=proposal(entry)[0],
    )
    return entry


@transaction.atomic
def decide(
    entry: WarrantyAdjustment,
    decision: str,
    *,
    decided_by: str,
    reason: str = "",
    target_release: str = "",
    today: dt.date | None = None,
) -> WarrantyAdjustment:
    if decision not in (
        AdjustmentDecision.ADJUSTMENT,
        AdjustmentDecision.CHANGE_REQUEST,
        AdjustmentDecision.DECLINED,
    ):
        raise ValidationError("Decide: adjustment, change request or declined.", code="decision")
    if not decided_by.strip():
        raise ValidationError("Say who decided.", code="decided_by")
    proposed, why = proposal(entry)
    if proposed == AdjustmentDecision.PENDING and decision != AdjustmentDecision.DECLINED:
        raise ValidationError(why, code="not_triaged")
    if decision != proposed and decision != AdjustmentDecision.DECLINED and not reason.strip():
        raise ValidationError(
            f"The 12.3 rule points to {proposed.replace('_', ' ')} ({why}) — give the reason "
            "for deciding otherwise.",
            code="reason_required",
        )
    if decision == AdjustmentDecision.ADJUSTMENT and not target_release.strip():
        raise ValidationError("An adjustment needs its target release.", code="target_release")
    entry.decision = decision
    entry.decision_reason = (reason.strip() or why)[:500]
    entry.decided_by = decided_by.strip()[:200]
    entry.decided_on = today or timezone.localdate()
    entry.target_release = target_release.strip()[:50]
    entry.status = (
        AdjustmentStatus.SCHEDULED
        if decision == AdjustmentDecision.ADJUSTMENT
        else AdjustmentStatus.CLOSED
    )
    entry.save()
    _log("support.warranty.decided", entry, decision=decision, proposal=proposed)
    if (
        entry.request is not None
        and entry.request.kind != Kind.CHANGE_REQUEST
        and (decision == AdjustmentDecision.CHANGE_REQUEST)
    ):
        SupportRequest.objects.filter(pk=entry.request.pk).update(kind=Kind.CHANGE_REQUEST)
    return entry


@transaction.atomic
def delivered(entry: WarrantyAdjustment, *, release: str, today: dt.date | None = None) -> Any:
    if entry.decision != AdjustmentDecision.ADJUSTMENT:
        raise ValidationError("Only a decided adjustment can be delivered.", code="not_adjustment")
    entry.status = AdjustmentStatus.DELIVERED
    entry.delivered_on = today or timezone.localdate()
    entry.target_release = release or entry.target_release
    entry.save()
    _log("support.warranty.delivered", entry, release=entry.target_release)
    return entry


def _answers(body: str) -> dict[str, str]:
    return {
        m["label"].strip().lower(): m["value"].strip()
        for m in _FORM_FIELD.finditer(body or "")
        if m["value"].strip() and m["value"].strip() != "_No response_"
    }


def from_request(item: SupportRequest) -> WarrantyAdjustment | None:
    """The register entry of a warranty-adjustment ticket (created once)."""
    if item.kind != Kind.WARRANTY_ADJUSTMENT:
        return None
    existing = WarrantyAdjustment.objects.filter(request=item).first()
    if existing is not None:
        return existing
    answers = _answers(item.description)
    entry = WarrantyAdjustment.objects.create(
        request=item,
        title=item.title.removeprefix("[Adjustment]").strip()[:200] or item.title[:200],
        module=(answers.get("module") or item.module or "").lower().replace(" ", "-")[:40],
        schedule_a_item=answers.get("schedule a item", "")[:40],
        requested_by=answers.get("requested by (client role)", "")[:200],
        requested_on=item.reported_at.date(),
        current_behaviour=answers.get("current behaviour", ""),
        wanted_behaviour=answers.get("wanted behaviour", ""),
    )
    _log("support.warranty.opened", entry, ticket=item.pk)
    return entry


def export_rows(entries: Any = None) -> list[dict[str, Any]]:
    rows = []
    for entry in entries if entries is not None else WarrantyAdjustment.objects.order_by("pk"):
        rows.append(
            {
                "number": f"WA-{entry.pk}",
                "ticket": entry.request_id or "",
                "requested_on": entry.requested_on.isoformat(),
                "title": entry.title,
                "module": entry.module,
                "schedule_a_item": entry.schedule_a_item,
                "requested_by": entry.requested_by,
                "effort_hours": "" if entry.effort_hours is None else str(entry.effort_hours),
                "task_cards": "" if cards(entry) is None else str(cards(entry)),
                "proposal": proposal(entry)[0],
                "decision": entry.decision,
                "decision_reason": entry.decision_reason,
                "decided_by": entry.decided_by,
                "decided_on": entry.decided_on.isoformat() if entry.decided_on else "",
                "target_release": entry.target_release,
                "status": entry.status,
                "delivered_on": entry.delivered_on.isoformat() if entry.delivered_on else "",
            }
        )
    return rows
