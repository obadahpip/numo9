"""The project of a document line in the document APIs (J-01-T08): the line grid's Project
column sends a project id per line and reads it back."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def project_ref(line: Any) -> dict[str, str] | None:
    """``{id, code, name}`` of the line's project, or None."""
    if getattr(line, "project_id", None) is None:
        return None
    project = line.project
    return {"id": str(project.public_id), "code": project.code, "name": project.name}


def projects_by_id(ids: Iterable[Any]) -> dict[Any, Any]:
    """The organisation's live projects among ``ids`` (public ids), by public id."""
    from .models import Project

    wanted = {value for value in ids if value}
    if not wanted:
        return {}
    return {
        p.public_id: p
        for p in Project.objects.filter(public_id__in=wanted, deleted_at__isnull=True)
    }
