from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class LeaveConfig(AppConfig):
    """Leave management (M-03, People: HR). M-03-T02 adds the provincial / federal leave
    entitlement rules as effective-dated platform data (``ProvincialLeaveRule``); M-03-T03 the
    organisation's leave policies. Balances, requests and approvals follow (M-03-T04 …)."""

    name = "numo9.leave"
    label = "leave"
    verbose_name = _("Leave")
