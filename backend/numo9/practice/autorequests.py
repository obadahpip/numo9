"""Automatic document requests (O-03-T12): an engagement that becomes ``engaged`` sends its
client the document request of its services.

``on_engaged(engagement, payload)`` is an ``events.ENGAGED_HOOKS`` subscriber (the O-02-T08
``engagement.engaged`` event, in the transition's transaction). The engagement's lines whose
service has a ``request_template`` give **one** request for the engagement — the templates' items
one after the other (an item repeated by two templates only once), due = the period's start (else
the engagement date) + each item's offset, else the engagement's due date — tagged with the
engagement's tax year and period (the period end) and linked to the engagement. Its
``source_key`` ``engagement:<id>`` is unique per practice: a second ``engaged`` (sent back and
engaged again, a replayed event) creates nothing. The request is sent at once when the
organisation has an owner; otherwise it stays a draft and the staff are prompted to invite the
owner (A-02) on the request's page.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import IntegrityError, transaction

from . import docrequests
from .models import (
    DocumentRequest,
    DocumentRequestTemplateItem,
    Engagement,
    EngagementLine,
)

SOURCE = "engagement:{id}"


def items_for(
    engagement: Engagement, start: dt.date
) -> tuple[list[Any], list[docrequests.ItemInput]]:
    lines = (
        EngagementLine.objects.for_practice(engagement.practice_id)
        .filter(engagement=engagement, service__request_template__isnull=False)
        .select_related("service__request_template")
        .order_by("position", "pk")
    )
    templates: list[Any] = []
    for line in lines:
        template = line.service.request_template
        if template.deleted_at is None and template not in templates:
            templates.append(template)
    items: list[docrequests.ItemInput] = []
    seen: set[str] = set()
    for template in templates:
        rows = DocumentRequestTemplateItem._base_manager.filter(template=template).order_by(
            "position", "pk"
        )
        for row in rows:
            if row.label.lower() in seen:
                continue
            seen.add(row.label.lower())
            items.append(
                docrequests.ItemInput(
                    label=row.label,
                    label_fr=row.label_fr,
                    description=row.description,
                    required=row.required,
                    due_date=(start + dt.timedelta(days=row.due_offset_days))
                    if row.due_offset_days is not None
                    else engagement.due_date,
                )
            )
    return templates, items


def on_engaged(engagement: Engagement, payload: dict[str, Any]) -> None:
    """ENGAGED_HOOK: make (and send) the engagement's document request, once."""
    create_for(engagement)


def create_for(engagement: Engagement) -> DocumentRequest | None:
    key = SOURCE.format(id=engagement.public_id)
    existing = DocumentRequest._base_manager.filter(
        practice_id=engagement.practice_id, source_key=key
    )
    if existing.exists():
        return None
    start = engagement.period_start or engagement.engagement_date
    templates, items = items_for(engagement, start)
    if not items:
        return None
    end = engagement.period_end
    try:
        with transaction.atomic():
            request = docrequests.create_request(
                engagement.practice,
                engagement.organisation,
                title=engagement.title
                if len(templates) != 1
                else f"{templates[0].name} — {engagement.title}",
                template=templates[0] if len(templates) == 1 else None,
                items=items,
                engagement=engagement,
                tax_year=end.year if end else None,
                period=end.strftime("%Y-%m") if end else "",
                due_date=engagement.due_date,
                source_key=key,
                today=start,
            )
    except IntegrityError:
        return None  # made by a concurrent delivery of the same event
    owner_user = engagement.owner_staff.user if engagement.owner_staff else None
    if docrequests.owners(engagement.organisation):
        docrequests.send(request, user=owner_user)
        request.refresh_from_db()
    return request
