"""Project status rules (J-01-T06): what a project takes, by its status.

=============  ==============================================================================
Active         everything
On hold        everything (on hold is a planning state; the list shows it)
Completed      revenue (the final invoice) but **no new cost or time**: a line on an Expense
               account refused with the reopen hint (``projects.project.completed``)
Archived       nothing new (``projects.project.archived``): restore it first
=============  ==============================================================================

``project_posting_guard`` is a ledger posting guard (``numo9.ledger.services.POSTING_GUARDS``,
registered by ``ProjectsConfig.ready``): it runs inside every posting — journals, invoices, bills,
expense claims — before anything is written. Reversals are not checked (they undo a posting the
rules let through). ``assert_accepts_cost(project)`` is the same rule for callers outside the
ledger: J-02 time entries call it before recording time.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import AccountType, JournalType, LedgerError

from .models import Project, ProjectStatus


class ProjectClosed(LedgerError):
    """A cost or time posted to a completed project, or anything to an archived one."""


def _refusal(project: Project, line: int | None = None) -> ProjectClosed:
    where = (_("Line %(line)d: ") % {"line": line}) if line is not None else ""
    if project.status == ProjectStatus.ARCHIVED:
        return ProjectClosed(
            where
            + _(
                "%(project)s is archived, so it doesn't take anything new. Restore it (status: "
                "Active) first, or choose another project."
            )
            % {"project": project.code},
            code="projects.project.archived",
        )
    return ProjectClosed(
        where
        + _(
            "%(project)s is completed, so it doesn't take new costs or time. Reopen the project "
            "(status: Active) to record this, or choose another project."
        )
        % {"project": project.code},
        code="projects.project.completed",
    )


def assert_accepts_cost(project: Project) -> None:
    """Refuse new cost or time on a completed or archived project (with the reopen hint)."""
    if project.is_closed_to_costs:
        raise _refusal(project)


def project_posting_guard(checked: Any, spec: Any, organisation: Any, person: Any) -> None:
    """Ledger posting guard (module docstring): every refused line is named, in one error."""
    if spec.type == JournalType.REVERSAL:
        return
    wanted: dict[int, list[Any]] = {}
    for line in checked.lines:
        value = line.spec.project
        if value in (None, ""):
            continue
        wanted.setdefault(int(getattr(value, "pk", value)), []).append(line)
    if not wanted:
        return
    projects = Project._base_manager.filter(organisation=organisation, pk__in=list(wanted))
    errors: list[ProjectClosed] = []
    for project in projects:
        if project.status == ProjectStatus.ARCHIVED:
            errors += [_refusal(project, line.line_no) for line in wanted[project.pk]]
        elif project.status == ProjectStatus.COMPLETED:
            errors += [
                _refusal(project, line.line_no)
                for line in wanted[project.pk]
                if line.account.type == AccountType.EXPENSE
            ]
    missing = set(wanted) - {p.pk for p in projects}
    if missing:
        raise LedgerError(
            _("A line's project isn't in this organisation."), code="projects.project.unknown"
        )
    if errors:
        raise ProjectClosed(errors)
