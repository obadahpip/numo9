from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class LeadsConfig(AppConfig):
    """Lead capture (Q-02): enquiries from the public website — contact, guided demo, accountant
    partnership and newsletter — stored with their source, routed to the platform's inboxes,
    acknowledged in the visitor's language and listed in the platform console. Platform data
    (no organisation), visible only to Platform owner roles."""

    name = "numo9.leads"
    label = "leads"
    verbose_name = _("Leads")

    def ready(self) -> None:
        from numo9.audit.query import register_scope

        from . import autoreply, notify, permissions, services  # noqa: F401 — registers the permission

        if notify.notify_team not in services.ON_SUBMITTED:
            services.ON_SUBMITTED.append(notify.notify_team)  # routed team email (Q-02-T04)
        if autoreply.send_auto_reply not in services.ON_SUBMITTED:
            services.ON_SUBMITTED.append(autoreply.send_auto_reply)  # to the visitor (Q-02-T05)
        register_scope("leads", ("leads.Lead", "leads.LeadRoutingRule"))  # ?scope=leads
