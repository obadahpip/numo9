"""Scope declarations of public API views (W-01-T07, ADR-0019 § Scopes = products).

Every public operation that reads or changes organisation data names the scope it needs —
per method with the decorator, or on the class:

    class ContactList(PublicAPIView):
        required_scope = {"GET": "accounting:read", "POST": "accounting:write"}

        @requires_permission(CONTACTS_VIEW.key)          # delegated OAuth: the person's own
        @requires_feature("accounting.contacts.read")     # the feature key, as in the UI
        def get(self, request): ...

``tests/test_public_api_scopes.py`` walks every public route and fails when a method that needs
a credential declares no scope (or an unknown one).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

ATTRIBUTE = "required_scope"
F = TypeVar("F", bound=Callable[..., Any])


def requires_scope(scope: str) -> Callable[[F], F]:
    def decorate(handler: F) -> F:
        setattr(handler, ATTRIBUTE, scope)
        return handler

    return decorate


def declared_scope(view_class: type, method: str) -> str | None:
    method = method.upper()
    if method in ("HEAD", "OPTIONS"):
        method = "GET"
    handler = getattr(view_class, method.lower(), None)
    on_handler = getattr(handler, ATTRIBUTE, None)
    if isinstance(on_handler, str):
        return on_handler
    on_class = getattr(view_class, ATTRIBUTE, None)
    if isinstance(on_class, str):
        return on_class
    if isinstance(on_class, dict):
        value = on_class.get(method)
        return value if isinstance(value, str) else None
    return None
