from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the timesheets' audit history (J-02).
TIMESHEET_AUDIT_TYPES = ("timesheets.TimeEntry",)


class TimesheetsConfig(AppConfig):
    """Timesheets (J-02): time on projects with timers, billable rates and approval. Part of the
    Accounting product with projects (gap #51)."""

    name = "numo9.timesheets"
    label = "timesheets"
    verbose_name = _("Timesheets")

    def ready(self) -> None:
        from numo9.audit.query import register_scope
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        # The timesheets' history in the audit viewer: ``?scope=timesheets``.
        register_scope("timesheets", TIMESHEET_AUDIT_TYPES)

        SWEEP_FACTORIES["timesheets.TimeEntry"] = _sweep_entry
        SWEEP_FACTORIES["timesheets.PersonRate"] = _sweep_rate

        # Approved time at cost in the project P&L (J-01-T05's pluggable source).
        from numo9.projects.pnl import TIME_COST_SOURCES

        from .costs import approved_time_cost

        if approved_time_cost not in TIME_COST_SOURCES:
            TIME_COST_SOURCES.append(approved_time_cost)

        # Submitted weeks in the approvals inbox (C-04-T08).
        from .approvables import register_time_approvals

        register_time_approvals()

        # The timesheet report (J-02-T12) and the unbilled WIP report (J-03-T09) in the K-01
        # engine.
        from . import report, wip_report  # noqa: F401 — registers them


def _sweep_rate(organisation: Any) -> Any:
    import uuid

    from numo9.accounts.models import User
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import OrganisationMember

    from .models import PersonRate

    with org_context(organisation):
        person = User.objects.create_user(f"sweep-{uuid.uuid4().hex[:8]}@example.com", name="S")
        OrganisationMember.objects.create(organisation=organisation, user=person, role="employee")
        rate = PersonRate(organisation=organisation, user=person)
        rate.save()
        return rate


def _sweep_entry(organisation: Any) -> Any:
    import datetime as dt
    import uuid

    from numo9.accounts.models import User
    from numo9.projects.models import Project
    from numo9.tenancy.context import org_context

    from .models import TimeEntry

    with org_context(organisation):
        project = Project(
            organisation=organisation, code=f"SW-{uuid.uuid4().hex[:8]}", name="Sweep project"
        )
        project.save()
        person = User.objects.create_user(f"sweep-{uuid.uuid4().hex[:8]}@example.com", name="S")
        entry = TimeEntry(
            organisation=organisation,
            user=person,
            project=project,
            date=dt.date(2026, 11, 23),
            minutes=60,
        )
        entry.save()
        return entry
