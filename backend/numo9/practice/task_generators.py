"""Task generators (O-06-T04): staff tasks made from the practice's work sources — at most **one
task per source** (``task_service.generate``: the existing task is returned, the unique
``practice_task_one_per_source`` constraint backs it up), so a re-run makes nothing new.

- **Engagement deliverables** — ``on_engaged(engagement, payload)``, an ``events.ENGAGED_HOOKS``
  subscriber of the O-02-T08 ``engagement.engaged`` event (in the transition's transaction): one
  task per ``task`` / ``review`` checklist item of the engagement's services (``document`` items
  are the O-03 request's), source id = the payload item's ``source``
  (``engagement:<engagement>:<service>:<key>``), due = the item's due date (else the engagement's),
  assignee = the engagement's owner, else the organisation's default staff member.
  ``from_engagements(practice)`` re-runs it for every engagement past ``engaged`` (not
  completed / billed / cancelled) — what the daily job does.
- **Deadlines** — ``from_deadlines(practice, today)``: the O-04 deadlines of every organisation
  the practice actively serves that are due from today to today + the practice's lead time
  (``PracticeSettings.task_deadline_lead_days``, default 14) and not filed / paid; one task per
  deadline (source id = its public id), titled with the deadline's label. Engagement deadlines are
  left out (the engagement's own tasks cover them).
- **Document requests needing review** — ``from_request(request)``: a sent request with at least
  one uploaded item (a file waiting for the accountant) gets one "Review uploads" task (source id
  = the request's public id), assignee = the engagement's owner, else the default staff member;
  run when an item becomes ``uploaded`` (``post_save`` of the item, ``connect``) and by
  ``from_requests(practice)``.

Each source has a per-practice toggle (``PracticeSettings.tasks_from_*``, default on).
``run(practice, today)`` runs the three and answers the counts; ``run_all(today)`` every practice
(the daily job ``numo9.practice.task_generators``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.models import Practice, PracticeAssignment, PracticeMember

from . import task_service
from .models import (
    DocumentRequest,
    DocumentRequestItem,
    DocumentRequestItemStatus,
    DocumentRequestStatus,
    Engagement,
    EngagementStatus,
    PracticeSettings,
    TaskPriority,
    TaskSource,
)
from .settings import settings_for

WORK_KINDS = frozenset({"task", "review"})
LIVE_ENGAGEMENT = (
    EngagementStatus.ENGAGED,
    EngagementStatus.IN_PROGRESS,
    EngagementStatus.IN_REVIEW,
)


def _counts() -> dict[str, int]:
    return {"created": 0, "existing": 0}


def _tally(counts: dict[str, int], created: bool) -> None:
    counts["created" if created else "existing"] += 1


def _settings(practice: Practice | int) -> PracticeSettings:
    if isinstance(practice, int):
        practice = Practice.objects.get(pk=practice)
    return settings_for(practice)


def _owner_or_default(practice: Practice, engagement: Engagement | None, organisation: Any) -> Any:
    owner: PracticeMember | None = engagement.owner_staff if engagement is not None else None
    if owner is not None and task_service.may_assign(owner, practice, organisation):
        return owner
    return task_service.default_assignee(practice, organisation)


# ---- engagement deliverables --------------------------------------------------------------------


def from_engagement(engagement: Engagement, items: list[dict[str, Any]]) -> dict[str, int]:
    counts = _counts()
    practice = engagement.practice
    if not _settings(practice).tasks_from_engagements:
        return counts
    assignee = _owner_or_default(practice, engagement, engagement.organisation)
    for item in items:
        if item.get("kind") not in WORK_KINDS:
            continue
        due = item.get("due_date")
        label = str(item["label"])
        _task, created = task_service.generate(
            practice,
            TaskSource.ENGAGEMENT,
            str(item["source"]),
            title=label,
            organisation=engagement.organisation,
            assignee=assignee,
            due_date=dt.date.fromisoformat(due) if due else engagement.due_date,
            source_label=f"{engagement.number} — {label}",
            priority=TaskPriority.NORMAL,
        )
        _tally(counts, created)
    return counts


def on_engaged(engagement: Engagement, payload: dict[str, Any]) -> None:
    """ENGAGED_HOOK (O-02-T08): the engagement's work deliverables become tasks, once."""
    from_engagement(engagement, list(payload.get("deliverables") or []))


def from_engagements(practice: Practice) -> dict[str, int]:
    from .events import deliverables_payload

    counts = _counts()
    rows = (
        Engagement.objects.for_practice(practice)
        .filter(status__in=LIVE_ENGAGEMENT, deleted_at__isnull=True)
        .select_related("organisation", "owner_staff__user", "practice")
    )
    for engagement in rows:
        found = from_engagement(engagement, deliverables_payload(engagement))
        for key in counts:
            counts[key] += found[key]
    return counts


# ---- deadlines ----------------------------------------------------------------------------------


def served_ids(practice: Practice) -> list[int]:
    return list(
        PracticeAssignment.objects.filter(practice=practice, active=True).values_list(
            "organisation_id", flat=True
        )
    )


def from_deadlines(practice: Practice, today: dt.date) -> dict[str, int]:
    from numo9.deadlines.models import DONE_STATUSES, Deadline, DeadlineType

    counts = _counts()
    settings = _settings(practice)
    if not settings.tasks_from_deadlines:
        return counts
    until = today + dt.timedelta(days=settings.task_deadline_lead_days)
    rows = (
        Deadline.objects.unscoped(reason="O-06 task generator: deadlines of the practice's clients")
        .filter(
            organisation_id__in=served_ids(practice),
            deleted_at__isnull=True,
            due_date__gte=today,
            due_date__lte=until,
        )
        .exclude(status__in=list(DONE_STATUSES))
        .exclude(type=DeadlineType.ENGAGEMENT)
        .select_related("organisation")
        .order_by("due_date", "pk")
    )
    for deadline in rows:
        _task, created = task_service.generate(
            practice,
            TaskSource.DEADLINE,
            str(deadline.public_id),
            title=deadline.label,
            organisation=deadline.organisation,
            assignee=task_service.default_assignee(practice, deadline.organisation),
            due_date=deadline.due_date,
            source_label=deadline.label,
            priority=TaskPriority.HIGH,
        )
        _tally(counts, created)
    return counts


# ---- document requests --------------------------------------------------------------------------


def needs_review(request: DocumentRequest) -> bool:
    return (
        request.status == DocumentRequestStatus.SENT
        and DocumentRequestItem._base_manager.filter(
            request=request, status=DocumentRequestItemStatus.UPLOADED
        ).exists()
    )


def review_title(request: DocumentRequest) -> str:
    return _("Review uploads — %(number)s") % {"number": request.number}


def from_request(request: DocumentRequest) -> tuple[Any, bool] | None:
    """The request's review task when it has uploads to review (else / toggled off: ``None``)."""
    practice = request.practice
    if not needs_review(request) or not _settings(practice).tasks_from_requests:
        return None
    return task_service.generate(
        practice,
        TaskSource.DOCUMENT_REQUEST,
        str(request.public_id),
        title=review_title(request),
        organisation=request.organisation,
        assignee=_owner_or_default(practice, request.engagement, request.organisation),
        due_date=request.due_date,
        source_label=f"{request.number} — {request.title}",
    )


def from_requests(practice: Practice) -> dict[str, int]:
    counts = _counts()
    rows = (
        DocumentRequest.objects.for_practice(practice)
        .filter(status=DocumentRequestStatus.SENT, deleted_at__isnull=True)
        .filter(items__status=DocumentRequestItemStatus.UPLOADED)
        .distinct()
        .select_related("organisation", "practice", "engagement__owner_staff__user")
    )
    for request in rows:
        found = from_request(request)
        if found is not None:
            _tally(counts, found[1])
    return counts


def on_item_saved(sender: Any, instance: DocumentRequestItem, **kwargs: Any) -> None:
    """``post_save`` of a request item: an upload waiting for review makes the request's task."""
    if kwargs.get("raw") or instance.status != DocumentRequestItemStatus.UPLOADED:
        return
    request = DocumentRequest._base_manager.select_related(
        "practice", "organisation", "engagement__owner_staff__user"
    ).get(pk=instance.request_id)
    from_request(request)


# ---- runs ---------------------------------------------------------------------------------------


def run(practice: Practice, today: dt.date) -> dict[str, dict[str, int]]:
    return {
        "engagements": from_engagements(practice),
        "deadlines": from_deadlines(practice, today),
        "requests": from_requests(practice),
    }


def run_all(today: dt.date) -> dict[str, int]:
    totals = {"practices": 0, "created": 0, "existing": 0}
    for practice in Practice.objects.order_by("pk"):
        result = run(practice, today)
        totals["practices"] += 1
        for counts in result.values():
            totals["created"] += counts["created"]
            totals["existing"] += counts["existing"]
    return totals


def connect() -> None:
    """Subscribe the generators (``PracticeConfig.ready``)."""
    from django.db.models.signals import post_save

    from .events import ENGAGED_HOOKS

    if on_engaged not in ENGAGED_HOOKS:
        ENGAGED_HOOKS.append(on_engaged)
    post_save.connect(
        on_item_saved,
        sender=DocumentRequestItem,
        dispatch_uid="numo9.practice.task_generators.item",
    )
