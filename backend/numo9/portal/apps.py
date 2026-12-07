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

    def ready(self) -> None:
        # "What needs you" (O-05-T03): the feed's sources; other apps (P-03) add theirs.
        from .feed import register_sources

        register_sources()

        # "View as client" (O-05-T16): the read-only way in for practice staff.
        from .viewas import register as register_view_as

        register_view_as()

        # Per-event-type notification preferences (O-05-T17): the A-07 preference hook.
        from .preferences import register as register_preferences

        register_preferences()

        # Messages (O-05-T10): the A-07 event "portal.message" and its text.
        from .messages import register

        register()
