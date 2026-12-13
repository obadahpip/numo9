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

        from .enforcement import install as install_guard

        install_guard()  # T09: installation tokens refused when suspended / not entitled

        from .webhooks import install as install_webhooks

        install_webhooks()  # T10: manifest webhooks on install; status checked at send time

        from .upgrades import install as install_upgrades

        install_upgrades()  # T13: a new approved version upgrades or waits for consent
