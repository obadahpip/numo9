"""Extension points of the entitlement engine (W-02-T05, ADR-0022).

The engine stays the only answer to "may this organisation use it" (ADR-0004), but some
products come from records the engine doesn't own. Apps register providers here when they load
(the engine never imports them):

- ``ADDON_PROVIDERS`` — ``provider(organisation, now) -> set[str]``: products the organisation
  holds as **add-ons** besides its package (W-02: companion apps installed as an add-on);
- ``FOUNDING_EXCLUSIONS`` — ``provider() -> set[str]``: products the founding-1,000 "all
  products" rule (U-08) does **not** cover (W-02: companion apps not marked
  ``included_in_founding``).

A provider must be cheap (one indexed query) and must not call the engine.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

AddonProvider = Callable[[Any, datetime], set[str]]
FoundingExclusion = Callable[[], set[str]]

ADDON_PROVIDERS: list[AddonProvider] = []
FOUNDING_EXCLUSIONS: list[FoundingExclusion] = []


def register_addons(provider: AddonProvider) -> None:
    if provider not in ADDON_PROVIDERS:
        ADDON_PROVIDERS.append(provider)


def register_founding_exclusion(provider: FoundingExclusion) -> None:
    if provider not in FOUNDING_EXCLUSIONS:
        FOUNDING_EXCLUSIONS.append(provider)


def addon_products(organisation: Any, now: datetime) -> set[str]:
    found: set[str] = set()
    for provider in ADDON_PROVIDERS:
        found |= provider(organisation, now)
    return found


def founding_excluded() -> set[str]:
    found: set[str] = set()
    for provider in FOUNDING_EXCLUSIONS:
        found |= provider()
    return found
