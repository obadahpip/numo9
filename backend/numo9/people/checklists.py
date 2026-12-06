"""Onboarding / offboarding checklists — templates (M-04-T02).

- ``ensure_default_templates(organisation)`` — creates the organisation's two default templates
  ("Standard onboarding", "Standard offboarding") from ``data/checklist_templates.json`` with their
  tasks, once: a seeded template (matched by its ``code``) that exists — even archived — is never
  recreated, so an organisation that deletes or edits its copy keeps its choice. A seeded template
  becomes the default of its kind unless the organisation already has a default;
- ``default_template(organisation, kind)`` — the live, active default of a kind (seeding first).

Worker checklists (M-04-T03):

- hire (activation of a draft, rehire) and termination send ``numo9.people.signals`` signals; the
  receivers here start the job ``numo9.people.instantiate_checklist`` (A-08: idempotency key
  ``<worker>:<kind>:<anchor date>``, sent after commit) which calls ``instantiate``;
- ``instantiate(worker, kind, anchor_date)`` — once per event (an existing checklist is returned;
  database unique too): copies the default template's live tasks with due date = anchor date +
  offset; ``None`` when the organisation has no active default of the kind;
- ``complete_item`` / ``skip_item`` (note required; required items can't be skipped) /
  ``reopen_item`` — by a signed-in user, note scrubbed, audited; the checklist becomes
  ``complete`` when every required item is done (and open again when one is reopened);
- ``progress`` (done, skipped, total, required still open, percent) and ``overdue``.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.security.scrubbing import scrub_text
from numo9.tenancy.context import org_context

from .checklist_models import (
    ChecklistKind,
    ChecklistStatus,
    ChecklistTask,
    ChecklistTemplate,
    ItemStatus,
    WorkerChecklist,
    WorkerChecklistItem,
)
from .models import PeopleError

SEED_FILE = Path(__file__).parent / "data" / "checklist_templates.json"


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


@transaction.atomic
def ensure_default_templates(organisation: Any) -> list[ChecklistTemplate]:
    """Create the missing seeded templates of the organisation; returns those created."""
    created: list[ChecklistTemplate] = []
    with org_context(organisation):
        for spec in load_seed()["templates"]:
            seeded = ChecklistTemplate._base_manager.filter(
                organisation=organisation, code=spec["code"]
            ).exists()
            if seeded:
                continue
            has_default = ChecklistTemplate.objects.filter(
                kind=spec["kind"], is_default=True, deleted_at__isnull=True
            ).exists()
            template = ChecklistTemplate(
                organisation=organisation,
                kind=spec["kind"],
                code=spec["code"],
                name=spec["name"],
                description=spec.get("description", ""),
                is_default=not has_default,
            )
            if ChecklistTemplate.objects.filter(
                name__iexact=template.name, deleted_at__isnull=True
            ).exists():
                template.name = f"{template.name} (Numo9)"
            template.full_clean()
            template.save()
            for position, task in enumerate(spec["tasks"], 1):
                row = ChecklistTask(
                    organisation=organisation,
                    template=template,
                    code=task["code"],
                    position=position,
                    title=task["title"],
                    description=task.get("description", ""),
                    owner_role=task["owner_role"],
                    due_offset_days=task["due_offset_days"],
                    required=task["required"],
                )
                row.full_clean()
                row.save()
            created.append(template)
    return created


def default_template(organisation: Any, kind: str) -> ChecklistTemplate | None:
    ensure_default_templates(organisation)
    with org_context(organisation):
        found: ChecklistTemplate | None = ChecklistTemplate.objects.filter(
            kind=kind, is_default=True, active=True, deleted_at__isnull=True
        ).first()
        return found


# ---- Worker checklists (M-04-T03) ---------------------------------------------------------------


def checklist_of(worker: Any, kind: str, anchor_date: dt.date) -> WorkerChecklist | None:
    found: WorkerChecklist | None = WorkerChecklist.objects.filter(
        worker=worker, kind=kind, anchor_date=anchor_date, deleted_at__isnull=True
    ).first()
    return found


@transaction.atomic
def instantiate(
    worker: Any, kind: str, anchor_date: dt.date, template: ChecklistTemplate | None = None
) -> WorkerChecklist | None:
    """The worker's checklist for this event, created from the default template (or the one
    given) the first time; ``None`` when the organisation has no active default of the kind."""
    existing = checklist_of(worker, kind, anchor_date)
    if existing is not None:
        return existing
    template = template or default_template(worker.organisation, kind)
    if template is None:
        return None
    checklist: WorkerChecklist = WorkerChecklist.objects.create(
        organisation_id=worker.organisation_id,
        worker=worker,
        template=template,
        kind=kind,
        name=template.name,
        anchor_date=anchor_date,
    )
    WorkerChecklistItem.objects.bulk_create(
        [
            WorkerChecklistItem(
                organisation_id=worker.organisation_id,
                checklist=checklist,
                task=task,
                code=task.code,
                position=task.position,
                title=task.title,
                description=task.description,
                owner_role=task.owner_role,
                required=task.required,
                due_date=anchor_date + dt.timedelta(days=task.due_offset_days),
            )
            for task in template.live_tasks()
        ]
    )
    return checklist


def items(checklist: WorkerChecklist) -> list[WorkerChecklistItem]:
    return list(checklist.items.filter(deleted_at__isnull=True).order_by("position", "id"))


@dataclass(frozen=True)
class ChecklistProgress:
    done: int
    skipped: int
    total: int
    required_open: int

    @property
    def percent(self) -> int:
        return round(100 * self.done / self.total) if self.total else 100


def progress(checklist: WorkerChecklist) -> ChecklistProgress:
    rows = items(checklist)
    return ChecklistProgress(
        done=sum(1 for r in rows if r.status == ItemStatus.DONE),
        skipped=sum(1 for r in rows if r.status == ItemStatus.SKIPPED),
        total=len(rows),
        required_open=sum(1 for r in rows if r.required and r.status != ItemStatus.DONE),
    )


def overdue(checklist: WorkerChecklist, today: dt.date | None = None) -> list[WorkerChecklistItem]:
    today = today or timezone.localdate()
    return [r for r in items(checklist) if r.status == ItemStatus.OPEN and r.due_date < today]


def _refresh(checklist: WorkerChecklist) -> None:
    complete = progress(checklist).required_open == 0
    status = ChecklistStatus.COMPLETE if complete else ChecklistStatus.OPEN
    if checklist.status != status:
        checklist.status = status
        checklist.completed_at = timezone.now() if complete else None
        checklist.save(update_fields=["status", "completed_at", "updated_at"])


def _user(user: Any) -> Any:
    if not getattr(user, "is_authenticated", False):
        raise PeopleError.on(
            "completed_by",
            _("Sign in to complete checklist tasks."),
            "people.checklist.user_required",
        )
    return user


@transaction.atomic
def complete_item(item: WorkerChecklistItem, user: Any, note: str = "") -> WorkerChecklistItem:
    item.status = ItemStatus.DONE
    item.note = scrub_text(note or "")[:1000]
    item.completed_by = _user(user)
    item.completed_at = timezone.now()
    item.save()
    _refresh(item.checklist)
    return item


@transaction.atomic
def skip_item(item: WorkerChecklistItem, user: Any, note: str) -> WorkerChecklistItem:
    if item.required:
        raise PeopleError.on(
            "status",
            _("%(task)s is required: complete it instead of skipping it."),
            "people.checklist.required_skip",
            task=item.title,
        )
    if not (note or "").strip():
        raise PeopleError.on(
            "note", _("Say why the task is skipped."), "people.checklist.note_required"
        )
    item.status = ItemStatus.SKIPPED
    item.note = scrub_text(note.strip())[:1000]
    item.completed_by = _user(user)
    item.completed_at = timezone.now()
    item.save()
    _refresh(item.checklist)
    return item


@transaction.atomic
def reopen_item(item: WorkerChecklistItem, user: Any) -> WorkerChecklistItem:
    _user(user)
    item.status = ItemStatus.OPEN
    item.completed_by = None
    item.completed_at = None
    item.save()
    _refresh(item.checklist)
    return item


def item_by_code(checklist: WorkerChecklist, code: str) -> WorkerChecklistItem:
    return checklist.items.get(code=code, deleted_at__isnull=True)


# ---- Hire / termination → checklist (signal receivers) ------------------------------------------


def _start(worker: Any, kind: str, day: dt.date) -> None:
    from numo9.jobs.runtime import start_job

    from .tasks import instantiate_checklist

    start_job(
        instantiate_checklist,
        organisation=worker.organisation,
        key=f"{worker.public_id}:{kind}:{day.isoformat()}",
        worker=str(worker.public_id),
        kind=kind,
        anchor=day.isoformat(),
    )


def on_hired(sender: Any, worker: Any, day: dt.date, **kwargs: Any) -> None:
    _start(worker, ChecklistKind.ONBOARDING, day)


def on_terminated(sender: Any, worker: Any, day: dt.date, **kwargs: Any) -> None:
    _start(worker, ChecklistKind.OFFBOARDING, day)


def connect() -> None:
    from .signals import worker_hired, worker_terminated

    worker_hired.connect(on_hired, dispatch_uid="people.checklists.hired")
    worker_terminated.connect(on_terminated, dispatch_uid="people.checklists.terminated")
