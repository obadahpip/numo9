from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CompanionAppsConfig(AppConfig):
    """Companion-app registry (W-02, ADR-0022): Numo9-owned apps (Numo9 Bank, Numo9 Receipts,
    Numo9 Commerce) registered from a manifest, installed per organisation as a W-01 OAuth client
    bound to the installation, sold as U-01 products. No third-party publisher can exist."""

    name = "numo9.companion_apps"
    label = "companion_apps"
    verbose_name = _("Companion apps")

    def ready(self) -> None:
        from .products import connect_signals

        connect_signals()  # T05: the app product in the entitlement engine (add-ons, founding)

        from .scopes import install as install_scope_validator

        install_scope_validator()  # T07: scopes ⊆ W-01 catalogue, write scopes need feature keys

        from .french import install as install_french

        install_french()  # T28: French texts of manifests and scope consent texts required

        from .enforcement import install as install_guard

        install_guard()  # T09: installation tokens refused when suspended / not entitled

        from .webhooks import install as install_webhooks

        install_webhooks()  # T10: manifest webhooks on install; status checked at send time

        from .upgrades import install as install_upgrades

        install_upgrades()  # T13: a new approved version upgrades or waits for consent

        from .directory import install as install_directory

        install_directory()  # T24: the accountant directory's "Numo9 apps" column and filter

        from .health import install as install_health

        install_health()  # T22: health from calls and webhook deliveries, owner notification

        from numo9.audit.query import register_scope

        register_scope("apps", ("companion_apps.AppInstallation",))  # audit log: app events

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES.setdefault("companion_apps.AppInstallation", _sweep_installation)


def _sweep_installation(organisation: Any) -> Any:
    """A row for the tenant sweep (A-01-T09): an installation of a sweep-only app."""
    from django.utils import timezone

    from numo9.tenancy.context import org_context

    from .models import AppInstallation, AppVersion, CompanionApp, VersionStatus

    app, _ = CompanionApp.objects.get_or_create(
        key="sweep", defaults={"name": {"en": "Sweep", "fr": "Sweep"}, "status": "available"}
    )
    version, _ = AppVersion.objects.get_or_create(
        app=app,
        version="1.0.0",
        defaults={"manifest": {}, "status": VersionStatus.APPROVED, "approved_at": timezone.now()},
    )
    with org_context(organisation):
        row = AppInstallation(organisation=organisation, app=app, app_version=version)
        row.save()
        return row
