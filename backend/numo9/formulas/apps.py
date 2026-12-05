from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class FormulasConfig(AppConfig):
    """Formula Registry (H-11, ADR-0014): versioned, approved formulas as data, evaluated by a
    whitelisted Decimal evaluator; reused by FN-04, H-12, H-13 and FN-05."""

    name = "numo9.formulas"
    label = "formulas"
    verbose_name = _("Formula Registry")

    def ready(self) -> None:
        # Declared defaults (numo9.formulas.seeding.declare) exist after every migrate and flush
        # (test databases are flushed between transactional tests); existing rows are kept.
        post_migrate.connect(_seed_after_migrate, sender=self)


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .seeding import seed_declared

    seed_declared(kwargs.get("apps") or global_apps)
