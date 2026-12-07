"""The cut-over checklist (T-05-T02): steps seeded from the runbook, run in order, timed.

**Seed.** ``steps.json`` is generated from the step table of ``docs/runbook/cutover.md``
(``manage.py seed_cutover_checklist --write``; ``--check`` in CI keeps them equal), so the
backend image doesn't need the docs. ``seed()`` upserts the steps **by id**: new steps are added,
the texts and planned minutes of existing ones are updated, their status, times and owner are
kept; a step no longer in the runbook is reported, never deleted (its record is evidence).

**Rules.**

- ``CO-00`` is the go/no-go gate: no other step starts before it is *done* (go).
- A step starts only when every earlier step is *done* or *skipped* (the order of the runbook);
  one step runs at a time.
- *Finish* needs a running step; *roll back* applies to a running or done step and needs a note
  (what was undone); *skip* needs a note (why) and isn't allowed for the gate.
- Every transition records who and when and writes a platform audit event
  (``golive.cutover.step.<action>``).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit.service import record

from .models import CutoverStep, StepStatus

STEPS_FILE = Path(__file__).with_name("steps.json")
RUNBOOK = Path(settings.BASE_DIR).parent / "docs" / "runbook" / "cutover.md"
GATE = "CO-00"
_ROW = re.compile(
    r"^\|\s*(?P<key>CO-\d{2})\s*\|\s*(?P<phase>[^|]+?)\s*\|\s*(?P<title>[^|]+?)\s*\|"
    r"\s*(?P<owner>[^|]+?)\s*\|\s*(?P<minutes>\d+)\s*\|\s*(?P<check>[^|]+?)\s*\|"
    r"\s*(?P<rollback>[^|]+?)\s*\|\s*$"
)
CLOSED = (StepStatus.DONE, StepStatus.SKIPPED)


class CutoverRefused(ValueError):
    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


def parse_runbook(path: Path = RUNBOOK) -> list[dict[str, Any]]:
    steps = []
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _ROW.match(line)
        if match:
            steps.append(
                {
                    "key": match["key"],
                    "phase": match["phase"],
                    "title": match["title"].replace("`", ""),
                    "owner_role": match["owner"],
                    "planned_minutes": int(match["minutes"]),
                    "check_text": match["check"],
                    "rollback_note": match["rollback"],
                }
            )
    return steps


def render_steps(path: Path = RUNBOOK) -> str:
    return json.dumps(parse_runbook(path), ensure_ascii=False, indent=1) + "\n"


def planned_steps() -> list[dict[str, Any]]:
    data: list[dict[str, Any]] = json.loads(STEPS_FILE.read_text(encoding="utf-8"))
    return data


@transaction.atomic
def seed(steps: list[dict[str, Any]] | None = None) -> dict[str, list[str]]:
    """Upsert the steps by id (module docstring); what was added, updated and is orphaned."""
    rows = steps if steps is not None else planned_steps()
    added: list[str] = []
    updated: list[str] = []
    for position, row in enumerate(rows):
        fields = {
            k: row[k]
            for k in (
                "phase",
                "title",
                "owner_role",
                "planned_minutes",
                "check_text",
                "rollback_note",
            )
        }
        step, created = CutoverStep.objects.get_or_create(
            key=row["key"], defaults={"position": position, **fields}
        )
        if created:
            added.append(step.key)
            continue
        changed = step.position != position or any(getattr(step, k) != v for k, v in fields.items())
        if changed:
            step.position = position
            for k, v in fields.items():
                setattr(step, k, v)
            step.save()
            updated.append(step.key)
    keys = {r["key"] for r in rows}
    orphaned = list(CutoverStep.objects.exclude(key__in=keys).values_list("key", flat=True))
    return {"added": added, "updated": updated, "orphaned": orphaned}


def _audit(step: CutoverStep, action: str, actor: Any, **meta: Any) -> None:
    record(
        f"golive.cutover.step.{action}",
        organisation=None,
        object_type="golive.CutoverStep",
        object_id=step.key,
        object_label=f"{step.key} {step.title[:80]}",
        meta={"status": step.status, **meta},
        actor=actor,
    )


def _locked(key: str) -> CutoverStep:
    step = CutoverStep.objects.select_for_update().filter(key=key).first()
    if step is None:
        raise CutoverRefused(
            _("There's no cut-over step %(key)s.") % {"key": key}, "golive.unknown"
        )
    return step


def _note(note: str, required: bool) -> str:
    text = " ".join((note or "").split())
    if required and not text:
        raise CutoverRefused(_("Write a note: what was done and why."), "golive.note_required")
    return text[:2000]


@transaction.atomic
def start(key: str, actor: Any, note: str = "") -> CutoverStep:
    step = _locked(key)
    if step.status != StepStatus.PENDING:
        raise CutoverRefused(
            _("%(key)s is already %(status)s.") % {"key": key, "status": step.get_status_display()},
            "golive.not_pending",
        )
    if key != GATE:
        gate = CutoverStep.objects.filter(key=GATE).first()
        if gate is not None and gate.status != StepStatus.DONE:
            raise CutoverRefused(
                _("Record the go/no-go decision (%(gate)s) first.") % {"gate": GATE},
                "golive.gate_open",
            )
    earlier = CutoverStep.objects.filter(position__lt=step.position).exclude(status__in=CLOSED)
    if earlier.exists():
        raise CutoverRefused(
            _("Finish or skip the earlier steps first: %(steps)s.")
            % {"steps": ", ".join(earlier.values_list("key", flat=True))},
            "golive.out_of_order",
        )
    step.status = StepStatus.RUNNING
    step.started_at, step.started_by = timezone.now(), actor
    step.finished_at, step.finished_by = None, None
    step.note = _note(note, False) or step.note
    step.save()
    _audit(step, "started", actor)
    return step


@transaction.atomic
def finish(key: str, actor: Any, note: str = "") -> CutoverStep:
    step = _locked(key)
    if step.status != StepStatus.RUNNING:
        raise CutoverRefused(_("Only a running step can be finished."), "golive.not_running")
    step.status = StepStatus.DONE
    step.finished_at, step.finished_by = timezone.now(), actor
    step.note = _note(note, False) or step.note
    step.save()
    _audit(step, "finished", actor, actual_minutes=step.actual_minutes)
    return step


@transaction.atomic
def roll_back(key: str, actor: Any, note: str) -> CutoverStep:
    step = _locked(key)
    if step.status not in (StepStatus.RUNNING, StepStatus.DONE):
        raise CutoverRefused(
            _("Only a running or done step can be rolled back."), "golive.not_started"
        )
    later = CutoverStep.objects.filter(
        position__gt=step.position, status__in=(StepStatus.RUNNING, StepStatus.DONE)
    )
    if later.exists():
        raise CutoverRefused(
            _("Roll back the later steps first: %(steps)s.")
            % {"steps": ", ".join(later.values_list("key", flat=True))},
            "golive.later_steps",
        )
    step.note = _note(note, True)
    step.status = StepStatus.ROLLED_BACK
    step.finished_at, step.finished_by = timezone.now(), actor
    step.save()
    _audit(step, "rolled_back", actor, note=step.note)
    return step


@transaction.atomic
def skip(key: str, actor: Any, note: str) -> CutoverStep:
    step = _locked(key)
    if key == GATE:
        raise CutoverRefused(_("The go/no-go decision can't be skipped."), "golive.gate_skip")
    if step.status not in (StepStatus.PENDING, StepStatus.ROLLED_BACK):
        raise CutoverRefused(_("Only a pending step can be skipped."), "golive.not_pending")
    step.note = _note(note, True)
    step.status = StepStatus.SKIPPED
    step.finished_at, step.finished_by = timezone.now(), actor
    step.save()
    _audit(step, "skipped", actor, note=step.note)
    return step


@transaction.atomic
def reopen(key: str, actor: Any) -> CutoverStep:
    """A rolled-back step goes back to pending (to run it again)."""
    step = _locked(key)
    if step.status != StepStatus.ROLLED_BACK:
        raise CutoverRefused(
            _("Only a rolled-back step can be reopened."), "golive.not_rolled_back"
        )
    step.status = StepStatus.PENDING
    step.started_at = step.finished_at = None
    step.started_by = step.finished_by = None
    step.save()
    _audit(step, "reopened", actor)
    return step


@transaction.atomic
def set_owner(key: str, actor: Any, owner_name: str) -> CutoverStep:
    step = _locked(key)
    step.owner_name = " ".join((owner_name or "").split())[:120]
    step.save(update_fields=["owner_name", "updated_at"])
    _audit(step, "owner_set", actor, owner=step.owner_name)
    return step
