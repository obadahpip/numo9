"""Document request reminders (O-03-T08): the daily beat job ``numo9.practice.request_reminders``.

Smart reminders [EXTRA E5] around a request's due date: **10, 5 and 2 days before** and **2, 5
and 10 days after** (``STEPS``). ``send_due_reminders(today)`` looks at every sent request and, for
each, finds the latest step whose day has come (``today`` ≥ step day) but not before the request
was sent — a job that missed days sends that one step, never a burst of the missed ones — and
emails the organisation's owners (``document_request_reminder``, their language) the items still
waiting for them (pending or rejected).

**Stop rules** — nothing is sent for a request that is a draft, completed or cancelled, that has
no due date (the request's, else its earliest open item's), or that has nothing left for the client
to do (every item uploaded, accepted or not applicable); nothing after the last step.

**Idempotency** — each step is recorded once per request and due date
(``DocumentRequestReminder``, unique ``request, step, due_date``) in the same transaction as the
email is queued (A-07 sends after commit): a second run the same day, a retried job or a second
worker finds the row and sends nothing. Moving the due date starts a new cycle.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db import IntegrityError, transaction

from .docrequests import audit, email, items_of, owners
from .models import (
    DocumentRequest,
    DocumentRequestItemStatus,
    DocumentRequestReminder,
    DocumentRequestStatus,
)

#: (step, days relative to the due date), in order.
STEPS: tuple[tuple[str, int], ...] = (
    ("before_10", -10),
    ("before_5", -5),
    ("before_2", -2),
    ("after_2", 2),
    ("after_5", 5),
    ("after_10", 10),
)
OPEN = frozenset({DocumentRequestItemStatus.PENDING, DocumentRequestItemStatus.REJECTED})


def due_date_of(request: DocumentRequest, open_items: list[Any]) -> dt.date | None:
    if request.due_date is not None:
        return request.due_date
    dates = [i.due_date for i in open_items if i.due_date is not None]
    return min(dates) if dates else None


def step_for(due: dt.date, today: dt.date, since: dt.date) -> tuple[str, int] | None:
    """The latest step whose day is between ``since`` (the day the request was sent) and today."""
    found = None
    for step, days in STEPS:
        day = due + dt.timedelta(days=days)
        if since <= day <= today:
            found = (step, days)
    return found


def remind(request: DocumentRequest, today: dt.date) -> str | None:
    """Send the request's reminder due ``today``, once; returns the step sent (or None)."""
    if request.status != DocumentRequestStatus.SENT or request.sent_at is None:
        return None
    open_items = [i for i in items_of(request) if i.status in OPEN]
    if not open_items:
        return None  # nothing left for the client to do
    due = due_date_of(request, open_items)
    if due is None:
        return None
    found = step_for(due, today, request.sent_at.date())
    if found is None:
        return None
    step, days = found
    people = owners(request.organisation)
    try:
        with transaction.atomic():
            DocumentRequestReminder(
                practice_id=request.practice_id,
                request=request,
                step=step,
                due_date=due,
                sent_on=today,
                recipients=len(people),
            ).save()
            audit("reminder_sent", request, step=step, due_date=due.isoformat(), people=len(people))
            for person in people:
                email(
                    "document_request_reminder",
                    person,
                    request,
                    "practice.request.reminder",
                    due_date=due.isoformat(),
                    days=abs(days),
                    overdue=days > 0,
                )
    except IntegrityError:
        return None  # this step was already sent (another run, a retry)
    return step


def send_due_reminders(today: dt.date) -> dict[str, Any]:
    sent: dict[str, int] = {}
    rows = (
        DocumentRequest._base_manager.filter(
            status=DocumentRequestStatus.SENT, deleted_at__isnull=True
        )
        .select_related("practice", "organisation")
        .order_by("pk")
    )
    for request in rows:
        step = remind(request, today)
        if step is not None:
            sent[step] = sent.get(step, 0) + 1
    return {"date": today.isoformat(), "sent": sent, "total": sum(sent.values())}
