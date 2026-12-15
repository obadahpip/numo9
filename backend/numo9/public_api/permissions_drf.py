"""Permission class of the public API (W-01-T05 credential, T07 scopes and products).

``PublicApiPermission`` subclasses ``RequiresPermission`` so the A-03 system check sees every
public view enforce its declaration (``rbac.E003``); the semantics are the public API's:

- ``PUBLIC`` — no credential needed (the API root, the 404 view);
- anything else needs a valid credential (``request.auth`` is a ``Principal``), else **401**;
- the principal guards of ``guards.PRINCIPAL_GUARDS`` run next (W-02-T09: a companion-app
  installation that is suspended / switched off → 403, its app no longer entitled → 402);
- ``AUTHENTICATED`` — any valid credential (credential introspection);
- a catalogue permission key — the operation's **scope** (``drf.requires_scope``):
  1. not granted to the credential → **403** ``scope_missing`` naming the scope;
  2. its product not in the organisation's package now (U-03 engine, same cache as the UI; read
     scopes also accept products kept for reading) → **402** ``product_not_in_package`` naming
     the product and the packages that include it — evaluated on every call, so a package
     downgrade takes effect on the next request (reading a dropped product stays possible
     exactly as in the UI: read retention, ADR-0004 / U-03-T05);
  3. an unsafe method while the organisation is read-only → **402**
     ``organisation_read_only`` (U-03-T08);
  4. for **delegated** OAuth tokens (authorisation code: an app acting for a person) the person's
     own permission in the organisation (403 ``permission.denied``); API keys and
     client-credentials tokens are organisation integrations limited by their scopes.

The operation's own feature key is then checked by ``RequiresFeature`` (next in the view's
``permission_classes``), exactly as for the UI.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from rest_framework.exceptions import NotAuthenticated
from rest_framework.permissions import SAFE_METHODS
from rest_framework.request import Request

from numo9.entitlements.cache import entitlements_for
from numo9.entitlements.drf import is_allowed_when_read_only
from numo9.rbac.drf import AUTHENTICATED, PUBLIC, RequiresPermission, declared_permission

from .auth import Principal
from .drf import declared_scope
from .errors import ORGANISATION_READ_ONLY, SCOPE_MISSING, catalogue_error
from .scopes import SCOPES


def product_not_in_package(product: str) -> Exception:
    """402 ``product_not_in_package`` with the product and the packages that include it."""
    from numo9.catalogue.drf import packages_with
    from numo9.catalogue.texts import product_name

    from .errors import PRODUCT_NOT_IN_PACKAGE

    error = catalogue_error(PRODUCT_NOT_IN_PACKAGE, product=product_name(product))
    error.extra = {
        "product": product,
        "product_name": product_name(product),
        "packages": packages_with(product),
    }
    return error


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
        from .guards import run_guards

        run_guards(principal, request)  # W-02-T09: companion-app installation tokens
        if key == AUTHENTICATED:
            return True
        self.check_scope(principal, declared_scope(type(view), method), method)
        if (
            method not in SAFE_METHODS
            and not is_allowed_when_read_only(type(view), method)
            and entitlements_for(principal.organisation).is_read_only
        ):
            raise catalogue_error(ORGANISATION_READ_ONLY)
        return self.check_delegated(principal, key)

    def check_scope(self, principal: Principal, scope_name: str | None, method: str) -> None:
        scope = SCOPES.get(scope_name or "")
        if scope is None:  # undeclared: refused (the scope test fails CI first)
            raise catalogue_error(SCOPE_MISSING, scope=scope_name or "?")
        if scope.name not in principal.scopes:
            raise catalogue_error(SCOPE_MISSING, scope=scope.name)
        answer = entitlements_for(principal.organisation)
        products = set(answer.products)
        if scope.access == "read":
            products |= set(answer.read_products)
        if scope.product not in products:
            raise product_not_in_package(scope.product)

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


def ensure_scope(request: Request, scope_name: str) -> None:
    """A second scope an operation needs for some records only (a tracked stock item needs
    ``inventory:*`` besides ``accounting:*``): 403 / 402 exactly like a declared scope."""
    principal = principal_of(request)
    if principal is None:
        raise NotAuthenticated
    method = (request.method or "GET").upper()
    PublicApiPermission().check_scope(principal, scope_name, method)


def has_scope(request: Request, scope_name: str) -> bool:
    try:
        ensure_scope(request, scope_name)
    except Exception:  # noqa: BLE001 — any refusal means "no"
        return False
    return True
