from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class LeaveConfig(AppConfig):
    """Leave management (M-03, People: HR). M-03-T02 adds the provincial / federal leave
    entitlement rules as effective-dated platform data (``ProvincialLeaveRule``); M-03-T03 the
    organisation's leave policies; T04 the balance ledger (``LeaveEntry``), T05 accruals, T06 the
    year-end carry-over job, T07 leave requests, T09 approval routing and notifications."""

    name = "numo9.leave"
    label = "leave"
    verbose_name = _("Leave")

    def ready(self) -> None:
        from . import routing  # noqa: F401  (leave approval notification events, M-03-T09)
