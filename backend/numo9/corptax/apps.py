from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class CorptaxConfig(AppConfig):
    """Corporate income tax computation (G-08): rates as effective-dated data, the organisation's
    tax profile, computations with immutable versions and the provision journal."""

    name = "numo9.corptax"
    label = "corptax"
    verbose_name = _("Corporate tax")

    def ready(self) -> None:
        # The seeded rates exist after every migrate and flush (test databases are flushed between
        # transactional tests): missing rows are added, existing rows are kept (G-08-T02).
        post_migrate.connect(_seed_after_migrate, sender=self)


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .rates import seed_corporate_tax_rates

    registry = kwargs.get("apps") or global_apps
    try:
        registry.get_model("corptax", "CorporateTaxRate")
    except LookupError:  # migrated back before corptax 0001
        return
    seed_corporate_tax_rates(registry)
