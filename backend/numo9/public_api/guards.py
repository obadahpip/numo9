"""Principal guards of the public API (W-02-T09, ADR-0022) and the endpoint scope map.

``PRINCIPAL_GUARDS`` — ``guard(principal, request)`` callables that run on every call with a
credential, **before** the operation's scope check (``PublicApiPermission``). A guard raises an
API exception to refuse the call (403 / 402 problem+json) or returns to let it through. Apps
register theirs when they load: the companion-app registry refuses installation tokens of a
suspended, switched-off or no longer entitled app (W-02-T09). The public API never imports them.

``endpoint_scope_map()`` — every public route and method that needs a credential with the scope
it declares (``drf.declared_scope``): what the installation scope sweep (W-02-T09) and the
developer docs iterate. Generated from the URL configuration, so a new endpoint is covered the
day it is added.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Guard = Callable[[Any, Any], None]
PRINCIPAL_GUARDS: list[Guard] = []


def register(guard: Guard) -> None:
    if guard not in PRINCIPAL_GUARDS:
        PRINCIPAL_GUARDS.append(guard)


def run_guards(principal: Any, request: Any) -> None:
    for guard in PRINCIPAL_GUARDS:
        guard(principal, request)


@dataclass(frozen=True)
class EndpointScope:
    route: str  # the URL pattern (regex, as the sweep shows it)
    method: str  # GET, POST, PATCH, PUT, DELETE
    scope: str | None  # the declared scope (None: undeclared — the W-01 scope test fails CI)
    endpoint: Any  # tenancy.sweep.Endpoint (builds concrete paths)


def endpoint_scope_map(urlconf: str | None = None) -> list[EndpointScope]:
    from numo9.rbac.drf import AUTHENTICATED, PUBLIC, declared_permission

    from .drf import declared_scope
    from .sweep import public_endpoints

    found: list[EndpointScope] = []
    for endpoint in public_endpoints(urlconf):
        cls = endpoint.view_class
        if cls is None:
            continue
        for verb in ("get", "post", "put", "patch", "delete"):
            if not hasattr(cls, verb):
                continue
            if declared_permission(cls, verb) in {PUBLIC, AUTHENTICATED}:
                continue
            found.append(
                EndpointScope(endpoint.route, verb.upper(), declared_scope(cls, verb), endpoint)
            )
    return found
