"""Token enforcement for companion-app installations (W-02-T09, ADR-0022 § Scope binding).

``installation_guard`` is a public-API principal guard (``numo9.public_api.guards``): it runs on
every call made with an OAuth token whose client belongs to an installation, before the W-01
scope check, within the request's organisation context:

- the installation is uninstalled → **401** (its client and tokens are gone anyway);
- the installation is suspended (organisation kill switch, T14), the app or its version is
  switched off (platform kill switches, T14), or a demo sandbox installation is used on an
  organisation that is no longer a demo (T15) → **403** ``companion_apps.suspended``;
- the app's own product is no longer entitled (package downgraded, add-on ended, founding flag
  removed) → **402** ``product_not_in_package`` naming the app;

then W-01 applies unchanged: the operation's declared scope must be among the token's scopes —
which are capped at the client's, i.e. the **latest consented version's** scopes (403
``scope_missing``), its product entitled (402), writes refused while read-only (402).

Successful and failed calls feed the installation's health (T22).
"""

from __future__ import annotations

from typing import Any

from numo9.i18n.errors import api_error

from . import errors
from .models import AppInstallation, InstallStatus


def installation_of(principal: Any) -> AppInstallation | None:
    if getattr(principal, "kind", "") != "oauth" or principal.record is None:
        return None
    if hasattr(principal.record, "_numo9_installation"):
        cached: AppInstallation | None = principal.record._numo9_installation
        return cached
    found: AppInstallation | None = (
        AppInstallation._base_manager.select_related("app", "app_version")
        .filter(oauth_client_id=principal.record.pk, deleted_at__isnull=True)
        .first()
    )
    principal.record._numo9_installation = found
    return found


def refusal(installation: AppInstallation) -> Exception | None:
    """Why the installation's calls are refused now, or None."""
    from numo9.demo.exclusions import is_demo
    from numo9.entitlements.cache import entitlements_for
    from numo9.public_api.errors import UNAUTHENTICATED
    from numo9.public_api.permissions_drf import product_not_in_package

    app = installation.app
    if installation.status == InstallStatus.UNINSTALLED:
        return api_error(UNAUTHENTICATED)
    if (
        installation.status == InstallStatus.SUSPENDED
        or app.is_disabled
        or installation.app_version.is_disabled
        or (installation.sandbox and not is_demo(installation.organisation))
    ):
        return api_error(errors.SUSPENDED, app=app.display_name())
    if app.product_code not in entitlements_for(installation.organisation).products:
        return product_not_in_package(app.product_code)
    return None


def installation_guard(principal: Any, request: Any) -> None:
    installation = installation_of(principal)
    if installation is None:
        return
    problem = refusal(installation)
    if problem is not None:
        raise problem


def install() -> None:
    from numo9.public_api.guards import register

    register(installation_guard)
