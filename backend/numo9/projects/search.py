"""Projects in the global search (J-01-T11, A-09).

A project is found by its **code** (exact and prefix, like an account code: "RENO-24", "RENO"),
its name and description (words) and its customer; it opens the project page. Archived and
completed projects stay findable, labelled with their status. Needs ``accounting.projects.view``
and the projects feature (``accounting.projects.read``, part of Accounting).
"""

from __future__ import annotations

from typing import Any

from numo9.search.registry import Doc, register_provider


def project_document(project: Any) -> Doc | None:
    from .models import ProjectStatus

    org = project.organisation.public_id
    customer = project.contact.display_name if project.contact_id is not None else ""
    parts = [customer, str(ProjectStatus(project.status).label)]
    return Doc(
        title=project.name,
        subtitle=" · ".join(p for p in parts if p),
        code=project.code,
        body=" ".join(x for x in (project.description, customer) if x),
        url=f"/o/{org}/projects/{project.public_id}",
        permission_key="accounting.projects.view",
        feature_key="accounting.projects.read",
        date=project.start_date,
    )


def register() -> None:
    from .models import Project

    register_provider(Project, project_document)
