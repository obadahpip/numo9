"""Domain events of engagements (O-02-T08).

When an engagement becomes ``engaged`` its services' deliverables checklists must become staff
tasks (O-06) and, for ``document`` items, a document request (O-03). Until those deliverables are
built, the move publishes one **queued domain event** ``engagement.engaged``:

- to the transactional outbox (``numo9.jobs.outbox.emit``, D-03b) in the transition's transaction,
  keyed on the transition (``engagement.engaged:<transition id>``) — exactly one event per
  transition, never a second on a retry;
- to ``ENGAGED_HOOKS`` (``hook(engagement, payload)``): the O-06 task service subscribes here
  (its generator is idempotent per source) when it lands; O-03 likewise for document items.

The payload names the engagement, organisation, practice and every checklist item with its due
date (start = the period start, else the engagement date, + ``due_offset_days``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any

from .models import Engagement, EngagementLine, EngagementStatus, EngagementTransition

EVENT_TYPE = "engagement.engaged"
ENGAGED_HOOKS: list[Callable[[Engagement, dict[str, Any]], None]] = []


def deliverables_payload(engagement: Engagement) -> list[dict[str, Any]]:
    start = engagement.period_start or engagement.engagement_date
    items: list[dict[str, Any]] = []
    lines = (
        EngagementLine.objects.for_practice(engagement.practice_id)
        .filter(engagement=engagement)
        .select_related("service")
    )
    for line in lines:
        for item in line.service.deliverables or []:
            offset = item.get("due_offset_days")
            items.append(
                {
                    "source": ":".join(
                        (
                            "engagement",
                            str(engagement.public_id),
                            str(line.service.public_id),
                            item["key"],
                        )
                    ),
                    "service": str(line.service.public_id),
                    "key": item["key"],
                    "label": item["label"],
                    "kind": item["kind"],
                    "due_date": (start + dt.timedelta(days=offset)).isoformat()
                    if offset is not None
                    else None,
                }
            )
    return items


def on_transition(engagement: Engagement, transition: EngagementTransition) -> None:
    """TRANSITION_HOOK: publish ``engagement.engaged`` once per move into ``engaged``."""
    if transition.to_status != EngagementStatus.ENGAGED:
        return
    from numo9.jobs.outbox import emit

    payload = {
        "engagement": str(engagement.public_id),
        "number": engagement.number,
        "practice": str(engagement.practice.public_id),
        "organisation": str(engagement.organisation.public_id),
        "owner": str(engagement.owner_staff.user.public_id) if engagement.owner_staff else None,
        "transition": str(transition.public_id),
        "deliverables": deliverables_payload(engagement),
    }
    emit(
        engagement.organisation,
        EVENT_TYPE,
        key=f"{EVENT_TYPE}:{transition.public_id}",
        aggregate=("practice.engagement", str(engagement.public_id)),
        payload=payload,
    )
    for hook in ENGAGED_HOOKS:
        hook(engagement, payload)
