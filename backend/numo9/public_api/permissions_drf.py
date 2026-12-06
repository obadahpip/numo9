"""Permission class of the public API (W-01-T05; T07 adds scopes and products).

``PublicApiPermission`` subclasses ``RequiresPermission`` so the A-03 system check sees every
public view enforce its declaration (``rbac.E003``); the semantics are the public API's:

- ``PUBLIC`` — no credential needed (the API root, the 404 view);
- anything else needs a valid credential (``request.auth`` is a ``Principal``), else **401**;
- ``AUTHENTICATED`` — any valid credential (credential introspection);
- a catalogue permission key — additionally, for **delegated** OAuth tokens (authorisation code:
  an app acting for a person) the person's own permission in the organisation (403 otherwise);
  API keys and client-credentials tokens are organisation integrations limited by their scopes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework.exceptions import NotAuthenticated
from rest_framework.request import Request

from numo9.rbac.drf import AUTHENTICATED, PUBLIC, RequiresPermission, declared_permission

from .auth import Principal

if TYPE_CHECKING:
    from rest_framework.views import APIView


def principal_of(request: Request) -> Principal | None:
    auth = getattr(request, "auth", None)
    return auth if isinstance(auth, Principal) else None


class PublicApiPermission(RequiresPermission):
    def has_permission(self, request: Request, view: APIView) -> bool:
        method = (request.method or "GET").upper()
        if method not in view.allowed_methods:
            return True  # DRF answers 405
        key = declared_permission(type(view), method if method != "OPTIONS" else "GET")
        if key is None:
            return False
        if key == PUBLIC:
            return True
        principal = principal_of(request)
        if principal is None:
            raise NotAuthenticated
        if key == AUTHENTICATED:
            return True
        return self.check_delegated(principal, key)

    def check_delegated(self, principal: Principal, key: str) -> bool:
        if not principal.delegated:
            return True
        from numo9.i18n import errors as i18n_errors
        from numo9.i18n.errors import api_error
        from numo9.rbac.catalogue import catalogue
        from numo9.rbac.resolver import has_perm

        if principal.user is not None and has_perm(principal.user, principal.organisation, key):
            return True
        label = str(catalogue.get(key).label)
        raise api_error(i18n_errors.PERMISSION_DENIED, action=label[:1].lower() + label[1:])
