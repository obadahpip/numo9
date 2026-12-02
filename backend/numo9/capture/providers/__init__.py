"""Extraction providers (E-05-T04, ADR-0012): the registry and the choice per organisation.

``register(provider)`` adds a provider by its key; ``get(key)`` answers it (``UnknownProvider``
otherwise). ``for_organisation(organisation)`` is the provider that reads the organisation's
documents: the configured default ``NUMO9_CAPTURE_PROVIDER`` (``onserver`` — pdfplumber +
Tesseract on Numo9's servers), unless a paid reader is allowed for it (E-05-T20, ADR-0012):

- the platform feature flag ``capture.paid_provider`` (off for everyone; switched per organisation
  in the console) is on for the organisation, and
- the paid reader is configured (``azure.configured()``), and
- its processing region is in ``NUMO9_CAPTURE_ALLOWED_REGIONS`` (default ``eu``, ADR-0002).

When the flag is on but a condition fails, the on-server engine reads and the item notes why
(``provider_unconfigured``, ``provider_region_refused``). The provider used is kept on the item.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings

from .base import ExtractionProvider

ONSERVER = "onserver"

_providers: dict[str, ExtractionProvider] = {}


class UnknownProvider(LookupError):
    pass


def register(provider: ExtractionProvider) -> ExtractionProvider:
    _providers[provider.key] = provider
    return provider


def unregister(key: str) -> None:
    _providers.pop(key, None)


def get(key: str) -> ExtractionProvider:
    _load_builtins()
    try:
        return _providers[key]
    except KeyError:
        raise UnknownProvider(key) from None


def registered() -> list[str]:
    _load_builtins()
    return sorted(_providers)


def default_key() -> str:
    return str(getattr(settings, "NUMO9_CAPTURE_PROVIDER", ONSERVER) or ONSERVER)


PAID_FLAG = "capture.paid_provider"
PAID = "azure_di"


def paid_enabled(organisation: Any) -> bool:
    """The platform flag ``capture.paid_provider`` is on for ``organisation``."""
    from types import SimpleNamespace

    from django.contrib.auth.models import AnonymousUser

    from numo9.platform.models import FeatureFlag

    if organisation is None:
        return False
    flag = FeatureFlag.objects.filter(name=PAID_FLAG).first()
    if flag is None:
        return False
    probe = SimpleNamespace(organisation=organisation, user=AnonymousUser(), acting_practice=None)
    return bool(flag.is_active(probe))


def allowed_regions() -> frozenset[str]:
    value = getattr(settings, "NUMO9_CAPTURE_ALLOWED_REGIONS", ("eu",))
    if isinstance(value, str):
        value = value.split(",")
    return frozenset(r.strip().lower() for r in value if r and r.strip())


def for_organisation(organisation: Any) -> tuple[ExtractionProvider, list[str]]:
    """The provider for ``organisation`` and the notes explaining the choice (module docstring)."""
    default = get(default_key())
    if not paid_enabled(organisation):
        return default, []
    from .azure import configured

    if not configured():
        return get(ONSERVER), ["provider_unconfigured"]
    paid = get(PAID)
    if paid.region not in allowed_regions():
        return get(ONSERVER), ["provider_region_refused"]
    return paid, []


def _load_builtins() -> None:
    if "fixture" not in _providers:
        from .fixture import FixtureProvider

        register(FixtureProvider())
    if ONSERVER not in _providers:
        from .onserver import OnServerProvider

        register(OnServerProvider())
    if PAID not in _providers:
        from .azure import AzureProvider

        register(AzureProvider())
