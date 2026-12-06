from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the leave audit history (M-03-T14: ``?scope=leave`` in the audit viewer —
#: manual balance adjustments with their reason, policy changes, request lifecycle).
LEAVE_AUDIT_TYPES = ("leave.LeaveEntry", "leave.LeavePolicy", "leave.LeaveRequest")


class LeaveConfig(AppConfig):
    """Leave management (M-03, People: HR). M-03-T02 adds the provincial / federal leave
    entitlement rules as effective-dated platform data (``ProvincialLeaveRule``); M-03-T03 the
    organisation's leave policies; T04 the balance ledger (``LeaveEntry``), T05 accruals, T06 the
    year-end carry-over job, T07 leave requests, T09 approval routing and notifications, T10 the
    leave API, T14 the audit scope of balance adjustments."""

    name = "numo9.leave"
    label = "leave"
    verbose_name = _("Leave")

    def ready(self) -> None:
        from numo9.audit.query import register_scope
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import routing  # noqa: F401  (leave approval notification events, M-03-T09)

        # Leave history in the audit viewer: ``?scope=leave`` (M-03-T14).
        register_scope("leave", LEAVE_AUDIT_TYPES)
        # Tenant sweep of the leave API (M-03-T10).
        SWEEP_FACTORIES["leave.LeavePolicy"] = _sweep_policy
        SWEEP_FACTORIES["leave.LeaveRequest"] = _sweep_request
        SWEEP_FACTORIES["leave.LeaveEntry"] = _sweep_entry


def _sweep_policy(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import LeavePolicy, LeaveType

    with org_context(organisation):
        return LeavePolicy.objects.create(
            organisation=organisation,
            name=f"Sweep {uuid.uuid4().hex[:8]}",
            leave_type=LeaveType.SICK,
            accrual_method="annual_grant",
            annual_days=5,
        )


def _sweep_request(organisation: Any) -> Any:
    import datetime as dt

    from numo9.people.apps import _sweep_worker
    from numo9.tenancy.context import org_context

    from .models import LeaveRequest

    with org_context(organisation):
        return LeaveRequest.objects.create(
            organisation=organisation,
            worker=_sweep_worker(organisation),
            policy=_sweep_policy(organisation),
            start_date=dt.date(2026, 7, 13),
            end_date=dt.date(2026, 7, 13),
            days=1,
            hours_total=7.5,
        )


def _sweep_entry(organisation: Any) -> Any:
    import datetime as dt

    from numo9.people.apps import _sweep_worker
    from numo9.tenancy.context import org_context

    from .models import LeaveEntry

    with org_context(organisation):
        return LeaveEntry.objects.create(
            organisation=organisation,
            worker=_sweep_worker(organisation),
            policy=_sweep_policy(organisation),
            kind="accrual",
            effective_date=dt.date(2026, 1, 31),
            days=1,
            hours=7.5,
        )
