from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class AssetsConfig(AppConfig):
    """Fixed assets & CCA (I-01…I-05). I-01 adds the asset register: the Schedule II capital cost
    allowance classes (platform data, ``CCAClass``), the organisation's asset types tied to its
    chart of accounts (``AssetType``) and the fixed assets themselves (``FixedAsset``) with their
    accounting-book and tax-book settings."""

    name = "numo9.assets"
    label = "assets"
    verbose_name = _("Fixed assets")

    def ready(self) -> None:
        # The CCA classes exist after every migrate and flush (test databases are flushed between
        # transactional tests): missing versions are added, existing rows are kept (I-01-T03).
        post_migrate.connect(_seed_after_migrate, sender=self)


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .cca import seed_cca_classes

    registry = kwargs.get("apps") or global_apps
    try:
        registry.get_model("assets", "CCAClass")
    except LookupError:  # migrated back before assets 0001
        return
    seed_cca_classes(registry)
