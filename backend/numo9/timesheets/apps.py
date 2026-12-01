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
