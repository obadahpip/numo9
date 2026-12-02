"""Extraction providers (E-05-T04, ADR-0012): the registry and the choice per organisation.

``register(provider)`` adds a provider by its key; ``get(key)`` answers it (``UnknownProvider``
otherwise). ``for_organisation(organisation)`` is the provider that reads the organisation's
documents: the configured default ``NUMO9_CAPTURE_PROVIDER`` (``onserver`` — pdfplumber +
Tesseract on Numo9's servers), unless a paid reader is allowed for it (E-05-T20).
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


def for_organisation(organisation: Any) -> tuple[ExtractionProvider, list[str]]:
    """The provider for ``organisation`` and the notes explaining the choice."""
    return get(default_key()), []


def _load_builtins() -> None:
    if "fixture" not in _providers:
        from .fixture import FixtureProvider

        register(FixtureProvider())
    if ONSERVER not in _providers:
        from .onserver import OnServerProvider

        register(OnServerProvider())
