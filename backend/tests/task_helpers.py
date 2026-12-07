"""Shared helpers for the staff task tests (O-06)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils import timezone

from numo9.deadlines.keys import natural_key
from numo9.deadlines.models import Deadline, DeadlineType
from numo9.practice.engagements import LineInput, create_engagement
from numo9.practice.models import PracticeTask
from numo9.practice.states import transition
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld


def deadline(
    org: Any,
    due: dt.date,
    *,
    label: str = "GST/HST return Jul–Sep 2026",
    type: str = DeadlineType.GST_HST_RETURN,
    status: str = "upcoming",
    **values: Any,
) -> Deadline:
    """A derived deadline row of ``org`` due on ``due`` (natural key from type + due date)."""
    with org_context(org):
        row = Deadline(
            organisation=org,
            type=type,
            label=label,
            due_date=due,
            due_at=timezone.now(),
            status=status,
            natural_key=natural_key(org, type, None, due),
            **values,
        )
        row.save()
        return row


def engaged(w: EngagementWorld, service: Any = None, *, owner: Any = None) -> Any:
    """An engagement of Maple & Pine for ``service`` (bookkeeping: one ``task`` deliverable
    "Reconcile", due 10 days after the period start) moved to engaged by Sam."""
    engagement = create_engagement(
        w.firm,
        w.maple,
        user=w.sam,
        lines=[LineInput(service or w.bookkeeping)],
        period_start=dt.date(2026, 12, 1),
        period_end=dt.date(2026, 12, 31),
        due_date=dt.date(2027, 1, 20),
        owner_staff=owner,
    )
    transition(engagement, "engaged", user=w.sam, reason="Paper letter")
    return engagement


def tasks(w: EngagementWorld, **filters: Any) -> list[PracticeTask]:
    return list(PracticeTask.objects.for_practice(w.firm).filter(**filters).order_by("pk"))
