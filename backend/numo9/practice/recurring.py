"""Recurring engagements (O-02-T09): one engagement per period of a recurring service.

A *standing* engagement (``recurs=True``) of a monthly / quarterly / annual service is the plan;
``generate_due(today)`` (the daily beat job ``numo9.practice.recurring_engagements``) makes, for
each of its recurring lines, the engagement of the period that contains ``today``: same
organisation, owner and quantity, period start / end, engagement date = period start (so the
price is the catalogue price in force then), ``recurring_parent`` = the standing one.

Idempotent per ``<org>:<service>:<period start>`` (``recurrence_key``, unique per practice): a
second run, or a second worker racing the first, finds or hits the key and creates nothing — the
insert runs in a savepoint and an ``IntegrityError`` on the key counts as "already there".
Cancelled, deleted or archived-service plans are skipped.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .engagements import LineInput, create_engagement
from .models import BillingType, Engagement, EngagementLine, EngagementStatus

MONTHS = {BillingType.MONTHLY: 1, BillingType.QUARTERLY: 3, BillingType.ANNUAL: 12}


def period_of(billing_type: str, day: dt.date) -> tuple[dt.date, dt.date]:
    """The calendar period (month, quarter, year) of ``billing_type`` containing ``day``."""
    months = MONTHS[BillingType(billing_type)]
    first_month = ((day.month - 1) // months) * months + 1
    start = dt.date(day.year, first_month, 1)
    end_month = first_month + months
    end = (
        dt.date(day.year + 1, 1, 1) if end_month > 12 else dt.date(day.year, end_month, 1)
    ) - dt.timedelta(days=1)
    return start, end


def recurrence_key(engagement: Engagement, service: Any, start: dt.date) -> str:
    return f"{engagement.organisation.public_id}:{service.public_id}:{start.isoformat()}"


def _exists(practice_id: int, key: str) -> bool:
    return Engagement._base_manager.filter(practice_id=practice_id, recurrence_key=key).exists()


def generate_for(plan: Engagement, today: dt.date) -> list[Engagement]:
    created: list[Engagement] = []
    lines = EngagementLine.objects.for_practice(plan.practice_id).filter(engagement=plan)
    for line in lines.select_related("service"):
        service = line.service
        if service.billing_type not in MONTHS:
            continue
        start, end = period_of(service.billing_type, today)
        key = recurrence_key(plan, service, start)
        if _exists(plan.practice_id, key):
            continue
        try:
            with transaction.atomic():  # savepoint: a racing worker's row leaves ours out
                created.append(
                    create_engagement(
                        plan.practice,
                        plan.organisation,
                        lines=[LineInput(service, quantity=line.quantity)],
                        title=f"{service.name} — {start.isoformat()}",
                        engagement_date=start,
                        period_start=start,
                        period_end=end,
                        owner_staff=plan.owner_staff,
                        recurring_parent=plan,
                        recurrence_key=key,
                        check_access=False,
                    )
                )
        except IntegrityError:
            continue  # the other worker made it: one engagement per period
        except ValidationError:
            continue  # archived service / no price that day: nothing to generate
    return created


def generate_due(today: dt.date) -> dict[str, int]:
    plans = Engagement._base_manager.filter(recurs=True, deleted_at__isnull=True).exclude(
        status=EngagementStatus.CANCELLED
    )
    made = 0
    for plan in plans.select_related("practice", "organisation"):
        made += len(generate_for(plan, today))
    return {"plans": plans.count(), "created": made}
