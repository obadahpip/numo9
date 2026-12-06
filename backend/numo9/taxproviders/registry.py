"""The provider registry (P-06-T04): which adapter pays for an organisation.

``registry.register(cls, *, route="provider", flag="", sandbox=False)`` — an adapter class (a
``TaxPaymentProvider``) under its ``key``; ``route`` is ``provider`` or ``bank_file``; ``flag``
names a platform feature flag (U-06-T12) that must be on for the organisation before the adapter
is used (the production adapter: ``taxpayments.production_provider``, ADR-0017); ``sandbox``
marks test adapters (the stub) for the settings screen.

``registry.resolve(organisation)`` → ``Resolution``: the organisation's route
(``TaxPaymentRouteConfig``, assisted only when there is none), the adapter instance (None for
assisted only), its key and the default source account. A provider route whose adapter is
unknown, or whose flag is off for the organisation, raises ``ProviderUnavailable`` — never a
silent fallback to another provider (the assisted route stays offered by G-09).

``registry.get(key)`` — an adapter instance by key; ``keys()`` / ``provider_route_keys()`` /
``available_for(organisation)`` — for validation and the settings screen.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from .interface import ProviderUnavailable, TaxPaymentProvider

PRODUCTION_FLAG = "taxpayments.production_provider"


@dataclass(frozen=True)
class Registration:
    key: str
    cls: type[TaxPaymentProvider]
    route: str
    flag: str
    sandbox: bool


@dataclass(frozen=True)
class Resolution:
    route: str
    provider: TaxPaymentProvider | None
    provider_key: str
    source_account_id: int | None
    config_id: int | None


def flag_active(name: str, organisation: Any) -> bool:
    """Is platform flag ``name`` on for ``organisation`` (rules of ``FeatureFlag.is_active``)?"""
    if not name:
        return True
    from numo9.platform.models import FeatureFlag

    flag = FeatureFlag.objects.filter(name=name).first()
    if flag is None:
        return False
    request = SimpleNamespace(organisation=organisation, user=None, acting_practice=None)
    return bool(flag.is_active(request))


class ProviderRegistry:
    def __init__(self) -> None:
        self._entries: dict[str, Registration] = {}

    def register(
        self,
        cls: type[TaxPaymentProvider],
        *,
        route: str = "provider",
        flag: str = "",
        sandbox: bool = False,
    ) -> type[TaxPaymentProvider]:
        if route not in ("provider", "bank_file"):
            raise ValueError(f"unknown route {route!r}")
        self._entries[cls.key] = Registration(cls.key, cls, route, flag, sandbox)
        return cls

    def unregister(self, key: str) -> None:
        self._entries.pop(key, None)

    def entry(self, key: str) -> Registration | None:
        return self._entries.get(key)

    def keys(self) -> list[str]:
        return sorted(self._entries)

    def provider_route_keys(self) -> list[str]:
        return sorted(k for k, e in self._entries.items() if e.route == "provider")

    def get(self, key: str) -> TaxPaymentProvider:
        entry = self._entries.get(key)
        if entry is None:
            raise ProviderUnavailable(
                f"no tax-payment provider {key!r}", code="taxproviders.provider_unknown", key=key
            )
        return entry.cls()

    def usable(self, key: str, organisation: Any) -> bool:
        entry = self._entries.get(key)
        return entry is not None and flag_active(entry.flag, organisation)

    def available_for(self, organisation: Any) -> list[Registration]:
        """Provider-route adapters the organisation may choose (flags on)."""
        return [
            self._entries[key]
            for key in self.provider_route_keys()
            if flag_active(self._entries[key].flag, organisation)
        ]

    def resolve(self, organisation: Any) -> Resolution:
        from numo9.tenancy.context import org_context

        from .models import Route, TaxPaymentRouteConfig

        with org_context(organisation):
            config = TaxPaymentRouteConfig.objects.filter(deleted_at__isnull=True).first()
        if config is None or config.route == Route.ASSISTED_ONLY:
            return Resolution(
                Route.ASSISTED_ONLY,
                None,
                "",
                config.source_account_id if config else None,
                config.pk if config else None,
            )
        key = config.effective_provider_key
        entry = self._entries.get(key)
        if entry is None:
            raise ProviderUnavailable(
                f"no tax-payment provider {key!r}", code="taxproviders.provider_unknown", key=key
            )
        if not flag_active(entry.flag, organisation):
            raise ProviderUnavailable(
                f"provider {key!r} is not enabled for this organisation",
                code="taxproviders.provider_disabled",
                key=key,
            )
        return Resolution(config.route, entry.cls(), key, config.source_account_id, config.pk)


registry = ProviderRegistry()
