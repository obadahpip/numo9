"""Onboarding / offboarding checklists — templates (M-04-T02).

- ``ensure_default_templates(organisation)`` — creates the organisation's two default templates
  ("Standard onboarding", "Standard offboarding") from ``data/checklist_templates.json`` with their
  tasks, once: a seeded template (matched by its ``code``) that exists — even archived — is never
  recreated, so an organisation that deletes or edits its copy keeps its choice. A seeded template
  becomes the default of its kind unless the organisation already has a default;
- ``default_template(organisation, kind)`` — the live, active default of a kind (seeding first).
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from django.db import transaction

from numo9.tenancy.context import org_context

from .checklist_models import ChecklistTask, ChecklistTemplate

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
