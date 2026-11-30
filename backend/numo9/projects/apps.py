from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the projects' audit history (J-01).
PROJECT_AUDIT_TYPES = ("projects.Project", "projects.ProjectTask")


class ProjectsConfig(AppConfig):
    """Projects / engagements (J-01): projects with a budget, tasks, a customer and a live P&L;
    a project dimension on every transaction line. Part of the Accounting product (gap #51)."""

    name = "numo9.projects"
    label = "projects"
    verbose_name = _("Projects")

    def ready(self) -> None:
        from numo9.audit.query import register_scope
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        # The projects' history in the audit viewer: ``?scope=projects``.
        register_scope("projects", PROJECT_AUDIT_TYPES)

        from numo9.ledger import services as ledger

        from .rules import project_posting_guard

        # Completed projects take no new cost, archived ones nothing (J-01-T06).
        if project_posting_guard not in ledger.POSTING_GUARDS:
            ledger.POSTING_GUARDS.append(project_posting_guard)

        from .search import register as register_search

        # Projects in the global search: the code finds and opens the project (J-01-T11).
        register_search()

        # The Project P&L report in the K-01 engine (J-01-T10).
        from . import report  # noqa: F401 — registers it

        # Rows the tenant-isolation sweep makes for the project endpoints (J-01-T07).
        SWEEP_FACTORIES["projects.Project"] = _sweep_project
        SWEEP_FACTORIES["projects.ProjectTask"] = _sweep_task


def _sweep_project(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import Project

    with org_context(organisation):
        project = Project(
            organisation=organisation, code=f"SW-{uuid.uuid4().hex[:8]}", name="Sweep project"
        )
        project.save()
        return project


def _sweep_task(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import ProjectTask

    with org_context(organisation):
        task = ProjectTask(
            organisation=organisation,
            project=_sweep_project(organisation),
            name=f"Sweep {uuid.uuid4().hex[:8]}",
        )
        task.save()
        return task
