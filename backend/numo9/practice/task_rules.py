"""Auto-complete rule (O-06-T05): when a task's source is done, its open tasks are completed —
if the practice's rule is on (``PracticeSettings.tasks_autocomplete``, default on).

Sources and when they are done:

- **Deadline** (O-04) — status ``filed`` or ``paid``: the deadline's ``post_save`` (regeneration,
  custom entries) and the G-09 ``PAID_HOOKS`` (``mark_paid`` writes with ``update()``, so no
  signal: the hook finds the deadline by the natural key in the payment's payload).
- **Engagement deliverable** (O-02) — the engagement moves to ``completed`` or ``billed``
  (``states.TRANSITION_HOOKS``): every task of its deliverables.
- **Document request** (O-03) — nothing left to review (no uploaded item) or the request is
  completed / cancelled: the request's review task (item ``post_save``). A new upload on a request
  whose review task is done **reopens** the task (to do) whatever the rule, so a file never waits
  unseen.

Completed by the system (``task_service.complete`` with no user), with the named audit event
``practice.task.auto_completed`` (source type and id).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from .models import (
    DocumentRequest,
    DocumentRequestItem,
    DocumentRequestStatus,
    EngagementStatus,
    PracticeSettings,
    PracticeTask,
    TaskSource,
    TaskStatus,
)

DONE_ENGAGEMENT = frozenset({EngagementStatus.COMPLETED, EngagementStatus.BILLED})


def _rule_on(practice_id: int, cache: dict[int, bool]) -> bool:
    if practice_id not in cache:
        row = PracticeSettings._base_manager.filter(practice_id=practice_id).first()
        cache[practice_id] = True if row is None else bool(row.tasks_autocomplete)
    return cache[practice_id]


def complete_open(rows: Iterable[PracticeTask]) -> int:
    """Complete the open tasks among ``rows`` whose practice has the rule on; answers how many."""
    from . import task_service

    cache: dict[int, bool] = {}
    done = 0
    for task in rows:
        if task.status == TaskStatus.DONE or not _rule_on(task.practice_id, cache):
            continue
        task_service.complete(task)
        task_service.audit(
            "auto_completed", task, source_type=task.source_type, source_id=task.source_id
        )
        done += 1
    return done


def _open_of(source_type: str, source_ids: Iterable[str], practice_id: int | None = None) -> Any:
    rows = (
        PracticeTask._base_manager.filter(
            source_type=source_type, source_id__in=list(source_ids), deleted_at__isnull=True
        )
        .exclude(status=TaskStatus.DONE)
        .select_related("practice", "organisation")
    )
    return rows if practice_id is None else rows.filter(practice_id=practice_id)


# ---- deadlines ----------------------------------------------------------------------------------


def on_deadline_saved(sender: Any, instance: Any, **kwargs: Any) -> None:
    from numo9.deadlines.models import DONE_STATUSES

    if kwargs.get("raw") or instance.status not in DONE_STATUSES:
        return
    complete_open(_open_of(TaskSource.DEADLINE, [str(instance.public_id)]))


def on_obligation_paid(obligation: Any, payload: dict[str, Any]) -> None:
    """G-09 ``PAID_HOOKS``: the payment's deadline (by natural key) is paid."""
    from numo9.deadlines.models import Deadline

    key = ((payload or {}).get("deadline") or {}).get("natural_key")
    if not key:
        return
    ids = Deadline.objects.unscoped(reason="O-06 auto-complete: the paid obligation's deadline")
    found = [str(pk) for pk in ids.filter(natural_key=key).values_list("public_id", flat=True)]
    if found:
        complete_open(_open_of(TaskSource.DEADLINE, found))


# ---- engagements --------------------------------------------------------------------------------


def on_transition(engagement: Any, transition: Any) -> None:
    """``states.TRANSITION_HOOKS``: a completed / billed engagement completes its tasks."""
    if transition.to_status not in DONE_ENGAGEMENT:
        return
    rows = (
        PracticeTask._base_manager.filter(
            practice_id=engagement.practice_id,
            source_type=TaskSource.ENGAGEMENT,
            source_id__startswith=f"engagement:{engagement.public_id}:",
            deleted_at__isnull=True,
        )
        .exclude(status=TaskStatus.DONE)
        .select_related("practice", "organisation")
    )
    complete_open(rows)


# ---- document requests --------------------------------------------------------------------------


def on_item_saved(sender: Any, instance: DocumentRequestItem, **kwargs: Any) -> None:
    """Item ``post_save``: nothing left to review → the review task completes; a new upload on a
    done review task reopens it (the generator, connected before, makes a missing one)."""
    from . import task_service
    from .task_generators import needs_review

    if kwargs.get("raw"):
        return
    request = DocumentRequest._base_manager.get(pk=instance.request_id)
    review = _all_of(TaskSource.DOCUMENT_REQUEST, str(request.public_id), request.practice_id)
    if not review:
        return
    if needs_review(request):
        for task in review:
            if task.status == TaskStatus.DONE:
                task_service.reopen(task)
                task_service.audit("reopened_by_source", task, source_id=task.source_id)
        return
    complete_open(review)


def on_request_closed(request: DocumentRequest) -> None:
    """A completed or cancelled request: its review task is done."""
    complete_open(
        _open_of(TaskSource.DOCUMENT_REQUEST, [str(request.public_id)], request.practice_id)
    )


def on_request_saved(sender: Any, instance: DocumentRequest, **kwargs: Any) -> None:
    if kwargs.get("raw") or instance.status not in (
        DocumentRequestStatus.COMPLETED,
        DocumentRequestStatus.CANCELLED,
    ):
        return
    on_request_closed(instance)


def _all_of(source_type: str, source_id: str, practice_id: int) -> list[PracticeTask]:
    return list(
        PracticeTask._base_manager.filter(
            practice_id=practice_id,
            source_type=source_type,
            source_id=source_id,
            deleted_at__isnull=True,
        ).select_related("practice", "organisation")
    )


def connect() -> None:
    """Subscribe the rule (``PracticeConfig.ready``, after the generators)."""
    from django.db.models.signals import post_save

    from numo9.deadlines.models import Deadline
    from numo9.taxpayments.downstream import PAID_HOOKS

    from .states import TRANSITION_HOOKS

    if on_transition not in TRANSITION_HOOKS:
        TRANSITION_HOOKS.append(on_transition)
    if on_obligation_paid not in PAID_HOOKS:
        PAID_HOOKS.append(on_obligation_paid)
    uid = "numo9.practice.task_rules"
    post_save.connect(on_deadline_saved, sender=Deadline, dispatch_uid=f"{uid}.deadline")
    post_save.connect(on_item_saved, sender=DocumentRequestItem, dispatch_uid=f"{uid}.item")
    post_save.connect(on_request_saved, sender=DocumentRequest, dispatch_uid=f"{uid}.request")
