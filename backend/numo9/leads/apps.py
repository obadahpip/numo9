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
