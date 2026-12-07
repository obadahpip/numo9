from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class DeadlinesConfig(AppConfig):
    """Deadline calendar (O-04): the ``Deadline`` read model (T02), the business-day calendar
    (T03), the generators and the upsert engine (T04 … T08), event subscriptions and the nightly
    regeneration (T09, T10), the status resolver (T11), the practice API and the iCal feed (T12,
    T13)."""

    name = "numo9.deadlines"
    label = "deadlines"
    verbose_name = _("Deadline calendar")

    def ready(self) -> None:
        # Source changes enqueue a debounced regeneration (O-04-T09).
        from .events import connect

        connect()

        # The K-05 dashboard widget "Deadline calendar" (O-04-T16).
        from .widget import register

        register()
