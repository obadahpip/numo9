from typing import Any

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
        # The roll rules are seed data (deadlines 0002): restored after a flush, like the
        # catalogue's feature keys (missing rows only; platform edits are kept).
        from django.db.models.signals import post_migrate

        post_migrate.connect(_seed_after_migrate, sender=self, dispatch_uid="deadlines_seed")

        # Source changes enqueue a debounced regeneration (O-04-T09).
        from .events import connect

        connect()

        # The K-05 dashboard widget "Deadline calendar" (O-04-T16).
        from .widget import register

        register()


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    import importlib

    from django.apps import apps as global_apps

    seed = importlib.import_module("numo9.deadlines.migrations.0002_deadline_rule").seed
    seed(kwargs.get("apps") or global_apps, None)
