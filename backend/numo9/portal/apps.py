from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PortalConfig(AppConfig):
    """Client portal (O-05): the organisation's people see what needs them and act on it —
    access guard (T02), "What needs you" feed and home (T03, T04), sections read through the full
    app's services (T06 … T09, T13), messages (T10), approvals (T11), signatures (T12), view as
    client (T16) and notification preferences (T17)."""

    name = "numo9.portal"
    label = "portal"
    verbose_name = _("Client portal")
